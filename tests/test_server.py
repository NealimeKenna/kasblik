import functools
import http.server
import json
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

import kasblik.server
from kasblik.config import CONFIG, load_config, save_config, write_private
from kasblik.server import DASHBOARD_DIR, DashboardHandler


@pytest.fixture(scope="module")
def base_url(demo):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(DashboardHandler, directory=DASHBOARD_DIR))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def request(url, body=None, content_type="application/json", headers=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {**({} if body is None else {"Content-Type": content_type}), **(headers or {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers)) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


@pytest.mark.parametrize("path", ["/", "/app.js", "/lib/format.js", "/vendor/chart.umd.min.js", "/overview/", "/overview/app.js"])
def test_dashboard_files_are_served(base_url, path):
    assert request(base_url + path)[0] == 200


@pytest.mark.parametrize("path, keys", [
    ("/api/dashboard", {"forecast", "region", "accounts", "last_synced", "transaction_count"}),
    ("/api/overview", {"region", "period", "net_worth", "income", "fixed_costs", "trading212", "expenses", "beneficiaries"}),
    ("/api/setup", {"enable_banking", "banks", "trading212", "country", "countries", "importers", "tested_banks", "transaction_count"}),
    ("/api/what-if?deposit=20000", {"monthly_deposit", "horizons", "lowest_balance"}),
    ("/api/budget-line?index=0", {"line", "forecast", "transactions"}),
])
def test_api_answers(base_url, path, keys):
    status, body = request(base_url + path)
    assert status == 200
    assert keys <= set(json.loads(body))


def test_payments_of_every_listed_payee_answer(base_url):
    for payee in json.loads(request(base_url + "/api/overview")[1])["beneficiaries"]:
        status, body = request(f"{base_url}/api/overview/payments?{urllib.parse.urlencode({'payee': payee['id']})}")
        assert (status, json.loads(body)["name"]) == (200, payee["name"])


def test_timeline_answers(base_url):
    status, body = request(base_url + "/api/timeline?from=2026-01-01&to=2026-03-31&granularity=month")
    assert status == 200
    assert [row["start"] for row in json.loads(body)] == ["2026-01-01", "2026-02-01", "2026-03-01"]


@pytest.mark.parametrize("path", [
    "/api/timeline?from=2026-03-01&to=2026-01-01&granularity=month",
    "/api/timeline?from=2000-01-01&to=2030-01-01&granularity=day",
    "/api/timeline?from=2026-01-01&to=2026-02-01&granularity=year",
    "/api/what-if?deposit=-1",
    "/api/budget-line?index=99",
    "/api/overview/payments",
    "/api/overview/payments?payee=name:nobody",
])
def test_bad_requests_are_refused(base_url, path):
    assert request(base_url + path)[0] == 400


def test_post_needs_json(base_url):
    assert request(base_url + "/api/settings", {"budget": True}, content_type="text/plain")[0] == 404


def test_bad_budget_is_refused(base_url):
    assert request(base_url + "/api/budget", {"start_month": "2026-13", "lines": []})[0] == 400


def test_unknown_setup_step_is_reported(base_url):
    status, body = request(base_url + "/api/setup", {"step": "bogus"})
    assert (status, json.loads(body)["error"]) == (200, "unknown setup step")


def test_demo_region_comes_from_its_ibans(base_url):
    assert json.loads(request(base_url + "/api/dashboard")[1])["region"] == {"country": "NL", "locale": "nl-NL", "currency": "EUR"}


def test_setup_refuses_unknown_country(base_url):
    step = {"step": "enable_banking", "application_id": "demo-application", "key": "", "redirect_url": "", "country": "XX"}
    assert json.loads(request(base_url + "/api/setup", step)[1])["error"].startswith("pick one of these countries")


@pytest.mark.parametrize("path", ["/", "/api/dashboard", "/api/setup"])
def test_other_host_names_are_refused(base_url, path):
    port = base_url.rsplit(":", 1)[1]
    assert request(base_url + path, headers={"Host": f"rebound.example:{port}"})[0] == 403


def test_localhost_by_name_is_answered(base_url):
    port = base_url.rsplit(":", 1)[1]
    assert request(base_url + "/api/setup", headers={"Host": f"localhost:{port}"})[0] == 200


def test_dashboard_cannot_be_framed_by_other_sites(base_url):
    with urllib.request.urlopen(base_url + "/") as response:
        assert (response.headers["X-Frame-Options"], response.headers["Content-Security-Policy"]) == ("DENY", "frame-ancestors 'none'")


def test_posts_from_other_sites_are_refused(base_url):
    assert request(base_url + "/api/settings", {"budget": True}, headers={"Origin": "https://evil.example"})[0] == 403


@pytest.fixture
def restored_config():
    config = load_config()
    yield
    write_private(CONFIG, json.dumps(config, indent=2))


@pytest.fixture
def proxied_address(restored_config):
    save_config({"dashboard_addresses": ["finance.example.ts.net"]})
    return "finance.example.ts.net"


def test_configured_proxy_address_is_answered(base_url, proxied_address):
    headers = {"Host": proxied_address, "Origin": f"https://{proxied_address}"}
    assert request(base_url + "/api/settings", {"budget": True}, headers=headers)[0] == 200


@pytest.mark.parametrize("headers", [
    {"Host": "other.example.ts.net"},
    {"Host": "finance.example.ts.net", "Origin": "http://finance.example.ts.net"},
])
def test_proxy_address_needs_its_exact_name_over_https(base_url, proxied_address, headers):
    assert request(base_url + "/api/setup", headers=headers)[0] == 403


@pytest.fixture
def trading212_answers(monkeypatch):
    checked_keys = []

    def answer(config, path):
        checked_keys.append(config["trading212_api_key"])
        if config["trading212_api_key"] == "refused-key":
            raise SystemExit(f"Trading 212 {path} failed (401):")
        return {}

    monkeypatch.setattr(kasblik.server, "trading212_request", answer)
    return checked_keys


def save_keys(base_url, **keys):
    return json.loads(request(base_url + "/api/setup", {"step": "keys", **keys})[1])


def test_trading212_key_is_saved_once_trading212_accepts_it(base_url, restored_config, trading212_answers):
    assert save_keys(base_url, trading212_api_key=" new-key ", trading212_api_secret="new-secret", tiingo_api_key="")["error"] is None
    assert trading212_answers == ["new-key"]
    assert (load_config()["trading212_api_key"], load_config()["trading212_api_secret"]) == ("new-key", "new-secret")


def test_refused_trading212_key_is_not_saved(base_url, restored_config, trading212_answers):
    config = load_config()
    result = save_keys(base_url, trading212_api_key="refused-key", trading212_api_secret="new-secret")
    assert "allowed IP addresses" in result["error"]
    assert load_config() == config


def test_trading212_key_needs_its_secret(base_url, restored_config, trading212_answers):
    result = save_keys(base_url, trading212_api_key="new-key", trading212_api_secret=" ")
    assert result["error"].startswith("a Trading 212 key and its secret belong together")
    assert trading212_answers == []


def test_tiingo_key_alone_keeps_the_trading212_key(base_url, restored_config, trading212_answers):
    save_config({"trading212_api_key": "kept-key"})
    assert save_keys(base_url, trading212_api_key="", trading212_api_secret="", tiingo_api_key="new-tiingo")["error"] is None
    assert (load_config()["trading212_api_key"], load_config()["tiingo_api_key"], trading212_answers) == ("kept-key", "new-tiingo", [])


def test_empty_keys_form_is_not_reported_as_saved(base_url, restored_config, trading212_answers):
    assert save_keys(base_url, trading212_api_key="", trading212_api_secret=" ", tiingo_api_key="")["error"] == "fill in a key to save"

import contextlib
import functools
import http.server
import io
import json
import os
import urllib.parse
import webbrowser
from datetime import date, datetime, timezone

import jwt

from kasblik.banks import TESTED_BANKS
from kasblik.config import (
    CONFIG,
    CONFIG_DIR,
    ONE_TIME,
    is_set_up,
    load_config,
    save_budget,
    save_config,
    save_marked,
    save_planned,
    save_repeating,
    save_settings,
    write_private,
)
from kasblik.database import open_database
from kasblik.enable_banking import APPLICATION_ID_PATTERN, DEFAULT_REDIRECT_URL, finish, list_banks, start_login
from kasblik.forecast import budget_line_details, build_forecast, what_if
from kasblik.importers import IMPORTERS, import_csv
from kasblik.investments.trading212 import trading212_request
from kasblik.model import build_model
from kasblik.overview import overview, payee_payments
from kasblik.queries import accounts_overview, checked_deposit, timeline
from kasblik.region import REGIONS, country_of, region
from kasblik.sync import SYNC_ON_START_AFTER, last_sync_time, sync

DASHBOARD_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "dashboard")
DASHBOARD_PORT = 8770
DASHBOARD_MONTHS = 6
LOCAL_HOST_NAMES = ("localhost", "127.0.0.1")


def dashboard_data(database):
    last_synced = database.execute("SELECT MAX(date) FROM balances").fetchone()[0]
    transaction_count = database.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    return {
        "forecast": build_forecast(database, DASHBOARD_MONTHS),
        "region": region(load_config(), database),
        "accounts": accounts_overview(database),
        "last_synced": last_synced,
        "transaction_count": transaction_count,
    }


def monthly_deposit(query):
    if "deposit" not in query:
        return None
    return checked_deposit(int(query["deposit"][0]))


def setup_status(database):
    config = load_config()
    banks = database.execute(
        "SELECT bank, COUNT(*) AS accounts, MIN(consent_valid_until) AS valid_until FROM accounts WHERE source = 'enable_banking' GROUP BY bank"
    ).fetchall()
    return {
        "enable_banking": is_set_up(config),
        "application_id": config.get("enable_banking_application_id", ""),
        "redirect_url": config.get("redirect_url", DEFAULT_REDIRECT_URL),
        "banks": [dict(bank) for bank in banks],
        "trading212": bool(config.get("trading212_api_key")),
        "tiingo": bool(config.get("tiingo_api_key")),
        "country": country_of(config, database),
        "countries": sorted(REGIONS),
        "tested_banks": TESTED_BANKS,
        "importers": [{"name": importer.name, "kind": importer.kind, "how_to": importer.how_to} for importer in IMPORTERS],
        "transaction_count": database.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],
    }


def run_setup_step(database, step):
    match step:
        case {"step": "enable_banking", "application_id": str(application_id), "key": str(key), "redirect_url": str(redirect_url), "country": str(country)}:
            if country.upper() not in REGIONS:
                raise ValueError(f"pick one of these countries: {', '.join(sorted(REGIONS))}")
            if not APPLICATION_ID_PATTERN.match(application_id.strip()):
                raise ValueError("that doesn't look like an Enable Banking application ID")
            try:
                jwt.encode({"check": True}, key, algorithm="RS256")
            except (jwt.PyJWTError, ValueError, TypeError):
                raise ValueError("the key file should be the .pem private key Enable Banking gave you") from None
            previous_config = load_config()
            key_path = os.path.join(CONFIG_DIR, application_id.strip() + ".pem")
            write_private(key_path, key)
            save_config(
                {"enable_banking_application_id": application_id.strip(), "redirect_url": redirect_url.strip() or DEFAULT_REDIRECT_URL, "country": country.upper()}
            )
            try:
                return {"banks": sorted(aspsp["name"] for aspsp in list_banks(load_config(), country.upper()))}
            except SystemExit as error:
                os.remove(key_path)
                write_private(CONFIG, json.dumps(previous_config, indent=2))
                raise ValueError(f"Enable Banking didn't accept this application ID and key. {error}") from None
        case {"step": "banks", "country": str(country)}:
            return {"banks": sorted(aspsp["name"] for aspsp in list_banks(load_config(), country.upper()))}
        case {"step": "login", "bank": str(bank), "country": str(country)}:
            return start_login(load_config(), bank, country.upper())
        case {"step": "finish", "redirect_url": str(redirect_url)}:
            finish(load_config(), database, redirect_url.strip())
            return {}
        case {"step": "keys", **keys}:
            allowed = ("trading212_api_key", "trading212_api_secret", "tiingo_api_key")
            filled_in = {name: str(keys.get(name) or "").strip() for name in allowed}
            updates = {name: value for name, value in filled_in.items() if value}
            if not updates:
                raise ValueError("fill in a key to save")
            has_trading212_key = "trading212_api_key" in updates
            if has_trading212_key != ("trading212_api_secret" in updates):
                raise ValueError("a Trading 212 key and its secret belong together, fill in both")
            if has_trading212_key:
                try:
                    trading212_request(updates, "/api/v0/equity/account/summary")
                except SystemExit as error:
                    raise ValueError(f"Trading 212 didn't accept this key and secret; check its permissions and allowed IP addresses. {error}") from None
            save_config(updates)
            return {}
        case _:
            raise ValueError("unknown setup step")


class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def is_from_this_dashboard(self):
        port = self.server.server_address[1]
        local_hosts = {f"{name}:{port}" for name in LOCAL_HOST_NAMES}
        proxied_hosts = set(load_config().get("dashboard_addresses", []))
        allowed_origins = {f"http://{host}" for host in local_hosts} | {f"https://{host}" for host in proxied_hosts}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in local_hosts | proxied_hosts and (origin is None or origin in allowed_origins)

    def do_HEAD(self):
        if not self.is_from_this_dashboard():
            self.send_error(403)
            return
        super().do_HEAD()

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if not self.is_from_this_dashboard():
            self.send_error(403)
        elif url.path == "/api/dashboard":
            self.send_dashboard()
        elif url.path == "/api/overview":
            self.send_overview()
        elif url.path == "/api/overview/payments":
            self.send_payee_payments(urllib.parse.parse_qs(url.query))
        elif url.path == "/api/timeline":
            self.send_timeline(urllib.parse.parse_qs(url.query))
        elif url.path == "/api/what-if":
            self.send_what_if(urllib.parse.parse_qs(url.query))
        elif url.path == "/api/setup":
            self.send_json(setup_status(open_database()))
        elif url.path == "/api/budget-line":
            self.send_budget_line(urllib.parse.parse_qs(url.query))
        else:
            super().do_GET()

    def send_timeline(self, query):
        try:
            start = date.fromisoformat(query["from"][0])
            end = date.fromisoformat(query["to"][0])
            rows = timeline(open_database(), start, end, query["granularity"][0], monthly_deposit(query))
        except (KeyError, ValueError) as error:
            self.send_error(400, f"Bad timeline request: {error}")
            return
        self.send_json(rows)

    def send_budget_line(self, query):
        try:
            index = int(query["index"][0])
            details = budget_line_details(open_database(), index)
        except (KeyError, ValueError) as error:
            self.send_error(400, f"Bad budget line request: {error}")
            return
        self.send_json(details)

    def send_what_if(self, query):
        try:
            deposit = monthly_deposit(query)
        except ValueError as error:
            self.send_error(400, f"Bad what-if request: {error}")
            return
        database = open_database()
        if deposit is None:
            deposit = round(build_model(database, date.today())["deposit_now"]["cents"])
        self.send_json(what_if(database, deposit))

    def send_dashboard(self):
        self.send_json(dashboard_data(open_database()))

    def send_overview(self):
        database = open_database()
        self.send_json({"region": region(load_config(), database), **overview(database, date.today())})

    def send_payee_payments(self, query):
        try:
            payments = payee_payments(open_database(), query["payee"][0], date.today())
        except (KeyError, ValueError) as error:
            self.send_error(400, f"Bad payments request: {error}")
            return
        self.send_json(payments)

    def send_json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.is_from_this_dashboard():
            self.send_error(403)
        elif self.headers.get("Content-Type") != "application/json":
            self.send_error(404)
        elif self.path == "/api/sync":
            self.run_sync()
        elif self.path == "/api/budget":
            self.store_budget()
        elif self.path == "/api/settings":
            self.store_settings()
        elif self.path == "/api/planned":
            self.store_planned()
        elif self.path == "/api/one-time":
            self.store_one_time()
        elif self.path == "/api/repeating":
            self.store_repeating()
        elif self.path == "/api/import":
            self.run_import()
        elif self.path == "/api/setup":
            self.run_setup()
        else:
            self.send_error(404)

    def run_sync(self):
        failure = None
        with contextlib.redirect_stdout(io.StringIO()) as output:
            try:
                sync(load_config(), open_database())
            except SystemExit as error:
                failure = str(error)
        self.send_json({"log": output.getvalue().splitlines(), "error": failure})

    def run_import(self):
        try:
            upload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            content = upload["content"].removeprefix("\ufeff")
            filename = str(upload.get("filename", ""))
        except (KeyError, TypeError, ValueError) as error:
            self.send_error(400, f"Bad import: {error}")
            return
        failure = None
        with contextlib.redirect_stdout(io.StringIO()) as output:
            try:
                import_csv(open_database(), io.StringIO(content, newline=""), filename)
            except (SystemExit, KeyError, ValueError) as error:
                failure = str(error) if isinstance(error, SystemExit) else f"a row doesn't fit the format this CSV looks like ({error})"
        self.send_json({"log": output.getvalue().splitlines(), "error": failure})

    def run_setup(self):
        try:
            step = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        except (KeyError, ValueError) as error:
            self.send_error(400, f"Bad setup request: {error}")
            return
        result, failure = {}, None
        with contextlib.redirect_stdout(io.StringIO()) as output:
            try:
                result = run_setup_step(open_database(), step)
            except (SystemExit, ValueError) as error:
                failure = str(error)
        self.send_json({**result, "log": output.getvalue().splitlines(), "error": failure})

    def store_budget(self):
        try:
            save_budget(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        except (KeyError, TypeError, ValueError) as error:
            self.send_error(400, f"Budget not saved: {error}")
            return
        self.send_dashboard()

    def store_settings(self):
        try:
            save_settings(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        except (KeyError, TypeError, ValueError) as error:
            self.send_error(400, f"Settings not saved: {error}")
            return
        self.send_dashboard()

    def store_planned(self):
        try:
            save_planned(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        except (KeyError, TypeError, ValueError) as error:
            self.send_error(400, f"Planned purchases not saved: {error}")
            return
        self.send_dashboard()

    def store_one_time(self):
        try:
            choice = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            save_marked(ONE_TIME, choice["id"], bool(choice["is_one_time"]))
        except (KeyError, TypeError, ValueError) as error:
            self.send_error(400, f"Not saved: {error}")
            return
        self.send_dashboard()

    def store_repeating(self):
        try:
            choice = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            save_repeating(choice["id"], choice["repeat"])
        except (KeyError, TypeError, ValueError) as error:
            self.send_error(400, f"Not saved: {error}")
            return
        self.send_dashboard()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        super().end_headers()

    def log_message(self, format, *args):
        pass


def serve_dashboard(port, opens_browser):
    database = open_database()
    has_banks = database.execute("SELECT COUNT(*) FROM accounts WHERE source = 'enable_banking'").fetchone()[0] > 0
    last_sync = last_sync_time(database)
    is_stale = last_sync is None or datetime.now(timezone.utc) - last_sync > SYNC_ON_START_AFTER
    if is_set_up(load_config()) and has_banks and is_stale:
        print("Last sync is more than 12 hours ago, syncing first")
        try:
            sync(load_config(), database)
        except SystemExit as error:
            print(f"Sync stopped: {error}")
    handler = functools.partial(DashboardHandler, directory=DASHBOARD_DIR)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    url = f"http://localhost:{port}/"
    print(f"Dashboard on {url}, Ctrl+C stops it")
    if opens_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

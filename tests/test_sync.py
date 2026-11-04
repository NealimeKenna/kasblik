from datetime import datetime, timedelta, timezone

import pytest

import kasblik.sync
from kasblik.sync import last_sync_time, sync


def test_failing_trading212_still_records_the_bank_sync(database, monkeypatch):
    def refuse(config, database):
        raise SystemExit("Trading 212 /api/v0/equity/account/summary failed (401):")

    monkeypatch.setattr(kasblik.sync, "sync_trading212", refuse)
    with pytest.raises(SystemExit):
        sync({"trading212_api_key": "refused-key"}, database)
    assert datetime.now(timezone.utc) - last_sync_time(database) < timedelta(minutes=1)

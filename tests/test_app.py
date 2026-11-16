# ---------------------------------------------------------------------------
# Tests for the REST API: auth, since/until parsing, window filter, errors.
# Gmail is never called: santander.fetch_transactions is replaced per test.
# ---------------------------------------------------------------------------
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

import app as app_module
from santander import AuthenticationRequiredError

AUTH = {"Authorization": "Bearer test-token"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(app_module, "API_TOKEN", "test-token")
    return app_module.app.test_client()


@pytest.fixture
def fake_fetch(monkeypatch):
    class Fake:
        txs, unparsed, raises, calls = [], [], None, []

        def __call__(self, since_epoch=None, until_epoch=None, interactive=False):
            self.calls.append({"since_epoch": since_epoch, "until_epoch": until_epoch, "interactive": interactive})
            if self.raises:
                raise self.raises
            return self.txs, self.unparsed

    fake = Fake()
    fake.calls = []
    monkeypatch.setattr(app_module.santander, "fetch_transactions", fake)
    return fake


def _epoch(*args):
    return int(datetime(*args, tzinfo=timezone.utc).timestamp())


def test_health_is_open(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"ok": True}


def test_missing_token_401(client, fake_fetch):
    assert client.get("/transactions?since=2026-11-01").status_code == 401


def test_wrong_token_401(client, fake_fetch):
    resp = client.get("/transactions?since=2026-11-01", headers={"Authorization": "Bearer nope"})
    assert resp.status_code == 401


def test_non_ascii_token_401(client, fake_fetch):
    resp = client.get("/transactions?since=2026-11-01", headers={"Authorization": "Bearer tökén"})
    assert resp.status_code == 401


def test_api_token_unset_503(client, fake_fetch, monkeypatch):
    monkeypatch.setattr(app_module, "API_TOKEN", None)
    resp = client.get("/transactions?since=2026-11-01", headers={"Authorization": "Bearer None"})
    assert resp.status_code == 503
    assert fake_fetch.calls == []


def test_since_required_400(client, fake_fetch):
    assert client.get("/transactions", headers=AUTH).status_code == 400


def test_bad_since_400(client, fake_fetch):
    assert client.get("/transactions?since=yesterday", headers=AUTH).status_code == 400


def test_value_with_offset_400(client, fake_fetch):
    resp = client.get("/transactions?since=2026-11-01T00:00:00-06:00", headers=AUTH)
    assert resp.status_code == 400


def test_since_not_before_until_400(client, fake_fetch):
    resp = client.get("/transactions?since=2026-11-01&until=2026-11-01", headers=AUTH)
    assert resp.status_code == 400


def test_query_epochs_widened_by_one_day(client, fake_fetch):
    client.get("/transactions?since=2026-11-01&until=2026-11-11", headers=AUTH)
    assert fake_fetch.calls == [{
        "since_epoch": _epoch(2026, 10, 31),
        "until_epoch": _epoch(2026, 11, 12),
        "interactive": False,
    }]


def test_no_until_passes_none_and_returns_null(client, fake_fetch):
    resp = client.get("/transactions?since=2026-11-01", headers=AUTH)
    assert resp.status_code == 200
    assert fake_fetch.calls[0]["until_epoch"] is None
    body = resp.get_json()
    assert body["since"] == "2026-11-01T00:00:00"
    assert body["until"] is None


def test_filters_on_transaction_date_window(client, fake_fetch):
    fake_fetch.txs = [
        {"id": "a", "date": "2026-10-31T23:59:59"},
        {"id": "b", "date": "2026-11-01T00:00:00"},
        {"id": "c", "date": "2026-11-10T23:59:59"},
        {"id": "d", "date": "2026-11-11T00:00:00"},
    ]
    fake_fetch.unparsed = [{"id": "x", "subject": "s", "received_at": None}]
    body = client.get("/transactions?since=2026-11-01&until=2026-11-11", headers=AUTH).get_json()
    assert [t["id"] for t in body["transactions"]] == ["b", "c"]
    assert body["unparsed"] == [{"id": "x", "subject": "s", "received_at": None}]
    assert body["until"] == "2026-11-11T00:00:00"


def test_auth_required_error_503(client, fake_fetch):
    fake_fetch.raises = AuthenticationRequiredError("no token")
    resp = client.get("/transactions?since=2026-11-01", headers=AUTH)
    assert resp.status_code == 503
    assert "token.json" in resp.get_json()["error"]


def test_refresh_error_503(client, fake_fetch):
    fake_fetch.raises = RefreshError("revoked")
    assert client.get("/transactions?since=2026-11-01", headers=AUTH).status_code == 503


def test_http_error_502(client, fake_fetch):
    fake_fetch.raises = HttpError(resp=MagicMock(status=500, reason="x"), content=b"")
    assert client.get("/transactions?since=2026-11-01", headers=AUTH).status_code == 502


def test_api_token_empty_503(client, fake_fetch, monkeypatch):
    monkeypatch.setattr(app_module, "API_TOKEN", "")
    resp = client.get("/transactions?since=2026-11-01", headers={"Authorization": "Bearer "})
    assert resp.status_code == 503
    assert fake_fetch.calls == []


def _from_now(**delta) -> str:
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    return (now + timedelta(**delta)).isoformat()


def test_future_since_400(client, fake_fetch):
    resp = client.get(f"/transactions?since={_from_now(days=3)}", headers=AUTH)
    assert resp.status_code == 400
    assert "future" in resp.get_json()["error"]
    assert fake_fetch.calls == []


def test_future_until_400(client, fake_fetch):
    resp = client.get(f"/transactions?since=2026-11-01&until={_from_now(days=3)}", headers=AUTH)
    assert resp.status_code == 400
    assert "future" in resp.get_json()["error"]
    assert fake_fetch.calls == []


def test_far_future_until_400_not_500(client, fake_fetch):
    resp = client.get("/transactions?since=2026-11-01&until=9999-12-31", headers=AUTH)
    assert resp.status_code == 400
    assert fake_fetch.calls == []


def test_until_a_few_hours_ahead_is_tolerated(client, fake_fetch):
    """A client sending UTC 'now' (6h ahead of Mexico City) or with a fast clock must still work."""
    resp = client.get(f"/transactions?since=2026-11-01&until={_from_now(hours=6)}", headers=AUTH)
    assert resp.status_code == 200

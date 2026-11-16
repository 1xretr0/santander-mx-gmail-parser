# ---------------------------------------------------------------------------
# REST API: GET /transactions?since=&until= over the Santander Gmail fetcher.
# Plain WSGI app (`app:app`); all config comes from env vars via constants.py.
# ---------------------------------------------------------------------------
import hmac
import logging
from datetime import datetime, timedelta, timezone

from flask import Flask, jsonify, request
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

import santander
from constants import API_TOKEN, SERVER_PORT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

FUTURE_GRACE = timedelta(days=1)
REAUTH_MESSAGE = "Gmail re-authorization needed: run python santander.py locally and upload token.json"


def _error(message: str, status: int):
    return jsonify({"error": message}), status


def _authorized() -> bool:
    supplied = request.headers.get("Authorization", "")
    # Compare bytes: compare_digest raises TypeError on non-ASCII str.
    return hmac.compare_digest(supplied.encode(), f"Bearer {API_TOKEN}".encode())


def _parse_param(name: str) -> datetime | None:
    raw = request.args.get(name)
    if raw is None:
        return None
    value = datetime.fromisoformat(raw)
    if value.tzinfo is not None:
        raise ValueError(f"{name} must be Mexico City local time without a UTC offset")
    # The grace covers Mexico City being behind UTC and client clock skew.
    if value > datetime.now(timezone.utc).replace(tzinfo=None) + FUTURE_GRACE:
        raise ValueError(f"{name} is in the future")
    return value


def _epoch(value: datetime) -> int:
    return int(value.replace(tzinfo=timezone.utc).timestamp())


@app.route("/health")
def health():
    return jsonify({"ok": True})


@app.route("/transactions")
def transactions():
    if not API_TOKEN:
        return _error("API_TOKEN is not configured", 503)
    if not _authorized():
        return _error("Unauthorized", 401)

    try:
        since = _parse_param("since")
        until = _parse_param("until")
    except ValueError as e:
        return _error(f"Invalid since/until: {e}", 400)
    if since is None:
        return _error("since is required (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)", 400)
    if until is not None and since >= until:
        return _error("since must be before until", 400)

    # Gmail filters on receive time; widen by a day to cover the UTC offset and delivery lag.
    try:
        txs, unparsed = santander.fetch_transactions(
            since_epoch=_epoch(since - timedelta(days=1)),
            until_epoch=_epoch(until + timedelta(days=1)) if until else None,
            interactive=False,
        )
    except (santander.AuthenticationRequiredError, RefreshError):
        logger.exception("Gmail authentication failed")
        return _error(REAUTH_MESSAGE, 503)
    except HttpError:
        logger.exception("Gmail API request failed")
        return _error("Gmail API request failed", 502)

    in_window = [t for t in txs if since <= datetime.fromisoformat(t["date"]) < (until or datetime.max)]
    return jsonify({
        "since": since.isoformat(),
        "until": until.isoformat() if until else None,
        "transactions": in_window,
        "unparsed": unparsed,
    })


if __name__ == "__main__":
    app.run(port=SERVER_PORT)

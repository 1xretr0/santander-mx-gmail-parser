# santander-mx-gmail-parser Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A standalone, host-agnostic REST service that fetches Santander MX notification emails from Gmail and returns them as generic JSON transactions for a `since`/`until` window.

**Architecture:** Copy finance-tracker's `backend/banks/santander.py` with its parsers unchanged, and extend its fetch function to take an end bound, return generic dicts and report unparsed emails. A small Flask `app.py` adds a bearer-token check, parameter parsing, window filtering and error mapping. Config comes only from env vars / `.env` through `constants.py`. The same code runs on PythonAnywhere (WSGI), under gunicorn on any host, or in Docker.

**Tech Stack:** Python ≥3.11, Flask, google-api-python-client, google-auth-oauthlib, python-dotenv, gunicorn, pytest.

**Spec:** `docs/superpowers/specs/2026-11-11-santander-mx-gmail-parser-design.md`

Repo root: `~/Documents/swe/santander-mx-gmail-parser` (already `git init`-ed on `main`). Source of copied files: `FT=~/Documents/swe/finance-tracker`.

## Global Constraints
- Python ≥3.11; flat layout (`app.py`, `santander.py`, `constants.py` in the repo root; tests in `tests/`).
- Runtime deps exactly: `google-api-python-client==2.197.0`, `google-auth-httplib2==0.4.0`, `google-auth-oauthlib==1.4.0`, `flask==3.1.3`, `python-dotenv==1.0.1`, `gunicorn==23.0.0`. Dev: `-r requirements.txt` + `pytest==9.1.0`. No other deps.
- No host-specific code: no PythonAnywhere paths, no host detection. All config comes from env vars read in `constants.py` (`.env` is loaded by python-dotenv; real env vars win).
- Copied parser code stays byte-identical to finance-tracker except import lines (tabs indentation preserved). New files use 4-space indentation.
- No personal data in code, tests or docs. Use placeholders such as `example.com`, `1234`, `EXAMPLE STORE`.
- Flask debug mode is never enabled.
- `token.json`, `credentials.json` and `.env` are never committed and never copied into the Docker image.

## Review Focus
1. `since`/`until` with a UTC offset (`2026-11-01T00:00:00-06:00`) → `400`, not a naive/aware comparison `TypeError` 500. Tested in Task 3 (`test_value_with_offset_400`).
2. Non-ASCII bearer header (`Bearer tökén`) → `401`, not a `hmac.compare_digest` `TypeError` 500. Tested in Task 3 (`test_non_ascii_token_401`).
3. HTML-only email (no `text/plain` part) → listed in `unparsed`, not silently dropped. Tested in Task 2 (`test_message_without_plain_body_is_listed_in_unparsed`).
4. Revoked refresh token (`google.auth.exceptions.RefreshError`) → `503` re-auth message, not 500. Tested in Task 3 (`test_refresh_error_503`).
5. Transactions just around midnight at the window edges → included or excluded exactly on `since <= date < until`, with the Gmail query widened ±1 day. Tested in Task 3 (`test_filters_on_transaction_date_window`, `test_query_epochs_widened_by_one_day`).

---

### Task 1: Scaffold the repo and port the Santander module with its tests

**Files:**
- Create: `constants.py`, `santander.py` (copied), `tests/__init__.py`, `tests/conftest.py`, `requirements.txt`, `requirements-dev.txt`, `.gitignore`, `LICENSE` (copied)
- Copy into `tests/`: `test_santander_parser.py`, `test_santander_parser_gmail.py`, `test_extract_plain_body.py`, `test_santander_fetch.py`, `test_santander_auth.py`, `test_fixture_privacy.py`

**Interfaces:**
- Produces: module `constants` exposing every name `santander.py` imports, plus `API_TOKEN: str | None` and `SERVER_PORT: int`. Module `santander` with the finance-tracker API unchanged: `fetch_transactions(since_epoch=None, interactive=True) -> list[dict]`, `parse_transaction(str) -> dict | None`, `_authenticate(interactive=True)`, `AuthenticationRequiredError`, `_extract_plain_body`, `_get_header`.

- [ ] **Step 1: Copy files and rewrite imports**

```bash
FT=~/Documents/swe/finance-tracker
mkdir -p tests
cp $FT/backend/banks/santander.py $FT/LICENSE .
cp $FT/tests/{__init__,test_santander_parser,test_santander_parser_gmail,test_extract_plain_body,test_santander_fetch,test_santander_auth,test_fixture_privacy}.py tests/
sd 'import backend\.banks\.santander as santander' 'import santander' tests/*.py
sd 'from backend\.banks\.santander import' 'from santander import' tests/*.py
sd 'from backend\.constants import' 'from constants import' santander.py tests/*.py
```

- [ ] **Step 2: Write `constants.py`**

Copy these names verbatim from `$FT/backend/constants.py`: `BANK_SANTANDER`, `BANK_SANTANDER_LIKEU`, `BANK_SANTANDER_GOLD`, `CURRENCY_MXN`, `TX_TYPE_PURCHASE`, `TX_TYPE_TRANSFER`, `TX_TYPE_OUTGOING_TRANSFER`, `GMAIL_SCOPES`, `GMAIL_SERVICE_NAME`, `GMAIL_SERVICE_VERSION`, `GMAIL_USER_ID`, `GMAIL_MAX_RESULTS`, `DATE_FORMAT_TX`, `DEFAULT_TIME`, `MONTHS_ES`, `OAUTH_PORT`, and all `PATTERN_*`. Then add the env config:

```python
_ROOT = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.environ.get("ENV_FILE", os.path.join(_ROOT, ".env")))

API_TOKEN = os.environ.get("API_TOKEN")
TOKEN_FILE = os.environ.get("TOKEN_PATH") or os.path.join(_ROOT, "token.json")
CREDENTIALS_FILE = os.environ.get("CREDENTIALS_PATH") or os.path.join(_ROOT, "credentials.json")
GMAIL_LABEL_SANTANDER = os.environ.get("GMAIL_LABEL", "santander_notifications")
SERVER_PORT = int(os.environ.get("PORT") or 5000)
OAUTH_BIND_ADDR = os.environ.get("OAUTH_BIND_ADDR", "localhost")
```

- [ ] **Step 3: Write `tests/conftest.py`, requirements and `.gitignore`**

- `conftest.py`: set `os.environ["ENV_FILE"] = os.devnull`, then pop `API_TOKEN`, `TOKEN_PATH`, `CREDENTIALS_PATH`, `GMAIL_LABEL`, `PORT`, `OAUTH_BIND_ADDR` (same pattern as `$FT/tests/conftest.py`).
- Requirements: as in Global Constraints.
- `.gitignore`: `credentials.json`, `token.json`, `.env`, `data/`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.DS_Store`.

- [ ] **Step 4: Install and run the ported suite**

Run: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt && pytest tests/ -v`
Expected: all copied tests PASS (behavior unchanged; only imports moved).

- [ ] **Step 5: Commit**

```bash
git add .gitignore LICENSE constants.py santander.py requirements.txt requirements-dev.txt tests/
git commit -m "chore: port Santander Gmail fetcher and parsers from finance-tracker"
```

---

### Task 2: Generic output, `until` bound and unparsed reporting in `santander.py`

**Files:**
- Modify: `santander.py` (`fetch_transactions`; add `SOURCE`, `to_generic`, `__main__` block)
- Modify: `tests/test_santander_fetch.py`
- Create: `tests/test_to_generic.py`

**Interfaces:**
- Consumes: `parse_transaction`, `_extract_plain_body`, `_get_header`, `_authenticate` (Task 1).
- Produces:
  - `SOURCE = "santander_mx"`
  - `to_generic(tx: dict, msg_id: str) -> dict` (shape in the spec's mapping table)
  - `fetch_transactions(since_epoch: int | None = None, until_epoch: int | None = None, interactive: bool = False) -> tuple[list[dict], list[dict]]` returning `(generic transactions, unparsed)`, where each unparsed entry is `{"id": str, "subject": str, "received_at": str | None}`
  - exceptions from `_authenticate` / the Gmail client propagate unchanged

- [ ] **Step 1: Write failing `tests/test_to_generic.py`**

```python
def test_purchase_maps_to_negative_purchase():
    tx = {"bank": "SANTANDER LIKEU", "card_last4": "1234", "amount": 618.2, "currency": "MXN",
          "merchant": "EXAMPLE STORE", "date": "2026-06-15T15:01:07", "type": "purchase"}
    assert to_generic(tx, "m1") == {
        "id": "m1", "source": "santander_mx", "account": "SANTANDER LIKEU", "account_last4": "1234",
        "date": "2026-06-15T15:01:07", "amount": -618.2, "currency": "MXN",
        "type": "purchase", "description": "EXAMPLE STORE", "details": {}}

def test_incoming_transfer_is_positive_transfer_in():
    tx = {"bank": "SANTANDER", "account_last4": "1234", "amount": 500.0, "currency": "MXN",
          "sender_bank": "EXAMPLE BANK", "source_account": "5678", "tracking_key": "ABC123",
          "concept": "PAGO", "date": "2026-06-15T10:00:00", "type": "transfer"}
    g = to_generic(tx, "m2")
    assert (g["type"], g["amount"], g["account_last4"], g["description"]) == ("transfer_in", 500.0, "1234", "EXAMPLE BANK")
    assert g["details"] == {"sender_bank": "EXAMPLE BANK", "source_account": "5678",
                            "tracking_key": "ABC123", "concept": "PAGO"}

def test_outgoing_transfer_is_negative_transfer_out():
    tx = {"bank": "SANTANDER", "account_last4": "1234", "dest_account_last4": "9999",
          "dest_bank": "EXAMPLE BANK", "amount": 200.0, "currency": "MXN", "reference": "42",
          "date": "2026-06-15T11:00:00", "type": "outgoing_transfer"}
    g = to_generic(tx, "m3")
    assert (g["type"], g["amount"], g["description"]) == ("transfer_out", -200.0, "EXAMPLE BANK")
    assert g["details"] == {"dest_account_last4": "9999", "dest_bank": "EXAMPLE BANK", "reference": "42"}

def test_description_and_last4_none_when_absent():
    tx = {"bank": "SANTANDER", "account_last4": None, "dest_bank": None, "amount": 1.0,
          "currency": "MXN", "date": "2026-06-15T11:00:00", "type": "outgoing_transfer"}
    g = to_generic(tx, "m4")
    assert g["description"] is None and g["account_last4"] is None

def test_does_not_mutate_input():
    tx = {"bank": "SANTANDER LIKEU", "card_last4": "1234", "amount": 1.0, "currency": "MXN",
          "merchant": "EXAMPLE STORE", "date": "2026-06-15T15:01:07", "type": "purchase"}
    before = dict(tx)
    to_generic(tx, "m1")
    assert tx == before
```

- [ ] **Step 2: Update `tests/test_santander_fetch.py` (failing)**

- Every `transactions = fetch_transactions(...)` becomes `transactions, unparsed = fetch_transactions(...)`. Bare calls stay as they are.
- `TestSinceEpochQuery` adds:
  - `test_adds_before_filter_when_until_epoch_given`: `fetch_transactions(since_epoch=1700000000, until_epoch=1700100000)` → `"before:1700100000" in q`
  - `test_omits_before_filter_when_until_epoch_is_none`: `"before:" not in q`
- `TestInteractiveFlag`:
  - rename the default test to `test_defaults_to_non_interactive_authentication` → `calls == [False]`
  - change the forwarding test to pass `interactive=True` → `calls == [True]`
- `TestPagination` adds:
  - `test_returns_generic_transactions_with_message_id`: `transactions[0]["id"] == "m1"`, `["source"] == "santander_mx"`, `["amount"] == -618.2`
  - In `test_unparsable_message_is_skipped_and_later_pages_still_processed`, also assert `unparsed == [{"id": "m1", "subject": "test", "received_at": None}]`
  - `test_message_without_plain_body_is_listed_in_unparsed`: body `{"payload": {"mimeType": "text/html", "headers": [], "body": {"data": ""}}, "internalDate": "1700000000000"}` → `transactions == []`, `unparsed == [{"id": "m1", "subject": "", "received_at": "2023-11-14T22:13:20+00:00"}]`

Run: `pytest tests/test_to_generic.py tests/test_santander_fetch.py -v`
Expected: FAIL (`to_generic` not defined; tuple unpacking of a list).

- [ ] **Step 3: Implement in `santander.py`**

- **`to_generic`:** driven by a map `{TX_TYPE_PURCHASE: ("purchase", -1), TX_TYPE_TRANSFER: ("transfer_in", 1), TX_TYPE_OUTGOING_TRANSFER: ("transfer_out", -1)}`. `details` is every key except `bank, amount, currency, date, type, merchant, card_last4, account_last4`.
- **`fetch_transactions` query:** append ` before:{until_epoch}` when it is not `None`.
- **Unparsed messages:** an empty plain body or a `None` parse now appends `{"id": msg_ref["id"], "subject": _get_header(msg["payload"], "Subject"), "received_at": <internalDate ms → datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(), or None>}` to `unparsed`. The existing warning log is kept.
- **Return value:** `(transactions, unparsed)`, where each transaction is `to_generic(tx, msg_ref["id"])`. The existing per-tx log line still uses the raw `tx`.
- **Module end:** `if __name__ == "__main__": _authenticate(interactive=True); print(f"Token written to {TOKEN_FILE}")`.

- [ ] **Step 4: Run the full suite**

Run: `pytest tests/ -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add santander.py tests/test_to_generic.py tests/test_santander_fetch.py
git commit -m "feat: generic transaction output, until bound and unparsed reporting"
```

---

### Task 3: Flask API (`app.py`)

**Files:**
- Create: `app.py`, `tests/test_app.py`

**Interfaces:**
- Consumes:
  - `santander.fetch_transactions(since_epoch, until_epoch, interactive=False)` and `santander.AuthenticationRequiredError` (Task 2). Call it as a module attribute (`import santander`) so tests can monkeypatch it.
  - `constants.API_TOKEN` and `constants.SERVER_PORT`, imported by name into `app.py` so tests can monkeypatch `app.API_TOKEN`.
- Produces: WSGI object `app.app`; routes `GET /health` and `GET /transactions` as in the spec; `python app.py` runs `app.run(port=SERVER_PORT)` with debug off.

- [ ] **Step 1: Write failing `tests/test_app.py`**

Fixtures:
- `import app as app_module`
- `client` monkeypatches `app_module.API_TOKEN = "test-token"` and returns `app_module.app.test_client()`
- `fake_fetch` monkeypatches `app_module.santander.fetch_transactions` with a recorder that returns `(txs, unparsed)` set by the test
- `AUTH = {"Authorization": "Bearer test-token"}`

Tests (status codes / assertions):
- `test_health_is_open`: `GET /health` with no header → 200, `{"ok": True}`
- `test_missing_token_401`, `test_wrong_token_401` (`Bearer nope`), `test_non_ascii_token_401` (`Bearer tökén`)
- `test_api_token_unset_503`: `API_TOKEN = None`, valid-looking header → 503
- `test_since_required_400`
- `test_bad_since_400` (`since=yesterday`)
- `test_value_with_offset_400` (`since=2026-11-01T00:00:00-06:00`)
- `test_since_not_before_until_400` (`since=until=2026-11-01`)
- `test_query_epochs_widened_by_one_day`: `since=2026-11-01&until=2026-11-11` → fetch called with `since_epoch == int(datetime(2026, 10, 31, tzinfo=timezone.utc).timestamp())`, `until_epoch == int(datetime(2026, 11, 12, tzinfo=timezone.utc).timestamp())`, `interactive=False`
- `test_no_until_passes_none_and_returns_null`: `until_epoch is None`, response `"until": None`, `"since": "2026-11-01T00:00:00"`
- `test_filters_on_transaction_date_window`: fake txs with ids `a`..`d` and dates `2026-10-31T23:59:59`, `2026-11-01T00:00:00`, `2026-11-10T23:59:59`, `2026-11-11T00:00:00` → returned ids `["b", "c"]`. A fake unparsed list is passed through unchanged.
- `test_auth_required_error_503`: fetch raises `AuthenticationRequiredError` → 503, `"token.json"` in the error text
- `test_refresh_error_503`: fetch raises `google.auth.exceptions.RefreshError("revoked")` → 503
- `test_http_error_502`: fetch raises `googleapiclient.errors.HttpError(resp=MagicMock(status=500, reason="x"), content=b"")` → 502

Run: `pytest tests/test_app.py -v`
Expected: FAIL (`No module named 'app'`).

- [ ] **Step 2: Implement `app.py`**

- **`_authorized() -> bool`:** compare `request.headers.get("Authorization", "")` with `f"Bearer {API_TOKEN}"` using `hmac.compare_digest` on `.encode()` bytes. The `API_TOKEN is None` → 503 check runs first.
- **`_parse_param(name) -> datetime | None`:** returns `None` if the param is absent, uses `datetime.fromisoformat`, and raises `ValueError` if `tzinfo` is set.
- **Epoch conversion:** `int(d.replace(tzinfo=timezone.utc).timestamp())` on `since - timedelta(days=1)` / `until + timedelta(days=1)`.
- **Window filter:** `since <= datetime.fromisoformat(t["date"]) < until`. The upper bound is skipped when `until` is `None`.
- **Response:** `{"since": since.isoformat(), "until": until.isoformat() if until else None, "transactions": [...], "unparsed": [...]}`.
- **Errors:** every error body is `{"error": "<message>"}`. The 503 auth message reads: `"Gmail re-authorization needed: run python santander.py locally and upload token.json"`.

- [ ] **Step 3: Run the full suite**

Run: `pytest tests/ -v`
Expected: all PASS.

- [ ] **Step 4: Commit**

```bash
git add app.py tests/test_app.py
git commit -m "feat: add /transactions REST endpoint with bearer auth"
```

---

### Task 4: Deployment files, README, end-to-end check

**Files:**
- Create: `Dockerfile`, `.dockerignore`, `.env.example`, `README.md`

**Interfaces:**
- Consumes: `app:app`, `python santander.py` (Tasks 2–3), and the env vars from `constants.py` (Task 1).

- [ ] **Step 1: Write `Dockerfile` and `.dockerignore`**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --uid 1000 --create-home app && mkdir -p /data && chown app /data
USER app
ENV PORT=5000 TOKEN_PATH=/data/token.json
EXPOSE 5000
CMD ["sh", "-c", "exec gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 300"]
```

`.dockerignore`: `.git`, `.venv`, `.env`, `token.json`, `credentials.json`, `data/`, `__pycache__`, `.pytest_cache`.

- [ ] **Step 2: Write `.env.example`**

One commented line per variable in the spec's config table. Use `API_TOKEN=change-me` and add the hint `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

- [ ] **Step 3: Write `README.md`**

Sections, in order:
1. What it is, plus the API contract and response example (copied from the spec, including the "Known limit").
2. Gmail setup: Google Cloud project, Gmail API, a Desktop OAuth client saved as `credentials.json`, and a Gmail filter applying the `santander_notifications` label.
3. One-time `python santander.py` → `token.json`.
4. Configuration table.
5. Run locally: `python app.py`.
6. Run anywhere: `gunicorn app:app`.
7. Docker: `docker build -t santander-mx-gmail-parser .`, then `docker run -e API_TOKEN=… -v "$PWD/data:/data" -p 5000:5000 santander-mx-gmail-parser`, with `token.json` placed in `./data`, which must be writable by uid 1000.
8. "My setup: PythonAnywhere", described as what the author uses for simplicity, not a requirement:
   - clone, then `mkvirtualenv` + `pip install -r requirements.txt`
   - create a manual-config web app whose WSGI file sets `os.environ[...]` and does `from app import app as application`
   - upload `token.json`, then Reload
   - update with `git pull` + Reload
9. Calling it: `curl -H "Authorization: Bearer $API_TOKEN" "https://example.com/transactions?since=2026-11-01"`.

- [ ] **Step 4: End-to-end check against real Gmail**

Run:
```bash
cp ~/Documents/swe/finance-tracker/token.json .
export API_TOKEN=local-test; python app.py
```
Then, from another shell:
```bash
curl -s localhost:5000/health
curl -s -o /dev/null -w '%{http_code}\n' localhost:5000/transactions?since=2026-11-01
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer local-test" localhost:5000/transactions
curl -s -H "Authorization: Bearer local-test" "localhost:5000/transactions?since=<7 days ago>" | jq '.transactions | length'
```
Expected:
- `{"ok":true}`
- `401`
- `400`
- a count equal to `sqlite3 ~/Documents/swe/finance-tracker/backend/db/finance_tracker.db "select count(*) from transactions where bank like 'SANTANDER%' and date >= '<same date>'"`. Any gap must be explained by finance-tracker's ignored internal transfers.

- [ ] **Step 5: Docker check**

Run: `mkdir -p data && cp token.json data/ && docker build -t santander-mx-gmail-parser . && docker run --rm -e API_TOKEN=local-test -v "$PWD/data:/data" -p 5000:5000 santander-mx-gmail-parser`, then repeat the `/health` and authenticated curl.
Expected: same responses as Step 4.

- [ ] **Step 6: Commit**

```bash
git add Dockerfile .dockerignore .env.example README.md
git status   # confirm token.json / data/ are NOT staged
git commit -m "docs: README, Docker and env example for host-agnostic deployment"
```

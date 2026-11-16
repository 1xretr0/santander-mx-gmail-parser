# santander-mx-gmail-parser — design

## Context
finance-tracker's `backend/banks/santander.py` (Gmail fetch + email parsers) is useful outside finance-tracker. A separate self-hosted finance app ("Sure", Docker) needs Santander MX transactions for a time window. This repo is a **copy** of that logic, exposed as a small standalone REST service. finance-tracker is not changed and keeps its own copy. The importer on the Sure side is out of scope: this project delivers the service and a documented JSON contract.

Load: 1–5 calls per day.

## Decisions
- **Santander-only.** Every transaction carries `source: "santander_mx"`, so another bank can be added later without breaking clients.
- **Plain git repo.** No PyPI package.
- **Host-agnostic.** A standard WSGI app (`app:app`) configured only through env vars / `.env`. It runs on PythonAnywhere, any VPS (`gunicorn app:app`) or Docker without code changes. The README says the owner uses PythonAnywhere for simplicity and documents it as one example, not a requirement.
- **Auth.** One shared bearer token compared in constant time. No per-IP lockout, because a long random token already makes guessing impractical.
- **No internal-transfer filtering.** That is a client concern.

## API contract
`GET /health` → `200 {"ok": true}`, no auth.

`GET /transactions?since=<iso>&until=<iso>`
- **Auth.** `Authorization: Bearer <API_TOKEN>`, compared as UTF-8 bytes with `hmac.compare_digest`, so non-ASCII header values get a 401 rather than a crash. `API_TOKEN` unset → `503` on every request (fail closed).
- **`since`.** Required.
- **`until`.** Optional and exclusive. If omitted there is no upper bound and the response has `"until": null`.
- **Parsing.** Both values are parsed with `datetime.fromisoformat` (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS`) and treated as Mexico City local time with no offset, the same as parsed transaction dates. A value with an offset → `400`.
- **Gmail query.** `label:<GMAIL_LABEL> after:<epoch(since − 1 day)> [before:<epoch(until + 1 day)>]`, where the epoch treats the naive datetime as UTC. The ±1 day covers the UTC−6 offset and email delivery lag.
- **Filtering.** Transactions are filtered precisely on their parsed `date`: `since <= date < until`.
- **Errors.**
  - `400`: `since` missing, unparseable `since`/`until`, a value with an offset, a value more than a day in the future (the grace covers Mexico City being behind UTC and client clock skew), `since >= until`
  - `401`: missing or wrong token
  - `503`: Gmail token missing or not refreshable (`AuthenticationRequiredError`, or `google.auth.exceptions.RefreshError` such as a revoked token). The body says to re-authorize locally and upload `token.json`.
  - `502`: `googleapiclient.errors.HttpError`

### Response
```json
{
  "since": "2026-11-01T00:00:00",
  "until": "2026-11-11T00:00:00",
  "transactions": [{
    "id": "<gmail message id>",
    "source": "santander_mx",
    "account": "SANTANDER LIKEU",
    "account_last4": "1234",
    "date": "2026-11-03T14:32:05",
    "amount": 1250.0,
    "currency": "MXN",
    "type": "purchase",
    "description": "EXAMPLE STORE",
    "details": {}
  }],
  "unparsed": [{"id": "<gmail message id>", "subject": "...", "received_at": "2026-11-04T15:10:00+00:00"}]
}
```

### Mapping from the parser dict (`to_generic`)
| Generic field | From |
|---|---|
| `id` | Gmail message id. Stable across calls, so clients dedupe on it. |
| `source` | constant `"santander_mx"` |
| `account` | `bank` |
| `account_last4` | `card_last4`, else `account_last4`, else `null` |
| `date`, `currency` | unchanged |
| `type` | `purchase` → `purchase` · `transfer` → `transfer_in` · `outgoing_transfer` → `transfer_out` |
| `amount` | unchanged; always positive, the `type` carries the direction |
| `description` | `merchant`, else `sender_bank`, else `dest_bank`, else `null` |
| `details` | every other parser key, untouched (`sender_bank`, `dest_bank`, `dest_account_last4`, `source_account`, `tracking_key`, `concept`, `reference`) |

### `unparsed` entries
`unparsed` lists every message in the queried window the service could not turn into a transaction: either no `text/plain` body, or no parser matched. Each entry has:
- `id`
- `subject` (the `Subject` header, `""` if absent)
- `received_at` (Gmail `internalDate` as a UTC ISO datetime, `null` if absent)

It is not filtered by `since`/`until`, because there is no transaction date to filter on.

### Known limit
`id` is per email. If Santander ever sends two different emails for the same movement, they appear as two transactions. Clients that need stronger dedupe can key on `details.reference` / `details.tracking_key`.

## Components
- **`santander.py`**
  - The finance-tracker module copied verbatim. Only its constants import changes.
  - `fetch_transactions(since_epoch, until_epoch=None, interactive=False) -> tuple[list[dict], list[dict]]` returns `(generic transactions, unparsed)`.
  - New `to_generic(tx, msg_id)`.
  - `python santander.py` runs the one-time interactive OAuth that writes `token.json`.
- **`constants.py`**: the constants `santander.py` needs, plus env config.
- **`app.py`**: Flask `app`, the bearer check, param parsing, the window filter and error mapping. Knows nothing Santander-specific beyond calling `santander.fetch_transactions`.

## Config (env vars or `.env`; real env vars win)
| Variable | Default | Notes |
|---|---|---|
| `API_TOKEN` | none | Required. |
| `TOKEN_PATH` | `token.json` in the repo root | Must be writable, because refreshed tokens are saved back. |
| `CREDENTIALS_PATH` | `credentials.json` in the repo root | Only needed for the laptop OAuth. |
| `GMAIL_LABEL` | `santander_notifications` | |
| `PORT` | `5000` | |
| `OAUTH_BIND_ADDR` | `localhost` | |
| `ENV_FILE` | `.env` in the repo root | Points at a different file. |

## Gmail auth
Gmail OAuth runs once on a machine with a browser: `python santander.py` writes `token.json`, which is then copied to the host. The server only ever calls `_authenticate(interactive=False)`, which refreshes the token or fails with 503. It never opens a browser.

## Deployment
- `requirements.txt` includes gunicorn.
- A Dockerfile (python:3.12-slim, non-root) runs `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1`.
- The README covers the generic run, Docker, and a "My setup: PythonAnywhere" section: virtualenv, manual-config web app, a WSGI file that sets env vars and does `from app import app as application`, upload `token.json`, and update with `git pull` + Reload.

## Testing
- Copied finance-tracker tests: the parsers, Gmail-payload parsing, plain-body extraction, fetch and auth tests, plus the fixture-privacy test. Their imports are rewritten, and the fetch tests are adapted to the new return shape.
- New tests: `to_generic`, `before:` in the query, unparsed collection, and `app.py` (auth, params, window filter, error mapping), all with Gmail mocked.

## Out of scope
Sure importer, per-IP lockout, caching, rate limiting, PyPI packaging, CI, auto-deploy webhook, multi-bank registry, any change to finance-tracker.

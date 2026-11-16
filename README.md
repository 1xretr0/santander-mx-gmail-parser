# santander-mx-gmail-parser

A small self-hosted REST service that reads Santander México notification emails from your Gmail, parses them, and returns the transactions as generic JSON for a time window. Any client (a finance app, a script, a spreadsheet importer) can consume it.

It is a plain WSGI app (`app:app`) configured only through environment variables, so it runs on any Python host, VPS or Docker without code changes. (I run mine on PythonAnywhere for simplicity; see [My setup](#my-setup-pythonanywhere).)

## API

### `GET /health`
No auth. Returns `{"ok": true}`.

### `GET /transactions?since=<date>&until=<date>`
Requires `Authorization: Bearer <API_TOKEN>`.

| Param | Required | Format | Meaning |
|---|---|---|---|
| `since` | yes | `YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS` | Inclusive start |
| `until` | no | same | Exclusive end; omitted = no upper bound |

Both are Mexico City local time, without a UTC offset (the same clock as the transaction dates). Transactions are filtered on their own `date`.

```json
{
  "since": "2026-11-01T00:00:00",
  "until": "2026-11-11T00:00:00",
  "transactions": [{
    "id": "18c2f0a9b1e3d4c5",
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
  "unparsed": [{"id": "18c2f0a9b1e3d4c6", "subject": "...", "received_at": "2026-11-04T15:10:00+00:00"}]
}
```

| Field | Meaning |
|---|---|
| `id` | Gmail message id. Stable across calls, so dedupe on it when windows overlap. |
| `source` | Always `santander_mx`. |
| `account` | `SANTANDER` (debit account), `SANTANDER LIKEU` or `SANTANDER GOLD` (cards). |
| `account_last4` | Last 4 digits of the card or account, or `null`. |
| `amount` | Always positive. The direction is carried by `type`. |
| `type` | `purchase` (money out), `transfer_in` (money in) or `transfer_out` (money out). |
| `description` | Merchant for purchases, the other bank for transfers, or `null`. |
| `details` | Remaining bank-specific fields, as parsed: `sender_bank`, `source_account`, `tracking_key`, `concept`, `dest_bank`, `dest_account_last4`, `reference`. |
| `unparsed` | Emails in the queried range that could not be turned into a transaction (unknown format, or no plain-text body). Not filtered by date. |

Errors (body `{"error": "..."}`):

| Status | When |
|---|---|
| `400` | `since` missing, unparseable date, a date with a UTC offset, a date more than a day in the future, `since >= until` |
| `401` | Missing or wrong bearer token |
| `502` | The Gmail API request failed |
| `503` | `API_TOKEN` is not configured, or the Gmail token is missing/expired/revoked: re-run the [one-time authorization](#3-authorize-gmail-once) and upload `token.json` |

Known limit: `id` is per email. If Santander ever sends two different emails for the same movement, they show up as two transactions; if you need stronger dedupe, key on `details.reference` / `details.tracking_key`.

Internal transfers between your own accounts are **not** filtered; that is up to the client.

Example:

```bash
curl -H "Authorization: Bearer $API_TOKEN" "https://example.com/transactions?since=2026-11-01"
```

## Setup

### 1. Install

Python 3.11+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then set API_TOKEN
```

### 2. Gmail

1. Create a project in the [Google Cloud console](https://console.cloud.google.com/) and enable the **Gmail API**.
2. Create an OAuth client ID of type **Desktop app** and download the JSON as `credentials.json` into the repo root (or set `CREDENTIALS_PATH`).
3. Configure the OAuth consent screen (add yourself as a user) and set its publishing status to **"In production"**. A consent screen left in "Testing" makes refresh tokens expire after 7 days. Google verification is not needed for personal use; you will see an "unverified app" warning once.
4. In Gmail, create a label `santander_notifications` (or set `GMAIL_LABEL`) and a filter that applies it to mail from `santander@envio.santander.com.mx` and `notificaciones@notificaciones.santander.com.mx`.

Only the read-only scope (`gmail.readonly`) is requested, and only messages carrying that label are read.

### 3. Authorize Gmail once

On a machine with a browser:

```bash
python santander.py
```

This writes `token.json`. Copy it to wherever the service runs (`TOKEN_PATH`). The server itself never opens a browser: it only refreshes the token, and returns `503` if that is no longer possible. The token file must be writable, because refreshed tokens are saved back.

## Configuration

Environment variables, or a `.env` file in the repo root (real environment variables win):

| Variable | Default | Notes |
|---|---|---|
| `API_TOKEN` | none | Required. Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Never commit it. |
| `TOKEN_PATH` | `token.json` in the repo root | Gmail OAuth token; must be writable. |
| `CREDENTIALS_PATH` | `credentials.json` in the repo root | Only needed for `python santander.py`. |
| `GMAIL_LABEL` | `santander_notifications` | Label your Gmail filter applies. |
| `PORT` | `5000` | For `python app.py` and Docker. |
| `OAUTH_BIND_ADDR` | `localhost` | Bind address of the one-time OAuth callback (port 8765). |
| `ENV_FILE` | `.env` in the repo root | Load a different env file. |

## Running

Local development:

```bash
python app.py
```

Any host, with gunicorn (put HTTPS in front of it; the bearer token travels in a header):

```bash
gunicorn app:app --bind 127.0.0.1:5000 --workers 1 --timeout 300
```

The long timeout is because a wide date range means many Gmail requests inside one HTTP request.

Docker:

```bash
docker build -t santander-mx-gmail-parser .
mkdir -p data && cp token.json data/          # ./data must be writable by uid 1000
docker run -d --name santander-mx-gmail-parser \
  -e API_TOKEN=... -v "$PWD/data:/data" -p 127.0.0.1:5000:5000 \
  santander-mx-gmail-parser
```

The image reads the token from `/data/token.json` and never contains `token.json`, `credentials.json` or `.env`.

## My setup: PythonAnywhere

This is just what I use because it is simple; nothing in the code depends on it.

1. Clone the repo in a Bash console, then create a virtualenv and install: `mkvirtualenv --python=python3.12 santander && pip install -r requirements.txt`.
2. Upload `token.json` to the repo root (or anywhere, and set `TOKEN_PATH`).
3. In the **Web** tab, add a web app with **Manual configuration**, point it at the virtualenv, and edit its WSGI file:

   ```python
   import os, sys
   sys.path.insert(0, "/home/<user>/santander-mx-gmail-parser")
   os.environ["API_TOKEN"] = "..."            # or put it in the repo's .env
   from app import app as application
   ```

4. Reload the web app. PythonAnywhere serves it over HTTPS.

Updating: `git pull` in the checkout, then **Reload** in the Web tab.

## Development

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

Tests never call Gmail. Test fixtures must not contain personal data: use placeholders such as `example.com` and `1234`.

The parsers in `santander.py` are kept identical to finance-tracker's `backend/banks/santander.py`, so fixes can be copied between the two.

## License

MIT, see [LICENSE](LICENSE).

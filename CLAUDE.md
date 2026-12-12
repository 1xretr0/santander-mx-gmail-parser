# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # includes requirements.txt + pytest
pytest tests/ -v
pytest tests/test_santander_parser.py::TestPurchaseParser::test_parses_amount -v   # single test
python app.py                          # dev server on $PORT (default 5000)
gunicorn app:app --bind 127.0.0.1:5000 --workers 1 --timeout 300
python santander.py                    # one-time interactive Gmail OAuth -> writes token.json
```

No linter or formatter is configured. Python 3.11+ (Docker image uses 3.12).

## Architecture

Self-hosted REST service: `GET /transactions?since=&until=` (bearer auth) reads Santander MX notification emails from a Gmail label, parses them, and returns generic JSON. `GET /health` is unauthenticated. README.md documents the API contract and deployment; `docs/superpowers/specs/` has the design rationale.

Three modules, flat layout:
- `constants.py`: loads `.env` (real env vars win; `ENV_FILE` overrides the path), exposes all config (`API_TOKEN`, `TOKEN_PATH`, `GMAIL_LABEL`, `PORT`, ...) plus the parser dispatch patterns, bank/type identifiers and Spanish month map.
- `santander.py`: everything Gmail-related. `fetch_transactions()` builds the query `label:<label> after:<epoch> before:<epoch>`, pages through results, and per message runs `_extract_plain_body` -> `parse_transaction` -> `to_generic`. Messages that fail to parse (or throw) go into the `unparsed` list instead of failing the request. `_authenticate(interactive=False)` only refreshes a token and raises `AuthenticationRequiredError`; only `python santander.py` runs the browser OAuth flow.
- `app.py`: Flask routes. Maps `AuthenticationRequiredError`/`RefreshError` -> 503, `HttpError` -> 502, bad params -> 400, empty `API_TOKEN` -> 503 (fail closed).

Non-obvious behaviours that span files:
- Two-layer parsing: `parse_transaction` dispatches on lowercase signature strings in `constants.py` (`PATTERN_*`), in a fixed order, falling through to the field-style `_parse_purchase`. Each `_parse_*` returns a bank-specific dict (types `purchase`/`transfer`/`outgoing_transfer`); `to_generic` converts it to the client shape (`transfer_in`/`transfer_out`, amount stays positive and the type carries the direction, non-core keys moved into `details`). Adding an email format means adding a `PATTERN_*` constant, a `_parse_*` function, a dispatch branch, and a `_GENERIC_TYPES` entry if the type is new.
- Time handling: `since`/`until` and parsed transaction dates are naive Mexico City local time. Gmail filters on receive time (epoch), so `app.py` widens the Gmail query by +/-1 day (treating naive values as UTC) and then filters precisely on the parsed `date` (`since <= date < until`). `unparsed` is not date-filtered.
- `santander.py` uses tab indentation, while `app.py`/`constants.py` use 4 spaces.

## Testing notes

- Gmail is never called. `test_app.py` monkeypatches `app_module.santander.fetch_transactions` and `app_module.API_TOKEN`; `test_santander_fetch.py` fakes the Gmail `users().messages()` resource.
- `tests/conftest.py` pins `ENV_FILE=/dev/null` and clears config env vars before `constants` is imported, so a developer's real `.env` never leaks into tests. Preserve this when adding config variables (add them to `CONFIG_ENV_VARS`).
- `test_env_example.py` requires `.env.example` to contain a bare `API_TOKEN=` line; `test_fixture_privacy.py` fails if Gmail payload fixtures contain real emails/names. Fixtures must use placeholders (`example.com`, `1234`).
- Never commit `token.json`, `credentials.json`, `.env` or `data/` (gitignored).

# New Purchase Email Formats Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Parse the two new Santander purchase email layouts correctly (single-line narrative merchant; `$$` amount with spaced date in the field-style layout).

**Architecture:** Loosen two existing regexes in `santander.py` (`_parse_purchase_narrative` merchant, `_parse_purchase` amount and date). No new dispatch pattern, parser or transaction type.

**Tech Stack:** Python 3.11+, `re`, pytest. Run with `.venv/bin/python -m pytest`.

**Spec:** `docs/superpowers/specs/2026-12-11-new-purchase-email-formats-design.md`

## Global Constraints

- `santander.py` uses **tab** indentation; tests use 4 spaces.
- Fixtures use placeholders only (`example.com`, card `1234`, merchants like `EXAMPLE STORE`); never copy real names/emails from `tests/*.eml`. `tests/test_fixture_privacy.py` must keep passing.
- Do not commit the untracked `tests/FW_*.eml` files.
- Cashback amount is out of scope.

## Review Focus

- Field-style `$$` amount with thousands separator (`$$1,234.56`) parses as 1234.56. (Task 2)
- Field-style amount still parses with a single `$`, and date still parses without spaces/comma. (Task 2)
- The `$$7.78 ... cashback` sentence earlier in the email is not mistaken for the amount (amount stays anchored to `Monto:`). (Task 2)
- Narrative merchant containing the word "con" (e.g. `CAFE CON LECHE`) is captured whole. (Task 1)
- Narrative merchant wrapped across lines (existing fixture) still parses. (Task 1)

---

### Task 1: Narrative purchase, single-line merchant

**Files:**
- Modify: `santander.py` (`_parse_purchase_narrative`, merchant regex, ~line 257)
- Test: `tests/test_santander_parser.py`

**Interfaces:**
- Consumes: `parse_transaction(plain_text: str) -> dict | None` (unchanged).
- Produces: nothing new.

- [ ] **Step 1: Write the failing tests** in `tests/test_santander_parser.py`, after `TestPurchaseNarrativeParser`. Add module constant `PURCHASE_NARRATIVE_SINGLE_LINE_EMAIL` with this body:
  `Te informamos que se ha realizado una compra en el comercio EXAMPLE STORE con tu tarjeta de TDC terminación **1234, por un monto de $594.25 MXN.\n\nEl 11/12/2026 a las 18:05:28 hrs.\n`
  and `PURCHASE_NARRATIVE_CON_EMAIL` identical except merchant `CAFE CON LECHE`. Add class `TestPurchaseNarrativeSingleLine` with tests asserting for the first fixture: `merchant == "EXAMPLE STORE"`, `amount == 594.25`, `card_last4 == "1234"`, `date == "2026-12-11T18:05:28"`, `type == "purchase"`, `bank == BANK_SANTANDER_LIKEU`; and for the second: `merchant == "CAFE CON LECHE"`.

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_santander_parser.py::TestPurchaseNarrativeSingleLine -v`
Expected: merchant tests FAIL (merchant contains `con tu tarjeta ...`); others pass.

- [ ] **Step 3: Change the merchant regex** in `_parse_purchase_narrative` to capture non-greedily up to `\s+con\s+tu\s+tarjeta` (so a line break inside the phrase still matches), with flags `re.IGNORECASE | re.DOTALL`: `rf"{PATTERN_PURCHASE_NARRATIVE}\s+(.+?)\s+con\s+tu\s+tarjeta"`. Same style as `_parse_unique_points_purchase`.

- [ ] **Step 4: Run the full suite**

Run: `.venv/bin/python -m pytest tests/ -v`
Expected: all PASS, including the existing wrapped-merchant narrative tests.

- [ ] **Step 5: Commit**

```bash
git add santander.py tests/test_santander_parser.py docs/superpowers/specs/2026-12-11-new-purchase-email-formats-design.md docs/superpowers/plans/2026-12-11-new-purchase-email-formats.md
git commit -m "fix: capture narrative purchase merchant when the sentence is on one line"
```

### Task 2: Field-style purchase, `$$` amount and spaced date

**Files:**
- Modify: `santander.py` (`_parse_purchase`, amount and date regexes, ~lines 229-233, and the `date_str` assembly at ~241)
- Test: `tests/test_santander_parser.py`

**Interfaces:**
- Consumes: `parse_transaction` (unchanged); a body falls through to `_parse_purchase` when no dispatch pattern matches.
- Produces: nothing new.

- [ ] **Step 1: Write the failing tests** in `tests/test_santander_parser.py`, after `TestPurchaseParser`. Add constant `PURCHASE_CASHBACK_EMAIL`:
  ```
  EXAMPLE, esta compra podría darte hasta $$7.78 MXN de cashback en tu cuenta Santander.

  Te informamos que se autorizó una compra con tu tarjeta de crédito terminación: 1234.

  Detalle de la operación

  Monto:

  $$155.60 MXN

  Comercio:

  EXAMPLE STORE # 1577

  Fecha y hora:

  11 / 12 / 2026, 18:13:58 hrs.
  ```
  Add class `TestPurchaseCashbackParser` asserting: `amount == 155.60` (not 7.78), `merchant == "EXAMPLE STORE # 1577"`, `card_last4 == "1234"`, `date == "2026-12-11T18:13:58"`, `type == "purchase"`, `bank == BANK_SANTANDER_LIKEU`. Add `test_double_dollar_with_thousands`: same body with `$$1,234.56 MXN` gives `amount == 1234.56`. Existing `PURCHASE_EMAIL` tests already pin the single-`$`, no-space date case.

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_santander_parser.py::TestPurchaseCashbackParser -v`
Expected: FAIL (`parse_transaction` returns `None`).

- [ ] **Step 3: Loosen `_parse_purchase` regexes.** Amount: `Monto:\s*\$+([0-9,]+\.\d{2})\s*(MXN)?` (still anchored to `Monto:`). Date: `Fecha y hora:\s*(\d{2})\s*/\s*(\d{2})\s*/\s*(\d{4}),?\s+(\d{2}:\d{2}:\d{2})`, and build `date_str` as `f"{d}/{m}/{y} {time}"` from the four groups so `DATE_FORMAT_TX` still applies.

- [ ] **Step 4: Run the full suite**

Run: `.venv/bin/python -m pytest tests/ -v`
Expected: all PASS.

- [ ] **Step 5: Sanity-check the real emails** (not committed, local only)

Run a one-off script with `.venv/bin/python -I` that loads each `tests/FW_*.eml` text/plain body via `email` (`policy.default`) and prints `santander.parse_transaction(body)`.
Expected: each prints a purchase dict with bank `SANTANDER LIKEU`, a clean merchant (no trailing sentence text or newline), and a plausible amount, date and card last4.

- [ ] **Step 6: Commit**

```bash
git add santander.py tests/test_santander_parser.py
git commit -m "feat: parse field-style purchase emails with \$\$ amount and spaced date"
```

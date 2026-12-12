# Parse two new Santander purchase email formats

## Intent
Two new Santander MX notification layouts arrived. Purchases in them must show up in `/transactions` with correct data instead of being mislabelled or dropped into `unparsed`.

## Findings (current parser on the real emails)
1. "Pago/Compra con Tarjeta Santander" (single-line sentence): dispatches to `_parse_purchase_narrative`, but the whole sentence is on one line, so `merchant` captures everything after `una compra en el comercio` (`EXAMPLE STORE con tu tarjeta de TDC terminación **1234, por un monto de $594.25 MXN.`). Amount, card and date are already correct. Existing fixture hard-wraps the sentence, which hid this.
2. "Tu compra ha sido registrada" (LikeU cashback): field-style layout, but `_parse_purchase` returns `None` because the amount is `$$155.60` and the date is `11 / 12 / 2026, 18:13:58 hrs.` (illustrative values).

## Goals
- Both emails parse to the right merchant, amount, card last4, date/time, type `purchase`.
- Existing wrapped/field-style formats keep parsing.

## Non-goals
- Cashback amount extraction (not requested).
- New dispatch pattern, new `_parse_*` function, new transaction type.
- Committing the real `.eml` files (they contain a real name/email).

## Approaches
- **A (chosen): loosen existing regexes.** Narrative merchant stops at `con\s+tu\s+tarjeta` (DOTALL, non-greedy, like the Unique Points regex); field-style amount accepts `\$+`; field-style date accepts optional spaces around `/` and an optional comma before the time. Smallest change, no dispatch changes.
- B: new `PATTERN_*` + `_parse_*` for the cashback email. Duplicates `_parse_purchase`; rejected.
- C: normalise the body (collapse whitespace, strip `$$`) before parsing. Touches every parser; riskier; rejected.

## Constraints
- `santander.py` uses tab indentation.
- Test fixtures must use placeholders (`example.com`, `1234`); `test_fixture_privacy.py` enforces this.

## Testing
One test class per new format with placeholder fixtures (single-line narrative; `$$` + spaced date field-style), plus the full existing suite.

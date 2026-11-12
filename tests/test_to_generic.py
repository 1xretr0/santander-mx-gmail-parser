# ---------------------------------------------------------------------------
# Tests for to_generic: parser dict -> client-facing generic transaction.
# ---------------------------------------------------------------------------
from santander import to_generic


def test_purchase_maps_to_positive_purchase():
    tx = {"bank": "SANTANDER LIKEU", "card_last4": "1234", "amount": 618.2, "currency": "MXN",
          "merchant": "EXAMPLE STORE", "date": "2026-06-15T15:01:07", "type": "purchase"}
    assert to_generic(tx, "m1") == {
        "id": "m1", "source": "santander_mx", "account": "SANTANDER LIKEU", "account_last4": "1234",
        "date": "2026-06-15T15:01:07", "amount": 618.2, "currency": "MXN",
        "type": "purchase", "description": "EXAMPLE STORE", "details": {}}


def test_incoming_transfer_is_transfer_in():
    tx = {"bank": "SANTANDER", "account_last4": "1234", "amount": 500.0, "currency": "MXN",
          "sender_bank": "EXAMPLE BANK", "source_account": "5678", "tracking_key": "ABC123",
          "concept": "PAGO", "date": "2026-06-15T10:00:00", "type": "transfer"}
    g = to_generic(tx, "m2")
    assert (g["type"], g["amount"], g["account_last4"], g["description"]) == ("transfer_in", 500.0, "1234", "EXAMPLE BANK")
    assert g["details"] == {"sender_bank": "EXAMPLE BANK", "source_account": "5678",
                            "tracking_key": "ABC123", "concept": "PAGO"}


def test_outgoing_transfer_is_transfer_out_with_positive_amount():
    tx = {"bank": "SANTANDER", "account_last4": "1234", "dest_account_last4": "9999",
          "dest_bank": "EXAMPLE BANK", "amount": 200.0, "currency": "MXN", "reference": "42",
          "date": "2026-06-15T11:00:00", "type": "outgoing_transfer"}
    g = to_generic(tx, "m3")
    assert (g["type"], g["amount"], g["description"]) == ("transfer_out", 200.0, "EXAMPLE BANK")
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

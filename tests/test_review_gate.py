"""Receipts that look fine at first sight but must never be accepted with the wrong values.

Each case was accepted by an earlier version of the rules. The right value is fine too, as long as a
wrong one is not accepted.
"""

import datetime as dt

import pytest
from conftest import lines

from receipt_reader.config import Settings
from receipt_reader.pipeline import interpret

TODAY = dt.date(2026, 12, 24)
HEADER = ("BOOK TALK SDN BHD", "81100 JOHOR BAHRU", "Date: 25/12/2018 8:13 PM")


def read(*texts):
    return interpret("r", lines(*texts), Settings(), today=TODAY)


def test_the_plain_version_is_accepted():
    result = read(*HEADER, "PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00")
    assert not result.review_required, result.review_reasons


@pytest.mark.parametrize(
    ("body", "right"),
    [
        (("Total|21.65", "Tip|4.00", "Grand Total|25.65"), 25.65),
        (("Total|10.00", "VAT|2.00", "To Pay|12.00", "Card|12.00"), 12.0),
        (("Total|10.00", "Coupon|-2.00", "Balance|8.00", "Cash|8.00"), 8.0),
        (("Total|10.00", "Discount|2.00", "Cash|8.00"), 8.0),
        (("Total|10.00", "Discount|2.00"), 8.0),
        (("Total|10.00", "Tip|2.00"), 12.0),
        (("Total|10.00", "Delivery|2.00", "Cash|12.00"), 12.0),
        (("Total|10.00", "Card surcharge|0.30", "Cash|10.30"), 10.3),
        (("Total|10.00", "Service charge|1.00"), 11.0),
        (("Total|10.00", "Delivery Fee|2.00"), 12.0),
        (("Total|10.00", "Gift card|-4.00"), 6.0),
        (("Total|10.00", "Member rebate|2.00"), 8.0),
        (("Total|10.00", "Some words nobody listed|2.00"), 12.0),
        (("Total|10.00", "Tip", "|2.00"), 12.0),
        (("Total|1 299.00", "VISA|1 299.00"), 1299.0),
        (("Subtotal|10.00", "Total|10.00", "Service charge|1.00", "Cash|11.00"), 11.0),
    ],
)
def test_amount_actually_paid(body, right):
    result = read(*HEADER, "PEN|4.00", "BOOK|6.00", *body)
    assert result.review_required or result.total_amount.value == right


@pytest.mark.parametrize(
    "body",
    [
        ("Total|RM 100.00", "Total|USD 24.00", "VISA|24.00"),
        ("Total|USD 100.00", "VISA|100.00"),
        ("Total|100.00 EUR", "VISA|100.00"),
        ("Total (USD)|100.00", "VISA|100.00"),
        ("Currency: USD", "Total|100.00", "VISA|100.00"),
        ("Total|A$100.00", "VISA|A$100.00"),
    ],
)
def test_foreign_currency(body):
    result = read(*HEADER, "PEN|40.00", "BOOK|60.00", *body)
    assert result.review_required
    assert result.currency is None, "a guess beside the wrong amount is worse than a blank"


@pytest.mark.parametrize(
    "note",
    [
        "RETURN",
        "*** REFUND ***",
        "Cash Refund 10.00",
        "TRANSACTION VOIDED",
        "*** TRANSACTION CANCELLED ***",
        "DECLINED",
        "QUOTATION",
        "PRO-FORMA",
        "TRAINING MODE - NOT A SALE",
        "Total 10.00 CR",
        "CREDIT NOTE",
        "VOIDED TRANSACTION",
        "CANCELLED TRANSACTION",
        "VOID SALE",
        "** VOID RECEIPT **",
        "RETURN RECEIPT",
        "SALES RETURN SLIP",
        "MERCHANDISE RETURN",
        "REFUND FOR RETURNED GOODS",
        "TRANSACTION NOT COMPLETED",
        "ESTIMATE ONLY",
    ],
)
def test_not_a_sale(note):
    result = read(*HEADER, "PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00", note)
    assert result.review_required


@pytest.mark.parametrize(
    "note", ["STRICTLY NO CASH REFUND", "EXCHANGE OR REFUND WITHIN 7 DAYS", "GOODS SOLD ARE NOT RETURNABLE"]
)
def test_ordinary_policies_do_not_block(note):
    result = read(*HEADER, "PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00", note)
    assert not result.review_required, result.review_reasons


@pytest.mark.parametrize(
    ("header", "right"),
    [
        (("ACME", "Powered by POSIFY INC"), "ACME"),
        (("JOE'S DINER", "BILL TO: GLOBEX CORP"), "JOE'S DINER"),
        (("Customer: GLOBEX TRADING", "ACME"), "ACME"),
        (("ACME", "Member of HSBC HOLDINGS"), "ACME"),
        (("MERCHANT COPY", "FIRST DATA CORP", "JOE'S DINER"), "JOE'S DINER"),
        (("CARDHOLDER COPY", "VISA INC", "Joe's Diner"), "Joe's Diner"),
        (("ACME", "PARTNER OF GLOBEX CORP"), "ACME"),
    ],
)
def test_store_is_the_merchant(header, right):
    result = read(*header, *HEADER[1:], "PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00")
    assert result.review_required or result.store_name.value == right


@pytest.mark.parametrize(
    "note",
    [
        "Return items by: 25/01/2019 12:00 with receipt date",
        "NEXT DRAW 25/01/2019 12:00",
        "BOOK FAIR 25 JAN - 3 FEB 2018",
    ],
)
def test_purchase_date(note):
    result = read(*HEADER, "PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00", note)
    assert result.review_required or result.date.value.isoformat() == "2018-12-25"


def test_canadian_receipt_is_not_read_as_american():
    result = read(
        "MAPLE MART",
        "(416) 555-1234",
        "Toronto ON",
        "Date: 03/04/2024",
        "PEN|4.00",
        "BOOK|6.00",
        "Total|10.00",
        "Cash|10.00",
    )
    assert result.review_required
    assert result.currency is None


@pytest.mark.parametrize("line", ["Cashier ID 00231", "TERMINAL ID 12345", "IN 12345"])
def test_an_id_number_is_not_a_us_address(line):
    body = ("PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00")
    result = read("MAPLE MART", "Toronto ON", line, "Date: 03/04/2024", *body)
    assert result.review_required
    assert result.currency is None


@pytest.mark.parametrize("line", ["Next service: 25/01/2019 12:00", "Delivery date: 25/01/2019"])
def test_a_later_appointment_is_not_the_purchase_date(line):
    result = read(*HEADER[:2], "PEN|4.00", "BOOK|6.00", "Total|10.00", "Cash|10.00", line)
    assert result.date.value is None

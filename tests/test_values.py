import datetime as dt
from decimal import Decimal

import pytest

from receipt_reader.values import detect_locale, find_dates, find_money, printed_currencies

TODAY = dt.date(2026, 12, 24)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$45.99", ["45.99"]),
        ("20,00", ["20.00"]),
        ("RM 1,234.50", ["1234.50"]),
        ("1 X 19.00 19.00", ["19.00", "19.00"]),
        ("$38..68", ["38.68"]),
        ("S0.46", ["0.46"]),
        (".93", ["0.93"]),
        ("-RM 0.02", ["-0.02"]),
        ("2.00-", ["-2.00"]),
        ("(5.00)", ["-5.00"]),
        ("12.58 N", ["12.58"]),
        ("6.99 B", ["6.99"]),
    ],
)
def test_money_is_read(text, expected):
    assert [m.amount for m in find_money(text)] == [Decimal(e) for e in expected]


@pytest.mark.parametrize(
    "text",
    [
        "10.00%",
        "7.000 %",
        "1.08 lb",
        "0.596kg",
        "39.54 litre",
        "23.02.21",
        "12:30",
        "4115",
        "86",
        "",
        "3.14159",
        "192.168.10.20",
        "TARE = .01",
        "1.99 /lb",
        "1'299.00",
        "1.299,00",
    ],
)
def test_things_that_are_not_money(text):
    assert find_money(text) == []


@pytest.mark.parametrize(
    ("text", "order", "expected"),
    [
        ("12/05/2024", "MDY", "2024-12-05"),
        ("12/05/2024", "DMY", "2024-05-12"),
        ("25/12/20188:13:39 PM", None, "2018-12-25"),
        ("12-01-19 21:13", "DMY", "2019-01-12"),
        ("20/08/1712:48 Slip", None, "2017-08-20"),
        ("20/08/2012:30", None, "2020-08-20"),
        ("2018-03-05", None, "2018-03-05"),
        ("05 Mar 2018 18:24", None, "2018-03-05"),
        ("28 Mar 18 18:32:36", None, "2018-03-28"),
        ("Mar 5, 2018", None, "2018-03-05"),
        ("02/o1/2018", "DMY", "2018-01-02"),
        ("23.02.21 | 16:17", None, "2021-02-23"),
    ],
)
def test_dates_are_read(text, order, expected):
    found = find_dates(text, order, TODAY)
    assert [d.value.isoformat() for d in found] == [expected]
    assert not found[0].ambiguous


def test_unknown_day_month_order_is_reported():
    assert find_dates("09/08/14", None, TODAY)[0].ambiguous
    assert not find_dates("08/08/14", None, TODAY)[0].ambiguous


@pytest.mark.parametrize("text", ["31/02/2018", "99/99/2018", "01/01/2199", "03-3362 4395", "1/11", ""])
def test_impossible_dates_are_rejected(text):
    assert find_dates(text, "DMY", TODAY) == []


@pytest.mark.parametrize(
    ("text", "currency", "order"),
    [
        ("ABC SDN BHD\nTOTAL RM 5.00", "MYR", "DMY"),
        ("WESTMINSTER CA 92683", "USD", "MDY"),
        ("Tel 863-676-9425", None, None),  # also Canada and the Caribbean
        ("MAPLE MART (416) 555-1234 Toronto ON", None, None),
        ("ORCHARD ROAD SINGAPORE 238823 JALAN BESAR", "SGD", "DMY"),
        ("shop@example.co.za", "ZAR", "DMY"),
        ("Total € 5,00", "EUR", "DMY"),
        ("TORONTO CANADA 416-555-0100", None, None),
        ("TOTAL 5.00", None, None),
        ("81100 JOHOR | WESTMINSTER CA 92683", None, None),
    ],
)
def test_locale_needs_evidence(text, currency, order):
    locale = detect_locale(text)
    assert (locale.currency, locale.date_order) == (currency, order)


@pytest.mark.parametrize("text", ["2703/2018", "05 02-18"])
def test_dates_with_a_lost_separator_are_marked_as_repaired(text):
    found = find_dates(text, "DMY", TODAY)
    assert len(found) == 1
    assert found[0].repaired


def test_stock_codes_are_not_dates():
    assert find_dates("HC03-7 - 15", "DMY", TODAY) == []


def test_printed_currencies_ignore_the_dollar_sign():
    assert printed_currencies("Total RM 5.00") == {"MYR"}
    assert printed_currencies("24.00 USD") == {"USD"}
    assert printed_currencies("$5.00") == set()

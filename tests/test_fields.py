import math
from decimal import Decimal

import pytest
from conftest import lines

from receipt_reader.fields import (
    Kind,
    classify,
    extract_date,
    extract_items,
    extract_store,
    extract_total,
    label_amounts,
    not_a_purchase,
)
from receipt_reader.layout import Token, build_rows


def rows(*texts, **kwargs):
    return build_rows(lines(*texts, **kwargs))


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("TOTAL", Kind.TOTAL),
        ("T0TAL", Kind.TOTAL),
        ("SUBIOTAL", Kind.SUBTOTAL),
        ("Neti Totai:", Kind.GRAND_TOTAL),
        ("TOTAL ROUNDED", Kind.ROUNDED_TOTAL),
        ("Rounding Adjustment:", Kind.ROUNDING),
        ("Total Exclude GST:", Kind.SUBTOTAL),
        ("Total Sales (Inclusive of GST)", Kind.GRAND_TOTAL),
        ("Total GST @6%:", Kind.TAX),
        ("GST 6% Included In Total", Kind.TAX),
        ("Total Qty", Kind.COUNT),
        ("CHANGE DUE", Kind.CHANGE),
        ("GOODS ARE NOT EXCHANGEABLE", Kind.OTHER),
        ("Service Charge", Kind.TAX),
        ("Serv Charge 10%", Kind.TAX),
        ("BUB-TOTAL", Kind.SUBTOTAL),
        ("TOTAL INCLUDES 6% GST", Kind.TAX),
        ("GST Included In Total", Kind.TAX),
        ("You Pay", Kind.GRAND_TOTAL),
        ("DEBIT TEND", Kind.TENDER),
        ("GROCERY NON TAXABLE", Kind.OTHER),
        ("", Kind.OTHER),
    ],
)
def test_labels(text, kind):
    assert classify(text) is kind


def total_of(*texts, items=None):
    return extract_total(label_amounts(rows(*texts)), items)


def test_subtotal_tax_and_payment_confirm_the_total():
    result = total_of("SUBTOTAL|20.00", "TAX|1.50", "TOTAL|21.50", "CASH|50.00", "CHANGE|28.50")
    assert result.value == Decimal("21.50")
    assert len(result.evidence) == 2
    assert result.confidence > 0.9


def test_original_failure_case_of_competing_totals():
    # The first version returned 4132.0 for this receipt layout.
    result = total_of(
        "SUB TOTAL|20,00", "ROUNDING ADJUSTMENT|0.00", "GRAND TOTAL|20,00", "CASH|20,00", "REF 4132"
    )
    assert result.value == Decimal("20.00")


def test_unconfirmed_total_stays_below_the_review_threshold():
    result = total_of("TOTAL|21.50")
    assert result.value == Decimal("21.50")
    assert result.evidence == []
    assert result.confidence < 0.8


def test_disagreeing_payment_is_a_conflict():
    agree = total_of("SUBTOTAL|10.00", "TOTAL|10.00", "CASH|20.00", "CHANGE|10.00")
    disagree = total_of("SUBTOTAL|10.00", "TOTAL|10.00", "CASH|20.00", "CHANGE|7.00")
    assert agree.conflicts == []
    assert disagree.conflicts == ["the payment does not match the total"]


def test_split_and_negative_payments_agree():
    split = total_of("SUBTOTAL|30.00", "TOTAL|30.00", "GIFT CARD PAYMENT|10.00", "VISA|20.00")
    assert (split.conflicts, len(split.evidence)) == ([], 2)
    negative = total_of("TOTAL|10.21", "CASH|20.21", "CHANGE|-10.00")
    assert (negative.conflicts, negative.evidence) == ([], ["payment minus change equals total"])


def test_the_only_item_repeating_the_total_is_weak_support():
    assert total_of("TOTAL|21.50", items=[Decimal("21.50")]).confidence < 0.8


def test_rounded_total_is_preferred_and_may_be_unlabelled():
    labelled = total_of("TOTAL|33.92", "ROUNDING ADJUSTMENT|-0.02", "TOTAL ROUNDED|33.90")
    assert labelled.value == Decimal("33.90")
    unlabelled = total_of("TOTAL AMT|60.31", "ROUNDING ADJ|-0.01", "RH|60.30", "CASH|70.30", "CHANGE|10.00")
    assert unlabelled.value == Decimal("60.30")


def test_tax_summary_after_the_total_is_ignored():
    result = total_of("TOTAL|10.60", "GST SUMMARY", "SR|10.00|0.60", "TOTAL|10.00|0.60")
    assert result.value == Decimal("10.60")


def test_no_total_is_not_zero():
    assert total_of("HELLO", "WORLD 5.00").value is None


def test_total_on_the_next_line():
    result = total_of("TOTAL", "|18.00")
    assert result.value == Decimal("18.00")


def items_of(*texts):
    return [(i.name, float(i.price)) for i in extract_items(rows(*texts))]


def test_prices_come_from_the_receipt():
    # The first version returned 1.99 for every item.
    assert items_of("BANANAS|0.41", "FRAP|001200010451 F|5.48 N", "SUBTOTAL|5.89", "TOTAL|5.89") == [
        ("BANANAS", 0.41),
        ("FRAP", 5.48),
    ]


def test_name_above_code_and_amount():
    assert items_of(
        "Item|Qty|Price",
        "CHOPPING BOARD 35.5x25.5CM",
        "EZ10HD05 - 24",
        "8970669|1 X 19.00|19.00",
        "TOTAL|19.00",
    ) == [("CHOPPING BOARD 35.5x25.5CM", 19.0)]


def test_name_below_amount():
    assert items_of("Item|Qty|Price|Amount", "E8318|1|80.91|80.91|SR", "ELEGANT BAG", "TOTAL|80.91") == [
        ("ELEGANT BAG", 80.91)
    ]


def test_total_inside_a_product_name_does_not_end_the_list():
    texts = ["COLGATE TOTAL WHTNING TPST|1.00|1.00", "SPEED STICK DEODORANT|1.00|1.00", "TOTAL|2.00"]
    assert len(items_of(*texts)) == 2
    assert total_of(*texts).value == Decimal("2.00")


def test_wrapped_names_below_amounts_do_not_shift_the_next_item():
    assert items_of(
        "Item|Qty|Price|Amount",
        "1072|1|80.00|80.00",
        "REPAIR ENGINE SPRAYER",
        "workmanship and service",
        "70549|1|160.00|160.00",
        "OVERFLOW ASSY",
        "TOTAL|240.00",
    ) == [("REPAIR ENGINE SPRAYER workmanship and service", 80.0), ("OVERFLOW ASSY", 160.0)]


def test_discounts_and_tax_are_not_items():
    assert items_of("LAMP|55.90", "@DISC|10.00%|-5.59", "GST|1.00", "TOTAL|51.31") == [("LAMP", 55.9)]


def test_all_items_are_kept():
    # The first version kept at most five.
    texts = [f"PRODUCT {chr(65 + i)}{chr(65 + i)}{chr(65 + i)}|{i + 1}.50" for i in range(12)]
    assert len(items_of(*texts, "TOTAL|84.00")) == 12


def test_store_skips_notes_slogans_and_addresses():
    assert extract_store(
        rows("tan woon yann", "MR D.I.Y. (JOHOR) SDN BHD", "LOT 1851, JALAN KPB 6")
    ).value == ("MR D.I.Y. (JOHOR) SDN BHD")
    note_only = extract_store(rows("tan woon yann", "TEL 07-3523888"))
    assert note_only.confidence < 0.8


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (("POPULAR BOOK", "CO. (M) SDN BHD", "(Co. No. 113825-W)"), "POPULAR BOOK CO. (M) SDN BHD"),
        (
            ("HOME MASTER HARDWARE &", "ELECTRICAL", "NO.113G JALAN SETIA"),
            "HOME MASTER HARDWARE & ELECTRICAL",
        ),
        (
            ("AIK HUAT HARDWARE", "ENTERPRISE (SETIA", "ALAM) SDN BHD"),
            "AIK HUAT HARDWARE ENTERPRISE (SETIA ALAM) SDN BHD",
        ),
        (("99 SPEED MART S/B (519537-X)", "LOT P.T. 2811, JALAN ANGSA"), "99 SPEED MART S/B"),
        (("TRI SHAAS SDN BHD (728515-M)", "MYDIN MART SRI MUDA"), "TRI SHAAS SDN BHD"),
        (("99 SPEED MART S/B (S19537-X)", "TAMAN BERKELEY"), "99 SPEED MART S/B"),
        (("BREWERY TAP", "Owned by Castle Blue S/B"), "BREWERY TAP"),
        (("12 MAIN STREET", "ACME TRADING"), "ACME TRADING"),
    ],
)
def test_wrapped_and_numbered_store_names(texts, expected):
    assert extract_store(rows(*texts)).value == expected


def test_a_brand_above_its_own_full_name_is_not_a_conflict():
    assert extract_store(rows("KOPI TIGA", "KOPI TIGA SUDUT SDN BHD")).confidence > 0.8
    assert extract_store(rows("TONY'S GRILL", "GRAND COMPANIONS SDN BHD")).confidence < 0.8


def test_a_generic_word_is_not_a_confident_store_name():
    assert extract_store(rows("RESTAURANT", "TEL 07-3523888")).confidence < 0.8


def test_unreadable_total_falls_back_to_payment_minus_change():
    confirmed = total_of("SUBTOTAL|144.68", "TAX|8.67", "TQQQL 12 FER", "CASH|160.00", "CHANGE|6.65")
    assert confirmed.value == Decimal("153.35")
    assert confirmed.evidence == ["subtotal and tax add up to total"]
    assert total_of("CASH|20.00", "CHANGE|5.00").confidence < 0.8


def test_unit_lines_spaced_prices_and_short_non_latin_names():
    assert items_of("Item|Qty|Price|Amount", "WALLS TOPTEN 73ML", "1|WALK|1.60", "TOTAL|1.60") == [
        ("WALLS TOPTEN 73ML", 1.6)
    ]
    assert items_of("Item|Qty|Price|Amount", "9557837400035|1|4 30|4 30", "YELLOW LOTION", "TOTAL|4.30") == [
        ("YELLOW LOTION", 4.3)
    ]
    assert items_of("ITEM|QTY|U/P|AMOUNT", "238|1|10.00|10.00", "炒河", "TOTAL|10.00") == [("炒河", 10.0)]


def test_large_logo_wins_over_small_text():
    logo = Token("Walmart", ((50, 100), (400, 100), (400, 170), (50, 170)), 0.99)
    other = lines("See back of receipt for your chance", "to win $1000") + [
        Token(t.text, tuple((x, y + 200) for x, y in t.box), t.confidence)
        for t in lines("MANAGER BOB", "MILK 2.00", "BREAD 1.00", "TOTAL 3.00")
    ]
    assert extract_store(build_rows([logo, *other])).value == "Walmart"


def test_expiry_dates_are_not_purchase_dates():
    result = extract_date(rows("EXPIRY 01/01/2020", "DATE 25/12/2018"), "DMY")
    assert result.value.isoformat() == "2018-12-25"
    assert extract_date(rows("VALID UNTIL 25/12/2018"), "DMY").value is None


def test_credit_notes_are_recognised():
    assert not_a_purchase(rows("LIGHTROOM", "CREDIT NOTE", "TOTAL 39.80"))
    assert not not_a_purchase(rows("STRICTLY NO CASH REFUND", "TOTAL 39.80"))


@pytest.mark.parametrize("degrees", [-12, -4, 4, 12])
def test_rows_survive_a_tilted_photo(degrees):
    angle = math.radians(degrees)
    turned = [
        Token(
            t.text,
            tuple(
                (x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle))
                for x, y in t.box
            ),
            t.confidence,
        )
        for t in lines(*[f"PRODUCT NAME {i}|{i}.00" for i in range(1, 9)])
    ]
    assert [r.text for r in build_rows(turned)] == [f"PRODUCT NAME {i} {i}.00" for i in range(1, 9)]


def test_empty_input():
    assert build_rows([]) == []
    assert extract_store([]).value is None
    assert extract_items([]) == []

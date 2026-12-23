"""Parse money, dates and locale hints from OCR text. No layout knowledge here."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from receipt_reader.config import DateOrder

# --------------------------------------------------------------------------- money

_MONEY = re.compile(
    r"""
    (?<![\d.,/:'’-])                                  # not inside a longer number, date or code
    (?P<open>\()?
    (?P<neg>-\s?)?
    (?P<cur>RM|(?:MYR|USD|EUR|GBP|ZAR|INR|SGD|AUD|NZD|CAD|HKD|CHF|IDR|THB|PHP|JPY|CNY|BND)|S\$|[$€£₹])?\s?
    (?P<neg2>-\s?)?
    (?:(?P<int>\d{1,3}(?:,\d{3})+|\d{1,6})\s?|(?<![^\s$]))  # ".93" is printed for 0.93
    [.,]{1,2}\s?
    (?P<frac>\d{2})
    (?P<trail>-(?!\d))?
    (?![\d%])(?!\s?%)(?![.,/:-]\d)
    """,
    re.VERBOSE | re.IGNORECASE,
)
#: Text directly after a number that makes it a weight, volume or unit price.
_UNIT_AFTER = re.compile(
    r"^\s?(?:kgs?|g|gr|ml|l|ltrs?|litres?|liters?|cm|mm|m|oz|lbs?|1b|pcs?|ea|x\d)\b|^\s?/", re.IGNORECASE
)


@dataclass(frozen=True)
class Money:
    amount: Decimal
    start: int
    end: int
    currency: str | None


def find_money(text: str) -> list[Money]:
    """Amounts with exactly two decimals. Weights, percentages, dates and codes are skipped."""
    # "S0.46" and "$38..68" are common misreadings of "$0.46" and "$38.68".
    cleaned = re.sub(r"(?<![A-Za-z0-9])S(?=\d+[.,]\d{2}\b)", "$", text)
    found = []
    for match in _MONEY.finditer(cleaned):
        rest = cleaned[match.end() :]
        if re.search(r"\bTARE\W*$", cleaned[: match.start()], re.IGNORECASE):
            continue
        if _UNIT_AFTER.match(rest):
            continue
        try:
            amount = Decimal(f"{(match['int'] or '0').replace(',', '')}.{match['frac']}")
        except InvalidOperation:  # pragma: no cover - the pattern only admits digits
            continue
        if match["neg"] or match["neg2"] or match["trail"] or (match["open"] and rest.startswith(")")):
            amount = -amount
        currency = match["cur"].upper() if match["cur"] else None
        found.append(Money(amount, match.start(), match.end(), currency))
    return found


# ------------------------------------------------------------------------- locale

_MALAYSIA = re.compile(
    r"SDN\.?\s*BHD|\bJALAN\b|\bTAMAN\b|\bJOHOR|\bSELANGOR\b|KUALA\s*LUMPUR|\bPENANG\b|\bMELAKA\b"
    r"|\bPERAK\b|\bKEDAH\b|\bSABAH\b|\bSARAWAK\b|\bRINGGIT\b|\bPERSIARAN\b|\bLORONG\b|\bROC\s*NO",
    re.IGNORECASE,
)
_US_STATES = (
    "AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ"
    "|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY"
)
# A phone number is not enough: Canada and much of the Caribbean share the format.
# The state must follow a town, so that "CASHIER ID 00231" is not Idaho.
_USA = re.compile(
    r"(?!(?i:CASHIER|TERMINAL|TERM|STORE|USER|OPERATOR|OPER|MERCHANT|MEMBER|CLERK|STAFF|TAX|GST|VAT|TILL|POS|REF"
    rf"|CHECK|ORDER|INVOICE|SERVER)\b)\b[A-Za-z][A-Za-z.'-]{{2,}},?\s+(?:{_US_STATES})\.?,?\s*\d{{5}}(?:-\d{{4}})?\b"
)
_CANADA = re.compile(r"\bCANADA\b|\b[ABCEGHJ-NPRSTVXY]\d[A-Z]\s?\d[A-Z]\d\b")
_SOUTH_AFRICA = re.compile(r"\.CO\.ZA|TELKOMSA|SOUTH AFRICA|\bGAUTENG\b|\bKZN\b|KWAZULU", re.IGNORECASE)
_RINGGIT = re.compile(r"(?<![A-Z])RM(?![A-Z])", re.IGNORECASE)


@dataclass(frozen=True)
class Locale:
    """What the receipt says about where it was issued. ``None`` means it does not say."""

    currency: str | None
    date_order: DateOrder | None


def detect_locale(text: str) -> Locale:
    """Infer currency and date order from printed evidence, never from a silent default."""
    # Singapore and Brunei share street and company words with Malaysia.
    for place, code in ((r"\bSINGAPORE\b", "SGD"), (r"\bBRUNEI\b", "BND")):
        if re.search(place, text, re.IGNORECASE) and not re.search(r"MALAYSIA|JOHOR|SELANGOR", text, re.I):
            return Locale(None if _RINGGIT.search(text) else code, "DMY")
    malaysia = len(_MALAYSIA.findall(text)) + len(_RINGGIT.findall(text))
    usa = 0 if _CANADA.search(text) else len(_USA.findall(text))
    south_africa = 2 * len(_SOUTH_AFRICA.findall(text))
    best = max(malaysia, usa, south_africa)
    if best == 0:
        for symbol, currency in (("€", "EUR"), ("£", "GBP"), ("₹", "INR")):
            if symbol in text:
                return Locale(currency, "DMY")
        return Locale(None, None)
    if [malaysia, usa, south_africa].count(best) > 1:
        return Locale(None, None)
    if best == malaysia:
        return Locale("MYR", "DMY")
    if best == usa:
        return Locale("USD", "MDY")
    return Locale("ZAR", "DMY")


_CODES = "MYR|USD|EUR|GBP|ZAR|INR|SGD|AUD|NZD|CAD|HKD|CHF|IDR|THB|PHP|JPY|CNY|BND"
_SYMBOLS = {
    "US$": "USD", "A$": "AUD", "AU$": "AUD", "C$": "CAD", "CA$": "CAD", "NZ$": "NZD", "HK$": "HKD",
    "S$": "SGD", "€": "EUR", "£": "GBP", "₹": "INR",
}  # fmt: skip
_CURRENCY_MARK = re.compile(
    rf"(?<![A-Z])(?:{_CODES})(?![A-Z])|(?<![A-Z])(?:US|AU|CA|NZ|HK|A|C|S)\$|[€£₹]", re.IGNORECASE
)


def printed_currencies(text: str) -> set[str]:
    """Currencies named on a line that has an amount or says "currency".

    A plain ``$`` is left out because many countries use it.
    """
    amounts = find_money(text)
    if not amounts and not re.search(r"\bCURRENCY\b", text, re.IGNORECASE):
        return set()
    marks = (m.upper() for m in _CURRENCY_MARK.findall(text))
    found = {_SYMBOLS.get(mark, mark) for mark in marks}
    return found | ({"MYR"} if _RINGGIT.search(text) else set())


# -------------------------------------------------------------------------- dates

_MONTHS = {
    m: i
    for i, m in enumerate(
        ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), 1
    )
}
_MONTH = r"(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*"
# The time often runs straight into the year: "25/12/20188:13", or "20/08/1712:48" with a short year.
_YEAR = r"((?:19|20)\d{2}(?!:\d)|\d{2}(?=\d{1,2}:\d{2})|\d{2}(?!\d))"
# Spacing must be consistent, so that a stock code like "03-7 - 15" is not a date.
_NUMERIC = re.compile(
    rf"(?<![\d/.-])(\d{{1,2}})(?P<gap>\s?)([/.-])(?P=gap)(\d{{1,2}})(?P=gap)\3(?P=gap){_YEAR}"
)
# A lost separator: "2703/2018" or "05 02-18". Read, but never trusted without review.
_DAMAGED = re.compile(r"(?<![\d/.-])(\d{2})\s?([/.-]?)\s?(\d{2})\s?([/.-])\s?((?:19|20)\d{2}|\d{2})(?!\d)")
_ISO = re.compile(r"(?<!\d)((?:19|20)\d{2})([/.-])(\d{1,2})\2(\d{1,2})(?!\d)")
_DAY_MONTH = re.compile(rf"(?<![\d])(\d{{1,2}})[\s./,-]*{_MONTH}[\s./,'-]*{_YEAR}", re.IGNORECASE)
_MONTH_DAY = re.compile(rf"\b{_MONTH}[\s./-]*(\d{{1,2}})[\s,./-]+{_YEAR}", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedDate:
    value: dt.date
    raw: str
    start: int
    #: Day and month could be swapped and nothing on the receipt settles the order.
    ambiguous: bool
    #: A separator was missing, so the reading is a guess.
    repaired: bool = False


def _year(raw: str, today: dt.date) -> int:
    value = int(raw)
    if len(raw) == 4:
        return value
    return 2000 + value if 2000 + value <= today.year + 1 else 1900 + value


def _date(year: int, month: int, day: int, today: dt.date) -> dt.date | None:
    try:
        value = dt.date(year, month, day)
    except ValueError:
        return None
    # A purchase cannot be in the future; one day of slack covers time zones.
    return value if dt.date(1990, 1, 1) <= value <= today + dt.timedelta(days=1) else None


def find_dates(text: str, order: DateOrder | None, today: dt.date | None = None) -> list[ParsedDate]:
    """Every valid calendar date in ``text``."""
    today = today or dt.date.today()
    fixed = re.sub(r"(?<=[\d/.-])[oO](?=[\d/.-])", "0", text)
    found: list[ParsedDate] = []

    def add(value: dt.date | None, match: re.Match[str], ambiguous: bool = False) -> None:
        # "28 Mar 18 18:32" must not also be read as "Mar 18 18".
        overlaps = any(f.start < match.end() and match.start() < f.start + len(f.raw) for f in found)
        if value is not None and not overlaps:
            found.append(ParsedDate(value, match.group(0), match.start(), ambiguous))

    for m in _ISO.finditer(fixed):
        add(_date(int(m[1]), int(m[3]), int(m[4]), today), m)
    for m in _DAY_MONTH.finditer(fixed):
        add(_date(_year(m[3], today), _MONTHS[m[2].upper()], int(m[1]), today), m)
    for m in _MONTH_DAY.finditer(fixed):
        add(_date(_year(m[3], today), _MONTHS[m[1].upper()], int(m[2]), today), m)
    for m in _NUMERIC.finditer(fixed):
        first, second, year = int(m[1]), int(m[4]), _year(m[5], today)
        day_first = _date(year, second, first, today)
        month_first = _date(year, first, second, today)
        if day_first and month_first and day_first != month_first:
            preferred = month_first if order == "MDY" else day_first
            add(preferred, m, ambiguous=order is None)
        else:
            add(day_first or month_first, m)
    if not found:
        for m in _DAMAGED.finditer(fixed):
            first, second, year = int(m[1]), int(m[3]), _year(m[5], today)
            month, day = (first, second) if order == "MDY" else (second, first)
            if value := _date(year, month, day, today):
                found.append(ParsedDate(value, m.group(0), m.start(), order is None, repaired=True))
    return sorted(found, key=lambda d: d.start)

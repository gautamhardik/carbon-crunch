"""Find the store, date, line items and total in rows of receipt text.

Every confidence score here is derived from evidence printed on the receipt (matching
arithmetic, repeated values, labels, print size) scaled by the OCR score of the text used.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher, get_close_matches
from enum import IntEnum, auto
from statistics import median

from receipt_reader.config import DateOrder
from receipt_reader.layout import Row
from receipt_reader.values import Money, find_dates, find_money

ZERO = Decimal("0.00")
#: Cash totals are rounded to the nearest five cents in several countries.
ROUNDING_LIMIT = Decimal("0.05")


# ------------------------------------------------------------------------- labels


class Kind(IntEnum):
    OTHER = auto()
    SUBTOTAL = auto()
    TAX = auto()
    DISCOUNT = auto()
    ROUNDING = auto()
    BALANCE = auto()
    TOTAL = auto()
    GRAND_TOTAL = auto()
    ROUNDED_TOTAL = auto()
    TENDER = auto()
    CHANGE = auto()
    COUNT = auto()


_TOTAL_RANK = {Kind.BALANCE: 2.0, Kind.TOTAL: 3.0, Kind.GRAND_TOTAL: 4.0, Kind.ROUNDED_TOTAL: 5.0}

# Words OCR often damages. CHARGE, COUNT and similar are listed so that they are recognised as
# themselves and not "corrected" into CHANGE or AMOUNT.
_VOCABULARY = frozenset(
    {"TOTAL", "TOTALS", "SUBTOTAL", "ROUNDING", "ROUNDED", "CHANGE", "CHARGE", "AMOUNT", "DISCOUNT"}
    | {"COUNT", "ACCOUNT", "TENDER", "BALANCE", "PAYABLE", "SUMMARY", "EXCHANGE"}
)


def _repair(word: str) -> str:
    if len(word) < 5 or word in _VOCABULARY:
        return word
    match = get_close_matches(word, sorted(_VOCABULARY), n=1, cutoff=0.8)
    return match[0] if match else word


def _compact(text: str) -> str:
    """Upper-case letters only, with common OCR damage repaired and spaces removed."""
    upper = re.sub(r"(?<=[A-Z])0|0(?=[A-Z])", "O", text.upper())
    return "".join(_repair(w) for w in re.findall(r"[A-Z]+", upper))


_TOTAL_COMPANION = re.compile(
    r"TOTAL|TOTALS|SUBTOTAL|GRAND|NETT|SALES|SALE|AMOUNT|INCLUSIVE|INCLUDING|INCLUDED|INCL|EXCLUSIVE|"
    r"EXCLUDING|EXCLUDE|EXCLUDED|EXCL|WITH|FROM|AFTER|BEFORE|PAYABLE|PAYMENT|PAID|PURCHASE|ITEMS|ITEM|"
    r"ROUNDED|ROUNDING|ADJUSTMENT|DISCOUNT|GROSS|BILL|BALANCE|TENDERED|TENDER|CASH|CARD|SAVING|SAVINGS|"
    r"QUANTITY|SERVICE|CHARGE|CHANGE|SUMMARY|INVOICE|THIS|VISA|DEBIT|CREDIT"
)


def _is_product_text(text: str) -> bool:
    """True for lines such as "COLGATE TOTAL WHITENING", where TOTAL is part of a product name."""
    words = {_repair(w) for w in re.findall(r"[A-Z]{4,}", text.upper())}
    unfamiliar = [w for w in words if not _TOTAL_COMPANION.fullmatch(w)]
    return len(unfamiliar) >= 2 and not re.match(r"\W*(?:SUB|GRAND|NETT?)?\W*TOTAL", text.upper())


def classify(label: str) -> Kind:
    """What the text beside an amount says the amount is."""
    c = _compact(label)
    if not c:
        return Kind.OTHER
    has_total = "TOTAL" in c
    if has_total and _is_product_text(label):
        return Kind.OTHER
    if "EXCHANGE" not in c and "CHANGE" in c:
        return Kind.CHANGE
    if re.search(r"QTY|QUANTITY|ITEMS?SOLD|TOTALITEM|NOOFITEM|POINTS?\b", c):
        return Kind.COUNT
    if has_total and re.search(r"TOTALROUNDED|ROUND\w{0,3}TOTAL|AFTERROUND|AFTERADJ|TOTALAFTER", c):
        return Kind.ROUNDED_TOTAL
    if re.search(r"ROUND|RNDG|ADJUSTMENT", c):
        return Kind.ROUNDING
    if re.search(r"INC\w{2,6}INTOTAL|TOTALINCLUDES", c):
        return Kind.TAX  # "GST included in total 0.45" states a part of the total
    if re.search(r"UBTOTAL|SUBTTL|TOTALEX|EXCL\w*(?:GST|TAX|SST|VAT)|BEFORETAX|^TAXABLE|TAXABLEAM", c):
        return Kind.SUBTOTAL
    if re.match(r"(?:GST|SST|VAT|TAX|SALESTAX|HST|PST)", c) or re.search(
        r"TOTAL(?:GST|SST|VAT|TAX)|(?:SERV|SRV|SVC)[A-Z]{0,3}(?:TAX|CHARGE|CHA?RG|CHG)|SVCCH|^TIPS?$|GRATUITY",
        c,
    ):
        return Kind.TAX
    if re.search(r"DISC(?!OVER)|SAVING|SAVED|COUPON|VOUCHER", c):
        return Kind.DISCOUNT
    if has_total and re.search(r"GRANDTOTAL|NET\w?TOTAL|TOTALAM|TOTALPAY|TOTALDUE|INCL|TOTALSALES", c):
        return Kind.GRAND_TOTAL
    if re.search(
        r"^NETT?AM(?:OUN)?T(?:RM)?$|AM(?:OUN)?TDUE|BALANCEDUE|AM(?:OUN)?TPAYABLE|AMOUNTTOPAY|TOPAY$|YOUPAY|PLEASEPAY",
        c,
    ):
        return Kind.GRAND_TOTAL
    if has_total:
        return Kind.TOTAL
    if re.search(r"CASH|TEND|VISA|MASTERCARD|MCARD|AMEX|DEBIT|CREDIT|PAID|PAYMENT|RECEIVED", c):
        return Kind.TENDER
    if c in ("TL", "TTL", "TLRM", "TTLRM"):
        return Kind.TOTAL
    if re.fullmatch(r"(?:TAX)?BAL(?:ANCE)?", c):
        return Kind.BALANCE
    return Kind.OTHER


@dataclass
class Amount:
    """An amount together with the text that labels it."""

    money: Money
    label: str
    kind: Kind
    row: int
    confidence: float
    borrowed: bool = False  # the amount was on a neighbouring line, not beside its label
    unclear: bool = False  # "1 299.00" can be 1299.00 or a count of 1 followed by 299.00

    @property
    def value(self) -> Decimal:
        return self.money.amount


_PAYABLE = {*_TOTAL_RANK, Kind.SUBTOTAL, Kind.TENDER}
_SUMMARY_HEADER = re.compile(
    r"(?:GST|TAX|SST|VAT)\s*(?:SUMMARY|ANALYSIS|RATE|CODE)|\bSUMMARY\b", re.IGNORECASE
)


def _token_confidence(row: Row, start: int) -> float:
    """Score of the token that contains character ``start`` of the row text."""
    position = 0
    for token in row.tokens:
        position += len(token.text) + 1
        if start < position:
            return token.confidence
    return row.confidence


_LEADING_GROUPS = re.compile(r"(?<![\d.,])(\d{1,3}(?: \d{3})*) $")


def _join_thousands(text: str, m: Money) -> Money | None:
    """Read "1 299.00" as 1299.00. Returns None when nothing precedes the amount."""
    before = _LEADING_GROUPS.search(text[: m.start])
    if not before or not re.match(r"\d{3}[.,]", text[m.start :]):
        return None
    joined = Decimal(before[1].replace(" ", "") + str(m.amount))
    return Money(joined, before.start(1), m.end, m.currency)


def label_amounts(rows: Sequence[Row]) -> list[Amount]:
    """Pair each amount with its label, ignoring the tax summary table many receipts end with."""
    amounts: list[Amount] = []
    seen_total = False
    unpaired: list[tuple[int, Kind, str]] = []
    for index, row in enumerate(rows):
        if seen_total and _SUMMARY_HEADER.search(row.text):
            break
        text, money = row.text, find_money(row.text)
        cursor = 0
        previous = Kind.OTHER
        for number, m in enumerate(money):
            label = text[cursor : m.start].strip()
            kind = classify(label)
            if number and kind is Kind.OTHER and not re.search(r"[A-Za-z]{3}", label):
                kind, label = previous, label or "same row"
            elif number == 0 and kind is Kind.OTHER:
                # "23.19 TOTAL PURCHASE": the label is printed after the amount.
                trailing = text[m.end : (money[1].start if len(money) > 1 else None)]
                after = classify(trailing)
                if after in _TOTAL_RANK:
                    kind, label = after, trailing.strip()
            if kind is Kind.OTHER and m.amount < ZERO:
                kind = Kind.DISCOUNT  # an unlabelled deduction, such as a coupon
            joined = _join_thousands(text, m) if kind in _PAYABLE else None
            amount = Amount(joined or m, label, kind, index, _token_confidence(row, m.start))
            amount.unclear = joined is not None
            amounts.append(amount)
            cursor, previous = m.end, kind
        kind = classify(text)
        if not money and (kind in _TOTAL_RANK or kind in (Kind.SUBTOTAL, Kind.TENDER)):
            unpaired.append((index, kind, text))
        seen_total = seen_total or kind in _TOTAL_RANK
    for index, kind, text in unpaired:
        if kind not in _TOTAL_RANK:
            continue
        for neighbour in (index + 1, index - 1):
            if not 0 <= neighbour < len(rows):
                continue
            near = abs(rows[neighbour].y - rows[index].y) < 2.5 * max(rows[index].height, 1.0)
            lone = [a for a in amounts if a.row == neighbour and a.kind is Kind.OTHER]
            letters = re.sub(r"[^A-Za-z]", "", rows[neighbour].text)
            if near and lone and len(letters) <= 3:
                source = lone[-1]
                amounts.append(Amount(source.money, text, kind, index, source.confidence, True))
                break
    return amounts


# -------------------------------------------------------------------------- total


@dataclass
class TotalResult:
    value: Decimal | None = None
    raw: str | None = None
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    row: int | None = None


def _evidence_for(
    value: Decimal, source: Amount, amounts: Sequence[Amount], items: Sequence[Decimal]
) -> tuple[list[str], list[str]]:
    """Facts on the receipt that agree with ``value``, and facts that do not fit it."""

    def of(*kinds: Kind) -> list[Amount]:
        return [a for a in amounts if a.kind in kinds]

    def close(expected: Decimal) -> bool:
        return abs(expected - value) <= ROUNDING_LIMIT

    evidence: list[str] = []
    conflicts: list[str] = []
    # Printed as negative on some tills, meaning money handed over.
    tenders = [a for a in of(Kind.TENDER) if a.value != ZERO]
    paid = [abs(a.value) for a in tenders]
    change = [abs(a.value) for a in of(Kind.CHANGE)]
    # Amounts below the total, such as a tax summary, are not part of how it was reached.
    taxes = sum((a.value for a in of(Kind.TAX) if a.row <= source.row), ZERO)
    discounts = sum((abs(a.value) for a in of(Kind.DISCOUNT) if a.row <= source.row), ZERO)
    adjustments = (ZERO, taxes, -discounts, taxes - discounts)
    # Card slips repeat the amount paid, and split payments add up to it.
    offers = {*paid, sum(paid, ZERO)}
    settled = True
    if change and any(p - c == value for p in offers for c in change):
        evidence.append("payment minus change equals total")
    elif value in offers:
        evidence.append("payment equals total")
    else:
        settled = False
        if paid:
            conflicts.append("the payment does not match the total")

    if any(close(a.value + extra) for a in of(Kind.SUBTOTAL) if a.value > ZERO for extra in adjustments):
        evidence.append("subtotal and tax add up to total")
    if items and any(close(sum(items, ZERO) + extra) for extra in adjustments):
        evidence.append(ITEMS_AGREE if len(items) > 1 else SINGLE_ITEM_AGREES)

    for other in of(*_TOTAL_RANK):
        if other.value == value:
            if other.row != source.row and "total printed more than once" not in evidence:
                evidence.append("total printed more than once")
        elif other.value > ZERO and not close(other.value):
            before = other.row < source.row
            explained = settled or any(close(other.value + extra) for extra in adjustments)
            if not (before and explained):
                conflicts.append("another total on the receipt is different")
    # Whatever a line after the total is called (tip, delivery, deposit, member rebate), it may change
    # what was paid. Only a matching payment proves that it did not.
    harmless = (Kind.CHANGE, Kind.ROUNDING, Kind.COUNT, Kind.TENDER, *_TOTAL_RANK)
    if not settled and any(
        a.row > source.row and abs(a.value) not in (ZERO, value) and a.kind not in harmless for a in amounts
    ):
        conflicts.append("an amount after the total is not explained")
    return evidence, list(dict.fromkeys(conflicts))


ITEMS_AGREE = "line items add up to total"
SINGLE_ITEM_AGREES = "the only line item equals the total"


def _trust(evidence: Sequence[str], levels: tuple[float, float, float]) -> float:
    """Confidence for a number of supporting facts. One item repeating the total is weak support."""
    strong = [e for e in evidence if e != SINGLE_ITEM_AGREES]
    if len(evidence) > len(strong) and not strong:
        return 0.75
    return levels[min(len(evidence), 2)]


def _total_from_payment(amounts: Sequence[Amount], items: Sequence[Decimal]) -> TotalResult:
    """When the total line itself is unreadable, payment minus change is the amount paid."""
    paid = [a for a in amounts if a.kind is Kind.TENDER and a.value > ZERO]
    change = [a for a in amounts if a.kind is Kind.CHANGE]
    if len({a.value for a in paid}) != 1 or len({a.value for a in change}) != 1:
        return TotalResult()
    value = paid[0].value - abs(change[0].value)
    if value <= ZERO:
        return TotalResult()
    evidence, conflicts = _evidence_for(value, paid[0], amounts, items)
    # The payment lines are where the value came from, so they cannot also confirm it.
    evidence = [e for e in evidence if not e.startswith("payment")]
    trust = _trust(evidence, (0.5, 0.85, 0.9))
    confidence = round(trust * min(paid[0].confidence, change[0].confidence), 4)
    return TotalResult(value, "payment minus change", confidence, evidence, conflicts, paid[0].row)


def extract_total(amounts: Sequence[Amount], items: Sequence[Decimal] = ()) -> TotalResult:
    """Choose the amount payable and score it by how much of the receipt agrees with it."""
    candidates = [(a, _TOTAL_RANK[a.kind]) for a in amounts if a.kind in _TOTAL_RANK and a.value > ZERO]
    # A cash total adjusted by a printed rounding line may itself carry no readable label.
    printed = {a.value: a for a in reversed(amounts)}
    for adjustment in (a.value for a in amounts if a.kind is Kind.ROUNDING and a.value != ZERO):
        if abs(adjustment) > ROUNDING_LIMIT:
            continue
        for base, _ in list(candidates):
            for adjusted in (base.value - abs(adjustment), base.value + abs(adjustment)):
                match = printed.get(adjusted)
                if match and base.kind is not Kind.ROUNDED_TOTAL and match.row > base.row:
                    candidates.append((match, 5.0))
    if not candidates:
        return _total_from_payment(amounts, items)

    best: tuple[float, int, TotalResult] | None = None
    for source, rank in candidates:
        evidence, conflicts = _evidence_for(source.value, source, amounts, items)
        if source.unclear:
            conflicts.append("the total may contain a space inside the number")
        score = rank + 0.75 * len(evidence) - 0.75 * len(conflicts)
        if "payment minus change equals total" in evidence:
            score += 1.5
        trust = _trust(evidence, (0.55, 0.88, 0.97))
        if source.borrowed:
            trust -= 0.15
        result = TotalResult(
            source.value,
            source.label or None,
            round(trust * source.confidence, 4),
            evidence,
            conflicts,
            source.row,
        )
        if best is None or (score, source.row) > best[:2]:
            best = (score, source.row, result)
    assert best is not None
    return best[2]


# --------------------------------------------------------------------------- date


@dataclass
class DateResult:
    value: dt.date | None = None
    raw: str | None = None
    confidence: float = 0.0
    ambiguous: bool = False
    others: int = 0  # different dates also printed on the receipt
    row: int | None = None


_NOT_PURCHASE_DATE = re.compile(
    r"\bEXP|EXPIR|VALID|BEST BEFORE|USE BY|BIRTH|UNTIL|RETURN|REFUND|EXCHANGE|OFFER|PROMO|REDEEM|VISIT"
    r"|\bNEXT\b|DELIVERY|APPOINTMENT|PICK\s?UP|COLLECT|\bRENEW"
    r"|WARRANTY|\bDUE\b|\bSINCE\b"
    # An event or offer: "25 AUG - 3 Sept 2017", "01/08/2017 - 31/08/2017".
    r"|\d{1,2}\s?[A-Z]{3,9}\s?(?:-|TO)\s?\d{1,2}\s?[A-Z]{3}"
    r"|\d{2,4}\s?(?:-|TO)\s?\d{1,2}[/.]\d{1,2}[/.]\d{2}",
    re.IGNORECASE,
)
_TIME = re.compile(r"\d{1,2}:\d{2}")


def extract_date(rows: Sequence[Row], order: DateOrder | None, today: dt.date | None = None) -> DateResult:
    scored: dict[dt.date, tuple[float, DateResult]] = {}
    for index, row in enumerate(rows):
        for parsed in find_dates(row.text, order, today):
            if _NOT_PURCHASE_DATE.search(row.text):
                continue
            labelled = bool(re.search(r"\bDATE\b|\bTARIKH\b", row.text, re.IGNORECASE))
            timed = bool(_TIME.search(row.text))
            score = 1.0 + labelled + timed
            base = (
                0.55
                if parsed.ambiguous
                else 0.7
                if parsed.repaired
                else (0.96 if labelled or timed else 0.88)
            )
            if not (labelled or timed) and re.search(r"[A-Za-z]{3}", parsed.raw):
                base = min(base, 0.75)  # a written-out month with nothing beside it may be an event
            confidence = round(base * _token_confidence(row, parsed.start), 4)
            result = DateResult(parsed.value, parsed.raw, confidence, parsed.ambiguous, row=index)
            old = scored.get(parsed.value)
            scored[parsed.value] = (
                (score, result)
                if old is None
                else (old[0] + score, max(old[1], result, key=lambda r: r.confidence))
            )
    if not scored:
        return DateResult()
    ranked = sorted(scored.values(), key=lambda s: s[0], reverse=True)
    best = ranked[0][1]
    best.others = len(ranked) - 1
    return best


# -------------------------------------------------------------------------- store


@dataclass
class StoreResult:
    value: str | None = None
    confidence: float = 0.0
    rows: tuple[int, int] | None = None  # first and last line of the name


_BUSINESS = re.compile(
    r"\bSDN|BHD\b|\bS/B\b|\bMART\b|\bBISTRO\b|\bLTD\b|\bLLC\b|\bINC\b|\bPLC\b|\bCORP\b|\bENTERPRISE\b|\bTRADING\b|\bMARKETING\b"
    r"|\bRESTAURANT\b|\bRESTORAN\b|\bSUPERMARKET\b|\bPASARAYA\b|\bKEDAI\b|\bPERNIAGAAN\b|\bHARDWARE\b"
    r"|\bCAFE\b|\bBAKERY\b|\bPHARMACY\b|\bSTATIONERY\b|\bMINI\s?MARKE?T\b|\bHOLDINGS?\b",
    re.IGNORECASE,
)
_NOT_STORE = re.compile(
    r"\b(?:POWERED|SPONSORED|OWNE[DR]|OPERATED|POS|SOFTWARE) BY\b|DIMILIKI|\bPARTNER\b|SHOPPING WITH"
    r"|\b(?:BILL|SOLD|SHIP|DELIVER) TO\b|\bCUSTOMER\b|\bMEMBER\b|\bATTN\b|CARD\s?HOLDER"
    r"|\bVISA\b|MASTER\s?CARD|\bAMEX\b|AMERICAN EXPRESS|FIRST DATA|VERIFONE|\bTERMINAL\b"
    r"|SEE BACK|CHANCE|TO WIN|\bID\s?#|FEEDBACK|SURVEY|THANK|WELCOME|\bINVOICE\b|\bRECEIPT\b|\bCOPY\b"
    r"|\bTEL\b|\bFAX\b|\bPHONE\b|WWW\.|HTTP|@|\bGST\b|\bREG\b|\bROC\b|\bDATE\b|\bCASHIER\b"
    r"|\bCASH BILL\b|SAVE MONEY|LOW PRICE|\bOPEN\b|\bMANAGER\b|\bTABLE\b|\bHOURS?\b|\bORDER\b"
    r"|\bDOC(?:UMENT)?\b",
    re.IGNORECASE,
)
_ADDRESS = re.compile(
    r"^\W*(?:NO\.?|LOT|JALAN|JLN|TAMAN|PUSAT|BANDAR|KAWASAN|UNIT|BLOCK|GROUND|LEVEL|PT)\b|\b\d{5}\b"
    r"|\b(?:JALAN|STREET|ROAD|AVENUE|AVE|BLVD|DRIVE|HWY|RD|ST|DR)\b\.?,?\s*$",
    re.IGNORECASE,
)


_STREET = re.compile(
    r"^\W*(?:NO|LOT|UNIT|BLOCK)\b\.?\s*\d|\b(?:JALAN|JLN|TAMAN|BANDAR|KAWASAN)\b", re.IGNORECASE
)


def _header_end(rows: Sequence[Row]) -> int:
    """First row that is clearly past the header: an amount, a date or the item table."""
    for index, row in enumerate(rows):
        if index and (find_money(row.text) or _COLUMN_HEADER(row.text)):
            return index
    return len(rows)


_REGISTRATION = re.compile(
    r"\W*\([^()]*\d{4}[^()]*\)?\W*$|\W*\b(?:NO\.?\s*)?[A-Z]{0,2}\d{5,}(?:\s?-\s?[A-Z0-9])?\W*$",
    re.IGNORECASE,
)
_LEGAL_SUFFIX = re.compile(r"BHD\b|\bS/B\b|\bLTD\b|\bLLC\b|\bINC\b|\bPLC\b|\bCORP\b", re.IGNORECASE)
_CONTINUATION = re.compile(
    r"\W*(?:SDN|BHD|CO|ENTERPRISE|TRADING|MARKETING|HOLDINGS?|LTD|AND)\b|\s*&", re.IGNORECASE
)


@dataclass
class _HeaderLine:
    index: int
    text: str
    size: float  # print height relative to the rest of the receipt
    row: Row


def _header_lines(rows: Sequence[Row]) -> list[_HeaderLine]:
    """Header lines that could be (part of) a merchant name, without registration numbers."""
    typical = median(r.height for r in rows) or 1.0
    lines = []
    for index, row in enumerate(rows[: min(_header_end(rows), 14)]):
        text = _REGISTRATION.sub("", row.text).strip(" .,-:;*")
        letters = sum(ch.isalpha() for ch in text)
        if letters < 3 or letters < 0.5 * len(text.replace(" ", "")):
            continue
        if _NOT_STORE.search(text) or _ADDRESS.search(text):
            continue
        if re.match(r"\d+\W", text) and not _BUSINESS.search(text):
            continue  # a street number, unlike "99 SPEED MART"
        lines.append(_HeaderLine(index, text, row.height / typical, row))
    return lines


def _continues(name: str, last: _HeaderLine, following: _HeaderLine) -> bool:
    """Whether ``following`` is the next printed line of the same merchant name."""
    gap = following.row.y - last.row.y
    ratio = following.row.height / max(last.row.height, 1.0)
    logo = last.size >= 1.5 and following.size >= 1.3 and len(following.row.tokens) == 1
    if following.index != last.index + 1 or gap > 2.5 * last.row.height:
        return False
    if not (0.3 if logo else 0.6) < ratio < 1.7:
        return False
    if name.endswith("&") or name.count("(") > name.count(")"):
        return True
    if logo and re.fullmatch(r"[A-Za-z&' ]{3,}", following.text):
        return True  # "WHOLE / FOODS / MARKET"
    if _LEGAL_SUFFIX.search(name):
        return False
    distinctive = re.findall(r"[A-Z]{3,}", _BUSINESS.sub(" ", following.text.upper()))
    return bool(_CONTINUATION.match(following.text)) or not distinctive


def extract_store(rows: Sequence[Row]) -> StoreResult:
    if not rows:
        return StoreResult()
    lines = _header_lines(rows)
    everything = re.sub(r"[^A-Z0-9]", "", " ".join(r.text for r in rows).upper())
    best: tuple[float, StoreResult] | None = None
    earlier: list[tuple[float, str]] = []  # size and first word of plausible names printed above
    position = 0
    while position < len(lines):
        first = last = lines[position]
        name, confidence = first.text, first.row.confidence
        # Scans in some collections carry a person's name typed above the receipt in lower case.
        typed_note = first.text.islower()
        position += 1
        while not typed_note and position < len(lines) and _continues(name, last, lines[position]):
            last = lines[position]
            name = f"{name} {last.text}"
            confidence = min(confidence, last.row.confidence)
            position += 1
        business = bool(_BUSINESS.search(name))
        key = re.sub(r"[^A-Z0-9]", "", name.upper())
        repeated = len(key) >= 4 and everything.count(key) > 1
        score = 3.0 * business + 1.5 * min(first.size, 2.5) + repeated - 0.12 * first.index - 3.0 * typed_note
        generic = not re.search(r"[A-Z0-9]{2,}", _BUSINESS.sub(" ", name.upper()))
        if typed_note or generic:  # "RESTAURANT" alone does not name anyone
            trust = 0.4
        elif business or (repeated and first.size >= 1.2):
            trust = 0.95
        elif first.size >= 1.5:
            trust = 0.9
        else:
            trust = 0.65
        # "KOPI TIGA" above "KOPI TIGA SUDUT SDN BHD" is one shop; two unrelated names are a question.
        opening = next(iter(re.findall(r"[A-Z0-9]{3,}", name.upper())), key)
        if any(size >= 0.9 * first.size and word != opening for size, word in earlier):
            trust = min(trust, 0.75)  # brand, owner and sponsor names are easily confused
        if not typed_note:
            earlier.append((first.size, opening))
        if best is None or score > best[0]:
            best = (score, StoreResult(name, round(trust * confidence, 4), (first.index, last.index)))
    return best[1] if best else StoreResult()


# -------------------------------------------------------------------------- items


@dataclass
class Item:
    name: str
    price: Decimal
    confidence: float
    row: int


_HEADER_WORDS = re.compile(
    r"\b(?:QTY|QUANTITY|PRICE|AMOUNT|AMT|DESC(?:RIPTION)?|ITEM|DISC|TOTAL|TAX|RM|CODE|UNIT|U\.?PRICE"
    r"|S/PRICE|UOM|NO|SST|GST|PCS|EA)\b",
    re.IGNORECASE,
)


def _COLUMN_HEADER(text: str) -> bool:
    """A table heading: at least two column words and little else."""
    if re.search(r"\d", text):
        return False
    words = re.findall(r"[A-Za-z/.]+", text)
    hits = _HEADER_WORDS.findall(text)
    # "TAX AMT" alone is a summary line, so one word must be specific to an item table.
    specific = re.search(r"QTY|QUANTITY|DESC|ITEM|PRICE|U/P|UOM", text, re.IGNORECASE)
    return bool(specific) and len(hits) >= 2 and len(hits) >= 0.5 * len(words)


_CODE = re.compile(r"\b[A-Z]{0,2}\d{5,}[A-Z]{0,2}\b", re.IGNORECASE)
_QUANTITY = re.compile(
    r"\b\d+(?:[.,]\d+)?\s?(?:kg|g|lbs?|1b|pcs?|ea|unit)?\s?(?:@|\s[x×*]\s)\s?(?:rm|\$)?\s?\d+(?:[.,]\d+)?.*$"
    r"|\b\d+\s?(?:pcs?|unit|ea)\b"
    r"|\b\d+[.,]\d+\s?(?:kg|lbs?|1b|oz)\b\s?@?"
    r"|\bAT\s+\d+\s*F?\s+FOR\b.*$|\bTARE\b.*$",
    re.IGNORECASE,
)


_LETTER = r"[^\W\d_]"
_UNIT_LINE = re.compile(rf"\d+(?:[.,]\d+)?\s?[x×*]?\s*(?:{_LETTER}{{1,5}})?\W*")


def _name(text: str, priced: bool = True) -> str:
    """The descriptive part of an item line, without codes, quantities and tax flags."""
    if priced:
        text = _QUANTITY.sub(" ", text)
    text = _CODE.sub(" ", text)
    text = re.sub(r"^\W*(?:SR|ZRL?|TX|\*?WT)\b[\s-]*", " ", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"(?:\s+(?:RM|[A-Z]|\d{1,3}|[$*@#=-]+))+\s*$", " ", f" {text}")
    text = re.sub(r"\s+", " ", text).strip(" -:;,.|*$")
    if re.fullmatch(r"[A-Za-z]{1,3}-?\d+[A-Za-z]?", text):
        return ""  # a short stock code such as E8318
    letters = re.findall(_LETTER, text)
    if len(letters) >= 3 or any(ch > "\u2e7f" for ch in letters):
        return text  # Chinese and Japanese names can be very short
    return text if len(letters) == 2 and re.search(r"[A-Za-z]\d|\d[A-Za-z]", text) else ""


def _repair_spaced_prices(row: Row) -> str:
    """In a table of prices, a box holding only "4 30" is 4.30 with a faint decimal point."""
    return " ".join(re.sub(r"^(\d{1,4}) (\d{2})$", r"\1.\2", t.text) for t in row.tokens)


_STOP = {Kind.BALANCE, Kind.TOTAL, Kind.GRAND_TOTAL, Kind.ROUNDED_TOTAL, Kind.COUNT}
_SKIP = {Kind.SUBTOTAL, Kind.DISCOUNT, Kind.ROUNDING, Kind.TAX, Kind.CHANGE}
_NOT_ITEM = re.compile(
    r"\bTEL\b|\bFAX\b|\bGST\s*(?:ID|REG|NO)|\bINVOICE\b|\bCASHIER\b|\bDATE\b|\bST#|\bTE#|\bMANAGER\b"
    r"|\bREG\b|\bVOID(?:ED)?\b|\bHRS\b|\bMEMBER\b|\bTAX\s?INVOICE\b|\d{1,2}:\d{2}",
    re.IGNORECASE,
)


def extract_items(rows: Sequence[Row]) -> list[Item]:
    """Line items between the table heading (if printed) and the first total.

    Subtotals are skipped, not treated as the end: some tills print one part-way through.
    """
    start = 0
    for index, row in enumerate(rows):
        if _COLUMN_HEADER(row.text):
            start = index + 1
        elif (start and find_money(row.text)) or classify(row.text) in _TOTAL_RANK:
            break  # past this point a heading belongs to the tax summary
    items: list[Item] = []
    after_subtotal = False
    pending: tuple[str, float, int] | None = None
    awaiting: tuple[Money, float, int] | None = None  # an amount whose name is on the next line
    named_below = False  # this receipt prints each name under its amount
    for index in range(start, len(rows)):
        row = rows[index]
        text = _repair_spaced_prices(row) if start else row.text
        kind = classify(text)
        money = find_money(text)
        # Words such as TAX, CASH or TOTAL can occur in product names, so only a label that is
        # not followed by a product code ends the list.
        if kind in _STOP and not _CODE.search(text):
            if kind is Kind.COUNT and not re.search(r"\d", text):
                continue  # a damaged table heading, not an item count
            break
        if _NOT_ITEM.search(text) or (not start and not items and _STREET.search(text)):
            pending = None
            continue
        if kind in _SKIP and not _CODE.search(text):
            after_subtotal = after_subtotal or kind is Kind.SUBTOTAL
            continue
        if after_subtotal and not _CODE.search(text):
            continue  # below a subtotal only a line with a product code is still an item
        if not money:
            name = _name(text, priced=False)
            wordy = (
                re.search(rf"{_LETTER}{{3}}|[\u2e80-\u9fff]", name)
                or len(re.findall(r"\S*[A-Za-z]\S*", name)) >= 3
            )
            if not name or not wordy:
                continue
            if awaiting and index - awaiting[2] == 1:
                items.append(Item(name, awaiting[0].amount, min(awaiting[1], row.confidence), awaiting[2]))
                awaiting, named_below = None, True
            elif named_below:
                items[-1].name += f" {name}"  # the description continues on another line
            else:
                pending = (name, row.confidence, index)
            continue
        awaiting = None
        price = money[-1]
        if price.amount <= ZERO:
            continue
        confidence = _token_confidence(row, price.start)
        before = text[: money[0].start]
        name = _name(before)
        if _UNIT_LINE.fullmatch(before.strip()) and (named_below or (pending and index - pending[2] == 1)):
            name = ""  # "1 PKT": the quantity and unit of the item named on the line above
        if name:
            # "2 KG" style fragments are quantities that belong to the line above.
            items.append(Item(name, price.amount, min(confidence, row.confidence), index))
            pending = None
        elif pending and index - pending[2] <= 2:
            items.append(Item(pending[0], price.amount, min(confidence, pending[1]), index))
            pending = None
        else:
            awaiting = (price, confidence, index)
    return items


_NOT_A_SALE = re.compile(
    r"\bCREDIT\s*NOTE\b|\bDECLINED\b|\bNOT (?:APPROVED|COMPLETED|AUTHORI[SZ]ED)\b|\bQUOTATION\b"
    r"|\bPRO\s?-?FORMA\b|\bTRAINING MODE\b|\bNOT A (?:SALE|RECEIPT)\b|\d[.,]\d{2}\s?CR\b",
    re.IGNORECASE,
)
# These words mean a cancelled or reversed sale in a short line, but not in a sentence about the rules
# ("NO CASH REFUND", "RETURNS WITHIN 7 DAYS").
_REVERSED = re.compile(
    r"\bVOID(?:ED)?\b|\bCANCELL?ED\b|\bREFUND(?:ED)?\b|\bRETURN(?:ED)?\b|\bESTIMATE\b", re.IGNORECASE
)
_POLICY = re.compile(
    r"\b(?:NO CASH|NO REFUND|NO RETURN|NON|NOT|POLICY|WITHIN|DAYS?|ONLY WITH|IF|OR|BE|CAN|MAY|EXCHANGE|COME"
    r"|YOUR|BY|ITEMS?)\b",
    re.IGNORECASE,
)


def not_a_purchase(rows: Sequence[Row]) -> bool:
    """Credit notes, refunds, voided or declined slips and quotations are not spending."""
    return any(
        _NOT_A_SALE.search(row.text)
        or (
            _REVERSED.search(row.text)
            and not _POLICY.search(row.text)
            and len(re.findall(r"[A-Za-z]{2,}", row.text)) <= 5
        )
        for row in rows
    )


def names_match(left: str, right: str, threshold: float = 0.8) -> bool:
    """Case- and punctuation-insensitive similarity, used for evaluation."""
    a, b = (re.sub(r"[^A-Z0-9]", "", s.upper()) for s in (left, right))
    return bool(a and b) and (a == b or SequenceMatcher(None, a, b).ratio() >= threshold)

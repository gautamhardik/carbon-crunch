"""Where on the paper each value, and each fact supporting it, was found."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from receipt_reader.fields import (
    ITEMS_AGREE,
    SINGLE_ITEM_AGREES,
    Amount,
    DateResult,
    Item,
    Kind,
    StoreResult,
    TotalResult,
)
from receipt_reader.layout import Point, Row
from receipt_reader.schema import Layout, Mark, Proof, Word

_ROLE = {
    Kind.SUBTOTAL: "subtotal",
    Kind.TAX: "tax",
    Kind.DISCOUNT: "discount",
    Kind.ROUNDING: "rounding",
    Kind.TENDER: "payment",
    Kind.CHANGE: "change",
    Kind.BALANCE: "other_total",
    Kind.TOTAL: "other_total",
    Kind.GRAND_TOTAL: "other_total",
    Kind.ROUNDED_TOTAL: "other_total",
}

#: Which marks each fact rests on.
_BASIS = {
    "payment minus change equals total": ("payment", "change"),
    "payment equals total": ("payment",),
    "subtotal and tax add up to total": ("subtotal", "tax", "discount", "rounding"),
    ITEMS_AGREE: ("item",),
    SINGLE_ITEM_AGREES: ("item",),
    "total printed more than once": ("other_total",),
    "the payment does not match the total": ("payment", "change"),
    "another total on the receipt is different": ("other_total",),
    "an amount after the total is not explained": ("tax", "discount"),
}


def _quad(rows: Iterable[Row]) -> list[Point]:
    """Four corners around whole rows, clockwise from top left, following any tilt."""
    chosen = list(rows)
    first, last = chosen[0], chosen[-1]
    left = min((t for r in chosen for t in r.tokens), key=lambda t: t.box[0][0])
    right = max((t for r in chosen for t in r.tokens), key=lambda t: t.box[1][0])
    if len(chosen) == 1:
        corners = (left.box[0], right.box[1], right.box[2], left.box[3])
    else:
        top = min(p[1] for t in first.tokens for p in t.box)
        bottom = max(p[1] for t in last.tokens for p in t.box)
        x0, x1 = left.box[0][0], right.box[1][0]
        corners = ((x0, top), (x1, top), (x1, bottom), (x0, bottom))
    return [(round(x, 1), round(y, 1)) for x, y in corners]


def trace(
    rows: Sequence[Row],
    size: tuple[int, int],
    quarter_turns: int,
    amounts: Sequence[Amount],
    store: StoreResult,
    date: DateResult,
    items: Sequence[Item],
    total: TotalResult,
) -> Layout:
    marks: list[Mark] = []

    def mark(role: str, value: str | float, first: int, last: int | None = None) -> None:
        span = rows[first : (last if last is not None else first) + 1]
        marks.append(Mark(id=len(marks), role=role, value=str(value), box=_quad(span)))

    if store.value is not None and store.rows is not None:
        mark("store", store.value, *store.rows)
    if date.value is not None and date.row is not None:
        mark("date", date.value.isoformat(), date.row)
    for item in items:
        mark("item", f"{item.price:.2f}", item.row)
    used = {total.row}
    if total.value is not None and total.row is not None:
        mark("total", f"{total.value:.2f}", total.row)
    for amount in amounts:
        role = _ROLE.get(amount.kind)
        if role is None or amount.row in used or not amount.value:
            continue
        used.add(amount.row)
        mark(role, f"{amount.value:.2f}", amount.row)

    proofs = [
        Proof(text=text, agrees=agrees, marks=[m.id for m in marks if m.role in _BASIS.get(text, ())])
        for facts, agrees in ((total.evidence, True), (total.conflicts, False))
        for text in facts
    ]
    words = [
        Word(text=t.text, box=[(round(x, 1), round(y, 1)) for x, y in t.box], confidence=t.confidence)
        for row in rows
        for t in row.tokens
    ]
    return Layout(
        width=size[0], height=size[1], quarter_turns=quarter_turns, words=words, marks=marks, proofs=proofs
    )

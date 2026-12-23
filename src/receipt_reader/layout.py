"""Turn OCR boxes into text rows, correcting for tilted photographs."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from statistics import median
from typing import Any

Point = tuple[float, float]


@dataclass(frozen=True)
class Token:
    """One recognised piece of text with its four corner points and OCR score."""

    text: str
    box: tuple[Point, Point, Point, Point]
    confidence: float

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Token:
        points = tuple((float(x), float(y)) for x, y in raw["bbox"])
        if len(points) != 4:
            raise ValueError("a token box needs exactly four points")
        return cls(str(raw["text"]), points, float(raw["confidence"]))

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "bbox": [[round(x, 1), round(y, 1)] for x, y in self.box],
            "confidence": round(self.confidence, 4),
        }

    @property
    def width(self) -> float:
        return math.dist(self.box[0], self.box[1])

    @property
    def height(self) -> float:
        return math.dist(self.box[0], self.box[3])

    @property
    def center(self) -> Point:
        return (sum(p[0] for p in self.box) / 4, sum(p[1] for p in self.box) / 4)


@dataclass
class Row:
    """Tokens printed on the same line, left to right."""

    tokens: list[Token] = field(default_factory=list)
    y: float = 0.0
    height: float = 0.0

    @property
    def text(self) -> str:
        return " ".join(t.text for t in self.tokens)

    @property
    def confidence(self) -> float:
        """Weakest token score: a row is only as reliable as its worst part."""
        return min((t.confidence for t in self.tokens), default=0.0)


def _angle(token: Token) -> float:
    return math.atan2(token.box[1][1] - token.box[0][1], token.box[1][0] - token.box[0][0])


def _straighten(tokens: Sequence[Token]) -> list[tuple[float, float, Token]]:
    """(y, x, token) with tilt removed.

    A crumpled or curled receipt is tilted by different amounts along its length, so each token
    uses the median angle of the wide boxes near it and falls back to the whole page.
    """
    wide = [
        (t.center[1], _angle(t))
        for t in tokens
        if t.width > 3 * max(t.height, 1.0) and abs(_angle(t)) < math.radians(30)
    ]
    overall = median(a for _, a in wide) if len(wide) >= 3 else 0.0
    placed = []
    for token in tokens:
        x, y = token.center
        reach = 5 * max(token.height, 1.0)
        near = [a for wy, a in wide if abs(wy - y) <= reach]
        angle = median(near) if len(near) >= 5 else overall
        placed.append((y - x * math.tan(angle), x, token))
    return sorted(placed, key=lambda p: p[0])


def build_rows(tokens: Iterable[Token]) -> list[Row]:
    """Group tokens into rows, top to bottom."""
    items = [t for t in tokens if t.text.strip()]
    if not items:
        return []
    placed = _straighten(items)
    rows: list[Row] = []
    xs: list[list[tuple[float, Token]]] = []
    for y, x, token in placed:
        if rows:
            row = rows[-1]
            limit = 0.5 * min(max(row.height, 1.0), max(token.height, 1.0))
            overlaps = any(abs(x - ox) < 0.4 * (token.width + o.width) for ox, o in xs[-1])
            if abs(y - row.y) <= limit and not overlaps:
                count = len(row.tokens)
                row.y = (row.y * count + y) / (count + 1)
                row.height = (row.height * count + token.height) / (count + 1)
                row.tokens.append(token)
                xs[-1].append((x, token))
                continue
        rows.append(Row([token], y, token.height))
        xs.append([(x, token)])
    for row, placed_tokens in zip(rows, xs, strict=True):
        row.tokens = [t for _, t in sorted(placed_tokens, key=lambda p: p[0])]
    return rows

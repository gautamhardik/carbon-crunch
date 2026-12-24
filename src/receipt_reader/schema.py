"""The JSON contract returned by the CLI and the API."""

from __future__ import annotations

import datetime as dt
from enum import StrEnum
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "2.1"
T = TypeVar("T")


class Status(StrEnum):
    SUCCESS = "SUCCESS"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    PARTIAL = "PARTIAL"
    NO_TEXT_FOUND = "NO_TEXT_FOUND"
    INVALID_IMAGE = "INVALID_IMAGE"
    OCR_FAILED = "OCR_FAILED"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExtractedField(_Model, Generic[T]):
    value: T | None = None
    raw_value: str | None = Field(None, description="Text on the receipt the value was read from")
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    review_required: bool = True


class TotalField(ExtractedField[float]):
    evidence: list[str] = Field(
        default_factory=list, description="Other facts on the receipt that agree with this total"
    )


class LineItem(_Model):
    name: str
    price: float
    confidence: float = Field(ge=0.0, le=1.0)
    review_required: bool


class ImageQuality(_Model):
    width: int
    height: int
    sharpness: float = Field(description="Variance of the Laplacian; higher is sharper")
    contrast: float = Field(description="1st to 99th percentile brightness range, 0 to 255")
    brightness: float
    quality_class: str = Field(description="GOOD, DEGRADED or POOR. Informational only.")


Corner = tuple[float, float]


class Word(_Model):
    text: str
    box: list[Corner] = Field(description="Corners in pixels, clockwise from top left")
    confidence: float


class Mark(_Model):
    id: int
    role: str = Field(
        description="store, date, item, total, subtotal, tax, discount, rounding, payment, change"
        " or other_total"
    )
    value: str
    box: list[Corner]


class Proof(_Model):
    text: str
    agrees: bool
    marks: list[int] = Field(description="Ids of the marks this fact rests on")


class Layout(_Model):
    """Positions on the page after turning it anticlockwise by ``quarter_turns``."""

    width: int
    height: int
    quarter_turns: int
    words: list[Word]
    marks: list[Mark]
    proofs: list[Proof]


class ReceiptOutput(_Model):
    schema_version: str = SCHEMA_VERSION
    receipt_id: str
    source_sha256: str | None = Field(None, description="Hash of the input file, for deduplication")
    status: Status
    image_quality: ImageQuality | None = None
    store_name: ExtractedField[str] = Field(default_factory=ExtractedField[str])
    date: ExtractedField[dt.date] = Field(default_factory=ExtractedField[dt.date])
    currency: str | None = Field(None, description="ISO 4217 code, or null if not determinable")
    items: list[LineItem] = Field(default_factory=list)
    total_amount: TotalField = Field(default_factory=TotalField)
    overall_confidence: float = Field(
        0.0, ge=0.0, le=1.0, description="Lowest confidence among store, date and total"
    )
    review_required: bool = True
    review_reasons: list[str] = Field(default_factory=list)
    layout: Layout | None = Field(None, description="Present only when asked for")

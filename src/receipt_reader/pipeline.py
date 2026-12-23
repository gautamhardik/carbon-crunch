"""From image bytes to a structured receipt."""

from __future__ import annotations

import datetime as dt
import hashlib
import logging
from collections.abc import Sequence
from pathlib import Path

from receipt_reader.config import Settings
from receipt_reader.errors import InvalidImageError, OcrError
from receipt_reader.fields import (
    ITEMS_AGREE,
    SINGLE_ITEM_AGREES,
    extract_date,
    extract_items,
    extract_store,
    extract_total,
    label_amounts,
    not_a_purchase,
)
from receipt_reader.images import decode_image, measure_quality
from receipt_reader.layout import Token, build_rows
from receipt_reader.ocr import OcrEngine, RapidOcrEngine
from receipt_reader.schema import (
    ExtractedField,
    ImageQuality,
    LineItem,
    ReceiptOutput,
    Status,
    TotalField,
)
from receipt_reader.trace import trace
from receipt_reader.values import detect_locale, printed_currencies

logger = logging.getLogger(__name__)


def interpret(
    receipt_id: str,
    tokens: Sequence[Token],
    settings: Settings,
    *,
    quality: ImageQuality | None = None,
    source_sha256: str | None = None,
    today: dt.date | None = None,
    page: tuple[tuple[int, int], int] | None = None,
) -> ReceiptOutput:
    """Extract fields from recognised text. Pure: no image, engine or file access.

    ``page`` is the size of the page as read and how far it was turned; positions are included if given.
    """
    rows = build_rows(tokens)
    if not rows:
        return ReceiptOutput(
            receipt_id=receipt_id,
            source_sha256=source_sha256,
            status=Status.NO_TEXT_FOUND,
            image_quality=quality,
            review_reasons=["no text was found in the image"],
        )
    threshold = settings.review_threshold
    locale = detect_locale("\n".join(r.text for r in rows))
    printed = set().union(*(printed_currencies(r.text) for r in rows))
    currency = locale.currency or (next(iter(printed)) if len(printed) == 1 else None)
    currency = currency or settings.default_currency
    order = locale.date_order or settings.default_date_order

    items = extract_items(rows)
    store = extract_store(rows)
    date = extract_date(rows, order, today)
    amounts = label_amounts(rows)
    total = extract_total(amounts, [i.price for i in items])

    reasons: list[str] = []
    for label, value, confidence in (
        ("store name", store.value, store.confidence),
        ("date", date.value, date.confidence),
        ("total", total.value, total.confidence),
    ):
        if value is None:
            reasons.append(f"{label} was not found")
        elif confidence < threshold:
            reasons.append(f"{label} is uncertain ({confidence:.2f})")
    reasons += total.conflicts
    if date.ambiguous:
        reasons.append("day and month could be swapped")
    if date.others:
        reasons.append("more than one date is printed")
    if printed - {currency}:
        reasons.append("amounts are printed in more than one currency")
        currency = None  # which one belongs to the total is for a person to say
    if not_a_purchase(rows):
        reasons.append("this looks like a refund, voided or declined slip, or quotation, not a purchase")
    if currency is None:
        reasons.append("currency could not be determined")

    missing = store.value is None or date.value is None or total.value is None
    status = Status.PARTIAL if missing else Status.REVIEW_REQUIRED if reasons else Status.SUCCESS
    items_agree = ITEMS_AGREE in total.evidence or SINGLE_ITEM_AGREES in total.evidence
    return ReceiptOutput(
        receipt_id=receipt_id,
        source_sha256=source_sha256,
        status=status,
        image_quality=quality,
        store_name=ExtractedField[str](
            value=store.value,
            raw_value=store.value,
            confidence=store.confidence,
            review_required=store.confidence < threshold,
        ),
        date=ExtractedField[dt.date](
            value=date.value,
            raw_value=date.raw,
            confidence=date.confidence,
            review_required=date.confidence < threshold or date.ambiguous or date.others > 0,
        ),
        currency=currency,
        items=[
            LineItem(
                name=i.name,
                price=float(i.price),
                # Items are only trusted once they are reconciled with the total.
                confidence=round(i.confidence * (1.0 if items_agree else 0.6), 4),
                review_required=not items_agree or i.confidence < threshold,
            )
            for i in items
        ],
        total_amount=TotalField(
            value=float(total.value) if total.value is not None else None,
            raw_value=total.raw,
            confidence=total.confidence,
            review_required=total.confidence < threshold or bool(total.conflicts),
            evidence=total.evidence,
        ),
        overall_confidence=min(store.confidence, date.confidence, total.confidence),
        review_required=bool(reasons),
        review_reasons=reasons,
        layout=trace(rows, *page, amounts, store, date, items, total) if page else None,
    )


class ReceiptPipeline:
    """Thread-safe as long as the OCR engine is."""

    def __init__(self, settings: Settings | None = None, engine: OcrEngine | None = None) -> None:
        self.settings = settings or Settings()
        self.engine: OcrEngine = engine or RapidOcrEngine(self.settings.ocr_threads)

    def process_bytes(self, receipt_id: str, data: bytes, *, layout: bool = False) -> ReceiptOutput:
        """Process one image. Bad input and OCR failures are reported in ``status``."""
        return self.process_with_tokens(receipt_id, data, layout=layout)[0]

    def process_with_tokens(
        self, receipt_id: str, data: bytes, *, layout: bool = False
    ) -> tuple[ReceiptOutput, list[Token]]:
        digest = hashlib.sha256(data).hexdigest()
        try:
            image = decode_image(data, self.settings)
        except InvalidImageError as exc:
            return self._failed(receipt_id, digest, Status.INVALID_IMAGE, str(exc)), []
        quality = measure_quality(image)
        try:
            tokens, turns = self.engine.read(image)
        except OcrError as exc:
            logger.exception("OCR failed for %s", receipt_id)
            return self._failed(receipt_id, digest, Status.OCR_FAILED, str(exc), quality), []
        height, width = image.shape[:2]
        size = (height, width) if turns % 2 else (width, height)
        output = interpret(
            receipt_id,
            tokens,
            self.settings,
            quality=quality,
            source_sha256=digest,
            page=(size, turns) if layout else None,
        )
        return output, tokens

    def process_file(self, path: Path, receipt_id: str | None = None) -> ReceiptOutput:
        return self.process_bytes(receipt_id or path.stem, path.read_bytes())

    @staticmethod
    def _failed(
        receipt_id: str,
        digest: str,
        status: Status,
        reason: str,
        quality: ImageQuality | None = None,
    ) -> ReceiptOutput:
        return ReceiptOutput(
            receipt_id=receipt_id,
            source_sha256=digest,
            status=status,
            image_quality=quality,
            review_reasons=[reason],
        )


__all__ = ["ReceiptPipeline", "interpret"]

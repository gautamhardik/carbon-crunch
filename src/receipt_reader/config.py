"""Runtime settings, overridable through ``RECEIPT_READER_*`` environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

DateOrder = Literal["DMY", "MDY"]


def _env_int(name: str, default: int, minimum: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """Immutable settings shared by the CLI, the API and the evaluator."""

    #: A required field scoring below this sends the receipt to a person.
    review_threshold: float = 0.80
    #: Used only when the receipt itself does not reveal its currency or date order.
    default_currency: str | None = None
    default_date_order: DateOrder | None = None
    max_image_bytes: int = 15 * 1024 * 1024
    max_image_pixels: int = 50_000_000
    #: 0 lets ONNX Runtime decide.
    ocr_threads: int = 0
    #: Receipts processed at the same time by the API.
    max_concurrency: int = 1
    #: Requests allowed to wait for a free slot before the API answers 503.
    max_queue: int = 8
    #: Seconds a client may take to send its file.
    upload_timeout: int = 60
    api_key: str | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.review_threshold <= 1.0:
            raise ValueError("review_threshold must be between 0 and 1")
        if self.default_date_order not in (None, "DMY", "MDY"):
            raise ValueError("default_date_order must be DMY or MDY")
        if self.api_key is not None and not (self.api_key.isascii() and self.api_key.isprintable()):
            raise ValueError("the API key may only contain printable ASCII characters")
        currency = self.default_currency
        if currency is not None and not (len(currency) == 3 and currency.isalpha()):
            raise ValueError("default_currency must be a three-letter ISO 4217 code")

    @classmethod
    def from_env(cls) -> Settings:
        prefix = "RECEIPT_READER_"
        threshold = os.environ.get(prefix + "REVIEW_THRESHOLD")
        order = (os.environ.get(prefix + "DATE_ORDER") or "").strip().upper() or None
        currency = (os.environ.get(prefix + "CURRENCY") or "").strip().upper() or None
        return cls(
            review_threshold=float(threshold) if threshold else cls.review_threshold,
            default_currency=currency,
            default_date_order=order,  # type: ignore[arg-type]  # validated in __post_init__
            max_image_bytes=_env_int(prefix + "MAX_IMAGE_BYTES", cls.max_image_bytes, 1),
            max_image_pixels=_env_int(prefix + "MAX_IMAGE_PIXELS", cls.max_image_pixels, 1),
            ocr_threads=_env_int(prefix + "OCR_THREADS", cls.ocr_threads, 0),
            max_concurrency=_env_int(prefix + "MAX_CONCURRENCY", cls.max_concurrency, 1),
            max_queue=_env_int(prefix + "MAX_QUEUE", cls.max_queue, 0),
            upload_timeout=_env_int(prefix + "UPLOAD_TIMEOUT", cls.upload_timeout, 1),
            api_key=os.environ.get(prefix + "API_KEY") or None,
        )

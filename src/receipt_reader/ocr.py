"""OCR engine interface and the RapidOCR (PP-OCR models on ONNX Runtime) implementation."""

from __future__ import annotations

import logging
import os
import threading
from statistics import fmean
from typing import Any, NamedTuple, Protocol

import numpy as np

from receipt_reader.errors import OcrError
from receipt_reader.images import BgrImage
from receipt_reader.layout import Token

logger = logging.getLogger(__name__)

#: Below this mean score the page may be upside down. Upright receipts in the benchmark score 0.9 or
#: more, upside-down ones 0.7 to 0.77.
LOW_CONFIDENCE = 0.85
MAX_RATIO = 4


class Reading(NamedTuple):
    """Recognised text, and how far the page was turned anticlockwise to read it."""

    tokens: list[Token]
    quarter_turns: int = 0


class OcrEngine(Protocol):
    def read(self, image: BgrImage) -> Reading:
        """Recognise text. Raise OcrError on failure; return no tokens only if there is no text."""
        ...


def _mean_confidence(tokens: list[Token]) -> float:
    return fmean(t.confidence for t in tokens) if tokens else 0.0


def _is_sideways(tokens: list[Token]) -> bool:
    long_tokens = [t for t in tokens if len(t.text) >= 4]
    if len(long_tokens) < 3:
        return False
    tall = 0
    for token in long_tokens:
        xs, ys = zip(*token.box, strict=True)
        tall += (max(ys) - min(ys)) > 1.5 * (max(xs) - min(xs))
    return tall > len(long_tokens) / 2


def _pad_strip(image: BgrImage) -> BgrImage:
    """Widen very long, narrow images with white.

    The engine enlarges the short side to a fixed size, so an unpadded strip grows to a huge image:
    32x2000 pixels used more than 4 GB. Padding on the right and bottom keeps coordinates unchanged.
    """
    height, width = image.shape[:2]
    pad_x, pad_y = max(0, height // MAX_RATIO - width), max(0, width // MAX_RATIO - height)
    if not (pad_x or pad_y):
        return image
    return np.pad(image, ((0, pad_y), (0, pad_x), (0, 0)), constant_values=255)


class RapidOcrEngine:
    """Runs offline: the model files ship inside the ``rapidocr`` package.

    The per-line angle classifier is off because it flips short upright strings (``9.86X`` was
    read as ``X98.6``). Rotated pages are handled here by turning the whole image instead.
    """

    def __init__(self, threads: int = 0) -> None:
        # ONNX Runtime otherwise sends machine details and a persistent device id to Microsoft. It
        # reads this once, when it is first imported.
        os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
        import onnxruntime
        from rapidocr import RapidOCR

        onnxruntime.disable_telemetry_events()

        params: dict[str, Any] = {"Global.log_level": "error"}
        if threads:
            params["EngineConfig.onnxruntime.intra_op_num_threads"] = threads
        try:
            self._engine = RapidOCR(params=params)
        except Exception as exc:
            raise OcrError("the OCR engine could not be started") from exc
        # The engine object keeps per-call state, so calls must not overlap.
        self._lock = threading.Lock()

    def _run(self, image: BgrImage) -> list[Token]:
        try:
            with self._lock:
                output: Any = self._engine(_pad_strip(image), use_cls=False)
        except Exception as exc:
            raise OcrError("text recognition failed") from exc
        if output.boxes is None or output.txts is None or output.scores is None:
            return []
        return [
            Token.from_dict({"text": text.strip(), "bbox": box, "confidence": score})
            for box, text, score in zip(output.boxes, output.txts, output.scores, strict=True)
            if text and text.strip()
        ]

    def read(self, image: BgrImage) -> Reading:
        upright = self._run(image)
        if not upright:
            return Reading([])
        sideways = _is_sideways(upright)
        if not sideways and _mean_confidence(upright) >= LOW_CONFIDENCE:
            return Reading(upright)
        # Lines read from a sideways page can score well, but their layout is unusable, so only
        # the turned readings compete in that case.
        candidates = [] if sideways else [(0, upright)]
        for turn in (1, 3) if sideways else (2,):
            candidates.append((turn, self._run(np.ascontiguousarray(np.rot90(image, turn)))))
        turn, tokens = max(candidates, key=lambda c: _mean_confidence(c[1]))
        if turn:
            logger.info("page read after turning it by %d degrees", 90 * turn)
        return Reading(tokens, turn)

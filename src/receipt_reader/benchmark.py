"""Run the evaluator on the labelled receipts in ``evaluation/``."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from receipt_reader import __version__
from receipt_reader.config import Settings
from receipt_reader.evaluation import evaluate
from receipt_reader.files import write_json
from receipt_reader.images import decode_image
from receipt_reader.layout import Token
from receipt_reader.pipeline import ReceiptPipeline, interpret

#: Fixed so that "no purchases in the future" gives the same answer whenever this is run.
REFERENCE_DATE = dt.date(2026, 12, 24)


def load_labels(folder: Path, splits: Sequence[str] | None = None) -> dict[str, dict[str, Any]]:
    document = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
    return {
        rid: label for rid, label in document["receipts"].items() if not splits or label["split"] in splits
    }


def run_benchmark(
    folder: Path,
    splits: Sequence[str] | None,
    settings: Settings,
    *,
    fresh_ocr: bool = False,
) -> dict[str, Any]:
    """Score each split, running OCR only where no cached text exists unless ``fresh_ocr``."""
    labels = load_labels(folder, splits)
    if not labels:
        raise ValueError(f"no labelled receipts found in {folder}")
    cache = folder / "ocr"
    pipeline: ReceiptPipeline | None = None
    predictions: dict[str, dict[str, Any]] = {}
    for rid, label in labels.items():
        path = cache / f"{rid}.json"
        if fresh_ocr or not path.is_file():
            pipeline = pipeline or ReceiptPipeline(settings)
            data = (folder.parent / "data" / "raw" / "receipts" / label["file"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != label["sha256"]:
                raise ValueError(f"{label['file']} is not the image that was labelled")
            tokens = pipeline.engine.read(decode_image(data, settings)).tokens
            write_json(path, {"receipt_id": rid, "tokens": [t.to_dict() for t in tokens]}, indent=None)
        raw = json.loads(path.read_text(encoding="utf-8"))
        output = interpret(rid, [Token.from_dict(t) for t in raw["tokens"]], settings, today=REFERENCE_DATE)
        predictions[rid] = output.model_dump(mode="json")
    report: dict[str, Any] = {"version": __version__, "splits": {}}
    for split in sorted({label["split"] for label in labels.values()}):
        chosen = {rid: label for rid, label in labels.items() if label["split"] == split}
        summary, scores = evaluate(predictions, chosen)
        summary["field_errors"] = {
            rid: [k for k in ("store", "date", "total", "currency") if not s[k]]
            for rid, s in scores.items()
            if not (s["all_required"] and s["currency"])
        }
        report["splits"][split] = summary
    return report

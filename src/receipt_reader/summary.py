"""Aggregate receipts into spending figures that only contain amounts worth trusting."""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from receipt_reader.schema import ReceiptOutput, Status

UNREADABLE = {Status.INVALID_IMAGE, Status.OCR_FAILED, Status.NO_TEXT_FOUND}


def summarise_spend(receipts: Iterable[ReceiptOutput]) -> dict[str, Any]:
    """Totals per currency from receipts that passed the review gate.

    Receipts waiting for review are listed, never added. Currencies are never mixed. A file seen
    twice (same SHA-256) is counted once.
    """
    seen: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    review: list[dict[str, Any]] = []
    unreadable: list[dict[str, Any]] = []
    totals: dict[str, dict[str, Any]] = {}
    processed = 0
    for r in receipts:
        processed += 1
        if r.source_sha256 is not None:
            if r.source_sha256 in seen:
                duplicates.append({"receipt_id": r.receipt_id, "same_file_as": seen[r.source_sha256]})
                continue
            seen[r.source_sha256] = r.receipt_id
        if r.status in UNREADABLE:
            unreadable.append(
                {"receipt_id": r.receipt_id, "status": r.status.value, "reasons": r.review_reasons}
            )
            continue
        if r.review_required or r.total_amount.value is None or r.currency is None:
            review.append(
                {
                    "receipt_id": r.receipt_id,
                    "currency": r.currency,
                    "unconfirmed_total": r.total_amount.value,
                    "reasons": r.review_reasons,
                }
            )
            continue
        amount = Decimal(str(r.total_amount.value))
        store = r.store_name.value or "Unknown"
        # "WAL*MART" and "Wal-Mart" are one store.
        key = re.sub(r"[\W_]", "", store.casefold()) or store
        bucket = totals.setdefault(r.currency, {"total": Decimal(0), "count": 0, "stores": {}})
        entry = bucket["stores"].setdefault(key, {"store": store, "total": Decimal(0), "count": 0})
        for target in (bucket, entry):
            target["total"] += amount
            target["count"] += 1
    return {
        "receipts_processed": processed,
        "receipts_counted": sum(b["count"] for b in totals.values()),
        "spend_by_currency": {
            currency: {
                "total": float(b["total"]),
                "receipts": b["count"],
                "average": float(round(b["total"] / b["count"], 2)),
                "by_store": [
                    {"store": s["store"], "total": float(s["total"]), "receipts": s["count"]}
                    for s in sorted(b["stores"].values(), key=lambda s: (-s["total"], s["store"]))
                ],
            }
            for currency, b in sorted(totals.items())
        },
        "awaiting_review": review,
        "unreadable": unreadable,
        "duplicates": duplicates,
    }

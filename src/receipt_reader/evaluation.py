"""Score extracted receipts against labelled ones. Every reported figure is computed here."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from receipt_reader.fields import names_match


def _items_matched(predicted: list[dict[str, Any]], truth: list[dict[str, Any]]) -> int:
    """One-to-one matches where the price is equal and the name is similar."""
    remaining = list(truth)
    matched = 0
    for item in predicted:
        for candidate in remaining:
            if abs(item["price"] - candidate["price"]) < 0.005 and names_match(
                item["name"], candidate["name"], 0.7
            ):
                remaining.remove(candidate)
                matched += 1
                break
    return matched


def score_receipt(predicted: Mapping[str, Any], truth: Mapping[str, Any]) -> dict[str, Any]:
    """Compare one receipt. A field with a null label is correct only if nothing was extracted."""
    store, date = predicted["store_name"]["value"], predicted["date"]["value"]
    total = predicted["total_amount"]["value"]
    if truth["store_name"] is None or store is None:
        store_ok = truth["store_name"] is None and store is None
    else:
        store_ok = names_match(store, truth["store_name"], 0.85)
    if truth["total_amount"] is None or total is None:
        total_ok = truth["total_amount"] is None and total is None
    else:
        total_ok = abs(total - truth["total_amount"]) < 0.005
    result: dict[str, Any] = {
        "store": store_ok,
        "date": date == truth["date"],
        "total": total_ok,
        "currency": predicted.get("currency") == truth["currency"],
        "accepted": not predicted["review_required"],
    }
    result["all_required"] = result["store"] and result["date"] and result["total"]
    if truth["items"] is not None:
        result["items_exact"] = (
            len(predicted["items"])
            == len(truth["items"])
            == (_items_matched(predicted["items"], truth["items"]))
        )
        result["items_matched"] = _items_matched(predicted["items"], truth["items"])
        result["items_predicted"] = len(predicted["items"])
        result["items_labelled"] = len(truth["items"])
    return result


def summarise(scores: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate counts. Counts are reported beside rates because the sets are small."""
    n = len(scores)

    def rate(key: str) -> dict[str, Any]:
        hits = sum(bool(s[key]) for s in scores.values())
        return {"correct": hits, "of": n, "rate": round(hits / n, 4) if n else None}

    matched = sum(s.get("items_matched", 0) for s in scores.values())
    predicted = sum(s.get("items_predicted", 0) for s in scores.values())
    labelled = sum(s.get("items_labelled", 0) for s in scores.values())
    precision = matched / predicted if predicted else 0.0
    recall = matched / labelled if labelled else 0.0
    accepted = {k: s for k, s in scores.items() if s["accepted"]}
    wrong = sorted(k for k, s in accepted.items() if not (s["all_required"] and s["currency"]))
    return {
        "receipts": n,
        "store": rate("store"),
        "date": rate("date"),
        "total": rate("total"),
        "currency": rate("currency"),
        "store_date_total_all_correct": rate("all_required"),
        "items": {
            "matched": matched,
            "predicted": predicted,
            "labelled": labelled,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(2 * precision * recall / (precision + recall), 4) if matched else 0.0,
        },
        "review_gate": {
            "accepted_without_review": len(accepted),
            "accepted_but_wrong": len(wrong),
            "accepted_but_wrong_ids": wrong,
            # Items are flagged separately, so a receipt can be accepted with item errors.
            "accepted_with_item_errors": sum(not s.get("items_exact", True) for s in accepted.values()),
        },
    }


def evaluate(
    predictions: Mapping[str, Mapping[str, Any]], labels: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Return the summary and the per-receipt scores. Every label must have a prediction."""
    missing = sorted(set(labels) - set(predictions))
    if missing:
        raise ValueError(f"no prediction for: {', '.join(missing)}")
    scores = {rid: score_receipt(predictions[rid], label) for rid, label in labels.items()}
    return summarise(scores), scores

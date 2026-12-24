"""Score the committed version 1 outputs with the current evaluator, for comparison.

Run from the repository root: ``uv run python archive/score_v1.py``
"""

import json
from pathlib import Path

from receipt_reader.benchmark import load_labels
from receipt_reader.evaluation import evaluate

ROOT = Path(__file__).resolve().parent.parent
labels = load_labels(ROOT / "evaluation")
predictions = {}
for rid in labels:
    old = json.loads((ROOT / "archive/v1_outputs/receipts" / f"{rid}.json").read_text(encoding="utf-8"))
    old["items"] = [{"name": i["name"]["value"], "price": i["price"]["value"]} for i in old["items"]]
    old["currency"] = "USD"  # version 1 reported every amount as USD
    predictions[rid] = old
for split in ("dev", "holdout_v1", "test", "test_b", "test_c"):
    chosen = {rid: label for rid, label in labels.items() if label["split"] == split}
    summary, _ = evaluate(predictions, chosen)
    summary["review_gate"].pop("accepted_but_wrong_ids")
    print(split, json.dumps(summary, indent=1))

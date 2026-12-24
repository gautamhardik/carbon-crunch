import json
from pathlib import Path

import pytest

from receipt_reader.benchmark import load_labels, run_benchmark
from receipt_reader.config import Settings
from receipt_reader.evaluation import evaluate, score_receipt

EVALUATION = Path(__file__).resolve().parent.parent / "evaluation"


def prediction(store="ACME", date="2020-01-02", total=5.0, items=(), review=False):
    return {
        "store_name": {"value": store},
        "date": {"value": date},
        "total_amount": {"value": total},
        "currency": "USD",
        "items": [{"name": n, "price": p} for n, p in items],
        "review_required": review,
    }


LABEL = {
    "store_name": "Acme",
    "date": "2020-01-02",
    "total_amount": 5.0,
    "currency": "USD",
    "items": [{"name": "Milk", "price": 2.0}, {"name": "Milk", "price": 2.0}, {"name": "Tea", "price": 1.0}],
}


def test_scoring_rules():
    good = score_receipt(prediction(items=[("MILK", 2.0), ("Coffee", 1.0)]), LABEL)
    assert good["all_required"]
    assert (good["items_matched"], good["items_predicted"], good["items_labelled"]) == (1, 2, 3)
    assert not score_receipt(prediction(total=None), LABEL)["total"]
    assert not score_receipt(prediction(total=5.01), LABEL)["total"]
    assert not score_receipt(prediction(store=None), LABEL)["store"]
    unlabelled = {**LABEL, "date": None}
    assert not score_receipt(prediction(), unlabelled)["date"], "a value where none is printed is wrong"


def test_accepted_mistakes_are_counted():
    summary, _ = evaluate(
        {"a": prediction(total=9.0), "b": prediction(total=9.0, review=True)}, {"a": LABEL, "b": LABEL}
    )
    gate = summary["review_gate"]
    assert (gate["accepted_without_review"], gate["accepted_but_wrong_ids"]) == (1, ["a"])
    assert gate["accepted_with_item_errors"] == 1


def test_every_label_needs_a_prediction():
    with pytest.raises(ValueError, match="no prediction"):
        evaluate({}, {"a": LABEL})


def test_labels_are_real_and_internally_consistent():
    # Version 1 shipped a ground truth file in which every value was null.
    labels = load_labels(EVALUATION)
    assert len(labels) >= 73
    assert sum(label["total_amount"] is not None for label in labels.values()) > 0.95 * len(labels)
    assert sum(label["store_name"] is not None for label in labels.values()) > 0.95 * len(labels)
    hashes = [label["sha256"] for label in labels.values()]
    assert len(hashes) == len(set(hashes)), "the same image must not be labelled twice"


@pytest.mark.parametrize("split", sorted({x["split"] for x in load_labels(EVALUATION).values()}))
def test_accuracy_does_not_regress(split):
    floors = json.loads((EVALUATION / "floors.json").read_text(encoding="utf-8"))[split]
    result = run_benchmark(EVALUATION, [split], Settings())["splits"][split]
    for field in ("store", "date", "total", "currency"):
        assert result[field]["correct"] >= floors[field], field
    assert result["items"]["f1"] >= floors["items_f1"]
    assert result["review_gate"]["accepted_without_review"] >= floors["accepted"]
    assert result["review_gate"]["accepted_but_wrong"] <= floors["accepted_but_wrong"]

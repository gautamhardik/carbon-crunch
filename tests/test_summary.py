import pytest
from src.schema import ReceiptOutput, FieldOutput
from src.summary import generate_financial_summary

def test_financial_summary_aggregation():
    r1 = ReceiptOutput(
        receipt_id="r1",
        status="SUCCESS",
        store_name=FieldOutput(value="STORE A"),
        date=FieldOutput(value="2024-01-01"),
        total_amount=FieldOutput(value=100.0, confidence=0.95),
        overall_confidence=0.92,
        review_required=False
    )
    r2 = ReceiptOutput(
        receipt_id="r2",
        status="REVIEW_REQUIRED",
        store_name=FieldOutput(value="STORE B"),
        date=FieldOutput(value="2024-01-02"),
        total_amount=FieldOutput(value=50.0, confidence=0.50),
        overall_confidence=0.55,
        review_required=True
    )
    summary = generate_financial_summary([r1, r2], default_currency="USD")
    assert summary['total_spend'] == 150.0
    assert summary['total_transactions'] == 2
    assert summary['successful_transactions'] == 1
    assert summary['review_required_count'] == 1

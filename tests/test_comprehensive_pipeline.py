import pytest
import cv2
import numpy as np
from src.quality import compute_image_quality
from src.preprocessor import preprocess_by_policy
from src.extractor import extract_vendor, extract_transaction_date, extract_items_and_total, parse_price_token
from src.confidence import score_field_confidence, check_review_required
from src.schema import ReceiptOutput, FieldOutput, LineItem
from src.summary import generate_financial_summary
from src.pipeline import ReceiptPipeline

# 1. Quality & Preprocessing Tests
def test_quality_analysis_missing_file():
    res = compute_image_quality("non_existent_image.jpg")
    assert res['quality_class'] == 'POOR'
    assert res['blur_score'] == 0.0

def test_quality_analysis_clean_matrix():
    dummy = np.zeros((100, 100, 3), dtype=np.uint8)
    assert preprocess_by_policy(dummy, 'GOOD').shape == dummy.shape
    assert preprocess_by_policy(dummy, 'DEGRADED').shape == dummy.shape
    assert preprocess_by_policy(dummy, 'POOR').shape == (100, 100)

# 2. KIE Extraction & Candidate Ranking Tests
def test_extractor_vendor_prominence():
    tokens = [
        {'text': 'SUPER TARGET #1042', 'bbox': [[10, 10], [100, 10], [100, 30], [10, 30]], 'confidence': 0.95},
        {'text': 'TAX INVOICE', 'bbox': [[10, 35], [100, 35], [100, 50], [10, 50]], 'confidence': 0.98},
        {'text': 'TOTAL $45.00', 'bbox': [[10, 200], [100, 200], [100, 220], [10, 220]], 'confidence': 0.90}
    ]
    vendor, conf = extract_vendor(tokens)
    assert 'TARGET' in vendor.upper()
    assert conf > 0.50

def test_extractor_date_formats():
    tokens1 = [{'text': 'DATE: 12/05/2024', 'confidence': 0.92}]
    norm1, raw1, conf1 = extract_transaction_date(tokens1)
    assert norm1 == '2024-12-05'

def test_parse_price_token_formats():
    assert parse_price_token('$45.99') == 45.99
    assert parse_price_token('20,00') == 20.00
    assert parse_price_token('RM 120.50') == 120.50

def test_total_subtotal_penalty_ranking():
    tokens = [
        {'text': 'SUBTOTAL', 'bbox': [[10, 100], [60, 100], [60, 115], [10, 115]], 'confidence': 0.95},
        {'text': '20.00', 'bbox': [[100, 100], [140, 100], [140, 115], [100, 115]], 'confidence': 0.95},
        {'text': 'TAX', 'bbox': [[10, 120], [40, 120], [40, 135], [10, 135]], 'confidence': 0.95},
        {'text': '1.50', 'bbox': [[100, 120], [140, 120], [140, 135], [100, 135]], 'confidence': 0.95},
        {'text': 'GRAND TOTAL', 'bbox': [[10, 150], [80, 150], [80, 165], [10, 165]], 'confidence': 0.95},
        {'text': '21.50', 'bbox': [[100, 150], [140, 150], [140, 165], [100, 165]], 'confidence': 0.95}
    ]
    items, total_val, conf = extract_items_and_total(tokens)
    assert total_val == 21.50

# 3. Pipeline End-to-End Blank Image & Review Tests
def test_pipeline_blank_image(tmp_path):
    blank_img_path = str(tmp_path / "blank.jpg")
    cv2.imwrite(blank_img_path, np.ones((200, 200, 3), dtype=np.uint8) * 255)
    pipeline = ReceiptPipeline()
    res = pipeline.process_receipt("blank_test", blank_img_path)
    assert res.review_required is True

# 4. Financial Summary Aggregation Tests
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
    summary = generate_financial_summary([r1], default_currency="USD")
    assert summary['total_spend'] == 100.0
    assert summary['total_transactions'] == 1

import pytest
from src.extractor import extract_vendor, extract_transaction_date, extract_items_and_total

def test_extractor_vendor():
    tokens = [
        {'text': 'WALMART SUPERCENTER', 'bbox': [[10, 10], [100, 10], [100, 30], [10, 30]], 'confidence': 0.95},
        {'text': 'TOTAL 45.00', 'bbox': [[10, 200], [100, 200], [100, 220], [10, 220]], 'confidence': 0.90}
    ]
    vendor, conf = extract_vendor(tokens)
    assert 'WALMART' in vendor.upper()
    assert conf > 0.50

def test_extractor_date():
    tokens = [{'text': 'DATE: 12/05/2024', 'confidence': 0.92}]
    norm_val, raw_val, conf = extract_transaction_date(tokens)
    # Verifies ISO-8601 YYYY-MM-DD normalization
    assert norm_val == '2024-12-05'
    assert conf == 0.92

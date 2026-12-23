import pytest
from src.confidence import score_field_confidence, check_review_required

def test_confidence_scoring():
    high_conf = score_field_confidence(0.95, pattern_match=True, semantic_anchor=0.90, spatial_rank=0.90)
    assert high_conf >= 0.85
    assert not check_review_required(high_conf)
    
    low_conf = score_field_confidence(0.20, pattern_match=False, semantic_anchor=0.10, spatial_rank=0.10)
    assert low_conf < 0.70
    assert check_review_required(low_conf)

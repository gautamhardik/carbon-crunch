import pytest
import numpy as np
from src.preprocessor import preprocess_by_policy

def test_preprocessor_policy():
    dummy_img = np.zeros((100, 100, 3), dtype=np.uint8)
    orig = preprocess_by_policy(dummy_img, 'GOOD')
    assert orig.shape == dummy_img.shape
    
    clahe_img = preprocess_by_policy(dummy_img, 'DEGRADED')
    assert clahe_img.shape == dummy_img.shape

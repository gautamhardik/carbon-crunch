import pytest
import numpy as np
from src.quality import compute_image_quality

def test_quality_analysis():
    # Test on a dummy synthetic image path or empty path
    res = compute_image_quality("non_existent_image.jpg")
    assert res['quality_class'] == 'POOR'
    assert res['blur_score'] == 0.0

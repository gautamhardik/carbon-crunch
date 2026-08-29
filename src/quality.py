import cv2
import numpy as np
from typing import Dict, Any

def compute_image_quality(img_path: str) -> Dict[str, Any]:
    # Compute Laplacian variance for blur and RMS contrast
    img = cv2.imread(img_path)
    if img is None:
        return {'blur_score': 0.0, 'contrast_score': 0.0, 'brightness_score': 0.0, 'quality_class': 'POOR'}
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
    blur_val = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast_val = float(gray.std())
    brightness_val = float(gray.mean())
    
    if blur_val < 50.0 or contrast_val < 25.0:
        q_class = 'POOR'
    elif blur_val < 150.0 or contrast_val < 45.0:
        q_class = 'DEGRADED'
    else:
        q_class = 'GOOD'
        
    return {
        'blur_score': round(blur_val, 2),
        'contrast_score': round(contrast_val, 2),
        'brightness_score': round(brightness_val, 2),
        'quality_class': q_class
    }

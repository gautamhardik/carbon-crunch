import cv2
import numpy as np

def apply_clahe(img: np.ndarray, clip_limit: float = 2.0, tile_grid_size: tuple = (8, 8)) -> np.ndarray:
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img.copy()
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)
    enhanced = clahe.apply(gray)
    return cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR) if len(img.shape) == 3 else enhanced

def apply_bilateral(img: np.ndarray, d: int = 9, sigma_color: float = 75, sigma_space: float = 75) -> np.ndarray:
    return cv2.bilateralFilter(img, d, sigma_color, sigma_space)

def apply_adaptive_threshold(img: np.ndarray) -> np.ndarray:
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img.copy()
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )
    return thresh

def preprocess_by_policy(img: np.ndarray, quality_class: str) -> np.ndarray:
    if quality_class == 'GOOD':
        return img.copy()
    elif quality_class == 'DEGRADED':
        return apply_clahe(img, clip_limit=2.0, tile_grid_size=(8, 8))
    elif quality_class == 'POOR':
        return apply_adaptive_threshold(img)
    return img.copy()

from typing import Tuple

def score_field_confidence(ocr_conf: float, pattern_match: bool, semantic_anchor: float, spatial_rank: float, weights: Tuple[float, float, float, float] = (0.35, 0.25, 0.25, 0.15)) -> float:
    w_o, w_p, w_s, w_g = weights
    c_ocr = float(ocr_conf)
    c_pat = 1.0 if pattern_match else 0.2
    c_sem = float(semantic_anchor)
    c_geo = float(spatial_rank)
    score = w_o * c_ocr + w_p * c_pat + w_s * c_sem + w_g * c_geo
    return round(min(max(score, 0.0), 1.0), 4)

def check_review_required(confidence: float, threshold: float = 0.70) -> bool:
    return bool(confidence < threshold)

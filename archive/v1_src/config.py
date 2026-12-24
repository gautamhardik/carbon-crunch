from dataclasses import dataclass
from typing import List, Dict, Any, Tuple

@dataclass(frozen=True)
class PipelineConfig:
    confidence_threshold: float = 0.70
    weights: Tuple[float, float, float, float] = (0.35, 0.25, 0.25, 0.15)
    default_currency: str = "USD"
    ocr_lang: str = "en"

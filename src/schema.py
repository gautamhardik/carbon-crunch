from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class FieldOutput(BaseModel):
    value: Optional[Any] = None
    raw_value: Optional[str] = None
    confidence: float = 0.0
    review_required: bool = False

class LineItem(BaseModel):
    name: FieldOutput
    price: FieldOutput
    confidence: float = 0.0
    review_required: bool = False

class ImageQualityInfo(BaseModel):
    blur_score: float
    contrast_score: float
    brightness_score: float
    quality_class: str

class ReceiptOutput(BaseModel):
    receipt_id: str
    status: str = Field(description="Pipeline status: SUCCESS, PARTIAL, REVIEW_REQUIRED, OCR_FAILED, INVALID_IMAGE")
    image_quality: Optional[ImageQualityInfo] = None
    store_name: FieldOutput
    date: FieldOutput
    items: List[LineItem] = Field(default_factory=list)
    total_amount: FieldOutput
    overall_confidence: float = 0.0
    review_required: bool = False

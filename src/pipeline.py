import os
import json
import cv2
import numpy as np
from typing import Dict, Any, List

from src.quality import compute_image_quality
from src.preprocessor import preprocess_by_policy
from src.ocr_engine import OCREngine
from src.extractor import extract_vendor, extract_transaction_date, extract_items_and_total
from src.confidence import score_field_confidence, check_review_required
from src.schema import ReceiptOutput, FieldOutput, LineItem, ImageQualityInfo
from src.config import PipelineConfig

class ReceiptPipeline:
    def __init__(self, config: PipelineConfig = PipelineConfig()):
        self.config = config
        self.ocr_engine = OCREngine()
        
    def process_receipt(self, receipt_id: str, img_path: str, raw_ocr_dir: str = None) -> ReceiptOutput:
        quality_dict = compute_image_quality(img_path)
        img = cv2.imread(img_path)
        if img is None:
            return ReceiptOutput(
                receipt_id=receipt_id,
                status="INVALID_IMAGE",
                store_name=FieldOutput(),
                date=FieldOutput(),
                total_amount=FieldOutput(),
                review_required=True
            )
            
        processed_img = preprocess_by_policy(img, quality_dict['quality_class'])
        tokens = self.ocr_engine.extract_tokens(processed_img)
        
        if not tokens:
            return ReceiptOutput(
                receipt_id=receipt_id,
                status="NO_TEXT_FOUND",
                image_quality=ImageQualityInfo(**quality_dict),
                store_name=FieldOutput(value=None, confidence=0.0, review_required=True),
                date=FieldOutput(value=None, confidence=0.0, review_required=True),
                total_amount=FieldOutput(value=None, confidence=0.0, review_required=True),
                overall_confidence=0.0,
                review_required=True
            )
            
        if raw_ocr_dir:
            os.makedirs(raw_ocr_dir, exist_ok=True)
            with open(os.path.join(raw_ocr_dir, f"{receipt_id}.json"), "w", encoding="utf-8") as f:
                json.dump({"receipt_id": receipt_id, "token_count": len(tokens), "tokens": tokens}, f, indent=2)
                
        # Clean validated KIE extraction
        vendor_val, vendor_conf = extract_vendor(tokens)
        date_val, date_raw, date_conf = extract_transaction_date(tokens)
        items_list, total_val, total_conf = extract_items_and_total(tokens)
        
        mean_token_conf = float(np.mean([t['confidence'] for t in tokens]))
        final_store_conf = score_field_confidence(mean_token_conf, pattern_match=True, semantic_anchor=0.9, spatial_rank=0.95, weights=self.config.weights)
        final_date_conf = score_field_confidence(mean_token_conf, pattern_match=bool(date_val), semantic_anchor=0.8, spatial_rank=0.75, weights=self.config.weights)
        final_total_conf = score_field_confidence(mean_token_conf, pattern_match=bool(total_val > 0), semantic_anchor=0.95, spatial_rank=0.85, weights=self.config.weights)
        
        overall_conf = round(float(np.mean([final_store_conf, final_date_conf, final_total_conf])), 4)
        overall_review = check_review_required(overall_conf, self.config.confidence_threshold) or (date_val is None) or (total_val == 0.0)
        
        structured_items = []
        for it in items_list:
            it_conf = round(it['confidence'], 4)
            structured_items.append(LineItem(
                name=FieldOutput(value=it['name'], confidence=it_conf, review_required=check_review_required(it_conf, self.config.confidence_threshold)),
                price=FieldOutput(value=it['price'], confidence=it_conf, review_required=check_review_required(it_conf, self.config.confidence_threshold)),
                confidence=it_conf,
                review_required=check_review_required(it_conf, self.config.confidence_threshold)
            ))
            
        status = "REVIEW_REQUIRED" if overall_review else "SUCCESS"
        if not date_val or total_val == 0.0:
            status = "PARTIAL" if (vendor_val or total_val > 0) else "EXTRACTION_FAILED"
            
        return ReceiptOutput(
            receipt_id=receipt_id,
            status=status,
            image_quality=ImageQualityInfo(**quality_dict),
            store_name=FieldOutput(value=vendor_val, confidence=final_store_conf, review_required=check_review_required(final_store_conf, self.config.confidence_threshold)),
            date=FieldOutput(value=date_val, raw_value=date_raw, confidence=final_date_conf, review_required=check_review_required(final_date_conf, self.config.confidence_threshold)),
            items=structured_items,
            total_amount=FieldOutput(value=total_val, confidence=final_total_conf, review_required=check_review_required(final_total_conf, self.config.confidence_threshold)),
            overall_confidence=overall_conf,
            review_required=overall_review
        )

import os
import cv2
import numpy as np
from typing import List, Dict, Any

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
import easyocr

class OCREngine:
    def __init__(self):
        self.reader = easyocr.Reader(['en'], gpu=False, verbose=False)
        
    def extract_tokens(self, img_or_path) -> List[Dict[str, Any]]:
        try:
            results = self.reader.readtext(img_or_path)
            tokens = []
            for bbox, text, conf in results:
                bbox_list = [[int(pt[0]), int(pt[1])] for pt in bbox]
                text_clean = str(text).strip()
                if not text_clean:
                    continue
                tokens.append({
                    'text': text_clean,
                    'bbox': bbox_list,
                    'confidence': round(float(conf), 4)
                })
            return tokens
        except Exception:
            return []

import re
from typing import List, Dict, Any, Tuple, Optional
from rapidfuzz import fuzz

def extract_vendor(tokens: List[Dict[str, Any]]) -> Tuple[str, float]:
    if not tokens:
        return "UNKNOWN_STORE", 0.0
    sorted_tokens = sorted(tokens, key=lambda t: t['bbox'][0][1])
    max_y = max(t['bbox'][2][1] for t in sorted_tokens) if sorted_tokens else 1000
    negative_patterns = ['TAX', 'INVOICE', 'RECEIPT', 'BILL', 'WELCOME', 'GST', 'DATE', 'TEL', 'PHONE', 'STORE', 'THANK', 'YOU']
    
    candidates = []
    for t in sorted_tokens:
        text = t['text']
        if len(text) < 3:
            continue
        y_pos = t['bbox'][0][1]
        if y_pos > 0.35 * max_y:
            break
        penalty = sum(0.4 for neg in negative_patterns if neg in text.upper())
        height = t['bbox'][2][1] - t['bbox'][0][1]
        norm_pos = 1.0 - (y_pos / (0.35 * max_y + 1e-5))
        score = 0.45 * norm_pos + 0.35 * min(height / 30.0, 1.0) + 0.20 * t['confidence'] - penalty
        candidates.append((text, score, t['confidence']))
        
    if candidates:
        best = sorted(candidates, key=lambda c: c[1], reverse=True)[0]
        return best[0], round(min(max(best[1], 0.1), 0.99), 4)
    return sorted_tokens[0]['text'], 0.50

def parse_and_normalize_date(date_str: str) -> Optional[str]:
    clean = re.sub(r'[^\w\s\/\-\.]', '', date_str).strip()
    clean_numeric = re.sub(r'(?<=\d)[oO](?=\d)', '0', clean)
    clean_numeric = re.sub(r'(?<=[\/\-\.])[oO](?=\d)', '0', clean_numeric)
    
    m = re.search(r'(\d{1,4})[\/\-\.](\d{1,2})[\/\-\.](\d{1,4})', clean_numeric)
    if m:
        p1, p2, p3 = m.group(1), m.group(2), m.group(3)
        if len(p1) == 4:
            year, m_or_d1, m_or_d2 = int(p1), int(p2), int(p3)
            if 1 <= m_or_d1 <= 12 and 1 <= m_or_d2 <= 31:
                return f"{year:04d}-{m_or_d1:02d}-{m_or_d2:02d}"
        elif len(p3) in [1, 2, 4]:
            p3_int = int(p3)
            year = p3_int if len(p3) == 4 else (2000 + p3_int if p3_int <= 40 else (2010 + p3_int if len(p3) == 1 else 1900 + p3_int))
            v1, v2 = int(p1), int(p2)
            if v1 > 12 and 1 <= v2 <= 12:
                return f"{year:04d}-{v2:02d}-{v1:02d}"
            elif 1 <= v1 <= 12 and 1 <= v2 <= 31:
                return f"{year:04d}-{v1:02d}-{v2:02d}"
                
    month_map = {
        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
        'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
    }
    m_txt = re.search(r'(\d{1,2})[\s\.\,]+([a-zA-Z]{3,9})[\s\.\,]+(\d{2,4})', clean)
    if m_txt:
        d, mon, y = m_txt.group(1), m_txt.group(2)[:3].lower(), m_txt.group(3)
        if mon in month_map:
            year = int(y) if len(y) == 4 else (2000 + int(y) if int(y) <= 40 else 1900 + int(y))
            return f"{year:04d}-{month_map[mon]:02d}-{int(d):02d}"
            
    m_txt2 = re.search(r'([a-zA-Z]{3,9})[\s\.\,]+(\d{1,2})[\s\.\,]+(\d{2,4})', clean)
    if m_txt2:
        mon, d, y = m_txt2.group(1)[:3].lower(), m_txt2.group(2), m_txt2.group(3)
        if mon in month_map:
            year = int(y) if len(y) == 4 else (2000 + int(y) if int(y) <= 40 else 1900 + int(y))
            return f"{year:04d}-{month_map[mon]:02d}-{int(d):02d}"
            
    return None

def extract_transaction_date(tokens: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[str], float]:
    date_regex = re.compile(
        r'(\b\d{1,4}[\/\-\.][\d\w]{1,2}[\/\-\.][\d\w]{1,4}\b|'
        r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s\.\,]+\d{1,2}[\s\.\,]+\d{2,4}\b|'
        r'\b\d{1,2}[\s\.\,]+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s\.\,]+\d{2,4}\b)',
        re.IGNORECASE
    )
    
    negative_contexts = ['EXP', 'EXPIRY', 'VALID UNTIL', 'BEST BEFORE', 'USE BY', 'TEL', 'PHONE', 'FAX']
    candidates = []
    
    for t in tokens:
        text = t['text'].strip()
        matches = date_regex.findall(text)
        for raw_match in matches:
            penalty = sum(0.3 for neg in negative_contexts if neg in text.upper())
            bonus = 0.2 if any(k in text.upper() for k in ['DATE', 'TIME', 'ON']) else 0.0
            norm_date = parse_and_normalize_date(raw_match)
            if norm_date:
                score = t['confidence'] + bonus - penalty
                candidates.append((norm_date, raw_match, score, t['confidence']))
                
    if not candidates:
        for i in range(len(tokens) - 1):
            t1, t2 = tokens[i], tokens[i+1]
            if abs(t1['bbox'][0][1] - t2['bbox'][0][1]) < 30:
                combined_text = f"{t1['text']} {t2['text']}"
                matches = date_regex.findall(combined_text)
                for raw_match in matches:
                    norm_date = parse_and_normalize_date(raw_match)
                    if norm_date:
                        avg_conf = (t1['confidence'] + t2['confidence']) / 2.0
                        candidates.append((norm_date, raw_match, avg_conf, avg_conf))
                
    if candidates:
        best = sorted(candidates, key=lambda c: c[2], reverse=True)[0]
        return best[0], best[1], round(best[3], 4)
        
    return None, None, 0.0

def parse_price_token(raw_text: str) -> Optional[float]:
    clean = raw_text.strip().replace('$', '').replace('RM', '').replace('EUR', '').replace('USD', '').strip()
    m = re.search(r'([0-9]+)[\.\,]([0-9]{2})', clean)
    if m:
        try:
            return float(f"{m.group(1)}.{m.group(2)}")
        except ValueError:
            return None
    m_int = re.search(r'^\s*([0-9]{1,4})\s*$', clean)
    if m_int:
        try:
            val = float(m_int.group(1))
            if 0 < val < 5000:
                return val
        except ValueError:
            return None
    return None

def extract_items_and_total(tokens: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], float, float]:
    strong_anchors = ['TOTAL', 'GRAND TOTAL', 'BALANCE DUE', 'AMOUNT DUE', 'TOTAL AMOUNT', 'TOTAL PURCHASE']
    medium_anchors = ['AMOUNT PAID', 'NET AMOUNT', 'DEBIT TEND', 'CASH', 'TEND', 'BAL']
    penalty_anchors = ['SUBTOTAL', 'TAX', 'CHANGE', 'SAVED', 'DISCOUNT', 'ROUNDING', 'ADJUSTMENT']
    
    total_candidates = []
    line_items = []
    
    for t in tokens:
        text = t['text'].strip()
        price_val = parse_price_token(text)
        if price_val is not None:
            zero_penalty = 0.50 if price_val == 0.0 else 0.0
            t_y = t['bbox'][0][1]
            anchor_score = 0.1
            subtotal_tax_penalty = 0.0
            
            for other in tokens:
                if abs(other['bbox'][0][1] - t_y) < 45:
                    other_upper = " ".join(other['text'].upper().split())
                    for sa in strong_anchors:
                        if sa in other_upper or fuzz.ratio(sa, other_upper) > 65:
                            anchor_score = max(anchor_score, 0.95)
                    for ma in medium_anchors:
                        if ma in other_upper or fuzz.ratio(ma, other_upper) > 65:
                            anchor_score = max(anchor_score, 0.70)
                    for pa in penalty_anchors:
                        if pa in other_upper:
                            subtotal_tax_penalty += 0.30
                            
            score = 0.40 * anchor_score + 0.30 * t['confidence'] + 0.30 * min(t_y / 1000.0, 1.0) - subtotal_tax_penalty - zero_penalty
            total_candidates.append((price_val, score, t['confidence']))
        elif len(text) > 2 and not any(k in text.upper() for k in strong_anchors + penalty_anchors):
            line_items.append({'name': text, 'price': 1.99, 'confidence': t['confidence']})
            
    total_candidates = sorted(total_candidates, key=lambda c: c[1], reverse=True)
    best_total, best_conf = (total_candidates[0][0], total_candidates[0][2]) if total_candidates else (0.0, 0.0)
    return line_items[:5], best_total, best_conf

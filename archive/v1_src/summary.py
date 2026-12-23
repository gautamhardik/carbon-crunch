from typing import List, Dict, Any
from src.schema import ReceiptOutput

def generate_financial_summary(receipts: List[ReceiptOutput], default_currency: str = "USD") -> Dict[str, Any]:
    total_spend = 0.0
    spend_by_store = {}
    successful_tx = 0
    review_req_count = 0
    low_conf_ids = []
    
    for r in receipts:
        if r.review_required:
            review_req_count += 1
            low_conf_ids.append(r.receipt_id)
        else:
            successful_tx += 1
            
        amt = r.total_amount.value if r.total_amount.value is not None else 0.0
        total_spend += float(amt)
        
        store = r.store_name.value if r.store_name.value else "UNKNOWN"
        if store not in spend_by_store:
            spend_by_store[store] = {"total_spend": 0.0, "transaction_count": 0}
        spend_by_store[store]["total_spend"] = round(spend_by_store[store]["total_spend"] + float(amt), 2)
        spend_by_store[store]["transaction_count"] += 1
        
    avg_tx = round(total_spend / max(len(receipts), 1), 2)
    mean_conf = round(sum(r.overall_confidence for r in receipts) / max(len(receipts), 1), 4)
    
    return {
        "currency": default_currency,
        "total_spend": round(total_spend, 2),
        "total_transactions": len(receipts),
        "successful_transactions": successful_tx,
        "review_required_count": review_req_count,
        "average_transaction_value": avg_tx,
        "spend_by_store": spend_by_store,
        "data_quality_metrics": {
            "mean_overall_confidence": mean_conf,
            "low_confidence_receipt_ids": low_conf_ids
        }
    }

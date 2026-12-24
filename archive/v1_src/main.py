import os
import sys
import glob
import json
import argparse
from typing import List

from src.pipeline import ReceiptPipeline
from src.schema import ReceiptOutput
from src.summary import generate_financial_summary
from src.config import PipelineConfig

def main():
    parser = argparse.ArgumentParser(description="Carbon Crunch - Receipt OCR & KIE Pipeline CLI")
    parser.add_argument("--process-all", action="store_true", help="Process all receipt images in input directory")
    parser.add_argument("--image", type=str, default=None, help="Process a single receipt image")
    parser.add_argument("--input-dir", type=str, default="data/raw/receipts", help="Directory containing raw receipt images")
    parser.add_argument("--output-dir", type=str, default="outputs", help="Directory to save structured JSON outputs")
    args = parser.parse_args()
    
    receipts_out_dir = os.path.join(args.output_dir, "receipts")
    ocr_out_dir = os.path.join(args.output_dir, "ocr")
    os.makedirs(receipts_out_dir, exist_ok=True)
    os.makedirs(ocr_out_dir, exist_ok=True)
    
    pipeline = ReceiptPipeline(config=PipelineConfig())
    
    if args.image:
        rid = os.path.splitext(os.path.basename(args.image))[0]
        print(f"Processing single receipt: {args.image}")
        res = pipeline.process_receipt(receipt_id=rid, img_path=args.image, raw_ocr_dir=ocr_out_dir)
        out_file = os.path.join(receipts_out_dir, f"{rid}.json")
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(res.model_dump(), f, indent=2)
        print(f"Saved receipt output to: {out_file}")
        print(json.dumps(res.model_dump(), indent=2))
        return
        
    if args.process_all or not args.image:
        image_files = sorted(glob.glob(os.path.join(args.input_dir, "*.*")))
        print(f"Found {len(image_files)} receipt images in '{args.input_dir}'. Running batch pipeline...")
        
        all_outputs: List[ReceiptOutput] = []
        for idx, img_path in enumerate(image_files, start=1):
            rid = f"receipt_{idx:03d}"
            try:
                res = pipeline.process_receipt(receipt_id=rid, img_path=img_path, raw_ocr_dir=ocr_out_dir)
                out_file = os.path.join(receipts_out_dir, f"{rid}.json")
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(res.model_dump(), f, indent=2)
                all_outputs.append(res)
                if idx % 10 == 0 or idx == len(image_files):
                    print(f"Processed [{idx}/{len(image_files)}] receipts...")
            except Exception as e:
                print(f"Error processing {img_path}: {e}")
                
        # Generate and save final multi-receipt financial summary
        summary = generate_financial_summary(all_outputs)
        summary_path = os.path.join(args.output_dir, "financial_summary.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        print(f"\nBatch processing complete! Saved {len(all_outputs)} receipt JSONs.")
        print(f"Financial summary saved to: {summary_path}")
        print(f"Total Spend: {summary['currency']} {summary['total_spend']}")
        print(f"Total Transactions: {summary['total_transactions']}, Review Required: {summary['review_required_count']}")

if __name__ == "__main__":
    main()

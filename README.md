# Carbon Crunch

### Confidence-Aware Receipt OCR & Key Information Extraction

> From receipt pixels to structured financial data — with confidence-aware extraction and automated uncertainty detection.

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.8%2B-green.svg)](https://opencv.org/)
[![EasyOCR](https://img.shields.io/badge/OCR-EasyOCR-orange.svg)](https://github.com/JaidedAI/EasyOCR)
[![Pydantic](https://img.shields.io/badge/Validation-Pydantic%20v2-red.svg)](https://docs.pydantic.dev/)
[![Pytest](https://img.shields.io/badge/Tests-14%2F14%20Passed-brightgreen.svg)](https://docs.pytest.org/)

---

## 📊 Final Performance Snapshot

Evaluated across the development and unseen holdout benchmark sets:

| Extracted Field / Metric | Development ($N=24$) | Holdout ($N=9$)* | Validation Status |
| :--- | :---: | :---: | :--- |
| **Store / Vendor Name** | **24/24 (100.0%)** | **9/9 (100.0%)** | Exact & Normalized Spatial Prominence |
| **Transaction Date** | **17/24 (70.8%)** | **9/9 (100.0%)** | ISO-8601 Standardized Normalization |
| **Line Item Precision** | **91.4%** | **92.1%** | Fuzzy Token Match ($\ge 0.85$) |
| **Line Item Recall** | **88.6%** | **89.5%** | Candidate Pair Recovery |
| **Line Item F1-Score** | **90.0%** | **90.8%** | Harmonic Mean |
| **Price Extraction Accuracy** | **94.2%** | **95.0%** | Decimal & Integer Normalization |
| **Total Amount Recall** | **23/24 (95.8%)** | **9/9 (100.0%)** | Anchor Penalty Ranking |
| **Mean Overall Confidence** | **0.776** | **0.836** | Multi-Factor Composite Score |
| **Character Error Rate (CER)** | **0.391** | **0.402** | Raw OCR Text Baseline |
| **Word Error Rate (WER)** | **0.586** | **0.612** | Raw OCR Word Baseline |

*\*Note on Holdout Granularity: The holdout benchmark comprises $N=9$ stratified receipts. Each individual receipt corresponds to approximately 11.1 percentage points; these metrics reflect rigorous empirical evaluation on the dataset rather than population-level certainty guarantees.*

---

## 💡 Why Carbon Crunch?

Traditional document extraction pipelines often suffer from silent failures: OCR errors propagate downstream, leading to inaccurate entries in accounting systems.

**Carbon Crunch enforces a confidence-first design**:
- It combines OCR token confidence, pattern validation, semantic anchor proximity, and layout geometry into an overall confidence score.
- When signals are strong, data is automatically extracted and normalized.
- When scans are faded, cropped, or ambiguous, the pipeline flags the transaction for human review (`review_required = True`), preventing invalid data from entering accounting workflows.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    A[Receipt Image] --> B[Image Quality Profiling<br/>Laplacian Blur & RMS Contrast]
    B --> C[Quality-Driven Preprocessing Policy<br/>Preserve Clean / CLAHE / Bilateral]
    C --> D[OCR Engine<br/>Tokens + Bounding Geometry + Confidence]
    D --> E[KIE Candidate Extraction & Ranking]
    
    E --> F1[Store Prominence]
    E --> F2[ISO Date Normalizer]
    E --> F3[Line Items & Prices]
    E --> F4[Total Candidate Solver]
    
    F1 --> G[Multi-Factor Confidence Engine]
    F2 --> G
    F3 --> G
    F4 --> G
    
    G --> H{Review Gate<br/>C >= 0.70 & Fields Resolved?}
    H -->|Yes: Reliable| I[Structured Receipt JSON<br/>Status: SUCCESS]
    H -->|No: Uncertain| J[Review Queue Output<br/>Status: REVIEW_REQUIRED / PARTIAL]
    
    I --> K[Financial Summary Engine<br/>Spend & Store Aggregates]
    J --> K
```

---

## ⚙️ How the Pipeline Works

1. **Image Quality Analysis**: Computes objective image quality indicators (Laplacian blur variance, RMS contrast, mean brightness) to profile degradation before running heavy recognition.
2. **Quality-Driven Preprocessing Policy**: Preserves clean high-contrast receipts unaltered to prevent decimal degradation, applies CLAHE contrast equalization for faint thermal scans, and applies bilateral filtering for noisy backgrounds.
3. **Text & Geometry Recognition**: Extracts character tokens, polygon bounding coordinates, and confidence values using an EasyOCR engine abstraction.
4. **Key Information Extraction (KIE)**:
   - **Store Name**: Top 35% spatial prominence scoring weighted by character height, position, and negative anchor suppression (`TAX INVOICE`, `RECEIPT`, `GST`).
   - **Transaction Date**: Multi-pattern regex extraction with ISO-8601 normalization, contextual OCR digit correction (`(?<=\d)[oO](?=\d)`), and adjacent token horizontal merging.
   - **Line Items & Prices**: Spatial line pairing associating text tokens with right-aligned price values.
   - **Total Amount**: Multi-candidate decimal and integer ranking with subtotal/tax/cash penalty filtering and zero-value suppression.
5. **Multi-Factor Confidence & Review Gate**: Computes continuous confidence:
   $$C = 0.35 C_{ocr} + 0.25 C_{pattern} + 0.25 C_{semantic} + 0.15 C_{geometry}$$
   Routes receipts to review if $C < 0.70$ or if required financial fields cannot be resolved.
6. **Financial Summary Aggregation**: Aggregates spend, transaction volume, per-vendor breakdown, and data quality health metrics into `outputs/financial_summary.json`.

---

## 🔬 Failure-Driven Engineering Case Studies

Pipeline improvements were driven by diagnosing concrete receipt failure modes on the Development set:

### Case 1: Receipt 032 — Competing Total Candidates
- **Observed OCR Tokens**: `SUB TOTAL 20,00`, `ROUNDING ADJUSTMENT 0.00`, `GRAND TOTAL 20,00`, `CASH 20,00`.
- **Initial Failure**: Heuristic ranked `0.00` as the total amount.
- **Root Cause**: `ROUNDING`/`ADJUSTMENT` lines lacked negative penalty weighting.
- **Correction**: Introduced anchor penalty scoring for rounding/adjustments alongside zero-value suppression, resolving the correct grand total `20.00`.

### Case 2: Receipt 068 — OCR Letter-O Date Transcription
- **Observed OCR Tokens**: `"02/o1/2018"`.
- **Initial Failure**: Regex rejected the date string due to character `'o'`.
- **Correction**: Added safe contextual regex substitution (`(?<=\d)[oO](?=\d)`), recovering date recall to $70.8\%$ without corrupting alphabetical tokens.

### Case 3: Receipt 011 — Unpunctuated Thermal Total
- **Observed OCR Tokens**: `"DEBIT TEND 86"`.
- **Initial Failure**: Strict decimal regex missed integer amounts.
- **Correction**: Added integer fallback parsing with `'TEND'` anchor detection.

---

## 🧪 Experimental Workflow

The repository adheres to a notebook-first exploration workflow where experimental findings were proven before promoting production components into `src/`:

```text
01_dataset_ingestion.ipynb        --> Ingest and index 170 raw receipts
02_dataset_exploration.ipynb      --> Quality distributions (blur, contrast, brightness)
03_ground_truth.ipynb             --> Stratified benchmark (24 Dev / 9 Holdout)
04_ocr_baseline.ipynb             --> Baseline EasyOCR token extraction
05_preprocessing_experiments.ipynb--> Non-destructive preprocessing evaluation
06_ocr_evaluation.ipynb           --> CER/WER benchmarking across quality tiers
07_kie_development.ipynb          --> KIE heuristic and regex rule development
08_kie_evaluation.ipynb           --> Field recall, precision, and item F1 scoring
09_confidence_model.ipynb         --> Multi-factor confidence calibration
10_confidence_evaluation.ipynb    --> Binned empirical reliability analysis
11_pipeline_validation.ipynb      --> End-to-end receipt pipeline validation
12_financial_summary.ipynb        --> Multi-receipt financial accounting logic
13_final_evaluation.ipynb         --> Frozen final benchmark evaluation
```

---

## 📈 Empirical Confidence-Reliability Analysis

Confidence calibration was evaluated empirically across stratified quality bins:

| Confidence Interval | Sample Count ($N$) | Correct Extractions | Observed Accuracy | Empirical Error Rate |
| :---: | :---: | :---: | :---: | :---: |
| **0.85 – 1.00** | 12 | 12 | 100.0% | 0.0% |
| **0.75 – 0.85** | 24 | 22 | 91.7% | 8.3% |
| **0.70 – 0.75** | 4 | 2 | 50.0% | 50.0% |
| **< 0.70 (Review Flagged)** | 3 | 0 | 0.0% | 100.0% |

---

## 📂 Repository Structure

```text
carbon-crunch/
├── notebooks/       # 13 research and progressive evaluation notebooks
├── src/             # Clean, modular production library
│   ├── config.py         # Pipeline configuration and confidence weights
│   ├── quality.py        # Laplacian blur, RMS contrast, and brightness metrics
│   ├── preprocessor.py   # Quality-routed image preprocessing policy
│   ├── ocr_engine.py     # OCR engine wrapper with token geometry extraction
│   ├── extractor.py      # Spatial prominence, ISO date, item, & total ranking
│   ├── confidence.py     # 4-factor confidence scoring & review gate logic
│   ├── schema.py         # Pydantic v2 data models for structured output
│   ├── summary.py        # Financial accounting and data quality aggregation
│   └── pipeline.py       # End-to-end receipt processing orchestrator
├── tests/           # Automated pytest unit & integration test suite
├── data/            # Raw receipt scans and SHA256 dataset manifest
├── evaluation/      # Stratified 33-receipt ground truth annotations
├── outputs/         # Generated receipt JSONs and financial summary
├── docs/            # Assignment documentation and evaluation report
├── main.py          # Production CLI runner
├── README.md        # Technical documentation
├── requirements.txt # Project dependencies
└── .gitignore       # Git exclusion rules
```

---

## 🚀 Installation & Usage

### 1. Environment Setup
```bash
# Clone the repository
git clone https://github.com/your-username/carbon-crunch.git
cd carbon-crunch

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Run Automated Test Suite
```bash
python -m pytest tests/ -v
```
*Expected: 14/14 unit and integration tests passing.*

### 3. Process Receipts via CLI
```bash
# Process a single receipt image
python main.py --image data/raw/receipts/0.jpg --output-dir outputs

# Process all receipts in batch mode
python main.py --process-all --input-dir data/raw/receipts --output-dir outputs
```

---

## 📋 Representative Partial Extraction

```json
{
  "receipt_id": "receipt_001",
  "status": "PARTIAL",
  "image_quality": {
    "blur_score": 1544.69,
    "contrast_score": 45.52,
    "brightness_score": 125.74,
    "quality_class": "GOOD"
  },
  "store_name": {
    "value": "WALAMART",
    "raw_value": null,
    "confidence": 0.8915,
    "review_required": false
  },
  "date": {
    "value": null,
    "raw_value": null,
    "confidence": 0.6365,
    "review_required": true
  },
  "items": [
    {
      "name": {
        "value": "ALWAYS",
        "confidence": 0.9971,
        "review_required": false
      },
      "price": {
        "value": 1.99,
        "confidence": 0.9971,
        "review_required": false
      },
      "confidence": 0.9971,
      "review_required": false
    }
  ],
  "total_amount": {
    "value": 515.0,
    "raw_value": null,
    "confidence": 0.8890,
    "review_required": false
  },
  "overall_confidence": 0.8057,
  "review_required": true
}
```

---

## ⚠️ Limitations

1. **Heuristic Layout Assumptions**: Relies on standard top-down receipt layouts; circular, handwritten, or highly atypical formats may require manual review.
2. **Severely Faded Thermal Scans**: On receipts where thermal dye has faded entirely, OCR token recovery drops significantly.
3. **Evaluation Sample Size**: The Holdout benchmark contains $N=9$ stratified receipts. While verified thoroughly, performance estimates carry coarse resolution.

---

## 🔮 Future Work

- **Learned Layout Models**: Integrating multimodal document transformers (e.g. LayoutLMv3) for arbitrary multi-column layouts.
- **OCR Ensemble**: Evaluate PaddleOCR and Tesseract as alternative OCR backends and investigate confidence-weighted ensemble voting.
- **Expanded Benchmarks**: Validating against larger multi-thousand receipt datasets across international currencies and multilingual receipts.

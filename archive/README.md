# Version 1 (superseded)

Kept for reference only. Nothing here is imported, tested or shipped.

| Path | What it is | Why it was replaced |
| :--- | :--- | :--- |
| `v1_src/`, `v1_tests/` | Original pipeline and tests | Every item price was the constant 1.99; see the audit in `docs/PROJECT_CHRONICLE.md` |
| `v1_outputs/` | Results the original code produced for 170 receipts | Contains the wrong values described in the audit. `evaluation_report.json` was not computed from labels |
| `v1_ground_truth_empty.json` | Original ground truth file | Every label in it is null |
| `v1_notebooks/` | Original notebooks | The result tables in 05, 06, 08, 09, 10 and 13 are typed-in values, not computed ones. 03 writes the empty ground truth |
| `v1_documentation.md` | Original write-up | Its accuracy figures have no labelled data behind them |
| `score_v1.py` | Scores the version 1 outputs with the current evaluator | Current; used for the comparison in the main README |

# Project Chronicle — Uncrumple (started as "Carbon Crunch")

> **Last updated:** 2026-12-24 · **Status:** LIVE (merged into `master` through pull request 1) · **Headline result:** last sealed run (30 unseen receipts): total 29/30, date 28/30, store 22/30; 18 accepted without review, 3 of them with an error
> **Deadline:** TBD · **Full history:** [`docs/chronicle_archive/`](chronicle_archive/) (none yet)

---

## 0. Briefing (read this first)
- **Task:** read a photo or scan of a receipt and return store, date, currency, line items and total as JSON, with a flag when a person should check it.
- **Where we are:** version 2 rebuilt, tested and measured, with a new 3D app and a finished demo film. It is live on Vercel and merged into `master`. Version 1 is in `archive/` for reference.
- **What the system is:** our rules for layout, field extraction, evidence checks and review gate. Borrowed: RapidOCR with PP-OCR models for text detection and recognition.
- **Main strategic fact:** version 1's published accuracy had no labels behind it. On real labels it got 12/30 totals on the last unseen set (E11).
- **Weak spot:** store names (22/30 unseen). Across the last two sealed runs, 3 of 41 accepted receipts had an error.
- **Name:** Carbon Crunch is a company the first version was made for, so the project was renamed Uncrumple. The name lives in `src/receipt_reader/brand.json`; internals are neutral.
- **Rules you must not break:** §8, above all: never publish a figure that `receipt-reader evaluate` or a saved report does not produce.

## 1. Project Overview
| Item | Value |
| :--- | :--- |
| Goal | Receipt data extraction with a trustworthy review gate |
| Repository | https://github.com/gautamhardik/uncrumple |
| Success metric | (1) wrong receipts among those accepted without review, target 0; (2) share accepted; (3) field accuracy. Definitions in `src/receipt_reader/evaluation.py` |
| Constraints | CPU only, offline, about 4-5 s per receipt |

## 2. Current State & Next Steps
2. **[P1]** Second person checks `evaluation/labels.json` — *done when:* disagreements are resolved and noted.
3. **[P1]** Improve line items: wrapped names, names printed below prices without a table heading — *done when:* F1 improves on a newly drawn unseen set.
4. **[P2]** Currencies without decimals (rupiah, yen).

**Open decisions for the user:** code licence; whether the receipt images may be redistributed; whether anyone who received the version 1 figures should be told they are withdrawn.

## 3. Methodology — How the System Works Now
| Stage | What it does | Origin | File |
| :--- | :--- | :--- | :--- |
| Decode | Size and format limits, camera orientation, transparency | ours on Pillow | `images.py` |
| OCR | Text, boxes, scores; turns rotated pages | RapidOCR (borrowed), rotation handling ours | `ocr.py` |
| Rows | Local tilt correction and row grouping | ours | `layout.py` |
| Values | Money, dates, currency and date-order evidence | ours | `values.py` |
| Fields | Label classification, store, date, items, total and supporting evidence | ours | `fields.py` |
| Gate | Status, review reasons | ours | `pipeline.py` |
| Summary | Spend per currency from accepted receipts only | ours | `summary.py` |
| Positions | Maps values and proofs to places on the page | ours | `trace.py` |
| Interfaces | CLI, HTTP API | ours on FastAPI | `cli.py`, `api.py` |
| App | One 3D room: paper that crumples, scan, peeling words, proof threads, stamp, spike, till. Synthesised sound. Works without WebGL and with reduced motion | ours on Three.js; fonts Bricolage Grotesque and Martian Mono (OFL) | `web/src/`, built into `static/` |
| Film | Twelve-scene scripted demo of the real app: capture rig, motion graphics, voice, composed score | ours; voice by Kokoro-82M (Apache 2.0, model files not in the repository) | `film/` |

## 4. Inputs
| Input | Location | Size | Notes |
| :--- | :--- | :--- | :--- |
| Receipt images | `data/raw/receipts/` | 170 files, 4 exact duplicates | Many names match the public SROIE set. Source and licence not recorded |
| Manifest | `data/manifests/dataset_manifest.csv` | 170 rows | Links `receipt_NNN` ids to file names. Its quality columns are from version 1 |
| Labels | `evaluation/labels.json` | 133 receipts (dev 24, holdout_v1 9, test 40, test_b 30, test_c 30) | One transcription pass, not double-checked |

## 5. Outputs & Artifacts
| Artifact | Location | Status |
| :--- | :--- | :--- |
| Sealed run reports | `evaluation/sealed_test_run_1.json`, `sealed_test_run_2.json`, `sealed_test_run_3.json` | keep unchanged |
| Cached OCR text for the benchmark | `evaluation/ocr/` | regenerate with `--fresh-ocr` |
| Accuracy floors used by the tests | `evaluation/floors.json` | live |
| Version 1 code, outputs, notebooks | `archive/` | superseded |
| README graphics | `docs/media/` (`make.mjs` and `cards.html` draw the stills; clips are cut from `film/` scenes) | live |
| Public app | https://uncrumple-ashy.vercel.app (Vercel project `uncrumple`, open to anyone, user's decision) | live, checked in a browser |
| Container image `receipt-reader:local` | local Docker only | tested; predates the photo-shrinking change, rebuild before use |
| Demo film and captions | `film/out/uncrumple.mp4`, `uncrumple.vtt` | final; 194.8 s, 1920x1080, 60 fps, 88.4 MB; not in git (`film/out/` is ignored) |

## 6. Results Ledger
| ID | Date | What changed | Result | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| E1 | 2026-12-24 | OCR readability on 24 dev receipts: committed EasyOCR output | correct total present 13/24, item prices present 50/119 | baseline |
| E2 | 2026-12-24 | RapidOCR 3.10.1, untouched image | total 24/24, prices 106/119 | adopted |
| E3 | 2026-12-24 | RapidOCR + upscaling to 1000 px | total 23/24, prices 112/119 | not adopted (small, mixed) |
| E4 | 2026-12-24 | RapidOCR + CLAHE | total 24/24, prices 110/119 | not adopted (small) |
| E5 | 2026-12-24 | RapidOCR without per-line angle classifier | total 24/24, prices 110/119, 4.5 s/image | adopted |
| E6 | 2026-12-24 | Version 1 outputs scored on real labels (`archive/score_v1.py`), 40 test receipts | total 11/40, date 22/40, store 7/40, items 0/133; 31 accepted, 31 wrong | baseline |
| E7 | 2026-12-24 | First sealed run on the 40-receipt test split, code hash a1b5f94a (`evaluation/sealed_test_run_1.json`) | total 37/40, date 37/40, store 23/40, items F1 0.66; 24 accepted, 8 wrong (all store name) | store naming and item rules reworked; split is now development data |
| E8 | 2026-12-24 | Second sealed run, 30 new receipts, code hash 79e7be76 (`evaluation/sealed_test_run_2.json`) | total 28/30, date 29/30, store 29/30, currency 30/30, items F1 0.61; 23 accepted, 0 wrong | headline result |
| E10 | 2026-12-24 | Third sealed run, 30 new receipts, code hash 01bb7345 (`evaluation/sealed_test_run_3.json`) | total 29/30, date 28/30, store 22/30, items F1 0.92; 18 accepted, 3 wrong (1 date, 2 store-name precision) | headline result; causes then fixed |
| E11 | 2026-12-24 | Version 1 outputs on the same 30 | total 12/30, date 10/30, store 5/30; 19 accepted, 18 wrong (currency ignored) | comparison |
| E9 | 2026-12-24 | Version 1 outputs on the same 30 | total 8/30, date 12/30, store 9/30, items 0/76; 21 accepted, 18 wrong (currency ignored) | comparison |

## 7. Evaluation — What to Trust
- Only the first scoring of `test` (E7), `test_b` (E8) and `test_c` (E10) is unbiased. The rules changed after E10 and no unseen set has been scored since; 9 receipts remain unviewed. All four splits have since been looked at, so current scores on them are regression checks, not estimates.
- 0 wrong of 23 accepted is consistent with a true error rate up to about 12% (95%, exact binomial).
- For the next unbiased figure, draw from the receipts that have never been labelled or viewed.

## 8. Rules & Invariants
| # | Rule | Why (evidence) |
| :--- | :--- | :--- |
| R1 | Publish only computed figures, and name the report | A2, A3 |
| R2 | Score a sealed set once, then treat it as development data | E7 exposed store naming errors that dev had hidden |
| R3 | Never add unreviewed amounts to spending, and never mix currencies | A7 |
| R4 | A total that nothing else on the receipt supports goes to review | A4 |
| R6 | Keep ONNX Runtime telemetry off (`ORT_DISABLE_TELEMETRY=1` before import) | By default 1.32.0 sends machine details and a persistent device id to Microsoft; seen in the container log |
| R5 | Failures must be visible: no silent defaults for price, currency or date order | A1, A6, A8 |

## 9. Dead Ends (negative knowledge)
| Approach | Result | Root cause | Rule going forward |
| :--- | :--- | :--- | :--- |
| Binarising "low quality" scans (version 1) | Unreadable text | Overall contrast is low for any white page | Do not alter the image unless a benchmark shows a gain |
| EasyOCR | Correct total readable on 13/24 | Weaker recognition on receipts, plus the binarising above | Compare engines on readable totals and prices |
| RapidOCR per-line angle classifier | `9.86X` read as `X98.6` | Flips short upright text | Turn the whole page instead |

## 10. Lessons (strategic)
- Internal agreement on the receipt (payment minus change, subtotal plus tax) separates right totals from wrong ones better than OCR scores do.

## 11. Known Issues & Uncertainties
- The name Uncrumple was checked for existing products and npm/PyPI packages only, not for trademarks. The GitHub repository was renamed from `carbon-crunch` to `uncrumple`; the local folder keeps the old name.
- `archive/` still contains the old company name.
- Labels have had one pass only [UNVERIFIED by a second person].
- CVE-2026-137940 (Pillow 13.0.0) has no fixed release. It needs `ImageMath` division, which this project does not use. CI ignores that one id.

Audit of commit `09c6d91`:

| # | Severity | Finding | Evidence | State |
| :--- | :--- | :--- | :--- | :--- |
| A1 | Critical | Every line-item price is the constant 1.99 | `src/extractor.py:163`; 850 of 850 prices in `outputs/receipts/` | fixed |
| A2 | Critical | Ground truth is entirely null/empty | `evaluation/ground_truth.json`; notebook 03 writes it that way | fixed: 133 receipts labelled |
| A3 | Critical | Reported metrics are typed-in literals and disagree with each other | notebooks 06, 08, 10, 13 (e.g. mean CER 0.182 vs 0.391) | withdrawn; metrics now computed by `evaluation.py` |
| A4 | Critical | README case study says receipt_032 total is 20.00; committed output is 4132.0 | `outputs/receipts/receipt_032.json` | fixed; regression test added |
| A5 | High | Confidence uses constants for pattern, semantic and geometry inputs; extractor scores are discarded | `src/pipeline.py:59-61` | fixed: confidence comes from evidence on the receipt |
| A6 | High | Ambiguous dates always read month-first, though most receipts are Malaysian (day-first) | `src/extractor.py:49` | fixed: order inferred, else flagged |
| A7 | High | Totals needing review are added to total spend; all currencies are summed as USD | `src/summary.py:18`, `src/config.py:8` | fixed |
| A8 | High | OCR errors are swallowed and reported as "no text found" | `src/ocr_engine.py:28` | fixed: separate `OCR_FAILED` status |
| A12 | High | (Version 2) ONNX Runtime telemetry was on by default | container log; ONNX Runtime `docs/Privacy.md` | fixed in `ocr.py` and `Dockerfile`, test added |
| A9 | High | "Quality" routing marks clean white scans as POOR (low overall contrast is just white paper) and binarises them, destroying the text | mean OCR confidence 0.11 (receipt_068), 0.34 (receipt_073) in committed `outputs/ocr/` | fixed: preprocessing removed |
| A10 | Medium | 4 byte-identical image pairs in the data, counted twice in spend (009=020, 044=050, 045=052, 051=054) | SHA-256 in `data/manifests/dataset_manifest.csv` | fixed: counted once by SHA-256 |
| A11 | Medium | Original holdout shares receipt templates with the development set (079-081 vs 073-077) | visual hash comparison | fixed: new random splits |

## 12. Environment & How to Run
```
uv sync
uv run receipt-reader process data/raw/receipts/7.jpg
uv run receipt-reader serve
uv run receipt-reader evaluate
uv run pytest
vercel deploy --prod          # needs a Vercel login; settings in vercel.json, app.py, .vercelignore
```
Workspace: `src/receipt_reader/` package, `tests/`, `evaluation/` benchmark, `data/` images, `archive/` version 1, `docs/` this file.

Second audit (independent review of the version 2 code): 17 findings, all addressed, each reproduction kept as a test in `tests/`. Main ones: a wrong total could be accepted when a tip, coupon, tax or foreign-currency line followed the first total; refunds and declined payments were accepted; very long thin images used over 4 GB; damaged camera data crashed decoding; one locked file aborted a CLI batch; uploads were parsed before the key was checked. A final audit confirmed most fixes and found 8 more, all addressed: the key check could be bypassed behind a URL prefix; word lists for tips, fees and voids missed variants, so any unexplained amount after the total now goes to review.

Film (needs Node, ffmpeg, Chrome, the Kokoro model files, and the app running on port 8765):
```
python film/voice.py kokoro-v1.0.onnx voices-v1.0.bin
cd film && npm install && node scenes.mjs
python film/mix.py film/out film/out/uncrumple.mp4
```

## 13. Session Log (newest first; keep ~10, older → archive)
### S-2026-12-24d — README redesign
- **Intent:** the user asked for an impressive, visual README.
- **Changes:** `~` `README.md` rewritten around animated clips, screenshots, an accuracy chart and a steps strip; `+` `docs/media/` (5.5 MB).
- **Results:** viewed on GitHub in light mode, dark mode and at phone width, no broken images; 257 fast tests and all 7 CI jobs pass. Merged through https://github.com/gautamhardik/uncrumple/pull/2.
- **Repository renamed** from `carbon-crunch` to `uncrumple` at the user's request; README and chronicle links updated, old address redirects. Checked afterwards: 257 fast tests pass, the CI badge and live app respond (HTTP 200).
- **GitHub About box:** description, website (the live app) and 10 topics set at the user's request.
- **Decisions:** only fictional sample receipts appear in the graphics, because the licence of the real ones is unknown. The chart reads the current figures from `evaluation/sealed_test_run_3.json`; the version 1 figures are from E11. The accepted-with-errors figure (3 of 18) stays visible, not folded away.

### S-2026-12-24c — GitHub and Vercel
- **Intent:** the user asked to commit and push everything and to deploy the app on Vercel.
- **Changes:** `+` `app.py`, `vercel.json`, `.vercelignore`, `.python-version`, `web/src/shrink.ts`, `tests/test_hosted_entry.py`; `~` `web/src/main.ts`, `pyproject.toml`, `.gitignore`, `README.md`. Commits on the branch: `4579d08` (rebuild), `9ed6190` (Vercel).
- **Results (command output):** bundle 400 MB of 500 MB allowed. Preview: about 5 s per receipt, 11.9 s for a 12-megapixel photo. Public site: page, three uploads and the report correct in a browser with no errors; a 6.6 MB photo was shrunk and read correctly; receipt images and source files return 404. 257 fast tests pass.
- **Problem & cause:** Vercel refuses request bodies above 4.5 MB, so large photos are now reduced in the browser before upload.
- **Decisions:** open access chosen by the user. The app refuses to start unless access is set on purpose.
- **State at the end:** merged through https://github.com/gautamhardik/uncrumple/pull/1 at the user's request. First CI run (51548290907): 7 jobs passed (tests on Windows and Linux with Python 3.11 and 3.13, audit, web, container). The temporary preview bypass token was revoked and the local server stopped.
- **Known limits:** no rate limiting in front of the public app. The container image predates `shrink.ts`; rebuild before using it. Vercel is not connected to GitHub, so a push does not redeploy.

### S-2026-12-24b — Real receipts in the film
- **Intent:** the user asked for the film to show real receipts being uploaded from `data/raw/receipts`, with nothing personal on screen.
- **Changes:** `+` scene `s03r_real` in `film/scenes.mjs`, `film/answers/X51005361950.json`, `X51005268408.json`, `X51005453802.json` (answers of the running app), four narration lines; `~` `film/rig.mjs`, `layer.js`, `film.css`, `script.json`, `mix.py`.
- **Results:** on these three, store, date, total and every item price match `evaluation/labels.json`. Some item names are imperfect ("GARBAGE BAG (GREEN)" without its "74", "S3S RH", "Durafile H399 (").
- **Decisions:** receipts were picked by eye because many print staff names, card digits or personal email addresses, which a keyword search missed. The file window in the film is drawn, since the real one would show the computer's folders; the files go through the app's real file input.
- **Documentation check:** README accuracy table compared with `sealed_test_run_3.json`: matches. After the last edits: 254 fast tests pass (command output), ruff clean; the 8 real-engine tests were not repeated because `src/` Python code had not changed. No source file is newer than the container image `receipt-reader:local`. README now says the film shows real receipts and replays recorded answers.
- **Film checks:** -15.3 LUFS, peak -1.3 dBFS, no silences or overlapping lines, voice at least 7.4 dB above the rest, no personal metadata in the file. 254 fast tests pass; ruff clean.
- **Problem & cause:** encoding sound and picture in one ffmpeg call held 3 GB while other work was using the machine. Now done in separate steps with 4 threads (380 MB seen).
- **Caveat:** these receipts were used during development, so the scene is a demonstration, not a measurement. Their licence is unknown (§11).

### S-2026-12-24 — Audit and rebuild
- **Intent:** audit the repository, fix everything found, re-audit until clean.
- **Changes:** `+` package `src/receipt_reader/`, `tests/`, `evaluation/`, `pyproject.toml`, `uv.lock`, `Dockerfile`, `.dockerignore`, `.github/workflows/ci.yml`, `docs/PROJECT_CHRONICLE.md`; `~` `README.md`, `.gitignore`; version 1 code, tests, notebooks, outputs, `requirements.txt` and `documentation.md` moved to `archive/`.
- **Results:** E1–E9.
- **Problems & causes:** first sealed run showed 8 wrong accepted receipts, all store names (wrapped names, attached registration numbers, names starting with a digit). Fixed, then confirmed on a second sealed set.
- **Decisions:** replaced EasyOCR with RapidOCR (E1–E5); removed image preprocessing (E3, E4); archived version 1 rather than deleting it.
- **Verification at the first pass:** 158 tests pass (151 fast, 7 with the real engine). Container ran as uid 10001 with a read-only filesystem, 216 MiB, 2.1 s for one receipt; refuses to start without a key. Wheel installed and ran on Python 3.11. Upload page checked in a browser.
- **Bugs found while filming, fixed in `web/src/main.ts`:** when one file of a batch could not be read, its message was replaced at once by the next file; the spike panel stayed open over the next receipt in a queue; an old error message stayed on screen after changing page.
- **Design decision:** the front end is one 3D scene, not a dashboard: a receipt un-crumples, is scanned, its values are highlighted and tied to their proof, then stamped and filed on a spike; the report prints from a till. Cobalt (carbon paper), white, highlighter yellow, stamp red.
- **Added for it:** `src/receipt_reader/trace.py` and `?layout=true` on the API (positions of values and proofs); six fictional sample receipts drawn by `scripts/make_samples.py`.
- **Accuracy after the second audit's fixes (development data):** 75 of 103 accepted, 1 counted wrong (receipt_140: shop name "Banh Mi Cafe" read, label holds the legal name "Banh Mi Cafe Sdn Bhd").
- **App redesign:** new `web/` front end and logo (a U made from a strip of receipt paper). Checked by scripted captures: six samples, queue, duplicates, form errors, removal, CSV/JSON export, phone size, reduced motion, tab order.
- **Final verification (command output, this session):** 254 fast tests and 8 real-engine tests pass; ruff and mypy clean; `uv lock --check` clean; wheel holds the app, samples and `brand.json`. Container: uid 10001, read-only, no capabilities, 193 MiB, 401 without a key, refuses to start without one. Not run: CI on GitHub (nothing pushed).
- **Film checks:** -15.3 LUFS, peak -1.3 dBFS, no silences, no overlapping lines, voice at least 7.8 dB above the music and effects. Nobody has listened to it yet.
- **Demo film:** `film/scenes.mjs` films the app on a virtual clock using recorded real answers (`film/answers/`); `film/voice.py` speaks `film/script.json`; `film/mix.py` composes and mixes. Changing the name or script means re-running these three.
- **Next:** an independent review of the version 2 code is running; act on its findings, then see §2.

## 14. Glossary
| Term | Meaning |
| :--- | :--- |
| Sealed set | Labelled receipts whose contents were not seen while building the rules |
| Accepted | Passed the review gate, so counted in spending |

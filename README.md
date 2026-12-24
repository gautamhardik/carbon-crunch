# Uncrumple

Drop in a photo of a receipt. Uncrumple reads it, shows on the paper where each value came from, and
proves the total against the rest of the receipt. When the receipt does not back a value up, it asks you
to check instead of guessing.

**Try it: https://uncrumple-ashy.vercel.app**

It runs offline on a CPU. There is a 3D web app, an HTTP API and a command line tool.

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```bash
git clone https://github.com/gautamhardik/carbon-crunch.git uncrumple
cd uncrumple
uv sync

# The app, at http://127.0.0.1:8000
uv run receipt-reader serve

# Or straight from the command line. Results go to outputs/
uv run receipt-reader process data/raw/receipts/7.jpg
```

One receipt takes about 2 to 5 seconds on a laptop CPU.

## The app

1. Drop, paste or choose photos, or open one of six fictional samples.
2. The receipt uncrumples, is scanned, and the recognised words lift off the page.
3. The store, date and total are highlighted. Threads tie the total to whatever supports it: payment and
   change, subtotal and tax, or the items.
4. A stamp says **ADDS UP** or **CHECK ME**, with the reasons and editable values beside it.
5. Filed receipts go on the spike. The report prints per currency and saves as CSV or JSON.

It works with a keyboard, on phones, with reduced motion, and without WebGL. Receipts are kept in the
page only: closing it clears them.

## Accuracy

Measured on 30 randomly drawn receipts that nobody had looked at while the rules were written, scored
once (`evaluation/sealed_test_run_3.json`):

| | Version 1 | Version 2 |
| :--- | :---: | :---: |
| Total | 12 / 30 | 29 / 30 |
| Date | 10 / 30 | 28 / 30 |
| Store | 5 / 30 | 22 / 30 |
| Store, date and total all correct | 1 / 30 | 20 / 30 |
| Line items, F1 | 0.00 | 0.92 |
| Accepted without review | 19 | 18 |
| Accepted, but store, date or total wrong | 18 | 3 |

How to read this:

- **Do not treat accepted receipts as certain.** 3 of 18 had an error here: one wrong date, and two store
  names that were incomplete or carried a registration number. An earlier sealed set had 0 of 23.
  Together that is 3 of 41, about 7%. Sample accepted receipts before relying on them for bookkeeping.
- The causes of all three were fixed afterwards, and the review rules were tightened after a further
  audit. Fewer receipts are accepted now. **No unseen set has been scored since**, so the effect on new
  receipts is not known.
- Store names are the weakest field. Totals are the strongest.
- All three sealed runs are kept in `evaluation/`. The first (40 receipts) had 8 of 24 accepted receipts
  wrong, all store names.
- Most receipts are Malaysian, with some from the USA and a few from elsewhere. Expect lower accuracy on
  other layouts.
- Labels were transcribed from the images in one pass and have not been double-checked.
- The accuracy figures published with version 1 had no labelled data behind them and are withdrawn. See
  `archive/README.md`.

Reproduce with `uv run receipt-reader evaluate`. Add `--fresh-ocr` to repeat the text recognition too.

## How it decides

1. **Decode** the image with size limits and the camera's orientation applied.
2. **Recognise text** with [RapidOCR](https://github.com/RapidAI/RapidOCR) (PP-OCR models on ONNX
   Runtime). Pages lying sideways or upside down are turned.
3. **Rebuild rows**, correcting for tilt and curl so that each price stays beside its label.
4. **Extract** store, date, items and total with the rules in `src/receipt_reader/fields.py`. Currency
   and day/month order come from evidence such as `SDN BHD`, `RM` or a US ZIP code.
5. **Check** the total against the rest of the receipt: payment minus change, subtotal plus tax, the sum
   of the items, and repeated totals. A total nothing agrees with always goes to review, and so does one
   followed by an amount that the payment does not explain.

A receipt is accepted only if store, date and total each score at least 0.80, the currency is known, the
day and month cannot be swapped, only one date and one currency are printed, and it does not look like a
credit note or refund. The scores rank how
well supported a value is. They are not calibrated probabilities.

The spending summary adds accepted receipts only, keeps currencies apart, and counts identical files once.

## API

```bash
curl -F file=@receipt.jpg http://127.0.0.1:8000/v1/receipts
```

Add `?layout=true` to also get the position of every word, value and supporting fact on the page.

| Response | Meaning |
| :--- | :--- |
| 200 | Processed. Check `review_required` and `review_reasons` |
| 401 | Missing or wrong `X-API-Key` |
| 408 | The upload took too long |
| 413 | Upload too large |
| 422 | Not a readable image |
| 500 | Text recognition failed |
| 503 | Busy (`Retry-After` is set) or still starting |

Also `/healthz`, `/readyz` and `/openapi.json`. Uploads are processed in memory and never written to disk.

### Settings

Environment variables, all optional:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `RECEIPT_READER_API_KEY` | none | Required to listen on anything but this computer |
| `RECEIPT_READER_REVIEW_THRESHOLD` | 0.80 | Lower accepts more receipts and more mistakes |
| `RECEIPT_READER_CURRENCY` | none | Used when the receipt does not reveal its currency |
| `RECEIPT_READER_DATE_ORDER` | none | `DMY` or `MDY`, used when the receipt does not reveal it |
| `RECEIPT_READER_MAX_IMAGE_BYTES` | 15728640 | Upload size limit |
| `RECEIPT_READER_MAX_IMAGE_PIXELS` | 50000000 | Image size limit |
| `RECEIPT_READER_OCR_THREADS` | 0 (automatic) | CPU threads for recognition |
| `RECEIPT_READER_MAX_CONCURRENCY` | 1 | Requests processed at once |
| `RECEIPT_READER_MAX_QUEUE` | 8 | Requests allowed to wait |
| `RECEIPT_READER_UPLOAD_TIMEOUT` | 60 | Seconds a client may take to send its file |

### Container

```bash
docker build -t receipt-reader .
docker run -p 8000:8000 -e RECEIPT_READER_API_KEY=choose-a-long-random-value receipt-reader
```

The server speaks plain HTTP. Put it behind a proxy that provides HTTPS and rate limiting before exposing it.

### Vercel

`app.py`, `vercel.json` and `.vercelignore` deploy the app to Vercel with `vercel deploy --prod`. Only the app
is uploaded; the receipt images are not. Set `RECEIPT_READER_API_KEY`, or `RECEIPT_READER_ALLOW_ANONYMOUS=1` to
let anyone with the address use it, otherwise it refuses to start. The public link above allows anyone.

Vercel refuses uploads above 4.5 MB. The web app shrinks larger photos in the browser first; direct API calls
have to stay below that size. The first visit after a quiet period takes several seconds longer.

## Development

```bash
uv run pytest                 # everything, including the real OCR engine
uv run pytest -m "not ocr"    # fast tests only
uv run ruff check . && uv run ruff format --check . && uv run mypy

cd web && npm ci && npm run build   # rebuilds src/receipt_reader/static
```

The public name is set in `src/receipt_reader/brand.json`. After changing it, rebuild `web/` and update the
title of this file; a test checks that they agree. Everything internal uses the neutral name
`receipt_reader`, so nothing else has to change.

`film/` holds the demo film as code: `scenes.mjs` films the running app, `voice.py` speaks `script.json` with
[Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), and `mix.py` composes the music and assembles it. The
film replays answers recorded from the reader (`film/answers/`). One scene shows three real receipts from
`data/raw/receipts`, so the note under [Data](#data) applies to the film too. The rendered film is not kept in
git. The commands to make it are in section 12 of `docs/PROJECT_CHRONICLE.md`.

The tests fail if accuracy on the labelled receipts drops below `evaluation/floors.json`. After changing
the rules, run `uv run receipt-reader evaluate` to see which receipts changed.

## Limits

- Amounts need two decimals. Currencies without them, such as rupiah or yen, are not read.
- Dates are assumed to be from 1990 onwards.
- Handwriting is not supported.

## Data

`data/raw/receipts` holds 170 receipt images (four are exact duplicates). Many file names match the public
SROIE dataset; where the images came from and under which licence is not recorded, so check that before
redistributing them. There is no licence file for the code yet.

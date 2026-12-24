# Uncrumple

<p align="center">
  <a href="https://uncrumple-ashy.vercel.app"><img src="docs/media/hero.webp" width="100%" alt="A crumpled ball of paper unfolds into the Uncrumple logo, then the app opens with the words Drop a receipt" /></a>
</p>

<p align="center">
  <b>It reads the paper, then proves the total.</b><br />
  Drop in a photo of a receipt. If the numbers don't back each other up, it asks instead of guessing.
</p>

<p align="center">
  <a href="https://uncrumple-ashy.vercel.app"><img src="docs/media/open.png" height="54" alt="Open the live app" /></a>
</p>

<p align="center">
  <a href="https://github.com/gautamhardik/uncrumple/actions/workflows/ci.yml"><img src="https://github.com/gautamhardik/uncrumple/actions/workflows/ci.yml/badge.svg?branch=master" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/python-3.11+-1f35d1" alt="Python 3.11 or newer" />
  <img src="https://img.shields.io/badge/runs-offline%20on%20a%20CPU-1f35d1" alt="Runs offline on a CPU" />
  <img src="https://img.shields.io/badge/three.js-3D%20app-1f35d1" alt="3D app made with Three.js" />
</p>

<p align="center">
  <a href="#run-it-yourself">Run it</a> &nbsp;·&nbsp;
  <a href="#how-it-decides">How it decides</a> &nbsp;·&nbsp;
  <a href="#accuracy">Accuracy</a> &nbsp;·&nbsp;
  <a href="#api">API</a> &nbsp;·&nbsp;
  <a href="#deploy">Deploy</a> &nbsp;·&nbsp;
  <a href="#development">Development</a>
</p>

## Three facts, one answer

Most scanners hand you a number. Uncrumple shows what backs it up: cash minus change, subtotal plus tax, and every
item added together. If nothing on the receipt agrees with the total, it goes to you.

<img src="docs/media/proof.webp" width="100%" alt="Threads tie the total on a receipt to the cash and change, the subtotal and tax, and the items. Each sum comes to 36.45, and a stamp says Adds up" />

## What it does

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/media/tip.webp" alt="A diner receipt where the grand total with tip is highlighted and tied to the card payment" /><h3>Follows the money</h3>Two totals on one receipt? It picks the one that was actually paid.</td>
    <td width="50%" valign="top"><img src="docs/media/turn.webp" alt="An upside-down receipt turning the right way up" /><h3>Turns the page</h3>Sideways and upside-down photos are set upright first.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/media/ask.webp" alt="A receipt stamped Check me, with the reasons listed beside it" /><h3>Asks when unsure</h3>Unclear dates, two currencies, refunds and credit notes come back to you, with the reason.</td>
    <td width="50%" valign="top"><img src="docs/media/twin.webp" alt="A message saying You already filed this exact picture" /><h3>Remembers</h3>Drop in a whole pile. It spots a picture you already filed.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/media/report.webp" alt="A till printing a report with one total for each currency" /><h3>Prints your report</h3>One total per currency, never mixed. Save it as CSV or JSON.</td>
    <td width="50%" valign="top"><img src="docs/media/anywhere.webp" alt="The app on a phone beside the command line and the API" /><h3>Goes anywhere</h3>Phone, browser, command line or API. Everything can run on your own computer.</td>
  </tr>
</table>

It also works with a keyboard, with reduced motion and without WebGL. Filed receipts live in the page only, so
closing it clears them.



https://github.com/user-attachments/assets/676f6b35-6e59-4ffe-8c28-e91c65000b25


## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```bash
git clone https://github.com/gautamhardik/uncrumple.git
cd uncrumple
uv sync
uv run receipt-reader serve      # the app, at http://127.0.0.1:8000
```

Or skip the app. Results go to `outputs/`:

```bash
uv run receipt-reader process data/raw/receipts/7.jpg
```

One receipt takes about 2 to 5 seconds on a laptop CPU.

## How it decides

<img src="docs/media/how.png" width="100%" alt="Five steps: look, line up, pick out, prove, decide" />

A receipt is accepted only if all of this holds:

- Store, date and total each score at least 0.80. The scores rank how well supported a value is; they are not
  probabilities.
- Something else on the receipt agrees with the total, and no unexplained amount follows it.
- The currency is known, and only one is printed.
- There is one date, and its day and month cannot be swapped.
- It does not look like a credit note or refund.

Everything else goes to a person. The spending summary adds accepted receipts only, keeps currencies apart and
counts identical files once.

Text recognition is [RapidOCR](https://github.com/RapidAI/RapidOCR) (PP-OCR models on ONNX Runtime). The layout,
rules, checks and review gate are this project's own, in `src/receipt_reader/`.

## Accuracy

<img src="docs/media/accuracy.png" width="100%" alt="Right answers out of 30. Total: 29, version 1 had 12. Date: 28, version 1 had 10. Store: 22, version 1 had 5" />

The 30 receipts were drawn at random, never looked at while the rules were written, and scored once
([full report](evaluation/sealed_test_run_3.json)).

> [!IMPORTANT]
> **Do not treat accepted receipts as certain.** 18 of the 30 were accepted without review, and 3 of those had an
> error: one wrong date and two imprecise store names. Check a sample before using them for bookkeeping.

<details>
<summary><b>All the numbers, and how to read them</b></summary>

<br />

| | Version 1 | Now |
| :--- | :---: | :---: |
| Total | 12 / 30 | 29 / 30 |
| Date | 10 / 30 | 28 / 30 |
| Store | 5 / 30 | 22 / 30 |
| Store, date and total all correct | 1 / 30 | 20 / 30 |
| Line items, F1 | 0.00 | 0.92 |
| Accepted without review | 19 | 18 |
| Accepted, but store, date or total wrong | 18 | 3 |

- The causes of all three errors were fixed afterwards and the review rules were tightened, so fewer receipts are
  accepted now. **No unseen set has been scored since**, so the effect on new receipts is not known.
- An earlier sealed set had 0 of 23 accepted receipts wrong. Together that is 3 of 41, about 7%.
- The first sealed set (40 receipts) had 8 of 24 wrong, all store names. All three reports are in `evaluation/`.
- Most receipts are Malaysian, with some from the USA and a few from elsewhere. Expect lower accuracy on other
  layouts.
- Labels were transcribed from the images in one pass and have not been double-checked.
- The accuracy figures published with version 1 had no labelled data behind them and are withdrawn. See
  [archive/README.md](archive/README.md).

Reproduce with `uv run receipt-reader evaluate`. Add `--fresh-ocr` to repeat the text recognition too.

</details>

**What it can't read yet:** handwriting, amounts without two decimals (such as rupiah or yen), and dates before
1990.

## API

```bash
curl -F file=@receipt.jpg http://127.0.0.1:8000/v1/receipts
```

```jsonc
// shortened
{
  "status": "SUCCESS",
  "store_name": { "value": "KOPI TIGA SUDUT SDN BHD", "review_required": false },
  "date": { "value": "2026-11-14", "review_required": false },
  "currency": "MYR",
  "total_amount": { "value": 36.45, "review_required": false },
  "review_required": false,
  "review_reasons": []
}
```

Add `?layout=true` to also get the position of every word, value and supporting fact on the page. Uploads are
processed in memory and never written to disk.

<details>
<summary><b>Responses</b></summary>

<br />

| Response | Meaning |
| :--- | :--- |
| 200 | Processed. Check `review_required` and `review_reasons` |
| 401 | Missing or wrong `X-API-Key` |
| 408 | The upload took too long |
| 413 | Upload too large |
| 422 | Not a readable image |
| 500 | Text recognition failed |
| 503 | Busy (`Retry-After` is set) or still starting |

Also `/healthz`, `/readyz` and `/openapi.json`.

</details>

<details>
<summary><b>Settings</b></summary>

<br />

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

</details>

## Deploy

The server refuses to start beyond your own computer until you decide who may use it: set
`RECEIPT_READER_API_KEY`, or allow everyone on purpose.

**Container**

```bash
docker build -t receipt-reader .
docker run -p 8000:8000 -e RECEIPT_READER_API_KEY=choose-a-long-random-value receipt-reader
```

It speaks plain HTTP. Put it behind a proxy that provides HTTPS and rate limiting before exposing it.

**Vercel**

```bash
vercel deploy --prod
```

Set `RECEIPT_READER_API_KEY`, or `RECEIPT_READER_ALLOW_ANONYMOUS=1` for open access, as the public link has. Only
the app is uploaded; the receipt images are not. Vercel refuses uploads above 4.5 MB: the web app shrinks larger
photos first, but direct API calls have to stay below that. The first visit after a quiet period takes several
seconds longer.

## Development

```bash
uv run pytest                 # everything, including the real OCR engine
uv run pytest -m "not ocr"    # fast tests only
uv run ruff check . && uv run ruff format --check . && uv run mypy

cd web && npm ci && npm run build   # rebuilds src/receipt_reader/static
```

The tests fail if accuracy on the labelled receipts drops below `evaluation/floors.json`. After changing the
rules, run `uv run receipt-reader evaluate` to see which receipts changed.

| Folder | What is in it |
| :--- | :--- |
| `src/receipt_reader/` | The reader, API, command line tool and built app |
| `web/` | The 3D app: Three.js, TypeScript, Vite |
| `evaluation/` | 133 labelled receipts, sealed reports and accuracy floors |
| `film/` | The demo film as code |
| `docs/` | [Project chronicle](docs/PROJECT_CHRONICLE.md) and the graphics on this page |
| `archive/` | Version 1, kept for reference |

<details>
<summary><b>Changing the name, the film or the graphics</b></summary>

<br />

- **Name:** set it in `src/receipt_reader/brand.json`, rebuild `web/` and update the title of this file. A test
  checks that they agree. Everything internal uses the neutral name `receipt_reader`.
- **Film:** `scenes.mjs` films the running app, `voice.py` speaks `script.json` with
  [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), and `mix.py` composes the music and assembles it. It
  replays answers recorded from the reader. One scene shows three real receipts, so the note under
  [Data](#data) applies to it. The commands are in section 12 of the project chronicle.
- **Graphics:** `docs/media/make.mjs` draws the chart, the steps and the button. The chart reads its numbers from
  the sealed report. The clips are cut from the film and show made-up receipts only.

</details>

## Data

`data/raw/receipts` holds 170 receipt images (four are exact duplicates). Many file names match the public SROIE
dataset. Where the images came from and under which licence is not recorded, so check that before redistributing
them. The code has no licence file yet.

<p align="center">
  <br />
  <a href="https://uncrumple-ashy.vercel.app"><img src="docs/media/open.png" height="54" alt="Open the live app" /></a><br /><br />
  <b>See if it adds up.</b>
</p>

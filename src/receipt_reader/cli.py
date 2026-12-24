"""Command line: process files, evaluate against labels, or serve the API."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from receipt_reader import __version__
from receipt_reader.config import Settings
from receipt_reader.errors import ReceiptReaderError
from receipt_reader.files import safe_id, write_json
from receipt_reader.images import EXTENSIONS
from receipt_reader.schema import ReceiptOutput, Status

if TYPE_CHECKING:
    from receipt_reader.layout import Token
    from receipt_reader.pipeline import ReceiptPipeline

logger = logging.getLogger(__name__)
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def collect_images(paths: Iterable[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found += sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)
        elif path.is_file():
            found.append(path)
        else:
            raise FileNotFoundError(f"no such file or folder: {path}")
    return list(dict.fromkeys(p.resolve() for p in found))


def assign_ids(paths: Sequence[Path]) -> dict[Path, str]:
    """Ids are the full file names, so adding a file does not rename the results of others.

    Only when two names still clash (same name in two folders) is a hash of the path added.
    """
    names = {path: safe_id(path.name) for path in paths}
    counts = Counter(name.lower() for name in names.values())
    return {
        path: name
        if counts[name.lower()] == 1
        else f"{name}-{hashlib.sha256(str(path).encode()).hexdigest()[:8]}"
        for path, name in names.items()
    }


def _process_one(pipeline: ReceiptPipeline, rid: str, path: Path) -> tuple[ReceiptOutput, list[Token]]:
    """One bad file must not stop the rest of a batch."""
    try:
        return pipeline.process_with_tokens(rid, path.read_bytes())
    except OSError as exc:
        status, reason = Status.INVALID_IMAGE, f"the file could not be read ({type(exc).__name__})"
    except Exception:
        logger.exception("unexpected failure on %s", path.name)
        status, reason = Status.OCR_FAILED, "unexpected processing error"
    return ReceiptOutput(receipt_id=rid, status=status, review_reasons=[reason]), []


def _process(args: argparse.Namespace, settings: Settings) -> int:
    from receipt_reader.pipeline import ReceiptPipeline
    from receipt_reader.summary import UNREADABLE, summarise_spend

    try:
        images = collect_images(args.paths)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not images:
        print("error: no supported images found", file=sys.stderr)
        return 2
    pipeline = ReceiptPipeline(settings)
    out: Path = args.output_dir
    results: list[ReceiptOutput] = []
    ids = assign_ids(images)
    for number, path in enumerate(images, 1):
        rid = ids[path]
        result, tokens = _process_one(pipeline, rid, path)
        results.append(result)
        write_json(out / "receipts" / f"{rid}.json", result.model_dump(mode="json"))
        if args.save_ocr:
            write_json(
                out / "ocr" / f"{rid}.json",
                {"receipt_id": rid, "tokens": [t.to_dict() for t in tokens]},
            )
        total = result.total_amount.value
        shown = f"{result.currency or '?'} {total:.2f}" if total is not None else "no total"
        print(f"[{number}/{len(images)}] {path.name}: {result.status.value}, {shown}", flush=True)
    summary = summarise_spend(results)
    write_json(out / "financial_summary.json", summary)
    for currency, block in summary["spend_by_currency"].items():
        print(f"{currency} {block['total']:.2f} from {block['receipts']} receipts")
    print(
        f"{len(summary['awaiting_review'])} awaiting review, {len(summary['unreadable'])} unreadable, "
        f"{len(summary['duplicates'])} duplicates. Results are in {out}"
    )
    return 1 if any(r.status in UNREADABLE for r in results) else 0


def _evaluate(args: argparse.Namespace, settings: Settings) -> int:
    from receipt_reader.benchmark import run_benchmark

    report = run_benchmark(args.benchmark, args.split, settings, fresh_ocr=args.fresh_ocr)
    print(json.dumps(report, indent=2))
    if args.output:
        write_json(args.output, report)
    return 0


def _serve(args: argparse.Namespace, settings: Settings) -> int:
    if args.host not in LOOPBACK and not settings.api_key and not args.allow_anonymous:
        print(
            "error: refusing to listen beyond this computer without RECEIPT_READER_API_KEY. "
            "Set it, or pass --allow-anonymous if something in front handles access.",
            file=sys.stderr,
        )
        return 2
    import uvicorn

    from receipt_reader.api import create_app

    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="info", limit_concurrency=200)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="receipt-reader", description="Turn receipt images into checked, structured data."
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-v", "--verbose", action="store_true", help="show diagnostic logging")
    commands = parser.add_subparsers(dest="command", required=True)

    process = commands.add_parser("process", help="process image files or folders")
    process.add_argument("paths", nargs="+", type=Path)
    process.add_argument("-o", "--output-dir", type=Path, default=Path("outputs"))
    process.add_argument(
        "--save-ocr",
        action="store_true",
        help="also save all recognised text, which can include partial card or account numbers",
    )
    process.set_defaults(run=_process)

    evaluate = commands.add_parser("evaluate", help="measure accuracy against labelled receipts")
    evaluate.add_argument("--benchmark", type=Path, default=Path("evaluation"))
    evaluate.add_argument(
        "--split", choices=("dev", "holdout_v1", "test", "test_b", "test_c"), action="append"
    )
    evaluate.add_argument("--fresh-ocr", action="store_true", help="run OCR again, not the cache")
    evaluate.add_argument("--output", type=Path, help="also write the report to this file")
    evaluate.set_defaults(run=_evaluate)

    serve = commands.add_parser("serve", help="run the HTTP API and upload page")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--allow-anonymous", action="store_true")
    serve.set_defaults(run=_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    # Merchant names are often not representable in the Windows console code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    try:
        return int(args.run(args, Settings.from_env()))
    except (ReceiptReaderError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

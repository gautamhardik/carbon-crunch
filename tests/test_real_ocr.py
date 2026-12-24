"""End-to-end checks with the real OCR engine on dataset images."""

import io
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from receipt_reader.images import decode_image
from receipt_reader.ocr import RapidOcrEngine
from receipt_reader.pipeline import ReceiptPipeline
from receipt_reader.schema import Status

pytestmark = pytest.mark.ocr
RECEIPT = Path(__file__).resolve().parent.parent / "data/raw/receipts/X00016469612.jpg"


@pytest.fixture(scope="module")
def pipeline():
    return ReceiptPipeline()


@pytest.mark.parametrize("quarter_turns", [0, 1, 2, 3])
def test_reads_a_receipt_at_any_rotation(pipeline, quarter_turns):
    turned = Image.open(RECEIPT).convert("RGB").rotate(90 * quarter_turns, expand=True)
    buffer = io.BytesIO()
    turned.save(buffer, "JPEG", quality=95)
    result = pipeline.process_bytes("r", buffer.getvalue())
    assert result.total_amount.value == 9.0
    assert result.date.value.isoformat() == "2018-12-25"
    assert result.currency == "MYR"


def test_nothing_loads_the_engine_before_telemetry_is_off():
    code = (
        "import sys, os; import receipt_reader.api, receipt_reader.cli; "
        "assert 'onnxruntime' not in sys.modules; "
        "from receipt_reader.ocr import RapidOcrEngine; RapidOcrEngine(); "
        "assert os.environ['ORT_DISABLE_TELEMETRY'] == '1'"
    )
    environment = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    subprocess.run([sys.executable, "-c", code], check=True, env=environment, timeout=60)


def test_long_strip_does_not_exhaust_memory(pipeline):
    buffer = io.BytesIO()
    Image.new("RGB", (110, 2000), "white").save(buffer, "PNG")
    assert pipeline.process_bytes("strip", buffer.getvalue()).status is Status.NO_TEXT_FOUND


def test_blank_page_has_no_text(pipeline):
    buffer = io.BytesIO()
    Image.new("RGB", (600, 900), "white").save(buffer, "PNG")
    assert pipeline.process_bytes("blank", buffer.getvalue()).status is Status.NO_TEXT_FOUND


def test_engine_failure_is_raised_not_hidden(pipeline):
    from receipt_reader.errors import OcrError

    engine = RapidOcrEngine.__new__(RapidOcrEngine)
    engine.__dict__.update(pipeline.engine.__dict__)
    engine._engine = lambda *a, **k: 1 / 0
    with pytest.raises(OcrError):
        engine.read(decode_image(RECEIPT.read_bytes(), pipeline.settings).astype(np.uint8))

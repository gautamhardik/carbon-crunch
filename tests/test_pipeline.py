import json

import numpy as np
import pytest
from conftest import FakeEngine, image_bytes, lines
from PIL import Image

from receipt_reader.config import Settings
from receipt_reader.errors import ImageTooLargeError, InvalidImageError, OcrError
from receipt_reader.images import decode_image, measure_quality
from receipt_reader.ocr import _pad_strip
from receipt_reader.pipeline import ReceiptPipeline, interpret
from receipt_reader.schema import ReceiptOutput, Status


def run(tokens=(), data=None, error=None, **settings):
    engine = FakeEngine(tokens, error)
    return ReceiptPipeline(Settings(**settings), engine).process_bytes("r1", data or image_bytes())


def test_clean_receipt_passes(good_receipt):
    result = run(good_receipt)
    assert result.status is Status.SUCCESS
    assert not result.review_required
    assert result.total_amount.value == 15.0
    assert result.date.value.isoformat() == "2018-12-25"
    assert result.currency == "MYR"
    assert [i.price for i in result.items] == [9.0, 6.0]
    assert result.overall_confidence == min(
        result.store_name.confidence, result.date.confidence, result.total_amount.confidence
    )
    assert ReceiptOutput.model_validate(json.loads(result.model_dump_json())) == result


def test_confidence_follows_ocr_quality(good_receipt):
    blurry = [type(t)(t.text, t.box, 0.6) for t in good_receipt]
    result = run(blurry)
    assert result.status is Status.REVIEW_REQUIRED
    assert result.total_amount.review_required


def test_missing_date_is_partial():
    result = run(lines("BOOK SDN BHD", "PEN|9.00", "TOTAL|9.00", "CASH|9.00"))
    assert result.status is Status.PARTIAL
    assert "date was not found" in result.review_reasons


def test_ambiguous_date_and_unknown_currency_need_review():
    tokens = lines(
        "ACME TRADING", "Date 09/08/14 11:16", "PEN|9.00", "TOTAL|9.00", "CASH|10.00", "CHANGE|1.00"
    )
    result = run(tokens)
    assert result.review_required
    assert result.currency is None
    configured = run(tokens, default_currency="USD", default_date_order="MDY")
    assert not configured.review_required
    assert configured.date.value.isoformat() == "2014-09-08"


def test_credit_note_is_never_accepted(good_receipt):
    result = run([*good_receipt, *lines(*[""] * 12, "CREDIT NOTE")])
    assert result.review_required


def test_ocr_failure_is_not_reported_as_no_text():
    assert run(error=OcrError("boom")).status is Status.OCR_FAILED
    assert run([]).status is Status.NO_TEXT_FOUND


@pytest.mark.parametrize("data", [b"not an image", b"\xff\xd8\xff", b"GIF89a" + b"0" * 50])
def test_bad_files_are_reported(data):
    result = run(data=data)
    assert result.status is Status.INVALID_IMAGE
    assert result.review_required


def test_limits_and_formats():
    small = Settings(max_image_pixels=1000)
    with pytest.raises(ImageTooLargeError):
        decode_image(image_bytes(), small)
    with pytest.raises(ImageTooLargeError):
        decode_image(image_bytes(), Settings(max_image_bytes=10))
    with pytest.raises(InvalidImageError):
        decode_image(b"", Settings())
    with pytest.raises(InvalidImageError):
        decode_image(image_bytes((10, 10)), Settings())
    for fmt in ("PNG", "WEBP", "BMP", "TIFF"):
        assert decode_image(image_bytes(fmt=fmt), Settings()).shape == (300, 200, 3)


def test_truncated_image_is_invalid():
    noise = Image.fromarray(np.random.default_rng(0).integers(0, 255, (300, 300, 3), np.uint8))
    import io

    buffer = io.BytesIO()
    noise.save(buffer, "JPEG")
    with pytest.raises(InvalidImageError):
        decode_image(buffer.getvalue()[: len(buffer.getvalue()) // 2], Settings())


def test_phone_orientation_and_transparency_are_applied():
    exif = Image.Exif()
    exif[0x0112] = 6
    assert decode_image(image_bytes((300, 200), exif=exif), Settings()).shape == (300, 200, 3)
    clear = decode_image(image_bytes(fmt="PNG", mode="RGBA", color=(0, 0, 0, 0)), Settings())
    assert clear.min() == 255


def test_white_paper_with_dark_text_is_good_quality():
    page = np.full((600, 400, 3), 255, np.uint8)
    page[::20, ::3] = 0
    assert measure_quality(page).quality_class == "GOOD"
    assert measure_quality(np.full((600, 400, 3), 200, np.uint8)).quality_class == "POOR"


def test_no_text():
    assert interpret("x", [], Settings()).status is Status.NO_TEXT_FOUND


@pytest.mark.parametrize(
    "bad",
    [
        {"review_threshold": 2},
        {"default_currency": "DOLLARS"},
        {"default_date_order": "YMD"},
        {"api_key": "clé"},
    ],
)
def test_bad_settings_are_rejected(bad):
    with pytest.raises(ValueError):
        Settings(**bad)


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("RECEIPT_READER_MAX_QUEUE", "3")
    monkeypatch.setenv("RECEIPT_READER_DATE_ORDER", "dmy")
    settings = Settings.from_env()
    assert (settings.max_queue, settings.default_date_order) == (3, "DMY")
    monkeypatch.setenv("RECEIPT_READER_MAX_QUEUE", "lots")
    with pytest.raises(ValueError, match="integer"):
        Settings.from_env()


def test_damaged_camera_data_does_not_crash():
    # Orientation stored as text instead of a number, in a block that is cut short.
    good = image_bytes()
    exif = b"Exif\x00\x00MM\x00*\x00\x00\x00\x08\x00\x02\x01\x12\x00\x02\x00\x00\x00\x01"
    exif += b"A\x00\x00\x00\x01\x1a\x00\x05"
    broken = good[:2] + b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif + good[2:]
    assert decode_image(broken, Settings()).shape == (300, 200, 3)


def test_any_decoder_failure_is_an_invalid_image(monkeypatch):
    monkeypatch.setattr(Image, "open", lambda *a, **k: (_ for _ in ()).throw(TypeError("odd file")))
    with pytest.raises(InvalidImageError):
        decode_image(b"x", Settings())


def test_extreme_strips_are_refused_or_padded():
    with pytest.raises(InvalidImageError):
        decode_image(image_bytes((40, 2000)), Settings())
    assert _pad_strip(np.zeros((2000, 100, 3), np.uint8)).shape == (2000, 500, 3)
    assert _pad_strip(np.zeros((100, 2000, 3), np.uint8)).shape == (500, 2000, 3)
    assert _pad_strip(np.zeros((900, 400, 3), np.uint8)).shape == (900, 400, 3)

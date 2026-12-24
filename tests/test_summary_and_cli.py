import json
from pathlib import Path

import pytest
from conftest import FakeEngine, image_bytes

import receipt_reader.pipeline as pipeline_module
from receipt_reader import cli
from receipt_reader.files import safe_id, write_json
from receipt_reader.pipeline import ReceiptPipeline
from receipt_reader.schema import ExtractedField, ReceiptOutput, Status, TotalField
from receipt_reader.summary import summarise_spend


def receipt(rid, total, currency="USD", store="ACME", review=False, sha=None, status=Status.SUCCESS):
    return ReceiptOutput(
        receipt_id=rid,
        source_sha256=sha,
        status=status,
        currency=currency,
        store_name=ExtractedField[str](value=store, confidence=0.9, review_required=False),
        total_amount=TotalField(value=total, confidence=0.9, review_required=review),
        review_required=review,
    )


def test_only_accepted_receipts_are_added():
    summary = summarise_spend([receipt("a", 100.0), receipt("b", 4683.0, review=True)])
    assert summary["spend_by_currency"]["USD"]["total"] == 100.0
    assert summary["awaiting_review"][0]["unconfirmed_total"] == 4683.0


def test_currencies_are_not_mixed_and_cents_are_exact():
    summary = summarise_spend([receipt("a", 0.1), receipt("b", 0.2), receipt("c", 5.0, currency="MYR")])
    assert summary["spend_by_currency"]["USD"]["total"] == 0.3
    assert summary["spend_by_currency"]["MYR"]["total"] == 5.0


def test_duplicates_count_once_and_store_spellings_merge():
    summary = summarise_spend(
        [
            receipt("a", 5.0, sha="x", store="WAL*MART"),
            receipt("b", 5.0, sha="x"),
            receipt("c", 1.0, sha="y", store="Wal-Mart"),
        ]
    )
    assert summary["duplicates"] == [{"receipt_id": "b", "same_file_as": "a"}]
    assert summary["spend_by_currency"]["USD"]["by_store"] == [
        {"store": "WAL*MART", "total": 6.0, "receipts": 2}
    ]


def test_empty_and_unreadable():
    assert summarise_spend([])["spend_by_currency"] == {}
    bad = receipt("a", None, status=Status.INVALID_IMAGE, review=True)
    assert summarise_spend([bad])["unreadable"][0]["receipt_id"] == "a"


@pytest.fixture
def fake_ocr(monkeypatch, good_receipt):
    monkeypatch.setattr(pipeline_module, "RapidOcrEngine", lambda threads: FakeEngine(good_receipt))


def test_process_command(tmp_path, fake_ocr, capsys):
    source = tmp_path / "in"
    source.mkdir()
    (source / "a b.jpg").write_bytes(image_bytes())
    (source / "a_b.png").write_bytes(image_bytes(fmt="PNG"))
    (source / "notes.txt").write_text("not an image")
    out = tmp_path / "out"
    assert cli.main(["process", str(source), "-o", str(out), "--save-ocr"]) == 0
    assert sorted(p.name for p in (out / "receipts").iterdir()) == ["a_b.jpg.json", "a_b.png.json"]
    assert (out / "ocr" / "a_b.jpg.json").exists()
    summary = json.loads((out / "financial_summary.json").read_text(encoding="utf-8"))
    assert summary["spend_by_currency"]["MYR"]["total"] == 30.0
    assert "MYR 30.00 from 2 receipts" in capsys.readouterr().out


def test_unreadable_file_gives_a_failing_exit_code_but_others_continue(tmp_path, fake_ocr):
    (tmp_path / "bad.jpg").write_bytes(b"nope")
    (tmp_path / "good.jpg").write_bytes(image_bytes())
    assert cli.main(["process", str(tmp_path), "-o", str(tmp_path / "out")]) == 1
    assert (tmp_path / "out" / "receipts" / "good.jpg.json").exists()


def test_usage_errors(tmp_path, capsys):
    assert cli.main(["process", str(tmp_path / "missing")]) == 2
    assert cli.main(["process", str(tmp_path)]) == 2
    with pytest.raises(SystemExit):
        cli.main([])


@pytest.mark.parametrize(
    ("name", "expected"), [("../../etc/passwd", "etc_passwd"), ("...", "receipt"), ("a" * 300, "a" * 100)]
)
def test_ids_are_safe_file_names(name, expected):
    assert safe_id(name) == expected


def test_public_address_needs_a_key(monkeypatch, capsys):
    monkeypatch.delenv("RECEIPT_READER_API_KEY", raising=False)
    assert cli.main(["serve", "--host", "0.0.0.0"]) == 2
    assert "refusing" in capsys.readouterr().err


def test_failed_write_leaves_the_old_file(tmp_path):
    target = tmp_path / "x.json"
    write_json(target, {"ok": 1})
    with pytest.raises(TypeError):
        write_json(target, {"bad": object()})
    assert json.loads(target.read_text()) == {"ok": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["x.json"]


def test_pipeline_reads_files(tmp_path, good_receipt):
    path = tmp_path / "shop.jpg"
    path.write_bytes(image_bytes())
    assert ReceiptPipeline(engine=FakeEngine(good_receipt)).process_file(path).receipt_id == "shop"


def test_ids_do_not_change_when_files_are_added(tmp_path):
    first = [tmp_path / "r.jpg", tmp_path / "r.png"]
    before = cli.assign_ids(first)
    after = cli.assign_ids([tmp_path / "r.bmp", *first])
    assert all(before[p] == after[p] for p in first)
    clash = cli.assign_ids([tmp_path / "a" / "r.jpg", tmp_path / "b" / "r.jpg"])
    assert len(set(clash.values())) == 2


def test_an_unreadable_file_does_not_stop_the_batch(tmp_path, fake_ocr, monkeypatch):
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        (tmp_path / name).write_bytes(image_bytes(color=(len(name), ord(name[0]), 0)))
    original = Path.read_bytes

    def read_bytes(self):
        if self.name == "b.jpg":
            raise PermissionError("locked")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    out = tmp_path / "out"
    assert cli.main(["process", str(tmp_path), "-o", str(out)]) == 1
    summary = json.loads((out / "financial_summary.json").read_text(encoding="utf-8"))
    assert summary["receipts_counted"] == 2
    assert "PermissionError" in summary["unreadable"][0]["reasons"][0]


def test_setup_mistakes_give_a_message_not_a_traceback(tmp_path, fake_ocr, capsys):
    (tmp_path / "a.jpg").write_bytes(image_bytes())
    (tmp_path / "taken").write_text("a file")
    assert cli.main(["process", str(tmp_path / "a.jpg"), "-o", str(tmp_path / "taken")]) == 2
    assert cli.main(["evaluate", "--benchmark", str(tmp_path / "nope")]) == 2
    assert "error:" in capsys.readouterr().err


def test_different_non_latin_stores_stay_apart():
    summary = summarise_spend(
        [receipt("a", 1.0, store="セブン ATM"), receipt("b", 2.0, store="ローソン ATM")]
    )
    assert len(summary["spend_by_currency"]["USD"]["by_store"]) == 2


def test_ids_keep_non_latin_names(tmp_path):
    ids = cli.assign_ids([tmp_path / "收据.jpg", tmp_path / "发票.jpg"])
    assert sorted(ids.values()) == ["发票.jpg", "收据.jpg"]

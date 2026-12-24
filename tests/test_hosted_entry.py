"""The entry point used by hosts must not open the reader to everyone by accident."""

import runpy
from pathlib import Path

import pytest

ENTRY = str(Path(__file__).parents[1] / "app.py")


def test_refuses_to_start_when_access_is_not_decided(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RECEIPT_READER_API_KEY", raising=False)
    monkeypatch.delenv("RECEIPT_READER_ALLOW_ANONYMOUS", raising=False)
    with pytest.raises(RuntimeError, match="RECEIPT_READER_API_KEY"):
        runpy.run_path(ENTRY)


@pytest.mark.parametrize("name", ["RECEIPT_READER_API_KEY", "RECEIPT_READER_ALLOW_ANONYMOUS"])
def test_starts_once_access_is_decided(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.delenv("RECEIPT_READER_API_KEY", raising=False)
    monkeypatch.setenv(name, "1")
    assert runpy.run_path(ENTRY)["app"].title == "Uncrumple"

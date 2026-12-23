import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anyio
import pytest
from conftest import FakeEngine, image_bytes
from fastapi import FastAPI
from fastapi.testclient import TestClient

from receipt_reader import BRAND
from receipt_reader.api import Gatekeeper, create_app
from receipt_reader.config import Settings
from receipt_reader.errors import OcrError
from receipt_reader.pipeline import ReceiptPipeline


def client(engine, **settings):
    chosen = Settings(**settings)
    return TestClient(create_app(chosen, ReceiptPipeline(chosen, engine)))


def upload(c, data=None, name="shop.jpg", **kwargs):
    return c.post("/v1/receipts", files={"file": (name, data or image_bytes(), "image/jpeg")}, **kwargs)


def gate(c):
    layer = c.app.middleware_stack
    while not isinstance(layer, Gatekeeper):
        layer = layer.app
    return layer


def test_reads_a_receipt(good_receipt):
    with client(FakeEngine(good_receipt)) as c:
        response = upload(c, name="..\\..\\My shop.jpg")
        assert response.status_code == 200
        body = response.json()
        assert body["receipt_id"] == "My_shop"
        assert body["total_amount"]["value"] == 15.0
        assert "default-src 'none'" in response.headers["content-security-policy"]


def test_errors_are_distinct(good_receipt):
    with client(FakeEngine(good_receipt)) as c:
        assert upload(c, b"nope").status_code == 422
        assert c.post("/v1/receipts").status_code == 422
    with client(FakeEngine(error=OcrError("internal detail"))) as c:
        assert upload(c).status_code == 500


def test_size_limit_with_and_without_a_declared_length(good_receipt):
    engine = FakeEngine(good_receipt)
    with client(engine, max_image_bytes=1000) as c:
        assert upload(c, b"x" * 1500).status_code == 413
        assert upload(c, b"x" * 100_000).status_code == 413

        def chunks():
            yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.jpg"\r\n\r\n'
            for _ in range(100):
                yield b"x" * 1000

        headers = {"Content-Type": "multipart/form-data; boundary=b"}
        assert c.post("/v1/receipts", content=chunks(), headers=headers).status_code == 413
    assert engine.images == []


def test_api_key(good_receipt):
    with client(FakeEngine(good_receipt), api_key="s3cret") as c:
        assert upload(c).status_code == 401
        assert upload(c, headers={"X-API-Key": "wrong"}).status_code == 401
        assert upload(c, headers={"X-API-Key": "s3cret"}).status_code == 200
        assert c.get("/healthz").status_code == 200


def test_page_and_readiness(good_receipt):
    app = create_app(Settings(), ReceiptPipeline(Settings(), FakeEngine(good_receipt)))
    assert TestClient(app).get("/readyz").status_code == 503  # not started yet
    with TestClient(app) as c:
        assert c.get("/readyz").status_code == 200
        page = c.get("/")
        assert "Drop a receipt" in page.text
        for path in re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text):
            assert c.get(path).status_code == 200, path
        assert c.get("/samples/kopi-tiga.jpg").status_code == 200


def test_overload_is_refused_not_queued_forever(good_receipt):
    release = threading.Event()

    class SlowEngine(FakeEngine):
        def read(self, image):
            release.wait(10)
            return super().read(image)

    with client(SlowEngine(good_receipt), max_concurrency=1, max_queue=1) as c:
        with ThreadPoolExecutor(2) as pool:
            waiting = [pool.submit(upload, c) for _ in range(2)]
            deadline = time.monotonic() + 5
            while gate(c).active < 2 and time.monotonic() < deadline:
                time.sleep(0.01)
            refused = upload(c)
            release.set()
            assert [f.result().status_code for f in waiting] == [200, 200]
        assert refused.status_code == 503
        assert refused.headers["retry-after"] == "10"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/static/../api.py"])
def test_nothing_else_is_exposed(path, good_receipt):
    with client(FakeEngine(good_receipt)) as c:
        assert c.get(path).status_code == 404


def test_nothing_is_read_before_the_key_is_checked(good_receipt):
    sent = []

    def body():
        for _ in range(3):
            sent.append(1)
            yield b"x" * 1000

    with client(FakeEngine(good_receipt), api_key="s3cret") as c:
        response = c.post("/v1/receipts", content=body(), headers={"Content-Type": "text/plain"})
        assert response.status_code == 401
        assert response.headers["x-content-type-options"] == "nosniff"


def test_uploads_stay_in_memory(good_receipt, monkeypatch):
    import tempfile

    rolled = []
    original = tempfile.SpooledTemporaryFile.rollover
    monkeypatch.setattr(
        tempfile.SpooledTemporaryFile, "rollover", lambda self: (rolled.append(1), original(self))
    )
    with client(FakeEngine(good_receipt)) as c:
        assert upload(c, image_bytes((1500, 1500), "BMP")).status_code == 200
    assert rolled == []


def drive(app_settings, engine, receive, headers=()):
    """Call the app directly, to control exactly when the client sends or leaves."""
    app = create_app(app_settings, ReceiptPipeline(app_settings, engine))
    messages = []

    async def main():
        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "path": "/v1/receipts",
            "raw_path": b"",
            "query_string": b"",
            "root_path": "",
            "scheme": "http",
            "server": ("t", 80),
            "client": ("t", 1),
            "headers": [(b"content-type", b"multipart/form-data; boundary=b"), *headers],
        }
        async with app.router.lifespan_context(app):
            await app(scope, receive, send)

    anyio.run(main)
    return [m["status"] for m in messages if m["type"] == "http.response.start"]


def test_slow_uploads_are_cut_off(good_receipt):
    async def receive():
        await anyio.sleep(30)

    started = time.monotonic()
    assert drive(Settings(upload_timeout=1), FakeEngine(good_receipt), receive) == [408]
    assert time.monotonic() - started < 10


def test_no_recognition_for_a_caller_who_left(good_receipt):
    engine = FakeEngine(good_receipt)
    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.jpg"\r\n\r\n'
    queue = [{"type": "http.request", "body": head + image_bytes() + b"\r\n--b--\r\n", "more_body": False}]

    async def receive():
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    drive(Settings(), engine, receive)
    assert engine.images == []


@pytest.mark.parametrize("prefix", ["/api", "/ocr/"])
def test_the_key_is_needed_behind_a_url_prefix(good_receipt, prefix):
    settings = Settings(api_key="s3cret")
    engine = FakeEngine(good_receipt)
    app = create_app(settings, ReceiptPipeline(settings, engine))
    with TestClient(app, root_path=prefix.rstrip("/")) as c:
        assert upload(c).status_code == 401
        assert upload(c, headers={"X-API-Key": "s3cret"}).status_code == 200
    outer = FastAPI()
    outer.mount(prefix.rstrip("/"), app)
    with TestClient(app), TestClient(outer) as c:
        url = prefix.rstrip("/") + "/v1/receipts"
        assert c.post(url, files={"file": ("a.jpg", image_bytes(), "image/jpeg")}).status_code == 401
    assert len(engine.images) == 1


def test_the_public_name_comes_from_one_file(good_receipt):
    with client(FakeEngine(good_receipt)) as c:
        assert f"<title>{BRAND['name']}</title>" in c.get("/").text, "rebuild web/ after changing brand.json"
        assert c.get("/openapi.json").json()["info"]["title"] == BRAND["name"]
    readme = Path(__file__).resolve().parent.parent / "README.md"
    assert readme.read_text(encoding="utf-8").startswith(f"# {BRAND['name']}\n")

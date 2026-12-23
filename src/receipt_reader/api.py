"""HTTP API and a small upload page. Uploaded images are processed in memory, never stored."""

from __future__ import annotations

import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path, PurePath
from typing import Annotated, Any

import anyio
from fastapi import FastAPI, File, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.formparsers import MultiPartParser
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from receipt_reader import BRAND, __version__
from receipt_reader.config import Settings
from receipt_reader.files import safe_id
from receipt_reader.pipeline import ReceiptPipeline
from receipt_reader.schema import ReceiptOutput, Status

logger = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
SAMPLES = Path(__file__).parent / "samples"
#: Room for multipart boundaries and headers around the file itself.
FORM_OVERHEAD = 16 * 1024
UPLOAD_PATH = "/v1/receipts"

_ERROR_CODES = {Status.INVALID_IMAGE: 422, Status.OCR_FAILED: 500}


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
        "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
}


def key_matches(settings: Settings, given: str | None) -> bool:
    expected = settings.api_key
    return expected is None or hmac.compare_digest((given or "").encode(), expected.encode())


class Gatekeeper:
    """Decides on an upload before its body is read, then limits its size and duration.

    Working at this level means that a caller without the key, or one more than the server can
    queue, is turned away without the server storing or parsing anything.
    """

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app, self.settings = app, settings
        self.limit = settings.max_image_bytes + FORM_OVERHEAD
        self.capacity = settings.max_concurrency + settings.max_queue
        self.active = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def secured(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        # Behind a proxy or when mounted, the path carries a prefix.
        path = scope["path"].removeprefix(scope.get("root_path", "").rstrip("/"))
        if path != UPLOAD_PATH or scope["method"] != "POST":
            await self.app(scope, receive, secured)
            return
        headers = Headers(scope=scope)
        refusal = self._refusal(headers)
        if refusal is not None:
            await refusal(scope, receive, secured)
            return
        self.active += 1
        try:
            await self._limited(scope, receive, secured)
        finally:
            self.active -= 1

    def _refusal(self, headers: Headers) -> JSONResponse | None:
        if not key_matches(self.settings, headers.get("x-api-key")):
            return JSONResponse({"detail": "missing or wrong X-API-Key header"}, 401)
        declared = headers.get("content-length", "0")
        if not declared.isdigit() or int(declared) > self.limit:
            return JSONResponse({"detail": "the upload is too large"}, 413)
        if self.active >= self.capacity:
            return JSONResponse({"detail": "busy, try again shortly"}, 503, {"Retry-After": "10"})
        return None

    async def _limited(self, scope: Scope, receive: Receive, send: Send) -> None:
        received, complete, started = 0, False, False
        problem: JSONResponse | None = None
        deadline = anyio.current_time() + self.settings.upload_timeout

        async def counted() -> Message:
            nonlocal received, complete, problem
            if complete:
                return await receive()
            message: Message = {"type": "http.disconnect"}
            with anyio.move_on_at(deadline) as scope_:
                message = await receive()
            if scope_.cancelled_caught:
                problem = JSONResponse({"detail": "the upload took too long"}, 408)
                return {"type": "http.disconnect"}
            received += len(message.get("body", b""))
            complete = not message.get("more_body", False)
            if received > self.limit:
                problem = JSONResponse({"detail": "the upload is too large"}, 413)
                return {"type": "http.disconnect"}  # stops whoever is reading the body
            return message

        async def tracked(message: Message) -> None:
            nonlocal started
            if problem is not None and not started:
                return  # whatever the app answers to the cut-off body is replaced below
            started = True
            await send(message)

        try:
            await self.app(scope, counted, tracked)
        except Exception:
            if problem is None or started:
                raise
        if problem is not None and not started:
            await problem(scope, receive, send)


def create_app(settings: Settings | None = None, pipeline: ReceiptPipeline | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    # Keep uploads in memory. By default the form parser writes anything above 1 MB to disk.
    MultiPartParser.spool_max_size = max(MultiPartParser.spool_max_size, settings.max_image_bytes + 1)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Loading models takes seconds; do it before reporting ready, not on the first request.
        app.state.pipeline = pipeline or await run_in_threadpool(ReceiptPipeline, settings)
        app.state.slots = anyio.Semaphore(settings.max_concurrency)
        yield
        app.state.pipeline = None

    app = FastAPI(title=BRAND["name"], version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.pipeline = None

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/readyz", include_in_schema=False)
    def readyz() -> dict[str, str]:
        if app.state.pipeline is None:
            raise HTTPException(503, "the OCR engine is not loaded")
        return {"status": "ready"}

    @app.post(
        UPLOAD_PATH,
        response_model=ReceiptOutput,
        responses={401: {}, 408: {}, 413: {}, 422: {}, 500: {}, 503: {}},
    )
    async def read_receipt(
        request: Request,
        file: Annotated[UploadFile, File()],
        layout: Annotated[bool, Query(description="Also return where each value was found")] = False,
        x_api_key: Annotated[str | None, Header(description="Checked before the upload is read")] = None,
    ) -> Any:
        """Extract one receipt. A receipt that needs a person still returns 200; check
        ``review_required``."""
        # The gatekeeper has checked this already. Checking again means a routing mistake fails closed.
        if not key_matches(settings, x_api_key):
            raise HTTPException(401, "missing or wrong X-API-Key header")
        data = await file.read(settings.max_image_bytes + 1)
        if len(data) > settings.max_image_bytes:
            raise HTTPException(413, "the upload is too large")
        rid = safe_id(PurePath((file.filename or "receipt").replace("\\", "/")).stem)
        async with app.state.slots:
            if await request.is_disconnected():
                logger.info("caller left while waiting, skipping recognition")
                return Response(status_code=499)
            result: ReceiptOutput = await run_in_threadpool(
                app.state.pipeline.process_bytes, rid, data, layout=layout
            )
        if result.status in _ERROR_CODES:
            raise HTTPException(_ERROR_CODES[result.status], result.review_reasons[0])
        return result

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/samples", StaticFiles(directory=SAMPLES), name="samples")
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    app.add_middleware(Gatekeeper, settings=settings)
    return app

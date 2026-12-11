import asyncio
import base64
import binascii
from concurrent.futures import ThreadPoolExecutor
import hmac
import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response

from .engine import NTTError, UnifiedNTTEngine

_MAX_BODY_BYTES = 6 * 1024 * 1024
_API_WORKERS = 1
_API_QUEUE_CAPACITY = 8
_ADMISSION_TIMEOUT_SECONDS = 0.05


async def _correlation_worker(app):
    queue = app.state.correlation_queue
    loop = asyncio.get_running_loop()
    while True:
        bits, mode, result = await queue.get()
        try:
            if result.cancelled():
                continue
            try:
                output = await loop.run_in_executor(
                    app.state.executor, app.state.engine.correlate, bits, mode
                )
            except Exception as exc:
                if not result.done():
                    result.set_exception(exc)
            else:
                if not result.done():
                    result.set_result(output)
        finally:
            queue.task_done()


@asynccontextmanager
async def _admission_slot(request):
    try:
        await asyncio.wait_for(
            request.app.state.request_slots.acquire(),
            timeout=_ADMISSION_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail="correlation capacity is currently full",
            headers={"Retry-After": "1"},
        ) from exc
    try:
        yield
    finally:
        request.app.state.request_slots.release()


@asynccontextmanager
async def lifespan(app):
    api_token = os.environ.get("PRDU_NTT_API_TOKEN", "")
    if len(api_token) < 32 or not all(33 <= ord(char) <= 126 for char in api_token):
        raise RuntimeError(
            "PRDU_NTT_API_TOKEN must contain at least 32 printable ASCII characters"
        )
    requested_threads = int(os.environ.get("PRDU_NTT_THREADS", "4"))
    table_budget = int(
        os.environ.get("PRDU_NTT_TABLE_BYTES", str(128 * 1024 * 1024))
    )
    app.state.engine = UnifiedNTTEngine(
        requested_threads=requested_threads,
        table_budget_bytes=table_budget,
    )
    app.state.api_token = api_token
    app.state.executor = ThreadPoolExecutor(max_workers=_API_WORKERS)
    app.state.correlation_queue = asyncio.Queue(maxsize=_API_QUEUE_CAPACITY)
    app.state.request_slots = asyncio.Semaphore(
        _API_WORKERS + _API_QUEUE_CAPACITY
    )
    workers = [
        asyncio.create_task(_correlation_worker(app))
        for _ in range(_API_WORKERS)
    ]
    try:
        yield
    finally:
        for worker in workers:
            worker.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
        while not app.state.correlation_queue.empty():
            _, _, result = app.state.correlation_queue.get_nowait()
            if not result.done():
                result.set_exception(RuntimeError("correlation service is shutting down"))
            app.state.correlation_queue.task_done()
        app.state.executor.shutdown(wait=True, cancel_futures=True)
        app.state.engine.close()


app = FastAPI(title="PRDU Unified NTT", version="0.1.0", lifespan=lifespan)


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.post("/v1/correlate")
async def correlate(request: Request, mode: str = "auto"):
    authorization = request.headers.get("authorization", "")
    prefix = "Bearer "
    supplied_token = (
        authorization[len(prefix):] if authorization.startswith(prefix) else ""
    )
    supplied_bytes = supplied_token.encode("utf-8")
    expected_bytes = request.app.state.api_token.encode("ascii")
    if not hmac.compare_digest(supplied_bytes, expected_bytes):
        raise HTTPException(
            status_code=401,
            detail="valid bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    media_type = (
        request.headers.get("content-type", "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )
    if media_type not in ("application/octet-stream", "application/json"):
        raise HTTPException(
            status_code=415,
            detail=(
                "use application/octet-stream or application/json "
                "with a base64 bits field"
            ),
        )

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > _MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail="request body exceeds 6 MiB")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid Content-Length") from exc

    async with _admission_slot(request):
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > _MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail="request body exceeds 6 MiB")
            body.extend(chunk)
        if not body:
            raise HTTPException(status_code=400, detail="request body is empty")
        if media_type == "application/json":
            try:
                document = json.loads(body)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise HTTPException(status_code=400, detail="invalid JSON request") from exc
            if (
                type(document) is not dict
                or set(document) != {"bits"}
                or type(document["bits"]) is not str
            ):
                raise HTTPException(
                    status_code=400,
                    detail="JSON request must contain only a base64 bits field",
                )
            try:
                bits = base64.b64decode(document["bits"], validate=True)
            except (binascii.Error, ValueError) as exc:
                raise HTTPException(status_code=400, detail="bits must be valid base64") from exc
        else:
            bits = bytes(body)

        result_future = asyncio.get_running_loop().create_future()
        try:
            request.app.state.correlation_queue.put_nowait(
                (bits, mode, result_future)
            )
        except asyncio.QueueFull as exc:
            raise HTTPException(
                status_code=503,
                detail="correlation capacity is currently full",
                headers={"Retry-After": "1"},
            ) from exc

        try:
            result = await result_future
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except NTTError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        payload = result.astype("<u4", copy=False).tobytes()
        return Response(
            content=payload,
            media_type="application/vnd.prdu.correlation-u32le",
            headers={
                "X-Correlation-Length": str(result.size),
                "X-Lag-First": str(1 - len(bits)),
                "X-Lag-Last": str(len(bits) - 1),
            },
        )

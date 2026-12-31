import asyncio
import logging
import shutil
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException

from .config import settings
from .routes import auth, processing, sessions, transcripts, review
from .services.auth import DB
from .services.queue import dispatch
from .services.generation import dispatch_drafts
from .services.storage import sweep

log = logging.getLogger("mozhipin")


async def maintenance():
    while True:
        await asyncio.sleep(900)
        try:
            await asyncio.to_thread(sweep)
        except Exception:
            log.error("Retention sweep failed")


async def deliveries():
    while True:
        try:
            await asyncio.to_thread(dispatch)
            await asyncio.to_thread(dispatch_drafts)
        except Exception:
            log.warning("Delivery unavailable. Queued jobs will retry.")
        await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app):
    for tool in ["ffmpeg", "ffprobe"]:
        if not shutil.which(tool):
            raise RuntimeError(f"Install {tool} before startup.")
    settings.media.mkdir(mode=0o700, parents=True, exist_ok=True)
    settings.media.chmod(0o700)
    await asyncio.to_thread(sweep)
    tasks = [asyncio.create_task(maintenance())]
    if settings.broker:
        tasks.append(asyncio.create_task(deliveries()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(
    title="MozhiPin AI",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
prefix = "/api/v1"
app.include_router(auth.router, prefix=prefix)
app.include_router(sessions.router, prefix=prefix)
app.include_router(processing.router, prefix=prefix)
app.include_router(transcripts.router, prefix=prefix)
app.include_router(review.router, prefix=prefix)


def error(request, status, code, message):
    return JSONResponse(
        dict(
            code=code,
            message=message,
            request_id=request.state.rid,
            retry=status >= 500 or status == 408,
        ),
        status_code=status,
    )


@app.middleware("http")
async def boundaries(request: Request, call_next):
    request.state.rid = uuid4().hex
    origin = request.headers.get("origin")
    if origin and origin != "chrome-extension://" + settings.extension_id:
        return error(request, 403, "origin", "This browser origin is not allowed.")
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error("Request %s failed (%s)", request.state.rid, type(exc).__name__)
        response = error(
            request,
            500,
            "internal",
            "Local service error. Check the database and disk space.",
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Request-ID"] = request.state.rid
    return response


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(request, exc.status_code, getattr(exc, "code", "request"), exc.detail)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    issue = exc.errors()[0]
    field = str(issue["loc"][-1])
    if field == "body" and str(issue.get("ctx", {}).get("error")) in (
        "consent",
        "recorded_at",
    ):
        field = str(issue["ctx"]["error"])
    labels = {
        "consent": "Confirm permission for this recording.",
        "time_zone": "Choose a valid IANA time zone.",
        "title": "Enter a title of 1–160 characters.",
        "recorded_at": "Enter a valid recording date and local time.",
        "retention_days": "Choose 1–365 days.",
        "password": "Use a password of 12–128 characters.",
        "username": "Check the username format.",
    }
    return error(
        request,
        422,
        "validation",
        labels.get(field, "Check the required fields and try again."),
    )


@app.get(prefix + "/health")
def health(db: DB):
    db.execute(text("SELECT 1 FROM sessions LIMIT 1"))
    return {"status": "ok"}

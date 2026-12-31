"""Fail closed on new access and stop sending private bytes after revocation.

Already transferred bytes, including browser-created audio blobs and downloads,
are outside the server's control. Range behavior is preserved for source media.
"""

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from starlette.requests import ClientDisconnect

from ..db import Database, now
from ..errors import Problem, missing
from ..models import Login, Session
from .storage import visible


def access_guard(owner, login_id, sid):
    def check():
        with Database() as db:
            if not db.scalar(
                select(Login.id).where(
                    Login.id == login_id,
                    Login.user_id == owner,
                    Login.expires_at > now(),
                )
            ):
                raise Problem(401, "authentication", "Sign in to continue.")
            if not db.scalar(
                select(Session.id).where(
                    Session.id == sid, Session.owner_id == owner, visible()
                )
            ):
                raise missing()

    return check


class GuardedResponse:
    def __init__(self, *args, guard, cleanup=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.guard = guard
        self.cleanup = cleanup

    async def __call__(self, scope, receive, send):
        started = False

        async def guarded_send(message):
            nonlocal started
            if message["type"] in ("http.response.start", "http.response.body"):
                try:
                    await run_in_threadpool(self.guard)
                except Problem:
                    if started:
                        # Headers are already sent. Abort instead of emitting
                        # a successful truncated Content-Length response.
                        raise ClientDisconnect() from None
                    raise
            await send(message)
            if message["type"] == "http.response.start":
                started = True

        # Do not let ASGI zero-copy pathsend bypass per-chunk authorization.
        extensions = dict(scope.get("extensions", {}))
        extensions.pop("http.response.pathsend", None)
        try:
            await run_in_threadpool(self.guard)
            await super().__call__(
                {**scope, "extensions": extensions}, receive, guarded_send
            )
        finally:
            if self.cleanup:
                self.cleanup()


class PrivateFileResponse(GuardedResponse, FileResponse):
    chunk_size = 256 * 1024


class PrivateStreamResponse(GuardedResponse, StreamingResponse):
    pass


def bytes_chunks(data):
    for index in range(0, len(data), 256 * 1024):
        yield data[index : index + 256 * 1024]

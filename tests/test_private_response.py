import asyncio
from uuid import UUID

import pytest
from starlette.requests import ClientDisconnect
from test_api import create


def test_private_bytes_stop_on_delete(client, auth, clips):
    from sqlalchemy import select
    from app.db import Database
    from app.models import Login
    from app.services.auth import digest
    from app.services.private_response import PrivateStreamResponse, access_guard

    path = create(client, auth)
    sid = UUID(path.rsplit("/", 1)[1])
    with Database() as db:
        login = db.scalar(
            select(Login).where(
                Login.token_hash == digest(auth["Authorization"].split()[1])
            )
        )
        guard = access_guard(login.user_id, login.id, sid)
    seen = []
    closed = []
    res = PrivateStreamResponse(
        iter([b"first", b"second"]), guard=guard, cleanup=lambda: closed.append(True)
    )

    async def send(message):
        if message["type"] == "http.response.body":
            seen.append(message["body"])
            if len(seen) == 1:
                assert client.delete(path, headers=auth).status_code == 200

    async def receive():
        return {"type": "http.disconnect"}

    with pytest.raises(ClientDisconnect):
        asyncio.run(
            res({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send)
        )
    assert seen == [b"first"] and closed == [True]

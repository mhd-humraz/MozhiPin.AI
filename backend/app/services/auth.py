from hashlib import sha256
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import db_session, now
from ..errors import Problem
from ..models import Login

DB = Annotated[Session, Depends(db_session)]
hasher = PasswordHasher()


def digest(value: str):
    return sha256(value.encode()).hexdigest()


def matches(encoded, value):
    try:
        return hasher.verify(encoded, value)
    except VerificationError:
        return False


def authenticate(db: DB, authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    if token and scheme.lower() == "bearer":
        login = db.scalar(
            select(Login).where(
                Login.token_hash == digest(token), Login.expires_at > now()
            )
        )
        if login:
            return login
    raise Problem(401, "authentication", "Sign in to continue.")


Auth = Annotated[Login, Depends(authenticate)]

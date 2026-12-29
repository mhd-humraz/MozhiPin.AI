from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from .db import Database
from .models import User
from .schemas import Credentials
from .services.auth import hasher


def provision(username, password):
    data = Credentials(username=username, password=password)
    with Database.begin() as db:
        db.add(
            User(
                username=data.username.lower(),
                password_hash=hasher.hash(data.password.get_secret_value()),
            )
        )


if __name__ == "__main__":
    name = input(
        "Username (3–40 letters, numbers, dots, hyphens or underscores) "
    ).strip()
    password = getpass("Password (12–128 characters) ")
    if password != getpass("Repeat password "):
        raise SystemExit("Passwords differ.")
    try:
        provision(name, password)
    except ValidationError:
        raise SystemExit("Check the username format and password length.")
    except IntegrityError:
        raise SystemExit("Username already taken.")
    print("Local account created.")

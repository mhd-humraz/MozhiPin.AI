from fastapi import HTTPException


class Problem(HTTPException):
    def __init__(self, status, code, message):
        super().__init__(status, detail=message)
        self.code = code


def missing():
    return Problem(404, "not_found", "This session is unavailable or has expired.")

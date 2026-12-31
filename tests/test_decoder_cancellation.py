"""Cancellation of a child process and worker lease invalidation."""

import sys
from tempfile import TemporaryFile
from time import monotonic

import pytest


def test_audio_child_terminated_on_cancel(service):
    from app.services.audio import run_decoder
    from app.worker import Superseded

    checks = 0

    def cancel():
        nonlocal checks
        checks += 1
        if checks >= 3:
            raise Superseded()

    with TemporaryFile() as output:
        start = monotonic()
        with pytest.raises(Superseded):
            run_decoder(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                output,
                check=cancel,
            )
        assert monotonic() - start < 5

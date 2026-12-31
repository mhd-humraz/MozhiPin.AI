"""Seekable source clock shared by playback and recognition. No named PCM files."""

import struct
import subprocess
from tempfile import TemporaryFile
from time import monotonic

from ..config import settings
from .media import FORMATS

RATE = 16000


class DecodeFailure(Exception):
    pass


def run_decoder(args, output, check=None, timeout=180):
    """Terminate the child and release its descriptors on cancellation or timeout."""
    if check:
        check()
    deadline = monotonic() + timeout
    with subprocess.Popen(args, stdout=output, stderr=subprocess.DEVNULL) as child:
        try:
            while True:
                if check:
                    check()
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                try:
                    status = child.wait(timeout=min(0.5, remaining))
                    if status:
                        raise subprocess.CalledProcessError(status, args)
                    if check:
                        check()
                    return
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def decode(media, check=None):
    from .storage import media_path

    return decode_path(
        media_path(media.storage_key), media.format, check, settings.media
    )


def decode_path(path, media_format, check=None, temporary_dir=None):
    """Shared decoder for the worker and read-only, offline research runs."""
    # Offset the container to zero, filling holes and leading audio delay with silence.
    output = TemporaryFile(dir=temporary_dir)
    try:
        run_decoder(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                FORMATS[media_format],
                "-copyts",
                "-start_at_zero",
                "-i",
                str(path),
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-af",
                "aresample=16000:async=1:first_pts=0",
                "-ar",
                str(RATE),
                "-t",
                "3601",
                "-c:a",
                "pcm_s16le",
                "-f",
                "s16le",
                "pipe:1",
            ],
            output,
            check=check,
        )
        n = output.tell()
        if n < 2 or n % 2 or n > RATE * 2 * 3600:
            raise DecodeFailure()
        output.seek(0)
        return output, n
    except (OSError, subprocess.SubprocessError, DecodeFailure) as exc:
        output.close()
        raise DecodeFailure() from exc
    except BaseException:
        output.close()
        raise


def wav_chunks(file, n):
    with file:
        yield struct.pack(
            "<4sI4s4sIHHIIHH4sI",
            b"RIFF",
            n + 36,
            b"WAVE",
            b"fmt ",
            16,
            1,
            1,
            RATE,
            RATE * 2,
            2,
            16,
            b"data",
            n,
        )
        while data := file.read(262144):
            yield data

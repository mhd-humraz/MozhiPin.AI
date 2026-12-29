"""Seekable source clock shared by playback and recognition. No named PCM files."""

import struct
import subprocess
from tempfile import TemporaryFile

from ..config import settings
from .media import FORMATS
from .storage import media_path

RATE = 16000


class DecodeFailure(Exception):
    pass


def decode(media):
    # Offset the container to zero, filling holes and leading audio delay with silence.
    output = TemporaryFile(dir=settings.media)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                FORMATS[media.format],
                "-copyts",
                "-start_at_zero",
                "-i",
                str(media_path(media.storage_key)),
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
            stdout=output,
            stderr=subprocess.DEVNULL,
            timeout=180,
            check=True,
        )
        n = output.tell()
        if n < 2 or n % 2 or n > RATE * 2 * 3600:
            raise DecodeFailure()
        output.seek(0)
        return output, n
    except (OSError, subprocess.SubprocessError, DecodeFailure) as exc:
        output.close()
        raise DecodeFailure() from exc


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

"""Restrict demuxers and protocols, then decode the audio track to a null sink."""

import json
import math
import subprocess
from pathlib import Path

from ..errors import Problem

LIMIT = 250 * 1024 * 1024
FORMATS = {"mp3": "mp3", "wav": "wav", "m4a": "mov", "mp4": "mov", "webm": "matroska"}
INVALID = "Choose an intact MP3, WAV, M4A, WebM or MP4 with decodable audio."


def check_size(size):
    if size > LIMIT:
        raise Problem(413, "size", "The file exceeds 250 MiB.")
    if size <= 0:
        raise Problem(422, "empty", "Choose a non-empty recording.")


def duration(seconds):
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError()
    if seconds > 3600:
        raise Problem(422, "duration", "The recording exceeds 60 minutes.")
    return max(1, round(seconds * 1000))


def inspect_media(path: Path, extension: str):
    demux = FORMATS.get(extension)
    if not demux:
        raise Problem(422, "format", INVALID)
    # A forced demuxer would interpret arbitrary bytes as audio. Allow auto-detection
    # only from the selected container family. Never follow external URLs.
    source = [
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        demux,
        "-i",
        str(path),
    ]
    try:
        with path.open("rb") as header:
            data = header.read(4096)
        if extension == "webm" and b"webm" not in data:
            raise ValueError()
        if demux == "mov" and (data[4:8] != b"ftyp" or data[8:12] == b"qt  "):
            raise ValueError()
        probe = subprocess.run(
            [
                "ffprobe",
                *source,
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,sample_rate,channels,duration",
                "-of",
                "json",
            ],
            capture_output=True,
            check=True,
            timeout=20,
        )
        if probe.stderr:
            raise ValueError()
        info = json.loads(probe.stdout)
        audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
        if not audio:
            raise Problem(
                422, "no_audio", "No audio track found. Choose a recording with sound."
            )
        reported = float(info["format"].get("duration", 0))
        if reported > 3600:
            duration(reported)
        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-xerror",
                *source,
                "-map",
                "0:a:0",
                "-t",
                "3601",
                "-progress",
                "pipe:1",
                "-nostats",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            check=True,
            timeout=180,
        )
        if result.stderr:
            raise ValueError()
        elapsed = [
            int(line.split(b"=")[1])
            for line in result.stdout.splitlines()
            if line.startswith(b"out_time_us=") and not line.endswith(b"N/A")
        ]
        decoded = max(elapsed, default=0) / 1000000
        length = duration(decoded)
        return dict(
            duration_ms=length,
            format=extension,
            codec=audio["codec_name"],
            channels=int(audio["channels"]),
            sample_rate=int(audio["sample_rate"]),
            validated=True,
        )
    except subprocess.TimeoutExpired:
        raise Problem(
            422,
            "timeout",
            "Validation timed out. Try a shorter or re-encoded recording.",
        )
    except (subprocess.CalledProcessError, KeyError, TypeError, ValueError):
        raise Problem(422, "invalid_media", INVALID)

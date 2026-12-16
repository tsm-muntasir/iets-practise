"""Audio upload checks that need no external tool. Pure Python.

An upload is accepted only if (1) its declared type is on the allowlist, (2) its first bytes really are
that container, and (3) its duration, measured by the server, is within the limit for the question.
The client's filename and claimed duration are never trusted.
"""

import json
import re
import struct

# Browsers record to WebM (Chrome, Firefox, Edge) or MP4 (Safari). WAV, MP3 and Ogg are also accepted.
ALLOWED = {
    "audio/webm": "webm",
    "video/webm": "webm",  # some browsers label audio-only WebM as video/webm
    "audio/ogg": "ogg",
    "audio/opus": "ogg",
    "audio/mp4": "mp4",
    "audio/x-m4a": "mp4",
    "audio/aac": "mp4",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
}


def base_type(content_type: str | None) -> str:
    """'audio/webm;codecs=opus' becomes 'audio/webm'."""
    return (content_type or "").split(";")[0].strip().lower()


def sniff_container(data: bytes) -> str | None:
    """The container the bytes really are, from their first bytes, or None if it is none we accept."""
    head = data[:16]
    if head[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"  # EBML header (WebM and Matroska)
    if head[:4] == b"OggS":
        return "ogg"
    if data[4:8] == b"ftyp":
        return "mp4"
    if head[:3] == b"ID3" or (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "mp3"
    return None


def check_declared_type(content_type: str | None, data: bytes) -> str:
    """Return the container, or raise ValueError with a reason that is safe to show to the user."""
    declared = ALLOWED.get(base_type(content_type))
    if declared is None:
        raise ValueError("That audio format is not supported.")
    actual = sniff_container(data)
    if actual is None:
        raise ValueError("That file is not a recognised audio recording.")
    if actual != declared:
        raise ValueError("The file does not match its declared audio type.")
    return actual


def wav_duration_ms(data: bytes) -> int | None:
    """Duration of a PCM WAV file from its header, or None if it cannot be read."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    pos, byte_rate, data_size = 12, 0, None
    while pos + 8 <= len(data):
        chunk_id = data[pos : pos + 4]
        (size,) = struct.unpack("<I", data[pos + 4 : pos + 8])
        if chunk_id == b"fmt " and pos + 8 + 16 <= len(data):
            byte_rate = struct.unpack("<I", data[pos + 16 : pos + 20])[0]
        elif chunk_id == b"data":
            data_size = min(size, len(data) - pos - 8)  # streamed WAVs may claim 0 or more than exists
            break
        pos += 8 + size + (size & 1)
    if not byte_rate or data_size is None:
        return None
    return int(data_size * 1000 / byte_rate)


def parse_ffprobe_duration(output: str) -> int | None:
    """Duration in milliseconds from `ffprobe -print_format json -show_format` output."""
    try:
        seconds = float(json.loads(output)["format"]["duration"])
    except (ValueError, KeyError, TypeError):
        return None
    if seconds != seconds or seconds < 0 or seconds == float("inf"):  # NaN and infinity
        return None
    return int(round(seconds * 1000))


_OUT_TIME = re.compile(r"^out_time=(\d+):(\d{2}):(\d{2})\.(\d+)\s*$", re.MULTILINE)


def parse_ffmpeg_progress_time(output: str) -> int | None:
    """Duration in milliseconds from the last `out_time=` line of `ffmpeg -progress` output.

    Browser recordings (MediaRecorder WebM) often have no duration in their header, so the file is
    decoded to nowhere and the time reached is read instead.
    """
    matches = _OUT_TIME.findall(output)
    if not matches:
        return None
    hours, minutes, seconds, fraction = matches[-1]
    millis = int(fraction[:3].ljust(3, "0"))
    return ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + millis

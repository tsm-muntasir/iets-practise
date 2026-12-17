"""Measure how long an uploaded recording really is, using the server's own tools.

The client's claimed duration is never used. PCM WAV is measured from its header. Everything else goes
through `ffprobe`, and if the container has no duration in its header (which is normal for browser
recordings), through a decode with `ffmpeg` that reads the time reached.
"""

import asyncio
import contextlib
import tempfile
from pathlib import Path

from app.core.audio import parse_ffmpeg_progress_time, parse_ffprobe_duration, wav_duration_ms

TOOL_TIMEOUT_SECONDS = 30.0


class AudioUnreadable(Exception):
    """The bytes are not audio the server can measure."""


class AudioToolsUnavailable(Exception):
    """ffprobe or ffmpeg is not installed or did not finish. Not the learner's fault."""


async def _run(args: list[str]) -> tuple[int, str]:
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except FileNotFoundError as exc:
        raise AudioToolsUnavailable(f"{args[0]} is not installed") from exc
    try:
        out, _ = await asyncio.wait_for(process.communicate(), timeout=TOOL_TIMEOUT_SECONDS)
    except TimeoutError as exc:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        raise AudioToolsUnavailable(f"{args[0]} timed out") from exc
    return process.returncode or 0, out.decode("utf-8", errors="replace")


async def measure_duration_ms(data: bytes, container: str) -> int:
    """Duration of `data` in milliseconds. `container` is the sniffed container, e.g. "webm"."""
    if container == "wav":
        measured = wav_duration_ms(data)
        if measured is not None:
            return measured
    with tempfile.TemporaryDirectory(prefix="probe-") as folder:
        path = Path(folder) / f"upload.{container}"
        await asyncio.to_thread(path.write_bytes, data)
        code, out = await _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", str(path)])
        if code != 0:
            raise AudioUnreadable("ffprobe could not read the file")
        duration = parse_ffprobe_duration(out)
        if duration is not None and duration > 0:
            return duration
        code, out = await _run(
            ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-f", "null", "-progress", "pipe:1", "-"]
        )
        if code != 0:
            raise AudioUnreadable("ffmpeg could not decode the file")
        decoded = parse_ffmpeg_progress_time(out)
        if decoded is None:
            raise AudioUnreadable("the duration could not be determined")
        return decoded

import shutil
import subprocess

import pytest

from app.speech.probe import AudioToolsUnavailable, AudioUnreadable, measure_duration_ms
from tests.support.fakes import make_wav

TOOLS = shutil.which("ffprobe") is not None and shutil.which("ffmpeg") is not None


async def test_a_wav_is_measured_from_its_header_without_any_tool():
    assert await measure_duration_ms(make_wav(2.5), "wav") == 2500


def make_webm(path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    args = [
        ffmpeg,
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-c:a",
        "libopus",
        str(path),
    ]
    subprocess.run(args, check=True)  # noqa: S603


@pytest.mark.skipif(not TOOLS, reason="ffprobe and ffmpeg are not installed")
async def test_ffprobe_measures_a_real_webm_recording(tmp_path):
    path = tmp_path / "tone.webm"
    make_webm(path)
    measured = await measure_duration_ms(path.read_bytes(), "webm")
    assert 1900 <= measured <= 2200


@pytest.mark.skipif(not TOOLS, reason="ffprobe and ffmpeg are not installed")
async def test_bytes_that_are_not_audio_are_unreadable():
    with pytest.raises(AudioUnreadable):
        await measure_duration_ms(b"\x1a\x45\xdf\xa3 this is not really a webm file", "webm")


@pytest.mark.skipif(TOOLS, reason="only meaningful when the tools are missing")
async def test_missing_tools_are_reported_as_unavailable_and_not_as_a_bad_upload():
    with pytest.raises(AudioToolsUnavailable):
        await measure_duration_ms(b"\x1a\x45\xdf\xa3 anything", "webm")

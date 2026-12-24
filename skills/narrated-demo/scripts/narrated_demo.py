#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["kokoro-onnx==0.6.1", "playwright==1.66.1"]
# ///
"""Record a narrated walkthrough of a web app from a demo script.

Speech is generated first, so each step stays on screen at least as long as its
narration. Usage: ``uv run --script narrated_demo.py .demos/<name>/demo.py``.
"""

# ruff: noqa: T201 -- CLI output
# why: uv installs the two libraries only when the script runs, so tests and
# linters never see them; pylint also mistakes wave writers for readers.
# pylint: disable=import-error,import-outside-toplevel,no-member

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import html
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from typing import TYPE_CHECKING, Any
import urllib.request
import wave

if TYPE_CHECKING:
    from collections.abc import Callable

SAMPLE_RATE = 24000
FPS = 30
LEAD_SECONDS = 0.6
GAP_SECONDS = 0.5
TAIL_SECONDS = 1.0
RESULT_SECONDS = 1.5
CUE_MS = 600
CUE_STYLE = {
    "title": "display:none",
    "highlight": "outline:3px solid #f59e0b;border-radius:6px",
}
CACHE = Path.home() / ".cache" / "narrated-demo"
MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
)
MODEL_FILES = {
    "kokoro-v1.0.onnx": (
        "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"
    ),
    "voices-v1.0.bin": (
        "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"
    ),
}
PRONUNCIATION_RE = re.compile(r"\{([^{}|]+)\|([^{}|]+)\}")
SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")


class DemoError(Exception):
    """A problem the author of the demo script can fix."""


@dataclass
class Step:
    """One narrated step: what is shown, what is said, what is done."""

    title: str
    text: str
    action: Callable[[Any], None] | None


@dataclass
class Demo:
    """A validated demo script."""

    setup: Callable[[Any], None]
    steps: list[Step]
    voice: str = "pf_dora"
    lang: str = "pt-br"
    speed: float = 1.0
    viewport: tuple[int, int] = (1600, 900)
    context: dict[str, Any] = field(default_factory=dict)


def load_demo(path: Path) -> Demo:
    """Run the demo script and validate the names it defines.

    Args:
        path: Demo script.

    Returns:
        The validated demo.

    Raises:
        DemoError: If the script is missing something or has a wrong value.
    """
    names = runpy.run_path(str(path))
    if not callable(names.get("setup")):
        raise DemoError("demo script must define setup(page)")
    raw_steps = names.get("STEPS")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise DemoError("STEPS must be a non-empty list")
    steps = []
    for number, raw in enumerate(raw_steps, 1):
        if not isinstance(raw, tuple) or len(raw) != 3:
            raise DemoError(f"step {number} must be (title, narration, action)")
        title, text, action = raw
        if not all(isinstance(value, str) and value.strip() for value in (title, text)):
            raise DemoError(f"step {number} needs a title and a narration")
        if action is not None and not callable(action):
            raise DemoError(f"step {number} action must be a function or None")
        steps.append(Step(title, text, action))
    demo = Demo(names["setup"], steps)
    for key in ("voice", "lang", "speed", "viewport", "context"):
        setattr(demo, key, names.get(key.upper(), getattr(demo, key)))
    # why: H.264 with yuv420p only accepts even dimensions.
    if any(size <= 0 or size % 2 for size in demo.viewport):
        raise DemoError("VIEWPORT width and height must be positive even numbers")
    return demo


def caption_text(text: str) -> str:
    """Return what the viewer reads: ``{word|sound}`` becomes ``word``.

    Args:
        text: Narration with optional markup.

    Returns:
        The caption text.
    """
    return PRONUNCIATION_RE.sub(r"\1", text)


def spoken_text(text: str) -> str:
    """Return what the voice says: ``{word|sound}`` becomes ``sound``.

    Args:
        text: Narration with optional markup.

    Returns:
        The text to synthesize.
    """
    return PRONUNCIATION_RE.sub(r"\2", text)


def step_badge(number: int, total: int, title: str) -> str:
    """Return the overlay that names the current step.

    Args:
        number: Step position, from 1.
        total: Number of steps.
        title: Step title.

    Returns:
        Overlay HTML.
    """
    return (
        '<div style="position:fixed;left:28px;bottom:28px;padding:12px 20px;'
        "border-radius:10px;background:rgba(17,24,39,.9);color:#fff;"
        'font:600 20px system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.25)">'
        f'<span style="opacity:.65;margin-right:10px">{number}/{total}</span>'
        f"{html.escape(title)}</div>"
    )


def frame_durations(
    frames: list[tuple[str, float]], start: float, end: float
) -> list[tuple[str, float]]:
    """Turn frame timestamps into how long each frame stays on screen.

    Args:
        frames: Frame names with their epoch seconds, in order.
        start: Epoch second the video starts at.
        end: Epoch second the video ends at.

    Returns:
        Frame names with their seconds on screen.

    Raises:
        DemoError: If no frame arrives before the end.
    """
    # why: the browser only sends a frame on repaint, so the last one before
    # start is still what the viewer sees at start.
    before = [frame for frame in frames if frame[1] <= start][-1:]
    visible = before + [frame for frame in frames if start < frame[1] < end]
    if not visible:
        raise DemoError("the browser delivered no frames during the recording")
    begins = [start] + [stamp for _, stamp in visible[1:]]
    ends = [*begins[1:], end]
    return [
        (name, stop - begin)
        for (name, _), begin, stop in zip(visible, begins, ends, strict=True)
    ]


def write_wav(path: Path, data: bytes) -> None:
    """Write 16-bit mono samples to a WAV file.

    Args:
        path: File to write.
        data: Raw samples.
    """
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(data)


def build_track(clips: list[tuple[float, Path]], total: float, out: Path) -> None:
    """Write one mono track with each clip starting at its offset.

    Args:
        clips: Offsets in seconds with their WAV files.
        total: Track length in seconds.
        out: WAV file to write.
    """
    track = bytearray(round(total * SAMPLE_RATE) * 2)
    for offset, path in clips:
        with wave.open(str(path), "rb") as clip:
            data = clip.readframes(clip.getnframes())
        begin = round(offset * SAMPLE_RATE) * 2
        track[begin : begin + len(data)] = data
    write_wav(out, bytes(track))


def srt_time(seconds: float) -> str:
    """Format seconds as an SRT timestamp.

    Args:
        seconds: Time from the start of the video.

    Returns:
        The timestamp.
    """
    millis = round(seconds * 1000)
    return (
        f"{millis // 3_600_000:02}:{millis // 60_000 % 60:02}:"
        f"{millis // 1000 % 60:02},{millis % 1000:03}"
    )


def build_srt(cues: list[tuple[float, float, str]]) -> str:
    """Build captions from (offset, duration, text), one cue per sentence.

    Args:
        cues: Narration offset, duration and caption text of each step.

    Returns:
        SRT content.
    """
    blocks: list[str] = []
    for offset, duration, text in cues:
        sentences = SENTENCE_RE.split(text.strip())
        size = sum(map(len, sentences))
        for sentence in sentences:
            end = offset + duration * len(sentence) / size
            blocks.append(
                f"{len(blocks) + 1}\n{srt_time(offset)} --> {srt_time(end)}\n"
                f"{sentence}\n"
            )
            offset = end
    return "\n".join(blocks)


def _model_file(name: str) -> Path:
    path = CACHE / name
    if path.exists():
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    print(f"downloading {name} (first run only)", flush=True)
    partial = path.with_suffix(".part")
    urllib.request.urlretrieve(f"{MODEL_URL}/{name}", partial)  # noqa: S310 -- fixed https URL
    with partial.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    if digest != MODEL_FILES[name]:
        partial.unlink()
        raise DemoError(f"checksum mismatch for {name}")
    partial.replace(path)
    return path


def synthesize(demo: Demo) -> list[Path]:
    """Return one WAV per step, generating only the lines not yet cached.

    Args:
        demo: The demo to narrate.

    Returns:
        WAV files in step order.

    Raises:
        DemoError: If the model returns another sample rate.
    """
    folder = CACHE / "speech"
    folder.mkdir(parents=True, exist_ok=True)
    voice: Any = None
    clips = []
    for number, step in enumerate(demo.steps, 1):
        text = spoken_text(step.text)
        key = "|".join((demo.voice, demo.lang, str(demo.speed), text))
        path = folder / f"{hashlib.sha256(key.encode()).hexdigest()}.wav"
        clips.append(path)
        if path.exists():
            continue
        if voice is None:
            from kokoro_onnx import Kokoro  # type: ignore[import-not-found]

            voice = Kokoro(*(str(_model_file(name)) for name in MODEL_FILES))
        print(f"narrating step {number}/{len(demo.steps)}", flush=True)
        samples, rate = voice.create(
            text, voice=demo.voice, speed=demo.speed, lang=demo.lang
        )
        if rate != SAMPLE_RATE:
            raise DemoError(f"unexpected sample rate {rate}")
        partial = path.with_suffix(".part")
        pcm = (samples.clip(-1, 1) * 32767).astype("<i2")
        write_wav(partial, pcm.tobytes())
        partial.replace(path)
    return clips


def _duration(path: Path) -> float:
    with wave.open(str(path), "rb") as clip:
        return clip.getnframes() / clip.getframerate()


def _launch(playwright: Any) -> Any:  # noqa: ANN401 -- untyped import
    from playwright.sync_api import Error  # type: ignore[import-not-found]

    try:
        return playwright.chromium.launch(channel="chrome")
    except Error:
        return playwright.chromium.launch()


def _play(page: Any, demo: Demo, speech: list[float]) -> list[float]:  # noqa: ANN401 -- untyped import
    start = time.time()
    offsets = []
    for number, step in enumerate(demo.steps, 1):
        print(f"recording step {number} ({step.title})", flush=True)
        badge = step_badge(number, len(demo.steps), step.title)
        with page.screencast.show_overlay(badge):
            began = time.time()
            offsets.append(began - start)
            page.wait_for_timeout(LEAD_SECONDS * 1000)
            if step.action:
                step.action(page)
            done = time.time() + (RESULT_SECONDS if step.action else 0)
            left = max(began + speech[number - 1] + GAP_SECONDS, done) - time.time()
            page.wait_for_timeout(max(left, 0) * 1000)
    page.wait_for_timeout(TAIL_SECONDS * 1000)
    return offsets


def record(
    demo: Demo, speech: list[float], work: Path, failed_png: Path
) -> tuple[list[tuple[str, float]], list[float]]:
    """Play the steps; return timed frames and narration offsets.

    Args:
        demo: The demo to play.
        speech: Narration seconds of each step.
        work: Folder for the frame images.
        failed_png: Where to save the page when setup or a step fails.

    Returns:
        Frames with durations, and narration offsets.

    Raises:
        DemoError: If setup or a step fails.
    """
    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    frames: list[tuple[str, float]] = []

    def keep(frame: dict[str, Any]) -> None:
        name = f"{len(frames):06}.jpg"
        (work / name).write_bytes(frame["data"])
        frames.append((name, frame["timestamp"] / 1000))

    size = dict(zip(("width", "height"), demo.viewport, strict=True))
    with sync_playwright() as playwright:
        browser = _launch(playwright)
        page = browser.new_context(
            **{"viewport": size, "locale": demo.lang, **demo.context}
        ).new_page()
        page.set_default_timeout(10_000)
        try:
            demo.setup(page)
            page.screencast.start(on_frame=keep, size=size, quality=95)
            page.screencast.show_actions(duration=CUE_MS, style=CUE_STYLE)
            start = time.time()
            offsets = _play(page, demo, speech)
            end = time.time()
            page.screencast.stop()
        except Exception as error:
            page.screenshot(path=failed_png)
            raise DemoError(f"at {page.url}: {error}\nsee {failed_png}") from error
        finally:
            browser.close()
    return frame_durations(frames, start, end), offsets


def encode(
    frames: list[tuple[str, float]], track: Path, captions: Path, out: Path
) -> None:
    """Join frames, narration and captions into an MP4.

    Args:
        frames: Frame names with their seconds on screen.
        track: Narration WAV, in the same folder as the frames.
        captions: SRT file.
        out: MP4 file to write.
    """
    listing = track.with_name("frames.txt")
    total = sum(seconds for _, seconds in frames)
    lines = [f"file '{name}'\nduration {seconds:.6f}\n" for name, seconds in frames]
    # why: the concat demuxer ignores the duration of the last entry.
    lines.append(f"file '{frames[-1][0]}'\n")
    listing.write_text("ffconcat version 1.0\n" + "".join(lines), encoding="utf-8")
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(listing)]
    command += ["-i", str(track), "-i", str(captions)]
    command += ["-map", "0:v", "-map", "1:a", "-map", "2:s"]
    command += ["-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264"]
    command += ["-preset", "veryfast", "-crf", "20"]
    command += ["-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", "-c:a", "aac"]
    command += [
        "-c:s",
        "mov_text",
        "-t",
        f"{total:.3f}",
        "-movflags",
        "+faststart",
        str(out),
    ]
    subprocess.run(command, check=True)  # noqa: S603 -- fixed argv


# why: one linear pipeline; a helper would only take most of these locals as arguments.
def produce(script: Path) -> None:  # pylint: disable=too-many-locals
    """Turn a demo script into a video and captions next to it.

    Args:
        script: Demo script.

    Raises:
        DemoError: If the script or the environment has a problem.
    """
    if not script.is_file():
        raise DemoError(f"no such demo script: {script}")
    if not shutil.which("ffmpeg"):
        raise DemoError("ffmpeg is not installed")
    demo = load_demo(script)
    clips = synthesize(demo)
    speech = [_duration(clip) for clip in clips]
    failed_png = script.with_name("failed.png")
    with tempfile.TemporaryDirectory(prefix="narrated-demo-") as folder:
        work = Path(folder)
        frames, offsets = record(demo, speech, work, failed_png)
        total = sum(seconds for _, seconds in frames)
        track, captions, video = (
            work / name for name in ("track.wav", "captions.srt", "video.mp4")
        )
        build_track(list(zip(offsets, clips, strict=True)), total, track)
        texts = [caption_text(step.text) for step in demo.steps]
        cues = list(zip(offsets, speech, texts, strict=True))
        captions.write_text(build_srt(cues), encoding="utf-8")
        encode(frames, track, captions, video)
        for result in (video, captions):
            shutil.move(result, script.with_name(result.name))
    failed_png.unlink(missing_ok=True)
    print(f"{script.with_name('video.mp4')} ({total:.1f}s)")
    for offset, step in zip(offsets, demo.steps, strict=True):
        print(f"  {offset:6.1f}s  {step.title}")


def main() -> int:
    """Record the demo script given on the command line.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path, help="path to demo.py")
    try:
        produce(parser.parse_args().script.resolve())
    except (DemoError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

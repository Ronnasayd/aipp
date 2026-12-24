"""Unit tests for narrated_demo.py (pure parts: no browser, no voice model)."""

from pathlib import Path
import wave

import narrated_demo as nd
import pytest


def _script(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "demo.py"
    path.write_text(body, encoding="utf-8")
    return path


def _wav(path: Path, seconds: float) -> Path:
    nd.write_wav(path, b"\x01\x00" * round(seconds * nd.SAMPLE_RATE))
    return path


def test_load_demo_reads_steps_and_defaults(tmp_path):
    demo = nd.load_demo(
        _script(
            tmp_path,
            "def setup(page): pass\nSTEPS = [('Open', 'Hello.', None)]\n",
        )
    )
    assert [(s.title, s.text, s.action) for s in demo.steps] == [
        ("Open", "Hello.", None)
    ]
    assert (demo.voice, demo.lang, demo.viewport) == ("pf_dora", "pt-br", (1600, 900))


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("STEPS = [('a', 'b', None)]", "setup"),
        ("def setup(page): pass", "STEPS"),
        ("def setup(page): pass\nSTEPS = []", "STEPS"),
        ("def setup(page): pass\nSTEPS = [('a', 'b')]", "step 1"),
        ("def setup(page): pass\nSTEPS = [('a', '  ', None)]", "step 1"),
        ("def setup(page): pass\nSTEPS = [('a', 'b', 'click')]", "step 1"),
        (
            "def setup(page): pass\nVIEWPORT = (1601, 900)\nSTEPS = [('a', 'b', None)]",
            "VIEWPORT",
        ),
        (
            "def setup(page): pass\nVIEWPORT = (0, 900)\nSTEPS = [('a', 'b', None)]",
            "VIEWPORT",
        ),
    ],
)
def test_load_demo_rejects_invalid_scripts(tmp_path, body, message):
    with pytest.raises(nd.DemoError, match=message):
        nd.load_demo(_script(tmp_path, body))


def test_pronunciation_markup_splits_caption_from_speech():
    text = "Abra o {checkout|tchecáut} agora."
    assert nd.caption_text(text) == "Abra o checkout agora."
    assert nd.spoken_text(text) == "Abra o tchecáut agora."


def test_frame_durations_cover_the_whole_recording():
    # why: a is replaced before the start and e arrives after the end.
    frames = [("a", 9.0), ("b", 9.5), ("c", 11.0), ("d", 11.5), ("e", 13.5)]
    assert nd.frame_durations(frames, start=10.0, end=13.0) == [
        ("b", 1.0),
        ("c", 0.5),
        ("d", 1.5),
    ]


def test_frame_durations_holds_first_frame_from_start_when_it_arrives_late():
    assert nd.frame_durations([("a", 10.4)], start=10.0, end=12.0) == [("a", 2.0)]


@pytest.mark.parametrize("frames", [[], [("late", 13.0)], [("late", 14.0)]])
def test_frame_durations_without_visible_frames_fails(frames):
    with pytest.raises(nd.DemoError, match="no frames"):
        nd.frame_durations(frames, start=10.0, end=13.0)


def test_build_track_places_clips_at_their_offsets(tmp_path):
    clips = [
        (0.5, _wav(tmp_path / "a.wav", 1.0)),
        (2.0, _wav(tmp_path / "b.wav", 0.5)),
    ]
    out = tmp_path / "track.wav"
    nd.build_track(clips, 3.0, out)
    with wave.open(str(out), "rb") as track:
        rate = track.getframerate()
        data = track.readframes(track.getnframes())
    assert len(data) == 3 * rate * 2

    silent, voiced = b"\x00\x00", b"\x01\x00"
    assert [
        data[round(s * rate) * 2 :][:2] for s in (0.4, 0.6, 1.4, 1.6, 2.1, 2.6)
    ] == [
        silent,
        voiced,
        voiced,
        silent,
        voiced,
        silent,
    ]


def test_build_srt_splits_sentences_proportionally():
    srt = nd.build_srt([(1.0, 4.0, "Aaaa. Bbbb.")])
    assert srt == (
        "1\n00:00:01,000 --> 00:00:03,000\nAaaa.\n\n"
        "2\n00:00:03,000 --> 00:00:05,000\nBbbb.\n"
    )


def test_srt_time_carries_over_minutes_and_hours():
    assert nd.srt_time(3661.9996) == "01:01:02,000"


def test_step_badge_escapes_html():
    assert "<b>" not in nd.step_badge(1, 2, "<b>x</b>")

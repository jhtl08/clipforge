from __future__ import annotations

from autoclipping.render.captions import ass_color, build_ass, chunks, stamp, words_for_clip


def words():
    return [
        {"word": "This", "start": 0.0, "end": 0.25},
        {"word": "is", "start": 0.25, "end": 0.4},
        {"word": "a", "start": 0.4, "end": 0.5},
        {"word": "test", "start": 0.5, "end": 0.8},
        {"word": "of", "start": 0.8, "end": 0.9},
        {"word": "the", "start": 0.9, "end": 1.0},
        {"word": "caption", "start": 1.0, "end": 1.4},
    ]


def test_stamp_and_color() -> None:
    assert stamp(0) == "0:00:00.00"
    assert stamp(61.23) == "0:01:01.23"
    assert ass_color("#ffffff") == "&H00FFFFFF"
    assert ass_color("#ff0000") == "&H000000FF"


def test_chunks_respects_max_words() -> None:
    groups = chunks(words(), max_words=3, max_chars=100)
    assert groups
    assert all(len(group) <= 3 for group in groups)
    assert " ".join(w["word"] for group in groups for w in group) == "This is a test of the caption"


def test_build_ass_contains_style_and_events() -> None:
    ass = build_ass(words(), width=1080, height=1920, style="highlight", font="Anton")
    assert "PlayResX: 1080" in ass
    assert "Style: Word,Anton" in ass
    assert "Dialogue:" in ass
    assert "\\1c" in ass
    assert ass.endswith("\n")


def test_words_for_clip_shifts_and_clips() -> None:
    shifted = words_for_clip(words(), 0.5, 1.2)
    assert shifted
    assert shifted[0]["word"] == "test"
    assert shifted[0]["start"] == 0.0
    assert shifted[-1]["end"] <= 0.7 + 1e-6

from __future__ import annotations

from pathlib import Path

from autoclipping.config import AppConfig
from autoclipping.studio import Studio, find_video


def test_find_video_auto_detects_single(tmp_path: Path, monkeypatch) -> None:
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    assert find_video(None) == video


def test_hook_suggestions_use_raw_hook(tmp_path: Path) -> None:
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"x")
    studio = Studio(video, tmp_path / "talk_autoclipping", None, AppConfig())
    suggestions = studio.hook_suggestions({"id": "c001", "hook": "What does that mean"})
    assert suggestions == ["What does that mean"]
    assert studio.hook_suggestions({"id": "c001"}) == []


def test_studio_analyze_uses_jev_candidates(tmp_path: Path, monkeypatch) -> None:
    from autoclipping.analyze.candidates import Candidate

    video = tmp_path / "talk.mp4"
    video.write_bytes(b"x")
    studio = Studio(video, tmp_path / "talk_autoclipping", None, AppConfig())
    (studio.workspace / "transcript.json").write_text('{"words": [], "duration": 60}', encoding="utf-8")
    candidate = Candidate(
        id="c001",
        start=0,
        end=60,
        text="A complete thought.",
        first_sentence="A complete thought.",
        last_sentence="A complete thought.",
        scores={"hook": 0.8, "total": 0.8},
        hook="A complete",
        moment="cool",
        keep=0.8,
    )
    seen: dict[str, str] = {}

    def fake_generate(transcript, config, focus=""):
        seen["focus"] = focus
        return [candidate]

    monkeypatch.setattr("autoclipping.studio.generate_candidates", fake_generate)
    studio.analyze("hot takes, personal story")
    assert seen["focus"] == "hot takes, personal story"
    assert (studio.workspace / "candidates.json").exists()
    assert (studio.workspace / "candidates.md").exists()
    assert "Focus: hot takes, personal story" in (studio.workspace / "candidates.md").read_text(encoding="utf-8")


def test_review_keeps_selections_after_quit(tmp_path: Path, monkeypatch) -> None:
    import json

    video = tmp_path / "talk.mp4"
    video.write_bytes(b"x")
    studio = Studio(video, tmp_path / "talk_autoclipping", None, AppConfig())
    candidates = []
    for index, clip_id in enumerate(("c001", "c002", "c003"), start=1):
        candidates.append(
            {
                "id": clip_id,
                "start": index * 60.0,
                "end": index * 60.0 + 60.0,
                "duration": 60.0,
                "scores": {"total": 0.7},
                "moment": "cool",
                "keep": 0.7,
                "hook": f"Hook {clip_id}",
                "first_sentence": f"First {clip_id}.",
                "text": f"Text {clip_id}.",
                "why": [],
            }
        )
    (studio.workspace / "candidates.json").write_text(
        json.dumps({"candidates": candidates}), encoding="utf-8"
    )

    def fake_show(candidate):
        if candidate["id"] in {"c001", "c002"}:
            studio._select(candidate)
            return True
        return False  # quit on the third candidate

    monkeypatch.setattr(studio, "_show_candidate", fake_show)
    studio.review()
    assert studio.job.data["selected"] == ["c001", "c002"]
    assert "selected clips: 2" in studio.status_text()


def test_open_job_recovers_selections_from_decisions(tmp_path: Path) -> None:
    import json

    video = tmp_path / "talk.mp4"
    video.write_bytes(b"x")
    workspace = tmp_path / "talk_autoclipping"
    workspace.mkdir()
    (workspace / "project.json").write_text(
        json.dumps(
            {
                "id": "talk",
                "selected": [],
                "decisions": [
                    {"clip_id": "c001", "decision": "selected"},
                    {"clip_id": "c002", "decision": "rejected"},
                    {"clip_id": "c003", "decision": "selected"},
                ],
            }
        ),
        encoding="utf-8",
    )
    studio = Studio(video, workspace, None, AppConfig())
    assert studio.job.data["selected"] == ["c001", "c003"]

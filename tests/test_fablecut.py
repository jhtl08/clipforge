from __future__ import annotations

import json
from pathlib import Path

from autoclipping import fablecut
from autoclipping.config import AppConfig
from autoclipping.jobs import Job


def _job(tmp_path: Path, source: Path | None = None) -> Job:
    source = source or tmp_path / "source.mp4"
    if not source.exists():
        source.write_bytes(b"fake")
    return Job(
        id="job-test",
        path=tmp_path / "job",
        data={
            "id": "job-test",
            "source": {
                "path": str(source),
                "duration": 120.0,
                "width": 1280,
                "height": 720,
                "fps": 30,
                "audio_channels": 2,
                "audio_sample_rate": "48000",
                "size": 1000,
                "video_codec": "h264",
                "audio_codec": "aac",
            },
            "artifacts": {},
            "stages": {},
        },
    )


def _candidate(clip_id: str, start: float = 10.0, duration: float = 20.0) -> dict:
    return {
        "id": clip_id,
        "start": start,
        "end": start + duration,
        "duration": duration,
        "hook": "A strong hook",
        "first_sentence": "A strong hook.",
        "scores": {"total": 0.7},
    }


def test_project_has_sequences_and_audio_stems(tmp_path: Path) -> None:
    job = _job(tmp_path)
    config = AppConfig()
    config.fablecut.project_name = "demo"
    selection = {"clips": [{"id": "c001", "hook_text": "The hook"}, {"id": "c004"}]}
    candidates = {"c001": _candidate("c001", 10), "c004": _candidate("c004", 50, 25)}
    project, blueprints, sequences = fablecut.build_project_data(
        job, selection, candidates, config, "job-test_source.mp4"
    )
    assert project["name"] == "demo"
    assert project["width"] == 1080 and project["height"] == 1920
    assert project["media"][0]["src"] == "/media/job-test_source.mp4"
    assert project["sequence"] == "c001"
    assert sequences == ["c001", "c004"]
    assert len(project["sequences"]) == 2
    active = project["sequences"][0]
    assert active["id"] == "c001" and "clips" not in active
    parked = project["sequences"][1]
    assert parked["id"] == "c004" and len(parked["clips"]) == 7  # 3 AV clips + hook
    assert {c["kind"] for c in project["clips"]} == {"video", "audio", "text"}
    audio = [c for c in project["clips"] if c["kind"] == "audio"]
    assert len(audio) == 3 and all(c["track"] == "A1" for c in audio)
    assert all("audioChannel" not in c["props"] for c in audio)
    video = next(c for c in project["clips"] if c["id"] == "c001_v")
    assert video["in"] == 10 and video["duration"] == 20
    assert video["start"] == 10
    assert video["props"]["volume"] == 0
    assert video["props"]["main"] is True
    pre = next(c for c in project["clips"] if c["id"] == "c001_pre_v")
    assert pre["in"] == 0 and pre["duration"] == 10
    post = next(c for c in project["clips"] if c["id"] == "c001_post_v")
    assert post["in"] == 30 and post["duration"] == 20 and post["start"] == 30
    hook = next(c for c in project["clips"] if c["kind"] == "text")
    assert hook["props"]["text"] == "The hook"
    assert hook["props"]["textAnim"] == "word-pop"
    assert hook["props"]["boxW"] == 972
    assert hook["props"]["boxH"] == 230
    assert hook["props"]["boxFit"] is True
    assert hook["start"] == 10
    assert len(blueprints) == 2


def test_manual_crop_and_hook_override(tmp_path: Path) -> None:
    job = _job(tmp_path)
    config = AppConfig()
    selection = {
        "clips": [
            {
                "id": "c001",
                "hook": {"text": "Overridden", "fontSize": 60, "animation": "pop"},
                "crop": {"mode": "manual", "x": 12, "y": -4, "scale": 1.2, "cropL": 2},
            }
        ]
    }
    candidates = {"c001": _candidate("c001")}
    project, blueprints, _ = fablecut.build_project_data(job, selection, candidates, config, "source.mp4")
    video = next(c for c in project["clips"] if c["kind"] == "video")
    hook = next(c for c in project["clips"] if c["kind"] == "text")
    assert video["props"]["x"] == 12
    assert video["props"]["scale"] == 1.2
    assert video["props"]["cropL"] == 2
    assert hook["props"]["text"] == "Overridden"
    assert hook["props"]["fontSize"] == 60
    assert hook["props"]["textAnim"] == "pop"
    assert blueprints[0]["skip_reframe"] is True


def test_prepare_copies_media_and_writes_project(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source-bytes")
    job = _job(tmp_path, source)
    job.path.mkdir(parents=True)
    (job.path / "selection.json").write_text(
        json.dumps({"clips": [{"id": "c001", "hook_text": "Hook"}]}), encoding="utf-8"
    )
    (job.path / "candidates.json").write_text(
        json.dumps({"candidates": [_candidate("c001")]}), encoding="utf-8"
    )
    config = AppConfig()
    config.fablecut.data_dir = str(tmp_path / "fablecut-data")
    prepared = fablecut.prepare(job, config)
    assert prepared.project_path.exists()
    assert prepared.media_path.exists()
    assert prepared.media_path.read_bytes() == b"source-bytes"
    assert (prepared.data_dir / "blueprints" / "c001.json").exists()


def test_find_export_by_clip_id(tmp_path: Path) -> None:
    exports = tmp_path / "exports"
    exports.mkdir()
    (exports / "job_c001_tiktok.mp4").write_bytes(b"x")
    (exports / "job_c004_tiktok.mp4").write_bytes(b"y")
    assert fablecut._find_export(exports, "c001").name == "job_c001_tiktok.mp4"
    assert fablecut._find_export(exports, "c999") is None


def test_padding_clips_surround_main(tmp_path: Path) -> None:
    job = _job(tmp_path)
    config = AppConfig()
    selection = {"clips": [{"id": "c001", "hook_text": "Meta's fine"}]}
    candidates = {"c001": _candidate("c001", 10, 20)}
    project, blueprints, _ = fablecut.build_project_data(job, selection, candidates, config, "source.mp4")
    videos = [c for c in project["clips"] if c["kind"] == "video"]
    assert [c["id"] for c in videos] == ["c001_pre_v", "c001_v", "c001_post_v"]
    assert videos[0]["duration"] == 10
    assert videos[1]["start"] == 10
    assert videos[1]["duration"] == 20
    assert videos[2]["start"] == 30
    assert videos[2]["duration"] == 20
    assert blueprints[0]["pad_before"] == 10
    assert blueprints[0]["pad_after"] == 20
    assert blueprints[0]["content_start"] == 10
    assert "context_mode" not in blueprints[0]


def test_captions_and_persistent_hook(tmp_path: Path) -> None:
    job = _job(tmp_path)
    config = AppConfig()
    selection = {
        "clips": [
            {
                "id": "c001",
                "hook": {"text": "Meta's fine", "persist": True},
            }
        ]
    }
    candidates = {"c001": _candidate("c001", 10, 8)}
    words = [
        {"word": "Before.", "start": 5.0, "end": 5.6},
        {"word": "Meta", "start": 10.0, "end": 10.3},
        {"word": "paid", "start": 10.3, "end": 10.6},
        {"word": "the", "start": 10.6, "end": 10.8},
        {"word": "fine.", "start": 10.8, "end": 12.0},
        {"word": "After.", "start": 25.0, "end": 25.6},
    ]
    project, blueprints, _ = fablecut.build_project_data(
        job, selection, candidates, config, "source.mp4", words=words
    )
    hook = next(c for c in project["clips"] if c["id"] == "c001_hook")
    assert hook["track"] == "V3"
    assert hook["duration"] == 8.0
    assert hook["start"] == 10.0
    captions = [c for c in project["clips"] if c.get("props", {}).get("caption")]
    assert captions
    assert captions[0]["props"]["fontSize"] == 50
    assert captions[0]["props"]["boxW"] == 864
    assert captions[0]["start"] < 10
    assert any(c["start"] >= 18 for c in captions)
    assert all(c["props"]["wordTimes"] for c in captions)
    assert blueprints[0]["hook_persist"] is True
    assert blueprints[0]["captions"] == len(captions)

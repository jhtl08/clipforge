from __future__ import annotations

import json
from pathlib import Path

from autoclipping.config import AppConfig
from autoclipping.ffmpeg import binary, run
from autoclipping.jobs import Job


def test_render_selected_end_to_end(tmp_path: Path, monkeypatch) -> None:
    from autoclipping import jobs as jobs_module
    from autoclipping.render.compose import render_selected

    source = tmp_path / "source.mp4"
    run(
        [
            binary("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=30:duration=12",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=12",
            "-shortest",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(source),
        ]
    )

    job_path = tmp_path / "job"
    (job_path / "logs").mkdir(parents=True)
    (job_path / "work").mkdir()
    output_root = tmp_path / "output"
    monkeypatch.setattr(jobs_module, "OUTPUT_DIR", output_root)
    job = Job(
        id="test-job",
        path=job_path,
        data={
            "id": "test-job",
            "source": {
                "path": str(source),
                "width": 1280,
                "height": 720,
                "rotation": 0,
                "duration": 12.0,
                "fps": 30,
            },
            "artifacts": {"transcript": "transcript.json"},
            "stages": {},
        },
    )
    job.save()

    words = []
    for index in range(16):
        words.append(
            {
                "word": f"word{index}",
                "start": index * 0.5,
                "end": index * 0.5 + 0.35,
                "prob": 0.9,
            }
        )
    (job_path / "transcript.json").write_text(
        json.dumps({"words": words, "segments": [], "language": "en"}), encoding="utf-8"
    )
    candidate = {
        "id": "c001",
        "start": 0.0,
        "end": 8.0,
        "duration": 8.0,
        "text": " ".join(w["word"] for w in words),
        "first_sentence": "word0 word1 word2",
        "last_sentence": "word15",
        "scores": {"hook": 0.7, "emotion": 0.5, "stakes": 0.5, "clarity": 0.7, "energy": 0.5, "moment": 1.0, "keep": 0.7, "total": 0.62},
        "moment": "cool",
        "keep": 0.7,
        "why": ["test"],
        "hook": "A test hook",
    }
    (job_path / "candidates.json").write_text(
        json.dumps({"job_id": job.id, "candidates": [candidate]}), encoding="utf-8"
    )
    selection = {
        "job_id": job.id,
        "selected_by": "user",
        "clips": [{"id": "c001", "hook_text": "A test hook", "rationale": "integration"}],
    }
    selection_path = job_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")

    config = AppConfig()
    config.analyze.min_duration = 5
    config.analyze.max_duration = 12
    outputs = render_selected(job, config, selection_path)
    assert len(outputs) == 1
    clip = outputs[0]
    assert clip.exists()

    from autoclipping.ffmpeg import display_size, probe

    info = probe(clip)
    width, height, _ = display_size(info)
    assert (width, height) == (1080, 1920)
    assert clip.stat().st_size > 1000

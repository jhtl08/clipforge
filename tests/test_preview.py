from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from autoclipping.preview import write_gallery


def test_gallery_contains_every_preview(tmp_path: Path) -> None:
    job = SimpleNamespace(id="job-test", data={"source": {"path": "/data/sample.mp4"}}, path=tmp_path)
    previews = tmp_path / "previews"
    previews.mkdir()
    (previews / "c001.mp4").write_bytes(b"fake")
    candidates = [
        SimpleNamespace(
            id="c001",
            start=1.0,
            end=9.0,
            duration=8.0,
            total=0.8,
            first_sentence="A first line",
            hook="A hook",
        ),
        SimpleNamespace(
            id="c002",
            start=20.0,
            end=28.0,
            duration=8.0,
            total=0.5,
            first_sentence="Another line",
            hook="Another hook",
        ),
    ]
    page = write_gallery(job, candidates, previews)
    text = page.read_text(encoding="utf-8")
    assert "c001" in text and "c002" in text
    assert "c001.mp4" in text
    assert "preview not rendered" in text

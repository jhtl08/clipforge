from __future__ import annotations

from pathlib import Path

from autoclipping import qc
from autoclipping.config import AppConfig


def test_qc_clip_pass(tmp_path: Path, monkeypatch) -> None:
    clip = tmp_path / "c001.mp4"
    clip.write_bytes(b"fake")
    (tmp_path / "c001.ass").write_text("x" * 200, encoding="utf-8")
    (tmp_path / "c001_hook.png").write_bytes(b"x" * 200)
    info = {
        "format": {"format_name": "mov,mp4", "duration": "8.0"},
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "avg_frame_rate": "30/1"},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
    }
    monkeypatch.setattr(qc, "probe", lambda _: info)
    monkeypatch.setattr(qc, "_loudness", lambda _: -14.0)
    monkeypatch.setattr(qc, "_black_frames", lambda _: 0)
    monkeypatch.setattr(qc, "_silences", lambda _: 0)

    def contact(_clip, target):
        target.write_bytes(b"jpg")
        return True

    monkeypatch.setattr(qc, "_contact_sheet", contact)
    config = AppConfig()
    config.analyze.min_duration = 5
    config.analyze.max_duration = 12
    result = qc.qc_clip(None, clip, config, None)
    assert result["status"] == "pass"
    assert result["checks"]["resolution"]["ok"]
    assert result["checks"]["captions"]["ok"]

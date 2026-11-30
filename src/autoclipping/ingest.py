"""Ingest a local source video into a AutoClipping Tool job."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from .config import DATA_DIR, JOBS_DIR, ensure_dirs
from .ffmpeg import (
    audio_stream,
    display_size,
    duration,
    extract_audio,
    fps,
    poster,
    probe,
    video_stream,
)
from .jobs import Job, new_job


def resolve_source(raw: str | Path) -> Path:
    ensure_dirs()
    value = Path(raw).expanduser()
    path = value if value.is_absolute() else DATA_DIR / value
    path = path.resolve()
    data_root = DATA_DIR.resolve()
    if path != data_root and data_root not in path.parents:
        raise ValueError(
            f"source must live under {data_root} (v1 accepts local files only): {path}"
        )
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"source not found: {path}")
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ingest(source: str | Path, campaign_path: str | Path | None = None, hash_source: bool = False) -> Job:
    path = resolve_source(source)
    info = probe(path)
    video = video_stream(info)
    audio = audio_stream(info)
    if not video:
        raise ValueError(f"no video stream in {path}")
    if not audio:
        raise ValueError(f"no audio stream in {path} (speech is required for v1)")

    duration_s = duration(info)
    if duration_s < 5:
        raise ValueError(f"source is too short ({duration_s:.1f}s); need at least 5s")

    free = shutil.disk_usage(JOBS_DIR).free
    if free < 2 * path.stat().st_size:
        raise RuntimeError(f"not enough free disk for job intermediates: {free / 1e9:.1f} GB free")

    job = new_job(path, str(campaign_path) if campaign_path else None)
    width, height, rotation = display_size(info)
    job.data["source"].update(
        {
            "path": str(path),
            "size": path.stat().st_size,
            "duration": duration_s,
            "width": width,
            "height": height,
            "rotation": rotation,
            "fps": fps(info),
            "video_codec": video.get("codec_name"),
            "audio_codec": audio.get("codec_name"),
            "audio_channels": audio.get("channels"),
            "audio_sample_rate": audio.get("sample_rate"),
            "format": info.get("format", {}).get("format_name"),
        }
    )
    if hash_source:
        job.data["source"]["sha256"] = sha256(path)
    job.save()

    audio_out = job.path / "audio.wav"
    poster_out = job.path / "poster.jpg"
    extract_audio(path, audio_out, log_path=job.logs_dir / "ingest.log")
    poster(path, poster_out, at=max(0.0, duration_s * 0.1))

    job.data["artifacts"].update({"audio": "audio.wav", "poster": "poster.jpg"})
    job.stage("ingest", "done", duration=round(duration_s, 3), width=width, height=height)
    return job

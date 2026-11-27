"""Thin ffmpeg/ffprobe wrappers."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any


class FFmpegError(RuntimeError):
    pass


def binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise FFmpegError(f"{name} not found on PATH")
    return path


def run(
    cmd: Sequence[str],
    *,
    log_path: Path | None = None,
    cwd: Path | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as log:
            log.write("$ " + " ".join(str(c) for c in cmd) + "\n")
            log.flush()
            proc = subprocess.run(
                [str(c) for c in cmd],
                cwd=str(cwd) if cwd else None,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            log.write(proc.stdout or "")
            log.write("\n")
    else:
        proc = subprocess.run(
            [str(c) for c in cmd],
            cwd=str(cwd) if cwd else None,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    if check and proc.returncode != 0:
        tail = "\n".join((proc.stdout or "").splitlines()[-20:])
        raise FFmpegError(f"command failed ({proc.returncode}): {' '.join(cmd[:4])}...\n{tail}")
    return proc


def probe(path: Path) -> dict[str, Any]:
    proc = run(
        [
            binary("ffprobe"),
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-print_format",
            "json",
            str(path),
        ]
    )
    return json.loads(proc.stdout or "{}")


def _rotation(stream: dict[str, Any]) -> int:
    for side in stream.get("side_data_list", []) or []:
        if "rotation" in side:
            try:
                return int(side["rotation"])
            except (TypeError, ValueError):
                pass
    try:
        return int(stream.get("tags", {}).get("rotate", 0))
    except (TypeError, ValueError):
        return 0


def video_stream(info: dict[str, Any]) -> dict[str, Any] | None:
    for stream in info.get("streams", []):
        if stream.get("codec_type") == "video":
            return stream
    return None


def audio_stream(info: dict[str, Any]) -> dict[str, Any] | None:
    for stream in info.get("streams", []):
        if stream.get("codec_type") == "audio":
            return stream
    return None


def display_size(info: dict[str, Any]) -> tuple[int, int, int]:
    stream = video_stream(info)
    if not stream:
        return 0, 0, 0
    width = int(stream.get("width") or 0)
    height = int(stream.get("height") or 0)
    rotation = _rotation(stream)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return width, height, rotation


def duration(info: dict[str, Any]) -> float:
    fmt = info.get("format", {})
    try:
        return float(fmt.get("duration") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def fps(info: dict[str, Any]) -> float:
    stream = video_stream(info)
    if not stream:
        return 0.0
    raw = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1"
    try:
        num, den = raw.split("/")
        return float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def extract_audio(source: Path, output: Path, log_path: Path | None = None) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            binary("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(output),
        ],
        log_path=log_path,
    )


def poster(source: Path, output: Path, at: float = 0.0) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            binary("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-ss",
            f"{max(0.0, at):.3f}",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(output),
        ]
    )

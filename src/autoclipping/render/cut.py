"""Cut and reframe a clip from the source."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import ffmpeg
from ..config import AppConfig
from .reframe import build_filter


def cut_clip(
    source: Path,
    output: Path,
    start: float,
    end: float,
    crop: dict[str, Any],
    config: AppConfig,
    *,
    preview: bool = False,
) -> Path:
    duration = max(0.2, end - start)
    render = config.render
    if preview:
        width, height = 360, render.preview_height
        crf, preset = render.preview_crf, "veryfast"
    else:
        width, height = render.width, render.height
        crf, preset = render.crf, render.preset

    preview_config = config.model_copy(
        update={
            "render": render.model_copy(
                update={"width": width, "height": height, "crf": crf, "preset": preset}
            )
        }
    )
    vf = build_filter(crop, preview_config)
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg.binary("ffmpeg"),
        "-y",
        "-v",
        "error",
        "-ss",
        f"{max(0.0, start):.3f}",
        "-i",
        str(source),
        "-t",
        f"{duration:.3f}",
        "-vf",
        vf,
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k" if preview else render.audio_bitrate,
        "-movflags",
        "+faststart",
        str(output),
    ]
    ffmpeg.run(cmd)
    return output

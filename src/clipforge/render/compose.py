"""Render selected candidates into final vertical clips."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import ffmpeg
from ..config import AppConfig
from ..jobs import Job, write_json
from .captions import words_for_clip, write_ass
from .cut import cut_clip
from .hook import make_hook
from .reframe import crop_for_clip


def _escape_filter_path(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def render_one(
    job: Job,
    candidate: dict[str, Any],
    entry: dict[str, Any],
    config: AppConfig,
    *,
    force: bool = False,
) -> Path:
    clip_id = candidate["id"]
    start = float(candidate["start"])
    end = float(candidate["end"])
    duration = end - start
    source = Path(job.data["source"]["path"])

    clip_dir = job.output_dir / "clips" / clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    final = clip_dir / f"{clip_id}.mp4"
    if final.exists() and not force:
        return final

    crop = crop_for_clip(
        source,
        job.data.get("source", {}),
        start,
        end,
        config,
        crop_x=entry.get("crop_x"),
    )
    base = job.work_dir / f"{clip_id}_base.mp4"
    cut_clip(source, base, start, end, crop, config)

    transcript = json.loads((job.path / job.data["artifacts"]["transcript"]).read_text(encoding="utf-8"))
    words = words_for_clip(transcript.get("words", []), start, end)
    if not words:
        raise RuntimeError(f"no caption words for {clip_id}")

    ass = clip_dir / f"{clip_id}.ass"
    write_ass(
        words,
        ass,
        config.caption,
        width=config.render.width,
        height=config.render.height,
        style=entry.get("caption_style"),
        position=entry.get("caption_position"),
        font_size=entry.get("font_size"),
    )

    hook_text = str(entry.get("hook_text") or candidate.get("hook") or candidate.get("first_sentence") or "")
    hook_png = clip_dir / f"{clip_id}_hook.png"
    make_hook(
        hook_text,
        hook_png,
        width=config.render.width,
        height=config.render.height,
        font_size=entry.get("hook_font_size") or 84,
    )

    ass_filter = _escape_filter_path(ass)
    # Use the mounted asset font directory, not the Python module path.
    from ..config import ASSETS_DIR

    fonts_dir = _escape_filter_path(ASSETS_DIR / "fonts")
    hook_cfg = entry.get("hook") if isinstance(entry.get("hook"), dict) else {}
    hook_persist = bool(hook_cfg.get("persist", entry.get("hook_persist", False)))
    hook_duration = duration if hook_persist else min(float(config.render.hook_duration), duration)
    fade = float(config.render.hook_fade)
    audio_filter = (
        f"[0:a]loudnorm=I={config.render.loudness_i}:TP={config.render.loudness_tp}:"
        f"LRA={config.render.loudness_lra}[a]"
    )
    if hook_duration > 0:
        fade_out = "" if hook_persist else f",fade=t=out:st={max(0.0, hook_duration - fade):.2f}:d={fade}:alpha=1"
        filter_complex = (
            f"[0:v]ass={ass_filter}:fontsdir={fonts_dir}[v0];"
            f"[1:v]format=rgba,fade=t=in:st=0:d={fade}:alpha=1{fade_out}[hook];"
            f"[v0][hook]overlay=0:0:enable='between(t,0,{hook_duration:.2f})'[v];"
            f"{audio_filter}"
        )
    else:
        filter_complex = f"[0:v]ass={ass_filter}:fontsdir={fonts_dir}[v];{audio_filter}"

    cmd = [
        ffmpeg.binary("ffmpeg"),
        "-y",
        "-v",
        "error",
        "-i",
        str(base),
        "-loop",
        "1",
        "-i",
        str(hook_png),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        config.render.preset,
        "-crf",
        str(config.render.crf),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        config.render.audio_bitrate,
        "-movflags",
        "+faststart",
        str(final),
    ]
    ffmpeg.run(cmd)

    thumb = clip_dir / f"{clip_id}_thumb.jpg"
    ffmpeg.run(
        [
            ffmpeg.binary("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-ss",
            f"{min(1.0, max(0.0, duration / 2)):.3f}",
            "-i",
            str(final),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(thumb),
        ]
    )

    metadata = {
        "id": clip_id,
        "start": start,
        "source_start": float(candidate["start"]),
        "end": end,
        "duration": round(duration, 3),
        "crop": crop,
        "hook_text": hook_text,
        "caption_style": entry.get("caption_style") or config.caption.style,
        "candidate": candidate,
        "selection": entry,
        "settings": {
            "width": config.render.width,
            "height": config.render.height,
            "fps": config.render.fps,
            "crf": config.render.crf,
            "loudness_i": config.render.loudness_i,
        },
        "files": {
            "video": str(final.relative_to(job.output_dir)),
            "ass": str(ass.relative_to(job.output_dir)),
            "hook": str(hook_png.relative_to(job.output_dir)),
            "thumb": str(thumb.relative_to(job.output_dir)),
        },
    }
    write_json(clip_dir / f"{clip_id}.json", metadata)
    return final


def load_selection(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"selection missing: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if "clips" not in data or not isinstance(data["clips"], list):
        raise ValueError("selection.json must contain a clips list")
    ids = [str(item.get("id", "")) for item in data["clips"]]
    if any(not value for value in ids):
        raise ValueError("every selection entry needs an id")
    if len(ids) != len(set(ids)):
        raise ValueError("selection contains duplicate ids")
    return data


def render_selected(job: Job, config: AppConfig, selection_path: Path, *, force: bool = False) -> list[Path]:
    selection = load_selection(selection_path)
    candidates_payload = json.loads((job.path / "candidates.json").read_text(encoding="utf-8"))
    candidates = {c["id"]: c for c in candidates_payload.get("candidates", [])}
    outputs: list[Path] = []
    for entry in selection["clips"]:
        clip_id = str(entry["id"])
        candidate = candidates.get(clip_id)
        if candidate is None:
            raise ValueError(f"selected id not in candidates: {clip_id}")
        duration = float(candidate["end"]) - float(candidate["start"])
        if not config.analyze.min_duration - 0.01 <= duration <= config.analyze.max_duration + 0.01:
            raise ValueError(f"{clip_id} duration {duration:.1f}s is outside configured range")
        print(f"  rendering {clip_id} ({duration:.1f}s)...", flush=True)
        outputs.append(render_one(job, candidate, entry, config, force=force))
    job.data["artifacts"]["selection"] = str(selection_path.relative_to(job.path)) if selection_path.is_relative_to(job.path) else str(selection_path)
    job.stage("render", "done", clips=len(outputs), selected_by=selection.get("selected_by"))
    return outputs

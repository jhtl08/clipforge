"""Build FableCut projects from AutoClipping Tool selections and collect exports.

This is the v0 bridge: deterministic project generation plus a QC/collect path.
It does not drive the FableCut UI; the user (or Pi via MCP) edits the timeline
after `prepare`, then `collect` brings exports back into AutoClipping Tool.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .brief import Campaign
from .config import AppConfig, fablecut_data_dir
from .jobs import Job, write_json


@dataclass
class Prepared:
    data_dir: Path
    project_path: Path
    media_path: Path
    sequences: list[str]
    blueprints: list[Path]


def _safe_name(name: str) -> str:
    value = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in name)
    return value.strip(".-") or "source.mp4"


def _media_id() -> str:
    return "m_source"


def _media_name(job: Job, source: Path) -> str:
    return _safe_name(f"{job.id}_{source.name}")


def _load_selection(job: Job) -> dict[str, Any]:
    path = job.path / "selection.json"
    if not path.exists():
        raise FileNotFoundError("selection.json missing; choose clip IDs with `autoclipping select` first")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_candidates(job: Job) -> dict[str, dict[str, Any]]:
    path = job.path / "candidates.json"
    if not path.exists():
        raise FileNotFoundError("candidates.json missing; run analyze first")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {str(c["id"]): c for c in payload.get("candidates", [])}


def _media_entry(job: Job, media_name: str) -> dict[str, Any]:
    src = job.data.get("source", {})
    duration = float(src.get("duration") or 0)
    size = int(src.get("size") or 0)
    return {
        "id": _media_id(),
        "name": media_name,
        "kind": "video",
        "src": f"/media/{media_name}",
        "duration": duration,
        "width": int(src.get("width") or 0),
        "height": int(src.get("height") or 0),
        "fps": float(src.get("fps") or 30),
        "codec": src.get("video_codec") or "h264",
        "audioCodec": src.get("audio_codec") or "aac",
        "audioChannels": int(src.get("audio_channels") or 2),
        "sampleRate": int(src.get("audio_sample_rate") or 48000),
        "size": size,
        "bitrate": int(size * 8 / duration) if duration > 0 else None,
    }


def _hook(entry: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    value = entry.get("hook")
    if isinstance(value, dict):
        return value
    return {
        "text": entry.get("hook_text") or candidate.get("hook") or candidate.get("first_sentence") or "",
    }


def _clips(
    job: Job,
    candidate: dict[str, Any],
    entry: dict[str, Any],
    config: AppConfig,
    media_name: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    clip_id = str(candidate["id"])
    start = float(candidate["start"])
    duration = float(candidate["duration"])
    source = job.data.get("source", {})
    hook = _hook(entry, candidate)
    crop = entry.get("crop") if isinstance(entry.get("crop"), dict) else {}
    crop_mode = str(crop.get("mode") or "auto")
    hook_text = str(hook.get("text") or candidate.get("hook") or "").strip()
    hook_duration = min(float(hook.get("duration") or config.render.hook_duration), max(0.4, duration))
    hook_persist = bool(hook.get("persist", entry.get("hook_persist", False)))
    hook_y = hook.get("y")
    if hook_y is None:
        hook_y = -round(config.render.height * 0.36)

    video_props: dict[str, Any] = {"volume": 0, "fit": "cover"}
    if crop_mode == "manual":
        for key in ("x", "y", "scale", "cropL", "cropR", "cropT", "cropB"):
            if crop.get(key) is not None:
                video_props[key] = crop[key]
    elif crop_mode == "fit":
        video_props["fit"] = "contain"

    source_duration = float(source.get("duration") or 0)
    padding = max(0.0, float(config.fablecut.padding_seconds))
    pad_before = min(padding, max(0.0, start)) if padding else 0.0
    if source_duration > 0:
        pad_after = min(padding, max(0.0, source_duration - (start + duration)))
    else:
        pad_after = padding
    content_start = pad_before
    clips: list[dict[str, Any]] = []

    def add_av(prefix: str, in_point: float, length: float, at: float, *, main: bool = False) -> None:
        group = f"lg_{prefix}"
        props = dict(video_props)
        if main:
            props["main"] = True
        clips.append(
            {
                "id": f"{prefix}_v",
                "mediaId": _media_id(),
                "kind": "video",
                "track": "V1",
                "start": round(at, 3),
                "in": round(in_point, 3),
                "duration": round(length, 3),
                "name": f"{prefix} — picture",
                "linkGroup": group,
                "props": props,
            }
        )
        clips.append(
            {
                "id": f"{prefix}_a",
                "mediaId": _media_id(),
                "kind": "audio",
                "track": "A1",
                "start": round(at, 3),
                "in": round(in_point, 3),
                "duration": round(length, 3),
                "name": f"{prefix} — audio",
                "linkGroup": group,
                "props": {},
            }
        )

    # Keep 20 s of source before and after the chosen moment. These are separate
    # linked clips so the human can trim or delete the pads in FableCut.
    if pad_before > 0.01:
        add_av(f"{clip_id}_pre", start - pad_before, pad_before, 0)
    add_av(clip_id, start, duration, content_start, main=True)
    if pad_after > 0.01:
        add_av(f"{clip_id}_post", start + duration, pad_after, content_start + duration)

    if hook_persist:
        hook_duration = duration
    else:
        hook_duration = min(hook_duration, duration)
    hook_start = content_start
    clips.append(
        {
            "id": f"{clip_id}_hook",
            "mediaId": None,
            "kind": "text",
            "track": "V3",
            "start": round(hook_start, 3),
            "in": 0,
            "duration": round(hook_duration, 3),
            "name": f"{clip_id} — hook",
            "props": {
                "text": hook_text or "Hook",
                "font": str(hook.get("font") or "Anton"),
                "fontSize": int(hook.get("fontSize") or 84),
                "color": str(hook.get("color") or "#ffffff"),
                "bold": True,
                "uppercase": bool(hook.get("uppercase", True)),
                "textShadow": int(hook.get("textShadow") or 12),
                "textAnim": str(hook.get("animation") or "word-pop"),
                "wordRate": 0.12,
                "align": "center",
                "vAlign": "middle",
                "lineHeight": 1.1,
                "boxW": round(config.render.width * config.fablecut.hook_width_ratio),
                "boxH": int(config.fablecut.hook_box_height),
                "boxFit": True,
                "x": float(hook.get("x") or 0),
                "y": float(hook_y),
            },
        }
    )
    blueprint = {
        "job_id": job.id,
        "clip_id": clip_id,
        "sequence_id": clip_id,
        "start": start,
        "end": float(candidate["end"]),
        "duration": duration,
        "pad_before": round(pad_before, 3),
        "pad_after": round(pad_after, 3),
        "content_start": round(content_start, 3),
        "content_end": round(content_start + duration, 3),
        "hook_text": hook_text,
        "hook_persist": hook_persist,
        "crop_mode": crop_mode,
        "skip_reframe": crop_mode == "manual",
        "caption_style": str((entry.get("captions") or {}).get("style") or config.caption.style),
        "export_preset": config.fablecut.export_preset,
    }
    return clips, blueprint


def _caption_text(group: list[dict[str, Any]], max_chars: int = 22) -> str:
    words = [str(word["word"]) for word in group]
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        if current and len(" ".join(current + [word])) > max_chars:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines[:2])


def _caption_clips(
    sequence_clips: list[dict[str, Any]],
    words: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    sequence_id: str,
    font_size: int = 50,
    width_ratio: float = 0.80,
) -> list[dict[str, Any]]:
    """Turn source words into FableCut caption text clips (highlight style)."""
    if not words:
        return []
    timeline_words: list[dict[str, Any]] = []
    for clip in sequence_clips:
        if clip.get("kind") != "video":
            continue
        start = float(clip.get("start", 0))
        source_in = float(clip.get("in", 0))
        duration = float(clip.get("duration", 0))
        for word in words:
            w_start = float(word.get("start", 0))
            w_end = float(word.get("end", w_start))
            if w_end <= source_in or w_start >= source_in + duration:
                continue
            mapped_start = start + max(0.0, w_start - source_in)
            mapped_end = start + min(duration, max(0.0, w_end - source_in))
            if mapped_end <= mapped_start:
                continue
            timeline_words.append(
                {
                    "word": str(word.get("word", "")).strip(),
                    "start": mapped_start,
                    "end": mapped_end,
                }
            )
    timeline_words.sort(key=lambda item: item["start"])
    if not timeline_words:
        return []

    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for word in timeline_words:
        if current:
            previous = current[-1]
            text_len = sum(len(str(x["word"])) + 1 for x in current) + len(word["word"])
            if (
                word["start"] - previous["end"] >= 0.6
                or len(current) >= 6
                or word["end"] - current[0]["start"] > 4.0
                or (str(previous["word"]).endswith((".", "!", "?")) and len(current) >= 2)
                or (str(previous["word"]).endswith((",", ";", ":")) and (len(current) >= 3 or text_len > 24))
            ):
                groups.append(current)
                current = []
        current.append(word)
    if current:
        groups.append(current)

    font_size = max(12, int(font_size))
    box_width = max(320, round(width * width_ratio))
    box_height = max(120, round(font_size * 3))
    clips: list[dict[str, Any]] = []
    for index, group in enumerate(groups, start=1):
        start = group[0]["start"]
        end = min(group[-1]["end"] + 0.2, (groups[index][0]["start"] if index < len(groups) else group[-1]["end"] + 0.2))
        if end <= start:
            continue
        word_times = [
            [round(max(0.0, w["start"] - start), 4), round(max(0.0, w["end"] - start), 4)]
            for w in group
        ]
        clips.append(
            {
                "id": f"{sequence_id}_cap{index:03d}",
                "mediaId": None,
                "kind": "text",
                "track": "V2",
                "start": round(start, 3),
                "in": 0,
                "duration": round(end - start, 3),
                "name": "Caption",
                "props": {
                    "text": _caption_text(group),
                    "font": "Archivo Black",
                    "fontSize": font_size,
                    "color": "#ffffff",
                    "highlightColor": "#ffd166",
                    "uppercase": True,
                    "strokeWidth": 10,
                    "strokeColor": "#000000",
                    "textShadow": 12,
                    "textAnim": "highlight",
                    "wordTimes": word_times,
                    "caption": True,
                    "captionStyle": "highlight",
                    "lineHeight": 1.15,
                    "boxW": box_width,
                    "boxH": box_height,
                    "boxFit": False,
                    "vAlign": "middle",
                    "y": round(height * 0.22),
                },
            }
        )
    return clips


def build_project_data(
    job: Job,
    selection: dict[str, Any],
    candidates: dict[str, dict[str, Any]],
    config: AppConfig,
    media_name: str,
    *,
    words: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    selected = []
    for entry in selection.get("clips", []):
        clip_id = str(entry.get("id", ""))
        candidate = candidates.get(clip_id)
        if candidate is None:
            raise ValueError(f"selection references unknown candidate: {clip_id}")
        selected.append((candidate, entry))
    if not selected:
        raise ValueError("selection is empty; nothing to build")

    project_name = config.fablecut.project_name or job.id
    media = _media_entry(job, media_name)
    sequences: list[dict[str, Any]] = []
    blueprints: list[dict[str, Any]] = []
    for candidate, entry in selected:
        clips, blueprint = _clips(job, candidate, entry, config, media_name)
        captions = _caption_clips(
            clips,
            words or [],
            width=config.render.width,
            height=config.render.height,
            sequence_id=str(candidate["id"]),
            font_size=config.fablecut.caption_font_size,
            width_ratio=config.fablecut.caption_width_ratio,
        )
        clips.extend(captions)
        blueprint["captions"] = len(captions)
        name = f"{candidate['id']} — {str(blueprint['hook_text'])[:36]}".strip(" —")
        sequences.append(
            {
                "id": str(candidate["id"]),
                "name": name,
                "width": config.render.width,
                "height": config.render.height,
                "fps": config.render.fps,
                "clips": clips,
                "delivery": config.fablecut.export_preset,
            }
        )
        blueprints.append(blueprint)

    first = sequences[0]
    project: dict[str, Any] = {
        "name": project_name,
        "width": config.render.width,
        "height": config.render.height,
        "fps": config.render.fps,
        "background": "#000000",
        "revision": 1,
        "panSchema": 1,
        "delivery": config.fablecut.export_preset,
        "media": [media],
        "clips": first["clips"],
    }
    if len(sequences) > 1:
        project["sequence"] = first["id"]
        project["sequences"] = [{"id": first["id"], "name": first["name"]}] + [
            {k: v for k, v in sequence.items() if k not in {"id", "name"}} | {"id": sequence["id"], "name": sequence["name"]}
            for sequence in sequences[1:]
        ]
    return project, blueprints, [sequence["id"] for sequence in sequences]


def _write_blueprints(data_dir: Path, blueprints: list[dict[str, Any]]) -> list[Path]:
    target = data_dir / "blueprints"
    target.mkdir(parents=True, exist_ok=True)
    paths = []
    for blueprint in blueprints:
        path = target / f"{blueprint['clip_id']}.json"
        write_json(path, blueprint)
        paths.append(path)
    return paths


def _write_readme(data_dir: Path, project_name: str, sequences: list[str], preset: str) -> None:
    text = f"""# FableCut data — {project_name}

Generated by `autoclipping fablecut prepare`.

Start FableCut with this folder as its data directory:

```bash
cd ..  # project root
FABLECUT_DATA_DIR="$(pwd)/fablecut-data" npx -y fablecut
```

Then open http://localhost:7777 and choose the project/sequence.

Sequences: {", ".join(sequences)}

Suggested finishing steps:

1. Open a sequence.
2. Trim or delete the 20 s pre/post pads to set the final cut.
3. Run **Reframe** (9:16 subject follow) unless the clip has a manual crop.
4. Adjust the persistent hook and word-timed captions.
5. Export with the `{preset}` preset into `exports/`.

`fablecut-data/` is local/gitignored. Do not import the already-rendered AutoClipping Tool
clips; this project is built from the original source segment. Captions are
prebuilt from the AutoClipping Tool transcript; the pads are separate linked clips.
"""
    (data_dir / "README.md").write_text(text, encoding="utf-8")


def prepare(job: Job, config: AppConfig, *, force: bool = False) -> Prepared:
    selection = _load_selection(job)
    candidates = _load_candidates(job)
    source = Path(job.data["source"]["path"])
    if not source.exists():
        raise FileNotFoundError(f"source missing: {source}")

    data_dir = fablecut_data_dir(config)
    media_dir = data_dir / "media"
    exports_dir = data_dir / "exports"
    media_dir.mkdir(parents=True, exist_ok=True)
    exports_dir.mkdir(parents=True, exist_ok=True)
    media_name = _media_name(job, source)
    media_path = media_dir / media_name
    if not media_path.exists() or media_path.stat().st_size != source.stat().st_size:
        shutil.copy2(source, media_path)

    transcript_path = job.path / job.data.get("artifacts", {}).get("transcript", "transcript.json")
    words = []
    if transcript_path.exists():
        words = json.loads(transcript_path.read_text(encoding="utf-8")).get("words", [])
    project, blueprints, sequences = build_project_data(
        job, selection, candidates, config, media_name, words=words
    )
    project_path = data_dir / "project.json"
    if project_path.exists():
        if not force:
            raise FileExistsError(
                f"{project_path} already exists; use --force to rebuild (a backup is kept)"
            )
        backup = data_dir / f"project.backup-{datetime.now():%Y%m%d-%H%M%S}.json"
        shutil.copy2(project_path, backup)
    write_json(project_path, project)
    blueprint_paths = _write_blueprints(data_dir, blueprints)
    _write_readme(data_dir, str(project["name"]), sequences, config.fablecut.export_preset)

    job.data["fablecut"] = {
        "data_dir": str(data_dir),
        "project": str(project_path),
        "media": str(media_path),
        "sequences": sequences,
        "blueprints": [str(path) for path in blueprint_paths],
        "prepared_at": datetime.now().isoformat(),
    }
    job.stage("fablecut_prepare", "done", data_dir=str(data_dir), sequences=len(sequences))
    return Prepared(data_dir, project_path, media_path, sequences, blueprint_paths)


def _resolve_exports(exports: str | Path | None, data_dir: Path) -> Path:
    raw = Path(exports) if exports else data_dir / "exports"
    return raw if raw.is_absolute() else (Path.cwd() / raw).resolve()


def _find_export(exports_dir: Path, clip_id: str) -> Path | None:
    matches = sorted(
        exports_dir.glob("*.mp4"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for path in matches:
        if clip_id.lower() in path.stem.lower():
            return path
    return None


def collect(
    job: Job,
    config: AppConfig,
    *,
    exports: str | Path | None = None,
    mapping: str | Path | None = None,
    force: bool = False,
    campaign: Campaign | None = None,
) -> list[Path]:
    selection = _load_selection(job)
    data_dir = fablecut_data_dir(config)
    exports_dir = _resolve_exports(exports, data_dir)
    if not exports_dir.exists():
        raise FileNotFoundError(f"exports directory not found: {exports_dir}")

    map_data: dict[str, str] = {}
    if mapping:
        map_path = Path(mapping)
        if not map_path.is_absolute():
            map_path = Path.cwd() / map_path
        map_data = json.loads(map_path.read_text(encoding="utf-8"))

    clip_ids = [str(entry["id"]) for entry in selection.get("clips", [])]
    candidates = _load_candidates(job)
    paths: list[Path] = []
    missing: list[str] = []
    for clip_id in clip_ids:
        target = Path(map_data[clip_id]) if clip_id in map_data else _find_export(exports_dir, clip_id)
        if target is None or not target.exists():
            missing.append(clip_id)
            continue
        destination = job.output_dir / "clips" / clip_id / f"{clip_id}.mp4"
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists() and not force:
            raise FileExistsError(f"{destination} exists; use --force to replace")
        shutil.copy2(target, destination)
        metadata = {
            "id": clip_id,
            "source": "fablecut",
            "export": str(target),
            "files": {"video": str(destination.relative_to(job.output_dir))},
        }
        # duration is filled from the candidate so QC/posting have it without re-probing.
        candidate = candidates.get(clip_id, {})
        metadata["start"] = candidate.get("start")
        metadata["end"] = candidate.get("end")
        metadata["duration"] = candidate.get("duration")
        metadata["hook_text"] = next(
            (str(entry.get("hook_text") or "") for entry in selection.get("clips", []) if entry.get("id") == clip_id),
            "",
        )
        write_json(destination.parent / f"{clip_id}.json", metadata)
        paths.append(destination)

    if missing:
        raise FileNotFoundError(
            "no export found for: "
            + ", ".join(missing)
            + f". Export into {exports_dir} or pass --map with clip_id→file paths."
        )

    from .posting import generate_posting
    from .qc import qc_job

    qc_job(job, config, campaign, require_graphics=False)
    if campaign is not None:
        generate_posting(job, campaign)
    job.stage("fablecut_collect", "done", clips=len(paths), exports=str(exports_dir))
    return paths

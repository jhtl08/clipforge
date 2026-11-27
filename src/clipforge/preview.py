"""Low-resolution previews and static review pages."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from . import ffmpeg
from .config import AppConfig
from .jobs import Job


def _tc(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    return f"{total // 60}:{total % 60:02d}"


def make_frame_sheet(job: Job, candidates: list[Any], columns: int = 5) -> Path:
    source = Path(job.data["source"]["path"])
    out_dir = job.path / "frames"
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: list[tuple[Any, Path]] = []
    for candidate in candidates:
        for fraction, label in ((0.12, "start"), (0.5, "mid"), (0.88, "end")):
            at = candidate.start + candidate.duration * fraction
            target = out_dir / f"{candidate.id}_{label}.jpg"
            if not target.exists():
                try:
                    ffmpeg.run(
                        [
                            ffmpeg.binary("ffmpeg"),
                            "-y",
                            "-v",
                            "error",
                            "-ss",
                            f"{at:.3f}",
                            "-i",
                            str(source),
                            "-frames:v",
                            "1",
                            "-vf",
                            "scale=270:480:force_original_aspect_ratio=decrease,"
                            "pad=270:480:(ow-iw)/2:(oh-ih)/2:black",
                            str(target),
                        ]
                    )
                except Exception:
                    continue
            if target.exists():
                frames.append((candidate, target))
    if not frames:
        raise RuntimeError("could not extract candidate frames")

    thumb_w, thumb_h = 270, 480
    label_h = 26
    rows = (len(frames) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * thumb_w, rows * (thumb_h + label_h)), (10, 10, 10))
    draw = ImageDraw.Draw(sheet)
    for index, (candidate, path) in enumerate(frames):
        row, col = divmod(index, columns)
        x, y = col * thumb_w, row * (thumb_h + label_h)
        try:
            image = Image.open(path).convert("RGB").resize((thumb_w, thumb_h))
            sheet.paste(image, (x, y))
        except Exception:
            continue
        draw.text((x + 6, y + thumb_h + 4), f"{candidate.id} {_tc(candidate.start)}", fill=(235, 235, 235))
    target = job.path / "candidates_sheet.jpg"
    sheet.save(target, quality=88)
    return target


def _row(candidate: Any, preview_exists: bool) -> str:
    source = f'<video controls preload="metadata" src="{html.escape(candidate.id)}.mp4"></video>' if preview_exists else "<em>preview not rendered</em>"
    return (
        "<tr>"
        f"<td><strong>{html.escape(candidate.id)}</strong></td>"
        f"<td>{_tc(candidate.start)}–{_tc(candidate.end)}</td>"
        f"<td>{candidate.duration:.1f}s</td>"
        f"<td>{candidate.total:.2f}</td>"
        f"<td>{html.escape(candidate.first_sentence)}</td>"
        f"<td>{html.escape(candidate.hook)}</td>"
        f"<td>{source}</td>"
        "</tr>"
    )


def write_gallery(job: Job, candidates: list[Any], preview_dir: Path) -> Path:
    rows = []
    for candidate in candidates:
        preview_exists = (preview_dir / f"{candidate.id}.mp4").exists()
        rows.append(
            "<tr>"
            f"<td><strong>{html.escape(candidate.id)}</strong></td>"
            f"<td>{_tc(candidate.start)}–{_tc(candidate.end)}</td>"
            f"<td>{candidate.duration:.1f}s</td>"
            f"<td>{candidate.total:.2f}</td>"
            f"<td>{html.escape(candidate.first_sentence)}</td>"
            f"<td>{html.escape(candidate.hook)}</td>"
            f"<td>{'<video controls preload=\"metadata\" src=\"' + html.escape(candidate.id) + '.mp4\"></video>' if preview_exists else '<em>preview not rendered</em>'}</td>"
            "</tr>"
        )
    template_path = Path(__file__).parent / "templates" / "review.html"
    template = template_path.read_text(encoding="utf-8")
    page = (
        template.replace("{{JOB_ID}}", html.escape(job.id))
        .replace("{{SOURCE}}", html.escape(str(job.data.get("source", {}).get("path", ""))))
        .replace("{{ROWS}}", "\n".join(rows))
        .replace("{{SHEET}}", "candidates_sheet.jpg" if (job.path / "candidates_sheet.jpg").exists() else "")
    )
    target = preview_dir / "index.html"
    target.write_text(page, encoding="utf-8")
    return target


def render_previews(job: Job, config: AppConfig, top_n: int | None = None, force: bool = False) -> Path:
    from .render.cut import cut_clip
    from .render.reframe import crop_for_clip

    payload = json.loads((job.path / "candidates.json").read_text(encoding="utf-8"))
    candidates = payload.get("candidates", [])
    if top_n:
        candidates = candidates[:top_n]
    if not candidates:
        raise RuntimeError("no candidates to preview")

    preview_dir = job.path / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    source = Path(job.data["source"]["path"])
    for candidate in candidates:
        out = preview_dir / f"{candidate['id']}.mp4"
        if out.exists() and not force:
            continue
        crop = crop_for_clip(
            source,
            job.data.get("source", {}),
            candidate["start"],
            candidate["end"],
            config,
            crop_x=candidate.get("crop_x"),
        )
        cut_clip(
            source,
            out,
            candidate["start"],
            candidate["end"],
            crop,
            config,
            preview=True,
        )
        print(f"  preview {candidate['id']} -> {out.name}", flush=True)
    gallery = write_gallery(job, [_Obj(c) for c in candidates], preview_dir)
    job.data["artifacts"]["previews"] = "previews/index.html"
    job.stage("preview", "done", previews=len(candidates), gallery=str(gallery))
    return gallery


class _Obj:
    """Small adapter so the gallery can read dict candidates and Candidate objects."""

    def __init__(self, data: dict[str, Any]):
        self._data = data

    @property
    def id(self) -> str:
        return self._data["id"]

    @property
    def start(self) -> float:
        return float(self._data["start"])

    @property
    def end(self) -> float:
        return float(self._data["end"])

    @property
    def duration(self) -> float:
        return float(self._data.get("duration", self.end - self.start))

    @property
    def total(self) -> float:
        return float(self._data.get("scores", {}).get("total", 0.0))

    @property
    def first_sentence(self) -> str:
        return str(self._data.get("first_sentence", ""))

    @property
    def hook(self) -> str:
        return str(self._data.get("hook", ""))

    @property
    def scores(self) -> dict[str, Any]:
        return self._data.get("scores", {})

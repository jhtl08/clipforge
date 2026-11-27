"""Technical QC for rendered clips."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .brief import Campaign
from .config import AppConfig
from .ffmpeg import audio_stream, binary, display_size, duration, fps, probe, run, video_stream
from .jobs import Job, write_json


def _run_text(cmd: list[str]) -> str:
    proc = run(cmd, check=False)
    return proc.stdout or ""


def _loudness(clip: Path) -> float | None:
    text = _run_text(
        [
            binary("ffmpeg"),
            "-nostats",
            "-v",
            "info",
            "-i",
            str(clip),
            "-filter_complex",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ]
    )
    matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", text)
    return float(matches[-1]) if matches else None


def _black_frames(clip: Path) -> int:
    text = _run_text(
        [
            binary("ffmpeg"),
            "-v",
            "info",
            "-i",
            str(clip),
            "-vf",
            "blackdetect=d=0.2:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    return len(re.findall(r"black_start:", text))


def _silences(clip: Path) -> int:
    text = _run_text(
        [
            binary("ffmpeg"),
            "-v",
            "info",
            "-i",
            str(clip),
            "-af",
            "silencedetect=noise=-50dB:d=1.0",
            "-f",
            "null",
            "-",
        ]
    )
    return len(re.findall(r"silence_start:", text))


def _contact_sheet(clip: Path, target: Path) -> bool:
    for rate in ("1/2", "1"):
        proc = run(
            [
                binary("ffmpeg"),
                "-y",
                "-v",
                "error",
                "-i",
                str(clip),
                "-vf",
                f"fps={rate},scale=270:-1,tile=4x4",
                "-frames:v",
                "1",
                str(target),
            ],
            check=False,
        )
        if proc.returncode == 0 and target.exists():
            return True
    return False


def qc_clip(
    job: Job,
    clip: Path,
    config: AppConfig,
    campaign: Campaign | None = None,
    *,
    require_graphics: bool = True,
) -> dict[str, Any]:
    info = probe(clip)
    video = video_stream(info)
    audio = audio_stream(info)
    width, height, _ = display_size(info)
    duration_s = duration(info)
    fps_value = fps(info)
    checks: dict[str, Any] = {}
    warnings: list[str] = []
    failures: list[str] = []

    def check(name: str, ok: bool, detail: Any, *, warn_only: bool = False) -> None:
        checks[name] = {"ok": bool(ok), "detail": detail, "warn_only": warn_only}
        if not ok:
            (warnings if warn_only else failures).append(f"{name}: {detail}")

    check("container", bool(video and audio), info.get("format", {}).get("format_name"))
    check("video_codec", bool(video) and video.get("codec_name") == "h264", (video or {}).get("codec_name"))
    check("audio_codec", bool(audio) and (audio or {}).get("codec_name") == "aac", (audio or {}).get("codec_name"))
    check("resolution", (width, height) == (config.render.width, config.render.height), f"{width}x{height}")
    check("fps", abs(fps_value - config.render.fps) < 0.6, round(fps_value, 2))
    min_duration = campaign.min_duration if campaign and campaign.min_duration else config.analyze.min_duration
    max_duration = campaign.max_duration if campaign and campaign.max_duration else config.analyze.max_duration
    check("duration", min_duration - 0.2 <= duration_s <= max_duration + 0.2, round(duration_s, 2))

    loudness = _loudness(clip)
    check(
        "loudness",
        loudness is not None and config.qc.min_lufs <= loudness <= config.qc.max_lufs,
        f"{loudness} LUFS" if loudness is not None else "unreadable",
        warn_only=True,
    )
    black = _black_frames(clip)
    check("black_frames", black == 0, black, warn_only=True)
    silences = _silences(clip)
    check("silence", silences < 3, silences, warn_only=True)

    clip_dir = clip.parent
    if require_graphics:
        ass = clip_dir / f"{clip.stem}.ass"
        hook = clip_dir / f"{clip.stem}_hook.png"
        check("captions", ass.exists() and ass.stat().st_size > 100, str(ass.name))
        check("hook", hook.exists() and hook.stat().st_size > 100, str(hook.name))
    size_mb = clip.stat().st_size / (1024 * 1024)
    check("file_size", size_mb <= config.qc.max_file_mb, round(size_mb, 1), warn_only=True)

    contact = clip_dir / "contact.jpg"
    _contact_sheet(clip, contact)
    checks["contact_sheet"] = {"ok": contact.exists(), "detail": str(contact.name), "warn_only": True}
    if not contact.exists():
        warnings.append("contact_sheet: not generated")

    status = "fail" if failures else "warn" if warnings else "pass"
    return {
        "clip_id": clip.stem,
        "file": str(clip),
        "status": status,
        "checks": checks,
        "failures": failures,
        "warnings": warnings,
        "contact": str(contact) if contact.exists() else None,
    }


def qc_job(
    job: Job,
    config: AppConfig,
    campaign: Campaign | None = None,
    *,
    require_graphics: bool = True,
) -> dict[str, Any]:
    selection_path = job.path / "selection.json"
    if not selection_path.exists():
        raise FileNotFoundError("selection.json missing; select clips before QC")
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    results = []
    for entry in selection.get("clips", []):
        clip_id = str(entry["id"])
        clip = job.output_dir / "clips" / clip_id / f"{clip_id}.mp4"
        if not clip.exists():
            results.append(
                {
                    "clip_id": clip_id,
                    "file": str(clip),
                    "status": "fail",
                    "failures": ["file missing"],
                    "warnings": [],
                    "checks": {},
                }
            )
            continue
        results.append(qc_clip(job, clip, config, campaign, require_graphics=require_graphics))

    overall = "fail" if any(r["status"] == "fail" for r in results) else "warn" if any(r["status"] == "warn" for r in results) else "pass"
    payload = {"job_id": job.id, "status": overall, "clips": results}
    write_json(job.output_dir / "qc.json", payload)

    lines = [f"# QC — {job.id}", "", f"Overall: **{overall}**", ""]
    for result in results:
        lines.append(f"## {result['clip_id']} — {result['status']}")
        if result.get("failures"):
            lines.append("Failures: " + "; ".join(result["failures"]))
        if result.get("warnings"):
            lines.append("Warnings: " + "; ".join(result["warnings"]))
        lines.append("")
    (job.output_dir / "qc_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    job.stage("qc", "done", qc_status=overall, clips=len(results))
    try:
        from .index import write_index, write_timings

        write_timings(job)
        write_index()
    except Exception as exc:  # index/timings are conveniences, not QC gates
        print(f"  warning: index/timings failed: {exc}", flush=True)
    return payload

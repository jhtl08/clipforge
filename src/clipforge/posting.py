"""Posting manifest generation (never uploads)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .brief import Campaign
from .jobs import Job


def _caption(hook: str, campaign: Campaign) -> tuple[str, list[str]]:
    parts = [hook.strip()] if hook.strip() else []
    tags = list(campaign.required_tags)
    if campaign.required_handle and campaign.required_handle not in parts:
        parts.append(campaign.required_handle)
    if tags:
        parts.append(" ".join(tags))
    if campaign.disclosure:
        parts.append(campaign.disclosure)
    return "\n\n".join(part for part in parts if part), tags


def _banned(text: str, words: list[str]) -> list[str]:
    lowered = text.lower()
    return [word for word in words if word.lower() in lowered]


def generate_posting(job: Job, campaign: Campaign | None) -> Path:
    selection_path = job.path / "selection.json"
    if not selection_path.exists():
        raise FileNotFoundError("selection.json missing")
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    rows: list[dict[str, str]] = []
    platforms = campaign.platforms if campaign else ["tiktok"]
    for entry in selection.get("clips", []):
        clip_id = str(entry["id"])
        clip_json = job.output_dir / "clips" / clip_id / f"{clip_id}.json"
        if not clip_json.exists():
            continue
        meta = json.loads(clip_json.read_text(encoding="utf-8"))
        hook = str(entry.get("hook_text") or meta.get("hook_text") or "")
        caption, tags = _caption(hook, campaign) if campaign else (hook, [])
        banned = _banned(caption, campaign.banned_words) if campaign else []
        notes = "banned words: " + ", ".join(banned) if banned else ""
        for platform in platforms:
            rows.append(
                {
                    "clip_id": clip_id,
                    "platform": platform,
                    "file": str(Path("output") / job.id / "clips" / clip_id / f"{clip_id}.mp4"),
                    "caption": caption,
                    "hashtags": " ".join(tags),
                    "disclosure": campaign.disclosure or "" if campaign else "",
                    "scheduled_at": "",
                    "status": "needs_review",
                    "notes": notes,
                }
            )

    output = job.output_dir / "posting.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "clip_id",
                "platform",
                "file",
                "caption",
                "hashtags",
                "disclosure",
                "scheduled_at",
                "status",
                "notes",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    job.data["artifacts"]["posting"] = str(output.relative_to(job.output_dir))
    job.stage("post", "done", rows=len(rows), platforms=",".join(platforms))
    return output

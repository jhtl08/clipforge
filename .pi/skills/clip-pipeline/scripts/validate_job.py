#!/usr/bin/env python3
"""Validate a AutoClipping Tool job before rendering. Stdlib only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # .pi/skills/clip-pipeline/scripts -> project root
JOBS = ROOT / "jobs"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_job.py <job_id|job_dir>")
        return 2
    raw = Path(sys.argv[1])
    job_dir = raw if raw.is_dir() else JOBS / raw
    if not job_dir.exists():
        print(f"job not found: {job_dir}")
        return 1
    problems: list[str] = []
    manifest = load(job_dir / "job.json")
    candidates_path = job_dir / "candidates.json"
    if not candidates_path.exists():
        print("candidates.json missing; run analyze")
        return 1
    candidates = {c["id"]: c for c in load(candidates_path).get("candidates", [])}
    selection_path = job_dir / "selection.json"
    if not selection_path.exists():
        print("selection.json missing; run select (user choice)")
        return 1
    selection = load(selection_path)
    ids = [c.get("id") for c in selection.get("clips", [])]
    if len(ids) != len(set(ids)):
        problems.append("duplicate ids in selection")
    if not ids:
        print("selection is empty (valid, but nothing to render)")
        return 0
    for clip_id in ids:
        candidate = candidates.get(clip_id)
        if not candidate:
            problems.append(f"{clip_id}: not in candidates")
            continue
        duration = float(candidate["end"]) - float(candidate["start"])
        if duration <= 0:
            problems.append(f"{clip_id}: invalid duration")
        clip_file = ROOT / "output" / job_dir.name / "clips" / clip_id / f"{clip_id}.mp4"
        if not clip_file.exists():
            print(f"note: {clip_id} not rendered yet")
    print(f"job: {job_dir.name}")
    print(f"candidates: {len(candidates)}")
    print(f"selected: {len(ids)} ({', '.join(str(x) for x in ids)})")
    if problems:
        print("problems:")
        for problem in problems:
            print(f" - {problem}")
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

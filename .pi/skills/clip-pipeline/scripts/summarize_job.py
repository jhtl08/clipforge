#!/usr/bin/env python3
"""Summarize a AutoClipping Tool job's stages, selection and QC. Stdlib only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
JOBS = ROOT / "jobs"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: summarize_job.py <job_id|job_dir>")
        return 2
    raw = Path(sys.argv[1])
    job_dir = raw if raw.is_dir() else JOBS / raw
    manifest_path = job_dir / "job.json"
    if not manifest_path.exists():
        print(f"job not found: {job_dir}")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    print(f"# {job_dir.name}")
    print(f"source: {manifest.get('source', {}).get('path', '')}")
    for name, stage in manifest.get("stages", {}).items():
        print(f"{name:12} {stage.get('status', ''):8} {stage.get('at', '')}")
    selection_path = job_dir / "selection.json"
    if selection_path.exists():
        selection = json.loads(selection_path.read_text(encoding="utf-8"))
        ids = [c.get("id") for c in selection.get("clips", [])]
        print(f"selected: {len(ids)} ({', '.join(str(x) for x in ids)})")
    output = ROOT / "output" / job_dir.name
    qc_path = output / "qc.json"
    if qc_path.exists():
        qc = json.loads(qc_path.read_text(encoding="utf-8"))
        print(f"qc: {qc.get('status')} ({len(qc.get('clips', []))} clips)")
    posting = output / "posting.csv"
    if posting.exists():
        print(f"posting: {posting}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

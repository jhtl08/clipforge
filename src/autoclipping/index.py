"""Job index and stage timing report."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .config import OUTPUT_DIR
from .jobs import Job, list_jobs, write_json


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def write_timings(job: Job) -> Path:
    created = _dt(job.data.get("created_at"))
    stages = job.data.get("stages", {})
    rows: list[dict[str, Any]] = []
    previous = created
    for name, stage in stages.items():
        at = _dt(stage.get("at"))
        seconds = (at - previous).total_seconds() if at and previous else None
        rows.append({"stage": name, "at": stage.get("at"), "status": stage.get("status"), "seconds_since_previous": seconds})
        if at:
            previous = at
    total = (previous - created).total_seconds() if previous and created else None
    target = job.path / "timings.json"
    write_json(target, {"job_id": job.id, "total_seconds": total, "stages": rows})
    return target


def write_index() -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    jobs = {job.id: job for job in list_jobs()}
    lines = ["# AutoClipping Tool jobs", "", "| Job | Source | Selected | QC | Output |", "|---|---|---:|---|---|"]
    for job_id, job in sorted(jobs.items(), reverse=True):
        output = OUTPUT_DIR / job_id
        selection = job.path / "selection.json"
        selected = "—"
        if selection.exists():
            try:
                import json

                selected = str(len(json.loads(selection.read_text(encoding="utf-8")).get("clips", [])))
            except Exception:
                selected = "?"
        qc = "—"
        qc_path = output / "qc.json"
        if qc_path.exists():
            try:
                import json

                qc = str(json.loads(qc_path.read_text(encoding="utf-8")).get("status", "?"))
            except Exception:
                qc = "?"
        source = str(job.data.get("source", {}).get("path", ""))
        lines.append(f"| {job_id} | {source} | {selected} | {qc} | `output/{job_id}/` |")
    target = OUTPUT_DIR / "index.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target

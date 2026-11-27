"""Job manifests and filesystem helpers."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import JOBS_DIR, OUTPUT_DIR


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def slugify(value: str, limit: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return (slug[:limit].strip("-") or "job")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name, dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


@dataclass
class Job:
    id: str
    path: Path
    data: dict[str, Any] = field(default_factory=dict)
    output_override: Path | None = None
    manifest_name: str = "job.json"

    @property
    def manifest_path(self) -> Path:
        return self.path / self.manifest_name

    @property
    def output_dir(self) -> Path:
        return self.output_override or OUTPUT_DIR / self.id

    @property
    def logs_dir(self) -> Path:
        return self.path / "logs"

    @property
    def work_dir(self) -> Path:
        return self.path / "work"

    def save(self) -> None:
        self.data["updated_at"] = utc_now()
        write_json(self.manifest_path, self.data)

    def stage(self, name: str, status: str, **extra: Any) -> None:
        stages = self.data.setdefault("stages", {})
        entry = stages.setdefault(name, {})
        entry.update(extra)
        entry["status"] = status
        entry["at"] = utc_now()
        self.save()

    def artifact(self, key: str, relative: str | None = None) -> Path:
        if relative is not None:
            self.data.setdefault("artifacts", {})[key] = relative
            self.save()
        return self.path / self.data.get("artifacts", {}).get(key, "")

    def output_path(self, *parts: str) -> Path:
        return self.output_dir.joinpath(*parts)


def new_job(source: Path, campaign_path: str | None = None) -> Job:
    now = datetime.now()
    job_id = f"{now:%Y%m%d-%H%M%S}-{slugify(source.stem)}"
    counter = 1
    while (JOBS_DIR / job_id).exists():
        counter += 1
        job_id = f"{now:%Y%m%d-%H%M%S}-{slugify(source.stem)}-{counter}"
    path = JOBS_DIR / job_id
    path.mkdir(parents=True, exist_ok=False)
    (path / "logs").mkdir()
    (path / "work").mkdir()
    data: dict[str, Any] = {
        "id": job_id,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "source": {"path": str(source)},
        "campaign": campaign_path,
        "stages": {},
        "artifacts": {},
    }
    job = Job(id=job_id, path=path, data=data)
    job.save()
    return job


def load_job(job_id: str | Path) -> Job:
    raw = str(job_id)
    candidate = Path(raw)
    if candidate.exists() and (candidate / "job.json").exists():
        path = candidate
    else:
        path = JOBS_DIR / raw
        if not path.exists():
            matches = sorted(p for p in JOBS_DIR.glob(f"{raw}*") if (p / "job.json").exists())
            if len(matches) == 1:
                path = matches[0]
            elif len(matches) > 1:
                raise FileNotFoundError(f"ambiguous job id {raw!r}: {[p.name for p in matches]}")
            else:
                raise FileNotFoundError(f"job not found: {raw}")
    data = read_json(path / "job.json")
    return Job(id=data.get("id", path.name), path=path, data=data)


def list_jobs() -> list[Job]:
    jobs = []
    if not JOBS_DIR.exists():
        return jobs
    for path in sorted(JOBS_DIR.iterdir()):
        if (path / "job.json").exists():
            try:
                jobs.append(load_job(path))
            except Exception:
                continue
    return jobs

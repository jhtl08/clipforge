"""Selection feedback log for calibrating the viral rubric."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import FEEDBACK_FILE


def append(
    *,
    job_id: str,
    clip_id: str,
    decision: str,
    reason: str = "",
    tags: list[str] | None = None,
    predicted: float | None = None,
    actual_views: int | None = None,
    platform: str | None = None,
) -> dict[str, Any]:
    if decision not in {"selected", "rejected"}:
        raise ValueError("decision must be selected or rejected")
    FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(UTC).isoformat(),
        "job_id": job_id,
        "clip_id": clip_id,
        "decision": decision,
        "reason": reason,
        "tags": tags or [],
        "predicted": predicted,
        "actual_views": actual_views,
        "platform": platform,
    }
    with FEEDBACK_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def load(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or FEEDBACK_FILE
    if not target.exists():
        return []
    rows = []
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def latest(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        seen[(str(row.get("job_id")), str(row.get("clip_id")))] = row
    return list(seen.values())


def report(path: Path | None = None) -> dict[str, Any]:
    rows = latest(load(path))
    decisions = Counter(row["decision"] for row in rows)
    tags = Counter(tag for row in rows for tag in row.get("tags", []))
    reasons = Counter(row.get("reason", "") for row in rows if row.get("reason"))
    predicted = [row["predicted"] for row in rows if isinstance(row.get("predicted"), (int, float))]
    actual = [(row.get("actual_views"), row.get("predicted")) for row in rows if isinstance(row.get("actual_views"), int)]
    error = [a - p for a, p in actual if isinstance(p, (int, float))]
    suggestions: list[str] = []
    if error:
        mean_error = sum(error) / len(error)
        if mean_error > 2:
            suggestions.append("predictions are low vs actual views; consider raising the hook/emotion weights")
        elif mean_error < -2:
            suggestions.append("predictions are high vs actual views; consider lowering the hook weight")
    if decisions.get("rejected", 0) > decisions.get("selected", 0):
        suggestions.append("more rejections than selections; inspect the top rejection reasons before adding volume")
    if rows and not actual:
        suggestions.append("add actual_views after posting to calibrate predicted-vs-actual")
    return {
        "count": len(rows),
        "decisions": dict(decisions),
        "top_tags": tags.most_common(10),
        "top_reasons": reasons.most_common(10),
        "mean_predicted": round(sum(predicted) / len(predicted), 2) if predicted else None,
        "mean_actual_error": round(sum(error) / len(error), 2) if error else None,
        "suggestions": suggestions,
    }

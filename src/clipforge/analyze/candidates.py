"""Candidate window generation and Jev-based selection."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import AppConfig
from ..jobs import Job, write_json
from .jev import CATEGORY_MOMENTS, DIMENSIONS, JevScorer, duration_options
from .sentences import Sentence, build_sentences, strip_leading_filler


@dataclass
class Candidate:
    id: str
    start: float
    end: float
    text: str
    first_sentence: str
    last_sentence: str
    scores: dict[str, float]
    why: list[str] = field(default_factory=list)
    hook: str = ""
    moment: str = "none"
    keep: float = 0.0
    jev: dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 3)

    @property
    def total(self) -> float:
        return self.scores.get("total", 0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "duration": self.duration,
            "text": self.text,
            "first_sentence": self.first_sentence,
            "last_sentence": self.last_sentence,
            "scores": self.scores,
            "moment": self.moment,
            "keep": round(self.keep, 4),
            "why": self.why,
            "hook": self.hook,
            "jev": self.jev,
        }


def _hook_text(sentences: list[Sentence], limit: int = 42) -> str:
    if not sentences:
        return ""
    text = strip_leading_filler(sentences[0].text)
    words = re.findall(r"[A-Za-z0-9$%'’\-]+", text)
    if not words:
        return ""
    value = " ".join(words[:6]).strip(" .,!?:;")
    if len(value) > limit:
        value = value[: limit - 1].rstrip() + "…"
    return value[:1].upper() + value[1:] if value else ""


def _why(scores: dict[str, float], moment: str, keep: float) -> list[str]:
    labels = {
        "hook": "strong opening",
        "emotion": "emotional material",
        "stakes": "clear stakes",
        "clarity": "clear and self-contained",
        "energy": "high energy",
    }
    ranked = sorted(DIMENSIONS, key=lambda name: scores.get(name, 0.0), reverse=True)
    reasons = [f"{labels[name]} ({scores.get(name, 0):.2f})" for name in ranked[:2] if scores.get(name, 0) >= 0.55]
    if moment in CATEGORY_MOMENTS:
        reasons.insert(0, f"{moment} moment")
    if keep >= 0.6:
        reasons.append(f"Jev keep {keep:.2f}")
    return reasons or ["balanced Jev scores"]


def _windows(
    sentences: list[Sentence],
    source_duration: float,
    config: AppConfig,
) -> list[list[Sentence]]:
    """Seed overlapping max-length windows across the source.

    Starts are snapped to sentence boundaries. Jev chooses the real clip length
    inside each window, so the window only needs to contain the moment.
    """
    if not sentences:
        return []
    cfg = config.analyze
    max_candidates = max(1, int(config.jev.max_candidates))
    stride = max(1.0, float(config.jev.candidate_stride))
    if source_duration > 0:
        stride = max(stride, source_duration / max_candidates)

    result: list[list[Sentence]] = []
    cursor = 0
    grid = 0.0
    while len(result) < max_candidates and cursor < len(sentences):
        while cursor < len(sentences) and sentences[cursor].start < grid:
            cursor += 1
        if cursor >= len(sentences):
            break
        start = sentences[cursor].start
        if start + cfg.min_duration > source_duration + 0.01:
            break
        end_index = cursor
        while (
            end_index < len(sentences)
            and sentences[end_index].start < start + cfg.max_duration
        ):
            end_index += 1
        if end_index <= cursor:
            break
        window = sentences[cursor:end_index]
        if window[-1].end - start >= cfg.min_duration:
            result.append(window)
        grid = start + stride
    return result


def _choose_end(
    window: list[Sentence],
    start: float,
    requested: float,
    config: AppConfig,
) -> float:
    cfg = config.analyze
    window_end = window[-1].end
    target = start + requested
    lower = start + cfg.min_duration
    ends = [sentence.end for sentence in window if lower - 0.01 <= sentence.end <= window_end + 0.01]
    if ends:
        end = min(ends, key=lambda value: abs(value - target))
    else:
        end = min(window_end, max(lower, target))
    return min(window_end, max(start + 0.1, end))


def generate_candidates(
    transcript: dict[str, Any],
    config: AppConfig,
    scorer: JevScorer | None = None,
    *,
    focus: str = "",
) -> list[Candidate]:
    words = transcript.get("words", [])
    sentences = build_sentences(words)
    if not sentences:
        return []
    source_duration = float(transcript.get("duration") or sentences[-1].end)
    source_duration = max(source_duration, sentences[-1].end)
    jev = scorer or JevScorer(config.jev, config.analyze, focus=focus)
    options = duration_options(config.analyze)

    candidates: list[Candidate] = []
    for window in _windows(sentences, source_duration, config):
        start = window[0].start
        # Jev sees the full seeded window; it then chooses a duration inside it.
        state = " ".join(sentence.text for sentence in window).strip()
        if not state:
            continue
        result = jev.evaluate(state, options)
        end = _choose_end(window, start, result.duration, config)
        final = [sentence for sentence in window if sentence.end <= end + 0.01]
        if not final:
            continue
        duration = final[-1].end - start
        if duration < config.analyze.min_duration - 0.01:
            continue
        scores = dict(result.scores)
        scores["moment"] = 1.0 if result.moment in CATEGORY_MOMENTS else 0.0
        scores["keep"] = round(result.keep, 4)
        total = sum(
            scores.get(name, 0.0) * float(weight)
            for name, weight in config.analyze.weights.items()
        )
        scores = {name: round(float(value), 4) for name, value in scores.items()}
        scores["total"] = round(max(0.0, min(1.0, total)), 4)
        candidates.append(
            Candidate(
                id="",
                start=round(start, 3),
                end=round(final[-1].end, 3),
                text=" ".join(sentence.text for sentence in final).strip(),
                first_sentence=final[0].text,
                last_sentence=final[-1].text,
                scores=scores,
                why=_why(scores, result.moment, result.keep),
                hook=_hook_text(final),
                moment=result.moment,
                keep=result.keep,
                jev={
                    "model": config.jev.model,
                    "chosen_duration": result.duration,
                    "window_duration": round(window[-1].end - start, 3),
                },
            )
        )

    candidates.sort(key=lambda item: item.total, reverse=True)
    selected = candidates[: max(1, config.analyze.top_n)]
    for index, candidate in enumerate(selected, start=1):
        candidate.id = f"c{index:03d}"
    return selected


def write_candidates(
    job: Job,
    candidates: list[Candidate],
    transcript: dict[str, Any],
    config: AppConfig,
    *,
    focus: str = "",
) -> Path:
    payload = {
        "job_id": job.id,
        "source": job.data.get("source", {}),
        "config": {
            "min_duration": config.analyze.min_duration,
            "max_duration": config.analyze.max_duration,
            "target_duration": config.analyze.target_duration,
            "top_n": config.analyze.top_n,
            "jev_model": config.jev.model,
            "focus": focus,
        },
        "candidates": [candidate.to_dict() for candidate in candidates],
    }
    path = job.path / "candidates.json"
    write_json(path, payload)
    (job.path / "candidates.md").write_text(render_markdown(job, candidates, focus=focus), encoding="utf-8")
    job.data["artifacts"]["candidates"] = "candidates.json"
    job.data["artifacts"]["candidates_md"] = "candidates.md"
    job.save()
    return path


def render_markdown(job: Job, candidates: list[Candidate], *, focus: str = "") -> str:
    lines = [
        f"# Candidates — {job.id}",
        "",
        f"Source: `{job.data.get('source', {}).get('path', '')}`  ",
        f"Candidates: {len(candidates)}  ",
        f"Duration range: {min((c.duration for c in candidates), default=0):.1f}–{max((c.duration for c in candidates), default=0):.1f}s",
        *([f"Focus: {focus}"] if focus else []),
        "",
        "Jev selects the moment type and duration. The human chooses the final clips.",
        "",
        "| ID | Time | Dur | Total | Moment | Keep | Hook | Emotion | Stakes | Clarity | Energy | Hook line | First line |",
        "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for c in candidates:
        s = c.scores
        lines.append(
            f"| {c.id} | {_tc(c.start)}–{_tc(c.end)} | {c.duration:.1f}s | {c.total:.2f} | "
            f"{c.moment} | {c.keep:.2f} | {s.get('hook', 0):.2f} | {s.get('emotion', 0):.2f} | "
            f"{s.get('stakes', 0):.2f} | {s.get('clarity', 0):.2f} | {s.get('energy', 0):.2f} | "
            f"{_md(c.hook)} | {_md(c.first_sentence)} |"
        )
    lines.extend(["", "## Candidate details", ""])
    for c in candidates:
        lines.extend(
            [
                f"### {c.id} — {_tc(c.start)}–{_tc(c.end)} ({c.duration:.1f}s)",
                "",
                f"**Moment:** {c.moment}  ",
                f"**Jev keep:** {c.keep:.2f}  ",
                f"**Hook line:** {c.hook}  ",
                f"**Why:** {'; '.join(c.why)}",
                "",
                f"**Opening:** {c.first_sentence}",
                "",
                f"**Ending:** {c.last_sentence}",
                "",
                "**Transcript:**",
                "",
                f"> {c.text}",
                "",
            ]
        )
    return chr(10).join(lines) + chr(10)


def _tc(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    return f"{total // 60}:{total % 60:02d}"


def _md(text: str) -> str:
    return text.replace("|", chr(92) + "|").replace(chr(10), " ").strip()


def analyze(
    job: Job,
    config: AppConfig,
    *,
    focus: str = "",
    force: bool = False,
) -> tuple[list[Candidate], Path]:
    transcript_path = job.path / job.data.get("artifacts", {}).get("transcript", "transcript.json")
    if not transcript_path.exists():
        raise FileNotFoundError(f"transcript missing: {transcript_path}")
    transcript = json.loads(transcript_path.read_text(encoding="utf-8"))

    job.stage("analyze", "running")
    candidates = generate_candidates(transcript, config, focus=focus)
    if not candidates:
        raise RuntimeError(
            f"no candidates found; need at least {config.analyze.min_duration:.0f}s of speech"
        )
    path = write_candidates(job, candidates, transcript, config, focus=focus)

    try:
        from ..preview import make_frame_sheet

        make_frame_sheet(job, candidates)
    except Exception as exc:  # pragma: no cover - visual aid only
        print(f"  warning: frame sheet failed: {exc}", flush=True)

    job.stage(
        "analyze",
        "done",
        candidates=len(candidates),
        min_duration=config.analyze.min_duration,
        max_duration=config.analyze.max_duration,
        target_duration=config.analyze.target_duration,
        jev_model=config.jev.model,
        focus=focus,
    )
    return candidates, path

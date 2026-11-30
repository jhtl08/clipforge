"""Jev 1.14 (System One) client for clip selection.

Jev does not generate text. It answers typed questions with calibrated scores,
choices and yes/no probabilities. We send each candidate window and ask for the
five judging dimensions, the moment type, a keep decision and a duration choice.

The default endpoint is OpenCode Go's System One route:
https://opencode.ai/inference/go/systemone/v1/systemone
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from ..config import AnalyzeConfig, JevConfig

MOMENTS = ("funny", "motivational", "cool", "other", "none")
CATEGORY_MOMENTS = {"funny", "motivational", "cool"}
DIMENSIONS = ("hook", "emotion", "stakes", "clarity", "energy")

HOOK_LEVELS = ["no hook", "weak", "okay", "strong", "scroll-stopping"]
EMOTION_LEVELS = ["flat", "mild", "noticeable", "strong", "intense"]
STAKES_LEVELS = ["none", "low", "some", "high", "critical"]
CLARITY_LEVELS = ["confusing", "fragmented", "followable", "clear", "crystal clear"]
ENERGY_LEVELS = ["flat", "calm", "steady", "energetic", "electric"]


class JevError(RuntimeError):
    pass


@dataclass
class JevResult:
    scores: dict[str, float]
    moment: str
    keep: float
    duration: float
    answers: dict[str, Any] = field(default_factory=dict)


def duration_options(cfg: AnalyzeConfig) -> list[int]:
    low = int(round(cfg.min_duration))
    high = int(round(cfg.max_duration))
    target = int(round(cfg.target_duration))
    span = max(5, high - low)
    step = max(5, int(round((span / 6) / 5) * 5))
    values = list(range(low, high + 1, step))
    for value in (target, low, high):
        if low <= value <= high:
            values.append(value)
    return sorted(set(values))


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _score(value: Any) -> float:
    """Jev score levels are 0..4; normalize to 0..1."""
    try:
        return _clamp(float(value) / 4.0)
    except (TypeError, ValueError):
        return 0.0


def _answer_score(answer: dict[str, Any]) -> float:
    return _score(answer.get("score"))


def _answer_choice(answer: dict[str, Any]) -> str:
    value = str(answer.get("choice") or "").strip()
    return value


def _answer_noul(answer: dict[str, Any]) -> float:
    try:
        return _clamp(float(answer.get("noul") or 0.0))
    except (TypeError, ValueError):
        return 0.0


class JevScorer:
    def __init__(self, config: JevConfig, analyze: AnalyzeConfig, focus: str = ""):
        self.config = config
        self.analyze = analyze
        self.focus = " ".join(str(focus or "").split())[:300]

    def _instruction(self, text: str) -> str:
        if not self.focus:
            return text
        return f"{text} The requested editorial focus is: {self.focus}. Prefer moments that match it."

    def _request(self, state: str) -> dict[str, Any]:
        options = duration_options(self.analyze)
        duration_criteria = {str(value): f"{value} seconds" for value in options}
        body = {
            "state": state,
            "model": self.config.model,
            "questions": {
                "hook": {
                    "type": "score",
                    "instructions": self._instruction("How strongly does the opening stop a cold viewer?"),
                    "criteria": HOOK_LEVELS,
                },
                "emotion": {
                    "type": "score",
                    "instructions": self._instruction("How much emotion or high-arousal feeling is present?"),
                    "criteria": EMOTION_LEVELS,
                },
                "stakes": {
                    "type": "score",
                    "instructions": self._instruction("How clear and consequential are the stakes?"),
                    "criteria": STAKES_LEVELS,
                },
                "clarity": {
                    "type": "score",
                    "instructions": self._instruction("Can a cold viewer follow this without prior context?"),
                    "criteria": CLARITY_LEVELS,
                },
                "energy": {
                    "type": "score",
                    "instructions": self._instruction("How energetic or lively is the delivery and material?"),
                    "criteria": ENERGY_LEVELS,
                },
                "moment": {
                    "type": "choice",
                    "instructions": self._instruction("What kind of moment is this, if any?"),
                    "criteria": {
                        "funny": "A joke, punchline, hilarious action or laughter.",
                        "motivational": "A poignant, motivating or quotable message.",
                        "cool": "A cool line, reveal, one-liner or satisfying payoff.",
                        "other": "A good clip but not one of those categories.",
                        "none": "Not a publishable standalone moment.",
                    },
                },
                "keep": {
                    "type": "noul",
                    "instructions": self._instruction("Is this a strong standalone short clip for a cold viewer?"),
                },
                "duration": {
                    "type": "choice",
                    "instructions": (
                        "What is the best clip length starting at the first sentence? "
                        f"Aim around {int(self.analyze.target_duration)} seconds unless the material needs more. "
                        "Do not include trailing filler."
                    ),
                    "criteria": duration_criteria,
                },
            },
        }
        base = self.config.base_url.rstrip("/")
        url = base if base.endswith("/systemone") else base + "/systemone"
        headers = {"Content-Type": "application/json", "User-Agent": "autoclipping/0.1"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise JevError(f"Jev HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise JevError(
                f"Jev request failed: {exc}. Check that OPENCODE_API_KEY (or JEV_API_KEY) is set "
                "in .env and JEV_BASE_URL is https://opencode.ai/inference/go/systemone/v1."
            ) from exc
        answers = payload.get("answers")
        if not isinstance(answers, dict):
            data = payload.get("data")
            answers = data.get("answers") if isinstance(data, dict) else None
        if not isinstance(answers, dict):
            raise JevError("Jev response has no answers object")
        return answers

    def evaluate(self, state: str, options: list[int]) -> JevResult:
        answers = self._request(state)
        missing = [name for name in (*DIMENSIONS, "moment", "keep", "duration") if name not in answers]
        if missing:
            raise JevError(f"Jev response missing: {', '.join(missing)}")
        scores = {name: _answer_score(answers[name]) for name in DIMENSIONS}
        moment = _answer_choice(answers["moment"]).lower()
        if moment not in MOMENTS:
            moment = "none"
        keep = _answer_noul(answers["keep"])
        raw_duration = _answer_choice(answers["duration"])
        try:
            chosen = float(raw_duration)
        except ValueError:
            chosen = float(self.analyze.target_duration)
        if chosen not in {float(value) for value in options}:
            chosen = min(options, key=lambda value: abs(value - chosen))
        return JevResult(
            scores=scores,
            moment=moment,
            keep=keep,
            duration=float(chosen),
            answers=answers,
        )

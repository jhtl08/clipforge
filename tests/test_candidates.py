from __future__ import annotations

from autoclipping.analyze.candidates import generate_candidates
from autoclipping.analyze.jev import JevResult, duration_options
from autoclipping.config import AppConfig


def _transcript() -> dict:
    words = []
    for index in range(60):
        text = f"word{index}"
        if index % 10 == 9:
            text += "."
        words.append({"start": index * 0.4, "end": index * 0.4 + 0.3, "word": text, "prob": 0.9})
    return {"words": words, "segments": [], "language": "en", "duration": 24.0}


class _FakeJev:
    def __init__(self, duration: float = 5.0):
        self.duration = duration
        self.calls = 0

    def evaluate(self, state: str, options: list[int]) -> JevResult:
        self.calls += 1
        return JevResult(
            scores={"hook": 0.8, "emotion": 0.6, "stakes": 0.4, "clarity": 0.9, "energy": 0.7},
            moment="funny",
            keep=0.8,
            duration=self.duration,
            answers={},
        )


def test_candidates_use_jev_duration_and_scores() -> None:
    config = AppConfig()
    config.analyze.min_duration = 5
    config.analyze.max_duration = 12
    config.analyze.target_duration = 8
    config.analyze.top_n = 5
    scorer = _FakeJev(duration=5)
    candidates = generate_candidates(_transcript(), config, scorer)
    assert candidates
    assert scorer.calls
    assert len(candidates) <= 5
    for candidate in candidates:
        assert 5 - 1e-6 <= candidate.duration <= 12 + 1e-6
        assert candidate.id.startswith("c")
        assert 0 <= candidate.total <= 1
        assert candidate.text
        assert candidate.hook
        assert candidate.moment == "funny"
        assert candidate.keep == 0.8
        assert "tier" not in candidate.to_dict()
        assert "context" not in candidate.to_dict()
    assert len({c.id for c in candidates}) == len(candidates)


def test_default_duration_options() -> None:
    assert duration_options(AppConfig().analyze) == [30, 45, 60, 75, 90, 105, 120]

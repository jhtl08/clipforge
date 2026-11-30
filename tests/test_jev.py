from __future__ import annotations

import pytest

from autoclipping.analyze.jev import JevError, JevScorer, duration_options
from autoclipping.config import AppConfig


def _answers() -> dict:
    return {
        "hook": {"score": 4},
        "emotion": {"score": 2},
        "stakes": {"score": 0},
        "clarity": {"score": 3},
        "energy": {"score": 1},
        "moment": {"choice": "funny"},
        "keep": {"noul": 0.9},
        "duration": {"choice": "60"},
    }


def test_jev_result_is_normalized(monkeypatch) -> None:
    config = AppConfig()
    scorer = JevScorer(config.jev, config.analyze)
    monkeypatch.setattr(scorer, "_request", lambda state: _answers())
    result = scorer.evaluate("state", duration_options(config.analyze))
    assert result.scores == {
        "hook": 1.0,
        "emotion": 0.5,
        "stakes": 0.0,
        "clarity": 0.75,
        "energy": 0.25,
    }
    assert result.moment == "funny"
    assert result.keep == 0.9
    assert result.duration == 60.0


def test_jev_missing_answer_fails(monkeypatch) -> None:
    config = AppConfig()
    scorer = JevScorer(config.jev, config.analyze)
    answers = _answers()
    del answers["stakes"]
    monkeypatch.setattr(scorer, "_request", lambda state: answers)
    with pytest.raises(JevError, match="stakes"):
        scorer.evaluate("state", duration_options(config.analyze))


def test_default_opencode_go_endpoint() -> None:
    config = AppConfig()
    assert config.jev.base_url == "https://opencode.ai/inference/go/systemone/v1"
    assert config.jev.model == "jev-1.14"


def test_focus_is_added_to_instructions() -> None:
    config = AppConfig()
    default = JevScorer(config.jev, config.analyze)
    assert default._instruction("Score this.") == "Score this."
    focused = JevScorer(config.jev, config.analyze, focus="hot takes, personal story")
    text = focused._instruction("Score this.")
    assert "hot takes, personal story" in text

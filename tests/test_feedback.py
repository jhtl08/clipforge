from __future__ import annotations

from pathlib import Path

from autoclipping import feedback


def test_feedback_append_and_report(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "feedback.jsonl"
    monkeypatch.setattr(feedback, "FEEDBACK_FILE", target)
    feedback.append(job_id="job", clip_id="c001", decision="selected", reason="strong hook", tags=["hook", "money"], predicted=24)
    feedback.append(job_id="job", clip_id="c002", decision="rejected", reason="no payoff", tags=["payoff"])
    feedback.append(job_id="job", clip_id="c001", decision="selected", reason="strong hook", predicted=24, actual_views=12000)
    data = feedback.report()
    assert data["count"] == 2
    assert data["decisions"]["selected"] == 1
    assert data["decisions"]["rejected"] == 1
    assert data["mean_predicted"] == 24.0
    assert target.read_text(encoding="utf-8").count("\n") == 3

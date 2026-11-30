from __future__ import annotations

from pathlib import Path

from autoclipping.brief import load_campaign, with_overrides
from autoclipping.config import AppConfig


def test_campaign_overrides(tmp_path: Path) -> None:
    path = tmp_path / "campaign.yaml"
    path.write_text(
        """
name: test
min_duration: 20
max_duration: 40
target_duration: 28
language: en
""",
        encoding="utf-8",
    )
    campaign = load_campaign(path)
    assert campaign is not None
    config = with_overrides(AppConfig(), campaign)
    assert config.analyze.min_duration == 20
    assert config.analyze.max_duration == 40
    assert config.analyze.target_duration == 28
    config = with_overrides(config, campaign, min_duration=12, target_duration=24)
    assert config.analyze.min_duration == 12
    assert config.analyze.target_duration == 24

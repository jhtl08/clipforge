"""Campaign brief loading and overrides."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from .config import CONFIG_DIR, ROOT, AppConfig
from .jobs import Job


class Campaign(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    platforms: list[str] = Field(default_factory=lambda: ["tiktok", "reels", "shorts"])
    rate_cpm: float | None = None
    threshold: int | None = None
    cap: float | None = None
    min_duration: float | None = None
    max_duration: float | None = None
    target_duration: float | None = None
    aspect: str = "9:16"
    language: str | None = None
    required_tags: list[str] = Field(default_factory=list)
    required_handle: str | None = None
    disclosure: str | None = None
    banned_words: list[str] = Field(default_factory=list)
    music_allowed: bool = False
    notes: str = ""


def resolve_campaign_path(path: str | Path | None) -> Path | None:
    if path is None:
        return None
    raw = Path(path)
    candidates = [raw]
    if not raw.is_absolute():
        candidates.extend([ROOT / raw, CONFIG_DIR / raw, CONFIG_DIR / "campaigns" / raw])
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def load_campaign(path: str | Path | None) -> Campaign | None:
    resolved = resolve_campaign_path(path)
    if resolved is None:
        return None
    with resolved.open(encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}
    campaign = Campaign.model_validate(raw)
    _validate_campaign(campaign)
    return campaign


def _validate_campaign(campaign: Campaign) -> None:
    if campaign.min_duration is not None and campaign.max_duration is not None:
        if campaign.min_duration < 5 or campaign.max_duration <= campaign.min_duration:
            raise ValueError("campaign min_duration/max_duration are invalid")
    if campaign.target_duration is not None:
        lo = campaign.min_duration or 0
        hi = campaign.max_duration or 10**9
        if not lo <= campaign.target_duration <= hi:
            raise ValueError("campaign target_duration must be within min/max")


def campaign_for_job(job: Job) -> Campaign | None:
    value = job.data.get("campaign")
    return load_campaign(value) if value else None


def with_overrides(
    base: AppConfig,
    campaign: Campaign | None = None,
    *,
    min_duration: float | None = None,
    max_duration: float | None = None,
    target_duration: float | None = None,
) -> AppConfig:
    """Apply campaign then CLI overrides (CLI wins)."""
    config = base.model_copy(deep=True)
    if campaign is not None:
        if campaign.min_duration is not None:
            config.analyze.min_duration = float(campaign.min_duration)
        if campaign.max_duration is not None:
            config.analyze.max_duration = float(campaign.max_duration)
        if campaign.target_duration is not None:
            config.analyze.target_duration = float(campaign.target_duration)
        if campaign.language:
            config.transcribe.language = campaign.language
    if min_duration is not None:
        config.analyze.min_duration = float(min_duration)
    if max_duration is not None:
        config.analyze.max_duration = float(max_duration)
    if target_duration is not None:
        config.analyze.target_duration = float(target_duration)
    if config.analyze.max_duration <= config.analyze.min_duration:
        raise ValueError("max_duration must be greater than min_duration")
    return config

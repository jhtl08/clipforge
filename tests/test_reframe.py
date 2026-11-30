from __future__ import annotations

from autoclipping.config import AppConfig
from autoclipping.render.reframe import build_filter


def test_crop_filter_contains_crop_and_scale() -> None:
    config = AppConfig()
    value = build_filter({"mode": "crop", "w": 270, "h": 480, "x": 100, "y": 0}, config)
    assert "crop=270:480:100:0" in value
    assert "scale=1080:1920" in value


def test_fit_filter_uses_blurred_background() -> None:
    config = AppConfig()
    value = build_filter({"mode": "fit", "w": 854, "h": 480, "x": 0, "y": 0}, config)
    assert "split=2" in value
    assert "boxblur" in value
    assert "overlay" in value

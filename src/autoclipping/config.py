"""Configuration and filesystem layout for AutoClipping Tool."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def _path_env(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else default


ROOT = Path(os.environ.get("AUTOCLIPPING_ROOT", Path(__file__).resolve().parents[2])).resolve()
DATA_DIR = _path_env("AUTOCLIPPING_DATA_DIR", ROOT / "data")
JOBS_DIR = _path_env("AUTOCLIPPING_JOBS_DIR", ROOT / "jobs")
OUTPUT_DIR = _path_env("AUTOCLIPPING_OUTPUT_DIR", ROOT / "output")
ASSETS_DIR = _path_env("AUTOCLIPPING_ASSETS_DIR", ROOT / "assets")
CONFIG_DIR = _path_env("AUTOCLIPPING_CONFIG_DIR", ROOT / "config")
FEEDBACK_DIR = DATA_DIR / "feedback"
FEEDBACK_FILE = FEEDBACK_DIR / "selection_feedback.jsonl"

FONT_PATH = ASSETS_DIR / "fonts" / "Anton-Regular.ttf"
FACE_MODEL_PATH = ASSETS_DIR / "models" / "face_detection_yunet_2023mar.onnx"


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class TranscribeConfig(Base):
    model: str = "small.en"
    language: str = "en"
    compute_type: str = "int8"
    cpu_threads: int = 6
    beam_size: int = 5
    vad: bool = True


class AnalyzeConfig(Base):
    min_duration: float = 30.0
    max_duration: float = 120.0
    target_duration: float = 60.0
    top_n: int = 20
    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "hook": 0.25,
            "emotion": 0.20,
            "stakes": 0.15,
            "clarity": 0.15,
            "energy": 0.10,
            "moment": 0.15,
        }
    )


class JevConfig(Base):
    base_url: str = "https://opencode.ai/inference/go/systemone/v1"
    model: str = "jev-1.14"
    api_key: str = ""
    timeout: float = 180.0
    max_candidates: int = 80
    candidate_stride: float = 30.0


class SelectionConfig(Base):
    default_mode: str = "user"  # user | agent
    preview_top_n: int = 20
    recommend_min: int = 3
    recommend_max: int = 10
    require_rationale: bool = False
    prompt_for_rationale: bool = True


class CaptionConfig(Base):
    style: str = "highlight"  # karaoke | highlight | reveal | pop
    position: str = "bottom"  # bottom | middle | top
    font: str = "Anton"
    font_size: int = 72
    uppercase: bool = True
    max_words: int = 4
    max_chars: int = 20
    margin_v: int = 360
    highlight: str = "#FFD400"
    outline: str = "#000000"
    outline_width: int = 6
    linger: float = 0.4


class RenderConfig(Base):
    width: int = 1080
    height: int = 1920
    fps: int = 30
    crf: int = 20
    preset: str = "medium"
    preview_height: int = 640
    preview_crf: int = 28
    audio_bitrate: str = "192k"
    loudness_i: float = -14.0
    loudness_tp: float = -1.5
    loudness_lra: float = 11.0
    hook_duration: float = 2.8
    hook_fade: float = 0.2


class QCConfig(Base):
    min_lufs: float = -16.0
    max_lufs: float = -12.0
    max_file_mb: int = 200
    min_disk_gb: float = 10.0


class FableCutConfig(Base):
    data_dir: str = "fablecut-data"
    export_preset: str = "tiktok"
    project_mode: str = "job"  # job: one project with sequences; clip: one project per clip
    project_name: str = ""
    padding_seconds: float = 20.0
    caption_font_size: int = 50
    caption_width_ratio: float = 0.80
    hook_width_ratio: float = 0.90
    hook_box_height: int = 230


class AppConfig(Base):
    transcribe: TranscribeConfig = Field(default_factory=TranscribeConfig)
    analyze: AnalyzeConfig = Field(default_factory=AnalyzeConfig)
    jev: JevConfig = Field(default_factory=JevConfig)
    selection: SelectionConfig = Field(default_factory=SelectionConfig)
    caption: CaptionConfig = Field(default_factory=CaptionConfig)
    render: RenderConfig = Field(default_factory=RenderConfig)
    qc: QCConfig = Field(default_factory=QCConfig)
    fablecut: FableCutConfig = Field(default_factory=FableCutConfig)


def load_config(path: Path | None = None) -> AppConfig:
    """Load TOML config, merging over defaults."""
    config_path = path or CONFIG_DIR / "default.toml"
    raw: dict[str, Any] = {}
    if config_path.exists():
        with config_path.open("rb") as fh:
            raw = tomllib.load(fh)
    config = AppConfig.model_validate(raw)
    for env_name, field in (
        ("JEV_BASE_URL", "base_url"),
        ("JEV_MODEL", "model"),
    ):
        value = os.environ.get(env_name)
        if value:
            setattr(config.jev, field, value)
    api_key = os.environ.get("JEV_API_KEY") or os.environ.get("OPENCODE_API_KEY")
    if api_key:
        config.jev.api_key = api_key
    if os.environ.get("JEV_TIMEOUT"):
        config.jev.timeout = float(os.environ["JEV_TIMEOUT"])
    return config


def ensure_dirs() -> None:
    for directory in (DATA_DIR, JOBS_DIR, OUTPUT_DIR, FEEDBACK_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def fablecut_data_dir(config: AppConfig | None = None) -> Path:
    """Resolve the FableCut data directory (host-visible under the project)."""
    cfg = config or load_config()
    raw = Path(cfg.fablecut.data_dir).expanduser()
    if raw.is_absolute():
        return raw
    return (ROOT / raw).resolve()

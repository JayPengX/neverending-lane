"""Show configuration (config.yaml; see config.example.yaml)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]

Lang = Literal["en", "zh-TW"]


class LLMSettings(BaseModel):
    # Default: the hub's arbiter. HUB_ARBITER_URL (set by the hub) wins over this.
    endpoint: str = "http://127.0.0.1:8600/v1"
    model: str = "default"
    ctx: int = 8192
    client_name: str = "neverending-lane"
    api_key: str | None = None
    # standalone: any OpenAI-compatible server; arbiter headers are still sent (and ignored)
    standalone: bool = False
    timeout_s: float = 300.0
    max_retries: int = 2  # schema-validation retries per call
    max_backoff_s: float = 60.0
    temperature: float = 0.8
    disable_thinking: bool = True  # Qwen3-style models: answer directly (faster, valid JSON)


class TTSSettings(BaseModel):
    engine: Literal["kokoro", "silent"] = "kokoro"
    device: Literal["cpu", "gpu"] = "cpu"
    models_dir: str = "data/tts-models"
    narrator_voice_en: str = "bm_george"
    narrator_voice_zh: str = "zm_yunjian"
    lease_vram_mb: int = 1500  # only used when device == gpu


class ShowSettings(BaseModel):
    dialogue_language: Lang = "zh-TW"
    subtitles: Literal["none", "en", "zh-TW"] = "en"
    buffer_min_scenes: int = 3
    buffer_min_seconds: int = 360
    episode_target_minutes: float = 12.0
    session_sim_span_days: tuple[int, int] = (7, 21)
    catch_up_on_start: bool = True
    gap_between_sessions_days: tuple[int, int] = (14, 60)
    scene_lines: tuple[int, int] = (8, 16)
    comic_every_n: int = 4  # about one light scene per N dramatic ones
    allow_viewer_nudges: bool = True


class TownSettings(BaseModel):
    name_en: str = "Lantern Bay"
    name_zh: str = "燈灣鎮"
    population_min: int = 12
    population_max: int = 30
    seed_population: int = 12
    content_rating: Literal["PG", "PG-13"] = "PG-13"
    start_date: str = "2031-03-01"
    seed: int = 20311


class ServerSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8700


class StorageSettings(BaseModel):
    data_dir: str = "data"
    keep_audio_seasons: int = 3


class ShowConfig(BaseModel):
    model_config = {"extra": "ignore"}

    llm: LLMSettings = Field(default_factory=LLMSettings)
    tts: TTSSettings = Field(default_factory=TTSSettings)
    show: ShowSettings = Field(default_factory=ShowSettings)
    town: TownSettings = Field(default_factory=TownSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    path: Path | None = None

    @property
    def root(self) -> Path:
        return self.path.parent if self.path else ROOT

    def resolve(self, p: str | Path) -> Path:
        p = Path(p)
        return p if p.is_absolute() else self.root / p

    @property
    def data_dir(self) -> Path:
        return self.resolve(self.storage.data_dir)


def load(path: str | Path | None = None) -> ShowConfig:
    path = Path(path) if path else ROOT / "config.yaml"
    data = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cfg = ShowConfig.model_validate(data)
    cfg.path = path.resolve()
    # Standalone development: any OpenAI-compatible endpoint (arbiter headers are ignored there).
    if os.environ.get("SHOW_LLM_ENDPOINT"):
        cfg.llm.endpoint = os.environ["SHOW_LLM_ENDPOINT"]
        cfg.llm.standalone = True
    # Started by the hub: use the arbiter it gives us.
    elif os.environ.get("HUB_ARBITER_URL"):
        cfg.llm.endpoint = os.environ["HUB_ARBITER_URL"]
        cfg.llm.standalone = False
    if os.environ.get("HUB_ARBITER_API_KEY"):
        cfg.llm.api_key = os.environ["HUB_ARBITER_API_KEY"]
    return cfg

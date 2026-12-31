"""Central application configuration (12-factor: environment first)."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FV_", env_file=(REPO_ROOT / ".env"), extra="ignore")

    # ---- application ----
    env: str = "development"
    secret_key: str = "change-me-in-production-9f2c1a7d4b6e8f30"
    access_token_expire_minutes: int = 480
    seed_admin_user: str = "admin"
    seed_admin_password: str = "admin123"
    api_title: str = "FactoryVision AI"
    api_version: str = "1.0.0"

    # ---- database ----
    database_url: str = f"sqlite:///{REPO_ROOT / 'storage' / 'factoryvision.db'}"

    # ---- storage ----
    storage_dir: Path = REPO_ROOT / "storage"
    save_annotated_images: bool = True
    image_quality: int = 92

    # ---- inspection defaults ----
    default_confidence: float = 0.45
    default_iou: float = 0.45
    max_frame_width: int = 1280

    # ---- MQTT / industrial integration ----
    mqtt_enabled: bool = True
    mqtt_mode: str = "internal"      # internal | broker
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_topic_prefix: str = "factoryvision"

    # ---- PLC simulator ----
    plc_embedded: bool = True
    plc_line_id: str = "line01"
    plc_cycle_seconds: float = 2.0

    # ---- C++ core ----
    core_lib_dir: Path = REPO_ROOT / "cpp" / "build"

    @property
    def images_dir(self) -> Path:
        return self.storage_dir / "images"

    @property
    def models_dir(self) -> Path:
        """AI model weights + registry live in the ai/ package (monorepo layout)."""
        return REPO_ROOT / "ai" / "models"

    @property
    def demo_dir(self) -> Path:
        return self.storage_dir / "demo"

    def ensure_dirs(self) -> None:
        for d in (self.storage_dir, self.images_dir, self.models_dir, self.demo_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()

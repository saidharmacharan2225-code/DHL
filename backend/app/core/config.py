"""Runtime configuration, read from environment variables (or a .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]

DEV_JWT_SECRET = "dev-only-secret-change-me-0123456789abcdef"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SENTINEL_", extra="ignore")

    app_env: str = "development"
    app_name: str = "Sentinel Control Tower"
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'sentinel.db').as_posix()}"
    model_dir: str = str(BACKEND_ROOT / "model_store")

    jwt_secret: str = DEV_JWT_SECRET
    jwt_expire_minutes: int = 120
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])

    # Simulation (synthetic data). Disable in tests.
    sim_enabled: bool = True
    # "loop": a background task ticks every sim_tick_seconds (long-running server).
    # "on_demand": ticks happen when requests arrive (serverless hosts such as Vercel).
    sim_mode: str = "loop"
    sim_max_catchup_ticks: int = 30
    # Optional folder with a pre-built sentinel.db and model_store/ copied in on first start,
    # so a cold serverless instance skips history generation and training.
    seed_snapshot_dir: str | None = None
    sim_tick_seconds: float = 2.0
    sim_minutes_per_tick: int = 20
    sim_target_active: int = 160
    sim_disruption_rate: float = 0.035
    seed_history: int = 6000
    random_seed: int = 42

    risk_threshold: float = 0.6

    # Bootstrap accounts for local/demo use. Override in any shared environment.
    bootstrap_admin_email: str = "admin@sentinel.local"
    bootstrap_admin_password: str = "Admin#Sentinel2026"
    seed_demo_users: bool = True

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.jwt_secret == DEV_JWT_SECRET:
        raise RuntimeError("SENTINEL_JWT_SECRET must be set to a strong value in production")
    return settings

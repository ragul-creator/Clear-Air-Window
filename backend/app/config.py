"""Environment-driven configuration for the historical replay backend."""
from pathlib import Path
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_repo_root() -> Path:
    # backend/app/config.py -> repo root
    return Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAW_",
        env_file=(_default_repo_root() / "config" / "replay.env", _default_repo_root() / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    evidence_dir: Path
    replay_city: str
    replay_station_file: str
    replay_measurement_files: str
    replay_start_ist: str
    replay_end_ist: str

    @field_validator("evidence_dir")
    @classmethod
    def resolve_evidence(cls, value: Path) -> Path:
        return value if value.is_absolute() else _default_repo_root() / value

    # API safety bounds
    default_page_limit: int = Field(default=50, ge=1, le=500)
    max_page_limit: int = Field(default=200, ge=1, le=1000)
    max_history_hours: int = Field(default=720, ge=1, le=8760)
    freshness_tolerance_seconds: int = Field(default=7200, ge=60)

    # M3 compare bounds (distance policy intentionally unset until calibrated)
    compare_min_candidates: int = Field(default=2, ge=2, le=10)
    compare_max_candidates: int = Field(default=5, ge=2, le=20)
    compare_max_duration_minutes: int = Field(default=1440, ge=1, le=10080)
    compare_max_station_distance_km: float | None = Field(default=None, gt=0)
    compare_policy_version: str = "obs-only-unset-distance-policy-v1"
    compare_algorithm_version: str = "haversine-nearest-station-v1"

    # M4 analytics/quality bounds
    analytics_max_stations: int = Field(default=10, ge=1, le=50)
    analytics_max_hours: int = Field(default=720, ge=1, le=8760)

    # M6 current evidence (disabled by default so cloud/Lambda stays replay-only)
    current_enabled: bool = Field(default=False)
    openaq_api_key: SecretStr | None = Field(default=None)
    openaq_base_url: str = "https://api.openaq.org/v3"
    openmeteo_base_url: str = "https://air-quality-api.open-meteo.com/v1/air-quality"
    current_timeout_seconds: float = Field(default=10.0, gt=0, le=30.0)
    current_cache_ttl_seconds: int = Field(default=300, ge=0, le=3600)
    current_max_locations: int = Field(default=25, ge=1, le=100)
    current_freshness_seconds: int = Field(default=7200, ge=60, le=86400)

    spatial_report_path: Path = _default_repo_root() / "backend" / "data" / "spatial_report.json"
    weather_comparison_path: Path = _default_repo_root() / "backend" / "data" / "chronos_weather_comparison.json"
    calibration_report_path: Path = _default_repo_root() / "backend" / "data" / "calibration_report.json"
    pretrained_report_path: Path = _default_repo_root() / "backend" / "data" / "chronos_report.json"

    # M7 experimental forecast bounds
    forecast_min_train_samples: int = Field(default=24, ge=8, le=500)
    forecast_min_holdout_samples: int = Field(default=6, ge=2, le=200)
    forecast_ridge_alpha: float = Field(default=1.0, gt=0.0, le=1000.0)

    # Strict M1 safety gates
    mode: str = "historical_replay_only"
    schema_version: str = "1.0.0"
    adapter_version: str = "xkdr-cpcb-v1"
    source_timezone: str = "Asia/Kolkata"

    @property
    def measurement_file_list(self) -> list[str]:
        return [item.strip() for item in self.replay_measurement_files.split(",") if item.strip()]


def get_settings() -> Settings:
    return Settings()

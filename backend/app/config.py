from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://saha:saha_pass@localhost:5432/saha_randevu"
    jwt_secret: str = "dev-secret-degistirin"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    app_timezone: str = "Europe/Istanbul"
    allowed_email_domain: str = "firat.edu.tr"

    # İş kuralları
    slot_minutes: int = 60
    max_active_per_week: int = 2
    cancel_min_hours: int = 6
    max_days_ahead: int = 14

    seed_on_startup: bool = True
    frontend_dir: str = "../frontend"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

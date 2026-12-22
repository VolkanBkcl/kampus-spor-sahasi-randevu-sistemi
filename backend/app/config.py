from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-secret-degistirin"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://saha:saha_pass@localhost:5432/saha_randevu"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    app_timezone: str = "Europe/Istanbul"
    allowed_email_domain: str = "firat.edu.tr"

    # İş kuralları
    slot_minutes: int = 60
    max_active_per_week: int = 2
    cancel_min_hours: int = 6
    max_days_ahead: int = 14

    # Demo modu: örnek öğrenci/randevu verisi eklenir ve doğrulama kodu API
    # yanıtında döner. Gerçek kurulumda MUTLAKA false yapılmalıdır.
    demo_mode: bool = True
    seed_on_startup: bool = True

    # İlk SKS yönetici hesabı (veritabanında hiç admin yoksa oluşturulur)
    admin_email: str = "sks@firat.edu.tr"
    admin_password: str = "Admin123!"
    admin_full_name: str = "SKS Daire Başkanlığı"

    # E-posta (SMTP). Boş bırakılırsa e-posta gönderilmez.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "SKS Saha Randevu <noreply@firat.edu.tr>"
    smtp_starttls: bool = True

    # Güvenlik
    verify_max_attempts: int = 5
    login_max_failures: int = 10
    login_lock_minutes: int = 15
    cors_origins: str = ""  # virgülle ayrılmış; boşsa CORS kapalı (aynı köken)

    frontend_dir: str = "../frontend"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_host)

    def production_problems(self) -> list[str]:
        """Başlatmayı engellemesi gereken yapılandırma hatalarını listeler."""
        problems = []
        if not self.admin_email.lower().endswith("@" + self.allowed_email_domain):
            problems.append(f"ADMIN_EMAIL @{self.allowed_email_domain} uzantılı olmalı.")
        if self.demo_mode:
            return problems
        if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET en az 32 karakterlik rastgele bir değer olmalı.")
        if self.admin_password == "Admin123!" or len(self.admin_password) < 10:
            problems.append("ADMIN_PASSWORD varsayılan değerde veya 10 karakterden kısa.")
        if not self.smtp_enabled:
            problems.append("SMTP_HOST tanımlı değil; öğrenciler doğrulama kodu alamaz.")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import wait_for_db
from .routers import admin, auth, fields, reservations
from .seed import create_schema, seed

log = logging.getLogger("uvicorn.error")

FIELD_LABELS = {
    "full_name": "Ad soyad", "student_number": "Öğrenci numarası", "email": "E-posta",
    "password": "Şifre", "date": "Tarih", "start_time": "Başlangıç saati",
    "end_time": "Bitiş saati", "reason": "Gerekçe", "field_id": "Saha", "code": "Doğrulama kodu",
    "note": "Not", "kvkk_accepted": "KVKK onayı",
}


def _turkish_error(err: dict) -> str:
    loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
    label = FIELD_LABELS.get(loc[-1], loc[-1]) if loc else "İstek"
    t, msg, ctx = err.get("type", ""), err.get("msg", ""), err.get("ctx") or {}
    if t == "value_error":
        return msg.removeprefix("Value error, ")
    if t == "missing":
        return f"{label} alanı zorunludur."
    if t == "string_too_short":
        return f"{label} en az {ctx.get('min_length')} karakter olmalıdır."
    if t == "string_too_long":
        return f"{label} en fazla {ctx.get('max_length')} karakter olabilir."
    if "date" in t:
        return f"{label} geçerli bir tarih olmalıdır (YYYY-AA-GG)."
    if "time" in t:
        return f"{label} geçerli bir saat olmalıdır (SS:DD)."
    if "email" in msg.lower():
        return "Geçerli bir e-posta adresi girin."
    return f"{label}: geçersiz değer."


@asynccontextmanager
async def lifespan(_: FastAPI):
    problems = settings.production_problems()
    if problems:
        for p in problems:
            log.error("YAPILANDIRMA HATASI: %s", p)
        raise RuntimeError("Uygulama güvenli olmayan ayarlarla başlatılamaz. .env dosyasını kontrol edin.")
    if settings.demo_mode:
        log.warning(
            "DEMO_MODE=true: demo hesaplar eklenir ve doğrulama kodu API yanıtında döner. "
            "Gerçek kullanımda DEMO_MODE=false yapın."
        )
    wait_for_db()
    create_schema()
    if settings.seed_on_startup:
        seed()
    yield


app = FastAPI(
    title="Fırat Üniversitesi Kampüs Spor Sahası Randevu Sistemi",
    version="1.0.0",
    lifespan=lifespan,
)
if settings.cors_origins.strip():
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    messages = list(dict.fromkeys(_turkish_error(e) for e in exc.errors()))
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": " ".join(messages), "errors": messages},
    )


for r in (auth.router, fields.router, reservations.router, admin.router):
    app.include_router(r)


@app.get("/api/health", tags=["Sistem"])
def health():
    return {"status": "ok"}


@app.get("/api/config", tags=["Sistem"])
def public_config():
    """Arayüzün ihtiyaç duyduğu, gizli olmayan ayarlar."""
    return {
        "demo_mode": settings.demo_mode,
        "email_domain": settings.allowed_email_domain,
        "max_active_per_week": settings.max_active_per_week,
        "cancel_min_hours": settings.cancel_min_hours,
        "max_days_ahead": settings.max_days_ahead,
    }


# ---------- Frontend ----------
FRONTEND = Path(settings.frontend_dir)
if not FRONTEND.is_absolute():
    FRONTEND = (Path(__file__).resolve().parent.parent / FRONTEND).resolve()

if FRONTEND.is_dir():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(FRONTEND / "index.html")
else:
    log.warning("Frontend dizini bulunamadı: %s", FRONTEND)

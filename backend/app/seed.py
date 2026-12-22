"""Başlangıç verisi. Idempotent: mevcut kayıtları tekrar eklemez.

- Her kurulumda: sahalar (tablo boşsa) ve ilk SKS yöneticisi (hiç admin yoksa).
- Yalnızca DEMO_MODE=true iken: demo öğrenciler, örnek randevular ve kapalı saatler.

Elle çalıştırma:  python -m app.seed
"""
import logging
from datetime import time, timedelta

from sqlalchemy import func, select

from .auth import hash_password
from .config import settings
from .database import Base, SessionLocal, engine, wait_for_db
from .models import BlockedSlot, Field, Reservation, User
from .services import now_local

log = logging.getLogger("uvicorn.error")

# Kaynak: Fırat Üniversitesi SKS Daire Başkanlığı web sitesindeki tesis listesi.
# Çalışma saatleri ve kapasiteler tahminidir; kurulumdan önce SKS ile teyit edin.
TIP = "Tıp Fakültesi Spor Kompleksi"
KSS = "Kapalı Spor Salonu Önü Spor Kompleksi"
FIELDS = [
    *[(f"Açık Basketbol Sahası {i}", "basketbol", 10, time(8), time(22)) for i in range(1, 7)],
    *[(f"Tenis Kortu {i}", "tenis", 4, time(8), time(22)) for i in range(1, 3)],
    *[(f"Toprak Futbol Sahası {i}", "futbol", 22, time(8), time(22)) for i in range(1, 4)],
    (f"{TIP} - Voleybol", "voleybol", 12, time(8), time(22)),
    (f"{TIP} - Basketbol", "basketbol", 10, time(8), time(22)),
    (f"{TIP} - Futbol", "futbol", 22, time(8), time(22)),
    (f"{TIP} - Tenis Kortu", "tenis", 4, time(8), time(22)),
    ("Plaj Voleybolu Sahası", "plaj_voleybolu", 4, time(8), time(22)),
    (f"{KSS} - Voleybol", "voleybol", 12, time(8), time(22)),
    (f"{KSS} - Basketbol", "basketbol", 10, time(8), time(22)),
    (f"{KSS} - Tenis Kortu", "tenis", 4, time(8), time(22)),
]

DEMO_STUDENTS = [
    ("Ahmet Yılmaz", "220541001", "ahmet.yilmaz@firat.edu.tr"),
    ("Zeynep Kaya", "220541002", "zeynep.kaya@firat.edu.tr"),
    ("Mehmet Demir", "210541015", "mehmet.demir@firat.edu.tr"),
]
DEMO_STUDENT_PASSWORD = "Ogrenci123!"


def create_schema() -> None:
    Base.metadata.create_all(bind=engine)


def _seed_fields(db) -> list[Field]:
    if db.scalar(select(func.count(Field.id))) == 0:
        db.add_all(
            Field(name=n, type=t, capacity=c, open_hour=o, close_hour=cl, is_active=True)
            for n, t, c, o, cl in FIELDS
        )
        db.flush()
        log.info("Seed: %d saha eklendi.", len(FIELDS))
    return list(db.scalars(select(Field).order_by(Field.id)))


def _seed_admin(db) -> User:
    admin = db.scalar(select(User).where(User.role == "admin").order_by(User.id))
    if admin is None:
        admin = User(
            full_name=settings.admin_full_name,
            email=settings.admin_email.lower(),
            password_hash=hash_password(settings.admin_password),
            role="admin",
            is_verified=True,
        )
        db.add(admin)
        db.flush()
        log.info("Seed: SKS yönetici hesabı oluşturuldu: %s", admin.email)
    return admin


def _seed_demo(db, fields: list[Field], admin: User) -> None:
    if db.scalar(select(func.count(User.id)).where(User.role == "student")) > 0:
        return
    pw = hash_password(DEMO_STUDENT_PASSWORD)
    students = [
        User(full_name=n, student_number=no, email=e, password_hash=pw,
             role="student", is_verified=True)
        for n, no, e in DEMO_STUDENTS
    ]
    db.add_all(students)
    db.flush()

    today = now_local().date()
    d1, d2, d3 = (today + timedelta(days=i) for i in (1, 2, 3))
    by_name = {f.name: f for f in fields}
    basket1 = by_name["Açık Basketbol Sahası 1"]
    tenis1 = by_name["Tenis Kortu 1"]
    futbol1 = by_name["Toprak Futbol Sahası 1"]
    futbol2 = by_name["Toprak Futbol Sahası 2"]
    tip_voleybol = by_name[f"{TIP} - Voleybol"]
    plaj = by_name["Plaj Voleybolu Sahası"]
    ahmet, zeynep, mehmet = students

    def r(u, f, d, h, st, note=None, admin_note=None):
        return Reservation(user_id=u.id, field_id=f.id, date=d, start_time=time(h),
                           end_time=time(h + 1), status=st, note=note, admin_note=admin_note)

    db.add_all([
        r(ahmet, basket1, d1, 18, "approved", "Bölüm maçı - Bilgisayar Müh."),
        r(zeynep, basket1, d1, 19, "pending", "Kız basketbol takımı antrenmanı"),
        r(mehmet, tenis1, d1, 20, "pending"),
        r(ahmet, futbol1, d2, 17, "pending", "Fakülteler arası turnuva hazırlığı"),
        r(zeynep, tip_voleybol, d2, 21, "approved"),
        r(mehmet, basket1, d1, 21, "rejected", admin_note="Aynı saatte fakülte etkinliği var."),
        BlockedSlot(field_id=futbol2.id, date=d1, start_time=time(8), end_time=time(12),
                    reason="Saha bakımı", created_by=admin.id),
        BlockedSlot(field_id=plaj.id, date=d3, start_time=time(14), end_time=time(18),
                    reason="Üniversiteler arası plaj voleybolu turnuvası", created_by=admin.id),
    ])
    log.info("Seed: demo öğrenciler ve örnek randevular eklendi (DEMO_MODE=true).")


def seed() -> None:
    with SessionLocal() as db:
        fields = _seed_fields(db)
        admin = _seed_admin(db)
        names = {f.name for f in fields}
        if settings.demo_mode and all(n in names for n, *_ in FIELDS):
            _seed_demo(db, fields, admin)
        db.commit()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    wait_for_db()
    create_schema()
    seed()

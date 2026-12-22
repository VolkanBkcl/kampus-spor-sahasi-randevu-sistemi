"""Örnek veri ekler. Idempotent: zaten veri varsa tekrar eklemez.

Elle çalıştırma:  python -m app.seed
"""
import logging
from datetime import time, timedelta

from sqlalchemy import func, select

from .auth import hash_password
from .database import Base, SessionLocal, engine, wait_for_db
from .models import BlockedSlot, Field, Reservation, User
from .services import now_local

log = logging.getLogger("uvicorn.error")

FIELDS = [
    ("Merkez Halı Saha 1", "halisaha", 14, time(8), time(23)),
    ("Merkez Halı Saha 2", "halisaha", 14, time(8), time(23)),
    ("Çim Futbol Sahası", "futbol", 22, time(9), time(21)),
    ("Kapalı Spor Salonu Basketbol", "basketbol", 10, time(8), time(22)),
    ("Kapalı Spor Salonu Voleybol", "voleybol", 12, time(8), time(22)),
]

ADMIN = ("SKS Daire Başkanlığı", "sks@firat.edu.tr", "Admin123!")
STUDENTS = [
    ("Ahmet Yılmaz", "220541001", "ahmet.yilmaz@firat.edu.tr"),
    ("Zeynep Kaya", "220541002", "zeynep.kaya@firat.edu.tr"),
    ("Mehmet Demir", "210541015", "mehmet.demir@firat.edu.tr"),
]
STUDENT_PASSWORD = "Ogrenci123!"


def create_schema() -> None:
    Base.metadata.create_all(bind=engine)


def seed() -> None:
    with SessionLocal() as db:
        if db.scalar(select(func.count(User.id))) > 0:
            log.info("Seed: veritabanında zaten veri var, atlanıyor.")
            return

        fields = [
            Field(name=n, type=t, capacity=c, open_hour=o, close_hour=cl, is_active=True)
            for n, t, c, o, cl in FIELDS
        ]
        db.add_all(fields)

        admin = User(
            full_name=ADMIN[0], email=ADMIN[1], password_hash=hash_password(ADMIN[2]),
            role="admin", is_verified=True,
        )
        db.add(admin)
        pw = hash_password(STUDENT_PASSWORD)
        students = [
            User(full_name=n, student_number=no, email=e, password_hash=pw,
                 role="student", is_verified=True)
            for n, no, e in STUDENTS
        ]
        db.add_all(students)
        db.flush()

        today = now_local().date()
        d1, d2, d3 = (today + timedelta(days=i) for i in (1, 2, 3))
        halisaha1, halisaha2, cim, basket, _ = fields
        ahmet, zeynep, mehmet = students

        def r(u, f, d, h, st, note=None, admin_note=None):
            return Reservation(user_id=u.id, field_id=f.id, date=d, start_time=time(h),
                               end_time=time(h + 1), status=st, note=note, admin_note=admin_note)

        db.add_all([
            r(ahmet, halisaha1, d1, 18, "approved", "Bölüm maçı - Bilgisayar Müh."),
            r(zeynep, halisaha1, d1, 19, "pending", "Kız futbol takımı antrenmanı"),
            r(mehmet, halisaha2, d1, 20, "pending"),
            r(ahmet, basket, d2, 17, "pending", "3x3 turnuva hazırlığı"),
            r(zeynep, halisaha2, d2, 21, "approved"),
            r(mehmet, halisaha1, d1, 21, "rejected", admin_note="Aynı saatte fakülte etkinliği var."),
        ])
        db.add_all([
            BlockedSlot(field_id=cim.id, date=d1, start_time=time(9), end_time=time(13),
                        reason="Çim bakımı", created_by=admin.id),
            BlockedSlot(field_id=halisaha2.id, date=d3, start_time=time(14), end_time=time(18),
                        reason="Üniversiteler arası turnuva", created_by=admin.id),
        ])
        db.commit()
        log.info("Seed: örnek veriler eklendi. Admin: %s / %s", ADMIN[1], ADMIN[2])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    wait_for_db()
    create_schema()
    seed()

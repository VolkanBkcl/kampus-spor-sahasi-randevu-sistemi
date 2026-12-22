from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..auth import require_student
from ..config import settings
from ..database import get_db
from ..models import ACTIVE_STATUSES, BlockedSlot, Field, Reservation, User
from ..schemas import ReservationCreate, ReservationOut
from ..services import (
    add_minutes,
    iter_slot_starts,
    now_local,
    overlaps,
    reservation_out,
    slot_dt,
    week_bounds,
)

router = APIRouter(prefix="/api/reservations", tags=["Randevular"])

SLOT_TAKEN = "Bu saat dilimi az önce başka bir kullanıcı tarafından alındı. Lütfen başka bir saat seçin."


@router.post("", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def create_reservation(
    data: ReservationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_student),
):
    # Saha satırını paylaşımlı kilitle: eşzamanlı randevular birbirini engellemez,
    # ama aynı anda saha kapatma (blocked_slot) işlemi araya giremez.
    field = db.scalar(select(Field).where(Field.id == data.field_id).with_for_update(read=True))
    if field is None or not field.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saha bulunamadı veya kullanıma kapalı.")

    if data.start_time not in set(iter_slot_starts(field)):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Seçilen saat sahanın çalışma saatleri ({field.open_hour:%H:%M}-{field.close_hour:%H:%M}) dışında.",
        )
    end_time = add_minutes(data.start_time, settings.slot_minutes)

    now = now_local()
    if slot_dt(data.date, data.start_time) <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Geçmiş bir tarih/saat için randevu oluşturulamaz.")
    if data.date > now.date() + timedelta(days=settings.max_days_ahead):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"En fazla {settings.max_days_ahead} gün sonrası için randevu alınabilir.",
        )

    blocked = db.scalars(
        select(BlockedSlot).where(BlockedSlot.field_id == field.id, BlockedSlot.date == data.date)
    ).all()
    for b in blocked:
        if overlaps(data.start_time, end_time, b.start_time, b.end_time):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, f"Bu saat dilimi kapalıdır: {b.reason}"
            )

    # Kullanıcı satırını kilitle: aynı öğrencinin paralel istekleri haftalık limiti aşamaz.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())

    week_start, week_end = week_bounds(data.date)
    active_in_week = db.scalar(
        select(func.count(Reservation.id)).where(
            Reservation.user_id == user.id,
            Reservation.status.in_(ACTIVE_STATUSES),
            Reservation.date.between(week_start, week_end),
        )
    )
    if active_in_week >= settings.max_active_per_week:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Aynı hafta içinde en fazla {settings.max_active_per_week} aktif randevunuz olabilir "
            f"({week_start:%d.%m.%Y} - {week_end:%d.%m.%Y}).",
        )

    same_time = db.scalar(
        select(Reservation.id).where(
            Reservation.user_id == user.id,
            Reservation.date == data.date,
            Reservation.start_time == data.start_time,
            Reservation.status.in_(ACTIVE_STATUSES),
        )
    )
    if same_time:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aynı saatte başka bir sahada zaten randevunuz var.")

    taken = db.scalar(
        select(Reservation.id).where(
            Reservation.field_id == field.id,
            Reservation.date == data.date,
            Reservation.start_time == data.start_time,
            Reservation.status.in_(ACTIVE_STATUSES),
        )
    )
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, SLOT_TAKEN)

    res = Reservation(
        user_id=user.id,
        field_id=field.id,
        date=data.date,
        start_time=data.start_time,
        end_time=end_time,
        status="pending",
        note=(data.note or "").strip() or None,
    )
    db.add(res)
    try:
        db.commit()  # Son savunma hattı: partial unique index
    except IntegrityError as exc:
        db.rollback()
        if "uq_reservations_active_slot" in str(exc.orig):
            raise HTTPException(status.HTTP_409_CONFLICT, SLOT_TAKEN)
        raise
    db.refresh(res)
    return reservation_out(res)


@router.get("/my", response_model=list[ReservationOut])
def my_reservations(db: Session = Depends(get_db), user: User = Depends(require_student)):
    rows = db.scalars(
        select(Reservation)
        .options(joinedload(Reservation.field))
        .where(Reservation.user_id == user.id)
        .order_by(Reservation.date.desc(), Reservation.start_time.desc())
    ).all()
    return [reservation_out(r) for r in rows]


@router.patch("/{reservation_id}/cancel", response_model=ReservationOut)
def cancel_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_student),
):
    res = db.scalar(
        select(Reservation).where(Reservation.id == reservation_id).with_for_update()
    )
    if res is None or res.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Randevu bulunamadı.")
    if res.status not in ACTIVE_STATUSES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Yalnızca bekleyen veya onaylı randevular iptal edilebilir.")

    remaining = slot_dt(res.date, res.start_time) - now_local()
    if remaining < timedelta(hours=settings.cancel_min_hours):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Maç saatine {settings.cancel_min_hours} saatten az kaldığı için randevu iptal edilemez. "
            "Lütfen SKS Daire Başkanlığı ile iletişime geçin.",
        )
    res.status = "cancelled"
    db.commit()
    db.refresh(res)
    return reservation_out(res)

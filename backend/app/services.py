"""Ortak zaman yardımcıları ve slot hesaplama mantığı."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import ACTIVE_STATUSES, BlockedSlot, Field, Reservation, User
from .schemas import ReservationOut, SlotOut


def now_local() -> datetime:
    return datetime.now(settings.tz)


def slot_dt(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=settings.tz)


def add_minutes(t: time, minutes: int) -> time:
    return (datetime.combine(date.min, t) + timedelta(minutes=minutes)).time()


def week_bounds(d: date) -> tuple[date, date]:
    """Pazartesi-Pazar haftası."""
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def iter_slot_starts(field: Field):
    step = settings.slot_minutes
    cur = datetime.combine(date.min, field.open_hour)
    end = datetime.combine(date.min, field.close_hour)
    while cur + timedelta(minutes=step) <= end:
        yield cur.time()
        cur += timedelta(minutes=step)


def slot_count(field: Field) -> int:
    return sum(1 for _ in iter_slot_starts(field))


def overlaps(a_start: time, a_end: time, b_start: time, b_end: time) -> bool:
    return a_start < b_end and a_end > b_start


def can_cancel(res: Reservation) -> bool:
    if res.status not in ACTIVE_STATUSES:
        return False
    return slot_dt(res.date, res.start_time) - now_local() >= timedelta(
        hours=settings.cancel_min_hours
    )


def reservation_out(res: Reservation, include_user: bool = False) -> ReservationOut:
    out = ReservationOut(
        id=res.id,
        user_id=res.user_id,
        field_id=res.field_id,
        field_name=res.field.name,
        date=res.date,
        start_time=res.start_time,
        end_time=res.end_time,
        status=res.status,
        note=res.note,
        admin_note=res.admin_note,
        created_at=res.created_at,
        can_cancel=can_cancel(res),
    )
    if include_user:
        out.user_full_name = res.user.full_name
        out.user_email = res.user.email
        out.student_number = res.user.student_number
    return out


def compute_slots(db: Session, field: Field, d: date, viewer: User | None) -> list[SlotOut]:
    reservations = db.scalars(
        select(Reservation).where(
            Reservation.field_id == field.id,
            Reservation.date == d,
            Reservation.status.in_(ACTIVE_STATUSES),
        )
    ).all()
    by_start = {r.start_time: r for r in reservations}
    blocks = db.scalars(
        select(BlockedSlot).where(BlockedSlot.field_id == field.id, BlockedSlot.date == d)
    ).all()
    now = now_local()

    slots: list[SlotOut] = []
    for start in iter_slot_starts(field):
        end = add_minutes(start, settings.slot_minutes)
        block = next((b for b in blocks if overlaps(start, end, b.start_time, b.end_time)), None)
        res = by_start.get(start)
        is_mine = bool(res and viewer and res.user_id == viewer.id)

        if block:
            status, reason = "blocked", block.reason
        elif res:
            status, reason = res.status, None
        elif slot_dt(d, start) <= now:
            status, reason = "past", None
        else:
            status, reason = "available", None
        slots.append(
            SlotOut(start_time=start, end_time=end, status=status, is_mine=is_mine, reason=reason)
        )
    return slots

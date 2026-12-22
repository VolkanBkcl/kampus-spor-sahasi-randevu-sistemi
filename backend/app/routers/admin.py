from datetime import date as date_type, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..auth import require_admin
from ..config import settings
from ..database import get_db
from ..models import ACTIVE_STATUSES, BlockedSlot, Field, Reservation, User
from ..schemas import (
    BlockedSlotCreate,
    BlockedSlotCreated,
    BlockedSlotOut,
    DailyStat,
    FieldWeeklyStat,
    RejectIn,
    ReservationOut,
    StatsOut,
)
from ..services import (
    add_minutes,
    iter_slot_starts,
    now_local,
    overlaps,
    reservation_out,
    slot_count,
    slot_dt,
    week_bounds,
)

router = APIRouter(prefix="/api/admin", tags=["SKS Yönetim"], dependencies=[Depends(require_admin)])


def _blocked_out(b: BlockedSlot) -> BlockedSlotOut:
    return BlockedSlotOut(
        id=b.id, field_id=b.field_id, field_name=b.field.name, date=b.date,
        start_time=b.start_time, end_time=b.end_time, reason=b.reason,
        created_by=b.created_by, created_at=b.created_at,
    )


def _get_locked(db: Session, reservation_id: int) -> Reservation:
    res = db.scalar(select(Reservation).where(Reservation.id == reservation_id).with_for_update())
    if res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Randevu bulunamadı.")
    return res


# ---------- Randevu yönetimi ----------
@router.get("/reservations", response_model=list[ReservationOut])
def list_reservations(
    status_: Literal["pending", "approved", "rejected", "cancelled"] | None = Query(None, alias="status"),
    field_id: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    limit: int = Query(200, le=1000),
    db: Session = Depends(get_db),
):
    q = select(Reservation).options(joinedload(Reservation.field), joinedload(Reservation.user))
    if status_:
        q = q.where(Reservation.status == status_)
    if field_id:
        q = q.where(Reservation.field_id == field_id)
    if date_from:
        q = q.where(Reservation.date >= date_from)
    if date_to:
        q = q.where(Reservation.date <= date_to)
    # Bekleyenler: en yakın maç önce; diğerleri: en yeni önce
    if status_ == "pending":
        q = q.order_by(Reservation.date, Reservation.start_time)
    else:
        q = q.order_by(Reservation.date.desc(), Reservation.start_time.desc())
    rows = db.scalars(q.limit(limit)).all()
    return [reservation_out(r, include_user=True) for r in rows]


@router.patch("/reservations/{reservation_id}/approve", response_model=ReservationOut)
def approve(reservation_id: int, db: Session = Depends(get_db)):
    res = _get_locked(db, reservation_id)
    if res.status != "pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Yalnızca onay bekleyen randevular onaylanabilir.")
    if slot_dt(res.date, res.start_time) <= now_local():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Saati geçmiş bir randevu onaylanamaz.")
    res.status = "approved"
    res.admin_note = None
    db.commit()
    return reservation_out(res, include_user=True)


@router.patch("/reservations/{reservation_id}/reject", response_model=ReservationOut)
def reject(reservation_id: int, data: RejectIn, db: Session = Depends(get_db)):
    res = _get_locked(db, reservation_id)
    if res.status not in ACTIVE_STATUSES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Yalnızca bekleyen veya onaylı randevular reddedilebilir.")
    res.status = "rejected"
    res.admin_note = data.reason
    db.commit()
    return reservation_out(res, include_user=True)


# ---------- Saha kapatma ----------
@router.get("/blocked-slots", response_model=list[BlockedSlotOut])
def list_blocked(
    include_past: bool = False,
    db: Session = Depends(get_db),
):
    q = select(BlockedSlot).options(joinedload(BlockedSlot.field))
    if not include_past:
        q = q.where(BlockedSlot.date >= now_local().date())
    rows = db.scalars(q.order_by(BlockedSlot.date, BlockedSlot.start_time)).all()
    return [_blocked_out(b) for b in rows]


@router.post("/blocked-slots", response_model=BlockedSlotCreated, status_code=status.HTTP_201_CREATED)
def create_blocked(
    data: BlockedSlotCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if data.end_time <= data.start_time:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Bitiş saati başlangıç saatinden sonra olmalıdır.")
    # Saha satırını özel kilitle: kapatma sırasında yeni randevu oluşamaz.
    field = db.scalar(select(Field).where(Field.id == data.field_id).with_for_update())
    if field is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saha bulunamadı.")
    if data.start_time < field.open_hour or data.end_time > field.close_hour:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Kapatma aralığı sahanın çalışma saatleri ({field.open_hour:%H:%M}-{field.close_hour:%H:%M}) içinde olmalıdır.",
        )
    if data.date < now_local().date():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Geçmiş bir tarih kapatılamaz.")

    block = BlockedSlot(
        field_id=field.id, date=data.date, start_time=data.start_time,
        end_time=data.end_time, reason=data.reason.strip(), created_by=admin.id,
    )
    db.add(block)

    # Çakışan aktif randevuları gerekçesiyle otomatik reddet
    conflicts = db.scalars(
        select(Reservation).where(
            Reservation.field_id == field.id,
            Reservation.date == data.date,
            Reservation.status.in_(ACTIVE_STATUSES),
        ).with_for_update()
    ).all()
    rejected = 0
    for r in conflicts:
        if overlaps(r.start_time, r.end_time, data.start_time, data.end_time):
            r.status = "rejected"
            r.admin_note = f"Saha kapatıldı: {block.reason}"
            rejected += 1
    db.commit()
    db.refresh(block)
    return BlockedSlotCreated(**_blocked_out(block).model_dump(), auto_rejected=rejected)


@router.delete("/blocked-slots/{blocked_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_blocked(blocked_id: int, db: Session = Depends(get_db)):
    block = db.get(BlockedSlot, blocked_id)
    if block is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kapalı saat kaydı bulunamadı.")
    db.delete(block)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- İstatistik ----------
@router.get("/stats", response_model=StatsOut)
def stats(
    week_of: date_type | None = Query(None, description="Haftanın herhangi bir günü (varsayılan: bugün)"),
    db: Session = Depends(get_db),
):
    today = now_local().date()
    week_start, week_end = week_bounds(week_of or today)

    total_active = db.scalar(
        select(func.count(Reservation.id)).where(
            Reservation.status.in_(ACTIVE_STATUSES), Reservation.date >= today
        )
    )
    pending_count = db.scalar(
        select(func.count(Reservation.id)).where(
            Reservation.status == "pending", Reservation.date >= today
        )
    )
    approved_upcoming = db.scalar(
        select(func.count(Reservation.id)).where(
            Reservation.status == "approved", Reservation.date >= today
        )
    )

    counts = db.execute(
        select(Reservation.field_id, Reservation.status, func.count(Reservation.id))
        .where(
            Reservation.status.in_(ACTIVE_STATUSES),
            Reservation.date.between(week_start, week_end),
        )
        .group_by(Reservation.field_id, Reservation.status)
    ).all()
    count_map = {(f, s): c for f, s, c in counts}

    blocks = db.scalars(
        select(BlockedSlot).where(BlockedSlot.date.between(week_start, week_end))
    ).all()

    fields = db.scalars(select(Field).where(Field.is_active.is_(True)).order_by(Field.id)).all()
    field_stats: list[FieldWeeklyStat] = []
    sum_used = sum_capacity = 0
    for f in fields:
        total = slot_count(f) * 7
        blocked = 0
        for b in (b for b in blocks if b.field_id == f.id):
            blocked += sum(
                1 for s in iter_slot_starts(f)
                if overlaps(s, add_minutes(s, settings.slot_minutes), b.start_time, b.end_time)
            )
        approved = count_map.get((f.id, "approved"), 0)
        pending = count_map.get((f.id, "pending"), 0)
        usable = max(total - blocked, 0)
        rate = round((approved + pending) / usable * 100, 1) if usable else 0.0
        sum_used += approved + pending
        sum_capacity += usable
        field_stats.append(FieldWeeklyStat(
            field_id=f.id, field_name=f.name, total_slots=total, blocked_slots=blocked,
            approved=approved, pending=pending, occupancy_rate=rate,
        ))

    daily_rows = db.execute(
        select(Reservation.date, Reservation.status, func.count(Reservation.id))
        .where(
            Reservation.status.in_(ACTIVE_STATUSES),
            Reservation.date.between(week_start, week_end),
        )
        .group_by(Reservation.date, Reservation.status)
    ).all()
    daily_map = {(d, s): c for d, s, c in daily_rows}
    daily = [
        DailyStat(
            date=week_start + timedelta(days=i),
            approved=daily_map.get((week_start + timedelta(days=i), "approved"), 0),
            pending=daily_map.get((week_start + timedelta(days=i), "pending"), 0),
        )
        for i in range(7)
    ]

    return StatsOut(
        week_start=week_start, week_end=week_end,
        total_active_reservations=total_active, pending_count=pending_count,
        approved_upcoming=approved_upcoming,
        week_occupancy_rate=round(sum_used / sum_capacity * 100, 1) if sum_capacity else 0.0,
        fields=field_stats, daily=daily,
    )

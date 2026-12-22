from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_optional_user
from ..database import get_db
from ..models import Field, User
from ..schemas import FieldOut, FieldSlotsOut
from ..services import compute_slots

router = APIRouter(prefix="/api/fields", tags=["Sahalar"])


@router.get("", response_model=list[FieldOut])
def list_fields(db: Session = Depends(get_db)):
    return db.scalars(select(Field).where(Field.is_active.is_(True)).order_by(Field.id)).all()


@router.get("/{field_id}/slots", response_model=FieldSlotsOut)
def field_slots(
    field_id: int,
    date_: date = Query(alias="date", description="YYYY-MM-DD"),
    db: Session = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),
):
    field = db.get(Field, field_id)
    if field is None or not field.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saha bulunamadı.")
    return FieldSlotsOut(
        field=FieldOut.model_validate(field),
        date=date_,
        slots=compute_slots(db, field, date_, viewer),
    )

import re
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .config import settings

SlotStatus = Literal["available", "pending", "approved", "blocked", "past"]


# ---------- Auth ----------
class RegisterIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    student_number: str
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    kvkk_accepted: bool = False

    @field_validator("kvkk_accepted")
    @classmethod
    def _kvkk(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Kayıt için KVKK aydınlatma metnini okuduğunuzu onaylamanız gerekir.")
        return v

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Ad soyad en az 3 karakter olmalıdır.")
        return v

    @field_validator("student_number")
    @classmethod
    def _student_no(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"\d{6,12}", v):
            raise ValueError("Öğrenci numarası 6-12 haneli rakamlardan oluşmalıdır.")
        return v

    @field_validator("email")
    @classmethod
    def _domain(cls, v: str) -> str:
        v = v.lower()
        if not v.endswith("@" + settings.allowed_email_domain):
            raise ValueError(
                f"Yalnızca @{settings.allowed_email_domain} uzantılı e-posta ile kayıt olunabilir."
            )
        return v


class RegisterOut(BaseModel):
    message: str
    email: str
    # Yalnızca DEMO_MODE=true iken döner; gerçek kurulumda kod e-posta ile gider
    verification_code: str | None = None


class VerifyIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    student_number: str | None
    email: str
    role: str
    is_verified: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Fields ----------
class FieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    capacity: int
    open_hour: time
    close_hour: time
    is_active: bool


class SlotOut(BaseModel):
    start_time: time
    end_time: time
    status: SlotStatus
    is_mine: bool = False
    reason: str | None = None  # kapalı slot gerekçesi


class FieldSlotsOut(BaseModel):
    field: FieldOut
    date: date
    slots: list[SlotOut]


# ---------- Reservations ----------
class ReservationCreate(BaseModel):
    field_id: int
    date: date
    start_time: time
    note: str | None = Field(default=None, max_length=500)

    @field_validator("start_time")
    @classmethod
    def _on_the_hour(cls, v: time) -> time:
        if v.minute != 0 or v.second != 0 or v.microsecond != 0:
            raise ValueError("Başlangıç saati tam saat olmalıdır (ör. 18:00).")
        return v


class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    field_id: int
    field_name: str
    date: date
    start_time: time
    end_time: time
    status: str
    note: str | None
    admin_note: str | None
    created_at: datetime
    can_cancel: bool = False
    user_full_name: str | None = None
    user_email: str | None = None
    student_number: str | None = None


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Ret gerekçesi en az 3 karakter olmalıdır.")
        return v


# ---------- Admin ----------
class BlockedSlotCreate(BaseModel):
    field_id: int
    date: date
    start_time: time
    end_time: time
    reason: str = Field(min_length=3, max_length=255)

    @field_validator("start_time", "end_time")
    @classmethod
    def _on_the_hour(cls, v: time) -> time:
        if v.minute != 0 or v.second != 0:
            raise ValueError("Saatler tam saat olmalıdır (ör. 14:00).")
        return v


class BlockedSlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_id: int
    field_name: str
    date: date
    start_time: time
    end_time: time
    reason: str
    created_by: int | None
    created_at: datetime


class BlockedSlotCreated(BlockedSlotOut):
    auto_rejected: int = 0


class FieldWeeklyStat(BaseModel):
    field_id: int
    field_name: str
    total_slots: int
    blocked_slots: int
    approved: int
    pending: int
    occupancy_rate: float  # (approved + pending) / (total - blocked) * 100


class DailyStat(BaseModel):
    date: date
    approved: int
    pending: int


class StatsOut(BaseModel):
    week_start: date
    week_end: date
    total_active_reservations: int
    pending_count: int
    approved_upcoming: int
    week_occupancy_rate: float
    fields: list[FieldWeeklyStat]
    daily: list[DailyStat]

from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import settings
from .database import Base

ROLES = ("student", "admin")
FIELD_TYPES = ("futbol", "basketbol", "voleybol", "tenis", "plaj_voleybolu", "halisaha")
RES_STATUSES = ("pending", "approved", "rejected", "cancelled")
ACTIVE_STATUSES = ("pending", "approved")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="ck_users_role"),
        CheckConstraint(
            f"email LIKE '%@{settings.allowed_email_domain}'", name="ck_users_email_domain"
        ),
        CheckConstraint(
            "role = 'admin' OR student_number IS NOT NULL", name="ck_users_student_number"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    student_number: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, server_default="student")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # MVP: SMTP yerine simüle edilen e-posta doğrulama kodu
    verification_code: Mapped[str | None] = mapped_column(String(6), nullable=True)
    verification_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    reservations: Mapped[list["Reservation"]] = relationship(
        back_populates="user", foreign_keys="Reservation.user_id"
    )


class Field(Base):
    __tablename__ = "fields"
    __table_args__ = (
        CheckConstraint(_in("type", FIELD_TYPES), name="ck_fields_type"),
        CheckConstraint("close_hour > open_hour", name="ck_fields_hours"),
        CheckConstraint("capacity > 0", name="ck_fields_capacity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    open_hour: Mapped[time] = mapped_column(Time, nullable=False)
    close_hour: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint(_in("status", RES_STATUSES), name="ck_reservations_status"),
        CheckConstraint("end_time > start_time", name="ck_reservations_time_order"),
        # KRİTİK: aynı saha + tarih + başlangıç saati için yalnızca 1 aktif kayıt
        Index(
            "uq_reservations_active_slot",
            "field_id",
            "date",
            "start_time",
            unique=True,
            postgresql_where=text("status IN ('pending', 'approved')"),
        ),
        Index("ix_reservations_user_date", "user_id", "date"),
        Index("ix_reservations_field_date", "field_id", "date"),
        Index("ix_reservations_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="RESTRICT"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="pending")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="reservations", foreign_keys=[user_id])
    field: Mapped[Field] = relationship()


class BlockedSlot(Base):
    __tablename__ = "blocked_slots"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_blocked_time_order"),
        Index("ix_blocked_field_date", "field_id", "date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    field: Mapped[Field] = relationship()

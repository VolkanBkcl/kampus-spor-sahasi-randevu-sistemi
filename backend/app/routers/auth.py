import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import create_access_token, get_current_user, hash_password, verify_password
from ..database import get_db
from ..models import User
from ..schemas import LoginIn, RegisterIn, RegisterOut, TokenOut, UserOut, VerifyIn

router = APIRouter(prefix="/api/auth", tags=["Auth"])
log = logging.getLogger("uvicorn.error")


def _new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    existing = db.scalar(
        select(User).where(
            or_(User.email == data.email, User.student_number == data.student_number)
        )
    )
    code = _new_code()
    if existing:
        # Doğrulanmamış aynı e-posta ile tekrar kayıt: bilgileri güncelle, yeni kod üret
        if existing.email == data.email and not existing.is_verified:
            existing.full_name = data.full_name
            existing.student_number = data.student_number
            existing.password_hash = hash_password(data.password)
            existing.verification_code = code
            user = existing
        elif existing.email == data.email:
            raise HTTPException(status.HTTP_409_CONFLICT, "Bu e-posta adresi zaten kayıtlı.")
        else:
            raise HTTPException(status.HTTP_409_CONFLICT, "Bu öğrenci numarası zaten kayıtlı.")
    else:
        user = User(
            full_name=data.full_name,
            student_number=data.student_number,
            email=data.email,
            password_hash=hash_password(data.password),
            role="student",
            is_verified=False,
            verification_code=code,
        )
        db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Bu e-posta veya öğrenci numarası zaten kayıtlı.")

    # SMTP simülasyonu
    log.info("[E-POSTA SİMÜLASYONU] %s adresine doğrulama kodu: %s", user.email, code)
    return RegisterOut(
        message="Kayıt alındı. E-postanıza gönderilen 6 haneli kodla hesabınızı doğrulayın.",
        email=user.email,
        verification_code=code,
    )


@router.post("/verify", response_model=TokenOut)
def verify_email(data: VerifyIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bu e-posta ile kayıtlı kullanıcı yok.")
    if user.is_verified:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hesap zaten doğrulanmış, giriş yapabilirsiniz.")
    if not user.verification_code or not secrets.compare_digest(user.verification_code, data.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Doğrulama kodu hatalı.")
    user.is_verified = True
    user.verification_code = None
    db.commit()
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-posta veya şifre hatalı.")
    if not user.is_verified:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "E-posta adresiniz doğrulanmamış. Lütfen doğrulama kodunu girin.",
        )
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user

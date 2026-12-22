import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import ratelimit
from ..auth import create_access_token, get_current_user, hash_password, verify_password
from ..config import settings
from ..database import get_db
from ..mailer import send_verification_email
from ..models import User
from ..schemas import LoginIn, RegisterIn, RegisterOut, TokenOut, UserOut, VerifyIn

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    if not settings.demo_mode and not settings.smtp_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "E-posta servisi yapılandırılmadığı için şu anda kayıt alınamıyor. Lütfen SKS ile iletişime geçin.",
        )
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
            existing.verification_attempts = 0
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

    background.add_task(send_verification_email, user.email, user.full_name, code)
    return RegisterOut(
        message="Kayıt alındı. E-postanıza gönderilen 6 haneli kodla hesabınızı doğrulayın.",
        email=user.email,
        verification_code=code if settings.demo_mode else None,
    )


@router.post("/verify", response_model=TokenOut)
def verify_email(data: VerifyIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()).with_for_update())
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bu e-posta ile kayıtlı kullanıcı yok.")
    if user.is_verified:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hesap zaten doğrulanmış, giriş yapabilirsiniz.")
    if not user.verification_code:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Doğrulama kodunun süresi doldu. Lütfen aynı bilgilerle tekrar kayıt olarak yeni kod alın.",
        )
    if not secrets.compare_digest(user.verification_code, data.code):
        user.verification_attempts += 1
        remaining = settings.verify_max_attempts - user.verification_attempts
        if remaining <= 0:
            user.verification_code = None  # kaba kuvvet denemelerine karşı kodu geçersiz kıl
            db.commit()
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Çok fazla hatalı deneme yapıldı. Lütfen tekrar kayıt olarak yeni kod alın.",
            )
        db.commit()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Doğrulama kodu hatalı. Kalan deneme hakkı: {remaining}."
        )
    user.is_verified = True
    user.verification_code = None
    user.verification_attempts = 0
    db.commit()
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = data.email.lower()
    keys = (f"email:{email}", f"ip:{request.client.host if request.client else '-'}")
    # Kampüste birçok öğrenci aynı NAT IP'sini paylaşabilir: IP sınırı daha geniş tutulur
    if ratelimit.is_locked(keys[0]) or ratelimit.is_locked(keys[1], settings.login_max_failures * 5):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Çok fazla hatalı giriş denemesi. Lütfen {settings.login_lock_minutes} dakika sonra tekrar deneyin.",
        )
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(data.password, user.password_hash):
        for k in keys:
            ratelimit.record_failure(k)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-posta veya şifre hatalı.")
    ratelimit.reset(keys[0])
    if not user.is_verified:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "E-posta adresiniz doğrulanmamış. Lütfen doğrulama kodunu girin.",
        )
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user

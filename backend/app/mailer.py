"""Doğrulama e-postası gönderimi (SMTP). SMTP yoksa yalnızca loglanır."""
import logging
import smtplib
from email.message import EmailMessage

from .config import settings

log = logging.getLogger("uvicorn.error")


def send_verification_email(to: str, full_name: str, code: str) -> None:
    if settings.demo_mode:
        log.info("[E-POSTA SİMÜLASYONU] %s adresine doğrulama kodu: %s", to, code)
    if not settings.smtp_enabled:
        return

    msg = EmailMessage()
    msg["Subject"] = "Fırat Üniversitesi Saha Randevu - Doğrulama Kodu"
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(
        f"Merhaba {full_name},\n\n"
        f"Kampüs Spor Sahası Randevu Sistemi doğrulama kodunuz: {code}\n\n"
        "Bu kaydı siz yapmadıysanız bu e-postayı dikkate almayınız.\n\n"
        "Fırat Üniversitesi SKS Daire Başkanlığı"
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
        log.info("Doğrulama e-postası gönderildi: %s", to)
    except (smtplib.SMTPException, OSError):
        log.exception("Doğrulama e-postası gönderilemedi: %s", to)

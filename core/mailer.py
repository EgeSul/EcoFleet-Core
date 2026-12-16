import smtplib
from email.message import EmailMessage

from loguru import logger

from core import config as app_config


def send_password_reset(to_email: str, username: str, link: str) -> bool:
    """Parola sıfırlama bağlantısını gönderir.

    SMTP yapılandırılmışsa e-posta gönderilir. Yapılandırılmamışsa: geliştirmede bağlantı yalnızca sunucu
    loguna yazılır (True); üretimde hiçbir kanal yoksa gönderim başarısız sayılır (False).
    """
    if app_config.SMTP_HOST:
        message = EmailMessage()
        message["Subject"] = "EcoFleet parola sıfırlama"
        message["From"] = app_config.SMTP_FROM or app_config.SMTP_USER
        message["To"] = to_email
        message.set_content(
            f"Merhaba {username},\n\nParolanızı sıfırlamak için bağlantı:\n{link}\n\n"
            f"Bağlantı {app_config.RESET_TOKEN_MINUTES} dakika geçerlidir. Bu isteği siz yapmadıysanız yok sayın."
        )
        try:
            with smtplib.SMTP(app_config.SMTP_HOST, app_config.SMTP_PORT, timeout=10) as smtp:
                smtp.starttls()
                if app_config.SMTP_USER:
                    smtp.login(app_config.SMTP_USER, app_config.SMTP_PASSWORD)
                smtp.send_message(message)
            return True
        except (smtplib.SMTPException, OSError) as exc:
            logger.error(f"Parola sıfırlama e-postası gönderilemedi: {exc.__class__.__name__}")
            return False
    if app_config.ECOFLEET_ENV == "production":
        logger.error("Parola sıfırlama gönderilemedi: üretimde SMTP yapılandırılmamış.")
        return False
    # Yalnızca geliştirme: bağlantı loga yazılır (üretimde bu dal çalışmaz)
    logger.warning(f"[GELİŞTİRME] Parola sıfırlama bağlantısı ({username}): {link}")
    return True

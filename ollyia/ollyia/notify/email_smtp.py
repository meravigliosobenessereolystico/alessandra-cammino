"""Invio avvisi via email attraverso un server SMTP (es. Gmail con password app)."""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage

from ollyia.config import Config

log = logging.getLogger(__name__)


def invia(config: Config, oggetto: str, corpo: str) -> bool:
    impostazioni = config.notifiche
    utente = os.environ.get(impostazioni.smtp_utente_env, "").strip()
    password = os.environ.get(impostazioni.smtp_password_env, "").strip()

    if not (impostazioni.smtp_host and utente and password and impostazioni.email_destinatario):
        log.warning("email attiva ma configurazione SMTP incompleta")
        return False

    messaggio = EmailMessage()
    messaggio["Subject"] = oggetto
    messaggio["From"] = impostazioni.email_mittente or utente
    messaggio["To"] = impostazioni.email_destinatario
    messaggio.set_content(corpo)

    try:
        with smtplib.SMTP(impostazioni.smtp_host, impostazioni.smtp_porta, timeout=30) as server:
            server.starttls()
            server.login(utente, password)
            server.send_message(messaggio)
    except (smtplib.SMTPException, OSError) as exc:
        log.error("invio email fallito: %s", exc)
        return False
    return True

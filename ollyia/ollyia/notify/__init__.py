"""Canali di invio degli avvisi."""

from __future__ import annotations

import logging

from ollyia.config import Config

log = logging.getLogger(__name__)


def invia(config: Config, titolo: str, corpo_markdown: str, corpo_html: str = "") -> list[str]:
    """Invia il messaggio su tutti i canali attivi. Restituisce i canali riusciti."""
    from ollyia.notify import email_smtp, telegram

    riusciti: list[str] = []

    if config.notifiche.telegram_attivo:
        if telegram.invia(config, f"*{titolo}*\n\n{corpo_markdown}"):
            riusciti.append("telegram")

    if config.notifiche.email_attivo:
        if email_smtp.invia(config, titolo, corpo_html or corpo_markdown):
            riusciti.append("email")

    if not riusciti:
        log.info("nessun canale di notifica attivo o riuscito: stampo a schermo")
        print(f"\n=== {titolo} ===\n{corpo_markdown}\n")

    return riusciti

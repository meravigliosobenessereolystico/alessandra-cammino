"""Invio avvisi via bot Telegram.

Le credenziali arrivano da variabili d'ambiente, mai dal file di configurazione:
cosi' il config puo' stare su GitHub senza esporre nulla.
"""

from __future__ import annotations

import logging
import os

from ollyia.config import Config
from ollyia.http import FetchError, post_json

log = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/sendMessage"
LIMITE_MESSAGGIO = 4000  # Telegram taglia a 4096: lasciamo margine.


def credenziali(config: Config) -> tuple[str, str] | None:
    token = os.environ.get(config.notifiche.telegram_token_env, "").strip()
    chat = os.environ.get(config.notifiche.telegram_chat_env, "").strip()
    if not token or not chat:
        log.warning(
            "Telegram attivo ma mancano %s / %s tra le variabili d'ambiente",
            config.notifiche.telegram_token_env,
            config.notifiche.telegram_chat_env,
        )
        return None
    return token, chat


def _spezza(testo: str) -> list[str]:
    """Divide i messaggi lunghi rispettando le righe."""
    if len(testo) <= LIMITE_MESSAGGIO:
        return [testo]
    pezzi: list[str] = []
    corrente = ""
    for riga in testo.splitlines(keepends=True):
        if len(corrente) + len(riga) > LIMITE_MESSAGGIO:
            pezzi.append(corrente)
            corrente = ""
        corrente += riga
    if corrente:
        pezzi.append(corrente)
    return pezzi


def invia(config: Config, testo: str) -> bool:
    """Invia il testo in formato Markdown. Restituisce True se tutto e' partito."""
    creds = credenziali(config)
    if not creds:
        return False
    token, chat = creds

    for pezzo in _spezza(testo):
        messaggio = {
            "chat_id": chat,
            "text": pezzo,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
        }
        try:
            post_json(API.format(token=token), messaggio)
        except FetchError as exc:
            # Il Markdown di Telegram rifiuta '_' e '*' spaiati, comuni negli
            # indirizzi delle notizie: meglio un messaggio senza grassetti che nessuno.
            if "parse" not in str(exc).lower() and "entit" not in str(exc).lower():
                log.error("invio Telegram fallito: %s", exc)
                return False
            log.warning("Markdown rifiutato da Telegram, reinvio in testo semplice")
            messaggio.pop("parse_mode")
            try:
                post_json(API.format(token=token), messaggio)
            except FetchError as exc_semplice:
                log.error("invio Telegram fallito anche in testo semplice: %s", exc_semplice)
                return False
    return True

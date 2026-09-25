"""Allarmi di prezzo: livelli scelti dall'utente, controllati a ogni scansione.

Due modi:
  tocco                 il prezzo attuale raggiunge il livello
  chiusura_settimanale  la settimana chiusa (domenica, ora UTC) finisce oltre il livello

Un allarme "tocco" scatta una volta sola e si riarma quando il prezzo torna
dall'altra parte del livello con un margine (isteresi), cosi' un prezzo che
oscilla attorno al livello non manda un messaggio a ogni scansione.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ollyia.config import Allarme, Config
from ollyia.formato import prezzo as fmt
from ollyia.http import FetchError
from ollyia.sources import crypto, stocks

log = logging.getLogger(__name__)

# Il prezzo deve allontanarsi del 2% dal livello prima che l'allarme si riarmi.
ISTERESI = 0.02


@dataclass
class EsitoAllarme:
    allarme: Allarme
    nome: str
    prezzo_attuale: float | None = None
    valore: float | None = None  # il numero confrontato col livello
    riferimento: str = ""  # a cosa si riferisce `valore`
    scattato: bool = False
    riarmabile: bool = False
    chiave: str = ""
    errore: str = ""

    @property
    def distanza(self) -> float | None:
        """Quanto manca al livello, in percentuale del prezzo attuale."""
        if not self.prezzo_attuale:
            return None
        return (self.allarme.prezzo / self.prezzo_attuale - 1) * 100

    @property
    def titolo(self) -> str:
        a = self.allarme
        if a.modo == "chiusura_settimanale":
            verso = "sopra" if a.direzione == "sopra" else "sotto"
            return (f"🔔 {self.nome}: la settimana ha chiuso a {fmt(self.valore, '$')}, "
                    f"{verso} {fmt(a.prezzo, '$')}")
        verbo = "salito" if a.direzione == "sopra" else "sceso"
        return f"🔔 {self.nome} {verbo} a {fmt(self.valore, '$')}: livello {fmt(a.prezzo, '$')} raggiunto"


def chiusura_settimanale_da_punti(punti: list[tuple[float, float]]) -> tuple[date, float] | None:
    """Chiusura dell'ultima settimana completa, dai punti grezzi di CoinGecko.

    Il punto delle 00:00 UTC di lunedi' e' il prezzo con cui si e' chiusa la
    domenica. L'ultimo punto della lista e' il prezzo in tempo reale e non conta.
    """
    if len(punti) < 2:
        return None
    ultimo = punti[-1][0]
    scelto = None
    for ms, valore in punti:
        if ms >= ultimo:
            continue
        momento = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        if momento.weekday() == 0 and momento.hour == 0 and momento.minute < 30:
            scelto = (momento.date() - timedelta(days=1), valore)
    return scelto


def chiusura_settimanale_da_serie(date_iso: list[str], chiusure: list[float],
                                  oggi: date | None = None) -> tuple[date, float] | None:
    """Per le azioni: ultima chiusura giornaliera prima del lunedi' della settimana in corso."""
    oggi = oggi or datetime.now(timezone.utc).date()
    lunedi = (oggi - timedelta(days=oggi.weekday())).isoformat()
    scelto = None
    for giorno, chiusura in zip(date_iso, chiusure):
        if giorno < lunedi:
            scelto = (date.fromisoformat(giorno), chiusura)
    return scelto


def _chiave(allarme: Allarme, settimana: date | None = None) -> str:
    base = f"allarme:{allarme.id.lower()}:{allarme.direzione}:{allarme.prezzo:g}:{allarme.modo}"
    # Per la chiusura settimanale un messaggio per settimana: ogni chiusura e' un fatto nuovo.
    return f"{base}:{settimana.isoformat()}" if settimana else base


def _oltre(valore: float, allarme: Allarme) -> bool:
    return valore >= allarme.prezzo if allarme.direzione == "sopra" else valore <= allarme.prezzo


def _lontano_abbastanza(valore: float, allarme: Allarme) -> bool:
    """Il prezzo e' tornato dall'altra parte con margine: l'allarme si puo' riarmare."""
    if allarme.direzione == "sopra":
        return valore < allarme.prezzo * (1 - ISTERESI)
    return valore > allarme.prezzo * (1 + ISTERESI)


def valuta(config: Config, cache_dir: Path | None = None) -> list[EsitoAllarme]:
    """Controlla tutti gli allarmi configurati. Una fonte giu' non ferma le altre."""
    if not config.allarmi:
        return []

    nomi = {a.id.lower(): a.nome for a in config.asset}
    ids_cripto = sorted({a.id for a in config.allarmi if a.tipo == "cripto"})

    # Prezzo attuale delle cripto con una sola richiesta e cache di 5 minuti:
    # la serie storica ha cache di un'ora, troppo lenta per un allarme.
    istantanea: dict[str, dict] = {}
    if ids_cripto:
        try:
            istantanea = crypto.istantanea_mercato(ids_cripto, cache_dir=cache_dir)
        except FetchError as exc:
            log.warning("prezzi istantanei non disponibili: %s", exc)

    # Piu' allarmi sullo stesso asset condividono i dati: una sola richiesta,
    # e se fallisce non la si ripete per ogni livello.
    memoria: dict[tuple[str, str], object] = {}
    esiti: list[EsitoAllarme] = []
    for allarme in config.allarmi:
        esito = EsitoAllarme(allarme=allarme, nome=nomi.get(allarme.id.lower(), allarme.id))
        try:
            _controlla(esito, istantanea, cache_dir, memoria)
        except FetchError as exc:
            esito.errore = str(exc)
            log.error("allarme %s %s: dati non disponibili (%s)", allarme.id, allarme.prezzo, exc)
        esiti.append(esito)
    return esiti


def _una_volta(memoria: dict, chiave: tuple[str, str], funzione):
    """Esegue `funzione` una volta per chiave; ricorda anche l'errore."""
    if chiave not in memoria:
        try:
            memoria[chiave] = funzione()
        except FetchError as exc:
            memoria[chiave] = exc
    risultato = memoria[chiave]
    if isinstance(risultato, FetchError):
        raise risultato
    return risultato


def _controlla(esito: EsitoAllarme, istantanea: dict, cache_dir: Path | None,
               memoria: dict | None = None) -> None:
    allarme = esito.allarme
    settimana: tuple[date, float] | None = None

    if allarme.tipo == "cripto":
        attuale = (istantanea.get(allarme.id) or {}).get("current_price")
        if allarme.modo == "chiusura_settimanale" or attuale is None:
            punti = _una_volta(memoria if memoria is not None else {}, ("cripto", allarme.id),
                               lambda: crypto.punti_grezzi(allarme.id, cache_dir=cache_dir))
            if attuale is None and punti:
                attuale = punti[-1][1]
            settimana = chiusura_settimanale_da_punti(punti) if allarme.modo != "tocco" else None
    else:
        serie = _una_volta(memoria if memoria is not None else {}, ("azione", allarme.id),
                           lambda: stocks.serie_storica(allarme.id, esito.nome, cache_dir=cache_dir))
        attuale = serie.ultimo_prezzo
        settimana = (chiusura_settimanale_da_serie(serie.date, serie.chiusure)
                     if allarme.modo != "tocco" else None)

    esito.prezzo_attuale = float(attuale) if attuale is not None else None

    if allarme.modo == "tocco":
        if esito.prezzo_attuale is None:
            esito.errore = "prezzo attuale non disponibile"
            return
        esito.valore = esito.prezzo_attuale
        esito.riferimento = "prezzo attuale"
        esito.scattato = _oltre(esito.valore, allarme)
        esito.riarmabile = _lontano_abbastanza(esito.valore, allarme)
        esito.chiave = _chiave(allarme)
        return

    if not settimana:
        esito.errore = "chiusura settimanale non ancora disponibile"
        return
    fine_settimana, valore = settimana
    esito.valore = valore
    esito.riferimento = f"chiusura della settimana al {fine_settimana.strftime('%d/%m/%Y')}"
    esito.scattato = _oltre(valore, allarme)
    esito.chiave = _chiave(allarme, fine_settimana)

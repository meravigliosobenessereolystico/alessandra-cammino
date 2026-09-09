"""Dati azionari da fonti gratuite senza chiave API.

Fonte primaria: Stooq (CSV giornaliero, molto stabile).
Riserva:        Yahoo Finance (JSON), usata se Stooq non risponde.
"""

from __future__ import annotations

import csv
import io
import logging
from pathlib import Path

from ollyia.http import FetchError, fetch, fetch_json
from ollyia.sources import SerieStorica

log = logging.getLogger(__name__)

STOOQ_CSV = "https://stooq.com/q/d/l/"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"
TTL_STORICO = 1800


def _simbolo_stooq(ticker: str) -> str:
    """Stooq vuole il mercato nel simbolo: AAPL -> aapl.us, ENI.IT resta com'e'."""
    simbolo = ticker.strip().lower()
    return simbolo if "." in simbolo else f"{simbolo}.us"


def _da_stooq(ticker: str, nome: str, cache_dir: Path | None) -> SerieStorica:
    corpo = fetch(
        STOOQ_CSV,
        params={"s": _simbolo_stooq(ticker), "i": "d"},
        cache_dir=cache_dir,
        cache_ttl=TTL_STORICO,
    )
    if not corpo.strip() or corpo.strip().lower().startswith("no data"):
        raise FetchError(f"Stooq non ha dati per {ticker}")

    serie = SerieStorica(id=ticker.upper(), nome=nome, tipo="azione", fonte="Stooq")
    for riga in csv.DictReader(io.StringIO(corpo)):
        try:
            serie.date.append(riga["Date"])
            serie.aperture.append(float(riga["Open"]))
            serie.massimi.append(float(riga["High"]))
            serie.minimi.append(float(riga["Low"]))
            serie.chiusure.append(float(riga["Close"]))
            serie.volumi.append(float(riga.get("Volume") or 0))
        except (KeyError, TypeError, ValueError):
            # Righe incomplete capitano a fine file: le saltiamo senza rumore.
            continue
    if not serie.chiusure:
        raise FetchError(f"CSV Stooq vuoto o illeggibile per {ticker}")
    return serie


def _da_yahoo(ticker: str, nome: str, cache_dir: Path | None) -> SerieStorica:
    dati = fetch_json(
        f"{YAHOO_CHART}{ticker.upper()}",
        params={"range": "1y", "interval": "1d"},
        cache_dir=cache_dir,
        cache_ttl=TTL_STORICO,
    )
    try:
        risultato = dati["chart"]["result"][0]
        quote = risultato["indicators"]["quote"][0]
        timestamp = risultato["timestamp"]
    except (KeyError, IndexError, TypeError) as exc:
        raise FetchError(f"risposta Yahoo inattesa per {ticker}: {exc}") from exc

    from datetime import datetime, timezone

    serie = SerieStorica(
        id=ticker.upper(),
        nome=nome,
        tipo="azione",
        valuta=risultato.get("meta", {}).get("currency", "USD"),
        fonte="Yahoo Finance",
    )
    for i, ts in enumerate(timestamp):
        valori = [quote[c][i] for c in ("open", "high", "low", "close")]
        if any(v is None for v in valori):
            continue  # giorni di sospensione o festivi parziali
        serie.date.append(datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat())
        serie.aperture.append(float(valori[0]))
        serie.massimi.append(float(valori[1]))
        serie.minimi.append(float(valori[2]))
        serie.chiusure.append(float(valori[3]))
        serie.volumi.append(float(quote["volume"][i] or 0))
    if not serie.chiusure:
        raise FetchError(f"nessuna barra utilizzabile da Yahoo per {ticker}")
    return serie


def serie_storica(ticker: str, nome: str, *, cache_dir: Path | None = None) -> SerieStorica:
    """Scarica lo storico giornaliero di un'azione, con fonte di riserva."""
    try:
        return _da_stooq(ticker, nome, cache_dir)
    except FetchError as exc:
        log.warning("Stooq KO per %s (%s), provo Yahoo", ticker, exc)
        return _da_yahoo(ticker, nome, cache_dir)

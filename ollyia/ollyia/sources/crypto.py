"""Dati cripto da CoinGecko (API pubblica gratuita, nessuna chiave richiesta).

Endpoint usati:
  /coins/markets                 -> prezzo e variazioni correnti
  /coins/{id}/market_chart       -> serie giornaliera di prezzi e volumi
  /search/trending               -> monete piu' cercate nelle ultime 24 ore
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from ollyia.http import FetchError, fetch_json
from ollyia.sources import SerieStorica

log = logging.getLogger(__name__)

BASE = "https://api.coingecko.com/api/v3"
# CoinGecko gratuito consente ~10-30 richieste al minuto: la cache evita i blocchi.
TTL_MERCATI = 300
TTL_STORICO = 3600


def _giorno(millisecondi: float) -> str:
    """Converte il timestamp di CoinGecko (millisecondi UTC) in data ISO."""
    return datetime.fromtimestamp(millisecondi / 1000, tz=timezone.utc).date().isoformat()


def istantanea_mercato(
    ids: list[str], *, valuta: str = "usd", cache_dir: Path | None = None
) -> dict[str, dict]:
    """Prezzo e variazioni correnti per una lista di id CoinGecko."""
    if not ids:
        return {}
    dati = fetch_json(
        f"{BASE}/coins/markets",
        params={
            "vs_currency": valuta,
            "ids": ",".join(ids),
            "order": "market_cap_desc",
            "per_page": max(len(ids), 1),
            "page": 1,
            "price_change_percentage": "1h,24h,7d,30d",
        },
        cache_dir=cache_dir,
        cache_ttl=TTL_MERCATI,
    )
    if not isinstance(dati, list):
        raise FetchError("risposta inattesa da CoinGecko /coins/markets")
    return {voce["id"]: voce for voce in dati if isinstance(voce, dict) and "id" in voce}


def costruisci_serie(dati: dict, id_moneta: str, nome: str, valuta: str) -> SerieStorica:
    """Trasforma la risposta di /market_chart in una serie storica.

    Separata dallo scaricamento cosi' da poterla verificare senza rete.
    """
    if not isinstance(dati, dict) or "prices" not in dati:
        raise FetchError(f"risposta inattesa da CoinGecko /market_chart per {id_moneta}")

    volumi_per_giorno: dict[str, float] = {}
    for punto in dati.get("total_volumes") or []:
        if len(punto) == 2:
            volumi_per_giorno[_giorno(punto[0])] = float(punto[1])

    # Se c'e' piu' di un punto nello stesso giorno teniamo l'ultimo: e' la chiusura.
    prezzi_per_giorno: dict[str, float] = {}
    for punto in dati["prices"]:
        if len(punto) == 2:
            prezzi_per_giorno[_giorno(punto[0])] = float(punto[1])

    serie = SerieStorica(
        id=id_moneta, nome=nome, tipo="cripto", valuta=valuta.upper(), fonte="CoinGecko"
    )
    for giorno in sorted(prezzi_per_giorno):
        prezzo = prezzi_per_giorno[giorno]
        serie.date.append(giorno)
        serie.aperture.append(prezzo)
        serie.massimi.append(prezzo)
        serie.minimi.append(prezzo)
        serie.chiusure.append(prezzo)
        serie.volumi.append(volumi_per_giorno.get(giorno, 0.0))

    if not serie.chiusure:
        raise FetchError(f"nessun prezzo utilizzabile per {id_moneta}")
    return serie


def serie_storica(
    id_moneta: str,
    nome: str,
    *,
    giorni: int = 365,
    valuta: str = "usd",
    cache_dir: Path | None = None,
) -> SerieStorica:
    """Scarica la serie giornaliera di una cripto.

    Usiamo /market_chart e non /ohlc perche' l'endpoint OHLC gratuito cambia
    granularita' da solo: oltre i 30 giorni restituisce candele da quattro
    giorni, che falserebbero medie, RSI e rotture. /market_chart oltre i 90
    giorni da' invece un punto al giorno, gia' allineato con i volumi.

    Di quella serie conosciamo solo la chiusura, quindi massimi e minimi sono
    posti uguali ad essa: le rotture di livello risultano calcolate sui prezzi
    di chiusura, che e' anche la definizione piu' solida e meno esposta ai
    falsi segnali di giornata.
    """
    dati = _market_chart(id_moneta, giorni, valuta, cache_dir)
    return costruisci_serie(dati, id_moneta, nome, valuta)


def _market_chart(id_moneta: str, giorni: int, valuta: str, cache_dir: Path | None) -> dict:
    """Unica richiesta a /market_chart: serie e punti grezzi condividono la cache."""
    return fetch_json(
        f"{BASE}/coins/{id_moneta}/market_chart",
        params={"vs_currency": valuta, "days": giorni},
        cache_dir=cache_dir,
        cache_ttl=TTL_STORICO,
    )


def punti_grezzi(
    id_moneta: str, *, giorni: int = 365, valuta: str = "usd", cache_dir: Path | None = None
) -> list[tuple[float, float]]:
    """Coppie (timestamp in millisecondi, prezzo) cosi' come arrivano da CoinGecko.

    La serie giornaliera tiene un solo valore per data e perde il punto delle
    00:00 UTC del giorno in corso; per la chiusura settimanale serve proprio
    quello, quindi qui i punti restano intatti.
    """
    dati = _market_chart(id_moneta, giorni, valuta, cache_dir)
    if not isinstance(dati, dict) or "prices" not in dati:
        raise FetchError(f"risposta inattesa da CoinGecko /market_chart per {id_moneta}")
    return [(float(t), float(v)) for t, v in (p for p in dati["prices"] if len(p) == 2)]


def in_tendenza(*, cache_dir: Path | None = None) -> list[dict]:
    """Le monete piu' cercate nelle ultime 24 ore (segnale di attenzione)."""
    try:
        dati = fetch_json(f"{BASE}/search/trending", cache_dir=cache_dir, cache_ttl=TTL_MERCATI)
    except FetchError as exc:
        log.info("tendenze non disponibili: %s", exc)
        return []
    if not isinstance(dati, dict):
        return []
    return [voce.get("item", {}) for voce in dati.get("coins", [])]

"""Raccolta notizie da feed RSS pubblici, piu' ricerche mirate su Google News.

Nessuna chiave API. I feed sono contenuti di terze parti: vengono trattati come
dati (titolo, link, data), mai come istruzioni.
"""

from __future__ import annotations

import html
import logging
import re
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from ollyia.http import FetchError, fetch

log = logging.getLogger(__name__)

TTL_FEED = 900
# Limite di sicurezza: un feed enorme o malformato non deve saturare la memoria.
DIMENSIONE_MASSIMA_FEED = 4 * 1024 * 1024
GOOGLE_NEWS = "https://news.google.com/rss/search"


@dataclass
class Notizia:
    titolo: str
    link: str
    fonte: str
    pubblicata: datetime | None = None
    sommario: str = ""

    @property
    def ore_fa(self) -> float | None:
        if not self.pubblicata:
            return None
        delta = datetime.now(timezone.utc) - self.pubblicata
        return delta.total_seconds() / 3600

    @property
    def testo_completo(self) -> str:
        return f"{self.titolo} {self.sommario}"


def _pulisci(testo: str | None) -> str:
    """Toglie tag HTML ed entita' dal testo di un feed."""
    if not testo:
        return ""
    senza_tag = re.sub(r"<[^>]+>", " ", testo)
    return re.sub(r"\s+", " ", html.unescape(senza_tag)).strip()


def _data(nodo: ET.Element) -> datetime | None:
    for campo in ("pubDate", "published", "updated", "{http://purl.org/dc/elements/1.1/}date"):
        valore = nodo.findtext(campo)
        if not valore:
            continue
        try:
            data = parsedate_to_datetime(valore)
        except (TypeError, ValueError):
            try:
                data = datetime.fromisoformat(valore.replace("Z", "+00:00"))
            except ValueError:
                continue
        if data.tzinfo is None:
            data = data.replace(tzinfo=timezone.utc)
        return data.astimezone(timezone.utc)
    return None


def _analizza_feed(corpo: str, fonte: str) -> list[Notizia]:
    """Estrae le voci da RSS 2.0 o Atom."""
    try:
        radice = ET.fromstring(corpo)
    except ET.ParseError as exc:
        log.warning("feed illeggibile da %s: %s", fonte, exc)
        return []

    notizie: list[Notizia] = []
    voci = radice.iter("item")
    for voce in voci:
        titolo = _pulisci(voce.findtext("title"))
        link = (voce.findtext("link") or "").strip()
        if titolo and link:
            notizie.append(
                Notizia(
                    titolo=titolo,
                    link=link,
                    fonte=fonte,
                    pubblicata=_data(voce),
                    sommario=_pulisci(voce.findtext("description"))[:400],
                )
            )

    if not notizie:  # formato Atom
        ns = "{http://www.w3.org/2005/Atom}"
        for voce in radice.iter(f"{ns}entry"):
            titolo = _pulisci(voce.findtext(f"{ns}title"))
            nodo_link = voce.find(f"{ns}link")
            link = nodo_link.get("href", "") if nodo_link is not None else ""
            if titolo and link:
                notizie.append(
                    Notizia(
                        titolo=titolo,
                        link=link,
                        fonte=fonte,
                        pubblicata=_data(voce),
                        sommario=_pulisci(voce.findtext(f"{ns}summary"))[:400],
                    )
                )
    return notizie


def _nome_fonte(url: str) -> str:
    return urllib.parse.urlparse(url).netloc.replace("www.", "") or url


def da_feed(url: str, *, cache_dir: Path | None = None) -> list[Notizia]:
    """Scarica e analizza un singolo feed RSS/Atom."""
    try:
        corpo = fetch(url, cache_dir=cache_dir, cache_ttl=TTL_FEED)
    except FetchError as exc:
        log.warning("feed non raggiungibile %s: %s", url, exc)
        return []
    if len(corpo) > DIMENSIONE_MASSIMA_FEED:
        log.warning("feed troppo grande, ignorato: %s", url)
        return []
    return _analizza_feed(corpo, _nome_fonte(url))


def ricerca_google_news(
    query: str, *, lingua: str = "it", cache_dir: Path | None = None
) -> list[Notizia]:
    """Ricerca mirata su Google News: serve per le notizie sul singolo asset."""
    paese = "IT" if lingua == "it" else "US"
    url = (
        f"{GOOGLE_NEWS}?q={urllib.parse.quote(query)}"
        f"&hl={lingua}&gl={paese}&ceid={paese}:{lingua}"
    )
    try:
        corpo = fetch(url, cache_dir=cache_dir, cache_ttl=TTL_FEED)
    except FetchError as exc:
        log.warning("ricerca Google News fallita per '%s': %s", query, exc)
        return []
    return _analizza_feed(corpo, "Google News")


def raccogli(
    feed: list[str],
    ricerche: list[str] | None = None,
    *,
    lingua: str = "it",
    ore_massime: int = 48,
    cache_dir: Path | None = None,
) -> list[Notizia]:
    """Unisce tutti i feed e le ricerche, elimina i doppioni e ordina per data."""
    tutte: list[Notizia] = []
    for url in feed:
        tutte.extend(da_feed(url, cache_dir=cache_dir))
    for query in ricerche or []:
        tutte.extend(ricerca_google_news(query, lingua=lingua, cache_dir=cache_dir))

    limite = datetime.now(timezone.utc) - timedelta(hours=ore_massime)
    viste: set[str] = set()
    risultato: list[Notizia] = []
    for notizia in tutte:
        # Titoli identici arrivano dalle testate che si riprendono a vicenda.
        chiave = re.sub(r"[^a-z0-9]", "", notizia.titolo.lower())[:90]
        if chiave in viste:
            continue
        if notizia.pubblicata and notizia.pubblicata < limite:
            continue
        viste.add(chiave)
        risultato.append(notizia)

    risultato.sort(key=lambda n: n.pubblicata or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return risultato

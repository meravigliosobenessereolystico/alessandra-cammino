"""Radar notizie: assegna un punteggio di rilevanza e collega la notizia all'asset.

L'idea e' quella descritta dall'utente: accorgersi presto di listing, adozioni,
approvazioni e partnership, cioe' le notizie che storicamente muovono i prezzi.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from ollyia.config import Asset
from ollyia.sources.news import Notizia

# Categoria -> (peso, parole chiave). Pesi tarati sull'impatto storico:
# un listing su un grande exchange muove piu' di una generica partnership.
CATEGORIE: dict[str, tuple[int, tuple[str, ...]]] = {
    "quotazione": (
        45,
        (
            "listing", "listed", "quotazione", "quotata", "si quota", "debutta",
            "binance list", "coinbase list", "kraken list", "upbit", "sbarca su",
            "trading pair", "nuova coppia", "perpetual", "spot trading",
        ),
    ),
    "adozione": (
        35,
        (
            "adoption", "adozione", "partnership", "collaborazione", "integrat",
            "accetta pagamenti", "accepts", "tesoreria", "treasury", "riserva strategica",
            "accordo con", "deal with", "alleanza", "pilot", "sperimentazione",
        ),
    ),
    "regolamentazione": (
        40,
        (
            "etf", "approva", "approval", "sec ", "consob", "mica", "regolament",
            "autorizzazione", "licenza", "license", "via libera", "sentenza",
        ),
    ),
    "tecnologia": (
        25,
        (
            "mainnet", "aggiornamento", "upgrade", "hard fork", "halving", "airdrop",
            "burn", "staking", "layer 2", "migrazione",
        ),
    ),
    "risultati": (
        30,
        (
            "trimestrale", "earnings", "utile", "ricavi", "guidance", "dividendo",
            "buyback", "profit warning", "outlook", "fatturato",
        ),
    ),
    "societario": (
        35,
        (
            "acquisizione", "acquisition", "fusione", "merger", "ipo", "opa",
            "split", "nuovo amministratore", "ceo", "aumento di capitale",
        ),
    ),
    "rischio": (
        45,
        (
            "hack", "exploit", "attacco", "furto", "rug pull", "truffa", "scam",
            "delisting", "sospensione", "bancarotta", "insolvenza", "causa legale",
            "lawsuit", "indagine", "class action", "crollo", "liquidazioni",
        ),
    ),
    "istituzionali": (
        30,
        (
            "blackrock", "fidelity", "grayscale", "microstrategy", "strategy inc",
            "fondo sovrano", "istituzional", "institutional", "banca centrale",
        ),
    ),
}

CATEGORIE_NEGATIVE = {"rischio"}


@dataclass
class NotiziaValutata:
    notizia: Notizia
    punteggio: int
    categorie: list[str] = field(default_factory=list)
    asset_collegati: list[str] = field(default_factory=list)
    tono: str = "neutro"

    @property
    def etichetta(self) -> str:
        return ", ".join(self.categorie) if self.categorie else "generica"


def _normalizza(testo: str) -> str:
    """Minuscolo e senza accenti: rende il confronto robusto tra IT e EN."""
    piatto = unicodedata.normalize("NFKD", testo.lower())
    return "".join(c for c in piatto if not unicodedata.combining(c))


def _termine_presente(termine: str, testo: str) -> bool:
    """Confronto su parola intera per i termini corti (evita BTC dentro 'debtc')."""
    termine = _normalizza(termine.strip())
    if not termine:
        return False
    if len(termine) <= 5 and " " not in termine:
        return re.search(rf"\b{re.escape(termine)}\b", testo) is not None
    return termine in testo


def collega_asset(notizia: Notizia, asset: list[Asset]) -> list[str]:
    """Restituisce i nomi degli asset citati nella notizia."""
    testo = _normalizza(notizia.testo_completo)
    collegati = []
    for voce in asset:
        if any(_termine_presente(termine, testo) for termine in voce.termini_ricerca):
            collegati.append(voce.nome)
    return collegati


def valuta(notizia: Notizia, asset: list[Asset]) -> NotiziaValutata:
    """Assegna punteggio 0-100 in base a categorie, asset citati e freschezza."""
    testo = _normalizza(notizia.testo_completo)
    punteggio = 0
    categorie: list[str] = []
    peso_negativo = 0

    for nome_categoria, (peso, parole) in CATEGORIE.items():
        if any(_termine_presente(parola, testo) for parola in parole):
            categorie.append(nome_categoria)
            punteggio += peso
            if nome_categoria in CATEGORIE_NEGATIVE:
                peso_negativo += peso

    collegati = collega_asset(notizia, asset)
    if collegati:
        # Una notizia che nomina un asset che seguo vale molto di piu'.
        punteggio += 30 + 5 * (len(collegati) - 1)
    elif not categorie:
        punteggio = int(punteggio * 0.5)

    # Freschezza: una notizia di ieri conta meno di una di un'ora fa.
    ore = notizia.ore_fa
    if ore is not None:
        if ore <= 3:
            punteggio = int(punteggio * 1.2)
        elif ore > 24:
            punteggio = int(punteggio * 0.7)
        elif ore > 12:
            punteggio = int(punteggio * 0.85)

    if peso_negativo and peso_negativo >= (punteggio / 2):
        tono = "negativo"
    elif categorie and not peso_negativo:
        tono = "positivo"
    else:
        tono = "neutro"

    return NotiziaValutata(
        notizia=notizia,
        punteggio=max(0, min(100, punteggio)),
        categorie=categorie,
        asset_collegati=collegati,
        tono=tono,
    )


def classifica(
    notizie: list[Notizia], asset: list[Asset], *, soglia: int = 0, limite: int = 40
) -> list[NotiziaValutata]:
    """Valuta tutte le notizie e restituisce le piu' rilevanti, in ordine."""
    valutate = [valuta(n, asset) for n in notizie]
    rilevanti = [v for v in valutate if v.punteggio >= soglia]
    rilevanti.sort(key=lambda v: v.punteggio, reverse=True)
    return rilevanti[:limite]

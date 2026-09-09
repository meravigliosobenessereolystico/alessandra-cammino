"""Orchestrazione: scarica i dati, calcola i segnali, valuta le notizie.

E' il cuore di OllyIA. Ogni asset viene gestito in modo indipendente: se una
fonte non risponde, gli altri asset vengono comunque analizzati.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from ollyia.analysis import newsradar
from ollyia.analysis.signals import Analisi, analizza
from ollyia.config import Config
from ollyia.formato import prezzo as fmt_prezzo
from ollyia.http import FetchError, default_cache_dir
from ollyia.sources import crypto, news, stocks

log = logging.getLogger(__name__)


@dataclass
class Avviso:
    """Una cosa che merita di essere segnalata subito."""

    chiave: str
    titolo: str
    dettaglio: str
    priorita: int  # 0-100
    tipo: str  # "mercato" o "notizia"
    link: str = ""


@dataclass
class Risultato:
    momento: datetime
    analisi: list[Analisi] = field(default_factory=list)
    notizie: list[newsradar.NotiziaValutata] = field(default_factory=list)
    avvisi: list[Avviso] = field(default_factory=list)
    tendenze: list[dict] = field(default_factory=list)
    errori: list[str] = field(default_factory=list)

    @property
    def cripto(self) -> list[Analisi]:
        return [a for a in self.analisi if a.tipo == "cripto"]

    @property
    def azioni(self) -> list[Analisi]:
        return [a for a in self.analisi if a.tipo == "azione"]


def _analizza_asset(config: Config, cache_dir) -> tuple[list[Analisi], list[str]]:
    risultati: list[Analisi] = []
    errori: list[str] = []

    for asset in config.asset:
        try:
            if asset.tipo == "cripto":
                serie = crypto.serie_storica(asset.id, asset.nome, cache_dir=cache_dir)
            else:
                serie = stocks.serie_storica(asset.id, asset.nome, cache_dir=cache_dir)
        except FetchError as exc:
            messaggio = f"{asset.nome}: dati non recuperati ({exc})"
            log.error(messaggio)
            errori.append(messaggio)
            risultati.append(
                Analisi(id=asset.id, nome=asset.nome, tipo=asset.tipo, errore=str(exc))
            )
            continue
        risultati.append(analizza(serie, config.soglie))

    return risultati, errori


def _avvisi_di_mercato(risultati: list[Analisi], soglie) -> list[Avviso]:
    avvisi: list[Avviso] = []
    for analisi in risultati:
        if analisi.errore or analisi.rilevanza < soglie.punteggio_avviso:
            continue
        # I segnali piu' forti spiegano l'avviso; il resto e' contorno.
        principali = sorted(analisi.segnali, key=lambda s: s.forza, reverse=True)[:3]
        dettaglio = "\n".join(f"• {s.spiegazione}" for s in principali)
        prezzo = fmt_prezzo(analisi.prezzo, analisi.valuta)
        # La chiave decide quando un avviso e' "lo stesso di prima". Usiamo
        # l'asset, il segnale piu' forte e una fascia di intensita' larga 15
        # punti: la stessa situazione non si ripete, un peggioramento netto si'.
        fascia = analisi.punteggio // 15
        avvisi.append(
            Avviso(
                chiave=f"mercato:{analisi.id}:{principali[0].codice}:{fascia}",
                titolo=f"{analisi.nome} - {analisi.giudizio} ({prezzo})",
                dettaglio=dettaglio,
                priorita=analisi.rilevanza,
                tipo="mercato",
            )
        )
    return avvisi


def _avvisi_di_notizia(valutate: list[newsradar.NotiziaValutata], soglia: int) -> list[Avviso]:
    avvisi: list[Avviso] = []
    for voce in valutate:
        if voce.punteggio < soglia:
            continue
        asset = ", ".join(voce.asset_collegati) or "mercato generale"
        avvisi.append(
            Avviso(
                chiave=f"notizia:{voce.notizia.link}",
                titolo=f"[{voce.etichetta}] {voce.notizia.titolo}",
                dettaglio=f"{asset} — fonte: {voce.notizia.fonte} (tono {voce.tono})",
                priorita=voce.punteggio,
                tipo="notizia",
                link=voce.notizia.link,
            )
        )
    return avvisi


def esegui(config: Config, *, con_notizie: bool = True, ore_notizie: int = 24) -> Risultato:
    """Esegue una scansione completa e restituisce il risultato."""
    cache_dir = default_cache_dir()
    momento = datetime.now(ZoneInfo(config.fuso_orario))
    risultato = Risultato(momento=momento)

    log.info("analizzo %s asset", len(config.asset))
    risultato.analisi, risultato.errori = _analizza_asset(config, cache_dir)
    risultato.analisi.sort(key=lambda a: a.rilevanza, reverse=True)

    if con_notizie:
        # Una ricerca mirata per asset, cosi' non dipendiamo solo dai feed generalisti.
        ricerche = [f"{a.nome} {'crypto' if a.tipo == 'cripto' else 'azioni'}" for a in config.asset]
        try:
            grezze = news.raccogli(
                config.feed_rss,
                ricerche,
                lingua=config.lingua_notizie,
                ore_massime=ore_notizie,
                cache_dir=cache_dir,
            )
            risultato.notizie = newsradar.classifica(grezze, config.asset, soglia=25)
        except Exception as exc:  # noqa: BLE001 - le notizie non devono far cadere tutto
            log.error("radar notizie in errore: %s", exc)
            risultato.errori.append(f"radar notizie: {exc}")

        risultato.tendenze = crypto.in_tendenza(cache_dir=cache_dir)

    risultato.avvisi = _avvisi_di_mercato(risultato.analisi, config.soglie)
    risultato.avvisi += _avvisi_di_notizia(risultato.notizie, config.soglie.punteggio_notizia)
    risultato.avvisi.sort(key=lambda a: a.priorita, reverse=True)

    return risultato

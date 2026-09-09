"""Indicatori tecnici in Python puro (nessuna dipendenza esterna).

Tutte le funzioni ricevono liste di float ordinate dal piu' vecchio al piu'
recente e restituiscono None quando i dati non bastano, invece di sollevare
eccezioni: un indicatore mancante non deve fermare l'intera scansione.
"""

from __future__ import annotations

from statistics import mean, pstdev


def sma(valori: list[float], periodo: int) -> float | None:
    """Media mobile semplice sull'ultimo periodo."""
    if periodo <= 0 or len(valori) < periodo:
        return None
    return mean(valori[-periodo:])


def ema_serie(valori: list[float], periodo: int) -> list[float]:
    """Serie completa della media mobile esponenziale."""
    if periodo <= 0 or len(valori) < periodo:
        return []
    k = 2 / (periodo + 1)
    serie = [mean(valori[:periodo])]
    for valore in valori[periodo:]:
        serie.append(valore * k + serie[-1] * (1 - k))
    return serie


def ema(valori: list[float], periodo: int) -> float | None:
    serie = ema_serie(valori, periodo)
    return serie[-1] if serie else None


def rsi(chiusure: list[float], periodo: int = 14) -> float | None:
    """Indice di forza relativa (Wilder). Sopra 70 = tirato, sotto 30 = compresso."""
    if len(chiusure) < periodo + 1:
        return None

    guadagni: list[float] = []
    perdite: list[float] = []
    for precedente, corrente in zip(chiusure, chiusure[1:]):
        delta = corrente - precedente
        guadagni.append(max(delta, 0.0))
        perdite.append(max(-delta, 0.0))

    guadagno_medio = mean(guadagni[:periodo])
    perdita_media = mean(perdite[:periodo])
    # Smorzamento di Wilder sui dati successivi al primo periodo.
    for g, p in zip(guadagni[periodo:], perdite[periodo:]):
        guadagno_medio = (guadagno_medio * (periodo - 1) + g) / periodo
        perdita_media = (perdita_media * (periodo - 1) + p) / periodo

    if perdita_media == 0:
        return 100.0 if guadagno_medio > 0 else 50.0
    rs = guadagno_medio / perdita_media
    return 100 - (100 / (1 + rs))


def macd(
    chiusure: list[float], veloce: int = 12, lento: int = 26, segnale: int = 9
) -> tuple[float, float, float] | None:
    """Restituisce (linea MACD, linea segnale, istogramma)."""
    if len(chiusure) < lento + segnale:
        return None
    ema_veloce = ema_serie(chiusure, veloce)
    ema_lento = ema_serie(chiusure, lento)
    # Le due serie partono da indici diversi: allineiamo sulla piu' corta.
    offset = len(ema_veloce) - len(ema_lento)
    linea = [v - l for v, l in zip(ema_veloce[offset:], ema_lento)]
    serie_segnale = ema_serie(linea, segnale)
    if not serie_segnale:
        return None
    return linea[-1], serie_segnale[-1], linea[-1] - serie_segnale[-1]


def atr(massimi: list[float], minimi: list[float], chiusure: list[float], periodo: int = 14) -> float | None:
    """Average True Range: quanto si muove mediamente il prezzo. Serve per gli stop."""
    if min(len(massimi), len(minimi), len(chiusure)) < periodo + 1:
        return None
    intervalli = []
    for i in range(1, len(chiusure)):
        intervalli.append(
            max(
                massimi[i] - minimi[i],
                abs(massimi[i] - chiusure[i - 1]),
                abs(minimi[i] - chiusure[i - 1]),
            )
        )
    return mean(intervalli[-periodo:])


def zscore(valori: list[float], periodo: int = 20) -> float | None:
    """Quanto l'ultimo valore si discosta dalla media, in deviazioni standard.

    Usato sui volumi: sopra 2 significa un'attivita' anomala.
    """
    if len(valori) < periodo + 1:
        return None
    finestra = valori[-periodo - 1 : -1]
    media = mean(finestra)
    deviazione = pstdev(finestra)
    if deviazione == 0:
        # Base perfettamente piatta: matematicamente lo scarto e' infinito.
        # Se l'ultimo valore si stacca, e' il picco piu' forte possibile; lo
        # limitiamo a +/-10 perche' un infinito romperebbe i punteggi a valle.
        if valori[-1] == media:
            return 0.0
        return 10.0 if valori[-1] > media else -10.0
    return (valori[-1] - media) / deviazione


def variazione_percentuale(valori: list[float], barre: int = 1) -> float | None:
    """Variazione percentuale rispetto a `barre` periodi fa."""
    if len(valori) <= barre or valori[-barre - 1] == 0:
        return None
    return (valori[-1] / valori[-barre - 1] - 1) * 100


def massimo_donchian(massimi: list[float], periodo: int = 20) -> float | None:
    """Massimo delle ultime `periodo` barre, esclusa quella corrente.

    Superarlo e' la definizione operativa di "rottura al rialzo".
    """
    if len(massimi) < periodo + 1:
        return None
    return max(massimi[-periodo - 1 : -1])


def minimo_donchian(minimi: list[float], periodo: int = 20) -> float | None:
    if len(minimi) < periodo + 1:
        return None
    return min(minimi[-periodo - 1 : -1])


def drawdown_da_massimo(chiusure: list[float]) -> float | None:
    """Distanza percentuale dal massimo storico della serie disponibile."""
    if not chiusure:
        return None
    massimo = max(chiusure)
    if massimo == 0:
        return None
    return (chiusure[-1] / massimo - 1) * 100

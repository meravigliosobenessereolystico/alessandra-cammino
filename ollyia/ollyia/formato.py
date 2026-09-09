"""Formattazione dei numeri leggibile da un essere umano.

Il formato generico di Python passa alla notazione scientifica sui prezzi alti
(1.081e+05) e taglia le cifre su quelli bassissimi: entrambe le cose rendono
un report illeggibile. Qui la precisione si adatta alla scala del numero.
"""

from __future__ import annotations


def prezzo(valore: float | None, valuta: str = "") -> str:
    """Formatta un prezzo scegliendo le cifre in base alla sua grandezza."""
    if valore is None:
        return "n/d"

    assoluto = abs(valore)
    if assoluto >= 1000:
        testo = f"{valore:,.0f}"
    elif assoluto >= 1:
        testo = f"{valore:,.2f}"
    elif assoluto >= 0.01:
        testo = f"{valore:.4f}"
    elif assoluto > 0:
        # Monete da frazioni di centesimo: mostriamo le cifre che contano.
        testo = f"{valore:.8f}".rstrip("0").rstrip(".")
    else:
        testo = "0"

    return f"{testo} {valuta}".strip()


def deviazioni(valore: float) -> str:
    """Descrive uno scarto in deviazioni standard senza numeri assurdi."""
    if abs(valore) >= 10:
        return "oltre 10"
    return f"{valore:.1f}"

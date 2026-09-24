"""Livelli e volumi di un singolo asset, sullo storico completo.

Scarica un anno di dati reali e calcola, su quelli:
  - statistiche di volume, compresa la rotazione (volume / capitalizzazione)
  - ritracciamenti ed estensioni di Fibonacci sul movimento in corso
  - ottave (raddoppi) a partire dal minimo del periodo
  - griglia aurea a passo phi

Uso:
    python3 strumenti/livelli.py neon
    python3 strumenti/livelli.py bitcoin --giorni 365
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ollyia.analysis import indicators as ind  # noqa: E402
from ollyia.formato import prezzo as fmt  # noqa: E402
from ollyia.http import FetchError, default_cache_dir  # noqa: E402
from ollyia.sources import SerieStorica, crypto  # noqa: E402

PHI = (1 + 5 ** 0.5) / 2
RAPPORTI_RITRACCIAMENTO = (0.236, 0.382, 0.5, 0.618, 0.786)
RAPPORTI_ESTENSIONE = (1.272, 1.618, 2.618, 4.236)


def _titolo(testo: str) -> None:
    print("\n" + "=" * 68)
    print(testo)
    print("=" * 68)


def analizza_volumi(serie: SerieStorica, capitalizzazione: float | None) -> None:
    """Statistiche di volume sullo storico intero, non sulle ultime 24 ore."""
    _titolo("VOLUMI — storico completo")
    volumi = [v for v in serie.volumi if v > 0]
    if not volumi:
        print("La fonte non ha restituito volumi utilizzabili.")
        return

    ultimo = serie.volumi[-1]
    media_90 = sum(volumi[-90:]) / len(volumi[-90:])
    mediana = sorted(volumi)[len(volumi) // 2]
    massimo = max(volumi)
    z = ind.zscore(serie.volumi, 20)

    print(f"Giorni di dati: {len(serie)}   (dal {serie.date[0]} al {serie.date[-1]})")
    print(f"\n  Volume di ieri:        ${ultimo:>18,.0f}")
    print(f"  Media ultimi 90 gg:    ${media_90:>18,.0f}")
    print(f"  Mediana del periodo:   ${mediana:>18,.0f}")
    print(f"  Massimo del periodo:   ${massimo:>18,.0f}")
    if mediana:
        print(f"\n  Ieri vale {ultimo / mediana:.1f} volte la mediana del periodo.")
    if z is not None:
        print(f"  Scostamento dalla media a 20 giorni: {z:+.1f} deviazioni standard.")

    if capitalizzazione:
        rotazione = ultimo / capitalizzazione
        print(f"\n  Capitalizzazione:      ${capitalizzazione:>18,.0f}")
        print(f"  ROTAZIONE = volume / capitalizzazione = {rotazione:.1%}")
        print(f"  Giorni per far girare tutto il flottante: {1 / rotazione:.2f}"
              if rotazione else "")
        print("\n  Riferimento: in fase ordinaria una cripto sta fra il 2% e il 10%.")
        print("  Sopra il 50% non e' accumulo: e' scambio rapido fra speculatori.")

    print("\n  I dieci giorni di volume piu' alto del periodo:")
    per_volume = sorted(zip(serie.date, serie.volumi, serie.chiusure),
                        key=lambda r: r[1], reverse=True)[:10]
    for data, volume, chiusura in per_volume:
        print(f"    {data}   ${volume:>16,.0f}   prezzo {fmt(chiusura)}")


def analizza_livelli(serie: SerieStorica) -> None:
    """Fibonacci, ottave e griglia aurea sul movimento realmente avvenuto."""
    chiusure = serie.chiusure
    prezzo = chiusure[-1]
    minimo = min(chiusure)
    indice_minimo = chiusure.index(minimo)
    # Il massimo che conta e' quello DOPO il minimo: e' la gamba in corso.
    dopo = chiusure[indice_minimo:]
    massimo = max(dopo)
    indice_massimo = indice_minimo + dopo.index(massimo)
    ampiezza = massimo - minimo

    _titolo("IL MOVIMENTO IN CORSO")
    print(f"  Minimo del periodo:  {fmt(minimo)}  il {serie.date[indice_minimo]}")
    print(f"  Massimo successivo:  {fmt(massimo)}  il {serie.date[indice_massimo]}")
    print(f"  Prezzo adesso:       {fmt(prezzo)}  il {serie.date[-1]}")
    if minimo:
        print(f"\n  Dal minimo: x{massimo / minimo:.1f} al picco, x{prezzo / minimo:.1f} adesso.")
    if massimo:
        print(f"  Dal picco: {(prezzo / massimo - 1) * 100:+.1f}%.")

    if ampiezza <= 0:
        print("\nMovimento troppo piatto per calcolare i livelli.")
        return

    _titolo("FIBONACCI")
    print("  RITRACCIAMENTI — dove puo' tornare se storna:")
    for q in RAPPORTI_RITRACCIAMENTO:
        livello = massimo - q * ampiezza
        nota = "   <- sezione aurea" if q == 0.618 else ""
        print(f"    {q * 100:5.1f}%   {fmt(livello):>14}   "
              f"({(livello / prezzo - 1) * 100:+.0f}% da ora){nota}")
    print("\n  ESTENSIONI — obiettivi sopra, se prosegue:")
    for q in RAPPORTI_ESTENSIONE:
        livello = minimo + q * ampiezza
        print(f"    {q:5.3f}   {fmt(livello):>14}   "
              f"({(livello / prezzo - 1) * 100:+.0f}% da ora)")

    _titolo("OTTAVE — raddoppi dal minimo")
    for n in range(10):
        livello = minimo * 2 ** n
        segna = "   <== il prezzo sta sotto questa" if livello > prezzo >= minimo * 2 ** (n - 1) else ""
        print(f"    ottava {n}:  x{2 ** n:<4d}  {fmt(livello):>14}{segna}")
    print(f"\n  Posizione attuale: ottava {math.log2(prezzo / minimo):.2f}")

    _titolo("TAPPETO AUREO — griglia a passo phi dal minimo")
    for n in range(12):
        livello = minimo * PHI ** n
        vicinanza = abs(livello - massimo) / massimo
        segna = f"   <- a {vicinanza * 100:.1f}% dal picco reale" if vicinanza < 0.08 else ""
        print(f"    phi^{n:<2d}  {fmt(livello):>14}{segna}")
    print(f"\n  Posizione attuale: phi^{math.log(prezzo / minimo) / math.log(PHI):.2f}")
    print("\n  Da tenere a mente: i livelli phi distano il 61,8% l'uno dall'altro,")
    print("  quindi qualunque prezzo cade vicino a uno di essi. Che il picco")
    print("  coincida con un livello non e' una conferma: e' quasi inevitabile.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", help="identificativo CoinGecko, es. neon, bitcoin")
    parser.add_argument("--giorni", type=int, default=365)
    args = parser.parse_args()

    cache = default_cache_dir()
    try:
        serie = crypto.serie_storica(args.id, args.id, giorni=args.giorni, cache_dir=cache)
    except FetchError as exc:
        print(f"Dati non recuperati per '{args.id}': {exc}", file=sys.stderr)
        return 1

    capitalizzazione = None
    try:
        istantanea = crypto.istantanea_mercato([args.id], cache_dir=cache)
        capitalizzazione = istantanea.get(args.id, {}).get("market_cap")
    except FetchError as exc:
        print(f"(capitalizzazione non recuperata: {exc})", file=sys.stderr)

    print(f"\n### {args.id.upper()} — {len(serie)} giorni di dati reali da CoinGecko")
    analizza_volumi(serie, capitalizzazione)
    analizza_livelli(serie)
    print("\n" + "-" * 68)
    print("Livelli e statistiche, non previsioni. Non e' consulenza finanziaria.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

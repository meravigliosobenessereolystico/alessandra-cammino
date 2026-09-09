"""Genera esempio-report.md con dati simulati, senza toccare la rete.

Serve a mostrare che aspetto ha un report di OllyIA prima di configurarlo,
e a controllare a occhio il formato dopo una modifica.

    python3 strumenti/genera_esempio.py
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ollyia import radar, report  # noqa: E402
from ollyia.config import Asset, Config, Notifiche, Soglie  # noqa: E402
from ollyia.sources import SerieStorica  # noqa: E402
from ollyia.sources.news import Notizia  # noqa: E402

SEME = 16041971  # seme fisso: l'esempio non cambia a ogni esecuzione


def serie(idx: str, nome: str, tipo: str, base: float, deriva: float, scossa: float | None = None):
    """Costruisce un andamento plausibile: deriva costante piu' rumore."""
    s = SerieStorica(id=idx, nome=nome, tipo=tipo, fonte="dati simulati")
    prezzo = base
    for i in range(150):
        prezzo *= 1 + deriva + random.gauss(0, 0.018)
        if scossa and i == 149:
            prezzo *= scossa
        s.date.append((datetime(2026, 4, 12) + timedelta(days=i)).date().isoformat())
        s.aperture.append(prezzo * 0.996)
        s.massimi.append(prezzo * 1.012)
        s.minimi.append(prezzo * 0.988)
        s.chiusure.append(prezzo)
        s.volumi.append(random.uniform(8e8, 1.2e9) * (6 if (scossa and i == 149) else 1))
    return s


def main() -> int:
    random.seed(SEME)

    cripto = {
        "bitcoin": serie("bitcoin", "Bitcoin", "cripto", 62000, 0.0035),
        "solana": serie("solana", "Solana", "cripto", 140, 0.001, scossa=1.19),
        "cardano": serie("cardano", "Cardano", "cripto", 0.62, -0.004),
    }
    azioni = {
        "NVDA": serie("NVDA", "Nvidia", "azione", 118, 0.0028),
        "MSTR": serie("MSTR", "Strategy", "azione", 1450, -0.0015),
    }

    ora = datetime.now(timezone.utc)
    notizie = [
        Notizia("Binance annuncia il listing di Solana con nuove coppie perpetual",
                "https://esempio.test/1", "cointelegraph.com", ora - timedelta(hours=2)),
        Notizia("La SEC approva l'ETF spot: via libera per gli istituzionali su Bitcoin",
                "https://esempio.test/2", "coindesk.com", ora - timedelta(hours=5)),
        Notizia("Nvidia: trimestrale sopra le attese, ricavi in crescita del 34%",
                "https://esempio.test/3", "it.investing.com", ora - timedelta(hours=9)),
        Notizia("Exploit da 12 milioni su un ponte cross-chain: fondi in movimento",
                "https://esempio.test/4", "decrypt.co", ora - timedelta(hours=14)),
        Notizia("Il tempo sulle Langhe nel fine settimana",
                "https://esempio.test/5", "generico.test", ora - timedelta(hours=1)),
    ]

    config = Config(
        asset=[
            Asset("cripto", "bitcoin", "Bitcoin", ["BTC"]),
            Asset("cripto", "solana", "Solana", ["SOL"]),
            Asset("cripto", "cardano", "Cardano", ["ADA"]),
            Asset("azione", "NVDA", "Nvidia", ["Nvidia"]),
            Asset("azione", "MSTR", "Strategy", ["MicroStrategy"]),
        ],
        soglie=Soglie(),
        notifiche=Notifiche(),
        feed_rss=[],
        cartella_dati=Path("."),
    )

    with mock.patch.object(radar.crypto, "serie_storica", lambda i, n, **k: cripto[i]), \
         mock.patch.object(radar.stocks, "serie_storica", lambda t, n, **k: azioni[t]), \
         mock.patch.object(radar.news, "raccogli", return_value=notizie), \
         mock.patch.object(radar.crypto, "in_tendenza",
                           return_value=[{"name": "Solana"}, {"name": "Bitcoin"}]):
        risultato = radar.esegui(config)

    intestazione = (
        "> **File di esempio.** I numeri qui dentro sono simulati: servono solo a\n"
        "> mostrare che aspetto ha un report di OllyIA. Con i dati veri il formato\n"
        "> e' identico. Rigenerabile con `python3 strumenti/genera_esempio.py`.\n\n"
    )
    destinazione = Path(__file__).resolve().parent.parent / "esempio-report.md"
    destinazione.write_text(intestazione + report.markdown(risultato), encoding="utf-8")
    print(f"scritto {destinazione}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

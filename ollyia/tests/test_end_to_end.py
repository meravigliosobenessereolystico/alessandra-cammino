"""Prova completa della catena: dati finti -> analisi -> avvisi -> report.

Le fonti di rete sono sostituite, quindi il test gira anche senza internet.
"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from ollyia import radar, report
from ollyia.config import Asset, Config, Notifiche, Soglie
from ollyia.sources import SerieStorica
from ollyia.sources.news import Notizia


def serie(id_asset, nome, tipo, chiusure):
    s = SerieStorica(id=id_asset, nome=nome, tipo=tipo, fonte="finta")
    for i, c in enumerate(chiusure):
        s.date.append((datetime(2026, 1, 1) + timedelta(days=i)).date().isoformat())
        s.aperture.append(c * 0.995)
        s.massimi.append(c * 1.01)
        s.minimi.append(c * 0.99)
        s.chiusure.append(c)
        s.volumi.append(1000.0 + i)
    return s


SALITA = [100 * (1.02 ** i) for i in range(120)]
PIATTO = [100 + (i % 3) * 0.1 for i in range(120)]


class TestCatenaCompleta(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.config = Config(
            asset=[
                Asset(tipo="cripto", id="bitcoin", nome="Bitcoin", alias=["BTC"]),
                Asset(tipo="azione", id="NVDA", nome="Nvidia", alias=["Nvidia"]),
            ],
            soglie=Soglie(),
            notifiche=Notifiche(),
            feed_rss=["https://esempio.test/feed"],
            cartella_dati=Path(self.cartella.name),
        )
        self.notizie = [
            Notizia(
                titolo="Binance annuncia il listing di Bitcoin perpetual",
                link="https://esempio.test/1",
                fonte="test",
                pubblicata=datetime.now(timezone.utc) - timedelta(hours=2),
            ),
            Notizia(
                titolo="Previsioni meteo per il fine settimana",
                link="https://esempio.test/2",
                fonte="test",
                pubblicata=datetime.now(timezone.utc) - timedelta(hours=3),
            ),
        ]

    def tearDown(self):
        self.cartella.cleanup()

    def _esegui(self, cripto_ok=True, azioni_ok=True):
        def finta_cripto(id_moneta, nome, **kwargs):
            if not cripto_ok:
                from ollyia.http import FetchError
                raise FetchError("rete non disponibile")
            return serie(id_moneta, nome, "cripto", SALITA)

        def finta_azione(ticker, nome, **kwargs):
            if not azioni_ok:
                from ollyia.http import FetchError
                raise FetchError("Stooq e Yahoo non rispondono")
            return serie(ticker, nome, "azione", PIATTO)

        with mock.patch.object(radar.crypto, "serie_storica", finta_cripto), \
             mock.patch.object(radar.stocks, "serie_storica", finta_azione), \
             mock.patch.object(radar.news, "raccogli", return_value=self.notizie), \
             mock.patch.object(radar.crypto, "in_tendenza", return_value=[]):
            return radar.esegui(self.config)

    def test_scansione_completa_produce_analisi_e_avvisi(self):
        risultato = self._esegui()
        self.assertEqual(len(risultato.analisi), 2)
        self.assertEqual(len(risultato.cripto), 1)
        self.assertEqual(len(risultato.azioni), 1)
        self.assertTrue(risultato.avvisi)
        self.assertEqual(risultato.errori, [])

    def test_gli_avvisi_sono_ordinati_per_priorita(self):
        priorita = [a.priorita for a in self._esegui().avvisi]
        self.assertEqual(priorita, sorted(priorita, reverse=True))

    def test_la_notizia_rilevante_diventa_avviso_e_quella_inutile_no(self):
        avvisi = [a for a in self._esegui().avvisi if a.tipo == "notizia"]
        titoli = " ".join(a.titolo for a in avvisi)
        self.assertIn("listing di Bitcoin", titoli)
        self.assertNotIn("meteo", titoli)

    def test_una_fonte_giu_non_ferma_le_altre(self):
        risultato = self._esegui(cripto_ok=False)
        self.assertEqual(len(risultato.errori), 1)
        self.assertEqual(len(risultato.analisi), 2)
        # L'azione e' stata comunque analizzata.
        analisi_azione = risultato.azioni[0]
        self.assertEqual(analisi_azione.errore, "")
        self.assertIsNotNone(analisi_azione.prezzo)

    def test_tutte_le_fonti_giu_non_solleva_eccezioni(self):
        risultato = self._esegui(cripto_ok=False, azioni_ok=False)
        self.assertEqual(len(risultato.errori), 2)
        self.assertTrue(all(a.errore for a in risultato.analisi))

    def test_report_markdown_contiene_le_sezioni(self):
        testo = report.markdown(self._esegui())
        for sezione in ("# OllyIA", "## Da guardare subito", "## Cripto",
                        "## Azioni", "## Radar notizie"):
            self.assertIn(sezione, testo)
        self.assertIn("Non e' consulenza finanziaria", testo)

    def test_report_con_asset_in_errore_non_si_rompe(self):
        testo = report.markdown(self._esegui(cripto_ok=False))
        self.assertIn("dati non disponibili", testo)
        self.assertIn("## Problemi durante la raccolta", testo)

    def test_sintesi_avvisi_e_breve(self):
        sintesi = report.sintesi_avvisi(self._esegui(), limite=3)
        self.assertLessEqual(sintesi.count("["), 6)
        self.assertIn("consulenza finanziaria", sintesi)

    def test_html_e_ben_formato(self):
        html = report.html(self._esegui())
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertIn("</html>", html)

    def test_i_titoli_delle_notizie_non_iniettano_html(self):
        self.notizie[0].titolo = "<script>alert(1)</script> listing di Bitcoin"
        html = report.html(self._esegui())
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()

"""Verifiche del radar notizie: punteggi, categorie, collegamento agli asset."""

import unittest
from datetime import datetime, timedelta, timezone

from ollyia.analysis import newsradar
from ollyia.config import Asset
from ollyia.sources.news import Notizia

ASSET = [
    Asset(tipo="cripto", id="bitcoin", nome="Bitcoin", alias=["BTC"]),
    Asset(tipo="cripto", id="solana", nome="Solana", alias=["SOL"]),
    Asset(tipo="azione", id="NVDA", nome="Nvidia", alias=["Nvidia"]),
]


def notizia(titolo, ore_fa=1.0, sommario=""):
    return Notizia(
        titolo=titolo,
        link=f"https://esempio.test/{abs(hash(titolo))}",
        fonte="test",
        pubblicata=datetime.now(timezone.utc) - timedelta(hours=ore_fa),
        sommario=sommario,
    )


class TestRadarNotizie(unittest.TestCase):
    def test_listing_su_asset_seguito_ha_punteggio_alto(self):
        valutata = newsradar.valuta(
            notizia("Binance annuncia il listing di Solana perpetual"), ASSET
        )
        self.assertIn("quotazione", valutata.categorie)
        self.assertIn("Solana", valutata.asset_collegati)
        self.assertGreaterEqual(valutata.punteggio, 70)

    def test_notizia_generica_ha_punteggio_basso(self):
        valutata = newsradar.valuta(notizia("Oggi il tempo e' bello a Torino"), ASSET)
        self.assertEqual(valutata.punteggio, 0)
        self.assertEqual(valutata.asset_collegati, [])

    def test_categoria_rischio_da_tono_negativo(self):
        valutata = newsradar.valuta(
            notizia("Exploit da 40 milioni: hack al ponte di Solana"), ASSET
        )
        self.assertIn("rischio", valutata.categorie)
        self.assertEqual(valutata.tono, "negativo")

    def test_adozione_da_tono_positivo(self):
        valutata = newsradar.valuta(
            notizia("Nvidia annuncia una partnership con un fondo sovrano"), ASSET
        )
        self.assertEqual(valutata.tono, "positivo")
        self.assertIn("Nvidia", valutata.asset_collegati)

    def test_sigle_corte_non_agganciano_parole_a_caso(self):
        """BTC non deve comparire dentro parole come 'debtcoin'."""
        valutata = newsradar.valuta(notizia("La societa' debtcoin apre una sede"), ASSET)
        self.assertNotIn("Bitcoin", valutata.asset_collegati)

    def test_sigla_isolata_viene_riconosciuta(self):
        valutata = newsradar.valuta(notizia("BTC supera i 100.000 dollari"), ASSET)
        self.assertIn("Bitcoin", valutata.asset_collegati)

    def test_accenti_e_maiuscole_non_contano(self):
        valutata = newsradar.valuta(notizia("La SEC APPROVA l'ETF su BITCOIN"), ASSET)
        self.assertIn("regolamentazione", valutata.categorie)
        self.assertIn("Bitcoin", valutata.asset_collegati)

    def test_notizia_vecchia_pesa_meno(self):
        titolo = "Coinbase annuncia la quotazione di Solana"
        fresca = newsradar.valuta(notizia(titolo, ore_fa=1), ASSET)
        vecchia = newsradar.valuta(notizia(titolo, ore_fa=40), ASSET)
        self.assertGreater(fresca.punteggio, vecchia.punteggio)

    def test_punteggio_sempre_tra_zero_e_cento(self):
        estrema = notizia(
            "Binance listing, ETF approvato dalla SEC, partnership, acquisizione, "
            "hack, mainnet e trimestrale record per Bitcoin Solana Nvidia"
        )
        valutata = newsradar.valuta(estrema, ASSET)
        self.assertTrue(0 <= valutata.punteggio <= 100)

    def test_classifica_ordina_e_taglia(self):
        notizie = [
            notizia("Binance listing di Bitcoin"),
            notizia("Nota generica senza rilevanza alcuna"),
            notizia("SEC approva ETF su Solana"),
        ]
        risultato = newsradar.classifica(notizie, ASSET, soglia=30, limite=2)
        self.assertEqual(len(risultato), 2)
        self.assertGreaterEqual(risultato[0].punteggio, risultato[1].punteggio)

    def test_notizia_senza_data_non_rompe_il_calcolo(self):
        senza_data = Notizia(titolo="Listing di Bitcoin", link="x", fonte="t", pubblicata=None)
        self.assertGreater(newsradar.valuta(senza_data, ASSET).punteggio, 0)


if __name__ == "__main__":
    unittest.main()

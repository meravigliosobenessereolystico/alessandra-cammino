"""Verifiche sulla trasformazione delle risposte delle fonti, senza rete."""

import unittest

from ollyia.http import FetchError
from ollyia.sources import crypto, stocks

GIORNO_MS = 86_400_000
BASE_MS = 1_767_225_600_000  # 01/01/2026 UTC


def payload_market_chart(n=5):
    return {
        "prices": [[BASE_MS + i * GIORNO_MS, 100.0 + i] for i in range(n)],
        "total_volumes": [[BASE_MS + i * GIORNO_MS, 1000.0 + i] for i in range(n)],
    }


class TestFonteCripto(unittest.TestCase):
    def test_serie_costruita_in_ordine_cronologico(self):
        serie = crypto.costruisci_serie(payload_market_chart(), "bitcoin", "Bitcoin", "usd")
        self.assertEqual(len(serie), 5)
        self.assertEqual(serie.chiusure, [100.0, 101.0, 102.0, 103.0, 104.0])
        self.assertEqual(serie.date, sorted(serie.date))
        self.assertEqual(serie.valuta, "USD")

    def test_massimi_e_minimi_allineati_alla_chiusura(self):
        """La serie giornaliera di CoinGecko non ha massimi e minimi reali."""
        serie = crypto.costruisci_serie(payload_market_chart(), "bitcoin", "Bitcoin", "usd")
        self.assertEqual(serie.massimi, serie.chiusure)
        self.assertEqual(serie.minimi, serie.chiusure)
        self.assertTrue(serie.valida(minimo_barre=5))

    def test_volumi_agganciati_al_giorno_giusto(self):
        serie = crypto.costruisci_serie(payload_market_chart(), "bitcoin", "Bitcoin", "usd")
        self.assertEqual(serie.volumi, [1000.0, 1001.0, 1002.0, 1003.0, 1004.0])

    def test_volumi_mancanti_diventano_zero(self):
        dati = payload_market_chart()
        dati["total_volumes"] = []
        serie = crypto.costruisci_serie(dati, "bitcoin", "Bitcoin", "usd")
        self.assertEqual(serie.volumi, [0.0] * 5)

    def test_piu_punti_nello_stesso_giorno_tengono_l_ultimo(self):
        dati = {
            "prices": [[BASE_MS, 100.0], [BASE_MS + 3600_000, 105.0]],
            "total_volumes": [],
        }
        serie = crypto.costruisci_serie(dati, "bitcoin", "Bitcoin", "usd")
        self.assertEqual(serie.chiusure, [105.0])

    def test_risposta_senza_prezzi_da_errore(self):
        with self.assertRaises(FetchError):
            crypto.costruisci_serie({"total_volumes": []}, "bitcoin", "Bitcoin", "usd")
        with self.assertRaises(FetchError):
            crypto.costruisci_serie({"prices": []}, "bitcoin", "Bitcoin", "usd")


class TestFonteAzioni(unittest.TestCase):
    def test_simbolo_americano_ottiene_il_suffisso(self):
        self.assertEqual(stocks._simbolo_stooq("AAPL"), "aapl.us")

    def test_simbolo_gia_qualificato_resta_invariato(self):
        self.assertEqual(stocks._simbolo_stooq("ENI.IT"), "eni.it")


if __name__ == "__main__":
    unittest.main()

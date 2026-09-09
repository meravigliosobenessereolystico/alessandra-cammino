"""Verifiche sugli indicatori tecnici, con valori calcolati a mano."""

import unittest

from ollyia.analysis import indicators as ind


class TestIndicatori(unittest.TestCase):
    def test_sma_media_semplice(self):
        self.assertEqual(ind.sma([1, 2, 3, 4, 5], 5), 3)
        self.assertEqual(ind.sma([1, 2, 3, 4, 5], 2), 4.5)

    def test_dati_insufficienti_restituisce_none(self):
        self.assertIsNone(ind.sma([1, 2], 5))
        self.assertIsNone(ind.rsi([1, 2, 3], 14))
        self.assertIsNone(ind.macd([1, 2, 3]))
        self.assertIsNone(ind.atr([1], [1], [1]))
        self.assertIsNone(ind.zscore([1, 2], 20))

    def test_ema_reagisce_piu_della_sma(self):
        valori = [10.0] * 20 + [20.0] * 5
        media_esponenziale = ind.ema(valori, 10)
        media_semplice = ind.sma(valori, 10)
        self.assertGreater(media_esponenziale, media_semplice)

    def test_rsi_serie_sempre_in_salita(self):
        # Senza perdite l'RSI e' 100 per definizione.
        self.assertEqual(ind.rsi([float(i) for i in range(1, 40)], 14), 100.0)

    def test_rsi_serie_sempre_in_discesa(self):
        valori = [float(i) for i in range(40, 1, -1)]
        self.assertAlmostEqual(ind.rsi(valori, 14), 0.0, places=6)

    def test_rsi_resta_nel_suo_intervallo(self):
        valori = [10, 11, 10.5, 12, 11.8, 13, 12.5, 14, 13.2, 15,
                  14.4, 16, 15.1, 17, 16.3, 18, 17.2, 19, 18.4, 20]
        valore = ind.rsi(valori, 14)
        self.assertTrue(0 <= valore <= 100)

    def test_zscore_individua_il_picco(self):
        volumi = [100.0] * 20 + [1000.0]
        self.assertGreater(ind.zscore(volumi, 20), 3)

    def test_zscore_zero_se_nulla_si_muove(self):
        # Serie piatta e ultimo valore uguale: nessuno scostamento.
        self.assertEqual(ind.zscore([100.0] * 25, 20), 0.0)

    def test_zscore_limitato_su_base_piatta(self):
        # Il picco su base immobile e' saturato invece di diventare infinito.
        self.assertEqual(ind.zscore([100.0] * 20 + [1000.0], 20), 10.0)
        self.assertEqual(ind.zscore([100.0] * 20 + [1.0], 20), -10.0)

    def test_variazione_percentuale(self):
        self.assertAlmostEqual(ind.variazione_percentuale([100, 110], 1), 10.0)
        self.assertIsNone(ind.variazione_percentuale([100], 1))
        self.assertIsNone(ind.variazione_percentuale([0, 110], 1))

    def test_donchian_esclude_la_barra_corrente(self):
        massimi = [float(i) for i in range(1, 22)]  # ultimo = 21
        # Il massimo delle 20 barre precedenti e' 20, non 21.
        self.assertEqual(ind.massimo_donchian(massimi, 20), 20.0)
        self.assertEqual(ind.minimo_donchian(massimi, 20), 1.0)

    def test_drawdown(self):
        self.assertAlmostEqual(ind.drawdown_da_massimo([100, 200, 150]), -25.0)
        self.assertIsNone(ind.drawdown_da_massimo([]))

    def test_atr_positivo(self):
        massimi = [11.0 + i for i in range(20)]
        minimi = [9.0 + i for i in range(20)]
        chiusure = [10.0 + i for i in range(20)]
        self.assertGreater(ind.atr(massimi, minimi, chiusure, 14), 0)


if __name__ == "__main__":
    unittest.main()


class TestFormato(unittest.TestCase):
    """La leggibilita' dei numeri e' parte del prodotto, non un dettaglio."""

    def test_prezzo_alto_senza_notazione_scientifica(self):
        from ollyia.formato import prezzo
        self.assertEqual(prezzo(108123.45, "USD"), "108,123 USD")
        self.assertNotIn("e+", prezzo(108123.45))

    def test_prezzo_medio_con_due_decimali(self):
        from ollyia.formato import prezzo
        self.assertEqual(prezzo(153.2678, "USD"), "153.27 USD")

    def test_prezzo_sotto_l_unita(self):
        from ollyia.formato import prezzo
        self.assertEqual(prezzo(0.2725), "0.2725")

    def test_moneta_da_frazioni_di_centesimo(self):
        from ollyia.formato import prezzo
        self.assertEqual(prezzo(0.00001234), "0.00001234")

    def test_valore_mancante_e_zero(self):
        from ollyia.formato import prezzo
        self.assertEqual(prezzo(None), "n/d")
        self.assertEqual(prezzo(0.0), "0")

    def test_deviazioni_limitate(self):
        from ollyia.formato import deviazioni
        self.assertEqual(deviazioni(2.34), "2.3")
        self.assertEqual(deviazioni(74.3), "oltre 10")

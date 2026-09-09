"""Verifiche del motore a regole, con serie costruite apposta."""

import unittest

from ollyia.analysis.signals import RIALZISTA, RIBASSISTA, analizza
from ollyia.config import Soglie
from ollyia.sources import SerieStorica


def serie_finta(chiusure, volumi=None, nome="Prova", tipo="cripto") -> SerieStorica:
    """Costruisce una serie coerente: massimi e minimi attorno alla chiusura."""
    serie = SerieStorica(id="prova", nome=nome, tipo=tipo, fonte="test")
    for i, chiusura in enumerate(chiusure):
        serie.date.append(f"2026-01-{(i % 28) + 1:02d}")
        serie.aperture.append(chiusura * 0.995)
        serie.massimi.append(chiusura * 1.01)
        serie.minimi.append(chiusura * 0.99)
        serie.chiusure.append(chiusura)
    serie.volumi = volumi if volumi is not None else [1000.0] * len(chiusure)
    return serie


class TestSegnali(unittest.TestCase):
    def setUp(self):
        self.soglie = Soglie()

    def test_dati_insufficienti_non_solleva_eccezioni(self):
        analisi = analizza(serie_finta([1, 2, 3]), self.soglie)
        self.assertTrue(analisi.errore)
        self.assertEqual(analisi.segnali, [])
        self.assertEqual(analisi.punteggio, 0)

    def test_tendenza_al_rialzo_produce_punteggio_positivo(self):
        chiusure = [100 * (1.01 ** i) for i in range(120)]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        self.assertGreater(analisi.punteggio, 0)
        self.assertIn("rialzista", analisi.giudizio)
        codici = {s.codice for s in analisi.segnali}
        self.assertIn("tendenza_su", codici)

    def test_tendenza_al_ribasso_produce_punteggio_negativo(self):
        chiusure = [100 * (0.99 ** i) for i in range(120)]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        self.assertLess(analisi.punteggio, 0)
        self.assertIn("ribassista", analisi.giudizio)

    def test_rottura_al_rialzo_riconosciuta(self):
        # Novanta giorni piatti, poi lo scatto: e' il caso descritto dall'utente.
        chiusure = [100.0] * 90 + [130.0]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        rotture = [s for s in analisi.segnali if s.codice == "rottura_rialzo"]
        self.assertEqual(len(rotture), 1)
        self.assertEqual(rotture[0].direzione, RIALZISTA)
        self.assertGreaterEqual(rotture[0].forza, 60)

    def test_scatto_di_prezzo_oltre_soglia(self):
        chiusure = [100.0] * 90 + [115.0]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        scatti = [s for s in analisi.segnali if s.codice == "scatto_prezzo"]
        self.assertTrue(scatti)
        self.assertEqual(scatti[0].direzione, RIALZISTA)

    def test_volume_anomalo_riconosciuto(self):
        chiusure = [100 + i * 0.1 for i in range(60)]
        volumi = [1000.0 + (i % 7) * 10 for i in range(59)] + [50000.0]
        analisi = analizza(serie_finta(chiusure, volumi), self.soglie)
        self.assertIn("volume_anomalo", {s.codice for s in analisi.segnali})

    def test_crollo_genera_segnale_ribassista(self):
        chiusure = [100.0] * 90 + [80.0]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        direzioni = {s.direzione for s in analisi.segnali}
        self.assertIn(RIBASSISTA, direzioni)
        self.assertIn("rottura_ribasso", {s.codice for s in analisi.segnali})

    def test_punteggio_resta_nei_limiti(self):
        for chiusure in ([100 * (1.05 ** i) for i in range(120)],
                         [100 * (0.95 ** i) for i in range(120)]):
            analisi = analizza(serie_finta(chiusure), self.soglie)
            self.assertTrue(-100 <= analisi.punteggio <= 100)
            self.assertTrue(0 <= analisi.rilevanza <= 100)

    def test_misure_sempre_presenti(self):
        analisi = analizza(serie_finta([100 + i for i in range(120)]), self.soglie)
        for chiave in ("rsi14", "ema20", "atr14", "stop_suggerito", "variazione_24h"):
            self.assertIn(chiave, analisi.misure)

    def test_stop_suggerito_sotto_il_prezzo(self):
        analisi = analizza(serie_finta([100 + i for i in range(120)]), self.soglie)
        self.assertLess(analisi.misure["stop_suggerito"], analisi.prezzo)

    def test_rsi_basso_in_discesa_non_e_segnale_di_acquisto(self):
        """La trappola classica: comprare solo perche' l'RSI e' compresso."""
        chiusure = [100 * (0.99 ** i) for i in range(120)]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        codici = {s.codice: s for s in analisi.segnali}
        self.assertIn("rsi_compresso_in_discesa", codici)
        self.assertNotIn("rsi_compresso", codici)
        self.assertEqual(codici["rsi_compresso_in_discesa"].direzione, "neutro")
        self.assertLess(analisi.punteggio, -50)

    def test_rsi_alto_in_salita_non_e_segnale_di_vendita(self):
        chiusure = [100 * (1.01 ** i) for i in range(120)]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        codici = {s.codice for s in analisi.segnali}
        self.assertIn("rsi_tirato_in_tendenza", codici)
        self.assertNotIn("rsi_tirato", codici)

    def test_i_neutri_non_diluiscono_il_punteggio(self):
        chiusure = [100 * (0.99 ** i) for i in range(120)]
        analisi = analizza(serie_finta(chiusure), self.soglie)
        direzionali = [s for s in analisi.segnali if s.direzione != "neutro"]
        atteso = round(-sum(s.forza for s in direzionali) / len(direzionali) * 1.5)
        self.assertEqual(analisi.punteggio, max(-100, atteso))

    def test_soglie_personalizzate_cambiano_i_segnali(self):
        chiusure = [100.0] * 90 + [104.0]  # +4%: sotto la soglia standard di 8%
        standard = analizza(serie_finta(chiusure), Soglie())
        sensibile = analizza(serie_finta(chiusure), Soglie(variazione_24h=3.0))
        self.assertNotIn("scatto_prezzo", {s.codice for s in standard.segnali})
        self.assertIn("scatto_prezzo", {s.codice for s in sensibile.segnali})


if __name__ == "__main__":
    unittest.main()

"""Verifiche su configurazione e memoria degli avvisi."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ollyia.config import ConfigError, carica
from ollyia.modello import CONFIG_ESEMPIO
from ollyia.state import Stato


class TestConfigurazione(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.percorso = Path(self.cartella.name) / "config.toml"

    def tearDown(self):
        self.cartella.cleanup()

    def test_il_modello_di_esempio_si_carica(self):
        self.percorso.write_text(CONFIG_ESEMPIO, encoding="utf-8")
        config = carica(self.percorso)
        self.assertTrue(config.cripto)
        self.assertTrue(config.azioni)
        self.assertEqual(config.fuso_orario, "Europe/Rome")
        self.assertTrue(config.notifiche.telegram_attivo)

    def test_alias_finiscono_nei_termini_di_ricerca(self):
        self.percorso.write_text(CONFIG_ESEMPIO, encoding="utf-8")
        bitcoin = next(a for a in carica(self.percorso).cripto if a.id == "bitcoin")
        self.assertIn("BTC", bitcoin.termini_ricerca)
        self.assertIn("Bitcoin", bitcoin.termini_ricerca)

    def test_config_senza_asset_viene_rifiutata(self):
        self.percorso.write_text('[soglie]\npunteggio_avviso = 50\n', encoding="utf-8")
        with self.assertRaises(ConfigError):
            carica(self.percorso)

    def test_toml_malformato_da_errore_chiaro(self):
        self.percorso.write_text('[[cripto]\nid = "bitcoin"', encoding="utf-8")
        with self.assertRaises(ConfigError) as ctx:
            carica(self.percorso)
        self.assertIn("malformato", str(ctx.exception))

    def test_asset_senza_id_viene_rifiutato(self):
        self.percorso.write_text('[[cripto]]\nnome = "Senza id"\n', encoding="utf-8")
        with self.assertRaises(ConfigError):
            carica(self.percorso)

    def test_file_mancante_da_errore_chiaro(self):
        with self.assertRaises(ConfigError):
            carica(Path(self.cartella.name) / "inesistente.toml")

    def test_chiavi_sconosciute_nelle_soglie_vengono_ignorate(self):
        self.percorso.write_text(
            '[[cripto]]\nid = "bitcoin"\n\n[soglie]\ninventata = 1\nvariazione_24h = 3.5\n',
            encoding="utf-8",
        )
        config = carica(self.percorso)
        self.assertEqual(config.soglie.variazione_24h, 3.5)


class TestStato(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.percorso = Path(self.cartella.name) / "stato.json"

    def tearDown(self):
        self.cartella.cleanup()

    def test_un_avviso_non_viene_mandato_due_volte(self):
        stato = Stato(self.percorso)
        chiave = Stato.chiave("mercato", "bitcoin", "rottura_rialzo")
        self.assertFalse(stato.gia_inviato(chiave))
        stato.segna(chiave)
        stato.salva()

        ricaricato = Stato(self.percorso)
        self.assertTrue(ricaricato.gia_inviato(chiave))

    def test_chiavi_diverse_restano_distinte(self):
        self.assertNotEqual(Stato.chiave("a", "b"), Stato.chiave("a", "c"))

    def test_stato_corrotto_non_blocca_il_programma(self):
        self.percorso.write_text("{non json", encoding="utf-8")
        self.assertEqual(Stato(self.percorso).inviati, {})

    def test_le_voci_vecchie_vengono_eliminate(self):
        stato = Stato(self.percorso)
        stato.inviati = {"vecchia": 0.0, "recente": __import__("time").time()}
        stato.salva()
        ricaricato = Stato(self.percorso)
        self.assertNotIn("vecchia", ricaricato.inviati)
        self.assertIn("recente", ricaricato.inviati)


if __name__ == "__main__":
    unittest.main()


class TestLettoreTomlDiRiserva(unittest.TestCase):
    """Il lettore usato quando manca tomllib (Python precedenti al 3.11).

    Il confronto e' fatto contro tomllib quando c'e': deve dare lo stesso
    risultato, non uno simile.
    """

    def setUp(self):
        from ollyia import toml_minimo
        self.lettore = toml_minimo

    def _confronta_con_tomllib(self, testo):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib non disponibile in questa versione di Python")
        self.assertEqual(self.lettore.carica(testo), tomllib.loads(testo))

    def test_legge_il_config_di_esempio_come_tomllib(self):
        self._confronta_con_tomllib(CONFIG_ESEMPIO)

    def test_liste_su_piu_righe(self):
        self._confronta_con_tomllib('a = [\n  "uno",\n  "due",  # commento\n]\n')

    def test_tipi_di_base(self):
        self._confronta_con_tomllib(
            'i = 42\nf = 3.5\nneg = -7\nvero = true\nfalso = false\n'
            's = "ciao"\nletterale = \'grezza\'\n'
        )

    def test_cancelletto_dentro_una_stringa_non_e_un_commento(self):
        self._confronta_con_tomllib('s = "prezzo #1"  # questo si\n')

    def test_sequenze_di_escape(self):
        self._confronta_con_tomllib('s = "riga\\nnuova e \\"virgolette\\""\n')

    def test_elenchi_di_tabelle(self):
        self._confronta_con_tomllib('[[p]]\nid = "uno"\n[[p]]\nid = "due"\n')

    def test_tabelle_annidate(self):
        self._confronta_con_tomllib('[a.b]\nx = 1\n[a.c]\ny = 2\n')

    def test_rifiuta_i_file_malformati(self):
        for testo in ('a = [1, 2\n', 'a = "ciao\n', 'ciao\n', 'a = pippo\n'):
            with self.assertRaises(self.lettore.ErroreToml):
                self.lettore.carica(testo)

    def test_la_configurazione_funziona_anche_senza_tomllib(self):
        """Simula un Python 3.9: tomllib assente, deve funzionare lo stesso."""
        from ollyia import config as modulo_config
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        percorso = Path(cartella.name) / "config.toml"
        percorso.write_text(CONFIG_ESEMPIO, encoding="utf-8")

        with mock.patch.object(modulo_config, "tomllib", None):
            configurazione = carica(percorso)
        self.assertTrue(configurazione.cripto)
        self.assertTrue(configurazione.azioni)
        self.assertEqual(configurazione.soglie.punteggio_avviso, 60)
        self.assertTrue(configurazione.notifiche.telegram_attivo)

    def test_errore_chiaro_senza_tomllib(self):
        from ollyia import config as modulo_config
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        percorso = Path(cartella.name) / "config.toml"
        percorso.write_text('[[cripto]\nid = "bitcoin"', encoding="utf-8")

        with mock.patch.object(modulo_config, "tomllib", None):
            with self.assertRaises(ConfigError) as ctx:
                carica(percorso)
        self.assertIn("malformato", str(ctx.exception))

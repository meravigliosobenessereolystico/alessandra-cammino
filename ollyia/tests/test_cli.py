"""Verifiche sui comandi: deduplica degli avvisi e comportamento se l'invio fallisce."""

import argparse
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from ollyia import cli
from ollyia.config import Asset, Config, Notifiche, Soglie
from ollyia.radar import Avviso, Risultato


def risultato_finto(numero_avvisi=2):
    ris = Risultato(momento=datetime.now(timezone.utc))
    for i in range(numero_avvisi):
        ris.avvisi.append(
            Avviso(chiave=f"mercato:asset{i}:rottura_rialzo:5",
                   titolo=f"Asset {i} - impostazione rialzista",
                   dettaglio="motivo", priorita=70 + i, tipo="mercato")
        )
    return ris


class TestComandoScan(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.config = Config(
            asset=[Asset("cripto", "bitcoin", "Bitcoin", ["BTC"])],
            soglie=Soglie(),
            notifiche=Notifiche(telegram_attivo=True),
            feed_rss=[],
            cartella_dati=Path(self.cartella.name),
        )
        self.args = argparse.Namespace(config=None, prova=False, senza_notizie=True,
                                       solo_allarmi=False)

    def tearDown(self):
        self.cartella.cleanup()

    def _scan(self, invio_riuscito=True, risultato=None):
        canali = ["telegram"] if invio_riuscito else []
        with mock.patch.object(cli, "carica", return_value=self.config), \
             mock.patch.object(cli, "esegui", return_value=risultato or risultato_finto()), \
             mock.patch.object(cli, "invia", return_value=canali) as invio:
            with redirect_stdout(io.StringIO()):
                codice = cli.comando_scan(self.args)
        return codice, invio

    def test_primo_giro_invia_tutti_gli_avvisi(self):
        codice, invio = self._scan()
        self.assertEqual(codice, 0)
        invio.assert_called_once()

    def test_secondo_giro_non_ripete_gli_stessi_avvisi(self):
        self._scan()
        _, invio = self._scan()
        # Nessun avviso nuovo: non si manda nulla.
        invio.assert_not_called()

    def test_un_avviso_nuovo_viene_mandato_anche_dopo_i_vecchi(self):
        self._scan()
        _, invio = self._scan(risultato=risultato_finto(numero_avvisi=3))
        invio.assert_called_once()

    def test_se_l_invio_fallisce_gli_avvisi_restano_in_coda(self):
        """Segnarli come inviati quando la consegna e' fallita li perderebbe."""
        codice, _ = self._scan(invio_riuscito=False)
        self.assertEqual(codice, 1)
        self.assertFalse((Path(self.cartella.name) / "stato.json").exists())

        # Il giro successivo, con l'invio funzionante, li manda davvero.
        _, invio = self._scan(invio_riuscito=True)
        invio.assert_called_once()

    def test_modalita_prova_non_invia_e_non_salva(self):
        self.args.prova = True
        _, invio = self._scan()
        invio.assert_not_called()
        self.assertFalse((Path(self.cartella.name) / "stato.json").exists())


class TestParser(unittest.TestCase):
    def test_i_comandi_previsti_esistono(self):
        parser = cli.costruisci_parser()
        for comando in ("init", "scan", "report", "news", "prova-invio"):
            self.assertEqual(parser.parse_args([comando]).comando, comando)

    def test_comando_mancante_da_errore(self):
        with self.assertRaises(SystemExit):
            cli.costruisci_parser().parse_args([])


if __name__ == "__main__":
    unittest.main()

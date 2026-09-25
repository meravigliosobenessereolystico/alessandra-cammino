"""Allarmi di prezzo: configurazione, calcolo, memoria e riarmo."""

import argparse
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from ollyia import allarmi, cli
from ollyia.config import Allarme, Asset, Config, ConfigError, Notifiche, Soglie, carica


def ms(anno, mese, giorno, ora=0):
    return datetime(anno, mese, giorno, ora, tzinfo=timezone.utc).timestamp() * 1000


def config_con(*voci, cartella="."):
    return Config(
        asset=[Asset("cripto", "venice-token", "Venice Token", ["VVV"])],
        soglie=Soglie(), notifiche=Notifiche(telegram_attivo=True), feed_rss=[],
        cartella_dati=Path(cartella), allarmi=list(voci),
    )


class TestConfigurazioneAllarmi(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.percorso = Path(self.cartella.name) / "config.toml"

    def tearDown(self):
        self.cartella.cleanup()

    def _scrivi(self, testo):
        self.percorso.write_text('[[cripto]]\nid = "venice-token"\nnome = "Venice"\n\n' + testo,
                                 encoding="utf-8")
        return carica(self.percorso)

    def test_allarme_completo(self):
        config = self._scrivi('[[allarmi]]\nid = "venice-token"\nprezzo = 25.08\n'
                              'direzione = "sotto"\nnota = "38,2%"\n')
        a = config.allarmi[0]
        self.assertEqual((a.prezzo, a.direzione, a.modo, a.tipo), (25.08, "sotto", "tocco", "cripto"))

    def test_tipo_ricavato_dagli_asset(self):
        self.percorso.write_text('[[azioni]]\nid = "NVDA"\n\n[[allarmi]]\nid = "NVDA"\n'
                                 'prezzo = 100\ndirezione = "sotto"\n', encoding="utf-8")
        self.assertEqual(carica(self.percorso).allarmi[0].tipo, "azione")

    def test_errori_chiari(self):
        for voce in ('prezzo = 25\ndirezione = "sotto"\n',                      # manca id
                     'id = "x"\nprezzo = -3\ndirezione = "sotto"\n',             # prezzo negativo
                     'id = "x"\nprezzo = 25\ndirezione = "giu"\n',               # direzione
                     'id = "x"\nprezzo = 25\ndirezione = "sotto"\nmodo = "mese"\n'):
            with self.assertRaises(ConfigError):
                self._scrivi("[[allarmi]]\n" + voce)

    def test_nessun_allarme_e_lecito(self):
        self.assertEqual(self._scrivi("").allarmi, [])


class TestChiusuraSettimanale(unittest.TestCase):
    def test_cripto_usa_il_punto_delle_zero_del_lunedi(self):
        punti = [
            (ms(2026, 9, 20), 30.0),          # domenica 00:00: e' la chiusura di sabato
            (ms(2026, 9, 21), 33.0),          # lunedi' 00:00: chiusura di domenica 20
            (ms(2026, 9, 22), 31.0),
            (ms(2026, 9, 25, 14), 29.0),      # venerdi' pomeriggio: prezzo in tempo reale
        ]
        fine, valore = allarmi.chiusura_settimanale_da_punti(punti)
        self.assertEqual((fine, valore), (date(2026, 9, 20), 33.0))

    def test_cripto_ignora_il_punto_in_tempo_reale(self):
        # Se l'ultimo punto cade per caso lunedi' a mezzanotte, non e' ancora una chiusura.
        punti = [(ms(2026, 9, 14), 20.0), (ms(2026, 9, 18), 25.0), (ms(2026, 9, 21), 33.0)]
        fine, valore = allarmi.chiusura_settimanale_da_punti(punti)
        self.assertEqual((fine, valore), (date(2026, 9, 13), 20.0))

    def test_cripto_senza_lunedi(self):
        self.assertIsNone(allarmi.chiusura_settimanale_da_punti([(ms(2026, 9, 22), 1.0)]))

    def test_azioni_ultima_seduta_prima_del_lunedi(self):
        date_iso = ["2026-09-17", "2026-09-18", "2026-09-21", "2026-09-22"]
        fine, valore = allarmi.chiusura_settimanale_da_serie(
            date_iso, [10.0, 11.0, 12.0, 13.0], oggi=date(2026, 9, 24))
        self.assertEqual((fine, valore), (date(2026, 9, 18), 11.0))


class TestValutazione(unittest.TestCase):
    def _valuta(self, allarme, prezzo_attuale, punti=None):
        config = config_con(allarme)
        with mock.patch.object(allarmi.crypto, "istantanea_mercato",
                               return_value={"venice-token": {"current_price": prezzo_attuale}}), \
             mock.patch.object(allarmi.crypto, "punti_grezzi", return_value=punti or []):
            return allarmi.valuta(config)[0]

    def test_tocco_sotto(self):
        a = Allarme("venice-token", 25.08, "sotto")
        self.assertFalse(self._valuta(a, 30.64).scattato)
        esito = self._valuta(a, 25.0)
        self.assertTrue(esito.scattato)
        self.assertIn("sceso", esito.titolo)
        self.assertIn("Venice Token", esito.titolo)

    def test_tocco_sopra(self):
        a = Allarme("venice-token", 34.37, "sopra")
        self.assertTrue(self._valuta(a, 34.5).scattato)
        self.assertFalse(self._valuta(a, 34.0).scattato)

    def test_distanza_dal_livello(self):
        esito = self._valuta(Allarme("venice-token", 25.08, "sotto"), 30.642)
        self.assertAlmostEqual(esito.distanza, -18.15, places=1)

    def test_riarmo_solo_oltre_l_isteresi(self):
        a = Allarme("venice-token", 25.0, "sotto")
        self.assertFalse(self._valuta(a, 25.3).riarmabile)   # appena sopra: no
        self.assertTrue(self._valuta(a, 25.6).riarmabile)    # oltre il 2%: si'

    def test_chiusura_settimanale(self):
        punti = [(ms(2026, 9, 21), 35.0), (ms(2026, 9, 25, 14), 30.0)]
        a = Allarme("venice-token", 34.37, "sopra", modo="chiusura_settimanale")
        esito = self._valuta(a, 30.0, punti)
        self.assertTrue(esito.scattato)          # conta la chiusura (35), non il prezzo di adesso (30)
        self.assertIn("20/09/2026", esito.riferimento)
        self.assertTrue(esito.chiave.endswith("2026-09-20"))

    def test_fonte_giu_non_blocca(self):
        from ollyia.http import FetchError
        config = config_con(Allarme("venice-token", 25.0, "sotto"))
        with mock.patch.object(allarmi.crypto, "istantanea_mercato", side_effect=FetchError("giu")), \
             mock.patch.object(allarmi.crypto, "punti_grezzi", side_effect=FetchError("giu")):
            esito = allarmi.valuta(config)[0]
        self.assertTrue(esito.errore)
        self.assertFalse(esito.scattato)


class TestScanConAllarmi(unittest.TestCase):
    """La sequenza vera: scatta, non si ripete, si riarma, riscatta."""

    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.config = config_con(Allarme("venice-token", 25.0, "sotto", nota="prima tranche"),
                                 cartella=self.cartella.name)
        self.args = argparse.Namespace(config=None, prova=False, senza_notizie=True, solo_allarmi=True)

    def tearDown(self):
        self.cartella.cleanup()

    def _scan(self, prezzo):
        with mock.patch.object(cli, "carica", return_value=self.config), \
             mock.patch.object(allarmi.crypto, "istantanea_mercato",
                               return_value={"venice-token": {"current_price": prezzo}}), \
             mock.patch.object(cli, "invia", return_value=["telegram"]) as invio, \
             redirect_stdout(io.StringIO()):
            cli.comando_scan(self.args)
        return invio

    def test_sequenza_completa(self):
        self.assertFalse(self._scan(30.0).called)       # lontano: niente
        invio = self._scan(24.9)                         # tocca: messaggio
        invio.assert_called_once()
        self.assertIn("prima tranche", invio.call_args[0][2])
        self.assertFalse(self._scan(24.5).called)       # resta sotto: nessuna ripetizione
        self.assertFalse(self._scan(25.2).called)       # risale di poco: ancora nulla
        self.assertFalse(self._scan(26.0).called)       # risale oltre il 2%: si riarma in silenzio
        self._scan(24.8).assert_called_once()            # ritocca: nuovo messaggio

    def test_solo_allarmi_non_esegue_l_analisi(self):
        with mock.patch.object(cli, "esegui") as analisi:
            self._scan(30.0)
        analisi.assert_not_called()


class TestTelegramESicurezza(unittest.TestCase):
    def test_il_token_non_finisce_nei_messaggi_di_errore(self):
        from ollyia.http import _senza_segreti
        url = "https://api.telegram.org/bot123456:AAHsegreto/sendMessage"
        self.assertEqual(_senza_segreti(url), "https://api.telegram.org/bot***/sendMessage")

    def test_markdown_rifiutato_reinvia_in_testo_semplice(self):
        from ollyia.http import FetchError
        from ollyia.notify import telegram
        chiamate = []

        def finto_post(url, messaggio):
            chiamate.append(dict(messaggio))
            if "parse_mode" in messaggio:
                raise FetchError("POST fallito (400): Bad Request: can't parse entities")
            return {"ok": True}

        with mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}), \
             mock.patch.object(telegram, "post_json", side_effect=finto_post):
            self.assertTrue(telegram.invia(config_con(), "link_con_underscore"))
        self.assertEqual(len(chiamate), 2)
        self.assertNotIn("parse_mode", chiamate[1])

    def test_altri_errori_telegram_non_riprovano(self):
        from ollyia.http import FetchError
        from ollyia.notify import telegram
        with mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}), \
             mock.patch.object(telegram, "post_json",
                               side_effect=FetchError("POST fallito (401): Unauthorized")) as post:
            self.assertFalse(telegram.invia(config_con(), "ciao"))
        self.assertEqual(post.call_count, 1)

    def test_certificati_mancanti_danno_istruzioni(self):
        import ssl
        import urllib.error
        from ollyia import http
        errore = urllib.error.URLError(ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED"))
        with mock.patch.object(http.urllib.request, "urlopen", side_effect=errore):
            with self.assertRaises(http.FetchError) as ctx:
                http.fetch("https://esempio.test", retries=3)
        self.assertIn("Install Certificates", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()


class TestUnaRichiestaPerAsset(unittest.TestCase):
    def test_fonte_giu_interrogata_una_sola_volta(self):
        """Cinque livelli sullo stesso asset: se la fonte e' giu', un solo tentativo."""
        from ollyia.http import FetchError
        livelli = [Allarme("venice-token", p, "sotto", modo="chiusura_settimanale")
                   for p in (25, 22, 19, 17, 15)]
        with mock.patch.object(allarmi.crypto, "istantanea_mercato", return_value={}), \
             mock.patch.object(allarmi.crypto, "punti_grezzi", side_effect=FetchError("giu")) as punti:
            esiti = allarmi.valuta(config_con(*livelli))
        self.assertEqual(punti.call_count, 1)
        self.assertTrue(all(e.errore for e in esiti))

"""Verifiche sull'analisi dei feed RSS e Atom, senza toccare la rete."""

import unittest
from datetime import datetime, timezone

from ollyia.sources import news

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <title>Test</title>
  <item>
    <title>Binance &amp; Coinbase: nuovo listing</title>
    <link>https://esempio.test/uno</link>
    <pubDate>Tue, 08 Sep 2026 10:00:00 GMT</pubDate>
    <description>&lt;p&gt;Testo con &lt;b&gt;tag&lt;/b&gt; dentro.&lt;/p&gt;</description>
  </item>
  <item>
    <title>Seconda notizia</title>
    <link>https://esempio.test/due</link>
  </item>
  <item>
    <title>Senza link</title>
  </item>
</channel></rss>
"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Notizia Atom</title>
    <link href="https://esempio.test/atom"/>
    <updated>2026-09-08T10:00:00Z</updated>
    <summary>Un riassunto</summary>
  </entry>
</feed>
"""


class TestAnalisiFeed(unittest.TestCase):
    def test_rss_estrae_le_voci_valide(self):
        voci = news._analizza_feed(RSS, "test")
        # La voce senza link viene scartata.
        self.assertEqual(len(voci), 2)
        self.assertEqual(voci[0].titolo, "Binance & Coinbase: nuovo listing")
        self.assertEqual(voci[0].link, "https://esempio.test/uno")

    def test_html_e_entita_vengono_ripuliti(self):
        voci = news._analizza_feed(RSS, "test")
        self.assertEqual(voci[0].sommario, "Testo con tag dentro.")

    def test_data_interpretata_in_utc(self):
        voci = news._analizza_feed(RSS, "test")
        self.assertEqual(voci[0].pubblicata, datetime(2026, 9, 8, 10, 0, tzinfo=timezone.utc))

    def test_voce_senza_data_resta_none(self):
        voci = news._analizza_feed(RSS, "test")
        self.assertIsNone(voci[1].pubblicata)
        self.assertIsNone(voci[1].ore_fa)

    def test_formato_atom_supportato(self):
        voci = news._analizza_feed(ATOM, "test")
        self.assertEqual(len(voci), 1)
        self.assertEqual(voci[0].link, "https://esempio.test/atom")
        self.assertEqual(voci[0].sommario, "Un riassunto")

    def test_xml_rotto_non_solleva_eccezioni(self):
        self.assertEqual(news._analizza_feed("<rss><item>rotto", "test"), [])
        self.assertEqual(news._analizza_feed("", "test"), [])

    def test_nome_fonte_dal_dominio(self):
        self.assertEqual(news._nome_fonte("https://www.coindesk.com/rss"), "coindesk.com")


if __name__ == "__main__":
    unittest.main()

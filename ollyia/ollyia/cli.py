"""Interfaccia da riga di comando di OllyIA.

Comandi:
  init          crea il file di configurazione
  scan          analisi + invio avvisi (da mettere in automatico)
  report        report completo su file, video e notifica
  news          solo radar notizie
  prova-invio   verifica che Telegram/email funzionino
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from ollyia import APP_NAME, DISCLAIMER, __version__, report as composizione
from ollyia.config import Config, ConfigError, carica
from ollyia.modello import CONFIG_ESEMPIO
from ollyia.notify import invia
from ollyia.radar import esegui
from ollyia.state import Stato

log = logging.getLogger("ollyia")


def _prepara_log(verboso: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verboso else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def comando_init(args: argparse.Namespace) -> int:
    destinazione = Path(args.percorso or "config.toml")
    if destinazione.exists() and not args.sovrascrivi:
        print(f"{destinazione} esiste gia'. Usa --sovrascrivi per rifarlo da capo.")
        return 1
    destinazione.write_text(CONFIG_ESEMPIO, encoding="utf-8")
    print(f"Creato {destinazione}.")
    print("Apri il file, metti le tue cripto e le tue azioni, poi lancia:")
    print("  python3 -m ollyia report")
    return 0


def _carica(args: argparse.Namespace) -> Config:
    config = carica(args.config)
    config.cartella_dati.mkdir(parents=True, exist_ok=True)
    return config


def comando_scan(args: argparse.Namespace) -> int:
    """Analisi periodica: manda solo cio' che non e' gia' stato mandato."""
    config = _carica(args)
    risultato = esegui(config, con_notizie=not args.senza_notizie)

    stato = Stato(config.cartella_dati / "stato.json")
    nuovi = []
    for avviso in risultato.avvisi:
        chiave = Stato.chiave(avviso.chiave)
        if stato.gia_inviato(chiave):
            continue
        nuovi.append(avviso)
        stato.segna(chiave)

    if not nuovi:
        print("Nessun avviso nuovo.")
        stato.salva()
        return 0

    risultato.avvisi = nuovi
    titolo = f"{APP_NAME}: {len(nuovi)} avvisi — {risultato.momento.strftime('%d/%m %H:%M')}"
    corpo = composizione.sintesi_avvisi(risultato)

    if args.prova:
        print(f"[PROVA, niente invio]\n{titolo}\n\n{corpo}")
        return 0

    canali = invia(config, titolo, corpo)
    attivi = config.notifiche.telegram_attivo or config.notifiche.email_attivo
    if attivi and not canali:
        # Nessun canale ha funzionato: non li segniamo come inviati, cosi' la
        # prossima esecuzione riprova invece di perderli.
        log.error("invio fallito su tutti i canali: gli avvisi restano in coda")
        return 1

    log.info("avvisi inviati su: %s", ", ".join(canali) or "schermo")
    stato.salva()
    return 0


def comando_report(args: argparse.Namespace) -> int:
    """Report completo: sempre generato, anche senza avvisi."""
    config = _carica(args)
    risultato = esegui(config, con_notizie=not args.senza_notizie, ore_notizie=args.ore)

    testo = composizione.markdown(risultato)
    nome = f"report-{risultato.momento.strftime('%Y-%m-%d')}"
    percorso_md = config.cartella_dati / f"{nome}.md"
    percorso_html = config.cartella_dati / f"{nome}.html"
    percorso_md.write_text(testo, encoding="utf-8")
    percorso_html.write_text(composizione.html(risultato), encoding="utf-8")

    print(testo)
    print(f"\n[salvato in {percorso_md} e {percorso_html}]", file=sys.stderr)

    if args.invia:
        titolo = f"{APP_NAME} — report del {risultato.momento.strftime('%d/%m/%Y')}"
        invia(config, titolo, composizione.sintesi_avvisi(risultato, limite=8))
    return 0


def comando_news(args: argparse.Namespace) -> int:
    config = _carica(args)
    risultato = esegui(config, con_notizie=True, ore_notizie=args.ore)
    if not risultato.notizie:
        print("Nessuna notizia rilevante trovata nel periodo richiesto.")
        return 0
    for voce in risultato.notizie:
        asset = ", ".join(voce.asset_collegati) or "generale"
        print(f"[{voce.punteggio:3d}] {voce.notizia.titolo}")
        print(f"       {asset} | {voce.etichetta} | {voce.notizia.fonte}")
        print(f"       {voce.notizia.link}\n")
    print(DISCLAIMER)
    return 0


def comando_prova_invio(args: argparse.Namespace) -> int:
    config = _carica(args)
    canali = invia(
        config,
        f"{APP_NAME}: prova di invio",
        "Se leggi questo messaggio, le notifiche funzionano.",
    )
    if canali:
        print(f"Inviato su: {', '.join(canali)}")
        return 0
    print("Nessun canale ha funzionato. Controlla token e variabili d'ambiente.")
    return 1


def costruisci_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ollyia",
        description=f"{APP_NAME} — radar personale per cripto e azioni. {DISCLAIMER}",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--config", help="percorso del config.toml")
    parser.add_argument("-v", "--verboso", action="store_true", help="log dettagliato")
    sotto = parser.add_subparsers(dest="comando", required=True)

    p_init = sotto.add_parser("init", help="crea il file di configurazione")
    p_init.add_argument("percorso", nargs="?", help="dove scrivere il config.toml")
    p_init.add_argument("--sovrascrivi", action="store_true")
    p_init.set_defaults(funzione=comando_init)

    p_scan = sotto.add_parser("scan", help="analizza e manda solo gli avvisi nuovi")
    p_scan.add_argument("--prova", action="store_true", help="mostra senza inviare")
    p_scan.add_argument("--senza-notizie", action="store_true")
    p_scan.set_defaults(funzione=comando_scan)

    p_report = sotto.add_parser("report", help="report completo su file e a schermo")
    p_report.add_argument("--invia", action="store_true", help="manda anche la sintesi")
    p_report.add_argument("--senza-notizie", action="store_true")
    p_report.add_argument("--ore", type=int, default=24, help="finestra notizie (default 24)")
    p_report.set_defaults(funzione=comando_report)

    p_news = sotto.add_parser("news", help="solo il radar notizie")
    p_news.add_argument("--ore", type=int, default=24)
    p_news.set_defaults(funzione=comando_news)

    p_prova = sotto.add_parser("prova-invio", help="verifica Telegram/email")
    p_prova.set_defaults(funzione=comando_prova_invio)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = costruisci_parser()
    args = parser.parse_args(argv)
    _prepara_log(args.verboso)
    try:
        return args.funzione(args)
    except ConfigError as exc:
        print(f"Errore di configurazione: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130

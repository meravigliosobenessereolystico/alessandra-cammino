"""Composizione del report: Markdown per Telegram e file, HTML per email/browser."""

from __future__ import annotations

import html as html_mod

from ollyia import DISCLAIMER
from ollyia.formato import prezzo as fmt_prezzo
from ollyia.radar import Risultato
from ollyia.analysis.signals import Analisi

FRECCE = {
    "impostazione rialzista": "▲▲",
    "leggermente rialzista": "▲",
    "laterale / nessuna direzione chiara": "=",
    "leggermente ribassista": "▼",
    "impostazione ribassista": "▼▼",
}


def _numero(valore: float | None, suffisso: str = "", cifre: int = 2) -> str:
    if valore is None:
        return "n/d"
    return f"{valore:,.{cifre}f}{suffisso}"


def _riga_asset(analisi: Analisi) -> str:
    if analisi.errore:
        return f"- **{analisi.nome}**: dati non disponibili ({analisi.errore})"

    misure = analisi.misure
    prezzo = fmt_prezzo(analisi.prezzo, analisi.valuta)
    return (
        f"- {FRECCE.get(analisi.giudizio, '=')} **{analisi.nome}** — {prezzo} | "
        f"24h {_numero(misure.get('variazione_24h'), '%')} | "
        f"7g {_numero(misure.get('variazione_7g'), '%')} | "
        f"RSI {_numero(misure.get('rsi14'), '', 0)} | "
        f"punteggio {analisi.punteggio:+d} ({analisi.giudizio})"
    )


def _sezione_asset(titolo: str, elenco: list[Analisi]) -> list[str]:
    if not elenco:
        return []
    righe = [f"## {titolo}", ""]
    righe += [_riga_asset(a) for a in elenco]
    righe.append("")
    return righe


def _sezione_allarmi(esiti) -> list[str]:
    if not esiti:
        return []
    righe = ["## Allarmi di prezzo", ""]
    for e in esiti:
        a = e.allarme
        tipo = " (chiusura settimanale)" if a.modo == "chiusura_settimanale" else ""
        if e.errore:
            righe.append(f"- ⚠️ {e.nome} {a.direzione} {fmt_prezzo(a.prezzo, '$')}{tipo}: {e.errore}")
            continue
        stato = "**SCATTATO**" if e.scattato else (
            f"manca {e.distanza:+.1f}%" if e.distanza is not None else "n/d")
        nota = f" — {a.nota}" if a.nota else ""
        righe.append(f"- {'🔔' if e.scattato else '·'} **{e.nome}** {a.direzione} "
                     f"{fmt_prezzo(a.prezzo, '$')}{tipo}: ora {fmt_prezzo(e.prezzo_attuale, '$')}, "
                     f"{stato}{nota}")
    righe.append("")
    return righe


def markdown(risultato: Risultato, *, esteso: bool = True, allarmi=None) -> str:
    """Report completo in Markdown."""
    righe = [
        f"# OllyIA — radar del {risultato.momento.strftime('%d/%m/%Y %H:%M')}",
        "",
    ]

    if risultato.avvisi:
        righe += ["## Da guardare subito", ""]
        for avviso in risultato.avvisi[:10]:
            righe.append(f"**[{avviso.priorita}] {avviso.titolo}**")
            if avviso.dettaglio:
                righe.append(avviso.dettaglio)
            if avviso.link:
                righe.append(avviso.link)
            righe.append("")
    else:
        righe += ["## Da guardare subito", "", "Niente sopra le soglie impostate.", ""]

    righe += _sezione_allarmi(allarmi)
    righe += _sezione_asset("Cripto", risultato.cripto)
    righe += _sezione_asset("Azioni", risultato.azioni)

    if esteso:
        for analisi in risultato.analisi:
            if analisi.errore or not analisi.segnali:
                continue
            righe += [f"### {analisi.nome} — lettura dei segnali", ""]
            righe += [f"- {s.spiegazione}" for s in
                      sorted(analisi.segnali, key=lambda s: s.forza, reverse=True)]
            stop = analisi.misure.get("stop_suggerito")
            if stop:
                righe.append(
                    f"- Riferimento di rischio: due ATR sotto il prezzo stanno a "
                    f"{fmt_prezzo(stop, analisi.valuta)} (livello tecnico, non un consiglio)."
                )
            righe.append("")

    if risultato.notizie:
        righe += ["## Radar notizie", ""]
        for voce in risultato.notizie[:15]:
            asset = ", ".join(voce.asset_collegati) or "generale"
            quando = voce.notizia.ore_fa
            eta = f"{quando:.0f}h fa" if quando is not None else "data ignota"
            righe.append(
                f"- **[{voce.punteggio}] {voce.notizia.titolo}** — {asset} · "
                f"{voce.etichetta} · {voce.notizia.fonte} · {eta}"
            )
            righe.append(f"  {voce.notizia.link}")
        righe.append("")

    if risultato.tendenze:
        nomi = ", ".join(t.get("name", "?") for t in risultato.tendenze[:7])
        righe += ["## Piu' cercate nelle ultime 24h", "", nomi, ""]

    if risultato.errori:
        righe += ["## Problemi durante la raccolta", ""]
        righe += [f"- {e}" for e in risultato.errori]
        righe.append("")

    righe += ["---", f"_{DISCLAIMER}_"]
    return "\n".join(righe)


def sintesi_avvisi(risultato: Risultato, limite: int = 6) -> str:
    """Versione breve, pensata per il messaggio Telegram di un avviso."""
    if not risultato.avvisi:
        return "Nessun avviso sopra le soglie."
    righe = []
    for avviso in risultato.avvisi[:limite]:
        righe.append(f"*[{avviso.priorita}]* {avviso.titolo}")
        if avviso.dettaglio:
            righe.append(avviso.dettaglio)
        if avviso.link:
            righe.append(avviso.link)
        righe.append("")
    righe.append(f"_{DISCLAIMER}_")
    return "\n".join(righe)


def html(risultato: Risultato, allarmi=None) -> str:
    """Versione HTML del report, per email o per aprirla nel browser."""
    corpo = html_mod.escape(markdown(risultato, allarmi=allarmi))
    return (
        "<!doctype html><html lang='it'><head><meta charset='utf-8'>"
        "<title>OllyIA</title><style>"
        "body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:820px;"
        "margin:2rem auto;padding:0 1rem;line-height:1.55;color:#1a1a1a;background:#fbfbf9}"
        "pre{white-space:pre-wrap;word-wrap:break-word;font-family:inherit}"
        "</style></head><body><pre>" + corpo + "</pre></body></html>"
    )

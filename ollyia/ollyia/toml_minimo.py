"""Lettore TOML di riserva per Python precedenti al 3.11.

Il modulo `tomllib` della libreria standard esiste solo dal 3.11, ma i Mac
arrivano con il 3.9 preinstallato. Per non costringere a installare Python,
qui c'e' un lettore del sottoinsieme di TOML che serve al config di OllyIA:

  [tabella]              e  [[tabella ripetuta]]
  chiave = "testo"       stringhe fra apici doppi o singoli
  chiave = 12  /  3.5    numeri interi e decimali
  chiave = true          booleani
  chiave = ["a", "b"]    liste, anche distribuite su piu' righe
  # commenti

Non copre l'intero standard TOML (date, tabelle in linea, stringhe multilinea).
Quando `tomllib` e' disponibile viene usato quello: questo e' solo il ripiego.
"""

from __future__ import annotations


class ErroreToml(ValueError):
    """Il testo non e' TOML valido, almeno per la parte che sappiamo leggere."""


_ESCAPE = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r",
           "b": "\b", "f": "\f", "/": "/"}


def _togli_commento(riga: str) -> str:
    """Rimuove il commento finale, ignorando i cancelletti dentro le stringhe."""
    dentro: str | None = None
    i = 0
    while i < len(riga):
        c = riga[i]
        if dentro:
            if c == "\\" and dentro == '"':
                i += 2  # sequenza di escape: salta il carattere successivo
                continue
            if c == dentro:
                dentro = None
        elif c in "\"'":
            dentro = c
        elif c == "#":
            return riga[:i]
        i += 1
    return riga


def _fuori_dalle_stringhe(testo: str):
    """Genera (indice, carattere) solo per i caratteri fuori dalle stringhe."""
    dentro: str | None = None
    i = 0
    while i < len(testo):
        c = testo[i]
        if dentro:
            if c == "\\" and dentro == '"':
                i += 2
                continue
            if c == dentro:
                dentro = None
        elif c in "\"'":
            dentro = c
        else:
            yield i, c
        i += 1


def _parentesi_aperte(testo: str) -> int:
    """Quante parentesi quadre restano aperte (le liste possono andare a capo)."""
    saldo = 0
    for _, c in _fuori_dalle_stringhe(testo):
        if c == "[":
            saldo += 1
        elif c == "]":
            saldo -= 1
    return saldo


def _stringa(testo: str) -> str:
    """Interpreta una stringa TOML fra apici doppi (con escape) o singoli."""
    apice = testo[0]
    if len(testo) < 2 or testo[-1] != apice:
        raise ErroreToml(f"stringa non chiusa: {testo}")
    corpo = testo[1:-1]
    if apice == "'":
        return corpo  # stringa letterale: nessun escape

    risultato = []
    i = 0
    while i < len(corpo):
        c = corpo[i]
        if c == "\\":
            if i + 1 >= len(corpo):
                raise ErroreToml(f"escape incompleto in: {testo}")
            successivo = corpo[i + 1]
            if successivo == "u":
                try:
                    risultato.append(chr(int(corpo[i + 2:i + 6], 16)))
                except ValueError as exc:
                    raise ErroreToml(f"escape unicode non valido in: {testo}") from exc
                i += 6
                continue
            if successivo not in _ESCAPE:
                raise ErroreToml(f"escape sconosciuto '\\{successivo}' in: {testo}")
            risultato.append(_ESCAPE[successivo])
            i += 2
            continue
        risultato.append(c)
        i += 1
    return "".join(risultato)


def _dividi_lista(corpo: str) -> list[str]:
    """Divide gli elementi di una lista sulle virgole di primo livello."""
    elementi: list[str] = []
    inizio = 0
    profondita = 0
    for i, c in _fuori_dalle_stringhe(corpo):
        if c == "[":
            profondita += 1
        elif c == "]":
            profondita -= 1
        elif c == "," and profondita == 0:
            elementi.append(corpo[inizio:i])
            inizio = i + 1
    elementi.append(corpo[inizio:])
    return [e for e in (x.strip() for x in elementi) if e]


def _valore(testo: str):
    """Converte il testo di un valore TOML nel corrispondente oggetto Python."""
    testo = testo.strip()
    if not testo:
        raise ErroreToml("valore mancante")

    if testo[0] == "[":
        if _parentesi_aperte(testo) != 0 or not testo.endswith("]"):
            raise ErroreToml(f"lista non chiusa: {testo}")
        return [_valore(e) for e in _dividi_lista(testo[1:-1])]

    if testo[0] in "\"'":
        return _stringa(testo)

    if testo == "true":
        return True
    if testo == "false":
        return False

    senza_separatori = testo.replace("_", "")
    try:
        return int(senza_separatori)
    except ValueError:
        pass
    try:
        return float(senza_separatori)
    except ValueError as exc:
        raise ErroreToml(f"valore non riconosciuto: {testo}") from exc


def _scendi(radice: dict, percorso: list[str]) -> dict:
    """Percorre (creando se serve) le tabelle annidate di un'intestazione."""
    corrente = radice
    for parte in percorso:
        successivo = corrente.setdefault(parte, {})
        if isinstance(successivo, list):
            successivo = successivo[-1]  # ultima tabella di un [[elenco]]
        if not isinstance(successivo, dict):
            raise ErroreToml(f"'{parte}' e' gia' un valore, non una tabella")
        corrente = successivo
    return corrente


def _righe_logiche(testo: str):
    """Unisce le righe fisiche in righe logiche: le liste possono andare a capo."""
    buffer = ""
    for numero, riga in enumerate(testo.splitlines(), start=1):
        pulita = _togli_commento(riga).strip()
        if not pulita and not buffer:
            continue
        buffer = f"{buffer} {pulita}".strip() if buffer else pulita
        if _parentesi_aperte(buffer) <= 0:
            yield numero, buffer
            buffer = ""
    if buffer:
        raise ErroreToml(f"lista mai chiusa: {buffer[:60]}")


def carica(testo: str) -> dict:
    """Legge un testo TOML e restituisce un dizionario, come tomllib.loads."""
    radice: dict = {}
    corrente = radice

    for numero, riga in _righe_logiche(testo):
        if riga.startswith("[["):
            if not riga.endswith("]]"):
                raise ErroreToml(f"riga {numero}: intestazione '[[...]]' malformata")
            percorso = [p.strip() for p in riga[2:-2].split(".")]
            genitore = _scendi(radice, percorso[:-1])
            elenco = genitore.setdefault(percorso[-1], [])
            if not isinstance(elenco, list):
                raise ErroreToml(f"riga {numero}: '{percorso[-1]}' non e' un elenco")
            corrente = {}
            elenco.append(corrente)
            continue

        if riga.startswith("["):
            if not riga.endswith("]"):
                raise ErroreToml(f"riga {numero}: intestazione '[...]' malformata")
            corrente = _scendi(radice, [p.strip() for p in riga[1:-1].split(".")])
            continue

        if "=" not in riga:
            raise ErroreToml(f"riga {numero}: non e' ne' un'intestazione ne' un'assegnazione")

        chiave, _, valore = riga.partition("=")
        chiave = chiave.strip()
        if chiave[:1] in "\"'":
            chiave = _stringa(chiave)
        if not chiave:
            raise ErroreToml(f"riga {numero}: chiave vuota")
        corrente[chiave] = _valore(valore)

    return radice

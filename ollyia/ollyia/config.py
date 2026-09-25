"""Lettura e validazione del file di configurazione (config.toml)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from ollyia import toml_minimo

try:  # tomllib e' nella libreria standard dal Python 3.11
    import tomllib
except ImportError:  # i Mac arrivano con il 3.9: usiamo il lettore di riserva
    tomllib = None

CONFIG_NAMES = ("config.toml", "ollyia.toml")


class ConfigError(RuntimeError):
    """Configurazione mancante o malformata."""


def _leggi_toml(testo: str) -> dict:
    """Legge il TOML con tomllib se c'e', altrimenti con il lettore di riserva."""
    if tomllib is not None:
        return tomllib.loads(testo)
    return toml_minimo.carica(testo)


@dataclass
class Asset:
    """Un titolo osservato, cripto o azione."""

    tipo: str  # "cripto" oppure "azione"
    id: str  # id CoinGecko (es. "bitcoin") o ticker (es. "AAPL")
    nome: str
    alias: list[str] = field(default_factory=list)

    @property
    def termini_ricerca(self) -> list[str]:
        """Parole con cui riconoscere l'asset dentro le notizie."""
        termini = {self.nome, self.id, *self.alias}
        return [t for t in termini if t]


@dataclass
class Soglie:
    """Parametri che decidono quando un segnale merita un avviso."""

    punteggio_avviso: int = 60
    rsi_ipervenduto: float = 30.0
    rsi_ipercomprato: float = 70.0
    volume_zscore: float = 2.0
    variazione_24h: float = 8.0
    finestra_breakout: int = 20
    punteggio_notizia: int = 50


@dataclass
class Notifiche:
    telegram_attivo: bool = False
    telegram_token_env: str = "TELEGRAM_BOT_TOKEN"
    telegram_chat_env: str = "TELEGRAM_CHAT_ID"
    email_attivo: bool = False
    email_destinatario: str = ""
    email_mittente: str = ""
    smtp_host: str = ""
    smtp_porta: int = 587
    smtp_utente_env: str = "SMTP_USER"
    smtp_password_env: str = "SMTP_PASSWORD"


DIREZIONI = ("sopra", "sotto")
MODI = ("tocco", "chiusura_settimanale")


@dataclass
class Allarme:
    """Un livello di prezzo da sorvegliare, in dollari."""

    id: str
    prezzo: float
    direzione: str  # "sopra" o "sotto"
    modo: str = "tocco"  # "tocco" o "chiusura_settimanale"
    nota: str = ""
    tipo: str = "cripto"


@dataclass
class Config:
    asset: list[Asset]
    soglie: Soglie
    notifiche: Notifiche
    feed_rss: list[str]
    lingua_notizie: str = "it"
    fuso_orario: str = "Europe/Rome"
    cartella_dati: Path = Path("dati")
    percorso: Path | None = None
    allarmi: list[Allarme] = field(default_factory=list)

    @property
    def cripto(self) -> list[Asset]:
        return [a for a in self.asset if a.tipo == "cripto"]

    @property
    def azioni(self) -> list[Asset]:
        return [a for a in self.asset if a.tipo == "azione"]


FEED_PREDEFINITI = [
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://cointelegraph.com/rss",
    "https://decrypt.co/feed",
    "https://www.theblock.co/rss.xml",
    "https://it.investing.com/rss/news_25.rss",
]


def trova_config(percorso: str | os.PathLike | None = None) -> Path:
    """Cerca il file di configurazione: argomento, variabile d'ambiente, cartella."""
    if percorso:
        candidato = Path(percorso)
        if not candidato.exists():
            raise ConfigError(f"file di configurazione non trovato: {candidato}")
        return candidato

    da_ambiente = os.environ.get("OLLYIA_CONFIG")
    if da_ambiente:
        return trova_config(da_ambiente)

    for base in (Path.cwd(), Path(__file__).resolve().parent.parent):
        for nome in CONFIG_NAMES:
            candidato = base / nome
            if candidato.exists():
                return candidato

    raise ConfigError(
        "config.toml non trovato. Crealo con: python -m ollyia init"
    )


def _asset_da_dict(dati: dict, tipo: str) -> Asset:
    if "id" not in dati:
        raise ConfigError(f"asset {tipo} senza campo 'id': {dati}")
    return Asset(
        tipo=tipo,
        id=str(dati["id"]),
        nome=str(dati.get("nome", dati["id"])),
        alias=[str(a) for a in dati.get("alias", [])],
    )


def _allarme_da_dict(dati: dict, asset: list[Asset]) -> Allarme:
    """Valida una voce [[allarmi]]: un errore qui deve essere chiaro, non muto."""
    if "id" not in dati or "prezzo" not in dati or "direzione" not in dati:
        raise ConfigError(f"allarme incompleto, servono id, prezzo e direzione: {dati}")
    try:
        prezzo = float(dati["prezzo"])
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"prezzo non numerico nell'allarme: {dati}") from exc
    if prezzo <= 0:
        raise ConfigError(f"il prezzo dell'allarme deve essere positivo: {dati}")

    direzione = str(dati["direzione"]).lower()
    if direzione not in DIREZIONI:
        raise ConfigError(f"direzione '{direzione}' non valida, usa 'sopra' o 'sotto'")
    modo = str(dati.get("modo", "tocco")).lower()
    if modo not in MODI:
        raise ConfigError(f"modo '{modo}' non valido, usa 'tocco' o 'chiusura_settimanale'")

    identificativo = str(dati["id"])
    # Il tipo si ricava dall'elenco degli asset; se l'asset non c'e', e' una cripto.
    noto = next((a for a in asset if a.id.lower() == identificativo.lower()), None)
    tipo = str(dati.get("tipo", noto.tipo if noto else "cripto"))

    return Allarme(
        id=identificativo,
        prezzo=prezzo,
        direzione=direzione,
        modo=modo,
        nota=str(dati.get("nota", "")),
        tipo=tipo,
    )


def carica(percorso: str | os.PathLike | None = None) -> Config:
    """Legge il config.toml e restituisce un oggetto Config validato."""
    file_config = trova_config(percorso)
    try:
        dati = _leggi_toml(file_config.read_text(encoding="utf-8"))
    except (toml_minimo.ErroreToml, ValueError) as exc:
        # TOMLDecodeError di tomllib eredita da ValueError, come ErroreToml.
        raise ConfigError(f"config.toml malformato ({file_config}): {exc}") from exc

    asset: list[Asset] = []
    for voce in dati.get("cripto", []):
        asset.append(_asset_da_dict(voce, "cripto"))
    for voce in dati.get("azioni", []):
        asset.append(_asset_da_dict(voce, "azione"))

    if not asset:
        raise ConfigError("nessun asset configurato: aggiungi almeno una cripto o azione")

    soglie_dati = dati.get("soglie", {})
    soglie = Soglie(**{k: v for k, v in soglie_dati.items() if k in Soglie.__annotations__})

    notifiche_dati = dati.get("notifiche", {})
    notifiche = Notifiche(
        **{k: v for k, v in notifiche_dati.items() if k in Notifiche.__annotations__}
    )

    generale = dati.get("generale", {})
    cartella = Path(generale.get("cartella_dati", file_config.parent / "dati"))
    if not cartella.is_absolute():
        cartella = (file_config.parent / cartella).resolve()

    return Config(
        asset=asset,
        soglie=soglie,
        notifiche=notifiche,
        feed_rss=[str(f) for f in dati.get("notizie", {}).get("feed", FEED_PREDEFINITI)],
        lingua_notizie=str(dati.get("notizie", {}).get("lingua", "it")),
        fuso_orario=str(generale.get("fuso_orario", "Europe/Rome")),
        cartella_dati=cartella,
        percorso=file_config,
        allarmi=[_allarme_da_dict(v, asset) for v in dati.get("allarmi", [])],
    )

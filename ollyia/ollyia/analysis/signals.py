"""Motore a regole: dalla serie storica ai segnali, ognuno con spiegazione.

Un segnale non e' un consiglio: e' l'osservazione che una condizione misurabile
si e' verificata. Il punteggio serve solo a ordinare le cose per importanza.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ollyia.analysis import indicators as ind
from ollyia.formato import deviazioni, prezzo as fmt_prezzo
from ollyia.config import Soglie
from ollyia.sources import SerieStorica

RIALZISTA = "rialzista"
RIBASSISTA = "ribassista"
NEUTRO = "neutro"


@dataclass
class Segnale:
    codice: str
    direzione: str
    forza: int  # 0-100
    spiegazione: str


@dataclass
class Analisi:
    """Fotografia completa di un asset in un dato momento."""

    id: str
    nome: str
    tipo: str
    prezzo: float | None = None
    valuta: str = "USD"
    fonte: str = ""
    segnali: list[Segnale] = field(default_factory=list)
    misure: dict[str, float | None] = field(default_factory=dict)
    errore: str = ""

    @property
    def punteggio(self) -> int:
        """Da -100 (molto ribassista) a +100 (molto rialzista)."""
        totale = 0
        direzionali = 0
        for segnale in self.segnali:
            if segnale.direzione == RIALZISTA:
                totale += segnale.forza
                direzionali += 1
            elif segnale.direzione == RIBASSISTA:
                totale -= segnale.forza
                direzionali += 1
        if not direzionali:
            return 0
        # I segnali neutri restano nel report ma non diluiscono la media:
        # servono a spiegare, non a votare.
        return max(-100, min(100, round(totale / direzionali * 1.5)))

    @property
    def rilevanza(self) -> int:
        """Quanto merita attenzione, a prescindere dalla direzione (0-100)."""
        return abs(self.punteggio)

    @property
    def giudizio(self) -> str:
        p = self.punteggio
        if p >= 50:
            return "impostazione rialzista"
        if p >= 20:
            return "leggermente rialzista"
        if p <= -50:
            return "impostazione ribassista"
        if p <= -20:
            return "leggermente ribassista"
        return "laterale / nessuna direzione chiara"


def analizza(serie: SerieStorica, soglie: Soglie) -> Analisi:
    """Applica tutte le regole a una serie storica."""
    analisi = Analisi(
        id=serie.id, nome=serie.nome, tipo=serie.tipo, valuta=serie.valuta, fonte=serie.fonte
    )
    if not serie.valida(minimo_barre=30):
        analisi.errore = f"dati insufficienti ({len(serie)} barre)"
        return analisi

    chiusure, massimi, minimi, volumi = serie.chiusure, serie.massimi, serie.minimi, serie.volumi
    prezzo = chiusure[-1]
    analisi.prezzo = prezzo

    ema20 = ind.ema(chiusure, 20)
    ema50 = ind.ema(chiusure, 50)
    ema200 = ind.ema(chiusure, 200)
    rsi14 = ind.rsi(chiusure, 14)
    macd = ind.macd(chiusure)
    atr14 = ind.atr(massimi, minimi, chiusure, 14)
    z_volume = ind.zscore(volumi, 20) if any(volumi) else None
    var_24h = ind.variazione_percentuale(chiusure, 1)
    var_7g = ind.variazione_percentuale(chiusure, 7)
    var_30g = ind.variazione_percentuale(chiusure, 30)
    breakout = ind.massimo_donchian(massimi, soglie.finestra_breakout)
    breakdown = ind.minimo_donchian(minimi, soglie.finestra_breakout)

    analisi.misure = {
        "ema20": ema20,
        "ema50": ema50,
        "ema200": ema200,
        "rsi14": rsi14,
        "macd_istogramma": macd[2] if macd else None,
        "atr14": atr14,
        "volume_zscore": z_volume,
        "variazione_24h": var_24h,
        "variazione_7g": var_7g,
        "variazione_30g": var_30g,
        "drawdown_da_massimo": ind.drawdown_da_massimo(chiusure),
        "stop_suggerito": prezzo - 2 * atr14 if atr14 else None,
    }

    aggiungi = analisi.segnali.append

    # --- Tendenza di fondo -------------------------------------------------
    if ema20 and ema50:
        if ema20 > ema50 and prezzo > ema20:
            aggiungi(Segnale(
                "tendenza_su", RIALZISTA, 55,
                f"Prezzo sopra la media a 20 giorni ({fmt_prezzo(ema20)}) che a sua volta "
                f"e' sopra quella a 50 ({fmt_prezzo(ema50)}): tendenza di breve al rialzo.",
            ))
        elif ema20 < ema50 and prezzo < ema20:
            aggiungi(Segnale(
                "tendenza_giu", RIBASSISTA, 55,
                f"Prezzo sotto la media a 20 giorni ({fmt_prezzo(ema20)}), sotto quella a 50 "
                f"({fmt_prezzo(ema50)}): tendenza di breve al ribasso.",
            ))

    if ema50 and ema200:
        if ema50 > ema200 and prezzo > ema200:
            aggiungi(Segnale(
                "tendenza_lunga_su", RIALZISTA, 45,
                "La media a 50 giorni e' sopra quella a 200: impostazione di fondo positiva.",
            ))
        elif ema50 < ema200:
            aggiungi(Segnale(
                "tendenza_lunga_giu", RIBASSISTA, 45,
                "La media a 50 giorni e' sotto quella a 200: impostazione di fondo debole.",
            ))

    # --- Rottura di livello: il caso "estensione" che sale di colpo ---------
    if breakout and prezzo > breakout:
        eccesso = (prezzo / breakout - 1) * 100
        aggiungi(Segnale(
            "rottura_rialzo", RIALZISTA, min(90, 60 + int(eccesso * 4)),
            f"Nuovo massimo a {soglie.finestra_breakout} giorni: il prezzo ha superato "
            f"{fmt_prezzo(breakout)} (+{eccesso:.1f}%). E' la classica partenza di un movimento "
            f"in estensione, ma anche il punto in cui si compra piu' caro.",
        ))
    if breakdown and prezzo < breakdown:
        aggiungi(Segnale(
            "rottura_ribasso", RIBASSISTA, 70,
            f"Nuovo minimo a {soglie.finestra_breakout} giorni sotto {fmt_prezzo(breakdown)}: "
            f"cedimento del supporto recente.",
        ))

    # --- Forza relativa ----------------------------------------------------
    # La tendenza in corso decide se un eccesso e' un'occasione o una trappola.
    tendenza_giu = bool(ema20 and ema50 and ema20 < ema50 and prezzo < ema20)
    tendenza_su = bool(ema20 and ema50 and ema20 > ema50 and prezzo > ema20)

    if rsi14 is not None:
        if rsi14 >= soglie.rsi_ipercomprato:
            if tendenza_su:
                aggiungi(Segnale(
                    "rsi_tirato_in_tendenza", NEUTRO, 30,
                    f"RSI a {rsi14:.0f}: molto tirato, ma dentro una tendenza al rialzo "
                    f"l'RSI alto puo' restare tale a lungo. Non e' un segnale di vendita.",
                ))
            else:
                aggiungi(Segnale(
                    "rsi_tirato", RIBASSISTA, 35,
                    f"RSI a {rsi14:.0f}: il movimento e' tirato senza una tendenza che lo "
                    f"sostenga, spesso segue una pausa o un ritracciamento.",
                ))
        elif rsi14 <= soglie.rsi_ipervenduto:
            if tendenza_giu:
                # Comprare qui e' "prendere il coltello che cade": lo diciamo,
                # ma non lo contiamo come segnale rialzista.
                aggiungi(Segnale(
                    "rsi_compresso_in_discesa", NEUTRO, 30,
                    f"RSI a {rsi14:.0f}, ma la tendenza resta al ribasso: in una discesa "
                    f"l'RSI puo' stare basso per settimane. Compressione, non occasione.",
                ))
            else:
                aggiungi(Segnale(
                    "rsi_compresso", RIALZISTA, 35,
                    f"RSI a {rsi14:.0f} senza una tendenza ribassista in atto: prezzo "
                    f"compresso, storicamente zona di rimbalzo.",
                ))

    # --- Momento (MACD) ----------------------------------------------------
    if macd:
        linea, segnale_macd, istogramma = macd
        if istogramma > 0 and linea > 0:
            aggiungi(Segnale("macd_positivo", RIALZISTA, 40, "MACD sopra la sua linea di segnale: momento in accelerazione."))
        elif istogramma < 0 and linea < 0:
            aggiungi(Segnale("macd_negativo", RIBASSISTA, 40, "MACD sotto la sua linea di segnale: momento in frenata."))

    # --- Volumi anomali: chi si muove prima delle notizie -------------------
    if z_volume is not None and z_volume >= soglie.volume_zscore:
        direzione = RIALZISTA if (var_24h or 0) >= 0 else RIBASSISTA
        aggiungi(Segnale(
            "volume_anomalo", direzione, min(85, 50 + int(z_volume * 10)),
            f"Volumi a {deviazioni(z_volume)} deviazioni standard sopra la media: attivita' anomala, "
            f"di solito precede o accompagna una notizia.",
        ))

    # --- Scatto di prezzo --------------------------------------------------
    if var_24h is not None and abs(var_24h) >= soglie.variazione_24h:
        direzione = RIALZISTA if var_24h > 0 else RIBASSISTA
        aggiungi(Segnale(
            "scatto_prezzo", direzione, min(80, 45 + int(abs(var_24h))),
            f"Variazione di {var_24h:+.1f}% in una giornata: movimento fuori dall'ordinario.",
        ))

    return analisi

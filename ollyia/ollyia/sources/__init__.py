"""Fonti dati pubbliche e gratuite, senza chiavi API."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SerieStorica:
    """Serie di prezzi giornalieri di un asset, dal piu' vecchio al piu' recente."""

    id: str
    nome: str
    tipo: str  # "cripto" o "azione"
    date: list[str] = field(default_factory=list)
    aperture: list[float] = field(default_factory=list)
    massimi: list[float] = field(default_factory=list)
    minimi: list[float] = field(default_factory=list)
    chiusure: list[float] = field(default_factory=list)
    volumi: list[float] = field(default_factory=list)
    valuta: str = "USD"
    fonte: str = ""

    def __len__(self) -> int:
        return len(self.chiusure)

    @property
    def ultimo_prezzo(self) -> float | None:
        return self.chiusure[-1] if self.chiusure else None

    def valida(self, minimo_barre: int = 30) -> bool:
        """Vero se ci sono abbastanza barre coerenti per calcolare indicatori."""
        lunghezze = {len(self.chiusure), len(self.massimi), len(self.minimi)}
        return len(self.chiusure) >= minimo_barre and len(lunghezze) == 1

"""Memoria tra un'esecuzione e l'altra: evita di rimandare lo stesso avviso."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

log = logging.getLogger(__name__)

GIORNI_CONSERVAZIONE = 7


class Stato:
    """Archivio semplice su file JSON delle chiavi gia' notificate."""

    def __init__(self, percorso: Path):
        self.percorso = percorso
        self.inviati: dict[str, float] = {}
        self._carica()

    def _carica(self) -> None:
        if not self.percorso.exists():
            return
        try:
            dati = json.loads(self.percorso.read_text(encoding="utf-8"))
            self.inviati = {str(k): float(v) for k, v in dati.get("inviati", {}).items()}
        except (json.JSONDecodeError, ValueError, OSError) as exc:
            # Uno stato corrotto non deve bloccare la scansione: si riparte puliti.
            log.warning("stato illeggibile (%s), riparto da zero", exc)
            self.inviati = {}

    @staticmethod
    def chiave(*parti: str) -> str:
        return hashlib.sha256("|".join(parti).encode("utf-8")).hexdigest()[:20]

    def gia_inviato(self, chiave: str) -> bool:
        return chiave in self.inviati

    def segna(self, chiave: str) -> None:
        self.inviati[chiave] = time.time()

    def rimuovi(self, chiave: str) -> None:
        """Dimentica una chiave: il prossimo avviso con quella chiave ripartira'."""
        self.inviati.pop(chiave, None)

    def salva(self) -> None:
        limite = time.time() - GIORNI_CONSERVAZIONE * 86400
        self.inviati = {k: v for k, v in self.inviati.items() if v >= limite}
        self.percorso.parent.mkdir(parents=True, exist_ok=True)
        temporaneo = self.percorso.with_suffix(".tmp")
        temporaneo.write_text(
            json.dumps({"inviati": self.inviati}, indent=2), encoding="utf-8"
        )
        # Scrittura atomica: se il processo muore a meta' lo stato resta valido.
        temporaneo.replace(self.percorso)

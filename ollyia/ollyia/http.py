"""Client HTTP minimale basato sulla libreria standard.

Nessuna dipendenza esterna: usa urllib. Gestisce retry con attesa crescente,
timeout, e una cache su disco per non martellare le API gratuite.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)

USER_AGENT = "OllyIA/0.1 (radar finanziario personale)"
DEFAULT_TIMEOUT = 25
DEFAULT_RETRIES = 3


class FetchError(RuntimeError):
    """Il dato non e' stato recuperato (rete, HTTP, o limite di richieste)."""


AVVISO_CERTIFICATI = (
    "Python non trova i certificati di sicurezza. Sul Mac, con il Python "
    "scaricato da python.org, apri la cartella Applicazioni > Python 3.x e fai "
    "doppio clic su 'Install Certificates.command', poi riprova."
)


def _certificati_mancanti(exc: BaseException) -> bool:
    motivo = getattr(exc, "reason", exc)
    return isinstance(motivo, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(exc)


def _cache_path(cache_dir: Path, url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    return cache_dir / f"{digest}.cache"


def fetch(
    url: str,
    *,
    params: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    cache_dir: Path | None = None,
    cache_ttl: int = 0,
    headers: dict | None = None,
) -> str:
    """Scarica un URL e restituisce il corpo come testo.

    Se `cache_ttl` e' maggiore di zero riusa la copia su disco finche' e'
    piu' recente di `cache_ttl` secondi. Solleva FetchError dopo i retry.
    """
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"

    cached = None
    if cache_dir and cache_ttl > 0:
        cached = _cache_path(cache_dir, url)
        if cached.exists() and (time.time() - cached.stat().st_mtime) < cache_ttl:
            log.debug("cache hit: %s", url)
            return cached.read_text(encoding="utf-8")

    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "gzip",
    }
    if headers:
        request_headers.update(headers)

    last_error: Exception | None = None
    for attempt in range(retries):
        if attempt:
            # Attesa crescente: 2s, 4s, 8s. Le API gratuite hanno limiti bassi.
            time.sleep(2 ** attempt)
        try:
            request = urllib.request.Request(url, headers=request_headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                body = raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            last_error = exc
            # 4xx diversi da 429 non migliorano riprovando.
            if exc.code != 429 and 400 <= exc.code < 500:
                break
            log.warning("HTTP %s su %s (tentativo %s)", exc.code, url, attempt + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if _certificati_mancanti(exc):
                # Riprovare non serve: e' un problema di installazione, non di rete.
                raise FetchError(AVVISO_CERTIFICATI) from exc
            last_error = exc
            log.warning("rete KO su %s (tentativo %s): %s", url, attempt + 1, exc)
        else:
            if cached is not None:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(body, encoding="utf-8")
            return body

    # Meglio un dato vecchio che nessun dato: se la cache esiste, la riusiamo.
    if cached is not None and cached.exists():
        log.warning("uso cache scaduta per %s", url)
        return cached.read_text(encoding="utf-8")

    raise FetchError(f"impossibile scaricare {url}: {last_error}")


def fetch_json(url: str, **kwargs) -> dict | list:
    """Come `fetch`, ma con parsing JSON."""
    body = fetch(url, **kwargs)
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise FetchError(f"risposta non JSON da {url}: {exc}") from exc


def _senza_segreti(url: str) -> str:
    """Oscura il token dei bot Telegram: un messaggio d'errore finisce nei log."""
    return re.sub(r"/bot[^/]+/", "/bot***/", url)


def post_json(url: str, payload: dict, *, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """POST JSON, usato per l'invio degli avvisi (Telegram)."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise FetchError(f"POST {_senza_segreti(url)} fallito ({exc.code}): {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if _certificati_mancanti(exc):
            raise FetchError(AVVISO_CERTIFICATI) from exc
        raise FetchError(f"POST {_senza_segreti(url)} fallito: {exc}") from exc


def default_cache_dir() -> Path:
    """Cartella cache, sovrascrivibile con OLLYIA_CACHE_DIR."""
    return Path(os.environ.get("OLLYIA_CACHE_DIR", Path.home() / ".cache" / "ollyia"))

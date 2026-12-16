"""Endereços da web dentro dos textos da agenda (título, local e detalhes). Sem Qt.

Só http e https viram link: um texto pode ter vindo de um convite de outra pessoa, pelo
Google, e "file:", "ms-…:" e parecidos abririam programas do computador.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

# "www.…" e "site.com/…" também valem. O que vem colado num @ é e-mail, não site.
_LINK = re.compile(
    r"(?<![\w@./:-])(?:"
    r"https?://[^\s<>\"“”]+"
    r"|www\.[\w-]+\.[^\s<>\"“”]+"
    r"|(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:com|org|net|gov|edu)(?:\.[a-z]{2})?(?![\w@-]|\.\w)"
    r"(?::\d{2,5})?(?:[/?#][^\s<>\"“”]*)?"
    r")", re.IGNORECASE)
_PAIRS = {")": "(", "]": "[", "}": "{"}


def _trim(s: str) -> str:
    """Tira a pontuação da frase que ficou grudada no fim ("veja https://x.com/a).")."""
    while s:
        if s[-1] in ".,;:!?'’…*":
            s = s[:-1]
        elif s[-1] in _PAIRS and s.count(s[-1]) > s.count(_PAIRS[s[-1]]):
            s = s[:-1]
        else:
            break
    return s


def safe_url(url: str) -> str:
    """O endereço, se puder ser aberto no navegador; senão "". """
    url = (url or "").strip()
    if any(ord(c) < 33 for c in url):
        return ""
    try:
        u = urlsplit(url)
        ok = u.scheme.lower() in ("http", "https") and bool(u.hostname)
    except ValueError:
        return ""
    return url if ok else ""


def find_links(text: str) -> list[dict]:
    """[{start, end, url, host}], na ordem. start e end contam como o QML e o Qt (UTF-16:
    um emoji vale 2)."""
    out = []
    text = text or ""
    if "." not in text and "://" not in text:
        return out
    for m in _LINK.finditer(text):
        shown = _trim(m.group(0))
        url = safe_url(shown if re.match(r"https?://", shown, re.IGNORECASE) else "https://" + shown)
        if not url:
            continue
        start = len(text[:m.start()].encode("utf-16-le", "surrogatepass")) // 2
        size = len(shown.encode("utf-16-le", "surrogatepass")) // 2
        out.append({"start": start, "end": start + size, "url": url, "host": urlsplit(url).hostname})
    return out

"""Kurzlinks für gepostete Nachrichten (Klaus, 27.12.2026): lange URLs
werden über is.gd gekürzt und gecacht, damit Posts leserlich bleiben.
Kurze Links (bit.ly, kutt.it, t.me/+...) bleiben unverändert."""
import json, re, urllib.parse, urllib.request
from pathlib import Path

CACHE = Path(__file__).resolve().parents[2] / "goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/shortlink-cache.json"
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
KEEP = ("bit.ly/", "kutt.it/", "is.gd/", "t.me/+", "wa.me/")

def _cache():
    try: return json.loads(CACHE.read_text())
    except Exception: return {}

def shorten(url: str) -> str:
    if len(url) <= 42 or any(k in url for k in KEEP):
        return url
    c = _cache()
    if url in c: return c[url]
    try:
        q = urllib.parse.urlencode({"format": "simple", "url": url})
        req = urllib.request.Request(f"https://is.gd/create.php?{q}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            short = r.read().decode().strip()
        if short.startswith("https://is.gd/"):
            c[url] = short
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(c, ensure_ascii=False, indent=1))
            return short
    except Exception:
        pass
    return url

def shorten_text(text: str) -> str:
    return URL_RE.sub(lambda m: shorten(m.group(0).rstrip(".,;")), text)

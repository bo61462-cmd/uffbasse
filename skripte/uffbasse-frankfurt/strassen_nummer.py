#!/usr/bin/env python3
"""Straßennummer-Anreicherung für Blitzermeldungen (Betreiber, 25.12.2026).

Ermittelt Bundes-/Land-/Staats-/Kreisstraßen-Nummern (B/L/St/K + Zahl) nur
sicher ableitbar: Straßenname ist selbst die Nummer (z. B. K1671) oder
OpenStreetMap-way mit exakt passendem Namen trägt ein ref-Tag (z. B.
Hanau, Am Steinheimer Tor -> ref "B 45"). Niemals raten: kein Treffer,
Namensabweichung oder Fehler -> keine Nummer.

Nutzung:
  strassen_nummer.py "Hanau" "Am Steinheimer Tor"   -> B45 (oder leer)
  strassen_nummer.py --queue <state.json>           -> telegram_pending_weihnachten anreichern
Cache: strassen-nummer-cache.json neben dem Skript (nicht synchronisieren).
Nominatim-Nutzungsregeln: max. 1 Anfrage/Sekunde, aussagekräftiger User-Agent.
"""
import json, os, re, sys, time, unicodedata
import urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_PATH = os.path.join(HERE, "strassen-nummer-cache.json")
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer-Warnnetz, Kontakt via Telegram @Uffbasse_bot)"}
REF_RE = re.compile(r"^(B|L|St|K)\s?(\d{1,4}[a-z]?)$")
_last_call = [0.0]

def _get_json(url, timeout=15):
    wait = 1.05 - (time.time() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)

def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").lower()
    s = s.replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def _refs_from_tag(tag):
    out = []
    for part in re.split(r"[;/]", tag or ""):
        m = REF_RE.match(part.strip())
        if m:
            ref = m.group(1) + m.group(2)
            if ref not in out:
                out.append(ref)
    return out

def load_cache():
    try:
        return json.load(open(CACHE_PATH))
    except Exception:
        return {}

def save_cache(cache):
    tmp = CACHE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CACHE_PATH)

def lookup(ort, strasse, cache=None):
    """-> 'B45' / 'B45/B43' oder None. Nur sicher ableitbar."""
    strasse = (strasse or "").strip()
    if not strasse:
        return None
    m = REF_RE.match(strasse)
    if m:
        return m.group(1) + m.group(2)
    key = f"{ort}|{strasse}"
    own_cache = cache is None
    if own_cache:
        cache = load_cache()
    if key in cache:
        return cache[key]
    result = None
    try:
        q = urllib.parse.urlencode({"q": f"{strasse}, {ort}", "format": "jsonv2", "limit": 3})
        hits = _get_json(f"https://nominatim.openstreetmap.org/search?{q}")
        for hit in hits or []:
            if hit.get("osm_type") != "way":
                continue
            way = _get_json(f"https://api.openstreetmap.org/api/0.6/way/{hit['osm_id']}.json")
            tags = (way.get("elements") or [{}])[0].get("tags", {})
            # Name muss exakt passen, sonst ist es evtl. eine andere Straße.
            if _norm(tags.get("name")) != _norm(strasse):
                continue
            refs = _refs_from_tag(tags.get("ref"))
            if refs:
                result = "/".join(refs)
            break
    except Exception:
        return None  # Fehler nicht cachen, nächster Lauf darf erneut prüfen
    cache[key] = result
    if own_cache:
        save_cache(cache)
    return result

def enrich_queue(state_path):
    cache = load_cache()
    state = json.load(open(state_path))
    queue = state.get("telegram_pending_weihnachten", [])
    enriched = []
    for entry in queue:
        if entry.get("strassennummer"):
            continue
        ref = lookup(entry.get("ort", ""), entry.get("strasse", ""), cache)
        if ref:
            entry["strassennummer"] = ref
            text = entry.get("text", "")
            strasse = entry.get("strasse", "")
            if strasse and strasse != ref and f"({ref})" not in text and strasse in text:
                entry["text"] = text.replace(strasse, f"{strasse} ({ref})", 1)
            enriched.append(f"{entry.get('ort')}, {strasse} ({ref})")
    save_cache(cache)
    # Frisch einlesen und nur die Anreicherungen mergen (Monitor schreibt parallel).
    fresh = json.load(open(state_path))
    by_key = {(e.get("ort"), e.get("strasse"), e.get("stand")): e
              for e in queue if e.get("strassennummer")}
    for e in fresh.get("telegram_pending_weihnachten", []):
        src = by_key.get((e.get("ort"), e.get("strasse"), e.get("stand")))
        if src and not e.get("strassennummer"):
            e["strassennummer"] = src["strassennummer"]
            e["text"] = src["text"]
    tmp = state_path + ".tmp-strasse"
    with open(tmp, "w") as f:
        json.dump(fresh, f, ensure_ascii=False, indent=1)
    os.replace(tmp, state_path)
    return enriched

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--queue":
        done = enrich_queue(sys.argv[2])
        print(f"angereichert: {len(done)}")
        for d in done:
            print(d)
    elif len(sys.argv) == 3:
        print(lookup(sys.argv[1], sys.argv[2]) or "")
    else:
        print(__doc__)
        sys.exit(2)

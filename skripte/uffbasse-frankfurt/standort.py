#!/usr/bin/env python3
"""Standort-Umkreis (Klaus 27.12.2026 23:38 CET).

User sendet @Uffbasse_bot seinen GPS-Standort (oder /standort ->
request_location-Keyboard) und bekommt akute Meldungen im Umkreis
von 10 km. Quellen: published[] (frisch <=3 Std., Ort per Nominatim
geocodiert, Cache privat) + neueste Autobahn-API-Reports mit
Koordinaten. User-Standort wird NICHT gespeichert/geloggt.
"""
import argparse
import json
import math
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
CACHE = BASE / "geocode-cache.json"
TZ = ZoneInfo("Europe/Berlin")
GIRON4 = ("\n\n💡 Übrigens: Mit dem Gutschein GIRON4 kannst du "
          "Flöckchens Arbeit weiter unterstützen. Danke! 🖤❄")


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode(ort, cache, allow_net=True):
    key = ort.strip().lower()
    if key in cache:
        return cache[key]
    if not allow_net:
        return None
    # Ortsteil/Strasse bereinigen: nur sicherer Ortskern, nichts raten
    q = re.sub(r"\s+", " ", ort).strip(" ,")
    candidates = [q]
    if "," in q:
        candidates.append(q.rsplit(",", 1)[-1].strip())
    m = re.match(r"^([A-ZÄÖÜ][\wäöüß.-]+(?:\s(?:am|an|im|bei|der)\s[\wäöüß.-]+)?)\b", q)
    if m:
        candidates.append(m.group(1))
    hits = []
    for cand in dict.fromkeys(candidates):
        url = ("https://nominatim.openstreetmap.org/search?format=json&limit=1&q="
               + urllib.parse.quote(cand + ", Deutschland"))
        req = urllib.request.Request(url, headers={"User-Agent": "UffbasseBot/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                hits = json.loads(resp.read().decode())
        except Exception:
            hits = []
        if hits:
            break
    if not hits:
        cache[key] = None
        return None
    coord = [float(hits[0]["lat"]), float(hits[0]["lon"])]
    cache[key] = coord
    return coord


def collect(lat, lon, radius_km=10.0, hours=3, allow_net=True):
    now = datetime.now(TZ)
    cutoff = now - timedelta(hours=hours)
    cache = {}
    try:
        cache = json.loads(CACHE.read_text())
    except Exception:
        pass
    found, seen, no_coord = [], set(), 0
    # Autobahn-Reports mit echten Koordinaten (neuester Lauf)
    runs = sorted(BASE.glob("run-*/autobahn-bundesweit.json"),
                  key=lambda p: p.stat().st_mtime, reverse=True)[:1]
    for run in runs:
        if datetime.fromtimestamp(run.stat().st_mtime, TZ) < cutoff:
            continue
        try:
            reports = json.loads(run.read_text()).get("reports") or []
        except Exception:
            reports = []
        for r in reports:
            if r.get("lat") is None or r.get("lng") is None:
                continue
            dist = haversine_km(lat, lon, float(r["lat"]), float(r["lng"]))
            title = (r.get("title") or "").strip()
            if dist <= radius_km and title and title not in seen:
                seen.add(title)
                found.append((dist, f"🚧 {title} ({dist:.1f} km)"))
    # Einzelmeldungen published[] frisch, Ort geocodiert
    try:
        state = json.loads((BASE / "state.json").read_text())
    except Exception:
        state = {}
    geocoded = 0
    for entry in reversed(state.get("published") or []):
        ts = entry.get("published_at") or entry.get("time") or ""
        try:
            when = datetime.fromisoformat(ts)
        except Exception:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=TZ)
        if when < cutoff:
            break
        ort = (entry.get("ort") or "").strip()
        if not ort or ort in seen:
            continue
        if geocoded >= 25 and ort.strip().lower() not in cache:
            no_coord += 1
            continue
        coord = geocode(ort, cache, allow_net=allow_net)
        geocoded += 1
        if not coord:
            no_coord += 1
            continue
        dist = haversine_km(lat, lon, coord[0], coord[1])
        if dist <= radius_km:
            seen.add(ort)
            icon = "👮" if "kontroll" in str(entry.get("type", "")) else "📷"
            found.append((dist, f"{icon} {ort} ({dist:.1f} km, {when:%H:%M} Uhr)"))
    try:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False))
    except Exception:
        pass
    found.sort(key=lambda x: x[0])
    return [line for _, line in found[:20]], now, no_coord


def reply_text(lat, lon, radius_km=10.0, giron4=True, allow_net=True):
    lines, now, no_coord = collect(lat, lon, radius_km, allow_net=allow_net)
    head = f"📍 Akute Meldungen im Umkreis von {radius_km:.0f} km (Stand {now:%H:%M} Uhr)"
    if lines:
        text = head + f" – {len(lines)} Treffer:\n" + "\n".join(lines)
    else:
        text = head + "\nKeine akuten Meldungen in deinem Umkreis. Fahrt vorsichtig! 🖤❄"
    if no_coord:
        text += (f"\nℹ️ {no_coord} frische Meldung(en) ohne sichere "
                 "Koordinaten konnten nicht zugeordnet werden.")
    text += "\n\n📩 Sichtung melden: DM an @Uffbasse_bot · 🕙 /letzte60"
    if giron4:
        text += GIRON4
    return text


KEYBOARD = {"keyboard": [[{"text": "📍 Standort senden",
                           "request_location": True}]],
            "resize_keyboard": True, "one_time_keyboard": True}
ASK_TEXT = ("📍 Schick mir deinen Standort, dann zeige ich dir die "
            "akuten Meldungen im Umkreis von 10 km. Dein Standort "
            "wird nicht gespeichert. 🖤❄")


def set_menu():
    """Bot-Commands live setzen (bestehende + /standort)."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from telegram_post import call
    current = call("getMyCommands").get("result") or []
    cmds = [{"command": c["command"], "description": c["description"]}
            for c in current if c["command"] != "standort"]
    cmds.append({"command": "standort",
                 "description": "Akute Meldungen im Umkreis von 10 km"})
    return call("setMyCommands", {"commands": cmds})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--radius", type=float, default=10.0)
    ap.add_argument("--no-geocode", action="store_true")
    ap.add_argument("--set-menu", action="store_true")
    a = ap.parse_args()
    if a.set_menu:
        print(json.dumps(set_menu(), ensure_ascii=False))
        return 0
    if a.lat is None or a.lon is None:
        ap.error("--lat und --lon nötig")
    print(reply_text(a.lat, a.lon, a.radius, allow_net=not a.no_geocode))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

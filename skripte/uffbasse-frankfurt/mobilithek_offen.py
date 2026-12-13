#!/usr/bin/env python3
"""Offene/keyless Mobilithek-Daten fuer Uffbasse (Betreiber, 13.12.2026 01:25 CET).

Direkte Mobilithek-Echtzeit-Feeds brauchen i. d. R. Organisation +
X.509-Zertifikat (nicht ohne Betreiber). Offen nutzbar sind die DATEX-II-Daten
ueber den keyless InfraNode-Proxy (dl-de/by-2-0 bzw. dl-de/zero-2-0):
- Berlin Verkehrsmeldungen (SenMVKU/VIZ, Mobilithek DATEX-II)
- Hannover Verkehrsmeldungen (Mobilithek DATEX-II, oft no_data)
- Koeln/Rheinland Incidents (Stadt Koeln, Mobilithek DATEX-II)
Autobahn-API, LBM-RLP und InfraNode road-events laufen bereits separat
im Monitor und werden hier nicht doppelt gelesen (Dedup).

Bestand wird still geseedet: --seed schreibt alle aktuellen IDs in die
Seen-Datei, danach liefert der Helper nur neue IDs. Ohne Datum im Feed
gilt: neue ID = frisch, verschwundene ID = moegliche Entwarnung (nur
melden, wenn vorher gepostet). Keine PK-Meldung aus Verkehrslage allein;
Nacht-PK-Verdacht Berlin/Potsdam nur Schattenbetrieb (siehe Konzept).

Aufruf: python3 mobilithek_offen.py [--seed] [--all]
Ausgabe: JSON {ok, checked_at, sources:[{name,status,count}], reports:[...]}
"""
import argparse, hashlib, json, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

SEEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/mobilithek-seen.json"
ENDPOINTS = [
    ("berlin", "Berlin", "https://infranode.dev/api/v1/live/berlin/traffic-reports", "VIZ Berlin / Mobilithek"),
    ("hannover", "Hannover", "https://infranode.dev/api/v1/live/hannover/traffic-reports", "Mobilithek Hannover"),
    ("koeln", "Köln", "https://infranode.dev/api/v1/live/koeln/incidents", "Stadt Köln / Mobilithek"),
]
KEYWORDS = ("gesperrt", "sperrung", "vollsperr", "unfall", "gefahr",
            "stau", "behinderung", "baustelle", "ampel", "glätte", "glatteis")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Uffbasse-Monitor/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="store_true", help="Bestand still als gesehen markieren")
    ap.add_argument("--all", action="store_true", help="alle Meldungen statt nur neue/relevante")
    args = ap.parse_args()
    seen = {}
    if SEEN.exists():
        try:
            seen = json.loads(SEEN.read_text())
        except Exception:
            seen = {}
    seen_ids = set(seen.get("seen_ids", []))
    sources, reports, current_ids = [], [], set()
    for slug, city, url, source_name in ENDPOINTS:
        try:
            d = fetch(url)
        except Exception as e:
            sources.append({"name": slug, "status": f"error: {e}", "count": 0})
            continue
        data = d.get("data")
        if not data:
            sources.append({"name": slug, "status": "no_data", "count": 0})
            continue
        events = ((data.get("payload") or {}).get("events")) or []
        attribution = (data.get("attribution") or {}).get("text")
        sources.append({"name": slug, "status": "ok", "count": len(events),
                        "observed_at": data.get("observed_at")})
        for ev in events:
            comment = (ev.get("comment") or "").strip()
            raw_id = str(ev.get("id") or hashlib.sha1(comment.encode()).hexdigest()[:16])
            rid = f"mobilithek-{slug}-{raw_id}"
            current_ids.add(rid)
            if not args.all and rid in seen_ids:
                continue
            text = f"{ev.get('type','')} {comment}".lower()
            if not args.all and not any(k in text for k in KEYWORDS):
                continue
            reports.append({
                "id": rid, "city": city, "city_slug": slug,
                "type": ev.get("type"), "comment": comment[:600],
                "latitude": ev.get("latitude"), "longitude": ev.get("longitude"),
                "source": source_name, "attribution": attribution,
            })
    gone = sorted(seen_ids - current_ids) if seen_ids else []
    if args.seed:
        SEEN.parent.mkdir(parents=True, exist_ok=True)
        SEEN.write_text(json.dumps({
            "seeded_at": datetime.now(timezone.utc).isoformat(),
            "seen_ids": sorted(current_ids),
            "sources": sources,
        }, ensure_ascii=False, indent=1))
        reports = []
    print(json.dumps({"ok": True,
                      "checked_at": datetime.now(timezone.utc).isoformat(),
                      "sources": sources, "reports": reports,
                      "gone_ids": gone[:50], "gone_count": len(gone)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

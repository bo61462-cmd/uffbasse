#!/usr/bin/env python3
"""Ticketmaster Discovery API (Betreiber-Entscheidung 11.12.2026: nutzen).

VORBEREITET, NICHT LIVE: braucht TICKETMASTER_API_KEY (Consumer Key) in der
Umgebung (Secure Vault, nie in Datei/Chat). Ohne Key: Exit 2 mit Hinweis.
Registrierung: developer.ticketmaster.com, gratis, keine Karte,
5.000 Calls/Tag, 5/s. Nur interne Recherche/Kalender-Abgleich
(Terms: kein Umsatz direkt ueber die API, keine Ticketmaster-Kopie).

Zweck: woechentlicher Abgleich Mo bei Event-Prep (09:30) gegen
konzert-kalender-2027.md / spieltag-kalender-2026-27.md / messe-kalender:
neue Termine, Verlegungen, Absagen (status cancelled/postponed) im
Rhein-Main-Radius melden, NICHT automatisch posten (Freigabe-Regel).

  python3 ticketmaster_events.py [--radius-km 60] [--days 120] [--size 100]
Ausgabe JSON {ok,count,events[]: id,name,date,time,status,venue,city,url,
segment,genre}. Sortierung Datum aufsteigend, Land DE, latlong Frankfurt.
"""
import argparse, json, os, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

CENTER = "50.1109,8.6821"  # Frankfurt am Main
UA = {"User-Agent": "FahrdienstRedner-EventPrep/1.0"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--radius-km", type=int, default=60)
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--size", type=int, default=100)
    args = ap.parse_args()
    k = os.environ.get("TICKETMASTER_API_KEY", "").strip()
    if not k:
        print(json.dumps({"ok": False, "error": "TICKETMASTER_API_KEY fehlt - "
                          "Registrierung developer.ticketmaster.com, "
                          "Consumer Key via Secure Vault"}))
        sys.exit(2)
    now = datetime.now(timezone.utc)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    q = urllib.parse.urlencode({
        "apikey": k, "latlong": CENTER, "radius": args.radius_km,
        "unit": "km", "countryCode": "DE", "sort": "date,asc",
        "size": min(args.size, 200), "locale": "de-de",
        "startDateTime": now.strftime(fmt),
        "endDateTime": (now + timedelta(days=args.days)).strftime(fmt)})
    req = urllib.request.Request(
        f"https://app.ticketmaster.com/discovery/v2/events.json?{q}", headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.load(r)
    out = []
    for ev in (data.get("_embedded") or {}).get("events") or []:
        venues = (ev.get("_embedded") or {}).get("venues") or [{}]
        v = venues[0]
        cls = (ev.get("classifications") or [{}])[0]
        start = (ev.get("dates") or {}).get("start") or {}
        out.append({"id": ev.get("id"), "name": ev.get("name"),
                    "date": start.get("localDate"), "time": start.get("localTime"),
                    "status": ((ev.get("dates") or {}).get("status") or {}).get("code"),
                    "venue": v.get("name"),
                    "city": (v.get("city") or {}).get("name"),
                    "url": ev.get("url"),
                    "segment": (cls.get("segment") or {}).get("name"),
                    "genre": (cls.get("genre") or {}).get("name")})
    print(json.dumps({"ok": True, "count": len(out), "events": out},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()

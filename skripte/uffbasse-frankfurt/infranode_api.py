#!/usr/bin/env python3
"""InfraNode Baustellen-/Sperrungs-API (keylos, Betreiber-Idee 12.12.2026).

Abgedeckte Staedte u. a. Berlin + Hamburg (Frankfurt/Mainz/Wiesbaden NICHT
abgedeckt, Stand 12.12.2026). Liefert nur Sperrungs-Ereignisse, die frisch
begonnen haben (Start <= --max-age-hours) oder heute beginnen, damit keine
Langzeit-Baustellen-Flut entsteht. Bestand beim ersten Lauf als gesehen
markieren (Dedup state.seen_infranode[] im Monitor).

Aufruf: python3 infranode_api.py [--cities berlin,hamburg] [--max-age-hours 3]
Ausgabe: JSON {ok, reports:[{id, city, street, section, content, subtype,
severity, start, end, source, attribution}], covered_cities}
"""
import argparse, hashlib, json, sys, urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://infranode.dev/api/v1/cities/{}/road-events"
CITY_NAMES = {"berlin": "Berlin", "hamburg": "Hamburg", "koeln": "Köln",
              "muenchen": "München", "stuttgart": "Stuttgart",
              "leipzig": "Leipzig", "dortmund": "Dortmund",
              "bremen": "Bremen", "dresden": "Dresden", "rostock": "Rostock"}


def parse_dt(v):
    if not v:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(v)[:19], fmt)
        except ValueError:
            continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cities", default="berlin,hamburg")
    ap.add_argument("--max-age-hours", type=float, default=3)
    ap.add_argument("--all", action="store_true", help="alle Sperrungen (Debug/Bestand)")
    args = ap.parse_args()
    now = datetime.now()
    reports, covered = [], []
    for slug in [c.strip() for c in args.cities.split(",") if c.strip()]:
        try:
            req = urllib.request.Request(BASE.format(slug),
                                         headers={"User-Agent": "Uffbasse-Monitor/1.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.load(r)
        except Exception as e:
            print(json.dumps({"ok": False, "city": slug, "error": str(e)}))
            return 1
        d = data.get("data")
        if not d:
            continue
        covered.append(slug)
        payload = d.get("payload") or {}
        for ev in payload.get("events") or []:
            street = ev.get("street") or ev.get("name") or ""
            section = ev.get("section") or ""
            content = ev.get("content") or ev.get("reason") or ""
            subtype = ev.get("subtype") or ""
            severity = ev.get("severity") or ""
            validity = ev.get("validity") or {}
            start_raw = validity.get("from") or ev.get("start")
            end_raw = validity.get("to") or ev.get("end")
            text = f"{subtype} {severity} {street} {content}".lower()
            if not any(k in text for k in ("sperrung", "gesperrt", "vollsperr")):
                continue
            start = parse_dt(start_raw)
            if not args.all:
                if start is None:
                    continue
                # frisch begonnen (<= max-age) oder beginnt heute noch
                if start < now - timedelta(hours=args.max_age_hours):
                    continue
                if start > now + timedelta(hours=12):
                    continue
            rid = hashlib.sha1(f"{slug}|{street}|{section}|{start_raw}".encode()).hexdigest()[:16]
            reports.append({
                "id": f"infranode-{slug}-{rid}", "city": CITY_NAMES.get(slug, slug),
                "city_slug": slug, "street": street, "section": section,
                "content": content[:400], "subtype": subtype or "Sperrung",
                "severity": severity, "start": str(start_raw), "end": str(end_raw),
                "source": d.get("source"),
                "attribution": (d.get("attribution") or {}).get("text"),
            })
    print(json.dumps({"ok": True, "covered_cities": covered, "reports": reports},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

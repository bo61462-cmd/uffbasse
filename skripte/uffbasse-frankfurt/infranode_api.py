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

Traffic-Flow (Mobilithek DATEX-II, Betreiber-Screenshot 13.12.2026 01:54 CET):
  python3 infranode_api.py --traffic-flow [--cities koeln]
  python3 infranode_api.py --traffic-flow-audit   # alle 84 Staedte, schonend
Die Quelle deckt nur Koeln ab (covered_cities=["koeln"]); jede andere Stadt
antwortet source_status=not_covered. Koeln: disabled = Zertifikat/Abo bei
InfraNode/Mobilithek nicht gesetzt, no_data = kein Datenpaket bzw. alle
Messwerte 0 (Platzhalter). Nacht-PK nur Schattenkandidat 20-6 Uhr bei
speed 1..15 km/h, oeffentlich nie allein daraus posten; Monitor verlangt
>=2 Messungen >=10 Min. Abstand + unabhaengige Bestaetigung.
"""
import argparse, collections, hashlib, json, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE = "https://infranode.dev/api/v1/cities/{}/road-events"
FLOW_BASE = "https://infranode.dev/api/v1/live/{}/traffic-flow"
CITIES_URL = "https://infranode.dev/api/v1/cities"
FLOW_COVERED = ["koeln"]  # Stand 13.12.2026, Audit aller 84 Staedte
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


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Uffbasse-Monitor/1.0",
                                                "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.status, json.load(r)


def _stations(node, out):
    """Messstationen rekursiv finden (Payload-Form nicht fest verdrahtet)."""
    if isinstance(node, dict):
        if any(k in node for k in ("speed", "flow", "travel_time_s")):
            out.append(node)
        for v in node.values():
            _stations(v, out)
    elif isinstance(node, list):
        for v in node:
            _stations(v, out)
    return out


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def traffic_flow_city(slug, now):
    """Ein traffic-flow-Abruf; Kandidaten nur Schatten, nie oeffentlich."""
    try:
        status, data = fetch_json(FLOW_BASE.format(slug))
    except Exception as e:
        return {"city_slug": slug, "ok": False, "error": str(e), "candidates": []}
    meta = data.get("meta") or {}
    src = meta.get("source_status")
    stations = _stations(data.get("data"), [])
    nonzero = [st for st in stations
               if any((_num(st.get(k)) or 0) > 0
                      for k in ("speed", "flow", "travel_time_s"))]
    night = now.hour >= 20 or now.hour < 6
    candidates = []
    if night and src not in ("no_data", "not_covered", "disabled"):
        for st in nonzero:
            speed = _num(st.get("speed"))
            # 0 = Platzhalter/keine Messung, nie als Stau werten
            if speed is None or not (0 < speed <= 15):
                continue
            name = (st.get("name") or st.get("street") or st.get("road")
                    or st.get("station") or st.get("id") or "")
            candidates.append({
                "city": CITY_NAMES.get(slug, slug), "city_slug": slug,
                "station": str(name), "speed_kmh": speed,
                "flow": _num(st.get("flow")),
                "travel_time_s": _num(st.get("travel_time_s")),
                "lat": st.get("lat"), "lon": st.get("lon"),
                "shadow_only": True, "public_post": False,
                "requires": ">=2 Messungen >=10 Min. Abstand + "
                            "unabhaengige Bestaetigung, nie allein PK posten",
            })
    note = {"not_covered": "Quelle deckt nur Koeln ab",
            "disabled": "Zertifikat/Abo bei InfraNode/Mobilithek nicht gesetzt",
            "no_data": "kein Datenpaket bzw. alle Messwerte 0"}.get(src, "")
    return {"city_slug": slug, "city": CITY_NAMES.get(slug, slug),
            "ok": True, "http": status, "source_status": src,
            "covered_cities": meta.get("covered_cities") or FLOW_COVERED,
            "as_of": meta.get("as_of"),
            "refresh_seconds": meta.get("refresh_seconds"),
            "stations": len(stations), "nonzero_stations": len(nonzero),
            "night_window": night, "candidates": candidates, "note": note}


def traffic_flow_main(args):
    now = datetime.now(ZoneInfo("Europe/Berlin"))
    if args.traffic_flow_audit:
        try:
            _, cities = fetch_json(CITIES_URL)
            slugs = [c["slug"] for c in cities.get("data") or []]
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
            return 1
    else:
        slugs = [c.strip() for c in args.cities.split(",") if c.strip()]
    results = []
    for slug in slugs:
        results.append(traffic_flow_city(slug, now))
        if len(slugs) > 1:
            time.sleep(0.15)  # schonend, kein Hammering
    counts = collections.Counter(r.get("source_status") or "error"
                                   for r in results)
    print(json.dumps({
        "ok": all(r.get("ok") for r in results), "mode": "traffic-flow",
        "checked_at": now.isoformat(timespec="seconds"),
        "cities_checked": len(results), "status_counts": dict(counts),
        "covered_cities": FLOW_COVERED,
        "candidates": [c for r in results for c in r.get("candidates", [])],
        "cities": results}, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cities", default="berlin,hamburg")
    ap.add_argument("--max-age-hours", type=float, default=3)
    ap.add_argument("--all", action="store_true", help="alle Sperrungen (Debug/Bestand)")
    ap.add_argument("--traffic-flow", action="store_true",
                    help="Live-Verkehrslage (nur Koeln covered, Nacht-PK Schatten)")
    ap.add_argument("--traffic-flow-audit", action="store_true",
                    help="traffic-flow aller 84 Staedte pruefen (schonend)")
    args = ap.parse_args()
    if args.traffic_flow or args.traffic_flow_audit:
        if not args.traffic_flow_audit and args.cities == "berlin,hamburg":
            args.cities = "koeln"
        return traffic_flow_main(args)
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

#!/usr/bin/env python3
"""Autobahn-API des Bundes: Baustellen, Warnungen, Sperrungen.

Offizielle Open-Data-API, kein Key noetig.
Endpunkt: https://verkehr.autobahn.de/o/autobahn/{road}/services/{service}

Modi:
  Standard (Rhein-Main): python3 autobahn_api.py [--radius-km 60] [--roads A3,A5,...]
  Berlin: python3 autobahn_api.py --center 52.5200,13.4050 --radius-km 60 --roads A10,A100,A103,A104,A105,A106,A107,A111,A113,A114,A115,A117,A2,A9,A11,A12,A13,A24
    Services roadworks/warning/closure, nur Meldungen mit Koordinaten im Radius.
  Bundesweit (Autobahn-Gruppe, Betreiber 11.12.2026 14:13):
    python3 autobahn_api.py --bundesweit [--max-age-hours 3] [--min-delay-minutes 10]
    Alle Autobahnen aus der API-Liste (GET /o/autobahn/, z. B. 107 Strassen),
    nur warning/closure, Anti-Flut-Filter: nur Unfall / Geisterfahrer /
    Gegenstand / Sperrung / Brand / Oelspur / Wild / Personen auf der Fahrbahn
    oder Stau mit Reisezeitverlust >= --min-delay-minutes ODER Stau-Laenge
    >= --min-stau-km (Betreiber 12.12.2026 16:13: +10 Min. plus jeder Stau ab
    3 km; Laenge aus API-Geometrie), Start <= max-age
    Stunden alt (fehlender Start nur bei closure mit isBlocked). Zukunfts- und
    Langzeit-Baustellen-Sperrungen fallen raus. Sortierung neueste zuerst.

Ausgabe: JSON {ok, count, reports[]: id, road, service, title, subtitle,
description, lat, lng, distance_km, start, end, is_blocked, category,
delay_minutes, stau_length_km, average_speed_kmh, abnormal_traffic_type,
display_type, future}
Bundesweit zusaetzlich: roads_checked, raw_count, filtered_out, by_category.
Dedup-ID = API-identifier bzw. Hash.
"""
import argparse, concurrent.futures, hashlib, json, math, re, sys, urllib.request
from datetime import datetime, timezone

CENTER = (50.1109, 8.6821)  # Frankfurt am Main
ROADS = ["A3", "A5", "A60", "A61", "A63", "A66", "A67", "A661", "A643", "A648", "A671"]
SERVICES = ["roadworks", "warning", "closure"]
BUNDESWEIT_SERVICES = ["warning", "closure"]
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}

# Anti-Flut-Kategorien bundesweit: (Kategorie, Regex auf Titel+Beschreibung)
CATEGORIES = [
    ("geisterfahrer", r"geisterfahrer|falschfahrer|entgegenkommend"),
    ("unfall", r"unfall|auffahrunfall|kollision|zusammenstoß|zusammenstoss|karambolage|überschlagen|ueberschlagen"),
    ("brand", r"fahrzeugbrand|\bbrand\b|brennend|rauchentwicklung"),
    ("gegenstand", r"gegenstand|gegenstände|gegenstaende|ladung (auf|verloren)|teile auf der fahrbahn|metallteile|reifenteile|fahrzeugteile|hindernis|baum auf der fahrbahn|ast auf der fahrbahn"),
    ("oelspur", r"ölspur|oelspur|kraftstoffspur|dieselspur|auslaufende"),
    ("wild", r"wildwechsel|tiere auf der fahrbahn|tier auf der fahrbahn|wild auf"),
    ("personen", r"personen auf der fahrbahn|fußgänger auf|fussgaenger auf|person auf der fahrbahn"),
    ("panne", r"liegengeblieben|defektes fahrzeug|fahrzeugpanne|pannenfahrzeug|bergung|einsatzfahrzeuge|rettungseinsatz|notarzt"),
    ("fahrbahnschaden", r"fahrbahnschäden|fahrbahnschaden|brückenschäden|schäden an der fahrbahn|sinkhole|fahrbahn abgesackt"),
    ("sperrung", r"vollsperrung|gesperrt|sperrung der|fahrbahn gesperrt|strecke gesperrt|fahrstreifen gesperrt"),
]
# Gefahrenwarnungen zaehlen unabhaengig vom Reisezeitverlust (Betreiber 12.12.2026 16:08:
# Warnmeldung Gegenstand/Unfall immer erfassen, +10-Min.-Regel nur fuer reinen Stau).
GEFAHR_KATEGORIEN = {"geisterfahrer", "unfall", "brand", "gegenstand", "oelspur",
                     "wild", "personen", "sperrung"}

def dist_km(lat, lng, center=CENTER):
    r = 6371.0
    p1, p2 = math.radians(center[0]), math.radians(lat)
    dp = math.radians(lat - center[0]); dl = math.radians(lng - center[1])
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * r * math.asin(math.sqrt(a))

def fetch_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def fetch(road, service):
    data = fetch_json(f"https://verkehr.autobahn.de/o/autobahn/{road}/services/{service}")
    return data.get(service) or []

def all_roads():
    data = fetch_json("https://verkehr.autobahn.de/o/autobahn/")
    roads = [r for r in (data.get("roads") or []) if isinstance(r, str) and r]
    return roads

def parse_ts(value):
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

def categorize(text):
    low = text.lower()
    for name, pattern in CATEGORIES:
        if re.search(pattern, low):
            return name
    return None

def to_report(road, service, it, center=CENTER):
    coord = it.get("coordinate") or {}
    try:
        lat, lng = float(coord["lat"]), float(coord["long"])
    except (KeyError, TypeError, ValueError):
        lat = lng = None
    ident = it.get("identifier") or hashlib.sha1(
        f"{road}{service}{it.get('title','')}{lat}{lng}".encode()).hexdigest()[:16]
    desc = it.get("description") or []
    try:
        delay = int(float(it.get("delayTimeValue")))
    except (TypeError, ValueError):
        delay = None
    # Stau-Laenge aus der Geometrie (LineString) der API, Betreiber 12.12.2026 16:13.
    # Reparatur 12.12.2026 16:20: Geometrie-Laenge ist sonst nur die
    # Abschnittslaenge (Unfall-/Baustellen-Sperrung, z. B. A8 Brueckenneubau
    # 3,3 km faelschlich als Stau). Nur bei echtem Stau-Indikator zaehlen:
    # abnormalTrafficType QUEUING/SLOW/STATIONARY o. ae. oder Stau-Text.
    stau_length_km = None
    _desc_txt = " ".join(d for d in desc if isinstance(d, str)) \
        if isinstance(desc, list) else ""
    _att = str(it.get("abnormalTrafficType") or "").upper()
    _is_jam = bool(re.search(r"QUEU|STATIONARY|SLOW|CONGEST|STANDSTILL", _att)) or \
        bool(re.search(r"stau|stockend|im stillstand|angespannte verkehrslage|"
                       r"zaehfliessend|zähfließend", _desc_txt.lower()))
    geom = it.get("geometry") or {}
    coords = geom.get("coordinates") if isinstance(geom, dict) else None
    if _is_jam and isinstance(coords, list) and len(coords) >= 2:
        total = 0.0
        prev = None
        for c in coords:
            if isinstance(c, (list, tuple)) and len(c) >= 2:
                try:
                    lng_c, lat_c = float(c[0]), float(c[1])
                except (TypeError, ValueError):
                    continue
                if prev is not None:
                    total += dist_km(lat_c, lng_c, prev)
                prev = (lat_c, lng_c)
        if total > 0:
            stau_length_km = round(total, 1)
    if stau_length_km is None:
        # Fallback: "x km Stau" / "Stau auf x km" in der Beschreibung
        _txt = " ".join([it.get("title") or ""] +
                        [d for d in desc if isinstance(d, str)] if isinstance(desc, list) else [])
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*km\s*(?:stau|stockend)", _txt.lower()) or \
            re.search(r"stau[^0-9]{0,20}(\d+(?:[.,]\d+)?)\s*km", _txt.lower())
        if m:
            stau_length_km = round(float(m.group(1).replace(",", ".")), 1)
    try:
        avg_speed = int(float(it.get("averageSpeed")))
    except (TypeError, ValueError):
        avg_speed = None
    return {
        "id": f"autobahn:{ident}",
        "road": road, "service": service,
        "title": it.get("title"), "subtitle": (it.get("subtitle") or "").strip() or None,
        # WICHTIG: nicht kuerzen - die Ereigniszeile ("- Unfall",
        # "- Gegenstand auf der Fahrbahn") steht oft erst ab Zeile 7.
        "description": [d for d in desc if isinstance(d, str) and d.strip()][:20]
                       if isinstance(desc, list) else desc,
        "lat": lat, "lng": lng,
        "distance_km": round(dist_km(lat, lng, center), 1) if lat is not None else None,
        "start": it.get("startTimestamp") or it.get("start"),
        "end": it.get("endTimestamp") or it.get("end"),
        "is_blocked": it.get("isBlocked"),
        "delay_minutes": delay,
        "stau_length_km": stau_length_km,
        "average_speed_kmh": avg_speed,
        "abnormal_traffic_type": it.get("abnormalTrafficType"),
        "display_type": it.get("display_type"),
        "future": bool(it.get("future")),
    }

def bundesweit_relevant(rep, max_age_hours, min_delay, now, min_stau_km=3.0):
    """Anti-Flut: Kategorie oder erheblicher Stau, aktuell, nicht zukuenftig."""
    if rep["future"]:
        return None
    start = parse_ts(rep["start"])
    if start is not None:
        age_h = (now - start).total_seconds() / 3600
        if age_h > max_age_hours or age_h < -0.25:
            return None
    elif not (rep["service"] == "closure" and str(rep["is_blocked"]).lower() == "true"):
        return None  # ohne Start nur echte Blockade zaehlt als aktuell
    text = " ".join([rep["title"] or "", rep["subtitle"] or ""] +
                    [d for d in rep["description"] if isinstance(d, str)])
    cat = categorize(text)
    if cat:
        # Betreiber 11.12.2026 16:42: Autobahn-Verzoegerungen erst ab +10 Min.
        # Ausnahmen: Vollsperrung/Sperrung, Geisterfahrer, Unfall mit Sperrung.
        if rep["delay_minutes"] is not None and rep["delay_minutes"] < min_delay:
            if cat in GEFAHR_KATEGORIEN:
                return cat
            if rep.get("stau_length_km") is not None and rep["stau_length_km"] >= min_stau_km:
                return cat
            return None
        return cat
    if rep["service"] == "closure" and str(rep["is_blocked"]).lower() == "true":
        return "sperrung"
    # Betreiber 12.12.2026 16:13: jede Zeitverzoegerung ab +10 Min. PLUS jeder
    # Stau ab 3 km Laenge (auch wenn Reisezeitverlust darunter liegt).
    if rep["delay_minutes"] is not None and rep["delay_minutes"] >= min_delay:
        return "stau"
    if rep.get("stau_length_km") is not None and rep["stau_length_km"] >= min_stau_km:
        return "stau"
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--radius-km", type=float, default=60)
    ap.add_argument("--roads", default=None,
                    help="Komma-Liste; Standard Rhein-Main, bei --bundesweit API-Liste")
    ap.add_argument("--bundesweit", action="store_true",
                    help="Alle Autobahnen, nur warning/closure, Anti-Flut-Filter")
    ap.add_argument("--geisterfahrer", action="store_true",
                    help="Bundesweiter Geisterfahrer-Lifetime-Scan (Betreiber 12.12.2026 16:11): "
                         "alle aktiven Geisterfahrer-IDs roh (ohne Altersfilter) + "
                         "check_complete fuer Start/Entwarnung")
    ap.add_argument("--max-age-hours", type=float, default=3)
    ap.add_argument("--min-delay-minutes", type=int, default=10)
    ap.add_argument("--min-stau-km", type=float, default=3.0,
                    help="Stau ab dieser Laenge (km) immer melden, Betreiber 12.12.2026 16:13")
    ap.add_argument("--center", default=None, help="lat,lng; Standard Frankfurt, Berlin 52.5200,13.4050")
    args = ap.parse_args()
    center = CENTER
    if args.center:
        center = tuple(float(x) for x in args.center.split(","))

    errors = []
    if args.roads:
        roads = [r.strip() for r in args.roads.split(",") if r.strip()]
    elif args.bundesweit or args.geisterfahrer:
        try:
            roads = all_roads()
        except Exception as e:
            errors.append(f"roads-list: {e}")
            roads = []
        if not roads:  # Fallback Hauptachsen
            roads = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9",
                     "A10", "A12", "A13", "A14", "A17", "A19", "A20", "A21",
                     "A23", "A24", "A27", "A28", "A29", "A30", "A31", "A33",
                     "A40", "A42", "A43", "A44", "A45", "A46", "A48", "A49",
                     "A52", "A57", "A59", "A60", "A61", "A62", "A63", "A64",
                     "A65", "A66", "A67", "A70", "A71", "A72", "A73", "A81",
                     "A92", "A93", "A94", "A95", "A96", "A98", "A99"]
    else:
        roads = ROADS
    services = BUNDESWEIT_SERVICES if (args.bundesweit or args.geisterfahrer) else SERVICES

    jobs = [(road, service) for road in roads for service in services]
    raw = []  # (road, service, item)
    with concurrent.futures.ThreadPoolExecutor(max_workers=32 if args.geisterfahrer else 16) as pool:
        futures = {pool.submit(fetch, road, service): (road, service)
                   for road, service in jobs}
        for fut in concurrent.futures.as_completed(futures):
            road, service = futures[fut]
            try:
                for it in fut.result():
                    raw.append((road, service, it))
            except Exception as e:
                errors.append(f"{road}/{service}: {e}")

    now = datetime.now(timezone.utc)
    reports, skipped, filtered = [], 0, 0
    geisterfahrer_active_ids, geisterfahrer_reports = [], []
    for road, service, it in raw:
        rep = to_report(road, service, it, center)
        _desc = rep["description"] if isinstance(rep["description"], list) else [rep["description"]]
        _text = " ".join([rep["title"] or "", rep["subtitle"] or ""] +
                         [d for d in _desc if isinstance(d, str)])
        if categorize(_text) == "geisterfahrer" and not rep["future"]:
            # Lifetime: aktive ID roh erfassen, unabhaengig von Alters-/Anti-Flut-Filter,
            # damit ein Verschwinden nur bei vollstaendigem Check als Entwarnung zaehlt.
            geisterfahrer_active_ids.append(rep["id"])
            _start = parse_ts(rep["start"])
            _age_h = round((now - _start).total_seconds() / 3600, 2) if _start else None
            geisterfahrer_reports.append({**rep, "category": "geisterfahrer",
                                          "age_hours": _age_h,
                                          "fresh": (_age_h is not None and _age_h <= 3)})
        if args.geisterfahrer:
            continue
        if args.bundesweit:
            cat = bundesweit_relevant(rep, args.max_age_hours,
                                      args.min_delay_minutes, now,
                                      args.min_stau_km)
            if not cat:
                filtered += 1
                continue
            rep["category"] = cat
            reports.append(rep)
        else:
            if rep["lat"] is None:
                skipped += 1
                continue
            if rep["distance_km"] > args.radius_km:
                continue
            rep["category"] = categorize(" ".join(
                [rep["title"] or "", rep["subtitle"] or ""] +
                [d for d in rep["description"] if isinstance(d, str)]))
            reports.append(rep)

    if args.geisterfahrer:
        geisterfahrer_reports.sort(key=lambda x: parse_ts(x["start"]) or
                                   datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        print(json.dumps({
            "ok": not errors, "geisterfahrer_scan": True,
            "check_complete": not errors and len(roads) > 0,
            "roads_checked": len(roads), "raw_count": len(raw),
            "count": len(geisterfahrer_reports),
            "active_ids": sorted(set(geisterfahrer_active_ids)),
            "error_count": len(errors), "errors": errors[:20],
            "reports": geisterfahrer_reports,
        }, ensure_ascii=False, indent=1))
    elif args.bundesweit:
        reports.sort(key=lambda x: parse_ts(x["start"]) or
                     datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        by_category = {}
        for r in reports:
            by_category[r["category"]] = by_category.get(r["category"], 0) + 1
        print(json.dumps({
            "ok": bool(reports) or not errors, "bundesweit": True,
            "roads_checked": len(roads), "raw_count": len(raw),
            "filtered_out": filtered, "count": len(reports),
            "by_category": by_category, "errors": errors[:20],
            "check_complete": not errors and len(roads) > 0,
            "geisterfahrer_active_ids": sorted(set(geisterfahrer_active_ids)),
            "error_count": len(errors), "reports": reports,
        }, ensure_ascii=False, indent=1))
    else:
        reports.sort(key=lambda x: x["distance_km"])
        print(json.dumps({"ok": not errors or bool(reports),
                          "count": len(reports),
                          "skipped_no_coords": skipped, "errors": errors,
                          "check_complete": not errors,
                          "geisterfahrer_active_ids": sorted(set(geisterfahrer_active_ids)),
                          "reports": reports}, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

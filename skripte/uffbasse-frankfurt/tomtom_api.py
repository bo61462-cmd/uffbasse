#!/usr/bin/env python3
"""TomTom Traffic + Routing (Betreiber-Entscheidung 11.12.2026: nutzen).

VORBEREITET, NICHT LIVE: braucht TOMTOM_API_KEY in der Umgebung
(Key aus Secure Vault, nie in Datei/Chat). Ohne Key: Exit 2 mit Hinweis.
Registrierung: developer.tomtom.com / MyTomTom, gratis, keine Kreditkarte.
Free-Kontingente (Stand Recherche 11.12.2026): Incident Details 2.500/Monat,
Routing 20.000/Monat. Darum: Incidents nur stündlich gebündelt abrufen
(1 BBox Rhein-Main = 1 Request), Routing nur vor Fahrten/Straßen-Check.

Modi:
  python3 tomtom_api.py incidents [--radius-km 35]
      Traffic Incidents in BBox um Frankfurt (Stadt 35 km; --radius-km 60
      fuer Autobahn-Umkreis). Ausgabe JSON {ok,count,incidents[]:
      id,category,delay_s,from,to,roads,description,start,end,lat,lng,
      distance_km}. Nur present, Sprache de-DE.
  python3 tomtom_api.py route LAT,LNG LAT,LNG [--depart now|ISO]
      Routing mit Live-Verkehr: {ok,length_m,travel_time_s,
      traffic_delay_s,departure,arrival}.
Dedup-ID = Hash aus Kategorie+Von+Nach+Strassen (TomTom-ID falls vorhanden).
Quelle in Posts: "Quelle: TomTom Traffic". 60-Min-/Radius-/Age-Regeln
des Monitors gelten wie bei anderen Quellen.
"""
import argparse, hashlib, json, math, os, sys, urllib.parse, urllib.request

CENTER = (50.1109, 8.6821)  # Frankfurt am Main
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
CATEGORIES = {0: "unbekannt", 1: "unfall", 2: "nebel", 3: "gefahr",
              4: "regen", 5: "glatteis", 6: "stau", 7: "fahrstreifen_gesperrt",
              8: "strasse_gesperrt", 9: "baustelle", 10: "wind",
              11: "ueberflutung", 14: "pannenfahrzeug"}


def key():
    k = os.environ.get("TOMTOM_API_KEY", "").strip()
    if not k:
        print(json.dumps({"ok": False, "error": "TOMTOM_API_KEY fehlt - "
                          "Registrierung developer.tomtom.com, Key via Secure Vault"}))
        sys.exit(2)
    return k


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def dist_km(lat, lng):
    p1, p2 = math.radians(CENTER[0]), math.radians(lat)
    dp = math.radians(lat - CENTER[0]); dl = math.radians(lng - CENTER[1])
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def bbox(radius_km):
    dlat = radius_km / 111.0
    dlng = radius_km / (111.0 * math.cos(math.radians(CENTER[0])))
    return (CENTER[1]-dlng, CENTER[0]-dlat, CENTER[1]+dlng, CENTER[0]+dlat)


def incidents(radius_km):
    fields = ("{incidents{type,geometry{type,coordinates},properties{id,"
              "iconCategory,magnitudeOfDelay,delay,from,to,roadNumbers,"
              "events{description,code},startTime,endTime}}}")
    q = urllib.parse.urlencode({
        "key": key(), "bbox": ",".join(f"{v:.5f}" for v in bbox(radius_km)),
        "fields": fields, "language": "de-DE", "timeValidityFilter": "present"})
    data = fetch(f"https://api.tomtom.com/traffic/services/5/incidentDetails?{q}")
    out = []
    for inc in data.get("incidents") or []:
        p = inc.get("properties") or {}
        coords = (inc.get("geometry") or {}).get("coordinates") or []
        # LineString: [[lng,lat],...]; Point: [lng,lat]
        first = coords[0] if coords and isinstance(coords[0], list) else coords
        lng, lat = (first + [None, None])[:2] if first else (None, None)
        if lat is None or dist_km(lat, lng) > radius_km:
            continue
        desc = "; ".join(e.get("description", "") for e in p.get("events") or [])
        ident = p.get("id") or hashlib.sha1(
            f"{p.get('iconCategory')}|{p.get('from')}|{p.get('to')}|"
            f"{p.get('roadNumbers')}".encode()).hexdigest()[:16]
        out.append({"id": f"tomtom-{ident}",
                    "category": CATEGORIES.get(p.get("iconCategory"), "sonstige"),
                    "magnitude": p.get("magnitudeOfDelay"),
                    "delay_s": p.get("delay"), "from": p.get("from"),
                    "to": p.get("to"), "roads": p.get("roadNumbers") or [],
                    "description": desc, "start": p.get("startTime"),
                    "end": p.get("endTime"), "lat": lat, "lng": lng,
                    "distance_km": round(dist_km(lat, lng), 1)})
    out.sort(key=lambda x: -(x["delay_s"] or 0))
    print(json.dumps({"ok": True, "count": len(out), "incidents": out},
                     ensure_ascii=False))


def route(a, b, depart):
    q = urllib.parse.urlencode({"key": key(), "traffic": "true",
                                "travelMode": "car", "routeType": "fastest",
                                "departAt": depart, "language": "de-DE"})
    data = fetch(f"https://api.tomtom.com/routing/1/calculateRoute/{a}:{b}/json?{q}")
    routes = data.get("routes") or []
    if not routes:
        print(json.dumps({"ok": False, "error": "keine Route"})); return
    s = routes[0].get("summary") or {}
    print(json.dumps({"ok": True, "length_m": s.get("lengthInMeters"),
                      "travel_time_s": s.get("travelTimeInSeconds"),
                      "traffic_delay_s": s.get("trafficDelayInSeconds"),
                      "departure": s.get("departureTime"),
                      "arrival": s.get("arrivalTime")}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    pi = sub.add_parser("incidents"); pi.add_argument("--radius-km", type=float, default=35)
    pr = sub.add_parser("route"); pr.add_argument("a"); pr.add_argument("b")
    pr.add_argument("--depart", default="now")
    args = ap.parse_args()
    if args.mode == "incidents":
        incidents(args.radius_km)
    else:
        route(args.a, args.b, args.depart)

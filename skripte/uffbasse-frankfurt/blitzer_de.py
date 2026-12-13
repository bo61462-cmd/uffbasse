#!/usr/bin/env python3
"""Blitzer.de-Meldungen im Umkreis um Frankfurt abrufen (inoffizieller Karten-Endpunkt).

Nutzung: python3 blitzer_de.py [--radius-km 40] [--max-age-hours 3] [--center 52.5200,13.4050]
Standard-Zentrum Frankfurt; Berlin-Gruppe: --center 52.5200,13.4050 --radius-km 35
Ausgabe: JSON mit reports[] (id, lat, lng, type, kind, label, bestand,
vmax, city, street, create_date, confirm_date, counter, distance_km).
Mobile (0-6: 1 Geschwindigkeit, 2 Rotlicht/Ampel, 3 Gewicht,
4 allg. Verkehrskontrolle, 5 Alkohol, 6 Abstand), Anhaenger ('ts'/7)
und feste Kontrollen (101 Abstand, 103 Auffahrt, 104 Spur, 105 Einfahrt,
106 Fussgaengerueberweg, 108 Gewicht, 109 Hoehe, 110 Rotlicht+Geschw.,
111 Rotlicht, 112/113 Section Control, 114 Tunnel, 115 Ueberholverbot,
117 stationaere Polizeikontrolle; 11 Rotlicht). Feste ohne Datum sind
bestand=true (keine Alt-Flut: Monitor sät IDs einmalig als gesehen).
"""
import argparse, json, math, sys, urllib.request

CENTER = (50.1109, 8.6821)  # Frankfurt am Main
TYPES = "ts,0,1,2,3,4,5,6,11,101,103,104,105,106,108,109,110,111,112,113,114,115,117"
KIND = {
    "0": ("unknown", "Kontrolle"), "1": ("speed", "Geschwindigkeitsblitzer"),
    "2": ("redlight", "Rotlichtkontrolle"), "3": ("weight", "Gewichtskontrolle"),
    "4": ("police", "Allgemeine Verkehrskontrolle"),
    "5": ("alcohol", "Alkoholkontrolle"), "6": ("distance", "Abstandskontrolle"),
    "7": ("speed", "Blitzeranhänger"), "ts": ("speed", "Blitzeranhänger"),
    "11": ("redlight", "Rotlichtkontrolle"), "101": ("distance", "Abstandskontrolle"),
    "103": ("access", "Auffahrtskontrolle"), "104": ("lane", "Spurkontrolle"),
    "105": ("entry", "Einfahrtskontrolle"), "106": ("crosswalk", "Fußgängerüberweg-Kontrolle"),
    "108": ("weight", "Gewichtskontrolle"), "109": ("height", "Höhenkontrolle"),
    "110": ("redlight_speed", "Rotlicht- & Geschwindigkeitskontrolle"),
    "111": ("redlight", "Rotlichtkontrolle"), "112": ("section_control", "Section Control"),
    "113": ("section_control", "Section Control Ende"), "114": ("tunnel", "Blitzer im Tunnel"),
    "115": ("overtaking", "Überholverbot-Kontrolle"),
    "117": ("police", "Stationäre Polizeikontrolle"),
}
UA = {"User-Agent": "Mozilla/5.0 (Uffbasse-Monitor)"}

def fetch(box):
    url = (f"https://www.blitzer.de/karte/api/markers?type={TYPES}"
           f"&box={box[0]:.5f},{box[1]:.5f},{box[2]:.5f},{box[3]:.5f}&z=18")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    return data.get("pois") or []

def collect(box, depth=0):
    pois = fetch(box)
    out = []
    for p in pois:
        t = p.get("type")
        if isinstance(t, int) and t >= 1000:  # Cluster -> kleiner zoomen
            if depth >= 3:
                continue
            lat, lng = float(p["lat"]), float(p["lng"])
            dlat, dlng = 0.045, 0.07
            out += collect((lat - dlat, lng - dlng, lat + dlat, lng + dlng), depth + 1)
        elif p.get("id"):
            out.append(p)
    return out

def dist_km(lat, lng, center=CENTER):
    r = 6371.0
    p1, p2 = math.radians(center[0]), math.radians(lat)
    dp = math.radians(lat - center[0]); dl = math.radians(lng - center[1])
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * r * math.asin(math.sqrt(a))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--radius-km", type=float, default=40)
    ap.add_argument("--max-age-hours", type=float, default=3)
    ap.add_argument("--center", default=None, help="lat,lng; Standard Frankfurt, Berlin 52.5200,13.4050")
    args = ap.parse_args()
    center = CENTER
    if args.center:
        center = tuple(float(x) for x in args.center.split(","))
    from datetime import datetime, timedelta
    now = datetime.now()
    cutoff = now - timedelta(hours=args.max_age_hours)
    dlat = args.radius_km / 111.32
    dlng = args.radius_km / (111.32 * math.cos(math.radians(center[0])))
    south, north = center[0] - dlat, center[0] + dlat
    west, east = center[1] - dlng, center[1] + dlng
    tile_lat, tile_lng = 0.18, 0.28
    seen, reports = set(), []
    lat = south
    while lat < north:
        lng = west
        while lng < east:
            box = (lat, lng, min(lat + tile_lat, north), min(lng + tile_lng, east))
            try:
                pois = collect(box)
            except Exception as e:
                print(json.dumps({"ok": False, "error": str(e)})); return
            for p in pois:
                pid = str(p["id"])
                if pid in seen:
                    continue
                seen.add(pid)
                d = dist_km(float(p["lat"]), float(p["lng"]), center)
                if d > args.radius_km:
                    continue
                created = p.get("create_date") or ""
                bestand = not created  # feste Anlagen ohne Meldedatum
                if created:
                    try:
                        cdt = datetime.strptime(created, "%Y-%m-%d %H:%M:%S")
                    except ValueError:
                        continue
                    if cdt < cutoff:
                        continue
                addr = p.get("address") or {}
                kind, label = KIND.get(str(p.get("type")), ("unknown", "Kontrolle"))
                reports.append({
                    "id": pid, "lat": p["lat"], "lng": p["lng"],
                    "type": p.get("type"), "kind": kind, "label": label,
                    "bestand": bestand, "vmax": p.get("vmax"),
                    "city": addr.get("city", ""), "street": addr.get("street", ""),
                    "create_date": created, "confirm_date": p.get("confirm_date", ""),
                    "counter": p.get("counter"), "distance_km": round(d, 1),
                })
            lng += tile_lng
        lat += tile_lat
    reports.sort(key=lambda r: r["create_date"], reverse=True)
    print(json.dumps({"ok": True, "count": len(reports), "reports": reports},
                     ensure_ascii=False))

if __name__ == "__main__":
    main()

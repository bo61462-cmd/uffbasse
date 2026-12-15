#!/usr/bin/env python3
"""Blitzer.de-Meldungen fuer alle Uffbasse-Gruppen abrufen (inoffizieller Karten-Endpunkt).

Nutzung:
  python3 blitzer_de.py [--radius-km 40] [--max-age-hours 3] [--center 52.5200,13.4050]
  python3 blitzer_de.py --all-groups [--bucket auto|A|B|C|D|all] [--max-age-hours 3]
  python3 blitzer_de.py --list-regions

--all-groups: Bucket A (Kern Rhein-Main + Berlin) immer plus rotierend ein
Bucket B (Sued/West), C (Nord/Ost) oder D (Mitte/Europa-Transit) je Lauf
(auto = 10-Minuten-Zeitslot). So ist jede Region mind. alle ~30 Min. dran,
ohne die Quelle zu hammern. --bucket all nur manuell/Test.
Alle Kontrolltypen: mobil 0 unbekannt, 1 Geschwindigkeit, 2 Rotlicht,
3 Gewicht, 4 allgemeine Verkehrskontrolle, 5 Alkohol, 6 Abstand,
7/ts Blitzeranhaenger, 11 Rotlicht; fest 100-120 (101 Abstand, 103 Auffahrt,
104 Spur, 105 Einfahrt, 106 Fussgaengerueberweg, 107 Geschwindigkeit,
108 Gewicht, 109 Hoehe, 110 Rotlicht+Geschw., 111 Rotlicht,
112/113 Section Control, 114 Tunnel, 115 Ueberholverbot,
117 stationaere Polizeikontrolle, uebrige als Kontrolle mit Typnummer).
Ausgabe JSON: ok, fetched_at, bucket(s), centers_checked, request_count,
partial, errors, count, fresh_count, bestand_count, by_kind, reports[]
(id, lat, lng, type, kind, label, emoji, priority, mobile_fixed, trailer,
bestand, dedup_minutes, dedup_key, vmax, city, street, create_date,
confirm_date, counter, distance_km, regions[]).
Feste ohne Datum sind bestand=true (Monitor saet IDs einmalig still als
gesehen, 120-Min-Dedup, nur neue Meldung posten). Frische mobile
Kontrollen (allgemein/Alkohol/Abstand/Gewicht/Polizei) = HOCH + 👮,
Rotlichtkontrolle = 👮🚨 (derselbe Polizeimann + rote Warnsirene,
Betreiber 14.12.2026 22:06 CET), Geschwindigkeit/Anhaenger = 📷. Quelle oeffentlich NIE nennen.
HTTP 403/429: sofort stoppen, partial=true, kein Retry-Hammern.
"""
import argparse, json, math, re, sys, threading, time, unicodedata, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timedelta

CENTER = (50.1109, 8.6821)  # Frankfurt am Main
TYPES_MOBILE = ",".join(["ts"] + [str(i) for i in range(0, 8)] + ["11"])
TYPES_FIXED = ",".join(str(i) for i in range(100, 121))
TYPES = TYPES_MOBILE + "," + TYPES_FIXED
KIND = {
    "0": ("unknown", "Kontrolle"), "1": ("speed", "Geschwindigkeitsblitzer"),
    "2": ("redlight", "Rotlichtkontrolle"), "3": ("weight", "Gewichtskontrolle"),
    "4": ("police", "Allgemeine Verkehrskontrolle"),
    "5": ("alcohol", "Alkoholkontrolle"), "6": ("distance", "Abstandskontrolle"),
    "7": ("speed", "Blitzeranhänger"), "ts": ("speed", "Blitzeranhänger"),
    "11": ("redlight", "Rotlichtkontrolle"), "101": ("distance", "Abstandskontrolle"),
    "103": ("access", "Auffahrtskontrolle"), "104": ("lane", "Spurkontrolle"),
    "105": ("entry", "Einfahrtskontrolle"), "106": ("crosswalk", "Fußgängerüberweg-Kontrolle"),
    "107": ("speed", "Fester Geschwindigkeitsblitzer"),
    "108": ("weight", "Gewichtskontrolle"), "109": ("height", "Höhenkontrolle"),
    "110": ("redlight_speed", "Rotlicht- & Geschwindigkeitskontrolle"),
    "111": ("redlight", "Rotlichtkontrolle"), "112": ("section_control", "Section Control"),
    "113": ("section_control", "Section Control Ende"), "114": ("tunnel", "Blitzer im Tunnel"),
    "115": ("overtaking", "Überholverbot-Kontrolle"),
    "117": ("police", "Stationäre Polizeikontrolle"),
}
POLICE_KINDS = {"police", "alcohol", "distance", "weight", "unknown"}
REDLIGHT_KINDS = {"redlight", "redlight_speed"}  # 👮🚨 Betreiber 14.12.2026 22:06 CET
UA = {"User-Agent": "Mozilla/5.0 (Uffbasse-Monitor)"}

# (Bucket, Zielname, lat, lng, Radius km) -- alle eigenen Gruppen/Kanaele.
# Routing entscheidet der Monitor (Stadt/Kreis/Region/Bundesland/Autobahn);
# regions[] hier = alle Zentren, in deren Radius die Meldung liegt.
REGIONS = [
    # A: Kern Rhein-Main + Berlin, jeden Lauf
    ("A", "Hauptgruppe Rhein-Main/Frankfurt", 50.1109, 8.6821, 40),
    ("A", "Offenbach", 50.0956, 8.7761, 30),
    ("A", "Wiesbaden", 50.0782, 8.2398, 35),
    ("A", "Mainz", 49.9929, 8.2473, 35),
    ("A", "Darmstadt", 49.8728, 8.6512, 40),
    ("A", "Taunus/Bad Homburg", 50.2268, 8.6179, 35),
    ("A", "Aschaffenburg.Spessart.Unterfranken", 49.9781, 9.1468, 45),
    ("A", "Main-Kinzig/Hanau", 50.1328, 8.9166, 40),
    ("A", "Wetterau/Friedberg", 50.3356, 8.7553, 40),
    ("A", "Groß-Gerau/Rüsselsheim", 49.9919, 8.4131, 35),
    ("A", "Bergstraße/Bensheim", 49.6811, 8.6228, 40),
    ("A", "Odenwald/Erbach", 49.6597, 8.9936, 45),
    ("A", "Gießen-Vogelsberg", 50.5841, 8.6784, 50),
    ("A", "Lahn-Dill-Siegerland/Wetzlar", 50.5569, 8.5019, 45),
    ("A", "Lahn-Dill-Siegerland/Siegen", 50.8748, 8.0243, 45),
    ("A", "Marburg-Biedenkopf", 50.8022, 8.7668, 50),
    ("A", "Rhein-Lahn/Limburg", 50.3833, 8.0667, 45),
    ("A", "Limburg-Weilburg/Westerwald/Montabaur", 50.4372, 7.8256, 50),
    ("A", "Rhein-Nahe/Bad Kreuznach", 49.8467, 7.8669, 45),
    ("A", "Rhein-Nahe/Idar-Oberstein", 49.7119, 7.3090, 40),
    ("A", "Rhein-Hunsrück/Simmern", 49.9833, 7.5167, 45),
    ("A", "Rhein-Neckar/Mannheim", 49.4875, 8.4660, 40),
    ("A", "Hessen", 50.6521, 9.1624, 60),
    ("A", "Rheinland-Pfalz/Worms", 49.6341, 8.3507, 40),
    ("A", "Blitzer030 Berlin/A10", 52.5200, 13.4050, 50),
    ("A", "Brandenburg/Potsdam", 52.4009, 13.0591, 60),
    # B: Sued/West
    ("B", "Stuttgart", 48.7758, 9.1829, 50),
    ("B", "Tübingen-Reutlingen", 48.5216, 9.0576, 40),
    ("B", "Karlsruhe", 49.0069, 8.4037, 50),
    ("B", "Freiburg", 47.9990, 7.8421, 50),
    ("B", "Ulm", 48.4011, 9.9876, 50),
    ("B", "Baden-Württemberg/Heilbronn", 49.1427, 9.2109, 50),
    ("B", "Bodensee/Konstanz", 47.6779, 9.1732, 50),
    ("B", "München", 48.1372, 11.5755, 45),
    ("B", "Nürnberg/Bayern-Nord", 49.4521, 11.0767, 50),
    ("B", "Augsburg/Bayern-Süd", 48.3705, 10.8978, 50),
    ("B", "Würzburg", 49.7913, 9.9534, 50),
    ("B", "Regensburg", 49.0195, 12.0975, 50),
    ("B", "Bayern/Ingolstadt", 48.7665, 11.4258, 50),
    ("B", "Bayern/Passau", 48.5667, 13.4319, 45),
    ("B", "Saarland/Saarbrücken", 49.2402, 6.9969, 50),
    ("B", "Rheinland-Pfalz/Trier", 49.7490, 6.6371, 50),
    ("B", "Rheinland-Pfalz/Kaiserslautern", 49.4401, 7.7491, 50),
    ("B", "Koblenz", 50.3569, 7.5890, 50),
    ("B", "NRW/Köln", 50.9375, 6.9603, 40),
    ("B", "NRW/Bonn", 50.7374, 7.0982, 35),
    ("B", "NRW/Aachen", 50.7753, 6.0839, 40),
    ("B", "NRW/Düsseldorf", 51.2277, 6.7735, 50),
    ("B", "NRW/Essen", 51.4556, 7.0116, 45),
    ("B", "NRW/Dortmund", 51.5136, 7.4653, 45),
    ("B", "NRW/Duisburg", 51.4344, 6.7623, 40),
    ("B", "NRW/Bielefeld", 52.0302, 8.5325, 50),
    ("B", "Münster", 51.9607, 7.6261, 50),
    ("B", "Luxemburg", 49.6116, 6.1319, 45),
    # C: Nord/Ost
    ("C", "Hamburg", 53.5511, 9.9937, 45),
    ("C", "Niedersachsen/Bremen/Hannover", 52.3759, 9.7320, 55),
    ("C", "Niedersachsen/Bremen/Bremen", 53.0793, 8.8017, 50),
    ("C", "Braunschweig-Wolfsburg", 52.2689, 10.5268, 50),
    ("C", "Osnabrück", 52.2799, 8.0472, 50),
    ("C", "Niedersachsen/Oldenburg", 53.1435, 8.2146, 50),
    ("C", "Niedersachsen/Göttingen", 51.5413, 9.9158, 50),
    ("C", "Rostock/Mecklenburg-Vorpommern", 54.0924, 12.0991, 60),
    ("C", "Mecklenburg-Vorpommern/Schwerin", 53.6355, 11.4012, 60),
    ("C", "Kiel/Lübeck/Kiel", 54.3233, 10.1228, 55),
    ("C", "Kiel/Lübeck/Lübeck", 53.8655, 10.6866, 50),
    ("C", "Schleswig-Holstein/Flensburg", 54.7937, 9.4469, 50),
    ("C", "Dresden/Sachsen", 51.0504, 13.7373, 55),
    ("C", "Leipzig/Halle/Leipzig", 51.3397, 12.3731, 55),
    ("C", "Chemnitz", 50.8278, 12.9214, 50),
    ("C", "Brandenburg/Cottbus", 51.7563, 14.3329, 60),
    # D: Mitte + Europa-Transit
    ("D", "Nordhessen/Kassel", 51.3127, 9.4797, 55),
    ("D", "Nordhessen/Fulda", 50.5558, 9.6808, 55),
    ("D", "Thüringen/Erfurt", 50.9848, 11.0299, 55),
    ("D", "Erfurt/Jena", 50.9271, 11.5892, 45),
    ("D", "Thüringen/Gera", 50.8772, 12.0819, 45),
    ("D", "Magdeburg/Sachsen-Anhalt", 52.1205, 11.6276, 55),
    ("D", "Leipzig/Halle/Halle", 51.4969, 11.9688, 50),
    ("D", "Sachsen-Anhalt/Dessau", 51.8386, 12.2456, 45),
    ("D", "Europa/Wien", 48.2082, 16.3738, 50),
    ("D", "Europa/Salzburg", 47.8095, 13.0550, 50),
    ("D", "Tirol/Innsbruck", 47.2692, 11.4041, 50),
    ("D", "Vorarlberg/Bregenz", 47.5031, 9.7471, 45),
    ("D", "Europa/Zürich", 47.3769, 8.5417, 50),
    ("D", "Europa/Basel", 47.5596, 7.5886, 45),
    ("D", "Grand Est/Strasbourg", 48.5734, 7.7521, 45),
    ("D", "Grand Est/Metz", 49.1193, 6.1757, 45),
]

class StopFetch(Exception):
    pass

class Fetcher:
    def __init__(self, max_requests=350, delay=0.25, types=TYPES):
        self.cache = {}
        self.requests = 0
        self.max_requests = max_requests
        self.delay = delay
        self.errors = []
        self.lock = threading.Lock()
        self.stopped = None
        self.types = types

    def fetch(self, box):
        key = tuple(round(x, 5) for x in box)
        with self.lock:
            if key in self.cache:
                return self.cache[key]
            if self.stopped:
                raise StopFetch(self.stopped)
            if self.requests >= self.max_requests:
                raise StopFetch(f"request budget {self.max_requests} erreicht")
            self.requests += 1
        url = (f"https://www.blitzer.de/karte/api/markers?type={self.types}"
               f"&box={box[0]:.5f},{box[1]:.5f},{box[2]:.5f},{box[3]:.5f}&z=18")
        req = urllib.request.Request(url, headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                with self.lock:
                    self.stopped = f"HTTP {e.code} - sofort gestoppt, kein Retry"
                raise StopFetch(self.stopped)
            raise
        pois = data.get("pois") or []
        with self.lock:
            self.cache[key] = pois
        if self.delay:
            time.sleep(self.delay)
        return pois

    def collect(self, box, depth=0):
        out = []
        for p in self.fetch(box):
            t = p.get("type")
            if isinstance(t, int) and t >= 1000:  # Cluster -> kleiner zoomen
                if depth >= 3:
                    continue
                lat, lng = float(p["lat"]), float(p["lng"])
                out += self.collect((lat - 0.045, lng - 0.07, lat + 0.045, lng + 0.07), depth + 1)
            elif p.get("id"):
                out.append(p)
        return out

def dist_km(lat, lng, center):
    r = 6371.0
    p1, p2 = math.radians(center[0]), math.radians(lat)
    dp = math.radians(lat - center[0]); dl = math.radians(lng - center[1])
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * r * math.asin(math.sqrt(a))

def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s.replace("ß", "ss")).strip()

def enrich(p, regions, distance):
    t = str(p.get("type"))
    kind, label = KIND.get(t, ("unknown", f"Kontrolle (Typ {t})"))
    created = p.get("create_date") or ""
    bestand = not created
    trailer = t in ("7", "ts")
    fixed = t.isdigit() and int(t) >= 100
    emoji = "👮🚨" if kind in REDLIGHT_KINDS else ("👮" if kind in POLICE_KINDS else "📷")
    priority = "HOCH" if (not bestand and kind in POLICE_KINDS) else (
        "SCHWACH" if bestand else "NORMAL")
    addr = p.get("address") or {}
    city, street = addr.get("city", ""), addr.get("street", "")
    return {
        "id": str(p["id"]), "lat": p["lat"], "lng": p["lng"],
        "type": p.get("type"), "kind": kind, "label": label,
        "emoji": emoji, "priority": priority,
        "mobile_fixed": "fest" if fixed else "mobil", "trailer": trailer,
        "bestand": bestand, "dedup_minutes": 120 if bestand else 60,
        "dedup_key": f"{norm(city)}|{norm(street)}|{kind}",
        "vmax": p.get("vmax"), "city": city, "street": street,
        "create_date": created, "confirm_date": p.get("confirm_date", ""),
        "counter": p.get("counter"), "distance_km": round(distance, 1),
        "regions": regions,
    }

def scan(fetcher, centers, cutoff):
    """Gemeinsames Kachelraster ueber alle Zentren (jede Kachel 1x abrufen),
    Meldung bekommt regions[] = alle Zentren, in deren Radius sie liegt."""
    reports, partial = {}, False
    boxes = []
    for name, clat, clng, radius in centers:
        dlat = radius / 111.32
        dlng = radius / (111.32 * math.cos(math.radians(clat)))
        boxes.append((clat - dlat, clng - dlng, clat + dlat, clng + dlng))
    south = min(b[0] for b in boxes); west = min(b[1] for b in boxes)
    north = max(b[2] for b in boxes); east = max(b[3] for b in boxes)
    # Kacheln nur, wenn sie mindestens eine Zentren-Box schneiden
    tiles = []
    lat = south
    while lat < north:
        lng = west
        while lng < east:
            tile = (lat, lng, min(lat + 0.70, north), min(lng + 1.10, east))
            if any(tile[0] < b[2] and tile[2] > b[0] and tile[1] < b[3] and tile[3] > b[1]
                   for b in boxes):
                tiles.append(tile)
            lng += 1.10
        lat += 0.70
    def work(tile):
        try:
            return fetcher.collect(tile), None
        except Exception as e:
            return [], e
    with ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(work, tiles))
    for pois, err in results:
        if err is not None:
            if str(err) not in fetcher.errors:
                fetcher.errors.append(str(err))
            partial = True
        for p in pois:
            pid = str(p["id"])
            if pid in reports:
                continue
            plat, plng = float(p["lat"]), float(p["lng"])
            regs, best = [], None
            for name, clat, clng, radius in centers:
                d = dist_km(plat, plng, (clat, clng))
                if d <= radius:
                    regs.append(name)
                    best = d if best is None else min(best, d)
            if not regs:
                continue
            created = p.get("create_date") or ""
            if created:
                try:
                    if datetime.strptime(created, "%Y-%m-%d %H:%M:%S") < cutoff:
                        continue
                except ValueError:
                    continue
            reports[pid] = enrich(p, regs, best)
    return reports, partial

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--radius-km", type=float, default=40)
    ap.add_argument("--max-age-hours", type=float, default=3)
    ap.add_argument("--center", default=None, help="lat,lng; Standard Frankfurt")
    ap.add_argument("--all-groups", action="store_true",
                    help="alle Gruppen: Bucket A immer + rotierend B/C/D")
    ap.add_argument("--bucket", default="auto", choices=["auto", "A", "B", "C", "D", "all"])
    ap.add_argument("--list-regions", action="store_true")
    ap.add_argument("--max-requests", type=int, default=350)
    ap.add_argument("--fixed", default="auto", choices=["auto", "always", "never"],
                    help="feste Anlagen: auto=nur Rotations-Bucket, always=alle, never=keine")
    ap.add_argument("--delay", type=float, default=0.25, help="Pause je Request (s)")
    args = ap.parse_args()

    if args.list_regions:
        print(json.dumps({"ok": True, "regions": [
            {"bucket": b, "name": n, "lat": la, "lng": lo, "radius_km": r}
            for b, n, la, lo, r in REGIONS]}, ensure_ascii=False))
        return

    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Europe/Berlin")).replace(tzinfo=None)
    cutoff = now - timedelta(hours=args.max_age_hours)

    if args.all_groups:
        if args.bucket == "all":
            buckets = ["A", "B", "C", "D"]
        elif args.bucket == "auto":
            slot = int(now.timestamp() // 600) % 3
            buckets = ["A", ["B", "C", "D"][slot]]
        elif args.bucket == "A":
            buckets = ["A"]
        else:
            buckets = ["A", args.bucket]
        centers = [(n, la, lo, r) for b, n, la, lo, r in REGIONS if b in buckets]
        if args.fixed == "always" or args.bucket in ("A", "all"):
            fixed_buckets = buckets
        elif args.fixed == "never":
            fixed_buckets = []
        else:  # auto: feste Anlagen rotieren A/B/C/D, mobile immer A+Rotation
            slot4 = int(now.timestamp() // 600) % 4
            fixed_buckets = [["A", "B", "C", "D"][slot4]]
    else:
        fixed_buckets = [] if args.fixed == "never" else ["A"]
        buckets = []
        center = CENTER
        if args.center:
            center = tuple(float(x) for x in args.center.split(","))
        centers = [("center", center[0], center[1], args.radius_km)]

    # Mobil (inkl. Abstand/Alkohol/allg. Kontrolle/Rotlicht/Anhaenger) immer,
    # fest (Bestand) schonend rotierend - sonst hunderte Cluster-Requests je Lauf.
    fetcher = Fetcher(max_requests=args.max_requests, delay=args.delay, types=TYPES_MOBILE)
    reports_d, partial = scan(fetcher, centers, cutoff)
    if fixed_buckets:
        fixed_centers = centers if not args.all_groups else [
            (n, la, lo, r) for b, n, la, lo, r in REGIONS if b in fixed_buckets]
        ff = Fetcher(max_requests=args.max_requests, delay=args.delay, types=TYPES_FIXED)
        fixed_d, fixed_partial = scan(ff, fixed_centers, cutoff)
        for pid, rep in fixed_d.items():
            if pid in reports_d:
                for reg in rep["regions"]:
                    if reg not in reports_d[pid]["regions"]:
                        reports_d[pid]["regions"].append(reg)
            else:
                reports_d[pid] = rep
        partial = partial or fixed_partial
        fetcher.requests += ff.requests
        fetcher.errors += ff.errors
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Europe/Berlin")).replace(tzinfo=None)
    reports = sorted(reports_d.values(), key=lambda r: r["create_date"], reverse=True)
    fresh = [r for r in reports if not r["bestand"]]
    print(json.dumps({
        "ok": True, "fetched_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "buckets": buckets, "fixed_buckets": fixed_buckets, "centers_checked": [c[0] for c in centers],
        "request_count": fetcher.requests, "partial": partial,
        "errors": fetcher.errors,
        "count": len(reports), "fresh_count": len(fresh),
        "bestand_count": len(reports) - len(fresh),
        "by_kind": dict(Counter(r["kind"] for r in reports)),
        "fresh_by_kind": dict(Counter(r["kind"] for r in fresh)),
        "reports": reports,
    }, ensure_ascii=False))

if __name__ == "__main__":
    main()

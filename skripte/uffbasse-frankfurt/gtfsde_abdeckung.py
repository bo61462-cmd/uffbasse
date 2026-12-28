#!/usr/bin/env python3
"""gtfs.de-Realtime parallel messen (Klaus 15.12.2026 21:19 CET, nur Test).

Feed: https://realtime.gtfs.de/realtime-free.pb (minuetlich, TripUpdates +
ServiceAlerts, CC BY-SA 4.0, DELFI-Daten via gtfs.de). Statische Zuordnung
Route->Modus/Agency aus https://download.gtfs.de/germany/nv_free/latest.zip
(CC BY 4.0, DELFI e.V.), routes.txt/agency.txt werden gecacht.
Misst je Ticker-Region x Modus: Linien mit Echtzeit, Fahrten mit
Verspaetung >=15 Min. (Bus >=20), Ausfaelle, ServiceAlerts.
Region aus Agency-Name (Keyword-Mapping, ehrlich als Naeherung markiert).
KEIN Produktiv-Posten, nur Messung. Protobuf wird ohne Zusatzpaket
per Minimal-Parser gelesen (nur benoetigte Felder).
"""
import argparse, collections, csv, io, json, os, re, urllib.request, zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
RT_URL = "https://realtime.gtfs.de/realtime-free.pb"
STATIC_URL = "https://download.gtfs.de/germany/nv_free/latest.zip"
UA = {"User-Agent": "Uffbasse-OePNVTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
CACHE = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/"
    "uffbasse/gtfsde-static-cache.json")
STATIC_ZIP = os.environ.get("GTFSDE_STATIC_ZIP", os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse/gtfsde-nv-free.zip"))

# Agency-Keyword -> Ticker-Region (Naeherung, Reihenfolge = Prioritaet)
REGION_KEYWORDS = [
    ("ÖPNV.Berlin", ["berliner verkehrsbetriebe", "s-bahn berlin", "vbb"]),
    ("ÖPNV.Hamburg", ["hamburger hochbahn", "hamburger verkehrsverbund", "verkehrsbetriebe hamburg"]),
    ("ÖPNV.München", ["münchner verkehrs", "stadtwerke münchen"]),
    ("ÖPNV.Köln-Bonn", ["kölner verkehrs", "stadtwerke bonn", "verkehrsverbund rhein-sieg"]),
    ("ÖPNV.Stuttgart", ["stuttgarter straßenbahnen", "verkehrsverbund stuttgart", "s-bahn stuttgart"]),
    ("ÖPNV.Hannover", ["üstra", "großraumverkehr hannover", "regiobus hannover", "s-bahn hannover"]),
    ("ÖPNV.Rhein-Main", ["verkehrsgesellschaft frankfurt", "traffiq", "eswe",
                         "mainzer mobilität", "heag", "rmv", "offenbacher verkehrs",
                         "hanauer straßenbahn", "in-der-city-bus"]),
    ("ÖPNV.Rhein-Neckar", ["rhein-neckar-verkehr", "verkehrsverbund rhein-neckar", "rnv"]),
    ("ÖPNV.Düsseldorf", ["rheinbahn"]),
    ("ÖPNV.Nürnberg", ["verkehrsag nürnberg", "verkehrsverbund großraum nürnberg", "omnibusverkehr franken"]),
    ("ÖPNV.Leipzig", ["leipziger verkehrsbetriebe", "regionalbus leipzig"]),
    ("ÖPNV.Dresden", ["dresdner verkehrsbetriebe", "verkehrsverbund oberelbe"]),
    ("ÖPNV.Bremen", ["bremer straßenbahn", "bsag", "vbn", "bremerhavenbus"]),
    ("ÖPNV.Karlsruhe", ["verkehrsbetriebe karlsruhe", "karlsruher verkehrsverbund", "albtal"]),
    ("ÖPNV.Aachen", ["aseag", "aachener straßenbahn", "rurtalbus"]),
    ("ÖPNV.Bielefeld", ["mobiel", "ostwestfalen-lippe"]),
    ("ÖPNV.Kassel", ["kasseler verkehrs", "nvv - faisy", "regiotram"]),
    ("ÖPNV.Augsburg", ["augsburger verkehrs"]),
    ("ÖPNV.Braunschweig", ["braunschweiger verkehrs", "tarifverb region braunschweig", "regionalbus braunschweig"]),
    ("ÖPNV.Chemnitz", ["chemnitzer verkehrs", "cvag", "mittelsachsen"]),
    ("ÖPNV.Kiel", ["kieler verkehrsgesellschaft", "kvg kiel", "nah.sh", "autokraft"]),
    ("ÖPNV.Halle", ["hallesche verkehrs", "havag"]),
    ("ÖPNV.Magdeburg", ["magdeburger verkehrsbetriebe", "mvb"]),
    ("ÖPNV.Freiburg", ["freiburger verkehrs", "vag freiburg"]),
    ("ÖPNV.Saarbrücken", ["saarbahn", "saarvv"]),
    ("ÖPNV.Ruhrgebiet", ["bochum-gelsenkirchener", "dortmunder stadtwerke", "essener verkehrs", "vestische",
                         "stadtwerke oberhausen", "duisburger verkehrsgesellschaft",
                         "hcr", "vrr"]),
    ("ÖPNV.VAB", ["stadtwerke aschaffenburg", "verkehrsgesellschaft mbh untermain",
                  "kahlgrund-verkehrs", "verkehrsgemeinschaft am bayerischen untermain"]),
    ("ÖPNV.VSN", ["göttinger verkehrsbetriebe", "goevb", "verkehrsverbund süd-niedersachsen"]),
    ("ÖPNV.VRT", ["stadtwerke trier", "verkehrsverbund region trier"]),
    ("ÖPNV.NVM", ["würzburger versorgungs", "würzburger straßenbahn",
                  "nahverkehr mainfranken", "verkehrsverbund mainfranken",
                  "stadtwerke schweinfurt"]),
]
ROUTE_TYPE_MODE = {0: "Tram", 1: "U-Bahn", 2: "Regionalzug", 3: "Bus",
                   4: "Fähre", 5: "Tram", 6: "Seilbahn", 7: "Standseilbahn",
                   11: "Bus", 12: "Tram"}


# --- Minimaler Protobuf-Parser (nur Wire-Typen 0/2) ---
def fields(buf):
    i, n = 0, len(buf)
    while i < n:
        tag, i = _varint(buf, i)
        num, wt = tag >> 3, tag & 7
        if wt == 0:
            val, i = _varint(buf, i)
            yield num, val
        elif wt == 2:
            ln, i = _varint(buf, i)
            yield num, buf[i:i + ln]
            i += ln
        elif wt == 5:
            i += 4
        elif wt == 1:
            i += 8
        else:
            raise ValueError(f"Wire-Typ {wt}")


def _varint(buf, i):
    shift = val = 0
    while True:
        b = buf[i]; i += 1
        val |= (b & 0x7F) << shift
        if not b & 0x80:
            return val, i
        shift += 7


def signed(v):
    return v - (1 << 64) if v >= (1 << 63) else v


def parse_rt(data):
    """-> (trip_updates, alerts); TripUpdate: route_id, max_delay_s, cancelled"""
    trips, alerts = [], []
    for num, ent in fields(data):
        if num != 2:
            continue
        for fnum, fval in fields(ent):
            if fnum == 3:  # TripUpdate
                route_id, cancelled, max_delay = None, False, None
                for tnum, tval in fields(fval):
                    if tnum == 1:  # TripDescriptor
                        for dnum, dval in fields(tval):
                            if dnum == 5:
                                route_id = dval.decode("utf-8", "replace")
                            elif dnum == 1:
                                route_id = "trip:" + dval.decode("utf-8", "replace")
                            elif dnum == 4 and dval == 3:
                                cancelled = True
                    elif tnum == 2:  # StopTimeUpdate
                        for snum, sval in fields(tval):
                            if snum in (2, 3):  # arrival/departure
                                for enum, ev in fields(sval):
                                    if enum == 1:
                                        d = signed(ev)
                                        max_delay = d if max_delay is None \
                                            else max(max_delay, d)
                trips.append((route_id, max_delay, cancelled))
            elif fnum == 5:  # Alert
                routes, header = [], ""
                for anum, aval in fields(fval):
                    # gtfs.de-Schema (live 15.12.2026): informed_entity=5
                    # mit trip=4 (TripDescriptor), header=10, description=11
                    if anum == 5 and isinstance(aval, bytes):
                        for enum, ev in fields(aval):
                            if enum == 2 and isinstance(ev, bytes):
                                routes.append(ev.decode("utf-8", "replace"))
                            elif enum == 4 and isinstance(ev, bytes):
                                for dnum, dv in fields(ev):
                                    if dnum == 1 and isinstance(dv, bytes):
                                        routes.append("trip:" + dv.decode(
                                            "utf-8", "replace"))
                    elif anum in (10, 11) and isinstance(aval, bytes) and not header:
                        for tnum, tval in fields(aval):
                            if tnum == 1 and isinstance(tval, bytes):
                                for xnum, xv in fields(tval):
                                    if xnum == 1 and isinstance(xv, bytes):
                                        header = xv.decode("utf-8", "replace")
                alerts.append((routes, header))
    return trips, alerts


def _static_from_zip(zf):
    agencies = {}
    if "agency.txt" in zf.namelist():
        for row in csv.DictReader(io.TextIOWrapper(
                zf.open("agency.txt"), encoding="utf-8-sig")):
            agencies[row.get("agency_id", "")] = row.get("agency_name", "")
    routes = {}
    for row in csv.DictReader(io.TextIOWrapper(
            zf.open("routes.txt"), encoding="utf-8-sig")):
        try:
            rtype = int(row.get("route_type") or 3)
        except ValueError:
            rtype = 3
        routes[row["route_id"]] = {
            "type": rtype,
            "agency": agencies.get(row.get("agency_id", ""), ""),
            "name": row.get("route_short_name") or row.get("route_long_name") or ""}
    trips_map = {}
    if "trips.txt" in zf.namelist():
        for row in csv.DictReader(io.TextIOWrapper(
                zf.open("trips.txt"), encoding="utf-8-sig")):
            trips_map[row["trip_id"]] = row["route_id"]
    return routes, trips_map, len(agencies)


def load_static(refresh=False):
    """Routen/Trips IMMER aus derselben Statik-Version wie die
    stop_times-ZIP (Klaus 23.12.2026 00:43 CET): gtfs.de vergibt die
    kurzen IDs je Feed-Version neu; ein aelterer Routen-Cache gegen eine
    frische ZIP ordnete Fahrten fremden Regionen zu (z. B. Ulm-Linie als
    BVG Berlin). Ist die ZIP neuer als der Cache, wird der Cache aus
    genau dieser ZIP neu gebaut; schlaegt das fehl, Fehler statt
    Weiterposten mit gemischten Versionen (fail closed)."""
    zip_mtime = (os.path.getmtime(STATIC_ZIP)
                 if os.path.exists(STATIC_ZIP) else None)
    if os.path.exists(CACHE) and not refresh:
        cache = json.load(open(CACHE))
        if zip_mtime is None or cache.get("zip_mtime") == zip_mtime:
            return cache
    if zip_mtime is not None:
        with zipfile.ZipFile(STATIC_ZIP) as zf:
            routes, trips_map, n_ag = _static_from_zip(zf)
    else:
        req = urllib.request.Request(STATIC_URL, headers=UA)
        with urllib.request.urlopen(req, timeout=300) as r:
            blob = r.read()
        routes, trips_map, n_ag = _static_from_zip(
            zipfile.ZipFile(io.BytesIO(blob)))
    out = {"fetched_at": datetime.now(BERLIN).isoformat(),
           "zip_mtime": zip_mtime,
           "routes": routes, "agencies": n_ag, "trips": trips_map}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE + ".tmp"
    json.dump(out, open(tmp, "w"), ensure_ascii=False)
    os.replace(tmp, CACHE)
    return out

def region_of(agency):
    a = (agency or "").lower()
    for region, kws in REGION_KEYWORDS:
        if any(k in a for k in kws):
            return region
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-static", action="store_true")
    ap.add_argument("--out", default=None, help="Markdown-Messdatei schreiben")
    args = ap.parse_args()
    now = datetime.now(BERLIN)
    static = load_static(args.refresh_static)
    routes = static["routes"]
    req = urllib.request.Request(RT_URL, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    trips, alerts = parse_rt(data)
    # Region x Modus: Linien mit Echtzeit, Fahrten, >=Schwelle, Ausfaelle
    stats = collections.defaultdict(lambda: collections.defaultdict(
        lambda: {"lines": set(), "trips": 0, "over": 0, "cancelled": 0}))
    unmatched_routes, total_over = set(), 0
    trips_map = static.get("trips", {})
    for route_id, delay, cancelled in trips:
        if route_id and route_id.startswith("trip:"):
            route_id = trips_map.get(route_id[5:])
        info = routes.get(route_id or "")
        if not info:
            unmatched_routes.add(route_id)
            continue
        mode = ROUTE_TYPE_MODE.get(info["type"], f"Typ{info['type']}")
        region = region_of(info["agency"]) or "Sonstige/DB o. ä."
        cell = stats[region][mode]
        cell["lines"].add(route_id)
        cell["trips"] += 1
        thr = 20 * 60 if mode == "Bus" else 15 * 60
        if cancelled:
            cell["cancelled"] += 1
        elif delay is not None and delay >= thr:
            cell["over"] += 1
            total_over += 1
    alert_stats = collections.Counter()
    for route_ids, _h in alerts:
        resolved = [trips_map.get(r[5:], r) if r.startswith("trip:") else r
                    for r in route_ids]
        regs = {region_of(routes[r]["agency"]) for r in resolved
                if r in routes} - {None}
        for reg in regs or {"Sonstige/DB o. ä."}:
            alert_stats[reg] += 1
    result = {
        "checked_at": now.isoformat(), "feed_bytes": len(data),
        "trip_updates": len(trips), "alerts": len(alerts),
        "static_routes": len(routes), "static_agencies": static["agencies"],
        "unmatched_route_ids": len(unmatched_routes),
        "trips_over_threshold": total_over,
        "regions": {reg: {mode: {**c, "lines": len(c["lines"])}
                          for mode, c in modes.items()}
                    for reg, modes in sorted(stats.items())},
        "alerts_by_region": dict(alert_stats),
        "source": "gtfs.de realtime-free (DELFI, CC BY-SA 4.0), "
                  "Statik nv_free (CC BY 4.0, DELFI e.V.)"}
    if args.out:
        lines = [f"# gtfs.de-Abdeckung, Messung {now:%d.%m.%Y %H:%M} CET", "",
                 f"Feed `realtime-free.pb`: {len(data)/1e6:.1f} MB, "
                 f"{len(trips)} TripUpdates, {len(alerts)} ServiceAlerts. "
                 f"Statik nv_free: {len(routes)} Routen, "
                 f"{static['agencies']} Agencies, "
                 f"{len(unmatched_routes)} RT-Route-IDs ohne Statik-Treffer.",
                 "Region = Agency-Keyword-Näherung. Schwelle ≥15 Min. "
                 "(Bus ≥20) wie Ticker. Lizenz: RT CC BY-SA 4.0, "
                 "Statik CC BY 4.0 (DELFI e.V. via gtfs.de).", "",
                 "| Region | Modus | Linien mit Echtzeit | Fahrten | "
                 "≥ Schwelle | Ausfälle | Alerts |",
                 "|---|---|---|---|---|---|---|"]
        for reg, modes in result["regions"].items():
            for mode, c in sorted(modes.items()):
                lines.append(
                    f"| {reg} | {mode} | {c['lines']} | {c['trips']} | "
                    f"{c['over']} | {c['cancelled']} | "
                    f"{alert_stats.get(reg, 0) if mode == sorted(modes)[0] else ''} |")
        lines += ["", "Alerts gesamt je Region: " +
                  ", ".join(f"{k} {v}" for k, v in
                            sorted(alert_stats.items()))]
        with open(args.out, "w") as f:
            f.write("\n".join(lines) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

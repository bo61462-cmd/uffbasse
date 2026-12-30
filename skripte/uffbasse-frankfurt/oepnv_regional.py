#!/usr/bin/env python3
"""Regionale OePNV-Stoerungen fuer die OePNV-Unterticker + Stadtverkehr.Ticker.

Quelle ohne Key: Transitous/MOTIS (api.transitous.org, offene Echtzeitdaten,
u. a. DELFI/RMV/VBB/HVV/MVV/VRS/VVS/GVH/VRR). Abgefragt werden Knoten je
Region; Modi REGIONAL_RAIL/SUBURBAN/SUBWAY/TRAM/BUS. Treffer: Verspaetung
>=15 Min. (Bus >=20) oder Ausfall (cancelled). Dedup Region+Linie+Ziel+
Betriebstag im State; Kandidat nur neu; bereits gepostete Kennung wird unterdrückt
und in suppressed[] ausgewiesen (Klaus/Idea 15.12.2026, genau einmal je Ticker). Begruendung nur aus API-Alerts, nie erfinden.
Wien: Transitous liefert dort (Stand 14.12.2026) keine Echtzeit -> ehrlich
0 Treffer, Wiener Linien/OeBB bleiben Web-/RSS-Pruefung im Job.
Ausgabe JSON: regions{<name>:{stations_ok,found,candidates[]}}, errors[].
Sortierung/Labels (Klaus 14.12.2026 22:54 CET): candidates nach Kategorie
Regionalzug -> S-Bahn -> U-Bahn -> Strassenbahn -> Bus, je Kategorie Ausfaelle
vor Verspaetungen, dann Verspaetung absteigend/Planzeit. Jeder Kandidat hat
kategorie/kategorie_rang/kategorie_emoji und eine fertige zeile, z. B.
"🚆 Regionalzug MEX16 ...", "🚌 Bus 42 ...". Mode nur aus API, nie raten.
"""
import argparse, html, json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_operator import enrich as _operator_enrich
from coverage_note import coverage_note

BERLIN = ZoneInfo("Europe/Berlin")
BASE = "https://api.transitous.org/api"
UA = {"User-Agent": "Uffbasse-OePNVTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
MODES = "REGIONAL_RAIL,SUBURBAN,SUBWAY,TRAM,BUS"
# Region -> Knoten (Hauptbahnhof + zentrale U-Bahn/Tram/Bus-Knoten, Klaus 14.12.2026 22:26: Bus+U-Bahn inkludiert)
REGIONS = {
    "ÖPNV.Rhein-Main": ["Frankfurt (Main) Hbf", "Wiesbaden Hbf", "Mainz Hbf",
                        "Darmstadt Hbf", "Hanau Hbf", "Offenbach (Main) Hbf",
                        "Frankfurt Hauptwache", "Frankfurt Konstablerwache",
                        "Wiesbaden Luisenplatz", "Mainz Hauptbahnhof West"],
    "ÖPNV.Berlin": ["Berlin Hbf", "Berlin Ostkreuz", "Berlin Südkreuz",
                    "Berlin Alexanderplatz", "Berlin Zoologischer Garten",
                    "Berlin Potsdamer Platz", "Berlin Warschauer Straße"],
    "ÖPNV.Ruhrgebiet": ["Essen Hbf", "Dortmund Hbf", "Duisburg Hbf", "Bochum Hbf",
                        "Essen Rathaus", "Dortmund Stadtgarten"],
    "ÖPNV.Hamburg": ["Hamburg Hbf", "Hamburg-Altona", "Hamburg Harburg",
                     "Hamburg Jungfernstieg", "Hamburg Berliner Tor"],
    "ÖPNV.München": ["München Hbf", "München Ost", "München-Pasing",
                     "München Marienplatz", "München Odeonsplatz"],
    "ÖPNV.Köln-Bonn": ["Köln Hbf", "Bonn Hbf", "Köln Messe/Deutz",
                       "Köln Neumarkt", "Bonn Hauptbahnhof"],
    "ÖPNV.Stuttgart": ["Stuttgart Hbf", "Stuttgart-Bad Cannstatt",
                       "Stuttgart Schlossplatz", "Stuttgart Charlottenplatz"],
    "ÖPNV.Hannover": ["Hannover Hbf", "Hannover-Linden/Fischerhof",
                      "Hannover Kröpcke", "Hannover Aegidientorplatz"],
    "ÖPNV.Wien": ["Wien Hbf", "Wien Meidling", "Wien Floridsdorf"],
    # Rhein-Neckar (Klaus 15.12.2026: Stadtverkehr.Ticker war zu allgemein,
    # Dresden+Duesseldorf gemischt verwirrt -> umgewidmet auf Region ohne Ticker)
    "ÖPNV.Rhein-Neckar": ["Mannheim Hbf", "Heidelberg Hbf", "Ludwigshafen (Rhein) Hbf",
                          "Mannheim Paradeplatz", "Heidelberg Bismarckplatz",
                          "Ludwigshafen Berliner Platz"],
    # Klaus 15.12.2026: Platzhalter 222/2222 selbst benennen -> fehlende
    # Grossstadt-OePNV-Ticker (Kanaele //
    # //)
    "ÖPNV.Düsseldorf": ["Düsseldorf Hbf", "Düsseldorf-Bilk",
                        "Düsseldorf Heinrich-Heine-Allee", "Düsseldorf Wehrhahn"],
    "ÖPNV.Nürnberg": ["Nürnberg Hbf", "Fürth (Bayern) Hbf", "Erlangen",
                      "Nürnberg Plärrer", "Nürnberg Lorenzkirche"],
    "ÖPNV.Leipzig": ["Leipzig Hbf", "Leipzig Wilhelm-Leuschner-Platz",
                     "Leipzig Markt", "Leipzig-Connewitz"],
    "ÖPNV.Dresden": ["Dresden Hbf", "Dresden-Neustadt",
                     "Dresden Pirnaischer Platz", "Dresden Postplatz"],
    "ÖPNV.Bremen": ["Bremen Hbf", "Bremen Hauptbahnhof",
                    "Bremen Domsheide", "Bremerhaven Hbf"],
    # Klaus 15.12.2026 12:40: Doppler-Korrektur - neue Blitzer.Chemnitz/
    # Rostock/Muenster-Kanaele doppelten Bestand, umgewidmet auf fehlende
    # OePNV-Grossstaedte; dazu OePNV.Karlsruhe aus weiterem Platzhalter.
    "ÖPNV.Karlsruhe": ["Karlsruhe Hbf", "Karlsruhe Marktplatz",
                       "Karlsruhe Europaplatz"],
    "ÖPNV.Aachen": ["Aachen Hbf", "Aachen Bushof", "Aachen Elisenbrunnen"],
    "ÖPNV.Bielefeld": ["Bielefeld Hbf", "Bielefeld Jahnplatz",
                       "Bielefeld Rathaus"],
    "ÖPNV.Kassel": ["Kassel Hbf", "Kassel-Wilhelmshöhe",
                    "Kassel Königsplatz"],
    # Klaus 15.12.2026 13:58: restliche Platzhalter -> fehlende OePNV-Staedte
    "ÖPNV.Augsburg": ["Augsburg Hbf", "Augsburg Königsplatz", "Augsburg Moritzplatz"],
    "ÖPNV.Braunschweig": ["Braunschweig Hbf", "Braunschweig Rathaus", "Braunschweig Schloss"],
    "ÖPNV.Chemnitz": ["Chemnitz Hbf", "Chemnitz Zentralhaltestelle", "Chemnitz Roter Turm"],
    "ÖPNV.Kiel": ["Kiel Hbf", "Kiel Hauptbahnhof", "Kiel Andreas-Gayk-Straße"],
    "ÖPNV.Halle": ["Halle (Saale) Hbf", "Halle Marktplatz", "Halle Franckeplatz"],
    "ÖPNV.Magdeburg": ["Magdeburg Hbf", "Magdeburg Alter Markt", "Magdeburg Hasselbachplatz"],
    "ÖPNV.Freiburg": ["Freiburg (Breisgau) Hbf", "Freiburg Bertoldsbrunnen", "Freiburg Stadttheater"],
    "ÖPNV.Saarbrücken": ["Saarbrücken Hbf", "Saarbrücken Hauptbahnhof", "Saarbrücken Rathaus"],
    # Klaus 16.12.2026 / Fix 19.12.2026: 28. Regionalticker
    "ÖPNV.Münster": ["Münster (Westf) Hbf", "Münster Hauptbahnhof",
                     "Münster Ludgeriplatz"],
    # Klaus 28.12.2026 21:20 CET: Verbund-Zuordnung recherchiert.
    # Aschaffenburg/Miltenberg = VAB (RMV nur Uebergangstarif),
    # Goettingen/Northeim/Holzminden = VSN, Trier-Region = VRT,
    # Wuerzburg/Schweinfurt/Mainfranken = NVM (VVM seit 1.1.2025 abgeloest).
    "ÖPNV.VAB": ["Aschaffenburg Hbf", "Miltenberg", "Alzenau (Unterfranken)",
                 "Kahl (Main)", "Obernburg-Elsenfeld"],
    "ÖPNV.VSN": ["Göttingen", "Northeim (Han)", "Holzminden",
                 "Hann Münden", "Einbeck-Salzderhelden"],
    "ÖPNV.VRT": ["Trier Hbf", "Wittlich Hbf", "Bitburg-Erdorf",
                 "Gerolstein", "Bernkastel-Kues"],
    "ÖPNV.NVM": ["Würzburg Hbf", "Schweinfurt Hbf", "Kitzingen",
                 "Karlstadt (Main)", "Bad Kissingen"],
    # Klaus 28.12.2026 21:31 CET: Sammelbecken -> VMT/VVW
    "ÖPNV.VMT": ["Erfurt Hbf", "Weimar", "Jena Paradies",
                 "Gotha", "Erfurt Anger"],
    "ÖPNV.VVW": ["Rostock Hbf", "Warnemünde", "Rostock Kröpeliner Tor",
                 "Bad Doberan", "Güstrow"],
}
STADT_MODES = {"SUBWAY", "TRAM", "BUS"}
# Klaus 14.12.2026 22:54 CET: Kategorie sichtbar machen + danach sortieren.
KATEGORIEN = {
    "REGIONAL_RAIL": (10, "Regionalzug", "🚆"),
    "RAIL": (10, "Regionalzug", "🚆"),
    "SUBURBAN": (20, "S-Bahn", "🚈"),
    "SUBWAY": (30, "U-Bahn", "🚇"),
    "TRAM": (40, "Straßenbahn", "🚊"),
    "BUS": (50, "Bus", "🚌"),
    "COACH": (55, "Fernbus", "🚌"),
    "FERRY": (60, "Fähre", "⛴️"),
}
SORTIERUNG = ("Kategorie Regionalzug -> S-Bahn -> U-Bahn -> Straßenbahn -> "
              "Stadtbus -> Regionalbus -> Bus (nicht unterscheidbar); "
              "je Kategorie Ausfälle vor Verspätungen, dann Verspätung absteigend, dann Planzeit")

def kategorie(mode, rec=None):
    # Stadt-/Regionalbus nur bei ausdruecklicher Quellenangabe (Klaus 22:55),
    # sonst ehrlich "Bus" - Liniennummer/Agency allein beweist nichts.
    if mode == "BUS" and rec:
        txt = " ".join(str(rec.get(k) or "") for k in
                       ("agency", "route_long_name", "line")).lower()
        if "stadtbus" in txt: return (50, "Stadtbus", "🚌")
        if "regionalbus" in txt or "regiobus" in txt: return (52, "Regionalbus", "🚌")
        return (54, "Bus", "🚌")
    return KATEGORIEN.get(mode or "", (90, "ÖPNV", "🚇"))

def clean_text(text, limit=600):
    """HTML/Entities aus Alert-Texten entfernen, keine Satzabbrueche
    (Klaus 15.12.2026 22:40 CET)."""
    t = html.unescape(text or "")
    t = re.sub(r"(?i)<br\s*/?>", "; ", t)
    t = re.sub(r"(?i)</(li|p|div|ul|ol|tr)>", "; ", t)
    t = re.sub(r"><", "> <", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*;\s*(;\s*)+", "; ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t).strip(" ;")
    if len(t) > limit:
        cut = t[:limit]
        m = list(re.finditer(r"[.!?]\s", cut))
        t = (cut[:m[-1].start() + 1] + " …" if m and m[-1].start() > 300
             else cut.rsplit(" ", 1)[0].rstrip(" ,;:") + " …")
    return t

def zeile(rec):
    rang, label, emoji = kategorie(rec.get("mode"), rec)
    rec["kategorie_rang"], rec["kategorie"], rec["kategorie_emoji"] = rang, label, emoji
    plan = f", plan {rec['planned']}" if rec.get("planned") else ""
    txt = f"{emoji} {label} {rec.get('line') or 'Linie'}"
    if rec.get("stop_cancelled") and not rec.get("trip_cancelled"):
        # MOTIS: cancelled = Halt entfaellt ODER Fahrt faellt aus;
        # tripCancelled = ganze Fahrt. Nie verwechseln (Klaus 15.12.2026:
        # RE14a 17675 wurde faelschlich als Komplettausfall gepostet).
        route = " → ".join(x for x in (rec.get("from"), rec.get("to")) if x)
        if route: txt += f" {route}"
        if rec.get("planned") and rec.get("station"):
            txt += f", plan {rec['planned']} ab {rec['station']}"
        txt += f": Halt {rec.get('station')} entfällt"
    elif rec.get("cancelled"):
        # Ausfall (Klaus 15.12.2026 22:59 CET): Linienweg + Planabfahrt
        # ab Startbahnhof, sonst ist nicht erkennbar, welche Fahrt
        # ausfaellt. planned/station zeigen bei trip_cancelled auf den
        # Start (aus /v6/trip), Fallback ehrlich der Knoten-Halt.
        route = " → ".join(x for x in (rec.get("from"), rec.get("to")) if x)
        if not route and rec.get("to"):
            route = f"→ {rec['to']}"
        if route: txt += f" {route}"
        if rec.get("planned") and rec.get("station"):
            txt += f", plan {rec['planned']} ab {rec['station']}"
        txt += ": fällt aus"
    else:
        # Verspaetung (Klaus 15.12.2026 22:25/22:26 CET): Linienweg
        # von -> nach (Liniennummern kommen im Verbund mehrfach vor) +
        # Haltestelle mit Planabfahrt, an der die Verspaetung gilt.
        route = " → ".join(x for x in (rec.get("from"), rec.get("to")) if x)
        if not route and rec.get("to"):
            route = f"→ {rec['to']}"
        if route: txt += f" {route}"
        if rec.get("planned") and rec.get("station"):
            txt += f", plan {rec['planned']} ab {rec['station']}"
        elif rec.get("station"):
            txt += f", ab {rec['station']}"
        txt += f": +{rec.get('delay_min', 0)} Min."
    _sfx = _operator_enrich(rec)
    if _sfx: txt += f" {_sfx}"
    if rec.get("reason"): txt += f" – {rec['reason']}"
    rec["zeile"] = txt
    return txt

_PORTION_CACHE = {}
def portion_artefakt(st):
    """Gekuppelte Zugteile (Fluegelung): MOTIS meldet einen Halt vor dem
    tripFrom des Teilzugs als cancelled, obwohl der Zug dort planmaessig
    haelt (RE14a 17675 Stuttgart, tripFrom Eutingen, 15.12.2026).
    Reihenfolge der Halte aus /trip pruefen; Halt vor tripFrom = Artefakt.
    Nur Schienenverkehr (Fluegelung), mit Cache gegen Laufzeit."""
    if st.get("mode") not in ("REGIONAL_RAIL", "SUBURBAN", "RAIL"):
        return False
    cache_key = (st.get("tripId"), (st.get("place") or {}).get("name"))
    if cache_key in _PORTION_CACHE:
        return _PORTION_CACHE[cache_key]
    result = _portion_artefakt_uncached(st)
    _PORTION_CACHE[cache_key] = result
    return result

def _portion_artefakt_uncached(st):
    try:
        trip = get("/v6/trip", {"tripId": st.get("tripId")})
        leg = (trip.get("legs") or [{}])[0]
        stops = [leg.get("from") or {}] + list(leg.get("intermediateStops") or []) + [leg.get("to") or {}]
        names = [s.get("name") for s in stops]
        station = (st.get("place") or {}).get("name")
        origin = (st.get("tripFrom") or {}).get("name")
        if station in names and origin in names:
            return names.index(station) < names.index(origin)
    except Exception:
        pass
    return False

_TRIP_ORIGIN_CACHE = {}
def trip_origin(st):
    """Planabfahrt ab Startbahnhof einer ausgefallenen Fahrt aus
    /v6/trip (leg.from.scheduledDeparture / scheduledStartTime).
    (name, 'HH:MM') oder (None, None), nie erfinden. Cache je tripId,
    dieselbe Fahrt wird an mehreren Knoten gesehen."""
    tid = st.get("tripId")
    if not tid:
        return None, None
    if tid in _TRIP_ORIGIN_CACHE:
        return _TRIP_ORIGIN_CACHE[tid]
    result = (None, None)
    try:
        trip = get("/v6/trip", {"tripId": tid})
        leg = (trip.get("legs") or [{}])[0]
        frm = leg.get("from") or {}
        sched = parse_ts(frm.get("scheduledDeparture")
                         or leg.get("scheduledStartTime"))
        if frm.get("name") and sched:
            result = (frm["name"],
                      sched.astimezone(BERLIN).strftime("%H:%M"))
    except Exception:
        pass
    _TRIP_ORIGIN_CACHE[tid] = result
    return result

def sort_key(rec):
    return (kategorie(rec.get("mode"), rec)[0], not rec.get("cancelled"),
            -rec.get("delay_min", 0), rec.get("planned") or "99:99",
            rec.get("line") or "")

def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)

def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

def alerts_of(obj):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("alerts", "remarks", "notices") and isinstance(v, list):
                for a in v:
                    if isinstance(a, dict):
                        txt = a.get("headerText") or a.get("descriptionText") or a.get("text") or a.get("summary")
                        if txt: out.append(str(txt).strip())
                    elif isinstance(a, str):
                        out.append(a.strip())
            else:
                out += alerts_of(v)
    elif isinstance(obj, list):
        for v in obj: out += alerts_of(v)
    return [a for a in dict.fromkeys(out) if a]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.environ.get("OEPNV_STATE", os.path.expanduser(
        "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/oepnv-regional-state.json")))
    ap.add_argument("--threshold", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true", help="State nicht schreiben")
    ap.add_argument("--regions", default=None,
                    help="Komma-Liste von Regionen (Teilstring), Default alle")
    ap.add_argument("--deadline", type=int, default=150,
                    help="Gesamtbudget Sekunden; danach Teil-Ergebnis statt Haenger")
    ap.add_argument("--batch", type=int, default=40,
                    help="rotierende Nicht-Knoten-Stationen je Lauf")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()
    state = {}
    if os.path.exists(args.state):
        try: state = json.load(open(args.state))
        except Exception as e:
            # Fail closed: Kennungsstand nicht lesbar -> nichts posten.
            print(json.dumps({"checked_at": datetime.now(timezone.utc).isoformat(),
                              "fatal": f"Kennungsstand nicht lesbar, Meldungen zurückgehalten: {e}",
                              "errors": [str(e)], "regions": {}}, ensure_ascii=False, indent=1))
            return
    cache = state.setdefault("station_ids", {})
    seen = state.setdefault("seen", {})
    errors, regions = [], {}
    seen_trip_ids = {(v.get("region"), v.get("trip_id"))
                     for v in seen.values() if v.get("trip_id")}
    region_items = [(r, st) for r, st in REGIONS.items()
                    if not args.regions or any(x.strip().lower() in r.lower()
                                               for x in args.regions.split(","))]
    # 30.12.2026 10:51 CET: 145 Stationen seriell (0,3 s Pause je Station)
    # + serielle /trip-Zusatzrequests (portion_artefakt/trip_origin) liefen
    # in den 600-s-Timeout des Post-Runs -> 0 Kandidaten aus dieser Quelle.
    # Transitous schafft ~3 Requests/s (Bahn-Fix 30.12.). Darum wie dort:
    # Knoten/grosse Stationen (erste Station je Region + Wiesbaden/Mainz
    # fuer den RMV/RNN-Spiegel) jeden Lauf, Rest gedeckelt in Rotation
    # (40 je Lauf, 15-Min-Slot als deterministischer Index, weil der
    # Post-Run den Helper im Dry-Run startet und State nicht schreibt;
    # voller Rest-Zyklus = 3 Laeufe), Fetch+Verarbeitung parallel,
    # harte Deadline mit Teil-Ergebnis + ehrlicher Lueckenliste.
    _t0 = time.time()
    all_jobs = [(r, n) for r, sts in region_items for n in sts]
    if args.regions:
        selected, rotation_skipped = all_jobs, []
        priority_n = len(all_jobs)
        rest_n = 0
    else:
        priority = [(r, sts[0]) for r, sts in region_items if sts]
        for extra in ("Wiesbaden Hbf", "Mainz Hbf"):
            job = ("ÖPNV.Rhein-Main", extra)
            if job in all_jobs and job not in priority:
                priority.append(job)
        priority_set = set(priority)
        rest = []
        for idx in range(1, max((len(sts) for _, sts in region_items), default=0)):
            for r, sts in region_items:
                if idx < len(sts) and (r, sts[idx]) not in priority_set:
                    rest.append((r, sts[idx]))
        batch_n = min(args.batch, len(rest))
        rot = (int(time.time() // 900) * batch_n) % len(rest) if rest and batch_n else 0
        chunk = (rest[rot:rot + batch_n]
                 + rest[:max(0, rot + batch_n - len(rest))]) if batch_n else []
        selected = priority + chunk
        priority_n = len(priority)
        rest_n = len(rest)
        chunk_set = set(chunk)
        rotation_skipped = [j for j in rest if j not in chunk_set]
    selected_by_region = {r: [n for rr, n in selected if rr == r]
                          for r, _ in region_items}
    skipped_by_region = {r: [n for rr, n in rotation_skipped if rr == r]
                         for r, _ in region_items}

    def worker(job):
        region, name = job
        found = {}
        try:
            sid = cache.get(name)
            if not sid:
                res = get("/v1/geocode", {"text": name, "type": "STOP"})
                cand = [r for r in res if set(r.get("modes") or []) &
                        {"REGIONAL_RAIL", "SUBURBAN", "SUBWAY", "TRAM", "BUS"}]
                if not cand: raise ValueError("kein OePNV-Treffer")
                sid = cache[name] = cand[0]["id"]
            data = get("/v6/stoptimes", {"stopId": sid, "n": 100, "mode": MODES,
                                         "withAlerts": "true"})
        except Exception as e:
            return region, name, None, str(e)
        for st in data.get("stopTimes", []):
            mode = st.get("mode")
            trip_cancelled = bool(st.get("tripCancelled"))
            stop_cancelled = bool(st.get("cancelled")) and not trip_cancelled
            cancelled = trip_cancelled or stop_cancelled
            if stop_cancelled and portion_artefakt(st):
                continue
            if not st.get("realTime") and not cancelled:
                continue
            p = st.get("place") or {}
            delays = []
            for real, plan in (("departure", "scheduledDeparture"),
                               ("arrival", "scheduledArrival")):
                a, b = parse_ts(p.get(real)), parse_ts(p.get(plan))
                if a and b: delays.append((a - b).total_seconds() / 60)
            delay = round(max(delays)) if delays else 0
            thr = 20 if mode == "BUS" else args.threshold
            if not cancelled and delay < thr:
                continue
            if delay > 720:  # Vortags-Artefakte (+1300/+1400 Min.) nie posten
                continue
            # Datenartefakte (Kiel X60 +633/+186, 15.12.2026): Stadtverkehr
            # mit >180 Min. Verspaetung oder Planzeit >90 Min. vorbei ist
            # keine echte Meldung mehr; Schiene grosszuegiger (Fernwirkung).
            sched0 = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            alter_min = ((datetime.now(timezone.utc) - sched0).total_seconds() / 60
                         if sched0 else 0)
            if mode in ("BUS", "TRAM", "SUBWAY") and (delay > 180 or alter_min > 90):
                continue
            if mode in ("REGIONAL_RAIL", "SUBURBAN", "RAIL") and delay > 360:
                continue
            line = st.get("displayName") or st.get("tripShortName") or "Linie"
            sched = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            tid = str(st.get("tripId") or "")
            date = (f"{tid[:4]}-{tid[4:6]}-{tid[6:8]}" if tid[:8].isdigit()
                    else sched.astimezone(BERLIN).date().isoformat() if sched else "?")
            to = (st.get("tripTo") or {}).get("name") or st.get("headsign")
            # Zugnummer in Klammern = eindeutige Fahrt, an mehreren Knoten
            # derselbe Zug -> ohne Planzeit deduppen; sonst Planzeit dazu
            uniq = "" if "(" in line else (sched.astimezone(BERLIN).strftime("%H:%M") if sched else "")
            key = f"{region}|{line}|{to}|{date}|{uniq}"
            # Ausfall: Planabfahrt ab Startbahnhof statt Knoten-Zeit
            station_name, planned_hm = p.get("name") or name, \
                sched.astimezone(BERLIN).strftime("%H:%M") if sched else None
            if trip_cancelled and key not in seen \
                    and (region, tid) not in seen_trip_ids \
                    and not any(v.get("trip_id") == tid
                                for v in found.values()):
                o_name, o_hm = trip_origin(st)
                if o_name and o_hm:
                    station_name, planned_hm = o_name, o_hm
            rec = {"key": key, "region": region, "line": line, "mode": mode,
                   "trip_id": tid or None,
                   "date": date, "delay_min": delay, "cancelled": cancelled,
                   "trip_cancelled": trip_cancelled,
                   "stop_cancelled": stop_cancelled,
                   "station": station_name,
                   "from": (st.get("tripFrom") or {}).get("name"), "to": to,
                   "planned": planned_hm,
                   # Klaus 27.12.2026: tatsaechliche Abfahrt fuer
                   # 30-Min.-Cutoff verlassener Regionen.
                   "actual_departure_iso": (
                       parse_ts(p.get("departure")).isoformat()
                       if parse_ts(p.get("departure")) else None),
                   "planned_departure_iso": (
                       parse_ts(p.get("scheduledDeparture")).isoformat()
                       if parse_ts(p.get("scheduledDeparture")) else None),
                   "agency": st.get("agencyName"),
                   "route_long_name": st.get("routeLongName") or None,
                   "reason": clean_text("; ".join(alerts_of(st))) or None,
                   "source": "Transitous/MOTIS (offene Echtzeitdaten der Verkehrsverbünde)"}
            zeile(rec)
            # Dieselbe Fahrt an mehreren Knoten = eine Meldung
            # (sonst S4 dreimal / falsches "x3 Fahrten").
            same_trip = next((k for k, v in found.items()
                              if tid and v.get("trip_id") == tid
                              and v.get("cancelled") == cancelled), None)
            if same_trip:
                # Ausfall: frueheste Haltestelle (Start) behalten.
                if cancelled and (rec.get("planned") or "99:99") < (found[same_trip].get("planned") or "99:99"):
                    found[same_trip] = rec
                elif delay > found[same_trip]["delay_min"]:
                    found[same_trip] = rec
            elif key not in found or delay > found[key]["delay_min"]:
                found[key] = rec
        return region, name, found, None

    agg = {r: {"ok": 0, "found": {}, "missing": []} for r, _ in region_items}
    results, unfinished = [], []
    ex = ThreadPoolExecutor(max_workers=max(1, args.workers))
    futs = {ex.submit(worker, job): job for job in selected}
    try:
        for fut in as_completed(futs, timeout=args.deadline):
            results.append(fut.result())
    except FuturesTimeout:
        unfinished = [job for fut, job in futs.items() if not fut.done()]
    ex.shutdown(wait=False, cancel_futures=True)
    for region, name in unfinished:
        errors.append(f"{region}/{name}: Deadline {args.deadline}s, nicht abgefragt")
        agg[region]["missing"].append(name)
    for region, name, found_w, err in results:
        if err:
            errors.append(f"{region}/{name}: {err}")
            agg[region]["missing"].append(name)
            continue
        agg[region]["ok"] += 1
        found = agg[region]["found"]
        for key, rec in found_w.items():
            tid = rec.get("trip_id") or ""
            same_trip = next((k for k, v in found.items()
                              if tid and v.get("trip_id") == tid
                              and v.get("cancelled") == rec.get("cancelled")), None)
            if same_trip:
                if rec.get("cancelled") and (rec.get("planned") or "99:99") < (found[same_trip].get("planned") or "99:99"):
                    found[same_trip] = rec
                elif rec.get("delay_min", 0) > found[same_trip]["delay_min"]:
                    found[same_trip] = rec
            elif key not in found or rec.get("delay_min", 0) > found[key]["delay_min"]:
                found[key] = rec
    coverage = {"stations_total": len(all_jobs),
                "priority_stations": priority_n,
                "rotation_batch": len(selected) - priority_n,
                "stations_selected": len(selected),
                "stations_ok": sum(a["ok"] for a in agg.values()),
                "stations_missing": [f"{r}/{n}" for r, _ in region_items
                                     for n in agg[r]["missing"]],
                "stations_rotation_skipped": [f"{r}/{n}" for r, n in rotation_skipped],
                "rotation_cycle_runs": (-(-rest_n // max(1, len(selected) - priority_n))
                                        if rest_n else 1),
                "deadline_s": args.deadline,
                "runtime_s": round(time.time() - _t0, 1),
                "unfinished": len(unfinished)}
    for region, stations in region_items:
        ok = agg[region]["ok"]
        found = agg[region]["found"]
        missing_stations = agg[region]["missing"]
        now = datetime.now(timezone.utc).isoformat()
        candidates, suppressed = [], []
        for key, rec in sorted(found.items(), key=lambda kv: sort_key(kv[1])):
            prev = seen.get(key)
            if prev is None and rec.get("trip_id") and \
                    (region, rec["trip_id"]) in seen_trip_ids:
                prev = next((v for v in seen.values()
                             if v.get("region") == region
                             and v.get("trip_id") == rec["trip_id"]), {})
            # Klaus 25.12.2026 01:30 CET ("bitte dein script korrigieren"):
            # S3 Bruchsal->Ludwigshafen war mit +26 Min. gepostet, die
            # Verschlechterung auf +31 Min. wurde als "bereits gepostet"
            # unterdrueckt. Erneut melden bei neuem Ausfall, +15 Min.
            # Verschlechterung oder Ueberschreiten der 30-/60-Min.-Schwelle.
            worsened = bool(prev) and (
                (rec.get("cancelled") and not prev.get("cancelled"))
                or rec.get("delay_min", 0) >= prev.get("delay_min", 0) + 15
                or any(prev.get("delay_min", 0) < s <= rec.get("delay_min", 0)
                       for s in (30, 60)))
            if prev is not None and not worsened:
                suppressed.append({**rec, "suppressed_reason": "Kennung bereits gepostet"})
            else:
                if worsened:
                    rec = {**rec, "update_of_delay_min": prev.get("delay_min")}
                candidates.append(rec)
                if not args.dry_run:
                    seen[key] = {**rec, "last_seen": now, "posted_key": key}
                    if rec.get("trip_id"):
                        seen_trip_ids.add((region, rec["trip_id"]))
        regions[region] = {"stations_ok": ok,
                           "stations_total": len(selected_by_region[region]),
                           "stations_total_all": len(stations),
                           "stations_selected": selected_by_region[region],
                           "stations_rotation_skipped": skipped_by_region[region],
                           "stations_missing": missing_stations,
                           "coverage_note": coverage_note(ok, len(selected_by_region[region]), missing_stations),
                           "found_total": len(found), "candidates": candidates,
                           "suppressed": suppressed}
    cutoff = datetime.now(BERLIN).date().toordinal() - 2
    for k in list(seen):
        try:
            if datetime.fromisoformat(seen[k]["date"]).date().toordinal() < cutoff:
                del seen[k]
        except Exception: pass
    now = datetime.now(timezone.utc).isoformat()
    state["last_check"] = now
    if not args.dry_run:
        os.makedirs(os.path.dirname(args.state), exist_ok=True)
        state["station_ids"] = dict(cache)
        json.dump(state, open(args.state, "w"), ensure_ascii=False, indent=1)
    coverage["runtime_s"] = round(time.time() - _t0, 1)
    print(json.dumps({"checked_at": now, "threshold_min": args.threshold,
                      "sortierung": SORTIERUNG, "coverage": coverage,
                      "errors": errors, "regions": regions},
                     ensure_ascii=False, indent=1), flush=True)
    if unfinished:
        # Haengende Worker-Threads duerfen den Lauf nicht ueber die
        # Deadline hinaus festhalten; Teil-Ergebnis ist ausgegeben.
        os._exit(0)

if __name__ == "__main__":
    main()

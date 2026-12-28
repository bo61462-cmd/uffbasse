#!/usr/bin/env python3
"""OePNV-Kandidaten aus gtfs.de-Realtime (Klaus 15.12.2026 21:36 CET,
produktiv). Feed realtime-free.pb (TripUpdates + ServiceAlerts, minuetlich,
CC BY-SA 4.0, DELFI-Daten via gtfs.de), Statik nv_free (CC BY 4.0,
DELFI e.V.). Schwellen Verspaetung >=15 Min., Bus >=20; Ausfall =
schedule_relationship CANCELED oder alle >=3 Halte SKIPPED (ehrlich als
"alle Halte entfallen" formuliert). ServiceAlerts nur echte Stoerungen
(Effect/KKeywords), keine Fahrzeug-Attribute (Niederflur, WLAN, Aufzug,
Fahrplanwechsel). Region aus Agency-Keyword (Naeherung wie Messung),
Unternehmensname in Zeile, Dedup-State oepnv-gtfsde-state.json, Ausgabe
JSON wie oepnv_regional.py (regions/candidates/suppressed).
Luecken ehrlich: Kassel keine RT-Treffer (Transitous bleibt), Leipzig
nur Bus. Attribution: DELFI e.V. via gtfs.de, CC BY-SA 4.0.

Zeilenformat Verspaetung (Klaus 15.12.2026 22:25/22:26 CET): Linienweg
von -> nach + Haltestelle mit Planabfahrt, weil Liniennummern im Verbund
mehrfach vorkommen. Der RT-Feed liefert je Halt nur stop_id/Sequenz/
Verspaetung (keine Planzeit, kein Ziel); Linienweg (erster/letzter Halt)
und Planabfahrt am Halt mit der groessten Verspaetung kommen aus der
Statik (stop_times.txt/stops.txt, ZIP lokal gecacht, woechentlich
erneuert). Fehlt die Statik-Zuordnung, ehrlich nur Linie + Verspaetung.
Ausfall-Zeilen (Klaus 15.12.2026 22:59 CET) wie Verspaetungen mit
Linienweg + Unternehmen + Planabfahrt ab Startbahnhof (erster Halt,
Statik stop_times), sonst ist nicht erkennbar, welche Fahrten ausfallen
("U2 x2 Fahrten" ohne Zeiten). Ohne Statik-Treffer ehrlich ohne Zeit.
"""
import argparse, hashlib, csv, html, io, json, os, re, subprocess, sys, time
import urllib.request, zipfile
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_operator import enrich as _operator_enrich
from gtfsde_abdeckung import (fields, signed, load_static, region_of,
                              ROUTE_TYPE_MODE, UA, RT_URL, STATIC_URL)

STATIC_ZIP = os.environ.get("GTFSDE_STATIC_ZIP", os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse/gtfsde-nv-free.zip"))

BERLIN = ZoneInfo("Europe/Berlin")
SOURCE = "DELFI e.V. via gtfs.de (CC BY-SA 4.0)"
# Modus -> (Rang, Label, Emoji) wie oepnv_regional.py
KAT = {"Regionalzug": (10, "Regionalzug", "🚆"),
       "S-Bahn": (20, "S-Bahn", "🚈"),
       "U-Bahn": (30, "U-Bahn", "🚇"),
       "Tram": (40, "Straßenbahn", "🚊"),
       "Bus": (54, "Bus", "🚌"),
       "Fähre": (60, "Fähre", "⛴️")}
STOERUNG = re.compile(
    r"störung|ausfall|fällt aus|fallen aus|entfällt|entfallen|gesperrt|"
    r"sperrung|umleitung|verspät|behinderung|unterbrochen|eingestellt|"
    r"kürzung|nicht bedient|ersatzverkehr|schienenersatz|beeinträchtig|"
    r"haltestelle .*entfällt|halten .*nicht|verkehrt nicht", re.I)
ATTRIBUT = re.compile(
    r"niederflur|rollstuhl|wlan|klimaanlage|fahrradmitnahme|aufzug|"
    r"fahrplanwechsel|behindertengerecht|komfort check|stadtbahn$|"
    r"echtzeitdaten aufbereitet|teilstrecke nur", re.I)

# Klaus 20.12.2026 02:10 CET: Baustellenmeldungen aus falschen Regionen.
# Ursache live verifiziert: Die kurzen RT-trip_ids/stop_ids des
# realtime-free-Feeds matchen die gecachte Statik (nv_free) praktisch
# nie (Stop-ID-Abgleich 20.12.: 1 von 9632 Fahrten voll deckungsgleich);
# trips_map loeste sie per Zufallskollision auf fremde Agencies auf
# (z. B. Zuffenhausen-Schwabstr. in 10 Regionen). Deshalb:
# - ServiceAlerts nur noch, wenn der Meldungstext selbst die Region
#   nennt (Stadt/Verbund/Unternehmen unten), sonst unterdrueckt.
# - TripUpdates nur noch, wenn RT-stop_ids mit den Statik-stop_times
#   derselben trip_id ueberlappen (enrich), sonst verworfen.
REGION_TEXT = {
    "ÖPNV.Berlin": ["berlin", "bvg", "vbb", "s-bahn berlin"],
    "ÖPNV.Hamburg": ["hamburg", "hvv", "hochbahn"],
    "ÖPNV.München": ["münchen", "muenchen", "mvg", "stadtwerke münchen"],
    "ÖPNV.Köln-Bonn": ["köln", "koeln", "bonn", "kvb", "vrs",
                        "rhein-sieg"],
    "ÖPNV.Stuttgart": ["stuttgart", "stuttgarter", "kraftwerk münster",
                        "zuffenhausen", "schwabstraße",
                        "schwabstrasse", "vvs", "ssb", "vaihingen",
                        "filderstadt", "schorndorf", "waiblingen",
                        "büsnau", "buesnau"],
    "ÖPNV.Hannover": ["hannover", "üstra", "uestra", "regiobus hannover"],
    "ÖPNV.Rhein-Main": ["frankfurt", "wiesbaden", "mainz", "darmstadt",
                         "offenbach", "hanau", "rmv", "traffiq", "eswe",
                         "heag", "mainzer mobilität"],
    "ÖPNV.Rhein-Neckar": ["mannheim", "heidelberg", "ludwigshafen",
                           "rhein-neckar", "rnv", "weinheim", "speyer",
                           "worms", "frankenthal"],
    "ÖPNV.Düsseldorf": ["düsseldorf", "duesseldorf", "rheinbahn",
                         "neuss", "meerbusch"],
    "ÖPNV.Nürnberg": ["nürnberg", "nuernberg", "vgn", "verkehrsag",
                       "fürth", "fuerth", "erlangen"],
    "ÖPNV.Leipzig": ["leipzig", "lvb", "leipziger verkehrsbetriebe"],
    "ÖPNV.Dresden": ["dresden", "dvb", "verkehrsverbund oberelbe",
                      "dresdner verkehrsbetriebe"],
    "ÖPNV.Bremen": ["bremen", "bremerhaven", "bsag", "vbn"],
    "ÖPNV.Karlsruhe": ["karlsruhe", "kvv", "albtal", "verkehrsbetriebe "
                        "karlsruhe", "karlsruher verkehrsverbund"],
    "ÖPNV.Aachen": ["aachen", "aseag", "rurtalbus", "düren", "dueren"],
    "ÖPNV.Bielefeld": ["bielefeld", "mobiel", "ostwestfalen-lippe",
                        "gütersloh", "guetersloh", "herford"],
    "ÖPNV.Kassel": ["kassel", "nvv", "regiotram", "kasseler verkehrs"],
    "ÖPNV.Augsburg": ["augsburg", "augsburger verkehrs"],
    "ÖPNV.Braunschweig": ["braunschweig", "braunschweiger verkehrs",
                           "regionalbus braunschweig", "wolfsburg",
                           "salzgitter"],
    "ÖPNV.Chemnitz": ["chemnitz", "chemnitzer verkehrs", "cvag", "chemnitzer verkehrs",
                       "mittelsachsen"],
    "ÖPNV.Kiel": ["kiel", "nah.sh", "autokraft", "kieler verkehrs"],
    "ÖPNV.Halle": ["halle (saale)", "halle saale", "havag",
                    "hallesche verkehrs"],
    "ÖPNV.Magdeburg": ["magdeburg", "magdeburger verkehrsbetriebe"],
    "ÖPNV.Freiburg": ["freiburg", "freiburger verkehrs", "vag freiburg"],
    "ÖPNV.Saarbrücken": ["saarbrücken", "saarbruecken", "saarbahn",
                          "saarvv"],
    "ÖPNV.Ruhrgebiet": ["bochum", "gelsenkirchen", "dortmund", "essen",
                         "duisburg", "oberhausen", "hagen", "ruhrgebiet",
                         "bogestra", "vestische", "vrr", "dsw21",
                         "ruhrbahn"],
    "ÖPNV.Münster": ["münster", "muenster", "stadtwerke münster"],
    "ÖPNV.VAB": ["aschaffenburg", "miltenberg", "verkehrsgemeinschaft am bayerischen untermain", "stadtwerke aschaffenburg"],
    "ÖPNV.VSN": ["göttingen", "goettingen", "northeim", "holzminden", "verkehrsverbund süd-niedersachsen", "goevb"],
    "ÖPNV.VRT": ["trier", "verkehrsverbund region trier", "stadtwerke trier", "bernkastel", "bitburg-prüm", "vulkaneifel"],
    "ÖPNV.NVM": ["würzburg", "wuerzburg", "schweinfurt", "nahverkehr mainfranken", "verkehrsverbund mainfranken", "würzburger versorgungs"],
    "ÖPNV.VMT": ["erfurt", "weimar", "jena", "gotha", "verkehrsverbund mittelthüringen", "erfurter verkehrsbetriebe"],
    "ÖPNV.VVW": ["rostock", "warnemünde", "warnemuende", "verkehrsverbund warnow", "rostocker straßenbahn"],
}


def text_regions(text):
    """Regionen, die der Meldungstext selbst nennt (Wortgrenzen fuer
    kurze Verbund-Kuerzel, sonst Teilstring)."""
    t = (text or "").lower()
    out = []
    for region, kws in REGION_TEXT.items():
        for kw in kws:
            # Wortgrenzen immer: "essen" steckt in "muessen",
            # "hagen" in Ortsnamen fremder Regionen usw.
            if re.search(r"(?<![a-zäöüß0-9])" + re.escape(kw) +
                         r"(?![a-zäöüß])", t):
                out.append(region)
                break
    # "Kraftwerk Münster" ist ein Stuttgarter Stadtteil (U14), nicht
    # die Stadt Münster: bei Stuttgart-Bezug ohne ausdruecklichen
    # Münster/Westfalen-Bezug keine Doppelzuordnung.
    if "ÖPNV.Münster" in out and "ÖPNV.Stuttgart" in out:
        if not re.search(r"stadtwerke münster|münster hbf|"
                         r"münster \(westf|münsterland", t):
            out.remove("ÖPNV.Münster")
    return out


def mode_label(info):
    mode = ROUTE_TYPE_MODE.get(info["type"], "Bus")
    name = (info.get("name") or "").strip()
    if mode == "Regionalzug" and re.match(r"^S\s?\d", name):
        return "S-Bahn"
    return mode


def rec(key, region, line, mode, delay, cancelled, agency, date,
        zeile=None, reason=None, trip_id=None, ref_stop=None):
    rang, label, emoji = KAT.get(mode, (90, "ÖPNV", "🚇"))
    if zeile is None:
        status = ("fällt aus (alle Halte entfallen)" if cancelled
                  else f"+{delay} Min.")
        zeile = f"{emoji} {label} {line}: {status}"
    _r = {"key": key, "region": region, "line": line, "mode": mode,
            "date": date, "delay_min": delay, "cancelled": cancelled,
            "agency": agency, "reason": reason, "source": SOURCE,
            "trip_id": trip_id, "_ref_stop": ref_stop,
            "from": None, "to": None, "station": None, "planned": None,
            "kategorie_rang": rang, "kategorie": label,
            "kategorie_emoji": emoji, "zeile": zeile}
    _sfx = _operator_enrich(_r)
    if _sfx:
        _r["zeile"] += f" {_sfx}"
    return _r


def build_zeile(r):
    """Zeile mit Linienweg + Planabfahrt (Klaus 22:25 CET), Ausfall wie
    bisher plus Linienweg wo ableitbar."""
    rang, label, emoji = KAT.get(r["mode"], (90, "ÖPNV", "🚇"))
    txt = f"{emoji} {label} {r['line']}"
    route = " → ".join(x for x in (r.get("from"), r.get("to")) if x)
    if route:
        txt += f" {route}"
    if r["cancelled"]:
        if r.get("planned") and r.get("station"):
            txt += f", plan {r['planned']} ab {r['station']}"
        txt += ": fällt aus (alle Halte entfallen)"
    else:
        if r.get("planned") and r.get("station"):
            prep = "an" if r.get("planned_arrival") else "ab"
            txt += f", plan {r['planned']} {prep} {r['station']}"
        elif r.get("station"):
            txt += f", ab {r['station']}"
        txt += f": +{r['delay_min']} Min."
    _sfx = _operator_enrich(r)
    if _sfx: txt += f" {_sfx}"
    r["zeile"] = txt
    return txt


def clean_alert_text(text, limit=1200):
    """HTML aus ServiceAlerts lesbar machen (Klaus 15.12.2026 22:40 CET):
    Tags strippen, Entities dekodieren, Listen als Text, keine
    abgeschnittenen Saetze (Grenze + ehrliches …)."""
    t = html.unescape(text or "")
    t = re.sub(r"(?i)<br\s*/?>", "; ", t)
    t = re.sub(r"(?i)</(li|p|div|ul|ol|tr)>", "; ", t)
    t = re.sub(r"(?i)<li[^>]*>", "", t)
    t = re.sub(r"><", "> <", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*;\s*(;\s*)+", "; ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t).strip(" ;")
    if len(t) > limit:
        cut = t[:limit]
        m = list(re.finditer(r"[.!?]\s", cut))
        if m and m[-1].start() > limit * 0.5:
            t = cut[:m[-1].start() + 1] + " …"
        else:
            t = cut.rsplit(" ", 1)[0].rstrip(" ,;:") + " …"
    return t


def translated(buf):
    for num, val in fields(buf):
        if num == 1 and isinstance(val, bytes):
            for a, b in fields(val):
                if a == 1 and isinstance(b, bytes):
                    return b.decode("utf-8", "replace")
    return ""


def parse(data, routes, trips_map, now):
    found, stats = {}, {"trip_updates": 0, "alerts": 0,
                        "alerts_filtered": 0, "artefakte": 0,
                        "ohne_region": 0}
    for num, ent in fields(data):
        if num != 2:
            continue
        eid, payload, kind = "", None, None
        for fnum, fval in fields(ent):
            if fnum == 1 and isinstance(fval, bytes):
                eid = fval.decode("utf-8", "replace")
            elif fnum == 3:
                payload, kind = fval, "trip"
            elif fnum == 5:
                payload, kind = fval, "alert"
        if kind == "trip":
            stats["trip_updates"] += 1
            td, stops = {}, []
            for tnum, tval in fields(payload):
                if tnum == 1:
                    for dnum, dval in fields(tval):
                        td[dnum] = (dval.decode("utf-8", "replace")
                                    if isinstance(dval, bytes) else dval)
                elif tnum == 2:
                    # StopTimeUpdate: 1=stop_sequence, 2=arrival,
                    # 3=departure (je Feld 1=delay Sekunden),
                    # 4=stop_id, 5=schedule_relationship
                    su = {}
                    for snum, sval in fields(tval):
                        if snum in (2, 3):
                            for enum, ev in fields(sval):
                                if enum == 1:
                                    su["arr" if snum == 2 else "dep"] = \
                                        signed(ev)
                        elif snum == 1:
                            su["seq"] = sval
                        elif snum == 4 and isinstance(sval, bytes):
                            su["stop_id"] = sval.decode("utf-8", "replace")
                        elif snum == 5:
                            su["rel"] = sval
                    if "dep" in su or "arr" in su:
                        su["delay"] = su.get("dep", su.get("arr"))
                    stops.append(su)
            route_id = td.get(5) or trips_map.get(td.get(1) or "")
            info = routes.get(route_id or "")
            if not info:
                continue
            region = region_of(info["agency"])
            if not region:
                stats["ohne_region"] += 1
                continue
            mode = mode_label(info)
            delays = [s["delay"] for s in stops if "delay" in s]
            delay = round(max(delays) / 60) if delays else 0
            cancelled = td.get(4) == 3 or (
                len(stops) >= 3 and all(s.get("rel") == 1 for s in stops))
            thr = 20 if mode == "Bus" else 15
            if not cancelled and delay < thr:
                continue
            if delay > 300:
                stats["artefakte"] += 1
                continue
            date_raw = str(td.get(3) or now.strftime("%Y%m%d"))
            date = f"{date_raw[:4]}-{date_raw[4:6]}-{date_raw[6:8]}"
            status = "ausfall" if cancelled else "verspaetung"
            key = f"{region}|gtfsde|{td.get(1) or eid}|{date}|{status}"
            # Referenz-Halt: groesste Verspaetung (frueheste Sequenz bei
            # Gleichstand); Planabfahrt dort kommt aus der Statik.
            ref = None
            if not cancelled and stops:
                cand = [s for s in stops if "delay" in s and s.get("stop_id")]
                if cand:
                    ref = max(cand, key=lambda s: (s["delay"],
                                                   -s.get("seq", 0)))
            found[key] = rec(key, region, info["name"] or "Linie", mode,
                             0 if cancelled else delay, cancelled,
                             info["agency"], date,
                             trip_id=td.get(1), ref_stop=ref)
            found[key]["_rt_stop_ids"] = [s["stop_id"] for s in stops
                                          if s.get("stop_id")]
        elif kind == "alert":
            stats["alerts"] += 1
            head = desc = ""
            effect, route_ids = None, []
            for anum, aval in fields(payload):
                if anum == 5 and isinstance(aval, bytes):
                    for enum, ev in fields(aval):
                        if enum == 2 and isinstance(ev, bytes):
                            route_ids.append(ev.decode("utf-8", "replace"))
                        elif enum == 4 and isinstance(ev, bytes):
                            for dnum, dv in fields(ev):
                                if dnum == 1 and isinstance(dv, bytes):
                                    rid = trips_map.get(
                                        dv.decode("utf-8", "replace"))
                                    if rid:
                                        route_ids.append(rid)
                elif anum == 7:
                    effect = aval
                elif anum == 10 and isinstance(aval, bytes):
                    head = translated(aval)
                elif anum == 11 and isinstance(aval, bytes):
                    desc = translated(aval)
            text = clean_alert_text(
                f"{head} – {desc}" if head and desc and desc != head
                else head or desc)
            if (not text or ATTRIBUT.search(text)
                    or not (effect in (1, 2, 3, 4, 6)
                            or STOERUNG.search(text))):
                stats["alerts_filtered"] += 1
                continue
            regions = {}
            for rid in route_ids:
                info = routes.get(rid)
                if info:
                    reg = region_of(info["agency"])
                    if reg:
                        regions[reg] = info["agency"]
            # Klaus 20.12.2026: route/trip-Aufloesung ist per
            # ID-Kollision unzuverlaessig; nur Text-Region zaehlt.
            tregs = text_regions(text)
            if not tregs:
                stats["alerts_filtered"] += 1
                stats["alerts_ohne_text_region"] = \
                    stats.get("alerts_ohne_text_region", 0) + 1
                continue
            for region in tregs:
                agency = regions.get(region) or ""
                # Alert-IDs rotieren (Msg342 27.12.2026: cez5/r6n0/
                # qikf + gleicher Suffix/Text = Dublette). Stabiler
                # Schluessel aus normalisiertem Text je Region.
                text_hash = hashlib.sha1(re.sub(
                    r"\s+", " ", text).strip().lower()
                    .encode()).hexdigest()[:16]
                key = f"{region}|gtfsde-alert|text-{text_hash}"
                zeile = f"⚠️ {text}"
                found[key] = rec(key, region, None, "Bus", 0, False,
                                 agency, now.date().isoformat(),
                                 zeile=zeile, reason=text)
                found[key]["kategorie_rang"] = 60
                found[key]["kategorie"] = "Störungsmeldung"
                found[key]["kategorie_emoji"] = "⚠️"
                found[key]["text_hash"] = text_hash
                found[key]["alert_id"] = eid
    return found, stats


def ensure_static_zip(errors):
    """Statik-ZIP lokal cachen (295 MB, woechentlich erneuern)."""
    fresh = (os.path.exists(STATIC_ZIP)
             and time.time() - os.path.getmtime(STATIC_ZIP) < 7 * 86400)
    if fresh:
        return STATIC_ZIP
    try:
        os.makedirs(os.path.dirname(STATIC_ZIP), exist_ok=True)
        req = urllib.request.Request(STATIC_URL, headers=UA)
        with urllib.request.urlopen(req, timeout=300) as r, \
                open(STATIC_ZIP + ".tmp", "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(STATIC_ZIP + ".tmp", STATIC_ZIP)
        return STATIC_ZIP
    except Exception as e:
        errors.append(f"Statik-ZIP-Download: {e}")
        return STATIC_ZIP if os.path.exists(STATIC_ZIP) else None


def stop_time_rows(zip_path, trip_ids):
    """stop_times-Zeilen nur fuer Kandidaten-Fahrten (46 Mio. Zeilen
    gesamt; unzip+grep-Scan ~15 s, Python-Fallback langsamer)."""
    rows = []
    pattern = "^(" + "|".join(re.escape(t) for t in sorted(trip_ids)) + "),"
    try:
        unzip = subprocess.Popen(["unzip", "-p", zip_path, "stop_times.txt"],
                                 stdout=subprocess.PIPE)
        grep = subprocess.run(["grep", "-E", pattern], stdin=unzip.stdout,
                              capture_output=True, text=True, timeout=300)
        unzip.stdout.close()
        unzip.wait(timeout=60)
        if grep.returncode in (0, 1) and grep.stdout:
            return grep.stdout.splitlines()
    except Exception:
        pass
    want = {t.encode() for t in trip_ids}
    with zipfile.ZipFile(zip_path) as zf, zf.open("stop_times.txt") as f:
        next(f)
        for line in f:
            if line.split(b",", 1)[0] in want:
                rows.append(line.decode("utf-8", "replace").strip())
    return rows


def enrich(found, errors):
    """Linienweg + Planabfahrt aus Statik ergaenzen (Klaus 22:25 CET).
    Ohne Treffer bleibt die Zeile ehrlich Linie + Verspaetung."""
    trips = {r["trip_id"]: r for r in found.values() if r.get("trip_id")}
    stats = {"trips": len(trips), "mit_linienweg": 0, "mit_plan": 0,
             "ausfaelle": sum(1 for r in trips.values() if r["cancelled"]),
             "ausfaelle_mit_plan": 0}
    if not trips:
        return stats
    zip_path = ensure_static_zip(errors)
    if not zip_path:
        # Ohne Statik keine Stop-ID-Validierung -> Trip-Kandidaten
        # unverifiziert verwerfen (Klaus 20.12.2026, ID-Kollision).
        for key in [k for k, r in found.items() if r.get("trip_id")]:
            del found[key]
        stats["trips_verworfen_ohne_stop_match"] = len(trips)
        return stats
    try:
        per_trip = {}
        for line in stop_time_rows(zip_path, set(trips)):
            p = line.split(",")
            if len(p) < 5:
                continue
            try:
                seq = int(p[4])
            except ValueError:
                continue
            per_trip.setdefault(p[0], []).append(
                (seq, p[3], p[1], p[2]))  # seq, stop_id, arr, dep
        # Klaus 20.12.2026: Nur Fahrten behalten, deren RT-stop_ids
        # mit den Statik-stop_times derselben trip_id ueberlappen;
        # sonst ist die Regionszuordnung eine ID-Kollision.
        dropped = 0
        for key in list(found):
            r = found[key]
            if not r.get("trip_id"):
                continue
            static_stops = {s[1] for s in per_trip.get(r["trip_id"], [])}
            if not (set(r.get("_rt_stop_ids") or []) & static_stops):
                del found[key]
                trips.pop(r["trip_id"], None)
                dropped += 1
        stats["trips_verworfen_ohne_stop_match"] = dropped
        stats["trips"] = len(trips)
        need_stops = set()
        for tid, stops in per_trip.items():
            stops.sort()
            need_stops.add(stops[0][1])
            need_stops.add(stops[-1][1])
            ref = (trips.get(tid) or {}).get("_ref_stop") or {}
            if ref.get("stop_id"):
                need_stops.add(ref["stop_id"])
        names = {}
        with zipfile.ZipFile(zip_path) as zf, zf.open("stops.txt") as f:
            for row in csv.DictReader(io.TextIOWrapper(
                    f, encoding="utf-8-sig")):
                if row.get("stop_id") in need_stops:
                    names[row["stop_id"]] = row.get("stop_name") or ""
                    if len(names) == len(need_stops):
                        break
        for tid, r in trips.items():
            stops = sorted(per_trip.get(tid) or [])
            if stops:
                r["from"] = names.get(stops[0][1]) or None
                r["to"] = names.get(stops[-1][1]) or None
                if r["from"] and r["to"] and r["from"] != r["to"]:
                    stats["mit_linienweg"] += 1
                else:
                    r["from"] = r["to"] = None
            if r["cancelled"] and stops:
                # Planabfahrt ab Startbahnhof (Klaus 22:59 CET): erster
                # Halt der Statik, Abfahrt (Ersatz Ankunft).
                first = stops[0]
                r["station"] = names.get(first[1]) or r.get("from")
                t = first[3] or first[2]
                if r["station"] and t and len(t) >= 5:
                    hh, mm = int(t[:2]) % 24, t[3:5]
                    r["planned"] = f"{hh:02d}:{mm}"
                    r["planned_arrival"] = False
                    stats["mit_plan"] += 1
                    stats["ausfaelle_mit_plan"] += 1
            ref = r.get("_ref_stop") or {}
            if ref and stops:
                hit = next((s for s in stops if s[0] == ref.get("seq")
                            and s[1] == ref.get("stop_id")), None) or \
                    next((s for s in stops if s[1] == ref.get("stop_id")),
                         None)
                if hit:
                    r["station"] = names.get(hit[1]) or None
                    use_arr = "dep" not in ref and "arr" in ref
                    t = hit[2] if use_arr else (hit[3] or hit[2])
                    if t and len(t) >= 5:
                        hh, mm = int(t[:2]) % 24, t[3:5]
                        r["planned"] = f"{hh:02d}:{mm}"
                        r["planned_arrival"] = bool(use_arr or not hit[3])
                        stats["mit_plan"] += 1
            build_zeile(r)
        # Geo-Wache (Klaus 23.12.2026): Nennen Linienweg/Halt eindeutig
        # eine andere Region und nicht die eigene, ist die Zuordnung
        # falsch -> verwerfen statt falsch posten.
        geo_dropped = 0
        for key in list(found):
            r = found[key]
            if not r.get("trip_id"):
                continue
            regs = text_regions(" ".join(
                x for x in (r.get("from"), r.get("to"),
                            r.get("station")) if x))
            if regs and r["region"] not in regs:
                del found[key]
                geo_dropped += 1
        stats["trips_verworfen_geo_mismatch"] = geo_dropped
    except Exception as e:
        errors.append(f"Statik-Anreicherung: {e}")
    for r in found.values():
        r.pop("_ref_stop", None)
        r.pop("_rt_stop_ids", None)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.expanduser(
        "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
        "hidden_files/uffbasse/oepnv-gtfsde-state.json"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    state = {}
    if os.path.exists(args.state):
        try:
            state = json.load(open(args.state))
        except Exception as e:
            print(json.dumps({"fatal": f"State nicht lesbar: {e}",
                              "regions": {}}, ensure_ascii=False))
            return
    seen = state.setdefault("seen", {})
    now = datetime.now(BERLIN)
    errors = []
    try:
        # Erst ZIP sichern/erneuern, dann Routen-Cache aus genau dieser
        # ZIP-Version laden (Klaus 23.12.2026: Versions-Mix = falsche
        # Regionen). Ohne ZIP keine Trip-Kandidaten (enrich verwirft).
        ensure_static_zip(errors)
        static = load_static()
        req = urllib.request.Request(RT_URL, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        found, stats = parse(data, static["routes"],
                             static.get("trips", {}), now)
        stats["anreicherung"] = enrich(found, errors)
    except Exception as e:
        print(json.dumps({"checked_at": now.isoformat(),
                          "errors": [f"gtfs.de: {e}"], "regions": {}},
                         ensure_ascii=False, indent=1))
        return
    regions = {}
    for key, r in sorted(found.items(),
                         key=lambda kv: (kv[1]["region"],
                                         kv[1]["kategorie_rang"],
                                         not kv[1]["cancelled"],
                                         -kv[1]["delay_min"],
                                         kv[1]["line"] or "")):
        reg = regions.setdefault(r["region"], {"found_total": 0,
                                               "candidates": [],
                                               "suppressed": []})
        reg["found_total"] += 1
        prev = seen.get(key)
        if prev is None and r.get("text_hash"):
            prev = next((v for v in seen.values()
                         if v.get("region") == r["region"]
                         and (v.get("text_hash") == r["text_hash"]
                              or (v.get("reason") and r.get("reason")
                                  and re.sub(r"\s+", " ",
                                             str(v["reason"])).strip().lower()
                                  == re.sub(r"\s+", " ",
                                            str(r["reason"])).strip().lower()))),
                        None)
        # Klaus 25.12.2026 01:30 CET: Verschlechterung erneut melden
        # (neuer Ausfall, +15 Min. oder 30-/60-Min.-Schwelle ueberschritten),
        # nicht als "bereits gepostet" unterdruecken (S3 +26 -> +31 Min.).
        worsened = bool(prev) and (
            (r.get("cancelled") and not prev.get("cancelled"))
            or r.get("delay_min", 0) >= prev.get("delay_min", 0) + 15
            or any(prev.get("delay_min", 0) < s <= r.get("delay_min", 0)
                   for s in (30, 60)))
        if prev is not None and not worsened:
            reg["suppressed"].append({**r,
                                      "suppressed_reason": "bereits gepostet"})
        else:
            if worsened:
                r = {**r, "update_of_delay_min": prev.get("delay_min")}
            reg["candidates"].append(r)
            if not args.dry_run:
                seen[key] = {**r, "last_seen": now.isoformat()}
    cutoff = now.date().toordinal() - 3
    for k in list(seen):
        try:
            if datetime.fromisoformat(seen[k]["date"]).date().toordinal() < cutoff:
                del seen[k]
        except Exception:
            pass
    state["last_check"] = datetime.now(timezone.utc).isoformat()
    if not args.dry_run:
        os.makedirs(os.path.dirname(args.state), exist_ok=True)
        json.dump(state, open(args.state, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"checked_at": state["last_check"], "errors": errors,
                      "source": SOURCE, "stats": stats,
                      "regions": regions}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

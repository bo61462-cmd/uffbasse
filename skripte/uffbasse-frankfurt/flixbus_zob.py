#!/usr/bin/env python3
"""FlixBus-Live-Daten an grossen ZOBs (Klaus, 27.12.2026).

Quelle: Transitous/MOTIS, Modus COACH an zentralen Omnibusbahnhoefen.
Liefert Ausfaelle (komplett/teilweise) und Verspaetungen >30 Min. mit
Echtzeit, Dedup ueber State. Ehrlich: nicht jede Fahrt hat Echtzeit;
ohne realTime wird nichts als Verspaetung behauptet.
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE = "https://api.transitous.org/api"
UA = {"User-Agent": "Uffbasse-FlixTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
BERLIN = ZoneInfo("Europe/Berlin")
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coverage_note import coverage_note
ZOBS = [
    "Frankfurt Hauptbahnhof", "Berlin ZOB", "München ZOB", "Hamburg ZOB",
    "Köln Hauptbahnhof", "Stuttgart Hauptbahnhof", "Düsseldorf Hauptbahnhof",
    "Hannover ZOB", "Leipzig Hauptbahnhof", "Dresden Hauptbahnhof",
    "Nürnberg Hauptbahnhof", "Bremen Hauptbahnhof", "Dortmund Hauptbahnhof",
    "Essen Hauptbahnhof", "Mannheim Hauptbahnhof", "Karlsruhe Hauptbahnhof",
    "Freiburg Hauptbahnhof", "Wiesbaden Hauptbahnhof", "Mainz Hauptbahnhof",
    "Kassel Hauptbahnhof",
    # Oesterreich/Schweiz (Klaus, 27.12.2026 14:19 CET): nur Halte mit
    # eindeutig aufloesbarem COACH-Treffer; Innsbruck/Linz/Zuerich HB/
    # Bern/St. Gallen lieferten mehrdeutige Treffer und bleiben draussen,
    # bis sie sicher zuordenbar sind (nichts raten).
    "Wien Hauptbahnhof", "Wien Erdberg Busterminal",
    "Salzburg Hauptbahnhof", "Graz Hauptbahnhof",
    "Klagenfurt Hauptbahnhof",
    "Basel SBB", "Luzern Bahnhof", "Genève Gare", "Zürich Carparkplatz",
]


def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def fetch(name, cache):
    sid = cache.get(name)
    if not sid:
        res = get("/v1/geocode", {"text": name, "type": "STOP"})
        cand = [x for x in res if "COACH" in (x.get("modes") or [])]
        if not cand:
            return name, None, [], "kein COACH-Halt"
        sid = cand[0]["id"]
        cache[name] = sid
    data = get("/v6/stoptimes", {"stopId": sid, "n": 50, "mode": "COACH",
                                 "withAlerts": "true"})
    return name, sid, data.get("stopTimes", []), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.expanduser(
        "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst"
        "/hidden_files/uffbasse/flixbus-zob-state.json"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    state = {}
    if os.path.exists(args.state):
        try:
            state = json.load(open(args.state))
        except Exception:
            state = {}
    cache = state.setdefault("station_ids", {})
    seen = state.setdefault("seen", {})
    found, errors, ok, realtime = {}, [], 0, 0
    missing_stations, no_realtime_zobs = [], []
    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda n: fetch(n, cache), ZOBS))
    for name, sid, stop_times, err in results:
        if err:
            errors.append(f"{name}: {err}")
            missing_stations.append(name)
            continue
        ok += 1
        if not any(st.get("realTime") for st in stop_times):
            no_realtime_zobs.append(name)
        for st in stop_times:
            cancelled = bool(st.get("cancelled") or st.get("tripCancelled"))
            if st.get("realTime"):
                realtime += 1
            if not st.get("realTime") and not cancelled:
                continue
            p = st.get("place") or {}
            delays = []
            for real, plan in (("departure", "scheduledDeparture"),
                               ("arrival", "scheduledArrival")):
                a, b = parse_ts(p.get(real)), parse_ts(p.get(plan))
                if a and b:
                    delays.append((a - b).total_seconds() / 60)
            delay = round(max(delays)) if delays else 0
            if not cancelled and delay <= 30:
                continue
            train = st.get("displayName") or st.get("tripShortName") or "FlixBus"
            if "flix" not in train.lower():
                continue
            sched = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            # Keine Altlasten: Planzeit hoechstens 6 Std. zurueck
            # (Kyiv-Nachtbusse mit +400 Min. aus Vortagen sonst Dauerpost).
            if sched and sched < datetime.now(timezone.utc) - timedelta(hours=6):
                continue
            tid = str(st.get("tripId") or "")
            date = (f"{tid[:4]}-{tid[4:6]}-{tid[6:8]}" if tid[:8].isdigit()
                    else sched.astimezone(BERLIN).date().isoformat() if sched else "?")
            key = f"{train}|{date}|{name}"
            rec = {"key": key, "train": train, "date": date,
                   "delay_min": delay, "delay_suspect": delay > 360, "cancelled": cancelled,
                   "ausfall_art": ("komplett" if st.get("tripCancelled")
                                   else "teilweise") if cancelled else None,
                   "station": p.get("name") or name,
                   "from": (st.get("tripFrom") or {}).get("name"),
                   "to": (st.get("tripTo") or {}).get("name") or st.get("headsign"),
                   "planned": sched.astimezone(BERLIN).strftime("%H:%M") if sched else None,
                   "source": "Transitous/MOTIS (ZOB-Live-Daten, Modus COACH)"}
            if key not in found or cancelled or delay > found[key]["delay_min"]:
                found[key] = rec
    candidates = []
    for rec in sorted(found.values(), key=lambda r: (not r["cancelled"], -r["delay_min"])):
        prev = seen.get(rec["key"])
        is_new = (args.all or prev is None
                  or (rec["cancelled"] and not prev.get("cancelled"))
                  or rec["delay_min"] >= prev.get("delay_min", 0) + 15)
        if is_new:
            candidates.append(rec)
        seen[rec["key"]] = {"delay_min": rec["delay_min"],
                            "cancelled": rec["cancelled"],
                            "ausfall_art": rec["ausfall_art"],
                            "seen_at": datetime.now(timezone.utc).isoformat()}
    if not args.dry_run:
        os.makedirs(os.path.dirname(args.state), exist_ok=True)
        tmp = args.state + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, args.state)
    print(json.dumps({
        "checked_at": datetime.now(BERLIN).isoformat(),
        "stations_ok": ok, "stations_total": len(ZOBS),
        "realtime_stop_times": realtime, "errors": errors,
        # Klaus 28.12.2026: 0 Kandidaten bei fast keiner Echtzeit ist
        # eine Coverage-Luecke (NO_RT_DATA), nie als leer werten.
        "stations_missing": missing_stations,
        "zobs_without_realtime": no_realtime_zobs,
        "coverage_note": coverage_note(ok, len(ZOBS), missing_stations, noun="ZOBs"),
        "coverage_warning": (
            f"nur {realtime} Echtzeit-StopTimes an {ok} ZOBs - "
            "FlixBus-Echtzeitfeed gestoert, 0 Kandidaten ist keine "
            "Entwarnung. " + (coverage_note(
                len(ZOBS) - len(no_realtime_zobs), len(ZOBS),
                no_realtime_zobs, noun="ZOBs mit Echtzeit") or "")
            if realtime < 20 else None),
        "found_total": len(found), "candidates": candidates,
        "all_found": list(found.values()),
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

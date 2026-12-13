#!/usr/bin/env python3
"""Fernverkehr-Verspätungen >30 Min. für den Bahn.Ticker.

Quelle ohne Key: Transitous/MOTIS (api.transitous.org, offene Fahrplan- und
Echtzeitdaten, u. a. DELFI/DB). Abgefragt werden die großen Knotenbahnhöfe;
jeder Fernzug (ICE/IC/EC/Nachtzug) erscheint dort, Dedup über Zug+Datum.
Verspätungsbegründung: nur wenn die API Alerts/Hinweise liefert (Transitous
liefert meist keine Begründung). Offizielle DB-Begründungen gibt es über
DB API Marketplace OpenBoards (kostenloser Key, DB-Client-Id/DB-Api-Key) –
ohne Key ehrlich ohne Begründung, nichts erfinden. Kein HAFAS-/bahn.de-Scraping.
Ausgabe JSON: candidates = neu oder deutlich verschlechtert (Dedup-State).
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
BASE = "https://api.transitous.org/api"
UA = {"User-Agent": "Uffbasse-BahnTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
STATIONS = ["Berlin Hbf", "Hamburg Hbf", "München Hbf", "Köln Hbf",
            "Frankfurt (Main) Hbf", "Stuttgart Hbf", "Düsseldorf Hbf",
            "Hannover Hbf", "Leipzig Hbf", "Dresden Hbf", "Nürnberg Hbf",
            "Dortmund Hbf", "Essen Hbf", "Bremen Hbf", "Mannheim Hbf",
            "Karlsruhe Hbf", "Freiburg Hbf", "Kassel-Wilhelmshöhe",
            "Würzburg Hbf", "Erfurt Hbf", "Halle (Saale) Hbf", "Bonn Hbf",
            "Augsburg Hbf", "Regensburg Hbf", "Ulm Hbf", "Münster Hbf",
            "Bielefeld Hbf", "Göttingen", "Wolfsburg Hbf", "Rostock Hbf"]
MODES = "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL"

def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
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
    ap.add_argument("--state", default=os.environ.get(
        "BAHN_STATE", os.path.expanduser(
            "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/bahn-verspaetungen-state.json")))
    ap.add_argument("--threshold", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true", help="State nicht schreiben, alle Treffer zeigen")
    ap.add_argument("--all", action="store_true", help="alle Treffer als candidates (vollständige Liste, keine Kürzung)")
    args = ap.parse_args()
    state = {}
    if os.path.exists(args.state):
        try: state = json.load(open(args.state))
        except Exception: state = {}
    cache = state.setdefault("station_ids", {})
    seen = state.setdefault("seen", {})
    errors, ok, found = [], 0, {}
    for name in STATIONS:
        try:
            sid = cache.get(name)
            if not sid:
                res = get("/v1/geocode", {"text": name, "type": "STOP"})
                cand = [r for r in res if set(r.get("modes") or []) &
                        {"HIGHSPEED_RAIL", "LONG_DISTANCE"}]
                if not cand: raise ValueError("kein Fernverkehrstreffer")
                sid = cache[name] = cand[0]["id"]
                time.sleep(0.3)
            data = get("/v6/stoptimes", {"stopId": sid, "n": 60, "mode": MODES,
                                         "withAlerts": "true"})
            ok += 1
        except Exception as e:
            errors.append(f"{name}: {e}")
            continue
        for st in data.get("stopTimes", []):
            if not st.get("realTime") or st.get("cancelled") or st.get("tripCancelled"):
                continue
            p = st.get("place") or {}
            delays = []
            for real, plan in (("departure", "scheduledDeparture"),
                               ("arrival", "scheduledArrival")):
                a, b = parse_ts(p.get(real)), parse_ts(p.get(plan))
                if a and b: delays.append((a - b).total_seconds() / 60)
            if not delays: continue
            delay = round(max(delays))
            if delay <= args.threshold: continue
            train = st.get("displayName") or st.get("tripShortName") or "Fernzug"
            sched = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            # Betriebstag aus tripId (YYYYMMDD_...) – verhindert Doppel bei Mitternacht
            tid = str(st.get("tripId") or "")
            date = (f"{tid[:4]}-{tid[4:6]}-{tid[6:8]}" if tid[:8].isdigit()
                    else sched.astimezone(BERLIN).date().isoformat() if sched else "?")
            key = f"{train}|{date}"
            rec = {"key": key, "train": train, "date": date, "delay_min": delay,
                   "station": p.get("name") or name,
                   "from": (st.get("tripFrom") or {}).get("name"),
                   "to": (st.get("tripTo") or {}).get("name") or st.get("headsign"),
                   "planned": sched.astimezone(BERLIN).strftime("%H:%M") if sched else None,
                   "reason": "; ".join(alerts_of(st))[:300] or None,
                   "source": "Transitous/MOTIS (offene Echtzeitdaten)"}
            if key not in found or delay > found[key]["delay_min"]:
                found[key] = rec
        time.sleep(0.3)
    now = datetime.now(timezone.utc).isoformat()
    candidates = []
    for key, rec in sorted(found.items(), key=lambda kv: -kv[1]["delay_min"]):
        prev = seen.get(key)
        if args.dry_run or args.all or not prev or rec["delay_min"] >= prev.get("delay_min", 0) + 15 \
                or (rec["reason"] and not prev.get("reason")):
            candidates.append(rec)
        seen[key] = {**rec, "last_seen": now}
    # alte Einträge (>2 Tage) aufräumen
    cutoff = datetime.now(BERLIN).date().toordinal() - 2
    for k in list(seen):
        try:
            if datetime.fromisoformat(seen[k]["date"]).date().toordinal() < cutoff:
                del seen[k]
        except Exception: pass
    state["last_check"] = now
    if not args.dry_run:
        os.makedirs(os.path.dirname(args.state), exist_ok=True)
        json.dump(state, open(args.state, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"checked_at": now, "stations_ok": ok,
                      "stations_total": len(STATIONS), "errors": errors,
                      "threshold_min": args.threshold,
                      "found_total": len(found), "candidates": candidates,
                      "all_found": sorted(found.values(), key=lambda r: -r["delay_min"])},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

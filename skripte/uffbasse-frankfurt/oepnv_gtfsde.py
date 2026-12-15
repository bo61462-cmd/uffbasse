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
"""
import argparse, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gtfsde_abdeckung import (fields, signed, load_static, region_of,
                              ROUTE_TYPE_MODE, UA, RT_URL)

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


def mode_label(info):
    mode = ROUTE_TYPE_MODE.get(info["type"], "Bus")
    name = (info.get("name") or "").strip()
    if mode == "Regionalzug" and re.match(r"^S\s?\d", name):
        return "S-Bahn"
    return mode


def rec(key, region, line, mode, delay, cancelled, agency, date,
        zeile=None, reason=None):
    rang, label, emoji = KAT.get(mode, (90, "ÖPNV", "🚇"))
    if zeile is None:
        status = ("fällt aus (alle Halte entfallen)" if cancelled
                  else f"+{delay} Min.")
        zeile = f"{emoji} {label} {line}: {status} ({agency})"
    return {"key": key, "region": region, "line": line, "mode": mode,
            "date": date, "delay_min": delay, "cancelled": cancelled,
            "agency": agency, "reason": reason, "source": SOURCE,
            "kategorie_rang": rang, "kategorie": label,
            "kategorie_emoji": emoji, "zeile": zeile}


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
                    su = {}
                    for snum, sval in fields(tval):
                        if snum in (2, 3):
                            for enum, ev in fields(sval):
                                if enum == 1:
                                    su["delay"] = max(su.get("delay", -10**9),
                                                      signed(ev))
                        elif snum == 5:
                            su["rel"] = sval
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
            found[key] = rec(key, region, info["name"] or "Linie", mode,
                             0 if cancelled else delay, cancelled,
                             info["agency"], date)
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
            text = re.sub(r"\s+", " ", f"{head} – {desc}" if head and desc
                          and desc != head else head or desc).strip()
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
            if not regions:
                stats["alerts_filtered"] += 1
                continue
            for region, agency in regions.items():
                key = f"{region}|gtfsde-alert|{eid}"
                zeile = f"⚠️ {text[:280]} ({agency})"
                found[key] = rec(key, region, None, "Bus", 0, False,
                                 agency, now.date().isoformat(),
                                 zeile=zeile, reason=text[:280])
                found[key]["kategorie_rang"] = 60
                found[key]["kategorie"] = "Störungsmeldung"
                found[key]["kategorie_emoji"] = "⚠️"
    return found, stats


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
        static = load_static()
        req = urllib.request.Request(RT_URL, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        found, stats = parse(data, static["routes"],
                             static.get("trips", {}), now)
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
        if key in seen:
            reg["suppressed"].append({**r,
                                      "suppressed_reason": "bereits gepostet"})
        else:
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

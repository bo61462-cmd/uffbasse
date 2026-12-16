#!/usr/bin/env python3
"""OePNV.Wien: Wiener Linien Echtzeit-API (Open Data, CC BY 4.0, kein Key).

Klaus 15.12.2026 21:19 CET: Wien-API einbinden (Transitous liefert Wien
keine Echtzeit). Endpunkte live verifiziert 15.12.2026:
  GET https://www.wienerlinien.at/ogd_realtime/trafficInfoList
      Kategorien: 1=Aufzug (ignoriert), 2=aktuelle Stoerung je Linie,
      3=Haltestellen-/Bauinfo (nur frisch <=3 Std. und kurzzeitig).
  GET https://www.wienerlinien.at/ogd_realtime/monitor?stopId=<RBL>
      Echtzeit-Abfahrten; Verspaetung = timeReal-timePlanned.
      Schwellen wie oepnv_regional.py: >=15 Min., Bus >=20 Min.
      Keine Ausfaelle in der API (ehrlich, Recherche 15.12.2026).
Ausgabe JSON wie oepnv_regional.py: regions{"ÖPNV.Wien":{candidates[]}},
Kandidaten mit zeile/kategorie/agency="Wiener Linien", Dedup-State
oepnv-wien-state.json (Kennung je Meldung/Fahrt genau einmal).
Quelle/Lizenz: Daten Wiener Linien, CC BY 4.0 (Stadt Wien Open Data).
"""
import argparse, csv, html, io, json, os, re, time, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_operator import enrich as _operator_enrich

BERLIN = ZoneInfo("Europe/Berlin")
BASE = "https://www.wienerlinien.at/ogd_realtime"
UA = {"User-Agent": "Uffbasse-OePNVTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
REGION = "ÖPNV.Wien"
# Knoten fuer Verspaetungs-Check (Name -> wird per OGD-Haltestellen-CSV
# auf RBLs aufgeloest; CSV live verifiziert 15.12.2026, CC BY 4.0)
HUBS = ["Karlsplatz", "Stephansplatz", "Westbahnhof", "Praterstern",
        "Schwedenplatz", "Floridsdorf", "Meidling", "Erdberg"]
STOPS_CSV = "https://data.wien.gv.at/csv/wienerlinien-ogd-haltestellen.csv"
# RBLs je Haltestelle stehen in den Steig-Daten:
STEIGE_CSV = "https://data.wien.gv.at/csv/wienerlinien-ogd-steige.csv"


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def get_text(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8-sig", "replace")


def mode_of(line, vehicle_type=None):
    if vehicle_type:
        return {"ptMetro": "SUBWAY", "ptTram": "TRAM", "ptBusCity": "BUS",
                "ptBusNight": "BUS", "ptBusRegion": "BUS"}.get(vehicle_type)
    if re.match(r"^U\d", line or ""):
        return "SUBWAY"
    if re.match(r"^\d+[A-Z]$", line or "") or (line or "").startswith("N"):
        return "BUS"  # Wiener Linien: 10A/48A/Nachtbus = Bus
    return "TRAM"     # 1, 2, D, O, 43, 71 ... Strassenbahn


KATEGORIEN = {"SUBWAY": (30, "U-Bahn", "🚇"), "TRAM": (40, "Straßenbahn", "🚊"),
              "BUS": (54, "Bus", "🚌")}


def make_rec(key, line, mode, title, reason, delay=0, planned=None,
             station=None, to=None):
    rang, label, emoji = KATEGORIEN.get(mode, (90, "ÖPNV", "🚇"))
    zeile = f"{emoji} {label} {line}"
    if delay:
        # Verspaetung (Klaus 15.12.2026 22:25 CET): Richtung/Ziel +
        # Haltestelle mit Planabfahrt (API liefert keinen Linien-Anfang)
        if to:
            zeile += f" → {to}"
        if planned and station:
            zeile += f", plan {planned} ab {station}"
        elif station:
            zeile += f", ab {station}"
        zeile += f": +{delay} Min."
    else:
        if station and to:
            zeile += f" {station} → {to}"
        elif station:
            zeile += f" {station}"
        if planned and station:
            # Planabfahrt mit Halt benennen (Klaus 22:59 CET); die API
            # liefert keine Ausfaelle/Startbahnhof-Zeiten, nichts erfinden.
            zeile += f", plan {planned} ab {station}"
        elif planned:
            zeile += f", plan {planned}"
        zeile += f": {title}"
    _r = {"key": key, "region": REGION, "line": line, "mode": mode,
            "date": datetime.now(BERLIN).date().isoformat(),
            "delay_min": delay, "cancelled": False,
            "station": station, "from": None, "to": to, "planned": planned,
            "agency": "Wiener Linien", "reason": reason,
            "source": "Wiener Linien Echtzeit-API (Open Data, CC BY 4.0)",
            "kategorie_rang": rang, "kategorie": label,
            "kategorie_emoji": emoji, "zeile": zeile}
    _sfx = _operator_enrich(_r)
    if _sfx: _r["zeile"] += f" {_sfx}"
    if reason and reason != title:
        _r["zeile"] += f" – {reason}"
    return _r


def clean_text(text):
    """HTML/Entities entfernen, Listen lesbar (Klaus 22:40 CET)."""
    t = html.unescape(text or "")
    t = re.sub(r"(?i)<br\s*/?>", "; ", t)
    t = re.sub(r"(?i)</(li|p|div|ul|ol|tr)>", "; ", t)
    t = re.sub(r"><", "> <", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    return re.sub(r"\s+([,.;:!?])", r"\1", t).strip(" ;")


def parse_wl_ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace(".000", ""))
    except Exception:
        return None


def traffic_infos(now):
    """Aktuelle Stoerungen (Kat. 2) + frische Kurzinfo (Kat. 3)."""
    data = get_json(BASE + "/trafficInfoList")
    out = {}
    for t in data.get("data", {}).get("trafficInfos", []):
        cat = t.get("refTrafficInfoCategoryId")
        if cat == 1:
            continue  # Aufzuege sind kein Ticker-Stoff
        lines = t.get("relatedLines") or []
        title = clean_text(t.get("title") or "")
        desc = clean_text(t.get("description") or "")
        if cat == 3:
            tm = t.get("time") or {}
            start, end = parse_wl_ts(tm.get("start")), parse_wl_ts(tm.get("end"))
            # Nur frisch (<=3 Std.) und nicht Dauerzustand (>7 Tage)
            if not start or (now - start).total_seconds() > 3 * 3600:
                continue
            if end and (end - start).total_seconds() > 7 * 86400:
                continue
        for line in lines or [""]:
            if cat == 3:
                # je Haltestelle ein Eintrag -> nach Titel+Linie buendeln
                key = f"{REGION}|WL-info|{title}|{line}"
                rec = make_rec(key, line or "Linie", mode_of(line),
                               title, desc if desc != title else None)
            else:
                key = f"{REGION}|WL|{t.get('parentName') or t.get('name')}|{line}"
                reason = desc if desc and desc != title else t.get("reasonName")
                rec = make_rec(key, line or "Linie", mode_of(line),
                               t.get("reasonName") or title.split(":")[-1].strip(),
                               reason)
            out[key] = rec
    # Kat.3-Info zur selben Linie wie eine Kat.2-Stoerung ist dasselbe
    # Ereignis (Linie 43 Polizeieinsatz doppelt, 15.12.2026) -> weg.
    cat2_lines = {r["line"] for k, r in out.items() if "|WL|" in k}
    return {k: r for k, r in out.items()
            if "|WL-info|" not in k or r["line"] not in cat2_lines}


def hub_rbls(cache):
    """RBLs der Knoten aus OGD-Steig-CSV (einmalig, im State gecacht)."""
    if cache.get("hub_rbls"):
        return cache["hub_rbls"]
    stops = {}
    for row in csv.DictReader(io.StringIO(get_text(STOPS_CSV)), delimiter=";"):
        stops[row["HALTESTELLEN_ID"]] = row["NAME"]
    rbls = {h: [] for h in HUBS}
    for row in csv.DictReader(io.StringIO(get_text(STEIGE_CSV)), delimiter=";"):
        name = stops.get(row.get("FK_HALTESTELLEN_ID"), "")
        for hub in HUBS:
            if name == hub or name.startswith(hub + " "):
                try:
                    rbls[hub].append(int(row["RBL_NUMMER"]))
                except Exception:
                    pass
    cache["hub_rbls"] = {h: sorted(set(v))[:6] for h, v in rbls.items()}
    return cache["hub_rbls"]


def monitor_delays(cache, threshold=15):
    """Verspaetungen >= Schwelle an den Knoten (Bus >=20)."""
    out, ok = {}, 0
    for hub, rbls in hub_rbls(cache).items():
        for rbl in rbls:
            try:
                data = get_json(f"{BASE}/monitor?stopId={rbl}")
                ok += 1
            except Exception:
                continue
            for mon in data.get("data", {}).get("monitors", []):
                station = (mon.get("locationStop", {}).get("properties", {})
                           .get("title") or hub)
                for line in mon.get("lines", []):
                    for dep in line.get("departures", {}).get("departure", []):
                        dt = dep.get("departureTime", {})
                        plan, real = parse_wl_ts(dt.get("timePlanned")), \
                            parse_wl_ts(dt.get("timeReal"))
                        if not plan or not real:
                            continue
                        delay = round((real - plan).total_seconds() / 60)
                        veh = dep.get("vehicle", {})
                        mode = mode_of(line.get("name"), veh.get("type"))
                        thr = 20 if mode == "BUS" else threshold
                        if delay < thr or delay > 180:
                            continue
                        if (datetime.now(BERLIN) - plan).total_seconds() > 90 * 60:
                            continue
                        planned = plan.astimezone(BERLIN).strftime("%H:%M")
                        key = (f"{REGION}|WL-delay|{line.get('name')}|"
                               f"{line.get('towards')}|{planned}")
                        rec = make_rec(key, line.get("name"), mode, "",
                                       None, delay=delay, planned=planned,
                                       station=station,
                                       to=line.get("towards"))
                        if key not in out or delay > out[key]["delay_min"]:
                            out[key] = rec
            time.sleep(0.05)
    return out, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.expanduser(
        "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
        "hidden_files/uffbasse/oepnv-wien-state.json"))
    ap.add_argument("--threshold", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-monitor", action="store_true",
                    help="nur Stoerungsmeldungen, keine Abfahrts-Verspaetungen")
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
    errors, found, monitors_ok = [], {}, 0
    now = datetime.now(BERLIN)
    try:
        found.update(traffic_infos(now))
    except Exception as e:
        errors.append(f"trafficInfoList: {e}")
    if not args.no_monitor:
        try:
            delays, monitors_ok = monitor_delays(state, args.threshold)
            found.update(delays)
        except Exception as e:
            errors.append(f"monitor: {e}")
    candidates, suppressed = [], []
    for key, rec in sorted(found.items(),
                           key=lambda kv: (kv[1]["kategorie_rang"],
                                           -kv[1]["delay_min"],
                                           kv[1]["line"])):
        if key in seen:
            suppressed.append({**rec, "suppressed_reason": "bereits gepostet"})
        else:
            candidates.append(rec)
            if not args.dry_run:
                seen[key] = {**rec, "last_seen": now.isoformat()}
    # Dedup-State nicht unbegrenzt wachsen lassen (3 Tage)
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
    print(json.dumps({
        "checked_at": state["last_check"], "errors": errors,
        "source": "Wiener Linien Echtzeit-API (Open Data, CC BY 4.0)",
        "regions": {REGION: {"monitors_ok": monitors_ok,
                             "found_total": len(found),
                             "candidates": candidates,
                             "suppressed": suppressed}}},
        ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

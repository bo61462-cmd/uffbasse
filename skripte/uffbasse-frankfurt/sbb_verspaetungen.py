#!/usr/bin/env python3
"""Fern- und Regionalverkehr >30 Min. plus Ausfälle für den SBB.Ticker (Schweiz).

Klaus 23.12.2026 14:08 CET: wie Bahn.Ticker/ÖBB.Ticker, nur Schweiz (SBB/BLS/SOB/RhB u. a.).

Klaus 14.12.2026 22:24 CET: auch Regionalzüge (RE/RB/IRE) >30 Min.,
Zugausfälle Fern+Regional außerhalb des städtischen Nahverkehrs
(keine S-Bahn/U-Bahn/Tram/Bus – die bleiben Regional-/Stadtverkehr-Ticker)
und Stellwerk-/Signal-/Streckenstörungen aus API-Alerts, nichts erfinden.

Quelle ohne Key: Transitous/MOTIS (api.transitous.org, offene Fahrplan- und
Echtzeitdaten, u. a. DELFI/DB). Abgefragt werden die großen Knotenbahnhöfe;
jeder Fernzug (ICE/IC/EC/Nachtzug) erscheint dort, Dedup über Zug+Datum.
Verspätungsbegründung: nur wenn die API Alerts/Hinweise liefert (Transitous
liefert meist keine Begründung). Offizielle DB-Begründungen gibt es über
DB API Marketplace OpenBoards (kostenloser Key, DB-Client-Id/DB-Api-Key) –
ohne Key ehrlich ohne Begründung, nichts erfinden. Kein HAFAS-/bahn.de-Scraping.
Ausgabe JSON: candidates = neu oder deutlich verschlechtert (Dedup-State).

Sortierung (Klaus 14.12.2026 22:43 CET): Ausfälle zuerst, dann
Verspätungen; je Block nach Zugkategorie (ICE, IC, EC, NJ/Nightjet,
FlixTrain, TGV, RJ, sonstiger Fernverkehr, IRE, RE, RB, MEX, sonstiger
Regionalverkehr, zuletzt S-Bahnen – Klaus 22:50 CET, falls S-Bahn-
Treffer überhaupt auftauchen; städtischer Nahverkehr bleibt sonst
ÖPNV-Ticker). Ausfälle je Kategorie nach planmäßiger Zeit,
Verspätungen je Kategorie nach Verspätung absteigend, dann Planzeit.
Vollliste all_found vollständig, ggf. in Teilen posten, nichts kürzen.
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
BASE = "https://api.transitous.org/api"
UA = {"User-Agent": "Uffbasse-SBBTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
STATIONS = ["Zürich HB", "Bern", "Luzern", "Basel SBB", "Genève",
            "Lausanne", "St. Gallen", "Winterthur", "Lugano", "Biel/Bienne",
            "Thun", "Fribourg/Freiburg", "Neuchâtel", "Chur", "Aarau",
            "Olten", "Zug", "Schaffhausen", "Sion", "Bellinzona"]
MODES = "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL,REGIONAL_RAIL"
FERN_MODES = {"HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL"}
STOERUNG_WORTE = ("stellwerk", "signal", "weiche", "streckensperrung",
                  "strecke gesperrt", "oberleitung", "fahrzeugstörung",
                  "technische störung", "polizeieinsatz", "notarzteinsatz")
# Zugkategorie-Reihenfolge für die Bahn.Ticker-Liste (Klaus 22:43 CET).
# Längste/spezifischste Präfixe zuerst prüfen (ICE vor IC, ECE vor EC).
KATEGORIEN = [
    (10, "ICE", ("ICE",)),
    (20, "IC", ("ICN", "IC")),
    (25, "IR", ("IR",)),
    (30, "EC", ("ECE", "EC")),
    (40, "NJ/Nightjet", ("NIGHTJET", "NJ", "EN")),
    (50, "FlixTrain", ("FLIXTRAIN", "FLX")),
    (60, "TGV", ("TGV",)),
    (70, "RJ", ("RJX", "RJ")),
    (75, "PE", ("PE",)),
    (85, "REX", ("REX",)),
    (90, "IRE", ("IRE",)),
    (100, "RE", ("RE",)),
    (110, "RB", ("RB",)),
    (120, "MEX", ("MEX",)),
]
SORTIERUNG = ("Ausfälle zuerst, dann Verspätungen; je Block nach Zugkategorie "
              "(ICE, IC, EC, NJ/Nightjet, FlixTrain, TGV, RJ, sonstiger "
              "Fernverkehr, IRE, RE, RB, MEX, sonstiger Regionalverkehr, "
              "zuletzt S-Bahnen); "
              "Ausfälle je Kategorie nach Planzeit, Verspätungen je "
              "Kategorie nach Verspätung absteigend, dann Planzeit")

def zugkategorie(train, category, mode=""):
    """(Rang, Label) aus dem Zugnamen, z. B. 'ICE 929' -> (10, 'ICE').

    S-Bahnen zuletzt (Klaus 14.12.2026 22:50 CET): Rang 140, nach
    RB/MEX/sonstigem Regionalverkehr, falls sie überhaupt auftauchen.
    """
    name = "".join(ch for ch in str(train).upper() if ch.isalpha() or ch.isdigit())
    if mode == "SUBURBAN" or name.startswith("SBAHN") or \
            (len(name) >= 2 and name[0] == "S" and name[1].isdigit()):
        return 140, "S-Bahn"
    for rank, label, prefixes in KATEGORIEN:
        if any(name.startswith(p) for p in prefixes):
            return rank, label
    if category == "Fernverkehr":
        return 80, "Sonstiger Fernverkehr"
    return 130, "Sonstiger Regionalverkehr"

def sort_key(rec):
    planned = f"{rec.get('date') or '9999-99-99'} {rec.get('planned') or '99:99'}"
    if rec["cancelled"]:
        return (0, rec["kategorie_rang"], planned, rec["train"])
    return (1, rec["kategorie_rang"], -rec["delay_min"], planned, rec["train"])

def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)

def _norm_name(s):
    return " ".join(str(s or "").lower().replace(".", " ").split())

def resolve_route(st, station):
    """(from, to, corrected) – Plausibilitaets-Guard (Klaus 25.12.2026 02:37 CET).

    Transitous teilt Zuege am Betreiberwechsel (z. B. Basel SBB DB/SBB):
    tripFrom == tripTo == Basel SBB, obwohl der Zug z. B. Frankfurt ->
    Basel SBB -> Zuerich HB -> Chur faehrt (ICE 277, Ausfall ab Zuerich).
    from == to darf nie gepostet werden: echten Gesamtverlauf ueber
    /v6/trip (legs[0].from/to) holen, sonst headsign bzw. Abfragestation
    als Abschnitt; nichts erfinden.
    """
    frm = (st.get("tripFrom") or {}).get("name")
    to = (st.get("tripTo") or {}).get("name") or st.get("headsign")
    if frm and to and _norm_name(frm) != _norm_name(to):
        return frm, to, False
    tid = st.get("tripId")
    if tid:
        try:
            legs = get("/v6/trip", {"tripId": tid}).get("legs") or []
            if legs:
                lf = (legs[0].get("from") or {}).get("name")
                lt = (legs[-1].get("to") or {}).get("name")
                if lf and lt and _norm_name(lf) != _norm_name(lt):
                    return lf, lt, True
        except Exception:
            pass
    head = st.get("headsign")
    if head and _norm_name(head) != _norm_name(frm):
        return frm or station, head, True
    if station and _norm_name(station) != _norm_name(to):
        return station, to, True
    return frm, None, True

def coverage_note(ok, total):
    """Ehrlicher Abdeckungs-Hinweis (Klaus 25.12.2026 02:38 CET):
    nur bei unvollstaendiger Stationen-Abdeckung, Zahlen aus dem Lauf."""
    if total and ok < total:
        return (f"\u26a0\ufe0f Hinweis: Aktuell nur {ok} von {total} Stationen "
                "abrufbar \u2013 Angaben k\u00f6nnen unvollst\u00e4ndig sein.")
    return None

def resolve_station_id(name):
    """Frische Stations-ID per Geocode (exakter Name zuerst).

    Feed-IDs rollen (z. B. ch-opentransportdataswiss26 -> ...27 am
    28.12.2026): gecachte IDs liefern dann 404 'unknown feed id',
    deshalb nie blind dem Cache vertrauen (5/20-Luecke 28.12.2026).
    """
    res = get("/v1/geocode", {"text": name, "type": "STOP"})
    cand = [r for r in res if set(r.get("modes") or []) &
            {"HIGHSPEED_RAIL", "LONG_DISTANCE", "REGIONAL_RAIL"}]
    if not cand:
        raise ValueError("kein Bahntreffer")
    exact = [r for r in cand
             if _norm_name(r.get("name")) == _norm_name(name)]
    return (exact or cand)[0]["id"]

def fetch_stoptimes(name, cache):
    """Stoptimes holen; bei Fehler (z. B. 404 nach Feed-Rollover)
    ID einmal frisch aufloesen, Cache aktualisieren, erneut versuchen."""
    sid = cache.get(name)
    if not sid:
        sid = cache[name] = resolve_station_id(name)
        time.sleep(0.3)
    try:
        return get("/v6/stoptimes", {"stopId": sid, "n": 100, "mode": MODES,
                                     "withAlerts": "true"})
    except Exception:
        fresh = resolve_station_id(name)
        time.sleep(0.3)
        if fresh == sid:
            raise
        cache[name] = fresh
        return get("/v6/stoptimes", {"stopId": fresh, "n": 100, "mode": MODES,
                                     "withAlerts": "true"})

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
        "SBB_STATE", os.path.expanduser(
            "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/sbb-verspaetungen-state.json")))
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
            data = fetch_stoptimes(name, cache)
            ok += 1
        except Exception as e:
            errors.append(f"{name}: {e}")
            continue
        for st in data.get("stopTimes", []):
            cancelled = bool(st.get("cancelled") or st.get("tripCancelled"))
            if not st.get("realTime") and not cancelled:
                continue
            p = st.get("place") or {}
            delays = []
            for real, plan in (("departure", "scheduledDeparture"),
                               ("arrival", "scheduledArrival")):
                a, b = parse_ts(p.get(real)), parse_ts(p.get(plan))
                if a and b: delays.append((a - b).total_seconds() / 60)
            delay = round(max(delays)) if delays else 0
            if not cancelled and delay <= args.threshold: continue
            mode = st.get("mode") or ""
            category = "Fernverkehr" if mode in FERN_MODES else "Regionalverkehr"
            train = st.get("displayName") or st.get("tripShortName") or "Zug"
            sched = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            # Betriebstag aus tripId (YYYYMMDD_...) – verhindert Doppel bei Mitternacht
            tid = str(st.get("tripId") or "")
            date = (f"{tid[:4]}-{tid[4:6]}-{tid[6:8]}" if tid[:8].isdigit()
                    else sched.astimezone(BERLIN).date().isoformat() if sched else "?")
            planned_hm = sched.astimezone(BERLIN).strftime("%H:%M") if sched else "?"
            # Regionalzug-Namen (IR13, RE 5) wiederholen sich taeglich
            # mehrfach: Planzeit+Ziel immer in den Key, sonst fallen
            # mehrere Ausfaelle desselben Tages auf einen zusammen.
            # Fernzug-Nummern sind je Tag eindeutig.
            key = (f"{train}|{date}" if category == "Fernverkehr"
                   else f"{train}|{date}|{planned_hm}|{st.get('headsign') or ''}")
            reason = "; ".join(alerts_of(st))[:300] or None
            kat_rang, kat_label = zugkategorie(train, category, mode)
            route_from, route_to, route_corrected = resolve_route(
                st, p.get("name") or name)
            rec = {"key": key, "train": train, "date": date, "delay_min": delay,
                   "category": category, "zugkategorie": kat_label,
                   "kategorie_rang": kat_rang,
                   "mode": mode, "cancelled": cancelled,
                   "ausfall_art": ("komplett" if st.get("tripCancelled") else "teilweise") if cancelled else None,
                   "disruption": bool(reason and any(
                       w in reason.lower() for w in STOERUNG_WORTE)),
                   "station": p.get("name") or name,
                   "from": route_from, "to": route_to,
                   "route_corrected": route_corrected,
                   "planned": planned_hm if sched else None,
                   "reason": reason,
                   "source": "Transitous/MOTIS (offene Echtzeitdaten)"}
            if key not in found or cancelled or delay > found[key]["delay_min"]:
                found[key] = rec
        time.sleep(0.3)
    now = datetime.now(timezone.utc).isoformat()
    candidates = []
    for rec in sorted(found.values(), key=sort_key):
        key = rec["key"]
        prev = seen.get(key)
        if args.dry_run or args.all or not prev or rec["delay_min"] >= prev.get("delay_min", 0) + 15 \
                or (rec["cancelled"] and not prev.get("cancelled")) \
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
                      "coverage_note": coverage_note(ok, len(STATIONS)),
                      "threshold_min": args.threshold,
                      "found_total": len(found), "sortierung": SORTIERUNG,
                      "candidates": candidates,
                      "all_found": sorted(found.values(), key=sort_key)},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

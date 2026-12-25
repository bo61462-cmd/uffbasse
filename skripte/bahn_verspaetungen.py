#!/usr/bin/env python3
"""Fern- und Regionalverkehr >30 Min. plus Ausfälle für den Bahn.Ticker.

Klaus 14.12.2026 22:24 CET: auch Regionalzüge (RE/RB/IRE) >30 Min.,
Zugausfälle Fern+Regional außerhalb des städtischen Nahverkehrs
(keine U-Bahn/Tram/Bus – die bleiben Regional-/Stadtverkehr-Ticker;
S-Bahn-AUSFÄLLE seit Klaus 24.12.2026 22:31 CET zusätzlich hier im
Bahn.Ticker, S-Bahn-Verspätungen ab +30 Min. seit Klaus 24.12.2026
22:37 CET ebenfalls hier (kleinere S-Bahn-Verspätungen ÖPNV-Ticker).
Post-Text optisch gegliedert in post_text/candidates_text (Klaus 22:37).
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
UA = {"User-Agent": "Uffbasse-BahnTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
STATIONS = ["Berlin Hbf", "Hamburg Hbf", "München Hbf", "Köln Hbf",
            "Frankfurt (Main) Hbf", "Stuttgart Hbf", "Düsseldorf Hbf",
            "Hannover Hbf", "Leipzig Hbf", "Dresden Hbf", "Nürnberg Hbf",
            "Dortmund Hbf", "Essen Hbf", "Bremen Hbf", "Mannheim Hbf",
            "Karlsruhe Hbf", "Freiburg Hbf", "Kassel-Wilhelmshöhe",
            "Würzburg Hbf", "Erfurt Hbf", "Halle (Saale) Hbf", "Bonn Hbf",
            "Augsburg Hbf", "Regensburg Hbf", "Ulm Hbf", "Münster Hbf",
            "Bielefeld Hbf", "Göttingen", "Wolfsburg Hbf", "Rostock Hbf",
            "Passau Hbf", "Rosenheim", "Lindau-Reutin", "Konstanz",
            "Aachen Hbf", "Saarbrücken Hbf", "Flensburg", "Kiel Hbf"]
# Klaus 25.12.2026 02:17 CET: Fernzuege Richtung Deutschland gehoeren
# schon vor der Grenze in den deutschen Bahn.Ticker, wenn sie dort
# bereits >30 Min. verspaetet sind (Beispiel IC 417 Carpatia
# Przemysl -> Muenchen, +51 Min. ab Wien Hbf, fehlte im Bahn.Ticker).
# Darum zusaetzlich Auslands-Gateway-Bahnhoefe abfragen und dort NUR
# Fernverkehr mit deutschem Ziel (tripTo/headsign) uebernehmen;
# rein auslaendische Zuege bleiben OeBB-/SBB-Ticker.
AUSLAND_STATIONS = ["Wien Hbf", "Wien Meidling", "Salzburg Hbf",
                    "Innsbruck Hbf", "Linz Hbf", "Kufstein", "Bregenz",
                    "Villach Hbf", "Zürich HB", "Basel SBB",
                    "Amsterdam Centraal", "Bruxelles-Midi", "Strasbourg",
                    "Praha hlavní nádraží", "Warszawa Centralna",
                    "Poznań Główny", "Szczecin Główny", "København H",
                    "Luxembourg"]
DE_ZIELE = ("münchen", "munich", "frankfurt", "berlin", "hamburg", "köln",
            "stuttgart", "nürnberg", "dresden", "leipzig", "hannover",
            "dortmund", "düsseldorf", "passau", "regensburg", "augsburg",
            "ulm", "mannheim", "karlsruhe", "freiburg", "würzburg",
            "erfurt", "halle", "bonn", "essen", "bremen", "münster",
            "bielefeld", "göttingen", "wolfsburg", "rostock",
            "saarbrücken", "aachen", "flensburg", "kiel", "lübeck",
            "schwerin", "magdeburg", "chemnitz", "kassel", "heidelberg",
            "darmstadt", "mainz", "wiesbaden", "koblenz", "trier",
            "kaiserslautern", "ingolstadt", "rosenheim", "lindau",
            "konstanz", "offenburg", "baden-baden", "pforzheim",
            "heilbronn", "garmisch", "berchtesgaden", "oberstdorf",
            "westerland", "binz", "warnemünde", "heringsdorf")
MODES = "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL,REGIONAL_RAIL,SUBURBAN"
FERN_MODES = {"HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL"}
STOERUNG_WORTE = ("stellwerk", "signal", "weiche", "streckensperrung",
                  "strecke gesperrt", "oberleitung", "fahrzeugstörung",
                  "technische störung", "polizeieinsatz", "notarzteinsatz")
# Zugkategorie-Reihenfolge für die Bahn.Ticker-Liste (Klaus 22:43 CET).
# Längste/spezifischste Präfixe zuerst prüfen (ICE vor IC, ECE vor EC).
KATEGORIEN = [
    (10, "ICE", ("ICE",)),
    (20, "IC", ("IC",)),
    (30, "EC", ("ECE", "EC")),
    (40, "NJ/Nightjet", ("NIGHTJET", "NJ", "EN")),
    (50, "FlixTrain", ("FLIXTRAIN", "FLX")),
    (60, "TGV", ("TGV",)),
    (70, "RJ", ("RJX", "RJ")),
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


def format_post(records, stand=None):
    """Optisch gegliederter Bahn.Ticker-Text (Klaus 24.12.2026 22:37 CET).

    Bloecke Ausfaelle/Verspaetungen, darin Kategorie-Zwischenzeilen,
    je Zug zwei Zeilen (Zug+Route, Planzeit/Station bzw. Grund).
    Sortierung bleibt sort_key (S-Bahn zuletzt). Leer = leerer Text.
    """
    if not records:
        return ""
    stand = stand or datetime.now(BERLIN).strftime("%H:%M")
    lines = [f"🇩🇪🚆 Bahn.Ticker – Stand {stand} Uhr", ""]
    for cancelled, title in ((True, "❌ Ausfälle"),
                             (False, "⏱️ Verspätungen über 30 Minuten")):
        block = [r for r in records if bool(r["cancelled"]) == cancelled]
        if not block:
            continue
        lines.append(f"━━ {title} ({len(block)}) ━━")
        last_kat = None
        for r in block:
            if r["zugkategorie"] != last_kat:
                last_kat = r["zugkategorie"]
                lines.append(f"▸ {last_kat}")
            route = " → ".join(x for x in (r.get("from"), r.get("to")) if x)
            head = f"{'❌' if cancelled else '⏱️'} {r['train']}"
            if not cancelled:
                head += f"  +{r['delay_min']} Min."
            if route:
                head += f" · {route}"
            lines.append(head)
            sub = []
            if r.get("planned"):
                sub.append(f"🕐 planmäßig {r['planned']} Uhr")
            if r.get("station"):
                sub.append(f"📍 {r['station']}")
            if sub:
                lines.append("   " + " · ".join(sub))
            if r.get("reason"):
                lines.append(f"   ℹ️ {r['reason']}")
        lines.append("")
    lines.append("📸 Quelle: Transitous/MOTIS (offene Echtzeitdaten)")
    return "\n".join(lines).strip()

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
    for name in STATIONS + AUSLAND_STATIONS:
        ausland = name in AUSLAND_STATIONS
        try:
            sid = cache.get(name)
            if not sid:
                res = get("/v1/geocode", {"text": name, "type": "STOP"})
                cand = [r for r in res if set(r.get("modes") or []) &
                        {"HIGHSPEED_RAIL", "LONG_DISTANCE"}]
                if not cand: raise ValueError("kein Fernverkehrstreffer")
                sid = cache[name] = cand[0]["id"]
                time.sleep(0.3)
            data = get("/v6/stoptimes", {"stopId": sid, "n": 100, "mode": MODES,
                                         "withAlerts": "true"})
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
            mode = st.get("mode") or ""
            # Klaus 24.12.2026 22:37 CET: S-Bahn-Ausfaelle UND
            # S-Bahn-Verspaetungen ab +30 Min. in den Bahn.Ticker;
            # Fern-/Regionalverkehr wie bisher >30 Min.
            if not cancelled and delay <= args.threshold and \
                    not (mode == "SUBURBAN" and delay >= 30):
                continue
            category = "Fernverkehr" if mode in FERN_MODES else "Regionalverkehr"
            if ausland:
                # Nur Fernzuege mit deutschem Ziel (Klaus 25.12.2026).
                ziel = ((st.get("tripTo") or {}).get("name")
                        or st.get("headsign") or "").lower()
                if category != "Fernverkehr" or not any(
                        z in ziel for z in DE_ZIELE):
                    continue
            train = st.get("displayName") or st.get("tripShortName") or "Zug"
            sched = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            # Betriebstag aus tripId (YYYYMMDD_...) – verhindert Doppel bei Mitternacht
            tid = str(st.get("tripId") or "")
            date = (f"{tid[:4]}-{tid[4:6]}-{tid[6:8]}" if tid[:8].isdigit()
                    else sched.astimezone(BERLIN).date().isoformat() if sched else "?")
            planned_hm = sched.astimezone(BERLIN).strftime("%H:%M") if sched else "?"
            # Regionalzug-Namen (RE 5) wiederholen sich taeglich mehrfach:
            # Planzeit+Ziel in den Key; Fernzug-Nummern sind je Tag eindeutig.
            key = (f"{train}|{date}" if category == "Fernverkehr"
                   else f"{train}|{date}|{planned_hm}|{st.get('headsign') or ''}")
            reason = "; ".join(alerts_of(st))[:300] or None
            kat_rang, kat_label = zugkategorie(train, category, mode)
            rec = {"key": key, "train": train, "date": date, "delay_min": delay,
                   "category": category, "zugkategorie": kat_label,
                   "kategorie_rang": kat_rang,
                   "mode": mode, "cancelled": cancelled,
                   "disruption": bool(reason and any(
                       w in reason.lower() for w in STOERUNG_WORTE)),
                   "station": p.get("name") or name,
                   "from": (st.get("tripFrom") or {}).get("name"),
                   "to": (st.get("tripTo") or {}).get("name") or st.get("headsign"),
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
        # Klaus 25.12.2026 01:30 CET: Schwellenueberschreitung (30/60 Min.)
        # erneut melden, auch wenn die Verschlechterung <15 Min. ist
        # (S3 +26 -> +31 Min. darf nicht unterdrueckt werden).
        if args.dry_run or args.all or not prev or rec["delay_min"] >= prev.get("delay_min", 0) + 15 \
                or any(prev.get("delay_min", 0) < s <= rec["delay_min"]
                       for s in (30, 60)) \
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
                      "stations_total": len(STATIONS) + len(AUSLAND_STATIONS), "errors": errors,
                      "threshold_min": args.threshold,
                      "found_total": len(found), "sortierung": SORTIERUNG,
                      "candidates": candidates,
                      "candidates_text": format_post(candidates),
                      "post_text": format_post(sorted(found.values(), key=sort_key)),
                      "all_found": sorted(found.values(), key=sort_key)},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

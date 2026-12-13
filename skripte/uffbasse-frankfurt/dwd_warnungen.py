#!/usr/bin/env python3
"""DWD-Warnungen direkt (Deutscher Wetterdienst), kein Key.

Betreiber 12.12.2026 10:58 CET: "DWD und UWZ" als APIs gewählt.
Quelle: https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json
(JSONP warnWetter.loadWarnings(...), Warnungen je Warnzelle/Kreis).
Warnzellen-ID = "10" + 5-stellige Kreis-AGS + "000"
(z. B. Frankfurt 06412 -> 106412000, Berlin 11000 -> 111000000).

Regionen: Rhein-Main-Kern + Nachbarkreise + Berlin (siehe REGIONS).
Relevant: level >= 2 (ab markanter Wetterwarnung) und verkehrsrelevantes
Ereignis (Glätte/Glatteis/Schnee/Sturm/Orkan/Stark-/Dauerregen/Gewitter/
Hagel/Nebel). Frost/Hitze nur ab level >= 3. --all gibt alles aus.
Dedup-ID: zelle|event|level|start|end (Verlängerung/Stufenwechsel = neu).
Dedup gegen NINA/Bright Sky macht der Monitor (reichste Info, keine
Doppelposts); hier nur Normalisierung.

Nutzung: python3 dwd_warnungen.py [--all] [--cells 106412000,...]
Ausgabe: JSON {ok, checked_at, source, regions[], count, relevant_count,
warnings[]: dedup_id, cell, region, region_name, state, event, headline,
level, type, start, end, description, instruction, altitude_start,
altitude_end, relevant, source_label}
"""
import argparse, json, re, sys, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

URL = "https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
BERLIN = ZoneInfo("Europe/Berlin")

# (Name, Warnzelle, Gebiet: rhein-main|berlin)
REGIONS = [
    ("Frankfurt am Main", "106412000", "rhein-main"),
    ("Wiesbaden", "106414000", "rhein-main"),
    ("Darmstadt", "106411000", "rhein-main"),
    ("Offenbach am Main", "106413000", "rhein-main"),
    ("Hanau (Main-Kinzig-Kreis)", "106435000", "rhein-main"),
    ("Mainz", "107315000", "rhein-main"),
    ("Kreis Groß-Gerau", "106433000", "rhein-main"),
    ("Landkreis Darmstadt-Dieburg", "106432000", "rhein-main"),
    ("Hochtaunuskreis", "106434000", "rhein-main"),
    ("Main-Taunus-Kreis", "106436000", "rhein-main"),
    ("Rheingau-Taunus-Kreis", "106439000", "rhein-main"),
    ("Wetteraukreis", "106440000", "rhein-main"),
    ("Kreis Offenbach", "106438000", "rhein-main"),
    ("Landkreis Mainz-Bingen", "107339000", "rhein-main"),
    ("Berlin", "111000000", "berlin"),
]

RELEVANT_EVENTS = ("GLÄTTE", "GLATTEIS", "SCHNEE", "STURM", "ORKAN",
                   "STARKREGEN", "DAUERREGEN", "REGEN", "GEWITTER",
                   "HAGEL", "NEBEL", "WINDBÖEN", "BÖEN")
WEAK_EVENTS = ("FROST", "HITZE")  # nur ab level >= 3


def relevant(w):
    event = (w.get("event") or "").upper()
    level = w.get("level") or 0
    if level < 2:
        return False
    if any(k in event for k in WEAK_EVENTS):
        return level >= 3
    return any(k in event for k in RELEVANT_EVENTS)


def iso(ms):
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, BERLIN).isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true",
                    help="auch nicht relevante Warnungen ausgeben")
    ap.add_argument("--cells", help="Warnzellen kommagetrennt statt Standard")
    args = ap.parse_args()

    regions = REGIONS
    if args.cells:
        wanted = [c.strip() for c in args.cells.split(",") if c.strip()]
        by_cell = {c: (n, g) for n, c, g in REGIONS}
        regions = [(by_cell.get(c, (c, "rhein-main"))[0], c,
                    by_cell.get(c, (c, "rhein-main"))[1]) for c in wanted]

    try:
        req = urllib.request.Request(URL, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read().decode("utf-8", "replace")
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e), "source": "dwd"},
                         ensure_ascii=False))
        return 1

    m = re.match(r"\s*warnWetter\.loadWarnings\((.*)\);?\s*$", raw, re.S)
    try:
        data = json.loads(m.group(1) if m else raw)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"parse: {e}",
                          "source": "dwd"}, ensure_ascii=False))
        return 1

    all_warnings = data.get("warnings") or {}
    out = []
    for name, cell, gebiet in regions:
        for w in all_warnings.get(cell) or []:
            rel = relevant(w)
            if not rel and not args.all:
                continue
            out.append({
                "dedup_id": "|".join(str(x) for x in (
                    cell, w.get("event"), w.get("level"),
                    w.get("start"), w.get("end"))),
                "cell": cell, "region": name, "gebiet": gebiet,
                "region_name": w.get("regionName"),
                "state": w.get("state"), "event": w.get("event"),
                "headline": w.get("headline"), "level": w.get("level"),
                "type": w.get("type"),
                "start": iso(w.get("start")), "end": iso(w.get("end")),
                "description": w.get("description"),
                "instruction": w.get("instruction"),
                "altitude_start": w.get("altitudeStart"),
                "altitude_end": w.get("altitudeEnd"),
                "relevant": rel, "source_label": "DWD",
            })
    out.sort(key=lambda x: (x["gebiet"], -(x["level"] or 0), x["region"]))
    print(json.dumps({
        "ok": True,
        "checked_at": datetime.now(BERLIN).isoformat(),
        "feed_time": iso(data.get("time")),
        "source": "dwd",
        "regions": [n for n, _, _ in regions],
        "count": len(out),
        "relevant_count": sum(1 for w in out if w["relevant"]),
        "warnings": out,
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

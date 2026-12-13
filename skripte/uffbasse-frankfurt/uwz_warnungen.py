#!/usr/bin/env python3
"""UWZ – Unwetterzentrale (MeteoGroup/DTN), kein Key.

Betreiber 12.12.2026 10:58 CET: "DWD und UWZ" als APIs gewählt.
Stand 12.12.2026: unwetterzentrale.de leitet auf weatherzone.com/de/warnings
weiter; die Webseite lädt Warnungen erst per JavaScript nach und ist per
Textabruf nicht lesbar (nur Überschriften). Der langjährig öffentliche
AlertsPro-Feed der MeteoGroup antwortet dagegen ohne Schlüssel:
  GET https://feed.alertspro.meteogroup.com/AlertsPro/AlertsProPollService.php
      ?method=getWarning&language=de&areaID=UWZDE<PLZ>
  GET ...?method=lookupCoord&lat=..&lon=..  (PLZ-Gebiet zu Koordinaten)
Geprüft 12.12.2026: lookupCoord liefert UWZDE60311 (Frankfurt) /
UWZDE10178 (Berlin); getWarning lieferte für Rhein-Main, Berlin, Siegen
und Vogelsberg leere results[] (keine UWZ-Warnung; DWD-Glätte gelb löst
bei UWZ keine Warnung aus). Keine Umgehung, kein Login, kein Key.

PLZ-Gebiete: Frankfurt, Wiesbaden, Mainz, Darmstadt, Hanau, Offenbach,
Berlin. Relevanz: uwzLevel >= 3 (orange) oder levelName mit warn_orange/
warn_red; Vorwarnungen (gelb/forewarn) nur mit --all. Verkehrstypen:
Sturm/Orkan, Schneefall, Regen, Gewitter, Glätte, Glatteisregen.
Dedup-ID: payload.id bzw. area|type|level|start|end.
Dedup gegen DWD/NINA macht der Monitor (gleiche Warnung nicht doppelt,
reichste Info, Quelle "UWZ").

Nutzung: python3 uwz_warnungen.py [--all] [--plz 60311,10115]
Ausgabe: JSON {ok, checked_at, source, areas[], count, relevant_count,
warnings[]: dedup_id, area_id, region, gebiet, event, headline, level,
level_name, start, end, description, relevant, source_label}
"""
import argparse, json, sys, urllib.parse, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

BASE = "https://feed.alertspro.meteogroup.com/AlertsPro/AlertsProPollService.php"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
BERLIN = ZoneInfo("Europe/Berlin")

# (Name, PLZ, Gebiet: rhein-main|berlin)
AREAS = [
    ("Frankfurt am Main", "60311", "rhein-main"),
    ("Wiesbaden", "65183", "rhein-main"),
    ("Mainz", "55116", "rhein-main"),
    ("Darmstadt", "64283", "rhein-main"),
    ("Hanau", "63450", "rhein-main"),
    ("Offenbach am Main", "63065", "rhein-main"),
    ("Berlin", "10115", "berlin"),
]

# UWZ-Typen (FHEM 77_UWZ): 2 Sturm/Orkan, 3 Schneefall, 4 Regen,
# 5 Extremfrost, 6 Waldbrand, 7 Gewitter, 8 Glätte, 9 Hitze,
# 10 Glatteisregen, 11 Bodenfrost
TYPE_NAMES = {1: "Unwetter", 2: "Sturm/Orkan", 3: "Schneefall",
              4: "Regen", 5: "Extremfrost", 6: "Waldbrandgefahr",
              7: "Gewitter", 8: "Glätte", 9: "Hitze",
              10: "Glatteisregen", 11: "Bodenfrost"}
TRAFFIC_TYPES = {2, 3, 4, 7, 8, 10}


def iso(ts):
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), BERLIN).isoformat()
    except Exception:
        return str(ts)


def fetch(plz):
    q = urllib.parse.urlencode({"method": "getWarning", "language": "de",
                                "areaID": "UWZDE" + plz})
    req = urllib.request.Request(BASE + "?" + q, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def normalize(result, name, plz, gebiet):
    p = result.get("payload") or result
    level = p.get("uwzLevel")
    if level is None:
        level = p.get("level")
    level_name = p.get("levelName") or ""
    wtype = p.get("type")
    try:
        wtype = int(wtype)
    except Exception:
        pass
    short = ((p.get("translationsShortText") or {}).get("DE")
             or p.get("shortText") or "")
    long = ((p.get("translationsLongText") or {}).get("DE")
            or p.get("longText") or "")
    start = p.get("start") or p.get("startTime")
    end = p.get("end") or p.get("endTime")
    relevant = (
        (isinstance(level, (int, float)) and level >= 3
         or "warn_orange" in level_name or "warn_red" in level_name
         or "warn_violet" in level_name)
        and (wtype in TRAFFIC_TYPES or wtype is None))
    return {
        "dedup_id": str(p.get("id") or "|".join(str(x) for x in (
            "UWZDE" + plz, wtype, level, start, end))),
        "area_id": result.get("areaID") or ("UWZDE" + plz),
        "region": name, "gebiet": gebiet,
        "event": TYPE_NAMES.get(wtype, "Unwetter"),
        "headline": short or TYPE_NAMES.get(wtype, "Unwetterwarnung"),
        "level": level, "level_name": level_name,
        "start": iso(start), "end": iso(end),
        "description": long, "relevant": bool(relevant),
        "source_label": "UWZ (Unwetterzentrale)",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true",
                    help="auch Vorwarnungen/nicht relevante ausgeben")
    ap.add_argument("--plz", help="PLZ kommagetrennt statt Standard")
    args = ap.parse_args()

    areas = AREAS
    if args.plz:
        wanted = [p.strip() for p in args.plz.split(",") if p.strip()]
        by_plz = {p: (n, g) for n, p, g in AREAS}
        areas = [(by_plz.get(p, (p, "rhein-main"))[0], p,
                  by_plz.get(p, (p, "rhein-main"))[1]) for p in wanted]

    out, errors = [], []
    for name, plz, gebiet in areas:
        try:
            data = fetch(plz)
        except Exception as e:
            errors.append({"region": name, "plz": plz, "error": str(e)})
            continue
        for result in data.get("results") or []:
            w = normalize(result, name, plz, gebiet)
            if w["relevant"] or args.all:
                out.append(w)
    print(json.dumps({
        "ok": not errors or bool(out),
        "checked_at": datetime.now(BERLIN).isoformat(),
        "source": "uwz",
        "areas": [n for n, _, _ in areas],
        "count": len(out),
        "relevant_count": sum(1 for w in out if w["relevant"]),
        "warnings": out,
        "errors": errors,
    }, ensure_ascii=False, indent=1))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())

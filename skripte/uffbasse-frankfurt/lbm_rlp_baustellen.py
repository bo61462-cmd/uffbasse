#!/usr/bin/env python3
"""Baustellen/Sperrungen Rheinland-Pfalz (LBM / Mobilitätsatlas), kein Key.

Betreiber-Foto 12.12.2026 13:04 CET: open.rlp.de Datensatz "Bundesstraßen"
(Landesbetrieb Mobilität RLP) – das ist nur statisches Straßennetz
(WMS/WFS GeoPortal, letzte Änderung 06.12.2023), keine Sperrungen.
Nützliche Live-Quelle stattdessen: WFS "Baustellen in Rheinland-Pfalz"
des Mobilitätsatlas (BaustellenInfo digital / SperrInfoSys -> Mobilithek
-> WFS, Aktualisierung alle 10 Minuten, Quelle baustelleninfo.rlp.de).
Endpoint: https://maps.mobilitaetsatlas.de/geoserver/ows
Layer mwvlw:baustelle (Punkte), Ausgabe application/json.

Filter (Uffbasse-Relevanz, sonst Flut: ca. 460 aktive im Gebiet):
nur Vollsperrung (typ G) und Sperrung einer Fahrtrichtung (typ F),
nur B/L/K-Straßen (strasse z. B. "B9", "L228", "K16"; "G" =
Gemeindestraße wird verworfen), keine Autobahn GmbH (läuft über
Autobahn-API), aktiv oder Beginn in <=48 h, Ende nicht vorbei.
Regionen per Koordinaten-Box (Näherung): mainz, rhein-nahe,
rhein-lahn, hunsrueck, westerwald. Ort steht oft nur in beschreibung;
keinen Ort raten – Monitor prüft Ortsname gegen Gruppengebiet und
überspringt klar außerhalb liegende (Pfalz/Mosel).
Dedup-ID: Feature-ID (neue Bauphase = neue ID). Bestand beim Einbau
12.12.2026 still als gesehen geseedet (state.seen_lbm_rlp[]).

Nutzung: python3 lbm_rlp_baustellen.py [--all]
Ausgabe: JSON {ok, checked_at, source, count, baustellen[]: dedup_id,
region, strasse, art, sperrungstyp, von, bis, version, beschreibung,
quelle, lat, lon, source_label}
"""
import argparse, json, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE = "https://maps.mobilitaetsatlas.de/geoserver/ows"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
BERLIN = ZoneInfo("Europe/Berlin")
BBOX = "7.0,49.5,8.5,50.7,EPSG:4326"


def region(lon, lat):
    if 49.85 <= lat <= 50.05 and 8.05 <= lon <= 8.35:
        return "mainz"
    if 50.35 <= lat <= 50.70 and 7.65 <= lon <= 8.10:
        return "westerwald"
    if 50.20 <= lat <= 50.45 and 7.65 <= lon <= 8.05:
        return "rhein-lahn"
    if 49.85 <= lat <= 50.25 and 7.15 <= lon <= 7.75:
        return "hunsrueck"
    if 49.50 <= lat <= 50.05 and 7.0 <= lon <= 8.45:
        return "rhein-nahe"
    return None


def parse(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def iso(dt):
    return dt.astimezone(BERLIN).isoformat() if dt else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true",
                    help="auch halbseitige/Einschränkungen (typ B/C/N)")
    args = ap.parse_args()

    params = dict(service="WFS", version="2.0.0", request="GetFeature",
                  typeNames="mwvlw:baustelle",
                  outputFormat="application/json",
                  srsName="EPSG:4326", bbox=BBOX)
    url = BASE + "?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e),
                          "source": "lbm-rlp"}, ensure_ascii=False))
        return 1

    now = datetime.now(timezone.utc)
    out = []
    for f in data.get("features") or []:
        p = f.get("properties") or {}
        coords = (f.get("geometry") or {}).get("coordinates") or [None, None]
        lon, lat = coords[0], coords[1]
        if lon is None or lat is None:
            continue
        von, bis = parse(p.get("von")), parse(p.get("bis"))
        if not von or not bis or bis < now or von > now + timedelta(hours=48):
            continue
        if not args.all and p.get("typ") not in ("G", "F"):
            continue
        if not re.match(r"^[BLK]\s?\d", p.get("strasse") or ""):
            continue
        if p.get("quelle") == "Autobahn GmbH":
            continue
        reg = region(lon, lat)
        if not reg:
            continue
        out.append({
            "dedup_id": f.get("id"),
            "region": reg,
            "strasse": p.get("strasse"),
            "art": p.get("art_der_arbeiten"),
            "typ": p.get("typ"),
            "sperrungstyp": p.get("sperrungstyp"),
            "von": iso(von), "bis": iso(bis),
            "version": iso(parse(p.get("version"))),
            "beschreibung": p.get("beschreibung"),
            "quelle": p.get("quelle"),
            "lat": lat, "lon": lon,
            "source_label": "Landesbetrieb Mobilität Rheinland-Pfalz",
        })
    out.sort(key=lambda x: (x["region"], x["strasse"] or "", x["von"] or ""))
    print(json.dumps({
        "ok": True,
        "checked_at": datetime.now(BERLIN).isoformat(),
        "source": "lbm-rlp",
        "count": len(out),
        "baustellen": out,
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

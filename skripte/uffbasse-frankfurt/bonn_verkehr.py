#!/usr/bin/env python3
"""Bonn Straßenverkehrslage Realtime (keylos, Betreiber-Foto 12.12.2026).

Quelle: Open.NRW / Offene Daten Bonn, Datensatz "Straßenverkehrslage
Realtime" (ckan.open.nrw.de/dataset/strassenverkehrslage-realtime-bn),
GeoJSON https://stadtplan.bonn.de/geojson?Thema=19584&koordsys=4326
(CC0/CC-BY, Namensnennung: Bundesstadt Bonn, Amt 66, opendata.bonn.de).
Verkehrslage auf den drei Rheinbrücken + Hauptverkehrsstraßen, alle
5 Min. aktualisiert. KEIN API-Key nötig.

Stand 12.12.2026: stadtplan.bonn.de liefert nur "{}" (leer, sehr langsam)
- Dienst offenbar gestört/abgeschaltet (Sicherheitslücke seit 04.11.2026
laut Katalog-Hinweis). Helper meldet das ehrlich als features=0 und wird
stündlich vom Monitor erneut geprüft; sobald Daten zurück sind, greift
der Filter automatisch.

Filter (Anti-Flut): nur Segmente mit Stau/Staugefahr/stockend/gesperrt/
Unfall im Statustext oder gemessener Geschwindigkeit <= --max-speed.
Dedup im Monitor ueber state.seen_bonn_verkehr[] (id = Segment+Status);
beim ersten Lauf mit Daten Bestand als gesehen saeen, nur neue
Verschlechterungen posten (AUFPASSEN Koeln/Aachen/Bonn).

Aufruf: python3 bonn_verkehr.py [--max-speed 15] [--all]
Ausgabe: JSON {ok, features, reports:[{id, street, section, status,
speed, text, source}], note}
"""
import argparse, hashlib, json, re, sys, urllib.request

URL = "https://stadtplan.bonn.de/geojson?Thema=19584&koordsys=4326"
SEVERE = ("stau", "stockend", "gesperrt", "sperrung", "unfall",
          "zaehfliessend", "zähfließend", "gefahr")
NAME_KEYS = ("strasse", "straße", "name", "bezeichnung", "abschnitt",
             "von", "bis", "richtung", "ort", "lage", "bruecke", "brücke")
STATUS_KEYS = ("verkehrslage", "status", "lage", "zustand", "klasse",
               "beschreibung", "text", "meldung")


def pick(props, keys):
    out = {}
    for k, v in props.items():
        if any(s in k.lower() for s in keys) and v not in (None, ""):
            out[k] = v
    return out


def speed_of(props):
    for k, v in props.items():
        if any(s in k.lower() for s in ("geschwindigkeit", "speed", "tempo")):
            m = re.search(r"\d+(?:[.,]\d+)?", str(v))
            if m:
                return float(m.group(0).replace(",", "."))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-speed", type=float, default=15)
    ap.add_argument("--all", action="store_true", help="alle Segmente (Debug)")
    args = ap.parse_args()
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "Uffbasse-Monitor/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e), "reports": []},
                         ensure_ascii=False))
        return 1
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        try:
            data = json.loads(raw.decode("iso-8859-15", errors="replace"))
        except Exception as e:
            print(json.dumps({"ok": False, "error": f"JSON: {e}", "reports": []},
                             ensure_ascii=False))
            return 1
    feats = data.get("features") or []
    reports = []
    for f in feats:
        props = f.get("properties") or {}
        if not props:
            continue
        text_all = " ".join(str(v) for v in props.values())
        low = text_all.lower()
        speed = speed_of(props)
        severe = any(k in low for k in SEVERE)
        slow = speed is not None and speed <= args.max_speed
        if not (args.all or severe or slow):
            continue
        names = pick(props, NAME_KEYS)
        status = pick(props, STATUS_KEYS)
        street = str(names.get("strasse") or names.get("straße")
                     or names.get("name") or names.get("bezeichnung") or "Bonn")
        section = " – ".join(str(v) for k, v in names.items()
                              if k.lower() in ("von", "bis", "abschnitt", "richtung"))
        status_text = "; ".join(f"{k}: {v}" for k, v in status.items())[:300]
        rid = hashlib.sha1(f"{street}|{section}|{status_text}".encode()).hexdigest()[:16]
        reports.append({
            "id": f"bonn-{rid}", "city": "Bonn", "street": street,
            "section": section, "status": status_text, "speed": speed,
            "text": text_all[:400],
            "source": "Bundesstadt Bonn, Amt 66 (opendata.bonn.de)",
        })
    note = None
    if not feats:
        note = ("GeoJSON leer ({}): stadtplan.bonn.de liefert aktuell keine "
                "Daten, Dienst gestoert/abgeschaltet - naechster Stundenlauf "
                "prueft erneut.")
    print(json.dumps({"ok": True, "features": len(feats), "reports": reports,
                      "note": note}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

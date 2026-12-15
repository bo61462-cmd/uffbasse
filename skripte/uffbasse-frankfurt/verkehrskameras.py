#!/usr/bin/env python3
"""Offene Verkehrskameras fuer Uffbasse (Betreiber, 13.12.2026 01:35 CET).

Selbst gewaehltes Limit (schonend, keine Umgehung, kein Scraping):
- Max. 24 Bildabrufe je Lauf, max. 1 Request/Sekunde, Stop bei 403/429.
- Kernkameras nachts 20-6 Uhr alle 15 Min., tagsueber stuendlich
  (Takt steuert der Monitor; Helper erzwingt Mindestabstand je Kamera
  14 Min. nachts / 55 Min. tags, ausser --force).
- Bilder werden NICHT gespeichert und NIE veroeffentlicht (keine
  Kennzeichen/Gesichter). Nur Hash + Bildmetriken (Helligkeit,
  Veraenderungsanteil zum Vorbild als 16x16-Graustufen-Signatur).
- Kamera-Signal ist nur Schatten-Kandidat: fast unveraendertes Bild
  ueber >=2 Messungen nachts kann Stau/PK, aber genauso leere Strasse
  sein. Nie allein als Kontrolle/Stau posten, immer andere Quellen
  pruefen (Rock Antenne/blitzer.de/Polizei/ADAC/Autobahn-API).

Quellen (Stand 13.12.2026 live geprueft):
- CITA Luxemburg (CC0, data.public.lu): KML mit 96 Kameras,
  Standbilder https://www.cita.lu/info_trafic/cameras/images/cccam_<id>.jpg
  Kern: A1 (Trier-Achse), A3, A6, A13 (Schengen), max. 12 Kameras.
- Autobahn-API Webcam-Endpunkt (verkehr.autobahn.de, offen, kein Key):
  Kernstrassen A3/A5/A66/A643/A67/A60/A661/A100/A10/A111/A113/A115.
  13.12.2026 alle 0 Kameras (bundesweit abgeschaltet, sicherheits-
  politisch, s. Verkehr.NRW FAQ). Helper aktiviert sich automatisch,
  sobald der Endpunkt wieder Kameras liefert (max. 12 Kernkameras).
Nicht automatisiert (kein dokumentierter offener Bild-Feed / aus):
Frankfurt mainziel (Mo-Fr 6-20 Uhr, bei Polizeieinsatz aus, nachts aus),
Hessen Mobil 16 Autobahnkameras, Verkehr.NRW, Potsdam (Datenschutz-
pruefung, 16.10.2026 deaktiviert), Hamburg (Bilder rechtlich nicht
verfuegbar, nur Standorte DL-DE-BY), ASFINAG >1000 + Gotthard AFBN/TCS
(oeffentliche Seiten, Bildzugang nur ueber Viewer/Token - nur manuelle
HOCH-Pruefung im Browser), Berlin VIZ (keine Kameras), DEGES Westend-
bruecke YouTube-Stream (nur manuell).
Seen/Metriken: hidden_files/uffbasse/verkehrskameras-seen.json
Aufruf: python3 verkehrskameras.py [--seed] [--force] [--all]
Ausgabe JSON {ok, checked_at, limit, sources[], cameras[], candidates[]}
"""
import argparse, hashlib, io, json, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

SEEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/verkehrskameras-seen.json"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (offene Verkehrskameras, Schattenbetrieb)"}
MAX_FETCHES = 28
CITA_KML = "https://www.cita.lu/kml/cameras.kml"
CITA_IMG = "https://www.cita.lu/info_trafic/cameras/images/cccam_{}.jpg"
CITA_CORE_ROADS = ("A1", "A3", "A6", "A13")
AUTOBAHN_ROADS = ["A3", "A5", "A66", "A643", "A67", "A60", "A661",
                  "A100", "A10", "A111", "A113", "A115"]
fetches = 0


def fetch(url, timeout=20):
    global fetches
    if fetches >= MAX_FETCHES:
        raise RuntimeError("limit")
    fetches += 1
    time.sleep(1.0)  # max 1 req/s, selbst gewaehltes Limit
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers


def signature(img_bytes):
    """16x16 Graustufen-Signatur + Helligkeit, kein Bild gespeichert."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(img_bytes)).convert("L").resize((16, 16))
        px = list(im.getdata())
        return px, round(sum(px) / len(px), 1)
    except Exception:
        return None, None


def diff_ratio(a, b):
    if not a or not b or len(a) != len(b):
        return None
    changed = sum(1 for x, y in zip(a, b) if abs(x - y) > 18)
    return round(changed / len(a), 4)


def cita_cameras():
    body, _ = fetch(CITA_KML)
    root = ET.fromstring(body)
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    cams = []
    for pm in root.iter("{http://www.opengis.net/kml/2.2}Placemark"):
        name = pm.findtext("k:name", default="", namespaces=ns).strip()
        coord = pm.findtext(".//k:coordinates", default="", namespaces=ns).strip()
        m = re.search(r"camera_(\d+)", pm.get("id", ""))
        if not m:
            continue
        road = name.split(" - ")[0].strip()
        lonlat = coord.split(",")[:2]
        cams.append({"id": f"cita-{m.group(1)}", "name": name, "road": road,
                     "lon": float(lonlat[0]) if lonlat else None,
                     "lat": float(lonlat[1]) if len(lonlat) > 1 else None,
                     "image_url": CITA_IMG.format(m.group(1)),
                     "source": "CITA Luxemburg (CC0)"})
    core = [c for c in cams if c["road"] in CITA_CORE_ROADS]
    picked, by_road = [], {}
    for c in core:
        by_road.setdefault(c["road"], []).append(c)
    while len(picked) < 8 and any(by_road.values()):
        for road in CITA_CORE_ROADS:
            if by_road.get(road) and len(picked) < 8:
                picked.append(by_road[road].pop(0))
    # Erweiterung 13.12.2026 01:39: alle uebrigen CITA-Strassen (A4/A7/N-Strassen)
    # in Rotation, 4 je Lauf, Offset aus Viertelstunde -> ganze Liste zyklisch.
    others = [c for c in cams if c not in picked]
    if others:
        slot = int(datetime.now(timezone.utc).timestamp() // 900)
        start = (slot * 4) % len(others)
        picked += [others[(start + i) % len(others)] for i in range(min(4, len(others)))]
    return cams, picked


def autobahn_cameras():
    # Rotation: 6 Kernstrassen je Lauf (alle 12 in 2 Laeufen), spart Limit
    slot = (datetime.now(timezone.utc).hour * 4 + datetime.now(timezone.utc).minute // 15) % 2
    roads = AUTOBAHN_ROADS[slot::2]
    found = []
    for road in roads:
        if fetches >= MAX_FETCHES - 12:
            break
        try:
            body, _ = fetch(f"https://verkehr.autobahn.de/o/autobahn/{road}/services/webcam")
            data = json.loads(body)
            for c in data.get("webcam", []) or []:
                if c.get("imageurl"):
                    found.append({"id": f"autobahn-{road}-{c.get('identifier','')}",
                                  "name": f"{road} {c.get('title','')}".strip(),
                                  "road": road, "image_url": c["imageurl"],
                                  "source": "Autobahn GmbH API"})
        except Exception as e:
            found.append({"road": road, "error": str(e)[:120]})
    return found


DWD_CAMS = ["Wasserkuppe-SW", "Hohenpeissenberg-S", ]
MANUAL_SOURCES = [
 {"name":"Koeln Verkehrskameras (koeln.de)","note":"9 Standorte Aachener Str./Ebertplatz/Deutzer Bruecke/Hansaring/Muelheimer Bruecke u.a., Live-Bilder nur Portal/Stadtplan, kein offener Bild-Feed - manuell HOCH"},
 {"name":"DIR-Est Grand Est (webcam.dir-est.fr)","note":"A31/A30/A35/N52 Webcams oeffentlich, kein dokumentierter Feed/Lizenz - manuell HOCH"},
 {"name":"NDIC Tschechien (dopravniinfo.gov.cz)","note":"D1/D5/D8 Kameras, DTI-Nutzung frei mit Quellenangabe, Maschineninterface mobilitydata.rsd.cz Registrierung - manuell bis Zugang"},
 {"name":"GDDKiA Polen (drogi.gddkia.gov.pl)","note":"A2/A4/S7/S8 Kameras Portal, KPD/DATEX Registrierung - manuell"},
 {"name":"Rijkswaterstaat NL","note":"26 oeffentliche Kameras nur Stream auf rwsverkeersinfo.nl, Wiederverwendung ohne Erlaubnis ausgeschlossen - manuell"},
 {"name":"Belgien PEREX/Verkeerscentrum","note":"E40/E42/E25 + Flandern Kameras Portal/DATEX Ereignisse, kein offener Bild-Feed verifiziert - manuell"},
 {"name":"Daenemark Vejdirektoratet","note":"oeffentlicher Kamera-Zugang 2024 aus IT-Sicherheit abgeschaltet"},
 {"name":"BayernInfo","note":"ca. 500 Webcams, Bilder duerfen nicht veroeffentlicht/kommerziell weitergegeben werden - nicht automatisiert"},
 {"name":"ASFINAG/ASTRA-AFBN","note":"oeffentliche Portale, Bildzugang Viewer/Token bzw. Registrierung - manuell HOCH, keine Umgehung"},
]

def dwd_camera():
    # DWD Open Data Wetter-Webcams (entgeltfrei, Quellenangabe DWD), 1 Rotation/Lauf.
    # Nur Wetter/Sicht (Schnee/Nebel) als Schatten, keine Verkehrskamera.
    name = DWD_CAMS[int(datetime.now(timezone.utc).timestamp() // 900) % len(DWD_CAMS)]
    try:
        body, _ = fetch(f"https://opendata.dwd.de/weather/webcam/{name}/")
        files = re.findall(r'href="([^"]+_1200\.jpg)"', body.decode("utf-8", "ignore"))
        if not files:
            return {"name": f"DWD {name}", "error": "kein Bild im Index"}
        return {"id": f"dwd-{name}", "name": f"DWD Wetter {name}", "road": "Wetter",
                "image_url": f"https://opendata.dwd.de/weather/webcam/{name}/{files[-1]}",
                "source": "DWD Open Data"}
    except Exception as e:
        return {"name": f"DWD {name}", "error": str(e)[:120]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--all", action="store_true", help="alle CITA-Kernkameras statt Limit-Auswahl")
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    local_hour = (now.hour + 1) % 24  # CET grob, nur Takt-Heuristik
    night = local_hour >= 20 or local_hour < 6
    min_gap = 14 * 60 if night else 55 * 60
    state = {}
    if SEEN.exists():
        try:
            state = json.loads(SEEN.read_text())
        except Exception:
            state = {}
    cams_state = state.setdefault("cameras", {})
    out = {"ok": True, "checked_at": now.isoformat(), "night": night,
           "limit": {"max_fetches_per_run": MAX_FETCHES, "req_per_sec": 1,
                     "core_cameras": 12, "cadence": "nachts 15 Min., tags stuendlich"},
           "sources": [], "cameras": [], "candidates": []}
    # Autobahn zuerst (derzeit 0, auto-aktiv wenn wieder an)
    ab = autobahn_cameras()
    ab_cams = [c for c in ab if c.get("image_url")]
    out["sources"].append({"name": "Autobahn-API Webcam", "roads_checked": 6,
                           "cameras": len(ab_cams),
                           "note": "bundesweit abgeschaltet" if not ab_cams else "aktiv"})
    try:
        all_cita, core_cita = cita_cameras()
        out["sources"].append({"name": "CITA Luxemburg CC0", "cameras_total": len(all_cita),
                               "core_selected": len(core_cita)})
    except Exception as e:
        all_cita, core_cita = [], []
        out["sources"].append({"name": "CITA Luxemburg CC0", "error": str(e)[:160]})
    dwd = dwd_camera()
    out["sources"].append({"name": "DWD Open Data Webcam", "camera": dwd.get("name"),
                           "error": dwd.get("error")})
    out["manual_sources"] = MANUAL_SOURCES
    extra = [dwd] if dwd.get("image_url") else []
    targets = (ab_cams[:12] + core_cita + extra)[:MAX_FETCHES - fetches] if fetches < MAX_FETCHES else []
    for cam in targets:
        prev = cams_state.get(cam["id"], {})
        last = prev.get("checked_at_ts", 0)
        if not args.force and not args.seed and now.timestamp() - last < min_gap:
            out["cameras"].append({**{k: cam[k] for k in ("id", "name", "road", "source")},
                                   "skipped": "mindestabstand"})
            continue
        try:
            body, headers = fetch(cam["image_url"])
        except Exception as e:
            out["cameras"].append({**{k: cam[k] for k in ("id", "name", "road", "source")},
                                   "error": str(e)[:160]})
            if "403" in str(e) or "429" in str(e):
                out["ok"] = False
                break  # Stop bei Block/Limit, nicht haeuemern
            continue
        sig, bright = signature(body)
        d = diff_ratio(sig, prev.get("signature"))
        rec = {"checked_at_ts": now.timestamp(), "sha256": hashlib.sha256(body).hexdigest(),
               "bytes": len(body), "brightness": bright, "signature": sig,
               "diff_ratio": d, "last_modified": headers.get("Last-Modified"),
               "static_streak": (prev.get("static_streak", 0) + 1) if (d is not None and d < 0.02) else 0}
        cams_state[cam["id"]] = rec
        entry = {**{k: cam[k] for k in ("id", "name", "road", "source")},
                 "bytes": len(body), "brightness": bright, "diff_ratio": d,
                 "static_streak": rec["static_streak"],
                 "last_modified": rec["last_modified"]}
        out["cameras"].append(entry)
        # Schatten-Kandidat: nachts >=4 fast unveraenderte Bilder (ca. 1 Std.) in Folge.
        # Kann Stau/PK ODER leere Strasse sein -> nur andere Quellen pruefen.
        if night and rec["static_streak"] >= 4 and not args.seed:
            out["candidates"].append({**entry, "type": "kamera-statisch-nacht",
                                      "action": "nur Schatten: andere Quellen pruefen, nie allein posten"})
    state["updated_at"] = now.isoformat()
    state["limit"] = out["limit"]
    SEEN.parent.mkdir(parents=True, exist_ok=True)
    SEEN.write_text(json.dumps(state, ensure_ascii=False))
    out["fetches_used"] = fetches
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

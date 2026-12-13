#!/usr/bin/env python3
"""Offene Verkehrsdaten ohne Zertifikat/Key fuer Uffbasse (Betreiber, 13.12.2026 01:27 CET).

Nur legitime offene Quellen/Lizenzen, kein Scraping, keine Umgehung:
- Hamburg Verkehrslage (api.hamburg.de OGC API, dl-de/by-2-0, FHH BVM):
  4 Zustandsklassen alle 5 Min. Nacht-PK-Verdacht 20-6 Uhr nur als
  Schatten-Kandidat (gestaut + Haupt-/Verbindungsstrasse, >=2 Messungen
  >=10 Min. Abstand), nie allein als Kontrolle posten. Keine Strassennamen
  im Feed, nur Koordinaten - Ort nie raten, andere Quellen pruefen.
- Hamburg Verkehrsinformationen Polizei (api.hamburg.de, dl-de/by-2-0,
  FHH Polizei Hamburg): hauptmeldungen_aktuell, Sperrung/Unfall/Stau.
- MobiData BW (api.mobidata-bw.de, ohne Zugangsdaten, dl-de/by-2-0):
  Landesmeldestelle BW Verkehrsmeldungen (TIC3) + BEMaS Baustellen GeoJSON.
- Bremen Baustellen (InfraNode-Proxy, offene Daten, Attribution im Feed).
- Muenchen Baustellen WFS GeoJSON (opendata.muenchen.de, dl-de/by-2-0,
  taeglich, naechste 4 Wochen): nur Voll-/Halbsperrung Fahrbahn,
  Beginn heute..+48 Std. (geplant, ehrliches Datum).
- LBV.SH WFS Baustelleninformationen Norddeutschland (dienste.gdi-sh.de,
  CC BY 4.0, (c) Geokompetenz/LVermGeo SH, Publikation ueber LBV.SH):
  Layer Baustellen_SH/MV/FHH/Niedersachsen (Bundesstrassen NI) +
  Verkehrsstoerungen (inkl. Unfall/Stoerung), GEOJSON offen ohne
  Zertifikat. Autobahn-Layer bewusst NICHT (Autobahn-API separat, Dedup).
- Stuttgart Baustellenkalender (opendata.stuttgart.de CKAN "baustellen",
  CC BY 4.0, Landeshauptstadt Stuttgart/Stadtmessungsamt, taeglich):
  WFS geoserver.stuttgart.de Layer im_Bau + geplant. Kein Sperrungsfeld
  im Feed - nur Treffer mit Sperrung/Unfall/Stoerung im Text zaehlen,
  keine Sperrung aus reiner Baustelle ableiten.
  LBV/Stuttgart: Bestand still seeden (--seed), danach nur neue IDs mit
  Sperrung/Unfall/Stoerung und Beginn -48 Std..+48 Std., ehrliches Datum.
Bereits separat integriert, hier NICHT doppelt: Berlin VIZ/Koeln/Hannover
(mobilithek_offen.py), InfraNode road-events (infranode_api.py), Bonn
(bonn_verkehr.py), Autobahn-API, LBM-RLP, ADAC, ASFINAG/Gotthard.
Kein offener Direkt-Feed ohne Zertifikat gefunden (Stand 13.12.2026):
Potsdam Verkehrslage (nur Mobilithek DATEX-II mit Organisation/Zertifikat),
Frankfurt/Wiesbaden/Mainz/Darmstadt Stadtgeschwindigkeit, Hessen Mobil
Echtzeit (Mobilithek), OSM hat keine Live-Verkehrsdaten (nur Netz/Tempolimit
als Referenz), kein legitimes offenes Floating-Car-Angebot (INRIX/TomTom/
Mapbox kommerziell bzw. Free-Tier mit Key).

Bestand still seeden: --seed. Danach nur neue IDs. Seen-Datei:
hidden_files/uffbasse/offene-verkehrsdaten-seen.json
Aufruf: python3 offene_verkehrsdaten.py [--seed] [--all]
Ausgabe JSON {ok, checked_at, sources[], reports[], night_candidates[]}
"""
import argparse, hashlib, json, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/offene-verkehrsdaten-seen.json"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (offene Verkehrsdaten)"}
KEYWORDS = re.compile(r"(sperr|vollsperr|unfall|stau|gefahr|geisterfahrer|falschfahrer|glätte|glatteis|umleitung)", re.I)


def fetch(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_json(url):
    return json.loads(fetch(url))


def parse_dt(v):
    if not v:
        return None
    s = str(v).strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d, %H:%M:%S", "%Y-%m-%d %H:%M",
                "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            if fmt is None:
                d = datetime.fromisoformat(s)
            else:
                d = datetime.strptime(s[:19], fmt)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def parse_range(v):
    """'2026-11-30 23:00:00 bis 2026-12-14 22:59:00' / 'von 01.07.2026 00:00 Uhr bis ...' -> (start, end)"""
    if not v:
        return None, None
    parts = re.split(r"\s+bis\s+", str(v).replace("Uhr", "").strip(), flags=re.I)
    start = parse_dt(re.sub(r"^von\s+", "", parts[0].strip(), flags=re.I))
    end = parse_dt(parts[1].strip()) if len(parts) > 1 else None
    return start, end


def first_coord(geom):
    c = (geom or {}).get("coordinates")
    while isinstance(c, list) and c and isinstance(c[0], list):
        c = c[0]
    if isinstance(c, list) and len(c) >= 2 and all(isinstance(x, (int, float)) for x in c[:2]):
        return c[1], c[0]
    return None, None


def content_id(prefix, text):
    # GmlID/OBJECTID sind Zeilennummern (instabil) - ID aus Inhalt bilden
    return prefix + hashlib.sha1(re.sub(r"\s+", " ", text or "").strip().encode()).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    state = {}
    if SEEN.exists():
        try:
            state = json.loads(SEEN.read_text())
        except Exception:
            state = {}
    seen_ids = set(state.get("seen_ids", []))
    candidates_state = state.get("night_candidates", {})
    sources, reports, current_ids, night_candidates = [], [], set(), []

    def add(rid, city, source, text, lat=None, lon=None, start=None, end=None, kind=""):
        current_ids.add(rid)
        if not args.all and rid in seen_ids:
            return
        reports.append({"id": rid, "city": city, "source": source, "kind": kind,
                        "text": re.sub(r"\s+", " ", text or "").strip()[:600],
                        "latitude": lat, "longitude": lon,
                        "start": str(start) if start else None,
                        "end": str(end) if end else None})

    # --- Hamburg Verkehrslage (Nacht-PK-Schattenkandidaten) ---
    try:
        bbox = "9.7,53.35,10.35,53.75"
        d = fetch_json(f"https://api.hamburg.de/datasets/v1/verkehrslage/collections/verkehrslage/items?f=json&limit=10000&bbox={bbox}")
        feats = d.get("features") or []
        counts = {}
        gestaut = []
        for f in feats:
            p = f.get("properties") or {}
            counts[p.get("zustandsklasse")] = counts.get(p.get("zustandsklasse"), 0) + 1
            if p.get("zustandsklasse") == "gestaut" and p.get("strassenklasse") in ("Hauptverkehrsstraße", "Verbindungsstraße"):
                coords = (f.get("geometry") or {}).get("coordinates") or []
                flat = coords[0] if coords and isinstance(coords[0], list) else coords
                if len(flat) >= 2:
                    gestaut.append((round(flat[1], 4), round(flat[0], 4), p.get("strassenklasse"), p.get("zeitstempel")))
        sources.append({"name": "hamburg_verkehrslage", "status": "ok", "count": len(feats),
                        "by_state": counts, "gestaut_haupt": len(gestaut),
                        "license": "dl-de/by-2-0, Freie und Hansestadt Hamburg, BVM"})
        hour_cet = (now + timedelta(hours=1)).hour
        is_night = hour_cet >= 20 or hour_cet < 6
        new_cand = {}
        for lat, lon, klasse, ts in gestaut:
            key = f"hh-{lat}-{lon}"
            prev = candidates_state.get(key)
            first = prev.get("first_seen") if prev else now.isoformat()
            hits = (prev.get("hits", 0) + 1) if prev else 1
            new_cand[key] = {"first_seen": first, "last_seen": now.isoformat(), "hits": hits,
                             "lat": lat, "lon": lon, "road_class": klasse, "observed_at": ts}
            first_dt = parse_dt(first)
            if is_night and hits >= 2 and first_dt and (now - first_dt) >= timedelta(minutes=10):
                night_candidates.append({"id": key, "city": "Hamburg", "lat": lat, "lon": lon,
                                         "road_class": klasse, "state": "gestaut",
                                         "first_seen": first, "hits": hits,
                                         "note": "Nur PK-Verdacht Schattenbetrieb, andere Quellen pruefen, nie allein posten, Ort nicht raten"})
        candidates_state = new_cand
    except Exception as e:
        sources.append({"name": "hamburg_verkehrslage", "status": f"error: {e}", "count": 0})

    # --- Hamburg Polizei Verkehrsinformationen aktuell ---
    try:
        d = fetch_json("https://api.hamburg.de/datasets/v1/verkehrsinformation/collections/hauptmeldungen_aktuell/items?f=json&limit=500&sortby=-start")
        feats = d.get("features") or []
        sources.append({"name": "hamburg_polizei_meldungen", "status": "ok", "count": len(feats),
                        "license": "dl-de/by-2-0, Freie und Hansestadt Hamburg, Polizei Hamburg"})
        for f in feats:
            p = f.get("properties") or {}
            start, end = parse_dt(p.get("start")), parse_dt(p.get("end"))
            text = p.get("description") or ""
            fresh = start and (now - timedelta(hours=3) <= start <= now + timedelta(hours=48))
            if not args.all and not (fresh and KEYWORDS.search(text)):
                current_ids.add(f"hh-pol-{p.get('id')}")
                continue
            coords = (f.get("geometry") or {}).get("coordinates") or []
            add(f"hh-pol-{p.get('id')}", "Hamburg", "Polizei Hamburg / api.hamburg.de", text,
                coords[1] if len(coords) > 1 else None, coords[0] if coords else None,
                start, end, p.get("status") or p.get("art") or "")
    except Exception as e:
        sources.append({"name": "hamburg_polizei_meldungen", "status": f"error: {e}", "count": 0})

    # --- MobiData BW Landesmeldestelle TIC3 ---
    try:
        raw = fetch("https://api.mobidata-bw.de/datasets/traffic/incidents-bw/TIC3-Meldungen.xml")
        root = ET.fromstring(raw)
        events = root.findall(".//TrafficAndTravelEvent")
        sources.append({"name": "mobidata_bw_incidents", "status": "ok", "count": len(events),
                        "license": "dl-de/by-2-0, Landesmeldestelle BW / MobiData BW"})
        for ev in events:
            ident = ev.findtext("DataIdentifier") or hashlib.sha1(ET.tostring(ev)).hexdigest()[:16]
            texts = [t.text for t in ev.findall(".//Description/Text") if t.text]
            text = " ".join(texts)
            if not args.all and not KEYWORDS.search(text):
                current_ids.add(f"bw-inc-{ident}")
                continue
            add(f"bw-inc-{ident}", "Baden-Württemberg", "Landesmeldestelle BW / MobiData BW", text, kind="incident")
    except Exception as e:
        sources.append({"name": "mobidata_bw_incidents", "status": f"error: {e}", "count": 0})

    # --- MobiData BW BEMaS Baustellen GeoJSON (geplant, ehrliches Datum) ---
    try:
        d = fetch_json("https://api.mobidata-bw.de/datasets/traffic/roadworks/roadworks_geojson.json")
        feats = d.get("features") or []
        sources.append({"name": "mobidata_bw_roadworks", "status": "ok", "count": len(feats),
                        "license": "dl-de/by-2-0, MobiData BW BEMaS"})
        for f in feats:
            p = f.get("properties") or {}
            start, end = parse_dt(p.get("starttime")), parse_dt(p.get("endtime"))
            text = f"{p.get('street','')} {p.get('subtype','')} {p.get('description','')}"
            planned = start and (now - timedelta(days=1) <= start <= now + timedelta(hours=48))
            if not args.all and not (planned and re.search(r"(sperr|vollsperr)", text, re.I)):
                current_ids.add(f"bw-rw-{p.get('id')}")
                continue
            add(f"bw-rw-{p.get('id')}", "Baden-Württemberg", "MobiData BW BEMaS", text,
                start=start, end=end, kind="roadwork_planned")
    except Exception as e:
        sources.append({"name": "mobidata_bw_roadworks", "status": f"error: {e}", "count": 0})

    # --- Bremen Baustellen via InfraNode ---
    try:
        d = fetch_json("https://infranode.dev/api/v1/live/bremen/roadworks")
        data = d.get("data") or {}
        events = ((data.get("payload") or {}).get("events")) or []
        sources.append({"name": "bremen_roadworks", "status": "ok" if data else "no_data",
                        "count": len(events), "observed_at": data.get("observed_at"),
                        "attribution": (data.get("attribution") or {}).get("text")})
        for ev in events:
            text = ev.get("comment") or ""
            if not args.all and not re.search(r"(vollsperr|gesperrt|sperrung)", text, re.I):
                current_ids.add(f"hb-rw-{ev.get('id')}")
                continue
            add(f"hb-rw-{ev.get('id')}", "Bremen", "Bremen Baustellen / InfraNode", text,
                ev.get("latitude"), ev.get("longitude"), kind=ev.get("type") or "roadwork")
    except Exception as e:
        sources.append({"name": "bremen_roadworks", "status": f"error: {e}", "count": 0})

    # --- Muenchen Baustellen WFS (taeglich, geplant) ---
    try:
        url = ("https://geoportal.muenchen.de/geoserver/mor_wfs/ows?service=WFS&version=1.1.0"
               "&request=GetFeature&typeName=mor_wfs:baustellen_opendata"
               "&outputFormat=application/json&maxFeatures=3000")
        d = fetch_json(url)
        feats = d.get("features") or []
        sources.append({"name": "muenchen_baustellen_wfs", "status": "ok", "count": len(feats),
                        "license": "dl-de/by-2-0, Landeshauptstadt Muenchen, opendata.muenchen.de"})
        for f in feats:
            p = f.get("properties") or {}
            start = parse_dt(p.get("beginn_datum_kombiniert"))
            end = parse_dt(p.get("ende_datum_kombiniert"))
            text = f"{p.get('strasse_hausnr','')} {p.get('beeintraechtigung','')} {p.get('beschreibung','')}"
            rid = "muc-rw-" + hashlib.sha1(text.encode()).hexdigest()[:16]
            planned = start and (now - timedelta(days=1) <= start <= now + timedelta(hours=48))
            if not args.all and not (planned and re.search(r"(vollsperr|halbseitige sperre|fahrbahn gesperrt)", text, re.I)):
                current_ids.add(rid)
                continue
            add(rid, "München", "Landeshauptstadt München / opendata.muenchen.de", text,
                start=start, end=end, kind="roadwork_planned")
    except Exception as e:
        sources.append({"name": "muenchen_baustellen_wfs", "status": f"error: {e}", "count": 0})

    # --- LBV.SH WFS Baustellen Norddeutschland + Verkehrsstoerungen (CC BY 4.0) ---
    lbv_layers = [
        ("Baustellen_SH", "Schleswig-Holstein", "lbv-sh-"),
        ("Baustellen_MV", "Mecklenburg-Vorpommern", "lbv-mv-"),
        ("Baustellen_FHH", "Hamburg", "lbv-hh-"),
        ("Baustellen_Niedersachsen", "Niedersachsen", "lbv-ni-"),
        ("Verkehrsstoerungen", "Norddeutschland", "lbv-vs-"),
    ]
    for layer, region, prefix in lbv_layers:
        try:
            url = ("https://dienste.gdi-sh.de/WFS_SH_Baustelleninformationen?service=WFS&version=2.0.0"
                   "&request=GetFeature&typeNames=" + urllib.parse.quote(f"Baustelleninformationen:{layer}")
                   + "&count=10000&outputFormat=GEOJSON&srsName=EPSG:4326")
            d = fetch_json(url)
            feats = d.get("features") or []
            sources.append({"name": f"lbv_sh_{layer.lower()}", "status": "ok", "count": len(feats),
                            "license": "CC BY 4.0, © Geokompetenz/LVermGeo SH, Publikation über LBV.SH"})
            for f in feats:
                p = f.get("properties") or {}
                start, end = parse_dt(p.get("Baubeginn")), parse_dt(p.get("Bauende"))
                if not start:
                    start, end = parse_range(p.get("Dauer_der_Bauphase") or p.get("Dauer"))
                if not start:
                    start = parse_dt(p.get("Datenerzeugungszeit"))
                skip = {"GmlID", "OBJECTID", "Aktualität", "AKTUALITÄT", "Typ"}
                text = " ".join(f"{k}: {v}" for k, v in p.items() if v not in (None, "") and k not in skip)
                rid = content_id(prefix, text)
                in_window = start and (now - timedelta(hours=48) <= start <= now + timedelta(hours=48))
                if not args.all and not (in_window and re.search(
                        r"(sperr|unfall|störung|stoerung|gefahr|geisterfahrer|falschfahrer)", text, re.I)):
                    current_ids.add(rid)
                    continue
                lat, lon = first_coord(f.get("geometry"))
                add(rid, region, "LBV.SH Baustelleninformationen / © Geokompetenz/LVermGeo SH (CC BY 4.0)",
                    text, lat, lon, start, end, layer)
        except Exception as e:
            sources.append({"name": f"lbv_sh_{layer.lower()}", "status": f"error: {e}", "count": 0})

    # --- Stuttgart Baustellenkalender WFS im Bau + geplant (CC BY 4.0) ---
    for layer, prefix in [
            ("Verkehr_Mobilitaet:A66_BAUM_BAUSTELLEN_DATE_WEB_im_Bau_EPSG25832", "stg-bau-"),
            ("Verkehr_Mobilitaet:A66_BAUM_BAUSTELLEN_DATE_WEB_geplant_EPSG25832", "stg-plan-")]:
        try:
            url = ("https://geoserver.stuttgart.de/gdc/Verkehr_Mobilitaet/ows?service=WFS&version=1.1.0"
                   "&request=GetFeature&typeName=" + urllib.parse.quote(layer)
                   + "&maxFeatures=5000&outputFormat=application/json&srsName=EPSG:4326")
            d = fetch_json(url)
            feats = d.get("features") or []
            sources.append({"name": "stuttgart_baustellen_" + ("im_bau" if "im_Bau" in layer else "geplant"),
                            "status": "ok", "count": len(feats),
                            "license": "CC BY 4.0, Landeshauptstadt Stuttgart, Stadtmessungsamt / OpenData@Stuttgart"})
            for f in feats:
                p = f.get("properties") or {}
                start, end = parse_dt(p.get("ANFANG")), parse_dt(p.get("ENDE"))
                text = (f"{p.get('STRASSENNAME','')} {p.get('DETAILS_STANDORT','')} "
                        f"{p.get('ART_ARBEIT','')} Status: {p.get('STATUS','')} "
                        f"{p.get('ZEITL_REGELUNG','')} Anfang: {p.get('ANFANG','')} Ende: {p.get('ENDE','')}")
                rid = content_id(prefix, text)
                in_window = start and (now - timedelta(hours=48) <= start <= now + timedelta(hours=48))
                if not args.all and not (in_window and re.search(
                        r"(sperr|unfall|störung|stoerung|gefahr)", text, re.I)):
                    current_ids.add(rid)
                    continue
                lat, lon = first_coord(f.get("geometry"))
                add(rid, "Stuttgart",
                    "Baustellenkalender Stuttgart / Landeshauptstadt Stuttgart, Stadtmessungsamt (CC BY 4.0)",
                    text, lat, lon, start, end, p.get("STATUS") or "roadwork_planned")
        except Exception as e:
            sources.append({"name": "stuttgart_baustellen", "status": f"error: {e}", "count": 0})

    gone = sorted(seen_ids - current_ids) if seen_ids else []
    if args.seed:
        SEEN.parent.mkdir(parents=True, exist_ok=True)
        # Union statt Ersetzen: neue Quellen still seeden, ohne Alt-Bestand
        # anderer Quellen zu verlieren (keine Re-Reports)
        SEEN.write_text(json.dumps({"seeded_at": now.isoformat(),
                                    "seen_ids": sorted(seen_ids | current_ids),
                                    "night_candidates": candidates_state,
                                    "sources": sources}, ensure_ascii=False, indent=1))
        reports = []
    else:
        # Kandidaten-Status fortschreiben, Seen-IDs nur um gemeldete ergaenzen
        SEEN.parent.mkdir(parents=True, exist_ok=True)
        merged = sorted(seen_ids | {r["id"] for r in reports})
        SEEN.write_text(json.dumps({"seeded_at": state.get("seeded_at"),
                                    "seen_ids": merged,
                                    "night_candidates": candidates_state,
                                    "sources": sources}, ensure_ascii=False, indent=1))
    print(json.dumps({"ok": True, "checked_at": now.isoformat(), "sources": sources,
                      "reports": reports, "night_candidates": night_candidates,
                      "gone_count": len(gone)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

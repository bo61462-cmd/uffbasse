#!/usr/bin/env python3
"""NINA / warnung.bund.de (BBK): amtliche Warnungen, kein Key.

Betreiber 11.12.2026 15:16 CET: "Nina ist gut"; 18:19 CET: "Ergänze katwarn".
Aggregiert MoWaS (Bevölkerungsschutz), KATWARN, BIWAPP, DWD (Wetter),
LHP (Hochwasser) und Polizei – KATWARN ist damit bereits Teil von NINA
(Warnungen werden seit 2019 zwischen NINA/KATWARN/BIWAPP ausgetauscht;
eine eigene offene KATWARN-API ohne Multiplikatorenvereinbarung gibt es
nicht). Herkunft je Warnung im Feld provider (MOWAS/KATWARN/BIWAPP/DWD/
LHP/POLICE), daraus source_label (z. B. "NINA/KATWARN") für die Caption.
Zusätzlich Gegenprobe über den provider-eigenen Kartenfeed
GET https://warnung.bund.de/api31/katwarn/mapData.json (kein Key):
katwarn_map_count + katwarn_ids_not_in_dashboard in der Ausgabe.
Gepostet wird nur Dashboard-/regionsgefiltert (kein Blindpost aus der
bundesweiten Kartenliste); Dedup über dedup_id verhindert Doppelposts. Backend-API der NINA-App / warnung.bund.de,
kein Key, Struktur kann sich ändern -> defensiv parsen.

Endpunkte:
  GET https://warnung.bund.de/api31/dashboard/{ARS}.json
      Aktuelle Warnungen je Kreis (ARS 12-stellig, Kreisebene =
      erste 5 Stellen + 7 Nullen; Gemeinde-ARS liefert 404).
  GET https://warnung.bund.de/api31/warnings/{identifier}.json
      CAP-Detail (Beschreibung, Handlungsempfehlung, Gebiet, Gültigkeit).

Regionen (Rhein-Main-Kern, ARS Kreisebene):
  Frankfurt am Main 064120000000, Wiesbaden 064140000000,
  Mainz 073150000000, Darmstadt 064110000000,
  Hanau / Main-Kinzig-Kreis 064350000000, Offenbach am Main 064130000000.

Nutzung: python3 nina_api.py [--all] [--no-details] [--ars 064120000000,...]
Ausgabe: JSON {ok, checked_at, regions[], count, relevant_count,
warnings[]: id, dedup_id (id+version), version, provider, source_label,
headline,
severity, urgency, msg_type, sent, onset, expires, regions[], ars[],
category, relevant, reasons[], description, instruction, area, sender}
Standard: nur relevante Warnungen (Unwetter, Hochwasser,
Großschadenslage, Gefahrstoff, Verkehrsauswirkung oder Schwere
Severe/Extreme); --all gibt auch den Rest aus (relevant=false).
Dedup über dedup_id (neue Version/Aktualisierung = neue dedup_id).
"""
import argparse, html, json, re, sys, urllib.parse, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

BASE = "https://warnung.bund.de/api31"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}

REGIONS = [
    ("Frankfurt am Main", "064120000000"),
    ("Wiesbaden", "064140000000"),
    ("Mainz", "073150000000"),
    ("Darmstadt", "064110000000"),
    ("Hanau (Main-Kinzig-Kreis)", "064350000000"),
    ("Offenbach am Main", "064130000000"),
]

# Relevanz-Kategorien: (Kategorie, Regex auf Headline+Beschreibung)
CATEGORIES = [
    ("unwetter", r"unwetter|starkregen|schneefall|glatteis|glätte|sturm|orkan|"
                 r"gewitter|hagel|frost|nebel|hitze|waldbrand|vegetationsbrand"),
    ("hochwasser", r"hochwasser|überschwemmung|ausuferung|sturmflut|"
                   r"flutwelle|deichbruch"),
    ("grossschadenslage", r"großbrand|grossbrand|explosion|einsturz|"
                          r"großschadenslage|grossschadenslage|"
                          r"massenanfall|amok|anschlag|bomben|kampfmittel|"
                          r"evakuierung"),
    ("gefahrstoff", r"gefahrstoff|chemikalie|gasleck|gasaustritt|rauchwolke|"
                    r"rauchentwicklung|schadstoff|atomar|radiologisch|"
                    r"ölfilm|oelfilm"),
    ("verkehr", r"straßensperrung|strassensperrung|vollsperrung|"
                r"verkehrsbehinderung|verkehrseinschränkung|"
                r"unfall mit|brücken|tunnel gesperrt|"
                r"ausfall der stromversorgung|stromausfall"),
]
SEVERE = {"severe", "extreme"}
PROVIDER_LABELS = {
    "MOWAS": "NINA/MoWaS", "KATWARN": "NINA/KATWARN",
    "BIWAPP": "NINA/BIWAPP", "DWD": "NINA/DWD", "LHP": "NINA/LHP",
    "POLICE": "NINA/Polizei", "POLIZEI": "NINA/Polizei",
}


def source_label(provider):
    key = str(provider or "").strip().upper()
    return PROVIDER_LABELS.get(key, "NINA / warnung.bund.de")


def katwarn_map_ids():
    """KATWARN-Kartenfeed (provider-eigen, bundesweit, kein Key).

    Nur Gegenprobe: IDs, die nicht im regionsgefilterten Dashboard
    auftauchen, werden ausgewiesen, aber nicht blind gepostet.
    """
    try:
        data = fetch_json(f"{BASE}/katwarn/mapData.json")
    except Exception as e:
        return None, str(e)
    ids = [i.get("id") for i in data if isinstance(i, dict) and i.get("id")] \
        if isinstance(data, list) else []
    return ids, None


def fetch_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def clean(text, limit=900):
    if not text:
        return None
    text = re.sub(r"<br\s*/?>", "\n", str(text), flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def classify(headline, description, severity):
    text = f"{headline or ''} {description or ''}".lower()
    reasons = [name for name, pat in CATEGORIES if re.search(pat, text)]
    if (severity or "").lower() in SEVERE and "schwere" not in reasons:
        reasons.append("schwere")
    category = reasons[0] if reasons else None
    return category, bool(reasons), reasons


def detail(warning_id):
    """CAP-Detail defensiv lesen; Fehler -> leeres Dict."""
    try:
        data = fetch_json(f"{BASE}/warnings/{urllib.parse.quote(warning_id, safe='')}.json")
    except Exception:
        return {}
    infos = data.get("info") or []
    info = next((i for i in infos if (i.get("language") or "").startswith("de")),
                infos[0] if infos else {})
    areas = info.get("area") or []
    return {
        "description": clean(info.get("description")),
        "instruction": clean(info.get("instruction"), 600),
        "area": "; ".join(a.get("areaDesc") for a in areas if a.get("areaDesc")) or None,
        "onset": info.get("onset") or info.get("effective"),
        "expires": info.get("expires"),
        "event": info.get("event"),
        "sender": info.get("senderName") or data.get("sender"),
        "web": info.get("web"),
    }


def collect(regions, with_details=True):
    by_id, errors = {}, []
    for name, ars in regions:
        try:
            data = fetch_json(f"{BASE}/dashboard/{ars}.json")
        except Exception as e:
            errors.append({"region": name, "ars": ars, "error": str(e)})
            continue
        for item in data if isinstance(data, list) else []:
            payload = item.get("payload") or {}
            pdata = payload.get("data") or {}
            wid = item.get("id") or payload.get("id")
            if not wid:
                continue
            if wid in by_id:
                if name not in by_id[wid]["regions"]:
                    by_id[wid]["regions"].append(name)
                    by_id[wid]["ars"].append(ars)
                continue
            headline = (item.get("i18nTitle") or {}).get("de") or pdata.get("headline")
            version = payload.get("version")
            by_id[wid] = {
                "id": wid,
                "dedup_id": f"{wid}#{version}" if version is not None else wid,
                "version": version,
                "provider": pdata.get("provider"),
                "source_label": source_label(pdata.get("provider")),
                "headline": headline,
                "severity": pdata.get("severity"),
                "urgency": pdata.get("urgency"),
                "msg_type": pdata.get("msgType"),
                "sent": item.get("sent"),
                "onset": None, "expires": None,
                "regions": [name], "ars": [ars],
                "description": None, "instruction": None,
                "area": None, "event": None, "sender": None, "web": None,
            }
    warnings = list(by_id.values())
    for w in warnings:
        # Detail nur, wenn Headline/Schwere schon Relevanz nahelegen oder
        # immer bei wenigen Warnungen (Beschreibung kann Relevanz zeigen).
        if with_details:
            w.update({k: v for k, v in detail(w["id"]).items() if v is not None})
        cat, rel, reasons = classify(w["headline"], w.get("description"),
                                     w.get("severity"))
        w["category"], w["relevant"], w["reasons"] = cat, rel, reasons
    warnings.sort(key=lambda w: w.get("sent") or "", reverse=True)
    return warnings, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true",
                    help="auch nicht relevante Warnungen ausgeben")
    ap.add_argument("--no-details", action="store_true")
    ap.add_argument("--ars", help="Komma-Liste eigener ARS statt Rhein-Main")
    args = ap.parse_args()
    regions = ([(a.strip(), a.strip()) for a in args.ars.split(",") if a.strip()]
               if args.ars else REGIONS)
    try:
        warnings, errors = collect(regions, with_details=not args.no_details)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1
    relevant = [w for w in warnings if w["relevant"]]
    kat_ids, kat_err = katwarn_map_ids()
    dash_ids = {w["id"] for w in warnings}
    print(json.dumps({
        "ok": not errors or bool(warnings),
        "checked_at": datetime.now(ZoneInfo("Europe/Berlin")).isoformat(),
        "regions": [n for n, _ in regions],
        "count": len(warnings),
        "relevant_count": len(relevant),
        "warnings": warnings if args.all else relevant,
        "katwarn_map_count": len(kat_ids) if kat_ids is not None else None,
        "katwarn_ids_not_in_dashboard":
            [i for i in kat_ids if i not in dash_ids] if kat_ids else [],
        "katwarn_map_error": kat_err,
        "errors": errors,
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Schweiz Strassenverkehr DATEX II (Betreiber-Foto 12.12.2026).

Quelle: opentransportdata.swiss, Cookbook Strassenverkehr /
Verkehrsmeldungen (VMZ-CH/ASTRA, Echtzeit: Verkehrsfluss, Unfaelle,
Baustellen, Sperrungen auf Schweizer Autobahnen/Strassen).
API: POST https://api.opentransportdata.swiss/TDP/Soap_Datex2/TrafficSituations/Pull
SOAPAction http://opentransportdata.swiss/TDP/Soap_Datex2/Pull/v1/pullTrafficMessages

API-KEY NOETIG (kostenlos): Registrierung https://api-manager.opentransportdata.swiss
-> Applikation erstellen -> API "Strassenverkehr" abonnieren -> Token.
Token NIEMALS in Dateien/Chat; Helper liest ihn nur aus der Umgebung
OPENTRANSPORTDATA_API_KEY (Vault/Secure-Flow des Monitors).
Ohne Key: ok=false, needs_key=true, keine Abfrage.

Filter (Anti-Flut, Autobahn-Gruppe D/A/CH): nur Meldungen mit
Autobahn-Bezug (A1-A9/A13/A14/A16/A51/A52/A53 im deutschen Text),
nicht aufgehoben, relevant: Sperrung/Unfall/Geisterfahrer/Gefahr immer,
Stau nur wenn im Text Zeitverlust/Laenge genannt oder stockend/stark.
Dedup im Monitor ueber state.seen_schweiz_verkehr[] (situation id);
erster Lauf mit Key: Bestand als gesehen saeen, nur Neues posten.
If-Modified-Since: --since ISO (UTC) fuer Delta-Abfragen.

Aufruf: OPENTRANSPORTDATA_API_KEY=... python3 schweiz_verkehr.py [--since ISO] [--all]
Ausgabe: JSON {ok, reports:[{id, road, text, created, source}], needs_key}
"""
import argparse, json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET

API = "https://api.opentransportdata.swiss/TDP/Soap_Datex2/TrafficSituations/Pull"
SOAP_ACTION = "http://opentransportdata.swiss/TDP/Soap_Datex2/Pull/v1/pullTrafficMessages"
BODY = """<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <d2LogicalModel xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" modelBaseVersion="2" xmlns="http://datex2.eu/schema/2/2_0">
      <exchange>
        <supplierIdentification>
          <country>ch</country>
          <nationalIdentifier>FEDRO</nationalIdentifier>
        </supplierIdentification>
        <subscription>
          <operatingMode>operatingMode1</operatingMode>
          <subscriptionStartTime>2025-01-01T00:00:00.00+01:00</subscriptionStartTime>
          <subscriptionState>active</subscriptionState>
          <updateMethod>singleElementUpdate</updateMethod>
          <target><address></address><protocol>http</protocol></target>
        </subscription>
      </exchange>
    </d2LogicalModel>
  </soap:Body>
</soap:Envelope>"""
ROAD_RE = re.compile(r"\bA(?:1|2|3|4|5|6|7|8|9|13|14|16|51|52|53)\b")
SEVERE = ("gesperrt", "sperrung", "unfall", "geisterfahrer", "falschfahrer",
          "gefahr", "personen auf der fahrbahn", "gegenstaende auf der fahrbahn",
          "gegenstände auf der fahrbahn", "vollsperrung")
JAM = ("stau", "stockend", "verkehrsueberlastung", "verkehrsüberlastung")


def local(tag):
    return tag.rsplit("}", 1)[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=None, help="If-Modified-Since ISO (UTC)")
    ap.add_argument("--all", action="store_true", help="alle Meldungen (Debug)")
    args = ap.parse_args()
    key = os.environ.get("OPENTRANSPORTDATA_API_KEY", "").strip()
    if not key:
        print(json.dumps({
            "ok": False, "needs_key": True, "reports": [],
            "error": ("Kein OPENTRANSPORTDATA_API_KEY: kostenlos registrieren "
                      "https://api-manager.opentransportdata.swiss, Applikation "
                      "erstellen, API Strassenverkehr abonnieren, Token per "
                      "Secure-Vault bereitstellen."),
        }, ensure_ascii=False))
        return 2
    headers = {"Authorization": f"Bearer {key}", "SOAPAction": SOAP_ACTION,
               "Content-Type": "text/xml; charset=utf-8",
               "User-Agent": "Uffbasse-Monitor/1.0"}
    if args.since:
        headers["If-Modified-Since"] = args.since
    req = urllib.request.Request(API, data=BODY.encode(), headers=headers,
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except Exception as e:
        print(json.dumps({"ok": False, "needs_key": False, "error": str(e),
                          "reports": []}, ensure_ascii=False))
        return 1
    try:
        root = ET.fromstring(raw)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"XML: {e}", "reports": []},
                         ensure_ascii=False))
        return 1
    reports = []
    for rec in root.iter():
        if local(rec.tag) != "situationRecord":
            continue
        rid = rec.get("id") or ""
        created, texts_de, cancel = None, [], False
        for el in rec.iter():
            name = local(el.tag)
            if name == "situationRecordCreationTime" and el.text:
                created = el.text.strip()
            elif name == "cancel" and (el.text or "").strip().lower() == "true":
                cancel = True
            elif name == "value" and el.text:
                lang = el.get("lang") or ""
                if lang.startswith("de"):
                    texts_de.append(el.text.strip())
        text = " ".join(texts_de).strip()
        if not text or cancel or text.lower().startswith("aufgehoben"):
            continue
        road_m = ROAD_RE.search(text)
        low = text.lower()
        relevant = bool(road_m) and (any(k in low for k in SEVERE)
                                     or any(k in low for k in JAM))
        if not (args.all or relevant):
            continue
        reports.append({
            "id": f"ch-{rid}" if rid else f"ch-{abs(hash(text))}",
            "road": road_m.group(0) if road_m else None,
            "text": text[:500], "created": created,
            "source": "VMZ-CH / opentransportdata.swiss",
        })
    print(json.dumps({"ok": True, "needs_key": False, "reports": reports},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

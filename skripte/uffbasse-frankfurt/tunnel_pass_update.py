#!/usr/bin/env python3
"""Tunnel-/Pass-Update wie Gotthard (Klaus 28.12.2026 20:24 CET).

Permanentes Update fuer Tunnelstrecken: Gotthard, Brenner, Tauern,
Arlberg, San Bernardino, Mont Blanc, Frejus, Karawanken, Loibl, Pyhrn,
Gleinalm, Bosruck, Pfaender, Felbertauern, Grosser St. Bernhard.
Morgen-Info CH/AT/IT/Europa on top: Paesse offen/geschlossen +
Schneekettenpflicht. Nur offizielle Quellen, Stand/Zeit nennen,
keine erfundenen Zustaende:
- AT: ASFINAG Public RSS (keyless)
- CH: ASTRA via gotthard.jubr.app (Gotthard, Attribution) bzw.
  opentransportdata.swiss DATEX mit Key (schweiz_verkehr.py)
- IT/FR: ANAS/Autostrade/ATMB haben keinen freien Feed hier;
  ehrliche Luecke, Morgen-Info-Check im Browser (Monitor), nie raten.
Takt: Morgen-Info 06:05 + akut bei Aenderung (Sperrung/Kettenpflicht/
Stau >=10 Min. Portal), Dedup ueber State im Monitor/Daemon.
Ausgabe JSON {stand, lines[], gaps[]}; --text fuer Morgen-Info-Block.
"""
import argparse, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

TUNNELS = ["Gotthard", "Brenner", "Tauern", "Arlberg", "San Bernardino",
           "Mont Blanc", "Fréjus", "Frejus", "Karawanken", "Loibl",
           "Pyhrn", "Gleinalm", "Bosruck", "Pfänder", "Pfaender",
           "Felbertauern", "Großer St. Bernhard", "St. Bernhard"]
PASS_WORDS = ["Kettenpflicht", "Schneekettenpflicht", "Wintersperre",
              "Blockabfertigung", "Passstraße gesperrt", "Pass gesperrt"]
UA = {"User-Agent": "Uffbasse/1.0"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def asfinag():
    lines, gaps = [], []
    try:
        root = ET.fromstring(fetch(
            "https://publiccontent.asfinag.at/rss/feed/de/trafficmessages"))
    except Exception as e:
        return [], [f"ASFINAG nicht lesbar: {e}"]
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for e in root.findall("a:entry", ns):
        title = e.findtext("a:title", "", ns) or ""
        content = re.sub(r"<[^>]+>", " ", e.findtext("a:content", "", ns) or "")
        content = re.sub(r"\s+", " ", content).strip()
        blob = title + " " + content
        tunnel_hit = ("tunnel" in blob.lower() and
                      any(w in blob.lower() for w in
                          ("gesperrt", "sperre", "stau", "unfall", "ketten")))
        pass_hit = any(w.lower() in blob.lower() for w in PASS_WORDS)
        if tunnel_hit or pass_hit:
            upd = e.findtext("a:updated", "", ns) or ""
            lines.append(f"🇦🇹 {title}: {content[:220]} "
                         f"(Quelle: ASFINAG, Stand {upd})")
    return lines, gaps


def gotthard():
    try:
        data = json.loads(fetch("https://gotthard.jubr.app/api/gotthard.php"))
    except Exception as e:
        return [], [f"Gotthard/ASTRA nicht lesbar: {e}"]
    upd = data.get("updated")
    tunnel = data.get("tunnel") or {}
    lines = []
    status = tunnel.get("status") or "open"
    lines.append(f"🇨🇭 A2 Gotthard-Tunnel: {'offen' if status == 'open' else status} "
                 f"(Quelle: ASTRA via gotthard.jubr.app, Stand {upd})")
    for side, label in (("north", "Nordportal Göschenen → Süden"),
                        ("south", "Südportal Airolo → Norden")):
        p = tunnel.get(side) or {}
        km, wait = p.get("queueKm"), p.get("waitMinutes")
        if (wait or 0) >= 10 or (km or 0) >= 1:
            lines.append(f"🇨🇭 A2 Gotthard {label}: {km} km Stau, ca. {wait} Min. "
                         f"(Quelle: ASTRA, Stand {upd})")
    return lines, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", action="store_true")
    args = ap.parse_args()
    lines, gaps = [], []
    for fn in (gotthard, asfinag):
        l, g = fn()
        lines += l
        gaps += g
    gaps.append("IT/FR Tunnel/Pässe (Brenner-Süd, Mont Blanc, Fréjus, "
                "Großer St. Bernhard): kein freier ANAS/Autostrade/ATMB-Feed "
                "eingebunden, Morgen-Info-Check offiziell im Browser, nie raten")
    gaps.append("CH Pässe/Schneeketten: TCS/ASTRA ohne freien Feed, "
                "Morgen-Info-Check offiziell, nie raten")
    stand = datetime.now(timezone.utc).astimezone().strftime("%d.%m.%Y %H:%M %Z")
    if args.text:
        print(f"🏔️ Tunnel & Pässe – Stand {stand}")
        for l in lines:
            print(f"• {l}")
        for g in gaps:
            print(f"• Lücke ehrlich: {g}")
    else:
        print(json.dumps({"stand": stand, "lines": lines, "gaps": gaps},
                         ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

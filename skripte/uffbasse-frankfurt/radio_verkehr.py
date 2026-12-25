#!/usr/bin/env python3
"""Radio-/Verkehrsdienste der grossen regionalen Sender abrufen.

Betreiber 25.12.2026: wie Rock Antenne auch die anderen relevanten
Verkehrsinformationsdienste (grosse regionale oeffentliche Radiosender)
mit abrufen. Kein API/Textabruf moeglich oder hapert -> Browser-Abruf
(Monitor-Regel), erst dann Luecke statt "keine Meldung".

Ausgabe JSON: je Quelle ok/Fehler, Eintraege mit Zeitstempel-Text,
Dedup/Regionalrouting macht der Monitor (60/120 Min., <=3 Std.).
"""
import json, re, sys, urllib.request
from html import unescape

UA = {"User-Agent": "Mozilla/5.0 (Uffbasse Verkehrsdienst)"}

QUELLEN = [
    # name, url, gebiet
    ("BR24 Verkehr", "https://www.br.de/nachrichten/verkehr/index.html", "Bayern"),
    ("SWR3 Verkehr", "https://www.swr3.de/verkehr/index.html", "BW/RLP"),
    ("WDR Verkehr", "https://www1.wdr.de/verkehr/index.html", "NRW"),
    ("NDR Verkehr", "https://www.ndr.de/nachrichten/verkehr/index.html", "Norddeutschland"),
    ("MDR Verkehr", "https://www.mdr.de/nachrichten/verkehr/index.html", "Sachsen/Thueringen/Sachsen-Anhalt"),
    ("rbb24 Verkehr", "https://www.rbb24.de/verkehr/index.html", "Berlin/Brandenburg"),
    ("hessenschau Verkehr", "https://www.hessenschau.de/verkehr/index.html", "Hessen"),
    ("Radio Bremen Verkehr", "https://www.butenunbinnen.de/verkehr/index.html", "Bremen"),
    ("SR SAARTEXT 599", "https://www.saartext.de/599-01.html", "Saarland"),
    ("ARD Text 164", "https://www.ard-text.de/mobil/164", "bundesweit (keine Liste)"),
    ("hr-text 595", "https://www.hr-text.de/595", "Hessen"),
    ("WDR Text 599", "https://www1.wdr.de/videotext/599.html", "NRW"),
    ("NDR Text 599", "https://www.ndr.de/fernsehen/videotext/599.html", "Norddeutschland"),
    ("SWR Text 599", "https://www.swr.de/videotext/599.html", "BW/RLP"),
]

KEY = re.compile(r"(A\d{1,3}|B\d{1,3}|Stau|Sperrung|gesperrt|Unfall|Blitzer|Gefahr|Baustelle)", re.I)
TIME = re.compile(r"(\d{1,2}[:.]\d{2}\s*Uhr|\d{2}\.\d{2}\.\d{4})")

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read().decode("utf-8", "ignore")
        return r.status, raw

def text_of(html):
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    txt = re.sub(r"(?s)<[^>]+>", "\n", html)
    lines = [unescape(l).strip() for l in txt.splitlines()]
    return [l for l in lines if len(l) > 3]

def main():
    out = []
    for name, url, gebiet in QUELLEN:
        try:
            status, html = fetch(url)
            lines = text_of(html)
            hits = [l for l in lines if KEY.search(l)][:40]
            times = TIME.findall(" ".join(lines))[:10]
            out.append({"name": name, "url": url, "gebiet": gebiet,
                        "ok": status == 200, "status": status,
                        "zeilen": len(lines), "treffer": hits,
                        "zeitstempel": times,
                        "liste": len(hits) >= 3})
        except Exception as e:
            out.append({"name": name, "url": url, "gebiet": gebiet,
                        "ok": False, "fehler": f"{type(e).__name__}: {e}",
                        "liste": False})
    print(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

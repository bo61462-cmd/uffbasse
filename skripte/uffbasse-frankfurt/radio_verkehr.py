#!/usr/bin/env python3
"""Radio-/Verkehrsdienste der grossen regionalen Sender abrufen.

Betreiber 25.12.2026: wie Rock Antenne auch die anderen relevanten
Verkehrsinformationsdienste (grosse regionale oeffentliche Radiosender)
mit abrufen. Primaer Hauptseiten der Anstalten (Betreiber 03:12 CET, z. B.
hessenschau.de, da ist alles mit drauf): Verkehrs-Unterseite per
Textabruf, bei Fehler Hauptseite als Fallback-URL. Kein API/Textabruf
moeglich oder hapert -> Browser-Abruf (Monitor-Regel), erst dann
Luecke statt "keine Meldung".

Ausgabe JSON: je Quelle ok/Fehler, Eintraege mit Zeitstempel-Text,
Dedup/Regionalrouting macht der Monitor (60/120 Min., <=3 Std.).
"""
import json, re, sys, urllib.request
from html import unescape

UA = {"User-Agent": "Mozilla/5.0 (Uffbasse Verkehrsdienst)"}

QUELLEN = [
    # name, verkehrs-url (Unterseite Hauptseite), gebiet, hauptseite (Fallback)
    ("BR24 Verkehr", "https://www.br.de/nachrichten/verkehr/index.html", "Bayern", "https://www.br.de/nachrichten/index.html"),
    ("SWR Aktuell Verkehr", "https://www.swr.de/swraktuell/verkehr/index.html", "BW/RLP", "https://www.swr.de/swraktuell/index.html"),
    ("WDR Verkehr", "https://www1.wdr.de/verkehr/index.html", "NRW", "https://www1.wdr.de/index.html"),
    ("NDR Verkehr", "https://www.ndr.de/nachrichten/verkehr/index.html", "Norddeutschland", "https://www.ndr.de/index.html"),
    ("MDR Verkehr", "https://www.mdr.de/nachrichten/verkehr/index.html", "Sachsen/Thueringen/Sachsen-Anhalt", "https://www.mdr.de/index.html"),
    ("rbb24 Verkehr", "https://www.rbb24.de/verkehr/index.html", "Berlin/Brandenburg", "https://www.rbb24.de/index.html"),
    ("hessenschau Verkehr", "https://www.hessenschau.de/verkehr/index.html", "Hessen", "https://www.hessenschau.de/index.html"),
    ("Radio Bremen Verkehr", "https://www.butenunbinnen.de/verkehr/index.html", "Bremen", "https://www.butenunbinnen.de/index.html"),
    ("SR SAARTEXT 599", "https://www.saartext.de/599-01.html", "Saarland", "https://www.sr.de/index.html"),
    ("ARD Text 164", "https://www.ard-text.de/mobil/164", "bundesweit (keine Liste)", "https://www.ard-text.de/mobil/164"),
    ("hr-text 595", "https://www.hr-text.de/595", "Hessen", "https://www.hessenschau.de/index.html"),
    ("WDR Text 599", "https://www1.wdr.de/videotext/599.html", "NRW", "https://www1.wdr.de/index.html"),
    ("NDR Text 599", "https://www.ndr.de/fernsehen/videotext/599.html", "Norddeutschland", "https://www.ndr.de/index.html"),
    ("SWR Text 599", "https://www.swr.de/videotext/599.html", "BW/RLP", "https://www.swr.de/swraktuell/index.html"),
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
    for name, url, gebiet, hauptseite in QUELLEN:
        genutzt = url
        try:
            try:
                status, html = fetch(url)
            except Exception:
                if hauptseite == url:
                    raise
                genutzt = hauptseite
                status, html = fetch(hauptseite)
            lines = text_of(html)
            hits = [l for l in lines if KEY.search(l)][:40]
            times = TIME.findall(" ".join(lines))[:10]
            out.append({"name": name, "url": genutzt, "hauptseite": hauptseite, "gebiet": gebiet,
                        "ok": status == 200, "status": status,
                        "zeilen": len(lines), "treffer": hits,
                        "zeitstempel": times,
                        "liste": len(hits) >= 3})
        except Exception as e:
            out.append({"name": name, "url": url, "hauptseite": hauptseite, "gebiet": gebiet,
                        "ok": False, "fehler": f"{type(e).__name__}: {e}",
                        "liste": False})
    print(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

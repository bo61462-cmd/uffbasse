#!/usr/bin/env python3
"""Straßenverkehr/Feuerwehr-Meldungen via Presseportal-RSS, kein Key.

Betreiber-Regel 11.12.2026: RMV/Verkehrsbetriebe/Feuerwehr NUR bei Unfällen und
temporären Straßenbeeinträchtigungen (Sperrung/Umleitung/Evakuierung).
Keine reinen ÖPNV-Verspätungen/Ausfälle ohne Straßenbezug.
RMV-RSS wurde 31.08.2026 eingestellt; RMV-API braucht persönlichen Key.
Quellen: Presseportal-RSS der Feuerwehren Frankfurt/Mainz und der
Polizeipräsidien Frankfurt, Südosthessen, Südhessen, Westhessen, Mainz.
Nutzung: python3 rmv_feuerwehr.py [--max-age-hours 3]
Ausgabe: JSON {ok, count, errors, reports[]: id, quelle, title, text, url, published}
"""
import argparse, hashlib, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

SOURCES = [
    ("Feuerwehr Frankfurt am Main", "116052", "Frankfurt"),
    ("Feuerwehr Mainz", "171463", "Mainz"),
    ("Polizeipräsidium Frankfurt am Main", "4970", "Frankfurt"),
    ("Polizeipräsidium Südosthessen", "43561", "Offenbach/Hanau"),
    ("Polizeipräsidium Südhessen", "4969", "Darmstadt"),
    ("Polizeipräsidium Westhessen", "43562", "Wiesbaden"),
    ("Polizei Mainz", "117705", "Mainz"),
]
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
# Temporäre Straßenbeeinträchtigung / Unfall muss erkennbar sein
IMPAIR = re.compile(r"(sperr|umleitung|evakuier|bombenentschärfung|wasserrohrbruch|verkehrseinschränk|verkehrsbehinder|behinderungen im straßenverkehr|stau|gleisbett|fahrbahn.*(gesperrt|blockiert)|straße.*gesperrt|strasse.*gesperrt)", re.I)
EXCLUDE = re.compile(r"(blitzermeldung|zeugen|unfallflucht|einbruch|diebstahl|vermisst|fahndung|betrug|körperverletzung|raub|festnahme|verspätung|ausfall|betriebsstörung)", re.I)

def fetch_rss(nr):
    for pat in ("dienststelle_{}.rss2", "pm_{}.rss2"):
        url = "https://www.presseportal.de/rss/" + pat.format(nr)
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            if b"<item" in data or b"<entry" in data:
                return data, url
        except Exception:
            continue
    raise RuntimeError(f"RSS nicht lesbar: {nr}")

def clean(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", s).strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age-hours", type=float, default=3)
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    reports, errors = [], []
    for name, nr, city in SOURCES:
        try:
            data, feed = fetch_rss(nr)
            root = ET.fromstring(data)
        except Exception as e:
            errors.append(f"{name}: {e}")
            continue
        for item in root.iter("item"):
            title = clean(item.findtext("title"))
            desc = clean(item.findtext("description"))
            link = clean(item.findtext("link"))
            pub_raw = item.findtext("pubDate") or item.findtext("date") or ""
            try:
                pub = parsedate_to_datetime(pub_raw)
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            age_h = (now - pub).total_seconds() / 3600
            if age_h < -1 or age_h > args.max_age_hours:
                continue
            blob = f"{title} {desc}"
            if not IMPAIR.search(blob):
                continue
            # Ausschluss nur, wenn kein starkes Beeinträchtigungs-Signal
            strong = re.search(r"(sperr|umleitung|evakuier|verkehrsunfall|wasserrohrbruch|vollsperrung)", blob, re.I)
            if EXCLUDE.search(blob) and not strong:
                continue
            if "blitzermeldung" in blob.lower():
                continue
            ident = hashlib.sha1((link or title).encode()).hexdigest()[:16]
            reports.append({
                "id": f"rmv-fw:{ident}", "quelle": name, "stadt_hint": city,
                "title": title, "text": desc[:600], "url": link,
                "published": pub.isoformat(), "age_hours": round(age_h, 2),
                "feed": feed,
            })
    reports.sort(key=lambda x: x["published"], reverse=True)
    print(json.dumps({"ok": bool(reports) or not errors, "count": len(reports),
                      "errors": errors, "reports": reports},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

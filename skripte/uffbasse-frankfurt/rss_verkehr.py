#!/usr/bin/env python3
"""RSS-Verkehrsquellen fuer Uffbasse (Klaus Ergaenzung, 13.12.2026).

Nur offene RSS-Feeds, nur Verkehr/Sperrung/Unfall/Kontrolle relevant,
Dedup ueber Seen-Datei, Quelle immer nennen, Alter <=3 Std. (Ankuendigungen
Messstellen/Kontrollen mit zukuenftigem Datum ehrlich als Planung).
- Presseportal Blaulicht global + Dienststellen Kern Rhein-Main (wie
  rmv_feuerwehr.py, dort Sperrungs-Filter; hier breiter inkl. Kontrolle/
  Messstelle/Geisterfahrer, Dedup gegen seen_rmv im Monitor) + Polizei Hamburg.
- Polizei Berlin RSS (berlin.de).
- ASFINAG/DWD laufen separat (at_ch_transit.py, dwd_warnungen.py).
Nicht nutzbar aus dieser Umgebung (Stand 13.12.2026, ehrlich vermerken,
nicht hämmern): hessenschau/RBB/SWR/NDR/WDR/BR/MDR/tagesschau RSS existiert
(z. B. hessenschau.de/rheinmain/index.rss, panorama/index.rss,
rbb24.de/index.xml/feed=rss.xml), Abruf hier aber 403/Tunnel-blockiert wie
FFH/RPR1/hessenschau Web. FFH/RPR1: kein Text-RSS gefunden, nur
Nachrichten-Podcast Audio (kein Verkehrstext). Staedte Frankfurt/Wiesbaden/
Mainz/Darmstadt/Offenbach/Hanau/Koeln/Muenchen/Hamburg/Dresden/Leipzig/
Dortmund/Rostock/Potsdam: kein offenes Presse-RSS verifiziert (404/410/403).
Korrektur 24.12.2026: Wiesbaden (?sp%3Aout=rss) und Mainz Stadt-RSS per
Autodiscovery verifiziert erreichbar; Wiesbaden aufgenommen (Feuerwehr-
Lücke), Mainz nicht doppelt (FW Mainz Presseportal vorhanden).
Ersatz bleibt Presseportal + Polizei-/Feuerwehr-X + Rock Antenne/blitzer.de.

Aufruf: python3 rss_verkehr.py [--seed] [--max-age-hours 3]
Ausgabe JSON {ok, checked_at, sources[], reports[]}
Seen: hidden_files/uffbasse/rss-verkehr-seen.json
"""
import argparse, hashlib, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

SEEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/rss-verkehr-seen.json"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (RSS Verkehr)"}
FEEDS = [
    ("Presseportal Blaulicht", "https://www.presseportal.de/rss/blaulicht.rss2", ""),
    ("Feuerwehr Frankfurt am Main", "https://www.presseportal.de/rss/dienststelle_116052.rss2", "Frankfurt"),
    ("Feuerwehr Mainz", "https://www.presseportal.de/rss/dienststelle_171463.rss2", "Mainz"),
    ("Feuerwehr Stuttgart", "https://www.presseportal.de/rss/dienststelle_161590.rss2", "Stuttgart"),
    ("Stadt Wiesbaden RSS", "https://www.wiesbaden.de/?sp%3Aout=rss", "Wiesbaden"),
    ("Polizeipräsidium Frankfurt am Main", "https://www.presseportal.de/rss/dienststelle_4970.rss2", "Frankfurt"),
    ("Polizeipräsidium Südosthessen", "https://www.presseportal.de/rss/dienststelle_43561.rss2", "Offenbach/Hanau"),
    ("Polizeipräsidium Südhessen", "https://www.presseportal.de/rss/dienststelle_4969.rss2", "Darmstadt"),
    ("Polizeipräsidium Westhessen", "https://www.presseportal.de/rss/dienststelle_43562.rss2", "Wiesbaden"),
    ("Polizei Mainz", "https://www.presseportal.de/rss/dienststelle_117705.rss2", "Mainz"),
    ("Polizei Hamburg", "https://www.presseportal.de/rss/dienststelle_6337.rss2", "Hamburg"),
    ("Polizei Berlin", "https://www.berlin.de/polizei/polizeimeldungen/index.php/rss", "Berlin"),
    ("Polizei Brandenburg", "https://polizei.brandenburg.de/pressemeldungen/rss", "Brandenburg"),
]
RELEVANT = re.compile(
    r"(sperr|vollsperr|umleitung|unfall.*(sperr|stau|behinder|vollsperr)|stau|geisterfahrer|"
    r"falschfahrer|geschwindigkeitskontrolle|messstelle|blitzer|radarkontrolle|"
    r"alkoholkontrolle|drogenkontrolle|glätte.*(sperr|unfall|stau)|glatteis.*(sperr|unfall|stau)|"
    r"wasserrohrbruch|evakuier|bombenentschärfung|verkehrseinschränk|verkehrsbehinder|"
    r"fahrbahn.*(gesperrt|blockiert)|verkehrshinweis.*(sperr|umleitung))",
    re.I)
EXCLUDE = re.compile(
    r"(zeugen|hinweise erbeten|unfallflucht|einbruch|diebstahl|vermisst|fahndung|betrug|raub|"
    r"körperverletzung|festnahme|verspätung|betriebsstörung|schienenersatzverkehr|bilanz|"
    r"verstorben|tödlichem ausgang|beschädigt|gesucht)",
    re.I)
STRONG = re.compile(r"(sperr|umleitung|geisterfahrer|falschfahrer|geschwindigkeitskontrolle|messstelle|evakuier)", re.I)


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--max-age-hours", type=float, default=3)
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    state = {}
    if SEEN.exists():
        try:
            state = json.loads(SEEN.read_text())
        except Exception:
            state = {}
    seen_ids = set(state.get("seen_ids", []))
    sources, reports, current_ids = [], [], set()
    for name, url, city_hint in FEEDS:
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as r:
                root = ET.fromstring(r.read())
        except Exception as e:
            sources.append({"name": name, "status": f"error: {e}", "count": 0, "feed": url})
            continue
        items = list(root.iter("item"))
        sources.append({"name": name, "status": "ok", "count": len(items), "feed": url})
        for item in items:
            title = clean(item.findtext("title"))
            desc = clean(item.findtext("description"))
            link = clean(item.findtext("link"))
            pub_raw = item.findtext("pubDate") or ""
            try:
                pub = parsedate_to_datetime(pub_raw)
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            age_h = (now - pub).total_seconds() / 3600
            rid = "rss-" + hashlib.sha1((link or title).encode()).hexdigest()[:16]
            current_ids.add(rid)
            if age_h < -1 or age_h > args.max_age_hours:
                continue
            blob = f"{title} {desc}"
            if not RELEVANT.search(blob):
                continue
            if EXCLUDE.search(blob) and not STRONG.search(blob):
                continue
            if rid in seen_ids and not args.seed:
                continue
            reports.append({"id": rid, "source": name, "city_hint": city_hint,
                            "title": title, "text": desc[:600], "url": link,
                            "published": pub.isoformat(), "age_hours": round(age_h, 2),
                            "feed": url})
    reports.sort(key=lambda x: x["published"], reverse=True)
    SEEN.parent.mkdir(parents=True, exist_ok=True)
    if args.seed:
        SEEN.write_text(json.dumps({"seeded_at": now.isoformat(),
                                    "seen_ids": sorted(current_ids),
                                    "sources": sources}, ensure_ascii=False, indent=1))
        reports = []
    else:
        merged = sorted(seen_ids | {r["id"] for r in reports})
        SEEN.write_text(json.dumps({"seeded_at": state.get("seeded_at"),
                                    "seen_ids": merged,
                                    "sources": sources}, ensure_ascii=False, indent=1))
    print(json.dumps({"ok": True, "checked_at": now.isoformat(),
                      "sources": sources, "reports": reports}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

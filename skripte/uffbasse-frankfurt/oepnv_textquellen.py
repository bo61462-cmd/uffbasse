#!/usr/bin/env python3
"""Textmeldungen der Verkehrsunternehmen (Klaus 15.12.2026 21:19-21:21 CET).

Live verifiziert 15.12.2026 (siehe oepnv-textquellen-transitland-2026-12-15.md):
- Bluesky oeffentliche API (kein Key): @opnv-berlin.bsky.social (Berlin),
  @s-bahn-stuttgart.de (Stuttgart, nur S-Bahn), @stadtwerkebonn.bsky.social
  (Koeln-Bonn, nur #swbinfo), @vizberlin.bsky.social nur stark gefiltert
  (hier NICHT aktiv, ueberwiegend Strasse/Demos).
- RSS: MVB Magdeburg https://mvb-verkehrsmelder.de/feed/,
  DVB Dresden https://www.dvb.de/de-de/meta/aktuelle-meldungen?sc_device=Feed
Nicht eingebunden (ehrlich): X/Twitter (kein offizieller Zugang ohne
kostenpflichtige API, Auslesen gegen Bedingungen), Berlin-Mastodon-RSS
(tot seit 09/2026), rnv-API (Formular/Freigabe), VGN/AVG-HTML (fragil,
Erlaubnis ungeklaert). Transitland: Key-pflichtig (401 ohne Key).
Filter: nur Stoerungs-/Ausfall-/Verspaetungsmeldungen <=3 Std., keine
All-clear-/Info-Posts ohne Stoerung, Dedup State, Zeile mit Unternehmen
+ Quelle. Ausgabe JSON wie oepnv_regional.py (regions/candidates).
"""
import argparse, html, json, os, re, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_operator import enrich as _operator_enrich

BERLIN = ZoneInfo("Europe/Berlin")
UA = {"User-Agent": "Uffbasse-OePNVTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
BLUESKY = [
    # (handle, region, agency, pflicht-hashtag oder None)
    ("opnv-berlin.bsky.social", "ÖPNV.Berlin", "BVG/S-Bahn Berlin", None),
    # Berlin OePNV Bot spiegelt @SBahnBerlin (X) fast zeitgleich,
    # freie Quelle hinter @berlintraffic (Klaus 28.12.2026 22:00 CET,
    # t.me/s/berlintraffic leer, Bot kein Mitglied)
    ("opnv-bot.berlin.social.ap.brid.gy", "ÖPNV.Berlin",
     "S-Bahn Berlin", "#SBahnBerlin"),
    ("s-bahn-stuttgart.de", "ÖPNV.Stuttgart", "S-Bahn Stuttgart", None),
    ("stadtwerkebonn.bsky.social", "ÖPNV.Köln-Bonn", "Stadtwerke Bonn", "#swbinfo"),
]
RSS = [
    ("https://mvb-verkehrsmelder.de/feed/", "ÖPNV.Magdeburg",
     "Magdeburger Verkehrsbetriebe"),
    ("https://www.dvb.de/de-de/meta/aktuelle-meldungen?sc_device=Feed",
     "ÖPNV.Dresden", "Dresdner Verkehrsbetriebe"),
]
STOERUNG = re.compile(
    r"störung|ausfall|fällt aus|fallen aus|verspät|eingestellt|unterbrochen|"
    r"gesperrt|sperrung|umleitung|ersatzverkehr|nicht bedient|entfällt|"
    r"unregelmäßig|beeinträchtig|behinderung|schienenersatz", re.I)
ALLCLEAR = re.compile(
    r"wieder planmäßig|normale linienführung|störung beendet|"
    r"wieder aufgenommen|verkehr läuft wieder|fährt wieder regulär|"
    r"behinderung ist beseitigt", re.I)
# Zukunfts-Ankuendigungen (Bauarbeiten ab Freitag ...) sind kein akuter
# Ticker-Stoff, ausser die Meldung sagt ausdruecklich "derzeit"
ZUKUNFT = re.compile(
    r"\bab (montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b",
    re.I)


def relevant(text):
    if not STOERUNG.search(text) or ALLCLEAR.search(text):
        return False
    if ZUKUNFT.search(text) and "derzeit" not in text.lower():
        return False
    return True


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def clean(text):
    # HTML strippen, Entities dekodieren, Listen lesbar (Klaus 22:40 CET)
    t = html.unescape(text or "")
    t = re.sub(r"(?i)<br\s*/?>", "; ", t)
    t = re.sub(r"(?i)</(li|p|div|ul|ol|tr)>", "; ", t)
    t = re.sub(r"><", "> <", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*;\s*(;\s*)+", "; ", t)
    return re.sub(r"\s+([,.;:!?])", r"\1", t).strip(" ;")


def rec(region, agency, source, key_id, text, when):
    text = clean(text)
    if len(text) > 1200:  # keine abgeschnittenen Saetze
        cut = text[:1200]
        m = list(re.finditer(r"[.!?]\s", cut))
        text = (cut[:m[-1].start() + 1] + " …" if m
                and m[-1].start() > 600
                else cut.rsplit(" ", 1)[0].rstrip(" ,;:") + " …")
    _r = {"key": f"{region}|text|{key_id}", "region": region,
            "line": None, "mode": None,
            "date": when.astimezone(BERLIN).date().isoformat(),
            "delay_min": 0, "cancelled": bool(
                re.search(r"ausfall|fällt aus|eingestellt|entfällt", text, re.I)),
            "agency": agency, "reason": text, "source": source,
            # Textquellen: Planabfahrt/Linienweg nur, wenn im Text selbst
            # genannt (steht dann woertlich in der Zeile), nie erfinden.
            "from": None, "to": None, "station": None, "planned": None,
            "published_at": when.isoformat(),
            "kategorie_rang": 60, "kategorie": "Störungsmeldung",
            "kategorie_emoji": "⚠️",
            "zeile": f"⚠️ {text}"}
    _sfx = _operator_enrich(_r)
    _r["zeile"] += f" {_sfx[:-1]}, Quelle: {source})" if _sfx else f" (Quelle: {source})"
    return _r


def fresh(when, now):
    return when and 0 <= (now - when).total_seconds() <= 3 * 3600


def bluesky(handle, region, agency, hashtag, now, errors):
    url = ("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?"
           + urllib.parse.urlencode({"actor": handle, "limit": 30,
                                     "filter": "posts_no_replies"}))
    out = {}
    try:
        data = json.loads(get(url))
    except Exception as e:
        errors.append(f"Bluesky {handle}: {e}")
        return out
    for item in data.get("feed", []):
        post = item.get("post", {})
        text = (post.get("record", {}) or {}).get("text", "")
        try:
            when = datetime.fromisoformat(
                (post.get("record", {}).get("createdAt") or "")
                .replace("Z", "+00:00"))
        except Exception:
            continue
        if not fresh(when, now):
            continue
        if hashtag and hashtag.lower() not in text.lower():
            continue
        if not relevant(text):
            continue
        r = rec(region, agency, f"Bluesky @{handle}",
                post.get("uri", text[:40]), text, when)
        out[r["key"]] = r
    return out


def rss(url, region, agency, now, errors):
    out = {}
    try:
        root = ET.fromstring(get(url))
    except Exception as e:
        errors.append(f"RSS {url}: {e}")
        return out
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        desc = item.findtext("description") or ""
        link = item.findtext("link") or title
        try:
            when = parsedate_to_datetime(item.findtext("pubDate") or "")
        except Exception:
            continue
        if when and when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        text = f"{title} – {clean(desc)}" if desc else title
        if not fresh(when, now):
            continue
        if not relevant(text):
            continue
        r = rec(region, agency, f"Störungsticker {agency}", link, text, when)
        out[r["key"]] = r
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.expanduser(
        "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
        "hidden_files/uffbasse/oepnv-textquellen-state.json"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    state = {}
    if os.path.exists(args.state):
        try:
            state = json.load(open(args.state))
        except Exception as e:
            print(json.dumps({"fatal": f"State nicht lesbar: {e}",
                              "regions": {}}, ensure_ascii=False))
            return
    seen = state.setdefault("seen", {})
    now, errors, found = datetime.now(timezone.utc), [], {}
    for handle, region, agency, tag in BLUESKY:
        found.update(bluesky(handle, region, agency, tag, now, errors))
    for url, region, agency in RSS:
        found.update(rss(url, region, agency, now, errors))
    regions = {}
    for key, r in sorted(found.items()):
        reg = regions.setdefault(r["region"],
                                 {"found_total": 0, "candidates": [],
                                  "suppressed": []})
        reg["found_total"] += 1
        if key in seen:
            reg["suppressed"].append({**r, "suppressed_reason": "bereits gepostet"})
        else:
            reg["candidates"].append(r)
            if not args.dry_run:
                seen[key] = {**r, "last_seen": now.isoformat()}
    cutoff = now.date().toordinal() - 3
    for k in list(seen):
        try:
            if datetime.fromisoformat(seen[k]["date"]).date().toordinal() < cutoff:
                del seen[k]
        except Exception:
            pass
    state["last_check"] = now.isoformat()
    if not args.dry_run:
        os.makedirs(os.path.dirname(args.state), exist_ok=True)
        json.dump(state, open(args.state, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"checked_at": state["last_check"], "errors": errors,
                      "regions": regions}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

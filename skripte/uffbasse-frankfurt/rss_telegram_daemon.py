#!/usr/bin/env python3
"""Tokenfreier Standalone-Dienst: RSS/Bluesky -> Telegram (Klaus 27.12.2026 00:24 CET).

Kein Agent-Cron pro Lauf. Quellen (frei, kein Key):
- Presseportal Blaulicht global + Dienststellen (wie rss_verkehr.py)
- Polizei Berlin/Brandenburg/Hamburg RSS, Stadt Wiesbaden RSS
- ASFINAG Verkehr (Atom)
- VIZ Berlin offiziell via Bluesky @vizberlin.bsky.social (Public API, kein Login;
  X direkt nur mit bezahlter API/Scraping -> nicht genutzt, kein Token-Handover)

Routing: Filter erkennt Ort/Autobahn/Region, verteilt in Stadtgruppe +
Bundesland-Kanal + Autobahn-Spiegel, wo sicher ableitbar. Nie Ort raten.
Vor jedem Post Live-Titel per getChat pruefen; passt Titel nicht zum
erwarteten Gebiet, wird nicht gepostet. Berlin nur BlitzerBerlin-Kanal
(Forward nach Blitzer030), nie direkt Blitzer030, nie alte Berlin-Gruppe.
Dedup persistent eigene State-Datei + gepostete IDs in rss-verkehr-seen.json
(Monitor-Dedup). Keine Fahrdienst-Werbung, keine internen/ukrainischen Ziele.
Bot-Token nur ueber telegram_post.py/dynamic_credentials (Surrogate).

Aufruf: --seed | --once [--dry-run] | --daemon [--interval 300]
State/Log: hidden_files/uffbasse/rss-telegram-daemon-state.json / .log.jsonl
Stop: kill $(cat hidden_files/uffbasse/rss-telegram-daemon.pid)
"""
import argparse, fcntl, hashlib, json, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE = Path.home() / "workspace/instagram/uffbasse-frankfurt"
HIDDEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = HIDDEN / "rss-telegram-daemon-state.json"
LOG = HIDDEN / "rss-telegram-daemon.log.jsonl"
PID = HIDDEN / "rss-telegram-daemon.pid"
LOCK = HIDDEN / "rss-telegram-daemon.lock"
RSS_SEEN = HIDDEN / "rss-verkehr-seen.json"
QUEUE = HIDDEN / "rss-telegram-queue.tsv"  # Sheets-Spaltenstruktur: source|||published|||feed|||title|||url|||content|||status
UFF_STATE = HIDDEN / "state.json"
sys.path.insert(0, str(BASE))
import telegram_post  # noqa: E402

UA = {"User-Agent": "Uffbasse-Monitor/1.0 (RSS Telegram Daemon)"}
FEEDS = [
    ("Presseportal Blaulicht", "https://www.presseportal.de/rss/blaulicht.rss2", ""),
    ("Feuerwehr Frankfurt am Main", "https://www.presseportal.de/rss/dienststelle_116052.rss2", "Frankfurt"),
    ("Feuerwehr Mainz", "https://www.presseportal.de/rss/dienststelle_171463.rss2", "Mainz"),
    ("Feuerwehr Stuttgart", "https://www.presseportal.de/rss/dienststelle_161590.rss2", "Stuttgart"),
    ("Stadt Wiesbaden RSS", "https://www.wiesbaden.de/?sp%3Aout=rss", "Wiesbaden"),
    ("Polizeipräsidium Frankfurt am Main", "https://www.presseportal.de/rss/dienststelle_4970.rss2", "Frankfurt"),
    ("Polizeipräsidium Südosthessen", "https://www.presseportal.de/rss/dienststelle_43561.rss2", "Offenbach"),
    ("Polizeipräsidium Südhessen", "https://www.presseportal.de/rss/dienststelle_4969.rss2", "Darmstadt"),
    ("Polizeipräsidium Westhessen", "https://www.presseportal.de/rss/dienststelle_43562.rss2", "Wiesbaden"),
    ("Polizei Mainz", "https://www.presseportal.de/rss/dienststelle_117705.rss2", "Mainz"),
    ("Polizei Hamburg", "https://www.presseportal.de/rss/dienststelle_6337.rss2", "Hamburg"),
    ("Polizei Berlin", "https://www.berlin.de/polizei/polizeimeldungen/index.php/rss", "Berlin"),
    ("Polizei Brandenburg", "https://polizei.brandenburg.de/pressemeldungen/rss", "Brandenburg"),
]
RELEVANT = re.compile(r"(sperr|vollsperr|umleitung|unfall.*(sperr|stau|behinder)|stau|geisterfahrer|"
                      r"falschfahrer|geschwindigkeitskontrolle|messstelle|blitzer|radarkontrolle|"
                      r"verkehrskontrolle|alkoholkontrolle|drogenkontrolle|evakuier|bombenentschärfung|"
                      r"verkehrsbehinder|fahrbahn.*(gesperrt|blockiert)|blockiert|gesperrt)", re.I)
EXCLUDE = re.compile(r"(zeugen|hinweise erbeten|unfallflucht|einbruch|diebstahl|vermisst|fahndung|betrug|"
                     r"raub|körperverletzung|festnahme|bilanz|verstorben|gesucht|schienenersatzverkehr)", re.I)
STRONG = re.compile(r"(sperr|umleitung|geisterfahrer|falschfahrer|evakuier|blockiert)", re.I)
OEPNV_ONLY = re.compile(r"(s-bahn|u-bahn|tram|straßenbahn|buslinie|ersatzverkehr|zugausfall|"
                        r"verspätung.*(bahn|zug)|bahnverkehr)", re.I)
ROAD_RE = re.compile(r"\b(A|B)\s?(\d{1,3})\b")
# Stadt -> (Bundesland-Name im Ziel-Titel, Hauptgruppe Rhein-Main?)
CITY_LAND = {"Frankfurt": ("Hessen", True), "Wiesbaden": ("Hessen", True),
             "Darmstadt": ("Hessen", True), "Offenbach": ("Hessen", True),
             "Hanau": ("Hessen", True), "Mainz": ("Rheinland-Pfalz", True),
             "Stuttgart": ("Baden-Württemberg", False), "Hamburg": (None, False)}
MAIN_ID = -1001201641884
BERLIN_CHANNEL = -1001398228940   # BlitzerBerlin, Forward -> Blitzer030
AUTOBAHN_CHANNEL = -1001385426530
AUTOBAHN_GROUP = -1001313009281
OESTERREICH = -1005655619854
EUROPA = -1001316443140
BRANDENBURG = -1005720049058


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def log(rec):
    rec["ts"] = datetime.now(timezone.utc).isoformat()
    with LOG.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_json(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def save_state(st):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def targets_index():
    s = load_json(UFF_STATE, {})
    idx = []
    for key in ("telegram_city_groups", "telegram_own_channels"):
        for g in s.get(key, []):
            if g.get("chat_id") and g.get("name"):
                idx.append({"name": g["name"], "chat_id": int(g["chat_id"]),
                            "city": g.get("city") or ""})
    return idx


def find_target(idx, token, prefer_city=True):
    """Ziel, dessen Inventar-Name das Gebiet enthaelt; Live-Titel wird spaeter geprueft."""
    cands = [t for t in idx if token.lower() in t["name"].lower()
             and "öpnv" not in t["name"].lower().split(token.lower())[0][-12:]]
    if prefer_city:
        exact = [t for t in cands if t["city"].lower() == token.lower()]
        if exact:
            cands = exact
    # kuerzester Name = spezifischstes Ziel, keine Kombi-Gruppen bevorzugen
    cands.sort(key=lambda t: len(t["name"]))
    return cands[0] if cands else None


def route(rep, idx):
    """Liste (chat_id, erwarteter Titel-Token, Label). Nur sichere Zuordnung."""
    out, seen_ids = [], set()

    def add(chat_id, token, label):
        if chat_id and chat_id not in seen_ids:
            seen_ids.add(chat_id)
            out.append((int(chat_id), token, label))

    blob = f"{rep['title']} {rep['text']}"
    city = rep.get("city_hint") or ""
    if rep["source"] == "ASFINAG":
        add(OESTERREICH, "Österreich", "Blitzer.Österreich")
        add(EUROPA, "Europa", "Blitzer.Europa")
        add(AUTOBAHN_CHANNEL, "Autobahnblitzer", "Autobahnblitzer-Kanal")
        add(AUTOBAHN_GROUP, "Autobahnblitzer", "Autobahnblitzer-Gruppe")
        return out
    if city == "Berlin" or rep["source"] == "VIZ Berlin (Bluesky)":
        add(BERLIN_CHANNEL, "BlitzerBerlin", "BlitzerBerlin-Kanal")
        if re.search(r"\b(Potsdam|Brandenburg|Oranienburg|Bernau|Falkensee|Königs Wusterhausen|"
                     r"Strausberg|Ludwigsfelde|Teltow|Hennigsdorf|Schönefeld)\b", blob):
            add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
    elif city == "Brandenburg":
        add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
    elif city:
        t = find_target(idx, city)
        if t:
            add(t["chat_id"], city, t["name"])
        land, main = CITY_LAND.get(city, (None, False))
        if land:
            lt = find_target(idx, land, prefer_city=False)
            if lt:
                add(lt["chat_id"], land, lt["name"])
        if main:
            add(MAIN_ID, "UFFBASSE", "Hauptgruppe 069")
    else:
        # Globaler Feed: nur exakter Stadtname aus bekannter Liste im Titel
        for known in CITY_LAND:
            if re.search(rf"\b{re.escape(known)}\b", rep["title"]):
                t = find_target(idx, known)
                if t:
                    add(t["chat_id"], known, t["name"])
                land, main = CITY_LAND[known]
                if land:
                    lt = find_target(idx, land, prefer_city=False)
                    if lt:
                        add(lt["chat_id"], land, lt["name"])
                if main:
                    add(MAIN_ID, "UFFBASSE", "Hauptgruppe 069")
                break
    if re.search(r"\bA\s?\d{1,3}\b", blob) and ("autobahn" in blob.lower()
                                                 or rep["source"] == "VIZ Berlin (Bluesky)"):
        add(AUTOBAHN_CHANNEL, "Autobahnblitzer", "Autobahnblitzer-Kanal")
        add(AUTOBAHN_GROUP, "Autobahnblitzer", "Autobahnblitzer-Gruppe")
    return out


def collect(max_age_h=3.0):
    now = datetime.now(timezone.utc)
    reports, sources = [], []
    for name, url, hint in FEEDS:
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            sources.append({"name": name, "status": f"error: {e}"})
            continue
        items = list(root.iter("item"))
        sources.append({"name": name, "status": "ok", "count": len(items)})
        for it in items:
            title, desc, link = clean(it.findtext("title")), clean(it.findtext("description")), clean(it.findtext("link"))
            try:
                pub = parsedate_to_datetime(it.findtext("pubDate") or "")
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= max_age_h):
                continue
            blob = f"{title} {desc}"
            if not RELEVANT.search(blob) or (EXCLUDE.search(blob) and not STRONG.search(blob)):
                continue
            rid = "rss-" + hashlib.sha1((link or title).encode()).hexdigest()[:16]
            reports.append({"id": rid, "source": name, "city_hint": hint, "title": title,
                            "text": desc[:500], "url": link, "published": pub.isoformat()})
    # ASFINAG Atom, nur schwere Lage
    try:
        root = ET.fromstring(fetch("https://publiccontent.asfinag.at/rss/feed/de/trafficmessages"))
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entries = root.findall("a:entry", ns)
        sources.append({"name": "ASFINAG", "status": "ok", "count": len(entries)})
        for e in entries:
            title = clean(e.findtext("a:title", "", ns))
            content = clean(e.findtext("a:content", "", ns))
            upd = e.findtext("a:updated", "", ns) or ""
            try:
                pub = datetime.fromisoformat(upd.replace("Z", "+00:00"))
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= max_age_h):
                continue
            if not re.search(r"(vollsperr|gesperrt|geisterfahrer|falschfahrer|unfall|blockiert|totalsperre)",
                             f"{title} {content}", re.I):
                continue
            rid = "asfinag-" + hashlib.sha1((e.findtext("a:id", "", ns) or title).encode()).hexdigest()[:16]
            reports.append({"id": rid, "source": "ASFINAG", "city_hint": "", "title": title,
                            "text": content[:500], "url": "", "published": pub.isoformat()})
    except Exception as e:
        sources.append({"name": "ASFINAG", "status": f"error: {e}"})
    # VIZ Berlin via Bluesky Public API (offiziell, kein Login/Token)
    try:
        data = json.loads(fetch("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
                                "?actor=vizberlin.bsky.social&limit=30"))
        feed = data.get("feed", [])
        sources.append({"name": "VIZ Berlin (Bluesky)", "status": "ok", "count": len(feed)})
        for item in feed:
            post = item.get("post", {})
            rec = post.get("record", {})
            text = clean(rec.get("text"))
            try:
                pub = datetime.fromisoformat((rec.get("createdAt") or "").replace("Z", "+00:00"))
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= max_age_h):
                continue
            if not RELEVANT.search(text):
                continue
            if OEPNV_ONLY.search(text) and not re.search(r"(straße|strasse|autobahn|\bA\d+\b|sperrung.*(straße|fahrbahn))",
                                                         text, re.I):
                continue
            rid = "viz-" + hashlib.sha1((post.get("uri") or text).encode()).hexdigest()[:16]
            reports.append({"id": rid, "source": "VIZ Berlin (Bluesky)", "city_hint": "Berlin",
                            "title": text[:180], "text": text[:500],
                            "url": "https://bsky.app/profile/vizberlin.bsky.social",
                            "published": pub.isoformat()})
    except Exception as e:
        sources.append({"name": "VIZ Berlin (Bluesky)", "status": f"error: {e}"})
    reports.sort(key=lambda r: r["published"], reverse=True)
    return reports, sources


def format_post(rep):
    icon = "👮" if re.search(r"(kontrolle|messstelle|blitzer)", rep["title"], re.I) else "🚧"
    lines = [f"{icon} {rep['title']}"]
    if rep["text"] and rep["text"][:120] not in rep["title"]:
        lines.append(rep["text"][:400])
    lines.append(f"Quelle: {rep['source']}" + (f" – {rep['url']}" if rep["url"] else ""))
    return "\n".join(lines)[:3500]


def live_title(chat_id):
    res = telegram_post.call("getChat", {"chat_id": chat_id})
    if res.get("ok"):
        return (res.get("result") or {}).get("title") or ""
    return None


def run_once(dry=False, seed=False):
    st = load_json(STATE, {"seen": [], "posted": [], "runs": 0})
    seen = set(st.get("seen", []))
    rss_seen = load_json(RSS_SEEN, {})
    monitor_seen = set(rss_seen.get("seen_ids", []))
    reports, sources = collect()
    idx = targets_index()
    result = {"sources": sources, "found": len(reports), "posted": [], "skipped": []}
    if seed:
        st["seen"] = sorted(seen | {r["id"] for r in reports})
        st["seeded_at"] = datetime.now(timezone.utc).isoformat()
        save_state(st)
        result["seeded"] = len(reports)
        log({"event": "seed", **result})
        return result
    for rep in reports:
        if rep["id"] in seen or rep["id"] in monitor_seen:
            result["skipped"].append({"id": rep["id"], "reason": "dedup"})
            continue
        targets = route(rep, idx)
        if not targets:
            # Nicht in Monitor-Seen schreiben: Monitor darf spaeter routen.
            seen.add(rep["id"])
            result["skipped"].append({"id": rep["id"], "title": rep["title"][:80],
                                      "reason": "kein sicheres Routing"})
            continue
        text = format_post(rep)
        posts = []
        for chat_id, token, label in targets:
            if dry:
                posts.append({"chat_id": chat_id, "label": label, "dry_run": True})
                continue
            title = live_title(chat_id)
            if title is None or token.lower() not in title.lower():
                posts.append({"chat_id": chat_id, "label": label,
                              "error": f"Live-Titel passt nicht: {title!r} != {token}"})
                continue
            res = telegram_post.call("sendMessage", {"chat_id": chat_id, "text": text,
                                                     "disable_web_page_preview": True})
            if res.get("ok"):
                posts.append({"chat_id": chat_id, "label": label, "live_title": title,
                              "message_id": (res.get("result") or {}).get("message_id")})
            else:
                posts.append({"chat_id": chat_id, "label": label,
                              "error": res.get("description") or str(res)[:200]})
            time.sleep(0.4)
        ok_posts = [p for p in posts if p.get("message_id")]
        if dry or ok_posts:
            seen.add(rep["id"])
        if ok_posts:
            monitor_seen.add(rep["id"])
            st.setdefault("posted", []).append({"id": rep["id"], "title": rep["title"],
                                                "source": rep["source"], "posts": ok_posts,
                                                "at": datetime.now(timezone.utc).isoformat()})
        result["posted"].append({"id": rep["id"], "title": rep["title"][:100], "posts": posts})
    st["seen"] = sorted(seen)[-5000:]
    st["runs"] = st.get("runs", 0) + 1
    st["last_run"] = datetime.now(timezone.utc).isoformat()
    st["last_sources"] = sources
    if not dry:
        save_state(st)
        rss_seen["seen_ids"] = sorted(monitor_seen)
        RSS_SEEN.write_text(json.dumps(rss_seen, ensure_ascii=False, indent=1))
    if not dry:
        with QUEUE.open("a") as q:
            for rep in reports:
                status = "posted" if any(x["id"] == rep["id"] and any(p.get("message_id") for p in x["posts"]) for x in result["posted"]) else "skipped/dedup"
                q.write("|||".join([rep["source"], rep["published"], rep["source"],
                                    rep["title"].replace("|", "/"), rep["url"],
                                    rep["text"].replace("|", "/")[:300], status]) + "\n")
    log({"event": "dry_run" if dry else "run", "found": result["found"],
         "posted": result["posted"], "skipped": result["skipped"], "sources": sources})
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--daemon", action="store_true")
    ap.add_argument("--interval", type=int, default=300)
    args = ap.parse_args()
    HIDDEN.mkdir(parents=True, exist_ok=True)
    lock_f = LOCK.open("w")
    try:
        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(json.dumps({"ok": False, "error": "already running"}))
        return 1
    if args.daemon:
        PID.write_text(str(__import__("os").getpid()))
        log({"event": "daemon_start", "interval": args.interval})
        while True:
            try:
                print(json.dumps(run_once(), ensure_ascii=False), flush=True)
            except Exception as e:
                log({"event": "error", "error": str(e)})
            time.sleep(args.interval)
    else:
        print(json.dumps(run_once(dry=args.dry_run, seed=args.seed), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

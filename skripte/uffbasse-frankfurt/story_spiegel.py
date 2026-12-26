#!/usr/bin/env python3
"""Instagram-Story-Spiegel (Klaus, 26.12.2026 23:10 CET).

Spiegelt neue Stories ausgewählter Instagram-Accounts automatisch in die
passenden Uffbasse-Telegram-Ziele. Flöckchen prüft die gespiegelten Posts im
Nachhinein (Review-Datei) und löscht unnütze (Werbung, Gewinnspiel,
Apotheken-Notdienst, News ohne Verkehrsbezug) per deleteMessage.

Quelle: instagram-cli stories-tray + story-media als @uffbasse.069.
Hinweis: Die CLI liefert für Stories aktuell keine Medien-URL
(media_url=null) – gespiegelt wird daher Caption-Text + Story-Permalink mit
Quellenangabe. Liefert die CLI künftig eine Medien-URL, wird das Medium NICHT
ungeprüft gepostet (Kennzeichen-Regel), sondern zur Prüfung geparkt
(Status "geparkt_kennzeichen_pruefung"), bis Flöckchen es verpixelt/freigibt.

Chat-IDs werden aus dem Uffbasse-State gelesen, nicht hier hartcodiert.
Tokenfreundlich: Ausgabe nur neue/gepostete Einträge, kompakt als JSON-Zeilen.

Modi:
  --dry-run   nur zeigen, was passieren würde (kein Post, kein State-Write
              außer optional --seed)
  --seed      Bestand als gesehen markieren, nichts posten (Ersteinrichtung)
  (default)   neue Stories der letzten --max-age-hours (Default 3) posten
  --review    offene Review-Einträge (gepostet, ungeprüft) kompakt listen
  --delete ID Review-Eintrag (Story-Media-ID) in allen Zielen löschen
"""
import argparse, hashlib, json, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ACCOUNT_ID = "17841459508219542"  # @uffbasse.069
CLI = "/opt/hatch/bin/instagram-cli"
BASE = Path.home() / "workspace"
STATE_UFF = BASE / "goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/state.json"
STATE = BASE / "goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/story-spiegel-state.json"
TELEGRAM_POST = BASE / "instagram/uffbasse-frankfurt/telegram_post.py"

# Instagram-Quelle -> Routing-Schlüssel
SOURCES = {
    "blitzer.berlin": "berlin",
    "blitzer_berlin_": "berlin",
    "ffm.aktuell": "frankfurt",
    "koeln.aktuell": "koeln",
    "blitzer428umgebung": "gross_gerau",
}
TRAFFIC_WORDS = re.compile(
    r"blitzer|kontrolle|polizei|stau|sperr|unfall|baustelle|verkehr|"
    r"geschwindigkeit|radar|anhänger|anhaenger|rotlicht|geisterfahrer", re.I)
# Klaus, 26.12.2026 23:15 CET: Blitzeranhänger-Stories werden auch dann
# übernommen, wenn sie bis zu 24 Stunden alt sind (statt 3-Stunden-Grenze).
TRAILER_WORDS = re.compile(
    r"anhänger|anhaenger|superblitzer|blitzeranhänger|messanhänger|"
    r"semistationär|semistationaer|trailer", re.I)
TRAILER_MAX_AGE_HOURS = 24


def load_json(p, default):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))


def targets():
    """Routing-Ziele frisch aus dem State-Inventar (Name -> chat_id)."""
    s = load_json(STATE_UFF, {})
    city = {g.get("name"): g.get("chat_id") for g in s.get("telegram_city_groups", [])}
    def find(*names):
        for n in names:
            if city.get(n):
                return {"name": n, "chat_id": city[n]}
        for name, cid in city.items():
            if name and any(n.split()[0] in name for n in names):
                return {"name": name, "chat_id": cid}
        return None
    berlin_channel = s.get("blitzer030_kanal_bc") or {}
    berlin_old = s.get("telegram_berlin_group") or {}
    return {
        # Blitzer030 NUR per Forward aus dem BlitzerBerlin-Kanal, nie direkt.
        "berlin": [t for t in [
            {"name": berlin_channel.get("title") or "BlitzerBerlin-Kanal",
             "chat_id": berlin_channel.get("chat_id")},
            {"name": berlin_old.get("name") or "Blitzer Berlin - Achtung Kontrolle",
             "chat_id": berlin_old.get("chat_id"), "crossref": True},
        ] if t["chat_id"]],
        "frankfurt": [t for t in [find("Blitzer.Frankfurt & ÖPNV")] if t],
        "frankfurt_main": [{"name": "UFFBASSE Hauptgruppe",
                            "chat_id": s.get("telegram_chat_id")}] if s.get("telegram_chat_id") else [],
        "koeln": [t for t in [find("Blitzer.Köln & ÖPNV")] if t],
        "gross_gerau": [t for t in [find("Uffbasse.Groß-Gerau", "Blitzer.Groß-Gerau")] if t],
    }


def cli_json(*args):
    r = subprocess.run([CLI, *args], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"instagram-cli {args[0]} exit={r.returncode}: {r.stderr[:300]}")
    return json.loads(r.stdout)


def fetch_stories():
    tray = cli_json("stories-tray", "--account-id", ACCOUNT_ID, "--count", "200")
    found = []
    for t in tray.get("tray", []):
        user = (t.get("owner") or {}).get("username")
        if user not in SOURCES:
            continue
        for mid in t.get("media_fbids") or []:
            found.append({"username": user, "media_id": str(mid)})
    if not found:
        return []
    ids = ",".join(f["media_id"] for f in found)
    media = cli_json("story-media", "--account-id", ACCOUNT_ID, "--ids", ids)
    by_id = {str(p.get("media_id")): p for p in media.get("posts", [])}
    out = []
    for f in found:
        p = by_id.get(f["media_id"], {})
        out.append({
            "username": f["username"],
            "media_id": f["media_id"],
            "caption": (p.get("post_caption_text") or "").strip(),
            "permalink": p.get("media_permalink") or "",
            "media_type": (p.get("media_type") or "").lower(),
            "media_url": p.get("media_url"),
            "created_at": p.get("created_at") or (p.get("unified_media") or {}).get("created_at"),
        })
    return out


def parse_time(v):
    if not v:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(str(v), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone(timedelta(hours=1)))
        except ValueError:
            pass
    return None


def content_hash(story):
    cap = re.sub(r"\s+", " ", story["caption"].lower()).strip()
    if cap:
        return "cap:" + hashlib.sha256(cap.encode()).hexdigest()[:16]
    # Ohne Caption: gleiche Routing-Gruppe + 30-Min-Zeitfenster = Dublette
    dt = parse_time(story["created_at"])
    bucket = dt.strftime("%Y%m%d%H") + str(dt.minute // 30) if dt else "?"
    return f"leer:{SOURCES[story['username']]}:{bucket}"


def telegram_send(chat_id, text):
    r = subprocess.run(
        [sys.executable, str(TELEGRAM_POST), "send-message",
         "--chat-id", str(chat_id), "--text", text],
        capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or r.stdout)[:300]}
    try:
        d = json.loads(r.stdout)
        res = d.get("result", d)
        return {"ok": True, "message_id": res.get("message_id")}
    except Exception:
        return {"ok": False, "error": "Antwort nicht parsebar: " + r.stdout[:200]}


def telegram_delete(chat_id, message_id):
    r = subprocess.run(
        [sys.executable, str(TELEGRAM_POST), "delete",
         "--chat-id", str(chat_id), "--message-id", str(message_id)],
        capture_output=True, text=True, timeout=120)
    return r.returncode == 0


def post_text(story, crossref=False):
    dt = parse_time(story["created_at"])
    zeit = dt.strftime("%d.%m. %H:%M Uhr") if dt else "Zeit unbekannt"
    lines = [f"📸 Story von @{story['username']} ({zeit})"]
    if story["caption"]:
        lines.append(story["caption"][:1500])
    if story["permalink"]:
        lines.append(story["permalink"])
    if crossref:
        lines.append("📲 Unsere neue Gruppe Blitzer030: https://t.me/+7rm1ClF6PO40ZDUy")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--review", action="store_true")
    ap.add_argument("--delete", metavar="MEDIA_ID")
    ap.add_argument("--max-age-hours", type=float, default=3)
    args = ap.parse_args()

    st = load_json(STATE, {"seen_media_ids": [], "seen_hashes": [], "entries": []})

    if args.review:
        for e in st["entries"]:
            if e.get("status") in ("gepostet_ungeprueft", "geparkt_kennzeichen_pruefung"):
                print(json.dumps({k: e.get(k) for k in
                      ("media_id", "username", "created_at", "status", "caption_kurz", "ziele")},
                      ensure_ascii=False))
        return 0

    if args.delete:
        hit = [e for e in st["entries"] if e["media_id"] == args.delete]
        if not hit:
            print(json.dumps({"delete": args.delete, "ok": False, "error": "nicht gefunden"}))
            return 1
        for e in hit:
            for z in e.get("ziele", []):
                if z.get("message_id"):
                    z["deleted"] = telegram_delete(z["chat_id"], z["message_id"])
            e["status"] = "geloescht_review"
        save_state(st)
        print(json.dumps({"delete": args.delete, "ok": True,
                          "ziele": [z for e in hit for z in e.get("ziele", [])]}, ensure_ascii=False))
        return 0

    stories = fetch_stories()
    seen_ids = set(st["seen_media_ids"])
    seen_hashes = set(st["seen_hashes"])
    tg = targets()
    now = datetime.now(timezone(timedelta(hours=1)))
    summary = {"tray_stories": len(stories), "neu": 0, "gepostet": 0,
               "geparkt": 0, "dublette": 0, "zu_alt": 0, "seed": 0, "fehler": []}

    for story in sorted(stories, key=lambda x: x["created_at"] or ""):
        h = content_hash(story)
        if story["media_id"] in seen_ids:
            continue
        dt = parse_time(story["created_at"])
        age_h = (now - dt).total_seconds() / 3600 if dt else 999
        entry = {"media_id": story["media_id"], "username": story["username"],
                 "created_at": story["created_at"], "caption": story["caption"],
                 "caption_kurz": story["caption"][:120], "permalink": story["permalink"],
                 "hash": h, "ziele": [], "status": None,
                 "erfasst_am": now.isoformat(timespec="seconds")}

        if args.seed:
            entry["status"] = "seed_gesehen"
            summary["seed"] += 1
        elif age_h > (TRAILER_MAX_AGE_HOURS if TRAILER_WORDS.search(story["caption"])
                      else args.max_age_hours):
            entry["status"] = "zu_alt_nicht_gepostet"
            summary["zu_alt"] += 1
        elif h in seen_hashes:
            entry["status"] = "dublette_nicht_gepostet"
            summary["dublette"] += 1
        elif story.get("media_url"):
            # Kennzeichen-Regel: Bild/Video nie ungeprüft posten.
            entry["status"] = "geparkt_kennzeichen_pruefung"
            summary["geparkt"] += 1
        else:
            summary["neu"] += 1
            route = SOURCES[story["username"]]
            dests = list(tg.get(route, []))
            if route == "frankfurt" and TRAFFIC_WORDS.search(story["caption"]):
                dests += tg.get("frankfurt_main", [])
            if args.dry_run:
                entry["status"] = "dry_run_wuerde_posten"
                entry["ziele"] = [{"name": d["name"], "chat_id": d["chat_id"]} for d in dests]
                print(json.dumps({"dry_run": entry["username"], "media_id": entry["media_id"],
                                  "created_at": entry["created_at"],
                                  "caption_kurz": entry["caption_kurz"],
                                  "ziele": [d["name"] for d in dests]}, ensure_ascii=False))
                continue  # Dry-Run schreibt keinen State
            for d in dests:
                res = telegram_send(d["chat_id"], post_text(story, d.get("crossref")))
                entry["ziele"].append({"name": d["name"], "chat_id": d["chat_id"], **res})
                if not res.get("ok"):
                    summary["fehler"].append({"ziel": d["name"], "error": res.get("error")})
            entry["status"] = "gepostet_ungeprueft" if any(
                z.get("ok") for z in entry["ziele"]) else "post_fehler"
            if entry["status"] == "gepostet_ungeprueft":
                summary["gepostet"] += 1
            print(json.dumps({"gepostet": entry["username"], "media_id": entry["media_id"],
                              "ziele": entry["ziele"]}, ensure_ascii=False))

        if not args.dry_run:
            st["entries"].append(entry)
            seen_ids.add(story["media_id"])
            if entry["status"] in ("gepostet_ungeprueft", "seed_gesehen",
                                   "geparkt_kennzeichen_pruefung"):
                seen_hashes.add(h)

    if not args.dry_run:
        st["seen_media_ids"] = sorted(seen_ids)[-2000:]
        st["seen_hashes"] = sorted(seen_hashes)[-2000:]
        st["entries"] = st["entries"][-500:]
        st["last_run"] = now.isoformat(timespec="seconds")
        save_state(st)
    print(json.dumps({"bilanz": summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

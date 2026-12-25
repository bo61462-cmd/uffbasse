#!/usr/bin/env python3
"""Logbuch-Automatik: Beitritte/Austritte aller verwalteten Telegram-
Gruppen/Kanaele ins interne Logbuch protokollieren (Betreiber-Wunsch
25.12.2026). Eingabe: JSON-Ausgabe von telegram_post.py updates
(joins[]/leaves[]). Dedup ueber update_id+chat_id+user_id+event in
eigener State-Datei. Logbuch-Chat-ID kommt aus dem Uffbasse-State,
nie hartcodiert. Interne Ziele werden nie namentlich genannt.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from telegram_post import call  # noqa: E402

BASE = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = BASE / "state.json"
DEDUP = BASE / "logbuch-zu-abgaenge-state.json"
TZ = ZoneInfo("Europe/Berlin")


def fmt(ev, kind):
    ts = datetime.fromtimestamp(ev.get("date") or 0, TZ).strftime("%d.%m. %H:%M")
    title = ev.get("chat_title") or "unbekanntes Ziel"
    if "ukrain" in title.lower():
        title = "internes Ziel"
    user = ev.get("first_name") or "?"
    if ev.get("username"):
        user += f" (@{ev['username']})"
    icon = "➕ Beitritt" if kind == "join" else (
        "⛔ Entfernung" if ev.get("event") == "entfernt" else "➖ Austritt")
    return f"{icon} · {ts} Uhr · {title} · {user}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--updates", required=True, help="JSON-Datei oder - fuer stdin")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    raw = sys.stdin.read() if a.updates == "-" else Path(a.updates).read_text()
    data = json.loads(raw)
    state = json.loads(STATE.read_text())
    logbuch_id = (state.get("logbuch_zu_abgaenge_2026_12_16") or {}).get("chat_id")
    if not logbuch_id:
        print(json.dumps({"ok": False, "error": "keine Logbuch-ID im State"}))
        return 1
    dedup = {"seen": []}
    if DEDUP.exists():
        dedup = json.loads(DEDUP.read_text())
    seen = set(dedup.get("seen") or [])
    lines, new_keys = [], []
    for kind, key in (("join", "joins"), ("leave", "leaves")):
        for ev in data.get(key) or []:
            if ev.get("chat_id") == logbuch_id:
                continue
            k = f"{ev.get('update_id')}:{ev.get('chat_id')}:{ev.get('user_id')}:{kind}"
            if k in seen:
                continue
            seen.add(k)
            new_keys.append(k)
            lines.append(fmt(ev, kind))
    if not lines:
        print(json.dumps({"ok": True, "events": 0, "posted": False}))
        return 0
    text = "📒 Zu-/Abgänge\n" + "\n".join(lines)
    if a.dry_run:
        print(json.dumps({"ok": True, "events": len(lines), "dry_run": True,
                          "text": text}, ensure_ascii=False))
        return 0
    res = call("sendMessage", {"chat_id": logbuch_id, "text": text[:4096]})
    if not res.get("ok"):
        print(json.dumps({"ok": False, "events": len(lines), "error": res}))
        return 1
    dedup["seen"] = sorted(seen)[-5000:]
    dedup["last_post"] = datetime.now(TZ).isoformat()
    dedup["last_message_id"] = (res.get("result") or {}).get("message_id")
    DEDUP.write_text(json.dumps(dedup, ensure_ascii=False, indent=1))
    print(json.dumps({"ok": True, "events": len(lines), "posted": True,
                      "message_id": dedup["last_message_id"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

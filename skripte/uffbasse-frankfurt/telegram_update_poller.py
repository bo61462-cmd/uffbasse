#!/usr/bin/env python3
"""Tokenfreier Telegram-Update-Abholer (Betreiber-Wunsch 25.12.2026).

Laeuft als Hook-Poll-Skript ohne Agent: holt alle @Uffbasse_bot-Updates
einmalig ab (botweiter Offset liegt NUR hier), schreibt sie roh in eine
lokale Queue (JSONL) und protokolliert Zu-/Abgaenge sofort ins interne
Logbuch. Der 5-Min-Monitor liest danach die Queue
(telegram_post.py queue-updates --offset <state.telegram_offset>)
statt selbst getUpdates zu rufen; so geht keine Klaus-/Bot-DM verloren
und nichts wird doppelt bestaetigt.

Ablauf je Lauf: flock -> Offset laden (Init: state.telegram_offset)
-> getUpdates-Batches -> Queue append + fsync -> Offset atomar speichern
-> Logbuch-Events der neuen Updates posten (Dedup in
logbuch_zu_abgaenge.py). Crash vor Offset-Save = erneuter Abruf,
Dedup ueber update_id in Queue-Leser und Logbuch-State.
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from telegram_post import fetch_raw_updates, parse_updates  # noqa: E402

BASE = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
QUEUE = BASE / "telegram-updates-queue.jsonl"
PSTATE = BASE / "telegram-update-queue-state.json"
STATE = BASE / "state.json"
LOCK = BASE / "telegram-update-poller.lock"
TZ = ZoneInfo("Europe/Berlin")


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def save_atomic(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    os.replace(tmp, path)


def prune_queue(monitor_offset):
    """Queue begrenzen: nur Updates der letzten 14 Tage behalten, aber
    nie etwas loeschen, das der Monitor noch nicht gelesen hat."""
    if not QUEUE.exists() or QUEUE.stat().st_size < 5_000_000:
        return
    cutoff = time.time() - 14 * 86400
    keep = []
    for line in QUEUE.read_text().splitlines():
        if not line.strip():
            continue
        u = json.loads(line)
        msg = u.get("message") or u.get("channel_post") or {}
        date = msg.get("date") or (u.get("chat_member") or {}).get("date") or 0
        if date >= cutoff or u.get("update_id", 0) >= monitor_offset:
            keep.append(line)
    tmp = QUEUE.with_suffix(".jsonl.tmp")
    tmp.write_text("\n".join(keep) + ("\n" if keep else ""))
    os.replace(tmp, QUEUE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="nur Queue/State lesen, kein Abruf, kein Post")
    a = ap.parse_args()
    BASE.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lock_f:
        try:
            fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"ok": True, "skipped": "locked"}))
            return 0
        state = load_json(STATE, {})
        ps = load_json(PSTATE, {})
        offset = ps.get("offset") or state.get("telegram_offset") or 0
        if a.dry_run:
            print(json.dumps({"ok": True, "dry_run": True, "offset": offset,
                              "queue_exists": QUEUE.exists(),
                              "last_poll_ok": ps.get("last_poll_ok")}))
            return 0
        new_updates = []
        try:
            for _ in range(10):
                batch = fetch_raw_updates(offset, limit=100)
                if not batch:
                    break
                new_updates.extend(batch)
                offset = max(u.get("update_id", 0) for u in batch) + 1
                if len(batch) < 100:
                    break
        except Exception as e:
            ps.update({"offset": offset, "last_error": str(e)[:200],
                       "last_error_at": datetime.now(TZ).isoformat(),
                       "consecutive_failures":
                           int(ps.get("consecutive_failures") or 0) + 1})
            save_atomic(PSTATE, ps)
            print(json.dumps({"ok": False, "error": str(e)[:200],
                              "consecutive_failures":
                                  ps["consecutive_failures"]}))
            return 1
        if new_updates:
            with open(QUEUE, "a") as f:
                for u in new_updates:
                    f.write(json.dumps(u, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
        ps.update({"offset": offset,
                   "last_poll_ok": datetime.now(TZ).isoformat(),
                   "consecutive_failures": 0, "last_error": None,
                   "last_batch": len(new_updates)})
        save_atomic(PSTATE, ps)
        prune_queue(state.get("telegram_offset") or 0)
        # Standort-Umkreis (Klaus 27.12.2026 23:38 CET): private
        # Location-DMs und /standort sofort token-frei beantworten.
        # Dedup je update_id, User-Koordinaten werden nicht gespeichert.
        if new_updates:
            try:
                from standort import ASK_TEXT, KEYBOARD, reply_text
                from telegram_post import call as tg_call
                sstate_path = BASE / "standort-state.json"
                sstate = load_json(sstate_path, {"done": [], "giron4": {}})
                done = set(sstate.get("done") or [])
                today = datetime.now(TZ).strftime("%Y-%m-%d")
                for u in new_updates:
                    msg = u.get("message") or {}
                    chat = msg.get("chat") or {}
                    if chat.get("type") != "private":
                        continue
                    uid = u.get("update_id")
                    if uid in done:
                        continue
                    text = (msg.get("text") or "").strip().lower()
                    loc = msg.get("location") or {}
                    if text.startswith("/standort"):
                        tg_call("sendMessage", {
                            "chat_id": chat["id"], "text": ASK_TEXT,
                            "reply_markup": KEYBOARD})
                        done.add(uid)
                    elif loc.get("latitude") is not None:
                        giron = sstate.setdefault("giron4", {}).get(
                            str(chat["id"])) != today
                        tg_call("sendMessage", {
                            "chat_id": chat["id"],
                            "text": reply_text(float(loc["latitude"]),
                                               float(loc["longitude"]),
                                               giron4=giron),
                            "reply_markup": {"remove_keyboard": True}})
                        if giron:
                            sstate["giron4"][str(chat["id"])] = today
                        done.add(uid)
                sstate["done"] = sorted(done)[-500:]
                save_atomic(sstate_path, sstate)
            except Exception:
                pass
        logbuch = None
        # Willkommen-Pending auch ohne neue Joins abarbeiten (Rate-Limit-Queue)
        try:
            from willkommen import welcome_joins as _wj
            _wj({"joins": []})
        except Exception:
            pass
        if new_updates:
            parsed = parse_updates(new_updates, offset)
            if parsed["joins"] or parsed["leaves"]:
                proc = subprocess.run(
                    [sys.executable,
                     str(Path(__file__).parent / "logbuch_zu_abgaenge.py"),
                     "--updates", "-"],
                    input=json.dumps(parsed), capture_output=True,
                    text=True, timeout=60)
                logbuch = proc.stdout.strip()[-300:]
                # Willkommen 069/030 (Klaus 27.12.2026): jeder Neuzugang
                # bekommt automatisch die Willkommensnachricht mit
                # Verzeichnis aller Gruppen.
                try:
                    from willkommen import welcome_joins
                    welcome_joins(parsed)
                except Exception:
                    pass
                if proc.returncode != 0:
                    print(json.dumps({"ok": False, "fetched": len(new_updates),
                                      "offset": offset,
                                      "logbuch_error": logbuch}))
                    return 1
        print(json.dumps({"ok": True, "fetched": len(new_updates),
                          "offset": offset, "logbuch": logbuch}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

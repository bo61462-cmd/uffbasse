#!/usr/bin/env python3
"""Tokenfreier Wachhund für rss_telegram_daemon.py (Klaus, 27.12.2026).

Prüft PID + letzten erfolgreichen Lauf. Startet den Daemon bei Ausfall neu,
mit Cooldown gegen Neustart-Schleifen. Gibt genau ein JSON-Objekt aus.
Kein Agent, keine Tokens, kein Bot-Token in dieser Datei.
"""
import argparse
import json
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path.home() / "workspace/instagram/uffbasse-frankfurt"
HIDDEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = HIDDEN / "rss-telegram-daemon-state.json"
LOG = HIDDEN / "rss-telegram-daemon.log.jsonl"
PID_FILE = HIDDEN / "rss-telegram-daemon.pid"
OUT = HIDDEN / "rss-telegram-daemon.out"
WATCH_STATE = HIDDEN / "rss-daemon-watchdog-state.json"
WATCH_LOG = HIDDEN / "rss-daemon-watchdog.log.jsonl"
MAX_LAST_RUN_AGE = 12 * 60
START_GRACE = 4 * 60
RESTART_COOLDOWN = 15 * 60


def now():
    return datetime.now(timezone.utc)


def parse_ts(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def daemon_pid():
    try:
        pid = int(PID_FILE.read_text().strip())
    except Exception:
        return None
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="ignore")
    except Exception:
        return None
    return pid if "rss_telegram_daemon.py" in cmdline else None


def last_start_age():
    try:
        lines = LOG.read_text(errors="ignore").splitlines()[-80:]
    except Exception:
        return None
    for line in reversed(lines):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("event") == "daemon_start":
            ts = parse_ts(rec.get("ts"))
            return (now() - ts).total_seconds() if ts else None
    return None


def record(result):
    result["ts"] = now().isoformat()
    HIDDEN.mkdir(parents=True, exist_ok=True)
    with WATCH_LOG.open("a") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")
    return result


def stop(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except Exception:
        return
    for _ in range(20):
        if not Path(f"/proc/{pid}").exists():
            return
        time.sleep(0.25)
    try:
        os.kill(pid, signal.SIGKILL)
    except Exception:
        pass


def start():
    out = OUT.open("ab")
    proc = subprocess.Popen(
        ["python3", "rss_telegram_daemon.py", "--daemon", "--interval", "300"],
        cwd=str(BASE), stdout=out, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, start_new_session=True, close_fds=True,
    )
    time.sleep(5)
    pid = daemon_pid()
    return pid or (proc.pid if proc.poll() is None else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    pid = daemon_pid()
    state = load_json(STATE, {})
    last_run = parse_ts(state.get("last_run"))
    age = (now() - last_run).total_seconds() if last_run else None
    start_age = last_start_age()

    if pid and age is not None and age <= MAX_LAST_RUN_AGE:
        result = {"status": "healthy", "pid": pid, "last_run_age_sec": int(age)}
        print(json.dumps(record(result), ensure_ascii=False))
        return 0
    if pid and start_age is not None and start_age <= START_GRACE:
        result = {"status": "waiting", "pid": pid,
                  "last_run_age_sec": int(age) if age is not None else None,
                  "start_age_sec": int(start_age)}
        print(json.dumps(record(result), ensure_ascii=False))
        return 0

    reason = "pid_missing" if not pid else "last_run_stale"
    if args.dry_run:
        result = {"status": "unhealthy_dry_run", "pid": pid, "reason": reason,
                  "last_run_age_sec": int(age) if age is not None else None}
        print(json.dumps(record(result), ensure_ascii=False))
        return 0

    watch = load_json(WATCH_STATE, {})
    last_restart = parse_ts(watch.get("last_restart"))
    if last_restart and (now() - last_restart).total_seconds() < RESTART_COOLDOWN:
        result = {"status": "waiting_cooldown", "pid": pid, "reason": reason,
                  "last_run_age_sec": int(age) if age is not None else None}
        print(json.dumps(record(result), ensure_ascii=False))
        return 0

    if pid:
        stop(pid)
    new_pid = start()
    watch["last_restart"] = now().isoformat()
    watch["last_reason"] = reason
    watch["last_pid"] = new_pid
    WATCH_STATE.write_text(json.dumps(watch, ensure_ascii=False, indent=1))
    result = {"status": "restarted" if new_pid else "restart_failed",
              "pid": new_pid, "old_pid": pid, "reason": reason,
              "last_run_age_sec": int(age) if age is not None else None}
    print(json.dumps(record(result), ensure_ascii=False))
    return 0 if new_pid else 1


if __name__ == "__main__":
    raise SystemExit(main())

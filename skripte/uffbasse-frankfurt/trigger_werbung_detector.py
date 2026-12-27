#!/usr/bin/env python3
"""Tokenfreier Trigger-Detektor Fahrdienst-Werbung (Klaus, 27.12.2026).

Weckt einen Agenten nur bei größerer Wetter-/Bahn-/Flughafenlage im
50-km-Umkreis um Frankfurt und nur außerhalb der 7-Tage-Sperrfrist.
Quellen: DWD-Warnzellen Rhein-Main + Google News RSS (Titel-Filter).
Kein Post durch dieses Skript; Verifikation/Post macht der geweckte Agent.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path.home() / "workspace/instagram/uffbasse-frankfurt"
HIDDEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = HIDDEN / "trigger-werbung-state.json"
BERLIN = ZoneInfo("Europe/Berlin")
COOLDOWN_DAYS = 7
CORE_PLACES = ("Frankfurt", "Wiesbaden", "Mainz", "Darmstadt", "Offenbach", "Hanau")
SEVERE_WEATHER = re.compile(r"(GLATTEIS|SCHNEE|STURM|ORKAN|UNWETTER|STARKREGEN|DAUERREGEN|GEWITTER|HAGEL)", re.I)
BAHN_MAJOR = re.compile(r"(großstörung|grossstoerung|streik|sperrung|strecke gesperrt|zugausfälle|ausfälle|notarzteinsatz|personenunfall|oberleitungsstörung|stellwerksstörung|evakuierung)", re.I)
BAHN_CONTEXT = re.compile(r"(bahn|s-bahn|zug|hauptbahnhof|regionalverkehr|fernverkehr)", re.I)
AIRPORT_MAJOR = re.compile(r"(ausfälle|verspätungen|streik|sperrung|chaos|wetterbedingt)", re.I)
PLACE_50KM = re.compile(r"(frankfurt|wiesbaden|mainz|darmstadt|offenbach|hanau|bad homburg|oberursel|kelkheim|hofheim|rüsselsheim|groß-gerau|aschenburg|aschaffenburg|friedberg|bad nauheim|limburg|rhein-main|flughafen frankfurt)", re.I)


def load_state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"last_post_at": "2026-12-28T18:45:00+01:00", "seen": []}


def save_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def fingerprint(kind, text):
    return kind + "-" + hashlib.sha1(text.lower().encode()).hexdigest()[:16]


def dwd_candidates():
    try:
        raw = subprocess.check_output(
            [sys.executable, str(BASE / "dwd_warnungen.py")],
            text=True, timeout=40,
        )
        data = json.loads(raw)
    except Exception as e:
        return [], f"dwd_error:{e}"
    out = []
    for w in data.get("warnings", []):
        if w.get("gebiet") != "rhein-main":
            continue
        level = w.get("level") or 0
        event = w.get("event") or ""
        core = any(p.lower() in (w.get("region") or "").lower() for p in CORE_PLACES)
        if level >= 3 and SEVERE_WEATHER.search(event) or (level >= 2 and core and re.search(r"(GLATTEIS|SCHNEE|STURM|ORKAN)", event, re.I)):
            title = w.get("headline") or f"{event} {w.get('region')}"
            out.append({
                "kind": "wetter", "source": "DWD", "title": title,
                "place": w.get("region"), "level": level,
                "start": w.get("start"), "end": w.get("end"),
                "fingerprint": fingerprint("wetter", w.get("dedup_id") or title),
            })
    return out, None


def google_candidates():
    queries = [
        'Frankfurt OR Wiesbaden OR Mainz OR Darmstadt OR Offenbach OR Hanau Bahn OR S-Bahn Großstörung OR Streik OR Sperrung OR Zugausfälle when:1d',
        '"Flughafen Frankfurt" Ausfälle OR Verspätungen OR Streik OR Sperrung when:1d',
        'Rhein-Main Unwetter OR Glatteis OR Sturm Bahn OR Verkehr when:1d',
    ]
    out, errors = [], []
    now = datetime.now(timezone.utc)
    for query in queries:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": query, "hl": "de", "gl": "DE", "ceid": "DE:de"})
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Uffbasse-Monitor/1.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                root = ET.fromstring(r.read())
        except Exception as e:
            errors.append(str(e))
            continue
        for item in list(root.iter("item"))[:25]:
            title = re.sub(r"\s+", " ", item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            try:
                pub = parsedate_to_datetime(item.findtext("pubDate") or "")
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= 6):
                continue
            if not PLACE_50KM.search(title):
                continue
            kind = None
            if BAHN_CONTEXT.search(title) and BAHN_MAJOR.search(title):
                kind = "bahn"
            elif "flughafen" in title.lower() and AIRPORT_MAJOR.search(title):
                kind = "flughafen"
            elif re.search(r"(unwetter|glatteis|sturm|schneechaos)", title, re.I):
                kind = "wetter"
            if kind:
                out.append({
                    "kind": kind, "source": "Google News", "title": title,
                    "url": link, "published": pub.isoformat(),
                    "fingerprint": fingerprint(kind, title),
                })
    return out, (";".join(errors) if errors else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    now_local = datetime.now(BERLIN)
    state = load_state()
    last_post = None
    try:
        last_post = datetime.fromisoformat(state.get("last_post_at"))
    except Exception:
        pass
    cooldown_until = last_post + timedelta(days=COOLDOWN_DAYS) if last_post else None

    candidates, dwd_error = dwd_candidates()
    google, google_error = google_candidates()
    candidates.extend(google)
    seen = set(state.get("seen", []))
    fresh = [c for c in candidates if c["fingerprint"] not in seen]

    if not (6 <= now_local.hour < 22):
        status = "outside_window"
    elif cooldown_until and now_local < cooldown_until:
        status = "cooldown"
    elif fresh:
        status = "trigger"
    else:
        status = "no_trigger"

    result = {
        "status": status,
        "checked_at": now_local.isoformat(),
        "radius_km": 50,
        "cooldown_until": cooldown_until.isoformat() if cooldown_until else None,
        "candidates": fresh[:5],
        "candidate_count": len(fresh),
        "errors": [e for e in (dwd_error, google_error) if e],
    }
    if status == "trigger" and not args.dry_run:
        state["seen"] = list(dict.fromkeys(list(seen) + [c["fingerprint"] for c in fresh]))[-500:]
        state["last_trigger_at"] = now_local.isoformat()
        save_state(state)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

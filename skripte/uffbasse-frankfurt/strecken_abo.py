#!/usr/bin/env python3
"""Strecken-Abo fuer @Uffbasse_bot (Klaus, 27.12.2026, Ideen 3+5+6).

Token-frei: Nutzer abonnieren per Bot-DM eine Strecke und bekommen nur
passende Meldungen. State (mit User-Chat-IDs) liegt privat in
hidden_files und wird NIE auf GitHub synchronisiert.

Befehle (Bot-DM):
  /strecke A3 Frankfurt Würzburg      Strassen-Abo (Strasse + Orte)
  /bahn Frankfurt Kassel              Bahn-Abo (Orte)
  /strecken                           eigene Abos anzeigen
  /strecke_loeschen 1                 Abo Nr. 1 loeschen

CLI:
  strecken_abo.py handle --chat-id ID --text "/strecke A3 Frankfurt Würzburg"
  strecken_abo.py match --text "Meldungstext"   -> passende Abonnenten (JSON)
  strecken_abo.py confirm --chat-id ID --message-id N --vote still|gone --user-id U
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

STATE = (Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst"
         "/hidden_files/uffbasse/strecken-abo-state.json")
ROAD_RE = re.compile(r"\b([ABLK]\s?\d{1,4})\b", re.IGNORECASE)


def load():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"subscriptions": {}, "confirmations": {}, "sent": []}


def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def norm(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def parse_command(text):
    """Return (kind, road, places) or (action, arg) for list/delete."""
    t = (text or "").strip()
    low = t.lower()
    if low.startswith("/strecken"):
        return ("list", None)
    m = re.match(r"/strecke_loeschen\s+(\d+)", low)
    if m:
        return ("delete", int(m.group(1)))
    m = re.match(r"/(?:strecke|bahn)\s+(.+)", t, re.IGNORECASE)
    if not m:
        return (None, None)
    kind = "bahn" if low.startswith("/bahn") else "strasse"
    rest = m.group(1).strip()
    road = None
    rm = ROAD_RE.search(rest)
    if rm and kind == "strasse":
        road = rm.group(1).upper().replace(" ", "")
        rest = (rest[:rm.start()] + " " + rest[rm.end():]).strip()
    zeiten = []
    zm = re.search(r"zeit\s+([0-9:,-]+)", rest, re.IGNORECASE)
    if zm:
        for teil in zm.group(1).split(","):
            mm = re.match(r"(\d{1,2})(?::(\d{2}))?-(\d{1,2})(?::(\d{2}))?$", teil)
            if mm:
                zeiten.append([int(mm.group(1))*60+int(mm.group(2) or 0),
                               int(mm.group(3))*60+int(mm.group(4) or 0)])
        rest = (rest[:zm.start()] + " " + rest[zm.end():]).strip()
    places = [p for p in re.split(r"[\s,;]+", rest) if len(p) > 2]
    return (kind, road, places, zeiten)


def handle(chat_id, text):
    state = load()
    subs = state["subscriptions"].setdefault(str(chat_id), [])
    parsed = parse_command(text)
    if parsed[0] == "list":
        if not subs:
            return "Du hast noch kein Strecken-Abo. Beispiel: /strecke A3 Frankfurt Würzburg oder /bahn Frankfurt Kassel"
        lines = ["Deine Strecken-Abos:"]
        for i, s in enumerate(subs, 1):
            lines.append(f"{i}. {s['label']}")
        lines.append("Löschen: /strecke_loeschen NUMMER")
        return "\n".join(lines)
    if parsed[0] == "delete":
        idx = parsed[1] - 1
        if 0 <= idx < len(subs):
            gone = subs.pop(idx)
            save(state)
            return f"Abo gelöscht: {gone['label']}"
        return "Diese Nummer gibt es nicht. /strecken zeigt deine Abos."
    if parsed[0] in ("strasse", "bahn"):
        kind, road, places, zeiten = parsed
        if not places and not road:
            return "Bitte Strecke angeben, z. B. /strecke A3 Frankfurt Würzburg oder /bahn Frankfurt Kassel"
        label = ("🚆 Bahn " if kind == "bahn" else "🛣️ ")
        if road:
            label += road + " "
        label += "–".join(places)
        if any(s["label"] == label for s in subs):
            return f"Das Abo hast du schon: {label}"
        if len(subs) >= 10:
            return "Maximal 10 Abos. Bitte erst eines löschen: /strecken"
        if zeiten:
            label += " ⏰ " + ", ".join(f"{a//60}:{a%60:02d}-{b//60}:{b%60:02d}" for a, b in zeiten)
        subs.append({"kind": kind, "road": road, "places": places, "zeiten": zeiten,
                     "label": label,
                     "created": datetime.now(timezone.utc).isoformat()})
        save(state)
        return (f"✅ Strecken-Abo aktiv: {label}\n"
                "Du bekommst passende Meldungen hier per DM. "
                "Alle Abos: /strecken")
    return None


def in_zeitfenster(sub, jetzt=None):
    zeiten = sub.get("zeiten") or []
    if not zeiten:
        return True
    from zoneinfo import ZoneInfo
    now = jetzt or datetime.now(ZoneInfo("Europe/Berlin"))
    minute = now.hour * 60 + now.minute
    return any(a <= minute <= b for a, b in zeiten)


def matches(sub, report_text):
    text = norm(report_text)
    if sub.get("road"):
        road = sub["road"].lower()
        if not re.search(r"\b" + re.escape(road) + r"\b", text.replace(" ", "")) \
                and road not in text:
            return False
    places = [norm(p) for p in sub.get("places") or []]
    if not places:
        return bool(sub.get("road"))
    hits = sum(1 for p in places if p in text)
    # Bahn: ein Ort reicht (Route enthaelt oft nur einen Endpunkt in der
    # Meldung); Strasse mit Orten: Strasse + mindestens ein Ort, ohne
    # Strasse mindestens zwei Orte oder der einzige Ort.
    if sub["kind"] == "bahn":
        return hits >= 1
    if sub.get("road"):
        return hits >= 1
    return hits >= min(2, len(places))


def match(report_text):
    state = load()
    fp = hashlib.sha1(norm(report_text).encode()).hexdigest()[:16]
    out = []
    for chat_id, subs in state["subscriptions"].items():
        for s in subs:
            if matches(s, report_text) and in_zeitfenster(s):
                key = f"{fp}:{chat_id}"
                if key in state["sent"]:
                    continue
                state["sent"].append(key)
                out.append({"chat_id": chat_id, "label": s["label"]})
                break
    state["sent"] = state["sent"][-2000:]
    save(state)
    return out


def confirm(chat_id, message_id, vote, user_id):
    state = load()
    key = f"{chat_id}:{message_id}"
    entry = state["confirmations"].setdefault(
        key, {"still": [], "gone": [], "first": datetime.now(timezone.utc).isoformat()})
    for v in ("still", "gone"):
        if user_id in entry[v]:
            entry[v].remove(user_id)
    entry[vote].append(user_id)
    save(state)
    return {"still": len(entry["still"]), "gone": len(entry["gone"]),
            "gone_majority": len(entry["gone"]) >= 3 and len(entry["gone"]) > len(entry["still"])}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("handle"); h.add_argument("--chat-id", required=True); h.add_argument("--text", required=True)
    m = sub.add_parser("match"); m.add_argument("--text", required=True)
    c = sub.add_parser("confirm")
    c.add_argument("--chat-id", required=True); c.add_argument("--message-id", required=True)
    c.add_argument("--vote", choices=["still", "gone"], required=True); c.add_argument("--user-id", required=True)
    args = ap.parse_args()
    if args.cmd == "handle":
        reply = handle(args.chat_id, args.text)
        print(json.dumps({"reply": reply}, ensure_ascii=False))
    elif args.cmd == "match":
        print(json.dumps({"subscribers": match(args.text)}, ensure_ascii=False))
    else:
        print(json.dumps(confirm(args.chat_id, args.message_id, args.vote, args.user_id), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

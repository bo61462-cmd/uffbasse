#!/usr/bin/env python3
"""Willkommensnachricht 069/030 (Klaus 27.12.2026 14:38 CET).

Alle neuen User kommen zentral ueber die 069 (Rhein-Main) bzw. 030
(Berlin). Jeder Neuzugang bekommt automatisch eine Willkommensnachricht
in der Gruppe mit Verweis auf alle Gruppen, damit er in seine richtige
Gruppe findet. Dedup je Chat+User im privaten State, nie doppelt.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from telegram_post import call  # noqa: E402

BASE = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = BASE / "willkommen-state.json"

CHATS = {
    -1001201641884: "069",
    -1005959999642: "030",
}

TEXT_069 = (
    "👋 Willkommen bei Uffbasse069, {name}!\n\n"
    "📸 Hier laufen Blitzer, Polizeikontrollen und Verkehr für Frankfurt und Rhein-Main.\n\n"
    "🗂️ Deine passende Gruppe findest du im Verzeichnis aller Gruppen und Kanäle:\n"
    "https://github.com/bo61462-cmd/uffbasse/tree/main/staedte\n\n"
    "🚗 Autobahn, Stadtgruppen „Blitzer.<Stadt> & ÖPNV“, Länderkanäle Österreich/Schweiz/Niederlande/Polen/Belgien/Tschechien/Italien und die Ticker Bahn/ÖBB/SBB/FlixBus-FlixTrain stehen alle dort.\n\n"
    "📩 Sichtung gesehen? Einfach hier posten oder per DM an @Uffbasse_bot.\n"
    "🛣️ Nur deine Strecke? /strecke A3 Frankfurt Würzburg abonnieren.\n\n"
    "Fahrt vorsichtig! 🖤❄"
)

TEXT_030 = (
    "👋 Willkommen bei Blitzer030 Berlin & ÖPNV, {name}!\n\n"
    "📸 Hier laufen Blitzer, Polizeikontrollen, Verkehr und ÖPNV für Berlin und den A10-Ring.\n\n"
    "🗂️ Alle weiteren Gruppen und Kanäle (Rhein-Main 069, Stadtgruppen, Länderkanäle, Bahn-/Flix-Ticker) findest du im Verzeichnis:\n"
    "https://github.com/bo61462-cmd/uffbasse/tree/main/staedte\n\n"
    "📩 Sichtung gesehen? Einfach hier posten oder per DM an @Uffbasse_bot.\n"
    "🛣️ Nur deine Strecke? /strecke A10 Berlin Potsdam abonnieren.\n\n"
    "Fahrt vorsichtig! 🖤❄"
)


def load_state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"begruesst": []}


def save_state(state):
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    os.replace(tmp, STATE)


def welcome_joins(parsed):
    """Begruesst Neuzugaenge in 069/030, gibt Anzahl gesendeter Nachrichten."""
    state = load_state()
    seen = set(state.get("begruesst") or [])
    sent = 0
    for join in parsed.get("joins") or []:
        chat_id = join.get("chat_id")
        if chat_id not in CHATS:
            continue
        key = f"{chat_id}:{join.get('user_id')}"
        if key in seen:
            continue
        name = join.get("first_name") or join.get("username") or "und willkommen"
        text = (TEXT_069 if CHATS[chat_id] == "069" else TEXT_030).format(name=name)
        result = call("sendMessage", {"chat_id": chat_id, "text": text,
                                      "disable_web_page_preview": True})
        if result.get("ok"):
            seen.add(key)
            sent += 1
    state["begruesst"] = sorted(seen)[-5000:]
    save_state(state)
    return sent


if __name__ == "__main__":
    data = json.load(sys.stdin)
    print(json.dumps({"willkommen_gesendet": welcome_joins(data)}))

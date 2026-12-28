#!/usr/bin/env python3
"""Willkommensnachricht alle eigenen Gruppen (Klaus 28.12.2026 21:14 CET).

Erweitert das 069/030-System (27.12.) auf alle eigenen Gruppen, in denen
der Bot Admin mit can_send_welcome_messages ist und Join-Events sichtbar
sind. Zustellung ephemer nur an das neue Mitglied (keine Begruessungsflut
in der Gruppe, Klaus-Regel 12./13.12.). Kanaele: neue Abonnenten erzeugen
keine Join-Events fuer Bots -> dort Intro-Pin + Morgen-Info-Footer statt
Einzelwelcome (ehrlich, kein Fake).

Dedup je Chat+User+Datum (Rejoin nach >24 Std. erneut), max. 5 Welcomes
je User und Tag (Anti-Spam bei Massenbeitritten), Rate-Limit je Lauf mit
Pending-Queue (Poller arbeitet sie auch ohne neue Joins ab), Fehler mit
max. 2 Versuchen, danach ehrlich im State vermerkt, kein Public-Fallback.
Ausgeschlossen: ukrainischer Geheimkanal (kein Branding/GIRON4), alte
Berlin-Gruppe (Phase-out), Fremdquellen, Platzhalter (123/go), intern.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from telegram_post import call  # noqa: E402

BASE = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = BASE / "willkommen-state.json"
MAIN_STATE = BASE / "state.json"
TZ = ZoneInfo("Europe/Berlin")

MAIN_GROUP = -1001201641884  # Uffbasse069 Hauptgruppe (nicht in Inventarlisten)
EXCLUDED = {
    -1001168469474,  # alte Berlin-Gruppe, Phase-out
    # ukrainischer Geheimkanal: ID nur aus State, nie im Code/Git
}
MAX_PER_RUN = 20
MAX_PER_USER_DAY = 5
RIGHTS_TTL_S = 7 * 86400

TEXT = (
    "👋 Willkommen bei {gruppe}, {name}!\n\n"
    "📸 Hier laufen Blitzer, Polizeikontrollen und Verkehr für diese Region.\n\n"
    "🤖 Das kann ich für dich tun – einfach @Uffbasse_bot schreiben:\n"
    "• 📩 Sichtung melden per DM (Foto/Text/Sprache) – Kennzeichen verpixeln wir für dich\n"
    "• 📍 /standort oder GPS-Standort schicken = akute Meldungen im 10-km-Umkreis\n"
    "• 🕐 /letzte60 = alle Meldungen der letzten 60 Minuten\n"
    "• 🛣️ /strecke A3 Frankfurt Würzburg = nur deine Strecke abonnieren\n"
    "• 🚆 /bahn Frankfurt Kassel = Bahn-Abo für deine Verbindung\n"
    "• 💬 /korrektur = eine Meldung korrigieren\n"
    "• ✅ Steht noch / ❌ Ist weg – an Meldungen drücken, hilft allen\n\n"
    "🗂️ Alle Gruppen, Kanäle und Ticker: https://github.com/bo61462-cmd/uffbasse/wiki\n"
    "💝 Muse ist grundsätzlich kostenlos – mit dem Code GIRON4 gibt es 1,5 Mrd. Tokens dazu, wöchentlich aufgefüllt.\n\n"
    "Fahrt vorsichtig! 🖤❄"
)


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def save_state(state):
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    os.replace(tmp, STATE)


def own_inventory():
    """Eigene Chats frisch aus State-Inventar (City-Gruppen + eigene
    Kanaele/Gruppen, Union) plus Hauptgruppe, ohne Ausschluesse/Fremdquellen."""
    s = load_json(MAIN_STATE, {})
    inv = {MAIN_GROUP: "Uffbasse069"}
    for key in ("telegram_city_groups", "telegram_own_channels"):
        for x in s.get(key) or []:
            if isinstance(x, dict) and x.get("chat_id"):
                inv[x["chat_id"]] = x.get("name") or inv.get(x["chat_id"])
    for x in s.get("telegram_extra_sources") or []:
        if isinstance(x, dict) and x.get("chat_id"):
            inv.pop(x["chat_id"], None)
    ukr = (s.get("telegram_ukraine_autobahn") or {}).get("chat_id")
    if ukr:
        inv.pop(ukr, None)
    for cid in EXCLUDED:
        inv.pop(cid, None)
    # Platzhalter (123/go) nicht begruessen, bis eingerichtet/umbenannt
    inv = {c: n for c, n in inv.items()
           if (n or "").strip().lower() not in ("123", "go", "")}
    return inv


def bot_id(state):
    if not state.get("bot_id"):
        me = call("getMe", {})
        state["bot_id"] = (me.get("result") or {}).get("id")
    return state.get("bot_id")


def check_rights(state, chat_id, force=False):
    """Live-Titel + Typ + Bot-Rechte, gecacht (TTL 7 Tage)."""
    cache = state.setdefault("chats", {})
    entry = cache.get(str(chat_id)) or {}
    fresh = time.time() - float(entry.get("checked_ts") or 0) < RIGHTS_TTL_S
    if fresh and not force and entry.get("type"):
        return entry
    chat = call("getChat", {"chat_id": chat_id})
    member = call("getChatMember",
                  {"chat_id": chat_id, "user_id": bot_id(state)})
    c = chat.get("result") or {}
    m = member.get("result") or {}
    entry = {
        "title": c.get("title") or entry.get("title"),
        "type": c.get("type"),
        "status": m.get("status"),
        "can_send_welcome_messages": bool(m.get("can_send_welcome_messages")),
        "can_post_messages": m.get("can_post_messages"),
        "checked_ts": time.time(),
        "checked_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "error": None if chat.get("ok") and member.get("ok") else
                 (chat.get("description") or member.get("description")),
    }
    cache[str(chat_id)] = entry
    return entry


def welcome_joins(parsed, dry_run=False):
    """Begruesst Neuzugaenge in allen eigenen Gruppen mit Welcome-Recht,
    ephemer. Gibt Anzahl gesendeter Nachrichten zurueck."""
    state = load_json(STATE, {})
    # Migration altes 069/030-Format
    sent_keys = set(state.get("sent") or [])
    for key in state.pop("begruesst", []) or []:
        sent_keys.add(key)
    pending = list(state.get("pending") or [])
    failures = dict(state.get("failures") or {})
    per_user_day = dict(state.get("per_user_day") or {})
    today = datetime.now(TZ).strftime("%Y-%m-%d")
    per_user_day = {k: v for k, v in per_user_day.items()
                    if k.endswith(":" + today)}

    if not pending and not (parsed.get("joins") or []):
        state.update({"sent": sorted(sent_keys)[-10000:], "pending": [],
                      "failures": failures, "per_user_day": per_user_day})
        if not dry_run:
            save_state(state)
        return 0
    inv = own_inventory()
    for join in parsed.get("joins") or []:
        if join.get("chat_id") in inv and join.get("user_id"):
            pending.append({k: join.get(k) for k in
                            ("chat_id", "chat_type", "chat_title",
                             "user_id", "first_name", "username", "date")})

    sent = 0
    remaining = []
    seen_this_run = set()
    for join in pending:
        chat_id, user_id = join.get("chat_id"), join.get("user_id")
        key = f"{chat_id}:{user_id}:{today}"
        legacy = f"{chat_id}:{user_id}"
        if key in sent_keys or legacy in sent_keys or key in seen_this_run:
            continue
        seen_this_run.add(key)
        if sent >= MAX_PER_RUN:
            remaining.append(join)
            continue
        if per_user_day.get(f"{user_id}:{today}", 0) >= MAX_PER_USER_DAY:
            continue  # Anti-Spam: heute schon genug begruesst
        if chat_id not in inv:
            continue
        rights = check_rights(state, chat_id)
        # Kanaele: keine Join-Events/Einzelwelcome moeglich (Pin/Morgen-Info)
        if rights.get("type") == "channel":
            continue
        if rights.get("status") not in ("administrator", "creator") or \
                not rights.get("can_send_welcome_messages"):
            failures[key] = {"grund": "kein Welcome-Recht",
                             "status": rights.get("status"),
                             "at": datetime.now(TZ).isoformat(timespec="seconds")}
            continue
        gruppe = rights.get("title") or join.get("chat_title") or inv[chat_id]
        name = join.get("first_name") or join.get("username") or "und willkommen"
        text = TEXT.format(gruppe=gruppe, name=name)
        if dry_run:
            print(json.dumps({"dry_run": True, "chat_id": chat_id,
                              "gruppe": gruppe, "text": text},
                             ensure_ascii=False))
            sent += 1
            continue
        result = call("sendMessage", {
            "chat_id": chat_id, "text": text,
            "disable_web_page_preview": True,
            "ephemeral_message_parameters": {"receiver_user_id": user_id},
        })
        if result.get("ok"):
            sent_keys.add(key)
            per_user_day[f"{user_id}:{today}"] = \
                per_user_day.get(f"{user_id}:{today}", 0) + 1
            failures.pop(key, None)
            sent += 1
            time.sleep(0.2)  # Rate-Limit schonen
        else:
            tries = int((failures.get(key) or {}).get("tries") or 0) + 1
            failures[key] = {"grund": result.get("description"),
                             "tries": tries,
                             "at": datetime.now(TZ).isoformat(timespec="seconds")}
            # Rechte-Cache verwerfen, naechster Versuch prueft live
            (state.get("chats") or {}).pop(str(chat_id), None)
            if tries < 2:
                remaining.append(join)
    state.update({"sent": sorted(sent_keys)[-10000:], "pending": remaining,
                  "failures": failures, "per_user_day": per_user_day})
    if not dry_run:
        save_state(state)
    return sent


def audit():
    """Rechte/Typ aller eigenen Chats live pruefen, Bilanz ausgeben."""
    state = load_json(STATE, {})
    inv = own_inventory()
    bilanz = {"gesamt": len(inv), "gruppen_welcome": 0, "gruppen_ohne_recht": [],
              "kanaele_pin_morgeninfo": 0, "nicht_admin": [], "fehler": []}
    for chat_id, name in inv.items():
        r = check_rights(state, chat_id, force=True)
        if r.get("error") or not r.get("type"):
            bilanz["fehler"].append(r.get("title") or name)
        elif r["type"] == "channel":
            bilanz["kanaele_pin_morgeninfo"] += 1
        elif r.get("status") in ("administrator", "creator") and \
                r.get("can_send_welcome_messages"):
            bilanz["gruppen_welcome"] += 1
        elif r.get("status") in ("administrator", "creator"):
            bilanz["gruppen_ohne_recht"].append(r.get("title") or name)
        else:
            bilanz["nicht_admin"].append(
                f"{r.get('title') or name} ({r.get('status')})")
        time.sleep(0.05)
    save_state(state)
    return bilanz


def selftest():
    """Mock-Test: ephemer, Dedup, Kanal-Skip, kein Recht, Rate-Limit."""
    import willkommen as w
    calls = []
    orig_call, orig_inv, orig_state = w.call, w.own_inventory, w.STATE
    tmp = Path("/tmp/willkommen-selftest-state.json")
    tmp.write_text(json.dumps({"begruesst": ["-1:7"]}))
    w.STATE = tmp
    w.own_inventory = lambda: {-1: "Gruppe A", -2: "Kanal B", -3: "Gruppe C"}

    def fake_call(method, payload=None):
        calls.append((method, payload))
        if method == "getMe":
            return {"ok": True, "result": {"id": 999}}
        if method == "getChat":
            types = {-1: "supergroup", -2: "channel", -3: "supergroup"}
            return {"ok": True, "result": {"type": types[payload["chat_id"]],
                                           "title": f"Live {payload['chat_id']}"}}
        if method == "getChatMember":
            return {"ok": True, "result": {
                "status": "administrator",
                "can_send_welcome_messages": payload["chat_id"] != -3}}
        if method == "sendMessage":
            return {"ok": True, "result": {"message_id": 1}}
        return {"ok": False}
    w.call = fake_call
    joins = {"joins": [
        {"chat_id": -1, "user_id": 7, "first_name": "Alt"},      # Dedup legacy
        {"chat_id": -1, "user_id": 8, "first_name": "Neu"},      # senden
        {"chat_id": -1, "user_id": 8, "first_name": "Neu"},      # Dedup Lauf
        {"chat_id": -2, "user_id": 9, "first_name": "Kanal"},    # Kanal skip
        {"chat_id": -3, "user_id": 10, "first_name": "Ohne"},    # kein Recht
        {"chat_id": -99, "user_id": 11, "first_name": "Fremd"},  # fremd skip
    ]}
    sent = w.welcome_joins(joins)
    sends = [p for m, p in calls if m == "sendMessage"]
    assert sent == 1 and len(sends) == 1, (sent, sends)
    assert sends[0]["ephemeral_message_parameters"]["receiver_user_id"] == 8
    assert "Live -1" in sends[0]["text"] and "/standort" in sends[0]["text"]
    assert "/letzte60" in sends[0]["text"] and "GIRON4" in sends[0]["text"]
    assert w.welcome_joins(joins) == 0  # alles dedupt/vermekt
    w.call, w.own_inventory, w.STATE = orig_call, orig_inv, orig_state
    print(json.dumps({"selftest": "ok", "sent": sent}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.audit:
        print(json.dumps(audit(), ensure_ascii=False, indent=1))
    else:
        data = json.load(sys.stdin) if not sys.stdin.isatty() else {"joins": []}
        print(json.dumps({"willkommen_gesendet":
                          welcome_joins(data, dry_run=a.dry_run)}))

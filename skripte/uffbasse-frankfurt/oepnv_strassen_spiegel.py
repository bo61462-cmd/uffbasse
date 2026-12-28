#!/usr/bin/env python3
"""Strassen-Spiegel aus OePNV-Tickern (Klaus 28.12.2026 21:29 CET).

Verkehrsunfaelle/Sperrungen/Gefahren mit Strassenbezug aus den
OePNV-Verbundtickern zusaetzlich regional in die normalen relevanten
Blitzer/Stadt/Regional/Autobahn-Gruppen spiegeln. Reine
OePNV-Verspaetungen/Ausfaelle (Person im Gleis, Oberleitung,
Stellwerk, Signal) werden NICHT gespiegelt. Streng regional ueber
oepnv_stadt_routing.targets_for (Stadt aus Station/Route, Wortgrenzen),
Live-Titel-Check vor jedem Post, Dedup 60 Min. je Ziel+Kennung,
Entwarnungen nur regional in dieselben Ziele. Autobahn-Bezug
zusaetzlich in beide Autobahn-Spiegel. Berlin nur ueber
BlitzerBerlin-Kanal (Forward -> Blitzer030), nie direkt.
"""
import json, os, re, sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_stadt_routing import targets_for, _inventory

BERLIN = ZoneInfo("Europe/Berlin")
HIDDEN = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse")
STATE_FILE = os.path.join(HIDDEN, "oepnv-strassen-spiegel-state.json")
AUTOBAHN_KANAL = -1001385426530
AUTOBAHN_GRUPPE = -1001313009281
BERLIN_KANAL = -1001398228940  # BlitzerBerlin, Forward -> Blitzer030
BLITZER030 = -1005959999642

# Reine Schiene: nie spiegeln (ausser Bahnuebergang-Unfall, s. u.)
SCHIENE = ("person im gleis", "personen im gleis", "oberleitung",
           "stellwerk", "signalstörung", "signalstoerung",
           "weichenstörung", "weichenstoerung", "schienenbruch")
UNFALL = ("verkehrsunfall", "unfall", "kollision", "zusammenstoß",
          "zusammenstoss", "auffahrunfall")
GEFAHR = ("geisterfahrer", "ölspur", "oelspur",
          "gegenstand auf der fahrbahn", "gegenstände auf der fahrbahn",
          "fahrbahn blockiert", "fahrbahn gesperrt")
STRASSE = re.compile(
    r"straße|strasse|\bstr\.|fahrbahn|autobahn|bundesstraße|"
    r"bundesstrasse|\b[AB]\s?\d{1,3}\b|kreuzung|ampel", re.I)
SPERRUNG = ("sperrung", "gesperrt", "vollsperrung", "teilsperrung")
ENTWARNUNG = ("aufgehoben", "wieder frei", "wieder befahrbar",
              "sperrung beendet", "entwarnung", "verkehr läuft wieder",
              "verkehr laeuft wieder")


def klassifiziere(cand):
    """-> 'unfall'|'sperrung'|'gefahr'|'entwarnung'|None"""
    txt = (cand.get("zeile") or "").lower()
    if not txt:
        return None
    bahnuebergang = "bahnübergang" in txt or "bahnuebergang" in txt
    if any(k in txt for k in SCHIENE) and not bahnuebergang:
        return None
    hat_unfall = any(k in txt for k in UNFALL)
    hat_gefahr = any(k in txt for k in GEFAHR)
    hat_sperrung = any(k in txt for k in SPERRUNG)
    hat_strasse = bool(STRASSE.search(txt)) or bahnuebergang
    if any(k in txt for k in ENTWARNUNG) and (
            hat_unfall or hat_sperrung or hat_strasse):
        return "entwarnung"
    # Unfall/Kollision in Tram/Bus-Texten ist Strassenverkehr,
    # ausser reiner Schiene (oben ausgeschlossen).
    if hat_unfall:
        return "unfall"
    if hat_sperrung and hat_strasse:
        return "sperrung"
    if hat_gefahr:
        return "gefahr"
    return None


def ist_autobahn(cand):
    txt = cand.get("zeile") or ""
    return bool(re.search(r"autobahn|\bA\s?\d{1,3}\b", txt, re.I))


def _load():
    try:
        return json.load(open(STATE_FILE))
    except Exception:
        return {"seen": {}}


def _save(state):
    os.makedirs(HIDDEN, exist_ok=True)
    json.dump(state, open(STATE_FILE, "w"), ensure_ascii=False, indent=1)


def _live_title(chat_id, cache):
    if chat_id in cache:
        return cache[chat_id]
    title = None
    try:
        from telegram_post import call
        r = call("getChat", {"chat_id": chat_id})
        title = (r.get("result") or {}).get("title")
    except Exception:
        title = None
    cache[chat_id] = title
    return title


ICON = {"unfall": "⚠️ Verkehrsunfall", "sperrung": "🚧 Sperrung",
        "gefahr": "⚠️ Gefahr auf der Straße",
        "entwarnung": "✅ Entwarnung"}


def spiegle(cands, post_fn, dry_run=False, now=None):
    """Strassenrelevante Kandidaten regional spiegeln. post_fn(chat_id,
    text)->msg_id. Rueckgabe Report-Dict fuer den Laufbericht."""
    now = now or datetime.now(BERLIN)
    inv = _inventory()
    state = _load()
    report = {"geprueft": len(cands), "strassenrelevant": 0,
              "gepostet": {}, "skipped_dedup": 0, "skipped_titel": [],
              "ohne_ziel": []}
    title_cache = {}
    for cand in cands:
        art = klassifiziere(cand)
        if not art:
            continue
        report["strassenrelevant"] += 1
        ziele = targets_for(cand, inv, now)
        # Berlin: nie direkt Blitzer030, nur BlitzerBerlin-Forward
        ziele = [BERLIN_KANAL if z == BLITZER030 else z for z in ziele]
        if ist_autobahn(cand):
            for z in (AUTOBAHN_KANAL, AUTOBAHN_GRUPPE):
                if z not in ziele:
                    ziele.append(z)
        if not ziele:
            report["ohne_ziel"].append(
                {"key": cand.get("key"), "art": art,
                 "region": cand.get("region")})
            continue
        text = (f"{ICON[art]}\n{cand.get('zeile')}\n"
                f"Quelle: ÖPNV-Ticker {cand.get('region')}")
        for chat_id in ziele:
            dkey = f"{chat_id}|{cand.get('key')}|{art}"
            seen_at = state["seen"].get(dkey)
            if seen_at and datetime.fromisoformat(seen_at) > \
                    now - timedelta(minutes=60):
                report["skipped_dedup"] += 1
                continue
            if dry_run:
                report["gepostet"].setdefault(str(chat_id), []).append(
                    {"key": cand.get("key"), "art": art, "dry_run": True})
                continue
            # Live-Titel ist Routing-Wahrheit: nur Blitzer/Autobahn-
            # Ziele, nie OePNV-Ticker selbst oder Fremdchat.
            title = _live_title(chat_id, title_cache)
            if not title or not re.search(
                    r"blitzer|autobahn", title, re.I):
                report["skipped_titel"].append(
                    {"chat_id": chat_id, "title": title,
                     "key": cand.get("key")})
                continue
            post_text = text
            if ist_autobahn(cand) and chat_id not in (
                    AUTOBAHN_KANAL, AUTOBAHN_GRUPPE):
                post_text += "\n📲 Telegram Autobahn-Gruppe: kutt.it/BundesBlitzer"
            msg_id = post_fn(chat_id, post_text)
            report["gepostet"].setdefault(str(chat_id), []).append(
                {"key": cand.get("key"), "art": art, "msg_id": msg_id,
                 "title": title})
            state["seen"][dkey] = now.isoformat()
    if not dry_run:
        # Seen aelter als 7 Tage aufraeumen
        cutoff = now - timedelta(days=7)
        state["seen"] = {k: v for k, v in state["seen"].items()
                         if datetime.fromisoformat(v) > cutoff}
        _save(state)
    return report


if __name__ == "__main__":
    tests = [
        ({"zeile": "🚋 Tram 11: Verkehrsunfall an der Kreuzung "
                   "Mainzer Straße, Linie unterbrochen"}, "unfall"),
        ({"zeile": "🚌 Bus 171: +57 Min. Verspätung"}, None),
        ({"zeile": "🚇 U2: Person im Gleis, Sperrung"}, None),
        ({"zeile": "🚋 Tram: Oberleitungsstörung, Ersatzverkehr"}, None),
        ({"zeile": "🚌 Bus: Straße gesperrt wegen Unfall A66"}, "unfall"),
        ({"zeile": "🚧 B45 Fahrbahn gesperrt"}, "sperrung"),
        ({"zeile": "✅ Sperrung Mainzer Straße aufgehoben"}, "entwarnung"),
        ({"zeile": "🚆 RB: Unfall am Bahnübergang Hermsdorf"}, "unfall"),
        ({"zeile": "🚌 Bus 5 fällt aus"}, None),
    ]
    for cand, exp in tests:
        got = klassifiziere(cand)
        print("OK " if got == exp else "FAIL", exp, got, cand["zeile"][:60])

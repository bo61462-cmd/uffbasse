#!/usr/bin/env python3
"""Sammelbecken -> Verbund-Ticker (Klaus 28.12.2026 21:31 CET).

Bayern-Nord + Bayern-Sued gehen in einem Blitzer.Bayern auf; die
freiwerdenden Kanaele und weitere kleine regionsuebergreifende
Sammelbecken (Bundesland-Kanaele, 2-8 Mitglieder, Region feingliedrig
durch Stadt-/Regionalgruppen abgedeckt) werden Verbund-Ticker.
Ausnahme Hauptgruppe 069 unberuehrt; Blitzer.Niedersachsen/Bremen
(81 Mitglieder) bleibt. Vor jeder Umbenennung Verweis-Post im alten
Chat (keine Mitglieder verlieren), Live-Titel-Gate, Intro-Pin,
OePNV aus Stadtchat raus + Verweis-Pin.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from telegram_post import call  # noqa: E402

BASE = Path.home() / ("workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst"
                      "/hidden_files/uffbasse")
OUT = BASE / "sammelbecken-verbund-umwidmung-20261228-2131.json"
BAYERN_LINK = "https://t.me/+ONOEF1U3jexiNWUy"
WIKI = "https://github.com/bo61462-cmd/uffbasse/wiki"

# (alter Titel, chat_id, neuer Ticker, Gebiet, Verweis alt,
#  Stadtchats [(alter Titel, id, neuer Titel)])
ASSIGN = [
    ("Blitzer.Bayern-Nord", -1001442826238, "ÖPNV.NVM",
     "Nahverkehr Mainfranken (Würzburg, Schweinfurt, Kitzingen, "
     "Main-Spessart, Bad Kissingen)",
     f"📸 Blitzer ganz Bayern ab jetzt in einem Kanal: {BAYERN_LINK}",
     [("Blitzer.Würzburg & ÖPNV", -5152345365, "Blitzer.Würzburg")]),
    ("Blitzer.Bayern-Süd", -1001255218299, "ÖPNV.AVV Augsburg",
     "Augsburger Verkehrsverbund (Augsburg + Region)",
     f"📸 Blitzer ganz Bayern ab jetzt in einem Kanal: {BAYERN_LINK}",
     [("Blitzer.Augsburg & ÖPNV", -1006065006305, "Blitzer.Augsburg")]),
    ("Blitzer.Hessen", -5496494354, "ÖPNV.NVV",
     "Nordhessischer VerkehrsVerbund (Kassel + Nordhessen)",
     "📸 Blitzer Hessen feingliedrig in eurer Stadt-/Regionalgruppe, "
     f"Rhein-Main in der Hauptgruppe bit.ly/uffbasse · Verzeichnis: {WIKI}",
     [("Blitzer.Kassel & ÖPNV", -5302550237, "Blitzer.Kassel")]),
    ("Blitzer.Rheinland-Pfalz", -1001118821233, "ÖPNV.VRT",
     "Verkehrsverbund Region Trier (Trier, Trier-Saarburg, "
     "Bernkastel-Wittlich, Vulkaneifel, Bitburg-Prüm)",
     "📸 Blitzer Rheinland-Pfalz feingliedrig in eurer Stadt-/"
     f"Regionalgruppe · Verzeichnis: {WIKI}",
     [("Blitzer.Trier & ÖPNV", -1005696770578, "Blitzer.Trier")]),
    ("Blitzer.Baden-Württemberg", -1001343687756, "ÖPNV.KVV",
     "Karlsruher Verkehrsverbund (Karlsruhe + Region)",
     "📸 Blitzer Baden-Württemberg feingliedrig in eurer Stadt-/"
     f"Regionalgruppe · Verzeichnis: {WIKI}",
     [("Blitzer.Karlsruhe & ÖPNV", -5217457572, "Blitzer.Karlsruhe")]),
    ("Blitzer.Sachsen", -1001405903304, "ÖPNV.VVO",
     "Verkehrsverbund Oberelbe (Dresden + Region)",
     "📸 Blitzer Sachsen feingliedrig in eurer Stadt-/Regionalgruppe "
     f"· Verzeichnis: {WIKI}",
     [("Blitzer.Dresden & ÖPNV", -1005922667366, "Blitzer.Dresden")]),
    ("Blitzer.Sachsen-Anhalt", -1001480713977, "ÖPNV.marego",
     "Magdeburger Regionalverkehrsverbund (Magdeburg + Region)",
     "📸 Blitzer Sachsen-Anhalt feingliedrig in eurer Stadt-/"
     f"Regionalgruppe · Verzeichnis: {WIKI}",
     [("Blitzer.Magdeburg & ÖPNV", -1005818022777, "Blitzer.Magdeburg")]),
    ("Blitzer.Thüringen-Kyffhäuser", -1001432770808, "ÖPNV.VMT",
     "Verkehrsverbund Mittelthüringen (Erfurt, Weimar, Jena, Gotha)",
     "📸 Blitzer Thüringen feingliedrig in eurer Stadt-/Regionalgruppe "
     f"· Verzeichnis: {WIKI}",
     [("Blitzer.Erfurt", -1005886404845, "Blitzer.Erfurt"),
      ("Blitzer.Jena", -1006024616851, "Blitzer.Jena")]),
    ("Blitzer.Schleswig-Holstein", -1005858975587, "ÖPNV.NAH.SH",
     "Nahverkehrsverbund Schleswig-Holstein (Kiel + ganz SH)",
     "📸 Blitzer Schleswig-Holstein feingliedrig in eurer Stadt-/"
     f"Regionalgruppe · Verzeichnis: {WIKI}",
     [("Blitzer.Kiel & ÖPNV", -1005938218929, "Blitzer.Kiel")]),
    ("Blitzer.Mecklenburg-Vorpommern", -1005753135934, "ÖPNV.VVW",
     "Verkehrsverbund Warnow (Rostock + Region)",
     "📸 Blitzer Mecklenburg-Vorpommern feingliedrig in eurer Stadt-/"
     f"Regionalgruppe · Verzeichnis: {WIKI}",
     [("Blitzer.Rostock-Mittleres Mecklenburg", -5001532430,
       "Blitzer.Rostock-Mittleres Mecklenburg")]),
]


def ok(r):
    return bool(r.get("ok"))


def send_pin(chat_id, text):
    msg = call("sendMessage", {"chat_id": chat_id, "text": text,
                               "disable_web_page_preview": True})
    mid = (msg.get("result") or {}).get("message_id")
    pin = bool(mid) and ok(call("pinChatMessage",
                                {"chat_id": chat_id, "message_id": mid,
                                 "disable_notification": True}))
    return mid, pin


def main():
    result = {}
    for old, chat_id, name, gebiet, verweis, cities in ASSIGN:
        entry = {"chat_id": chat_id, "old": old}
        c = (call("getChat", {"chat_id": chat_id}).get("result") or {})
        entry["live_title_before"] = c.get("title")
        entry["link"] = c.get("invite_link")
        title = f"{name} – Störungen S-Bahn, U-Bahn, Tram & Bus"
        if c.get("title") not in (old, title):
            entry["error"] = "Live-Titel passt nicht, nicht angefasst"
            result[name] = entry
            continue
        if c.get("title") == old:
            # Verweis an bisherige Mitglieder VOR Umbenennung
            mid, pin = send_pin(
                chat_id,
                f"🔀 Umstrukturierung, mein Lieber!\n\n{old} wird "
                f"aufgelöst – die Region ist feingliedrig abgedeckt.\n"
                f"{verweis}\n\nDieser Kanal wird jetzt 🚇 {name} "
                f"({gebiet}). Bleib gern hier für ÖPNV-Störungen!")
            entry["verweis_msg"], entry["verweis_pin"] = mid, pin
        entry["title_ok"] = ok(call("setChatTitle",
                                    {"chat_id": chat_id, "title": title}))
        desc = (f"🚇 {name} – Störungen, Ausfälle & Verspätungen "
                f"verbundweit: {gebiet}. S-Bahn, U-Bahn, Tram & Bus. "
                f"📩 Sichtung: DM @Uffbasse_bot")[:255]
        entry["desc_ok"] = ok(call("setChatDescription",
                                   {"chat_id": chat_id,
                                    "description": desc}))
        intro = (f"🚇 {name} – euer Verbund-Ticker!\n\n"
                 f"Hier laufen Störungen, Ausfälle und Verspätungen "
                 f"verbundweit für {gebiet} – S-Bahn, U-Bahn, Tram & "
                 f"Bus, alle Linien und Orte im Verbundgebiet.\n\n"
                 f"{verweis}\n"
                 f"🤖 @Uffbasse_bot: /standort · /letzte60 · /strecke "
                 f"· /bahn · /korrektur\n"
                 f"🗂️ Alle Gruppen & Ticker: {WIKI}")
        mid, pin = send_pin(chat_id, intro)
        entry["intro_msg"], entry["pin_ok"] = mid, pin
        live = (call("getChat", {"chat_id": chat_id}).get("result") or {})
        entry["live_title"] = live.get("title")
        entry["link"] = live.get("invite_link") or entry["link"]
        entry["cities"] = []
        for city_old, city_id, city_new in cities:
            city = {"chat_id": city_id}
            cc = (call("getChat", {"chat_id": city_id}).get("result")
                  or {})
            city["live_title_before"] = cc.get("title")
            if cc.get("title") in (city_old, city_new):
                city["title_ok"] = ok(call(
                    "setChatTitle", {"chat_id": city_id,
                                     "title": city_new}))
                cdesc = (f"📸 {city_new} – Blitzer & Kontrollen\n"
                         f"🚇 {name}: {entry['link']}\n"
                         f"📩 Sichtung: DM @Uffbasse_bot")[:255]
                city["desc_ok"] = ok(call(
                    "setChatDescription",
                    {"chat_id": city_id, "description": cdesc}))
                rmid, rpin = send_pin(
                    city_id,
                    f"🚇 ÖPNV zieht um!\n\nLokale ÖPNV-Störungen laufen "
                    f"ab jetzt gebündelt im Verbund-Ticker:\n"
                    f"🚇 {name}: {entry['link']}\n\n"
                    f"Hier bleiben Blitzer & Kontrollen. 📸")
                city["referral_msg"], city["pin_ok"] = rmid, rpin
                cl = (call("getChat", {"chat_id": city_id})
                      .get("result") or {})
                city["live_title"] = cl.get("title")
            else:
                city["error"] = "Live-Titel passt nicht"
            entry["cities"].append(city)
        result[name] = entry
        time.sleep(0.3)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Verbund-Ticker aus 123-Platzhaltern einrichten (Klaus 28.12.2026).

Batch: Live-Titel-Gate (nur "123" wird umbenannt), Titel/Beschreibung/
Intro-Pin je Verbund-Kanal, OePNV aus Stadtchat raus (Titel ohne
"& OePNV", Verweis-Post pinnen), Welcome-Recht Offenbach live pruefen.
Ergebnis JSON in hidden_files, keine IDs im Git (nur hier im Code der
oeffentlichen Ticker, wie oepnv_post_run.py VERBUND_CHATS).
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from telegram_post import call  # noqa: E402

BASE = Path.home() / ("workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst"
                      "/hidden_files/uffbasse")
OUT = BASE / "oepnv-verbund-setup-20261228-2148.json"

# Klaus 28.12.2026 21:48 CET: drei offene Kanaele einbinden,
# groesste offene Verbunde VAB + VSN + VOR Wien (6x123 frei,
# 3 bleiben Platzhalter). Full-Stock: kein VAB/VSN/VOR-Ticker da.
ASSIGN = [
    ("ÖPNV.VAB", -1006003898135,
     "Verkehrsgemeinschaft am Bayerischen Untermain (Stadt + Landkreis Aschaffenburg, Landkreis Miltenberg)",
     [("Blitzer.Aschaffenburg-Spessart & ÖPNV", -5391122786, "Blitzer.Aschaffenburg-Spessart")]),
    ("ÖPNV.VSN", -1006042609406,
     "Verkehrsverbund Süd-Niedersachsen (Stadt + Landkreis Göttingen, Northeim, Holzminden)",
     [("Blitzer.Göttingen & ÖPNV", -1001499520148, "Blitzer.Göttingen")]),
    ("ÖPNV.VOR Wien", -1005957774836,
     "Verkehrsverbund Ost-Region (Wien + Niederösterreich/Burgenland-Umland) 🇦🇹",
     [("Blitzer.Wien & ÖPNV 🇦🇹", -1006094895583, "Blitzer.Wien 🇦🇹")]),
]
OFFENBACH = -1005669734333


def ok(r):
    return bool(r.get("ok"))


def main():
    result = {}
    me = call("getMe", {})
    bot_id = (me.get("result") or {}).get("id")
    for name, chat_id, gebiet, cities in ASSIGN:
        entry = {"chat_id": chat_id}
        chat = call("getChat", {"chat_id": chat_id})
        c = chat.get("result") or {}
        entry["live_title_before"] = c.get("title")
        entry["link"] = c.get("invite_link")
        if c.get("title") not in ("123", f"{name} – Störungen S-Bahn, U-Bahn, Tram & Bus"):
            entry["error"] = "Live-Titel nicht 123, nicht angefasst"
            result[name] = entry
            continue
        title = f"{name} – Störungen S-Bahn, U-Bahn, Tram & Bus"
        entry["title_ok"] = ok(call("setChatTitle",
                                    {"chat_id": chat_id, "title": title}))
        desc = (f"🚇 {name} – Störungen, Ausfälle & Verspätungen "
                f"verbundweit: {gebiet}. S-Bahn, U-Bahn, Tram & Bus. "
                f"📩 Sichtung: DM @Uffbasse_bot")[:255]
        entry["desc_ok"] = ok(call("setChatDescription",
                                   {"chat_id": chat_id, "description": desc}))
        intro = (f"🚇 {name} – euer Verbund-Ticker!\n\n"
                 f"Hier laufen Störungen, Ausfälle und Verspätungen "
                 f"verbundweit für {gebiet} – S-Bahn, U-Bahn, Tram & Bus, "
                 f"alle Linien und Orte im Verbundgebiet.\n\n"
                 f"📸 Blitzer & Kontrollen bleiben in eurer Stadtgruppe.\n"
                 f"🤖 @Uffbasse_bot: /standort = akute Meldungen im "
                 f"10-km-Umkreis · /letzte60 · /strecke · /bahn · "
                 f"/korrektur\n"
                 f"🗂️ Alle Gruppen & Ticker: "
                 f"https://github.com/bo61462-cmd/uffbasse/wiki")
        msg = call("sendMessage", {"chat_id": chat_id, "text": intro,
                                   "disable_web_page_preview": True})
        mid = (msg.get("result") or {}).get("message_id")
        entry["intro_msg"] = mid
        entry["pin_ok"] = bool(mid) and ok(call(
            "pinChatMessage", {"chat_id": chat_id, "message_id": mid,
                               "disable_notification": True}))
        live = call("getChat", {"chat_id": chat_id})
        entry["live_title"] = (live.get("result") or {}).get("title")
        entry["link"] = (live.get("result") or {}).get("invite_link") \
            or entry["link"]
        # Stadtchats: OePNV raus + Verweis-Pin (nur passender Live-Titel)
        entry["cities"] = []
        for city_old, city_id, city_new in cities:
         city = {"chat_id": city_id}
         cc = call("getChat", {"chat_id": city_id})
         city["live_title_before"] = (cc.get("result") or {}).get("title")
         if city["live_title_before"] in (city_old, city_new):
             city["title_ok"] = ok(call(
                 "setChatTitle", {"chat_id": city_id, "title": city_new}))
             cdesc = (f"📸 {city_new} – Blitzer & Kontrollen\n"
                      f"🚇 {name}: {entry['link']}\n"
                      f"📩 Sichtung: DM @Uffbasse_bot")[:255]
             city["desc_ok"] = ok(call(
                 "setChatDescription",
                 {"chat_id": city_id, "description": cdesc}))
             ref = (f"🚇 ÖPNV zieht um!\n\nLokale ÖPNV-Störungen laufen "
                    f"ab jetzt nicht mehr hier, sondern gebündelt im "
                    f"Verbund-Ticker:\n🚇 {name}: {entry['link']}\n\n"
                    f"Hier bleiben Blitzer & Kontrollen. 📸")
             rmsg = call("sendMessage", {"chat_id": city_id, "text": ref,
                                         "disable_web_page_preview": True})
             rmid = (rmsg.get("result") or {}).get("message_id")
             city["referral_msg"] = rmid
             city["pin_ok"] = bool(rmid) and ok(call(
                 "pinChatMessage", {"chat_id": city_id, "message_id": rmid,
                                    "disable_notification": True}))
             clive = call("getChat", {"chat_id": city_id})
             city["live_title"] = (clive.get("result") or {}).get("title")
         else:
             city["error"] = "Live-Titel passt nicht, nicht angefasst"
         entry["cities"].append(city)
        result[name] = entry
        time.sleep(0.3)
    # Offenbach Welcome-Recht live
    member = call("getChatMember", {"chat_id": OFFENBACH, "user_id": bot_id})
    m = member.get("result") or {}
    result["offenbach_welcome"] = {
        "chat_id": OFFENBACH, "status": m.get("status"),
        "can_send_welcome_messages": bool(m.get("can_send_welcome_messages")),
        "can_post_messages": m.get("can_post_messages"),
        "can_pin_messages": m.get("can_pin_messages"),
        "can_change_info": m.get("can_change_info"),
        "error": None if member.get("ok") else member.get("description"),
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

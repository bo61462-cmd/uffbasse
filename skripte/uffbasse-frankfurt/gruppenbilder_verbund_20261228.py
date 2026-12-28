#!/usr/bin/env python3
"""Gruppenbilder nach Verbund-Umbau (Klaus 28.12.2026 23:18 CET).

28 OePNV-Verbund-Ticker: Christin+Anja (Floeckchen-OePNV-Bild) mit
schwarz-gelbem Band + Brandwort OePNV.<Verbund>. Stadtgruppen ohne
OePNV + Blitzer.Bayern: schwarz-gelb Kamera, Brandwort Blitzer.
Community Chat: Austausch, kein Blitzer-Meldekanal.
Live-Titel-Gate vor jedem Setzen; Ergebnis JSON in hidden_files.
"""
import json, pathlib, re, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from telegram_post import call, set_chat_photo
from PIL import Image, ImageDraw, ImageFont

BASE = pathlib.Path.home() / ("workspace/goals/mehr-buchungen-f-r-meinen-"
                              "fahrdienst/hidden_files/uffbasse")
IMG = pathlib.Path.home() / "workspace/instagram/uffbasse-frankfurt/gruppenbilder"
OUT = BASE / "gruppenbilder-verbund-20261228.json"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
Y, B, W, S = (255, 210, 0), (10, 10, 10), (255, 255, 255), 800

VERBUND = {
    "ÖPNV.RMV": -1005659556784, "ÖPNV.RNN": -1005887043914,
    "ÖPNV.VRR": -1006007130792, "ÖPNV.VRN": -1006053935371,
    "ÖPNV.VBB": -1006050542337, "ÖPNV.VRS": -1005984482883,
    "ÖPNV.HVV": -1005758293557, "ÖPNV.MVV": -1005829887578,
    "ÖPNV.VVS": -1005815329122, "ÖPNV.VGN": -1006053361111,
    "ÖPNV.GVH": -1005723755991, "ÖPNV.MDV": -1006025613931,
    "ÖPNV.NVM": -1001442826238, "ÖPNV.AVV Augsburg": -1001255218299,
    "ÖPNV.NVV": -5496494354, "ÖPNV.VRT": -1001118821233,
    "ÖPNV.KVV": -1001343687756, "ÖPNV.VVO": -1001405903304,
    "ÖPNV.marego": -1001480713977, "ÖPNV.VMT": -1001432770808,
    "ÖPNV.NAH.SH": -1005858975587, "ÖPNV.VVW": -1005753135934,
    "ÖPNV.VAB": -1006003898135, "ÖPNV.VSN": -1006042609406,
    "ÖPNV.VOR Wien": -1005957774836, "ÖPNV.OWL": -1005872755602,
    "ÖPNV.VBN": -1005906376632, "ÖPNV.AVV Aachen": -1005896856765,
    "ÖPNV.WestfalenTarif": -1005980449469, "ÖPNV.VMS": -1005600518302,
    "ÖPNV.VRB": -1005923487442, "ÖPNV.saarVV": -1005605416498,
    "ÖPNV.RVF": -1005912067075,
}
CITIES = {
    "Blitzer.Frankfurt": -1005791947194, "Blitzer.Wiesbaden": -1005677028424,
    "Blitzer.Mainz": -1005670751390, "Blitzer.Darmstadt": -1005927915834,
    "Blitzer.Offenbach": -1005669734333, "Blitzer.Hanau": -5474886017,
    "Blitzer.Essen": -1001458586597, "Blitzer.Dortmund": -1005631745373,
    "Blitzer.Bochum": -1005650102312, "Blitzer.Duisburg": -1005950053699,
    "Blitzer.Oberhausen": -1005615646098,
    "Blitzer.Düsseldorf-Neuss-Mettmann": -1001440562203,
    "Blitzer.Mannheim": -1005772329073, "Blitzer.Speyer": -1005979477649,
    "Blitzer030 Berlin": -1005959999642, "Blitzer.Köln": -1006089023133,
    "Blitzer.Bonn": -1006076034329, "Blitzer.Hamburg": -5378003587,
    "Blitzer.München": -1001175783640, "Blitzer.Stuttgart": -1001219713062,
    "Blitzer.Nürnberg": -1001350314316, "Blitzer.Hannover": -1005701686001,
    "Blitzer.Leipzig": -1005880324581, "Blitzer.Halle": -1005661681338,
    "Blitzer.Aschaffenburg-Spessart": -5391122786,
    "Blitzer.Göttingen": -1001499520148, "Blitzer.Wien 🇦🇹": -1006094895583,
    "Blitzer.Bielefeld": -1005941771805, "Blitzer.Bremen": -1005698613860,
    "Blitzer.Aachen": -1005693467227, "Blitzer.Würzburg": -5152345365,
    "Blitzer.Augsburg": -1006065006305, "Blitzer.Kassel": -5302550237,
    "Blitzer.Trier": -1005696770578, "Blitzer.Karlsruhe": -5217457572,
    "Blitzer.Dresden": -1005922667366, "Blitzer.Magdeburg": -1005818022777,
    "Blitzer.Erfurt": -1005886404845, "Blitzer.Jena": -1006024616851,
    "Blitzer.Kiel": -1005938218929,
    "Blitzer.Rostock-Mittleres Mecklenburg": -5001532430,
    "Blitzer.Bayern": -1001430857766,
    "Blitzer.Münster": -1005948368806, "Blitzer.Chemnitz": -1005901801504,
    "Blitzer.Braunschweig": -1001358784506,
    "Blitzer.Saarbrücken": -1001417285324,
    "Blitzer.Freiburg": -1005983046841,
}
COMMUNITY = {"Uffbasse.Community Chat": -1005690835575}


def slug(n):
    n = n.lower().replace("ä", "ae").replace("ö", "oe") \
         .replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def fit(d, text, maxw, start):
    size = start
    while size > 18:
        f = ImageFont.truetype(FONT, size)
        if all(d.textlength(l, font=f) <= maxw for l in text.split("\n")):
            return f
        size -= 4
    return ImageFont.truetype(FONT, size)


def camera(d, cx, cy):
    w, h = 230, 150
    x0, y0, x1, y1 = cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2
    d.rounded_rectangle([x0, y0, x1, y1], radius=28, fill=Y)
    d.rounded_rectangle([cx - 55, y0 - 38, cx + 55, y0 + 10], radius=14, fill=Y)
    for r, c in [(52, B), (30, Y), (14, B)]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    bx, by = x1 + 18, y0 - 70
    d.polygon([(bx + 38, by), (bx, by + 72), (bx + 30, by + 72),
               (bx + 8, by + 128), (bx + 66, by + 52), (bx + 34, by + 52)],
              fill=Y, outline=B, width=4)


def wrap_region(region):
    region = region.upper()
    if len(region) > 16:
        if "-" in region:
            p = region.split("-"); mid = max(1, len(p) // 2)
            return "-".join(p[:mid]) + "\n" + "-".join(p[mid:])
        if " " in region:
            p = region.split(" "); mid = max(1, len(p) // 2)
            return " ".join(p[:mid]) + "\n" + " ".join(p[mid:])
    return region


def blitzer_image(name):
    region = name.replace("Blitzer.", "").replace("Blitzer030 ", "030 ")
    region = re.sub(r"\s*[🇦🇹🇨🇭🇳🇱🇵🇱🇫🇷🇱🇺🇧🇪]+$", "", region)
    region = wrap_region(region)
    img = Image.new("RGB", (S, S), B); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, S - 1, 26], fill=Y)
    d.rectangle([0, S - 27, S - 1, S - 1], fill=Y)
    camera(d, S // 2 - 30, 235)
    d.text((S // 2, 430), "BLITZER", font=fit(d, "BLITZER", 700, 118),
           fill=Y, anchor="mm")
    f = fit(d, region, 700, 86); lines = region.split("\n")
    y = 545 if len(lines) == 1 else 520
    for l in lines:
        d.text((S // 2, y), l, font=f, fill=W, anchor="mm")
        y += int(f.size * 1.15)
    d.text((S // 2, 715), "BLITZER & KONTROLLEN",
           font=ImageFont.truetype(FONT, 34), fill=Y, anchor="mm")
    p = IMG / f"gruppenbild-{slug(name)}.jpg"; img.save(p, quality=92)
    return p


def oepnv_image(name):
    src = Image.open(IMG / "gruppenbild-oepnv-ticker-floeckchen.jpg") \
        .convert("RGB")
    w, h = src.size; side = min(w, h)
    src = src.crop(((w - side) // 2, 0, (w - side) // 2 + side, side)) \
        .resize((S, S))
    d = ImageDraw.Draw(src)
    d.rectangle([0, S - 190, S, S], fill=B)
    d.rectangle([0, S - 190, S, S - 178], fill=Y)
    label = name.upper()
    d.text((S // 2, S - 122), label, font=fit(d, label, 740, 92),
           fill=Y, anchor="mm")
    d.text((S // 2, S - 48), "S-BAHN · U-BAHN · TRAM · BUS",
           font=ImageFont.truetype(FONT, 34), fill=W, anchor="mm")
    p = IMG / f"gruppenbild-{slug(name)}.jpg"; src.save(p, quality=92)
    return p


def community_image():
    img = Image.new("RGB", (S, S), B); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, S - 1, 26], fill=Y)
    d.rectangle([0, S - 27, S - 1, S - 1], fill=Y)
    # Sprechblasen statt Kamera: Austausch, kein Meldekanal
    d.rounded_rectangle([190, 150, 560, 330], radius=45, fill=Y)
    d.polygon([(300, 330), (300, 410), (390, 330)], fill=Y)
    for cx in (300, 375, 450):
        d.ellipse([cx - 24, 216, cx + 24, 264], fill=B)
    d.rounded_rectangle([330, 300, 640, 450], radius=45, outline=Y, width=14)
    d.text((S // 2, 545), "UFFBASSE", font=fit(d, "UFFBASSE", 700, 104),
           fill=Y, anchor="mm")
    d.text((S // 2, 640), "COMMUNITY CHAT",
           font=fit(d, "COMMUNITY CHAT", 700, 72), fill=W, anchor="mm")
    d.text((S // 2, 720), "AUSTAUSCH & FRAGEN",
           font=ImageFont.truetype(FONT, 34), fill=Y, anchor="mm")
    p = IMG / "gruppenbild-uffbasse-community-chat.jpg"
    img.save(p, quality=92)
    return p


def main():
    dry = "--dry-run" in sys.argv
    jobs = ([(n, c, "oepnv") for n, c in VERBUND.items()] +
            [(n, c, "blitzer") for n, c in CITIES.items()] +
            [(n, c, "community") for n, c in COMMUNITY.items()])
    doc = json.loads(OUT.read_text()) if OUT.exists() else {"ziele": {}}
    me = (call("getMe", {}).get("result") or {}).get("id")
    for name, cid, kind in jobs:
        if doc["ziele"].get(name, {}).get("ok") and not dry:
            print(name, "schon ok"); continue
        chat = call("getChat", {"chat_id": cid})
        title = (chat.get("result") or {}).get("title")
        member = call("getChatMember", {"chat_id": cid, "user_id": me})
        m = member.get("result") or {}
        can = m.get("can_change_info")
        entry = {"chat_id": cid, "kind": kind, "live_title": title,
                 "bot_status": m.get("status"), "can_change_info": can}
        # Live-Titel-Gate: Titel muss zum Ziel passen, sonst nicht anfassen
        gate = bool(title) and (title == name or title.startswith(name + " –")
                                or title.startswith(name + " "))
        entry["gate"] = gate
        if not gate:
            entry.update(ok=False, err="Live-Titel passt nicht")
            doc["ziele"][name] = entry
            OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
            print(name, "GATE", title, flush=True); continue
        img = (oepnv_image(name) if kind == "oepnv" else
               community_image() if kind == "community" else
               blitzer_image(name))
        entry["img"] = str(img)
        if dry:
            entry["ok"] = None
        else:
            try:
                r = set_chat_photo(str(cid), img)
            except Exception as ex:
                r = {"ok": False, "description": str(ex)}
            entry["ok"] = bool(r.get("ok"))
            if not entry["ok"]:
                entry["err"] = str(r)[:250]
            # verifizieren: Foto vorhanden
            live = call("getChat", {"chat_id": cid}).get("result") or {}
            entry["photo_present"] = bool(live.get("photo"))
            entry["live_title_after"] = live.get("title")
        doc["ziele"][name] = entry
        OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
        print(name, kind, entry["ok"], entry.get("err", "")[:80], flush=True)
        time.sleep(0.25)
    ok = sum(1 for v in doc["ziele"].values() if v.get("ok"))
    print(f"FERTIG ok={ok}/{len(jobs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

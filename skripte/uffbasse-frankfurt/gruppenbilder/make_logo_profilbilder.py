#!/usr/bin/env python3
"""Telegram-Gruppenbilder im Original-Design vom Anfang (Klaus 16.12.2026).

Schwarz-gelb wie die ersten Gruppenbilder: gelbe Balken oben/unten,
gelbes Motiv (Blitzerkamera mit Blitz / Tram / Zug / Bus / Warnsymbol),
Marke in Gelb, Zielname in Weiss, Unterzeile in Gelb. Kein Emoji im Bild
(Kaestchen-Fehler), Marke passend zum Zielnamen, identische Farben und
Verteilung fuer alle Ziele, nur Marke/Zielname/Unterzeile/Motiv variieren.
Wappen werden nicht verwendet (Verwechslungsgefahr), stattdessen Symbole.
"""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import re

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
S = 800
YELLOW = (255, 210, 0)   # bisheriger Uffbasse-Gelbton
BLACK = (10, 10, 10)
WHITE = (255, 255, 255)

def _fit(draw, text, max_w, start, min_size=22):
    size = start
    while size > min_size:
        f = ImageFont.truetype(FONT, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return ImageFont.truetype(FONT, min_size)

def _wrap(draw, text, max_w, start):
    for size in range(start, 21, -2):
        f = ImageFont.truetype(FONT, size)
        tokens = re.split(r'(?<=[-\s/])', text)
        lines, cur = [], ""
        for tok in tokens:
            if draw.textlength(cur + tok, font=f) <= max_w or not cur:
                cur += tok
            else:
                lines.append(cur.strip()); cur = tok
        if cur.strip():
            lines.append(cur.strip())
        if len(lines) <= 3 and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
    return ImageFont.truetype(FONT, 22), [text]

def _camera(d, cx, cy, scale=1.0):
    w, h = int(230*scale), int(150*scale)
    x0, y0, x1, y1 = cx-w//2, cy-h//2, cx+w//2, cy+h//2
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(28*scale), fill=YELLOW)
    d.rounded_rectangle([cx-int(55*scale), y0-int(38*scale), cx+int(55*scale), y0+int(10*scale)],
                        radius=int(14*scale), fill=YELLOW)
    for r, col in ((52, BLACK), (30, YELLOW), (14, BLACK)):
        r = int(r*scale); d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=col)
    bx, by = x1+int(18*scale), y0-int(70*scale)
    pts = [(bx+int(38*scale), by), (bx, by+int(72*scale)), (bx+int(30*scale), by+int(72*scale)),
           (bx+int(8*scale), by+int(128*scale)), (bx+int(66*scale), by+int(52*scale)),
           (bx+int(34*scale), by+int(52*scale))]
    d.polygon(pts, fill=YELLOW, outline=BLACK, width=4)

def _vehicle(d, cx, cy, kind):
    # Tram/Zug/Bus-Front in Gelb, Fenster schwarz, Raeder/Schienen.
    x0, y0, x1, y1 = cx-150, cy-95, cx+150, cy+85
    d.rounded_rectangle([x0, y0, x1, y1], radius=36, fill=YELLOW)
    d.rounded_rectangle([x0+28, y0+26, x1-28, y0+96], radius=14, fill=BLACK)
    d.rectangle([cx-6, y0+26, cx+6, y0+96], fill=YELLOW)
    for dx in (-92, 92):
        d.ellipse([cx+dx-20, y1-52, cx+dx+20, y1-12], fill=BLACK)
        d.ellipse([cx+dx-8, y1-40, cx+dx+8, y1-24], fill=YELLOW)
    if kind == "tram":
        d.line([cx, y0, cx-70, y0-58], fill=YELLOW, width=10)
        d.line([cx, y0, cx+70, y0-58], fill=YELLOW, width=10)
        d.line([cx-90, y0-58, cx+90, y0-58], fill=YELLOW, width=10)
        for dx in (-105, 105):
            d.line([cx+dx, y1+8, cx+dx-38, y1+52], fill=YELLOW, width=10)
        d.line([cx-150, y1+34, cx+150, y1+34], fill=YELLOW, width=8)
    elif kind == "zug":
        for dx in (-105, 105):
            d.line([cx+dx, y1+8, cx+dx-38, y1+52], fill=YELLOW, width=10)
        d.line([cx-150, y1+34, cx+150, y1+34], fill=YELLOW, width=8)
    else:  # bus
        for dx in (-105, 105):
            d.ellipse([cx+dx-26, y1-14, cx+dx+26, y1+38], fill=YELLOW)
            d.ellipse([cx+dx-12, y1, cx+dx+12, y1+24], fill=BLACK)

def _warning(d, cx, cy):
    pts = [(cx, cy-115), (cx-125, cy+95), (cx+125, cy+95)]
    d.polygon(pts, fill=YELLOW)
    inner = [(cx, cy-72), (cx-82, cy+68), (cx+82, cy+68)]
    d.polygon(inner, fill=BLACK)
    d.rectangle([cx-11, cy-38, cx+11, cy+28], fill=YELLOW)
    d.ellipse([cx-13, cy+40, cx+13, cy+66], fill=YELLOW)

def _chat(d, cx, cy):
    d.rounded_rectangle([cx-150, cy-85, cx+70, cy+45], radius=34, fill=YELLOW)
    d.polygon([(cx-95, cy+40), (cx-95, cy+105), (cx-25, cy+40)], fill=YELLOW)
    d.rounded_rectangle([cx-30, cy-25, cx+155, cy+85], radius=34, outline=YELLOW, width=16)
    for dx in (-95, -40, 15):
        d.ellipse([cx+dx-13, cy-33, cx+dx+13, cy-7], fill=BLACK)

def _road(d, cx, cy):
    # Autobahn-Schild mit Fahrbahnen
    d.rounded_rectangle([cx-150, cy-100, cx+150, cy+100], radius=28, fill=YELLOW)
    d.rounded_rectangle([cx-128, cy-78, cx+128, cy+78], radius=20, fill=BLACK)
    d.polygon([(cx-78, cy+62), (cx-28, cy-58), (cx-8, cy-58), (cx-34, cy+62)], fill=YELLOW)
    d.polygon([(cx+78, cy+62), (cx+28, cy-58), (cx+8, cy-58), (cx+34, cy+62)], fill=YELLOW)
    for yy in (-38, 2, 42):
        d.rectangle([cx-6, cy+yy, cx+6, cy+yy+22], fill=YELLOW)

MOTIFS = {"kamera": lambda d: _camera(d, S//2-30, 185, 0.88),
          "tram": lambda d: _vehicle(d, S//2, 195, "tram"),
          "zug": lambda d: _vehicle(d, S//2, 195, "zug"),
          "bus": lambda d: _vehicle(d, S//2, 195, "bus"),
          "warnung": lambda d: _warning(d, S//2, 185),
          "chat": lambda d: _chat(d, S//2, 185),
          "autobahn": lambda d: _road(d, S//2, 185)}

def make_logo(brand: str, name: str, subtitle: str, out: Path, motif: str = "kamera") -> Path:
    for txt in (brand, name, subtitle):
        if any(ord(c) > 0x2500 for c in txt):
            raise ValueError(f"Emoji/Symbol im Logo-Text verboten: {txt!r}")
    img = Image.new("RGB", (S, S), BLACK)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, S-1, 26], fill=YELLOW)
    d.rectangle([0, S-27, S-1, S-1], fill=YELLOW)
    MOTIFS[motif](d)
    f_brand = _fit(d, brand, 700, 92)
    d.text((S//2, 360), brand, font=f_brand, fill=YELLOW, anchor="mm")
    f_name, lines = _wrap(d, name.upper(), 700, 60)
    y = 545 - (len(lines)-1) * f_name.size * 0.62
    for line in lines:
        d.text((S//2, y), line, font=f_name, fill=WHITE, anchor="mm")
        y += f_name.size * 1.24
    f_sub = _fit(d, subtitle.upper(), 700, 38)
    d.text((S//2, 712), subtitle.upper(), font=f_sub, fill=YELLOW, anchor="mm")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out

if __name__ == "__main__":
    base = Path(__file__).parent / "logo-neu"
    make_logo("BLITZER", "Blitzer.Chemnitz-Plauen-Vogtland-Erzgebirge",
              "Blitzer & Kontrollen", base / "beispiel-chemnitz.jpg", "kamera")
    make_logo("ÖPNV", "ÖPNV.Rhein-Main", "S-Bahn · U-Bahn · Tram · Bus",
              base / "beispiel-oepnv.jpg", "tram")
    print("ok")

CHRISTIN_ANJA = Path(__file__).parent / "gruppenbild-oepnv-ticker-floeckchen.jpg"

def make_oepnv_logo(brand: str, name: str, subtitle: str, out: Path) -> Path:
    """OEPNV/Bahn: Christin und Anja beide drauf (wie Bahn.Ticker),
    Foto oben, darunter Original-Layout schwarz-gelb, Text lesbar."""
    for txt in (brand, name, subtitle):
        if any(ord(c) > 0x2500 for c in txt):
            raise ValueError(f"Emoji/Symbol im Logo-Text verboten: {txt!r}")
    img = Image.new("RGB", (S, S), BLACK)
    photo = Image.open(CHRISTIN_ANJA).convert("RGB")
    # Ausschnitt: beide Gesichter + gelbe Tram/Bus im Hintergrund
    w, h = photo.size
    crop = photo.crop((0, int(h*0.02), w, int(h*0.72))).resize((S, 400))
    img.paste(crop, (0, 26))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, S-1, 26], fill=YELLOW)
    d.rectangle([0, 426, S-1, 438], fill=YELLOW)
    d.rectangle([0, S-27, S-1, S-1], fill=YELLOW)
    f_brand = _fit(d, brand, 700, 84)
    d.text((S//2, 505), brand, font=f_brand, fill=YELLOW, anchor="mm")
    f_name, lines = _wrap(d, name.upper(), 700, 56)
    y = 620 - (len(lines)-1) * f_name.size * 0.62
    for line in lines:
        d.text((S//2, y), line, font=f_name, fill=WHITE, anchor="mm")
        y += f_name.size * 1.24
    f_sub = _fit(d, subtitle.upper(), 700, 34)
    d.text((S//2, 728), subtitle.upper(), font=f_sub, fill=YELLOW, anchor="mm")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out

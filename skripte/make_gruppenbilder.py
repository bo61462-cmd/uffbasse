#!/usr/bin/env python3
"""Einheitliche Telegram-Gruppenbilder Uffbasse: schwarz-gelb, Blitzer-Symbol."""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import textwrap

OUT = Path(__file__).parent
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
S = 800
YELLOW = (255, 210, 0)
BLACK = (10, 10, 10)
WHITE = (255, 255, 255)

GROUPS = [
    ("frankfurt", "UFFBASSE", "FRANKFURT"),
    ("offenbach", "UFFBASSE", "OFFENBACH"),
    ("aschaffenburg", "UFFBASSE", "ASCHAFFENBURG"),
    ("rhein-neckar", "UFFBASSE", "RHEIN-NECKAR"),
    ("main-kinzig", "UFFBASSE", "MAIN-KINZIG"),
    ("wetterau", "UFFBASSE", "WETTERAU"),
    ("gross-gerau", "UFFBASSE", "GROSS-GERAU"),
    ("wiesbaden", "UFFBASSE", "WIESBADEN"),
    ("mainz", "UFFBASSE", "MAINZ"),
    ("darmstadt", "UFFBASSE", "DARMSTADT"),
    ("rhein-nahe", "UFFBASSE", "RHEIN-NAHE"),
    ("rhein-lahn", "UFFBASSE", "RHEIN-LAHN"),
    ("limburg-weilburg-westerwald", "UFFBASSE", "LIMBURG-WEILBURG\nWESTERWALD"),
    ("rhein-hunsrueck", "UFFBASSE", "RHEIN-HUNSRÜCK"),
    ("giessen", "UFFBASSE", "GIESSEN"),
    ("lahn-dill", "UFFBASSE", "LAHN-DILL"),
    ("vogelsberg", "UFFBASSE", "VOGELSBERG"),
    ("marburg-biedenkopf", "UFFBASSE", "MARBURG-\nBIEDENKOPF"),
    ("odenwald", "UFFBASSE", "ODENWALD"),
    ("blitzer030", "BLITZER030", "BERLIN"),
    ("blitzer-broadcast", "BLITZER", "BROADCAST"),
    ("taunus", "UFFBASSE", "TAUNUS"),
    ("bergstrasse", "UFFBASSE", "BERGSTRASSE"),
    ("dortmund", "BLITZER", "DORTMUND"),
    ("duesseldorf", "BLITZER", "DÜSSELDORF"),
    ("essen", "BLITZER", "ESSEN"),
    ("rhein-neckar-pfalz", "BLITZER", "RHEIN-NECKAR\nPFALZ"),
    ("duisburg", "BLITZER", "DUISBURG"),
    ("bochum", "BLITZER", "BOCHUM"),
    ("gelsenkirchen", "BLITZER", "GELSENKIRCHEN"),
    ("oberhausen", "BLITZER", "OBERHAUSEN"),
    ("hagen", "BLITZER", "HAGEN"),
    ("hamm", "BLITZER", "HAMM"),
    ("herne", "BLITZER", "HERNE"),
    ("bottrop", "BLITZER", "BOTTROP"),
    ("recklinghausen", "BLITZER", "RECKLINGHAUSEN"),
    ("mannheim", "BLITZER", "MANNHEIM"),
    ("koeln", "BLITZER", "KÖLN"),
    ("bonn", "BLITZER", "BONN"),
    ("aachen", "BLITZER", "AACHEN"),
    ("saarbruecken", "BLITZER", "SAARBRÜCKEN"),
    ("kassel", "BLITZER", "KASSEL"),
    ("halle", "BLITZER", "HALLE"),
    ("hannover", "BLITZER", "HANNOVER"),
    ("bremen", "BLITZER", "BREMEN"),
    ("wuppertal", "BLITZER", "WUPPERTAL"),
    ("moenchengladbach", "BLITZER", "MÖNCHEN-\nGLADBACH"),
    ("potsdam", "BLITZER", "POTSDAM"),
    ("oldenburg", "BLITZER", "OLDENBURG"),
    ("leverkusen", "BLITZER", "LEVERKUSEN"),
    ("leipzig", "BLITZER", "LEIPZIG"),
    ("kiel", "BLITZER", "KIEL"),
    ("luebeck", "BLITZER", "LÜBECK"),
    ("erfurt", "BLITZER", "ERFURT"),
    ("jena", "BLITZER", "JENA"),
    ("krefeld", "BLITZER", "KREFELD"),
    ("heilbronn", "BLITZER", "HEILBRONN"),
    ("goettingen", "BLITZER", "GÖTTINGEN"),
    ("hauptquartier", "BLITZER", "HAUPTQUARTIER"),
    ("wuerzburg", "BLITZER", "WÜRZBURG"),
    ("ludwigshafen", "BLITZER", "LUDWIGS-\nHAFEN"),
    ("oepnv-zentrale", "ÖPNV", "ZENTRALE", "BAHN · BUS · TRAM"),
    ("stadtverkehr-ticker", "STADTVERKEHR", "TICKER", "U-BAHN · TRAM · BUS"),
    ("oepnv-rhein-main", "ÖPNV", "RHEIN-MAIN", "S-BAHN · U-BAHN · TRAM · BUS"),
    ("oepnv-berlin", "ÖPNV", "BERLIN", "S-BAHN · U-BAHN · TRAM · BUS"),
    ("wien", "BLITZER", "WIEN"),
    ("oepnv-ruhrgebiet", "ÖPNV", "RUHRGEBIET", "S-BAHN · U-BAHN · TRAM · BUS"),
    ("oepnv-hamburg", "ÖPNV", "HAMBURG", "S-BAHN · U-BAHN · BUS"),
    ("oepnv-muenchen", "ÖPNV", "MÜNCHEN", "S-BAHN · U-BAHN · TRAM · BUS"),
    ("oepnv-koeln-bonn", "ÖPNV", "KÖLN-BONN", "S-BAHN · STADTBAHN · BUS"),
    ("oepnv-stuttgart", "ÖPNV", "STUTTGART", "S-BAHN · STADTBAHN · BUS"),
    ("oepnv-hannover", "ÖPNV", "HANNOVER", "S-BAHN · STADTBAHN · BUS"),
    ("solingen", "BLITZER", "SOLINGEN"),
    ("ingolstadt", "BLITZER", "INGOLSTADT"),
    ("heidelberg", "BLITZER", "HEIDELBERG"),
]

def fit(draw, text, max_w, start):
    size = start
    while size > 20:
        f = ImageFont.truetype(FONT, size)
        lines = text.split("\n")
        if all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f
        size -= 4
    return ImageFont.truetype(FONT, size)

def camera(draw, cx, cy, scale=1.0):
    # Blitzer-Kamera-Symbol: Gehäuse + Linse + Blitz
    w, h = int(230*scale), int(150*scale)
    x0, y0, x1, y1 = cx-w//2, cy-h//2, cx+w//2, cy+h//2
    draw.rounded_rectangle([x0, y0, x1, y1], radius=int(28*scale), fill=YELLOW)
    # Sucher oben
    draw.rounded_rectangle([cx-int(55*scale), y0-int(38*scale), cx+int(55*scale), y0+int(10*scale)],
                           radius=int(14*scale), fill=YELLOW)
    # Linse
    r = int(52*scale)
    draw.ellipse([cx-r, cy-r, cx+r, cy+r], fill=BLACK)
    r2 = int(30*scale)
    draw.ellipse([cx-r2, cy-r2, cx+r2, cy+r2], fill=YELLOW)
    r3 = int(14*scale)
    draw.ellipse([cx-r3, cy-r3, cx+r3, cy+r3], fill=BLACK)
    # Blitz rechts oben
    bx, by = x1+int(18*scale), y0-int(70*scale)
    pts = [(bx+int(38*scale), by), (bx, by+int(72*scale)), (bx+int(30*scale), by+int(72*scale)),
           (bx+int(8*scale), by+int(128*scale)), (bx+int(66*scale), by+int(52*scale)),
           (bx+int(34*scale), by+int(52*scale))]
    draw.polygon(pts, fill=YELLOW, outline=BLACK, width=4)

for entry in GROUPS:
    slug, brand, region = entry[:3]
    sub = entry[3] if len(entry) > 3 else "BLITZER & KONTROLLEN"
    img = Image.new("RGB", (S, S), BLACK)
    d = ImageDraw.Draw(img)
    # gelber Rahmen (kreis-sicher: Inhalt mittig)
    d.rectangle([0, 0, S-1, 26], fill=YELLOW)
    d.rectangle([0, S-27, S-1, S-1], fill=YELLOW)
    camera(d, S//2 - 30, 235, 1.0)
    f_brand = fit(d, brand, 700, 118)
    d.text((S//2, 430), brand, font=f_brand, fill=YELLOW, anchor="mm", stroke_width=2, stroke_fill=BLACK)
    f_region = fit(d, region, 700, 86)
    lines = region.split("\n")
    y = 545 if len(lines) == 1 else 520
    for line in lines:
        d.text((S//2, y), line, font=f_region, fill=WHITE, anchor="mm")
        y += int(f_region.size * 1.15)
    f_sub = ImageFont.truetype(FONT, 34)
    d.text((S//2, 715), sub, font=f_sub, fill=YELLOW, anchor="mm")
    path = OUT / f"gruppenbild-{slug}.jpg"
    img.save(path, quality=92)
    print(path)

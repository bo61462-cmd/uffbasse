"""Uffbasse.069 Textkarten-Vorlagen (Blitzer + Kontrolle), 1080x1350.
Aufruf: python3 textkarte.py blitzer|kontrolle|warnung "<Ort>" "<Ortskontext>" "<Uhrzeit>" "<Quelle>" <ausgabe.jpg>
Beispiel: python3 textkarte.py blitzer "Gutleutstraße, Frankfurt" "Einfahrt auf die A5 – Tempo 50" "11.12.2026, 09:35 Uhr" "@vorhees.jason (DM)" karte.jpg
"""
import sys, textwrap
from PIL import Image, ImageDraw, ImageFont

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
YELLOW = (255, 210, 0); WHITE = (245, 245, 245); GRAY = (190, 190, 190); BLACK = (10, 10, 10)

def font(size): return ImageFont.truetype(FONT, size)

def wrap(draw, text, f, max_w):
    lines = []
    for part in text.split('\n'):
        words, cur = part.split(), ''
        for w in words:
            t = (cur + ' ' + w).strip()
            if draw.textlength(t, font=f) <= max_w: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    return lines

def card(kind, ort, kontext, uhrzeit, quelle, out):
    im = Image.new('RGB', (1080, 1350), BLACK)
    d = ImageDraw.Draw(im)
    d.rectangle([24, 24, 1056, 1326], outline=YELLOW, width=6)
    # Kopfzeile
    f = font(44); t = 'UFFBASSE.069'
    d.text(((1080 - d.textlength(t, font=f)) / 2, 70), t, fill=WHITE, font=f)
    d.line([(120, 150), (960, 150)], fill=YELLOW, width=3)
    # Art
    label = {'blitzer': 'BLITZER', 'kontrolle': 'KONTROLLE',
             'warnung': 'WARNUNG'}.get(kind, 'KONTROLLE')
    f = font(120)
    d.text(((1080 - d.textlength(label, font=f)) / 2, 210), label, fill=YELLOW, font=f)
    y = 420
    # Ort
    f = font(72)
    for line in wrap(d, ort, f, 920):
        d.text(((1080 - d.textlength(line, font=f)) / 2, y), line, fill=WHITE, font=f)
        y += 92
    y += 30
    # Ortskontext
    f = font(54)
    for line in wrap(d, kontext, f, 920):
        d.text(((1080 - d.textlength(line, font=f)) / 2, y), line, fill=GRAY, font=f)
        y += 72
    # Uhrzeit
    if uhrzeit:
        f = font(50); t = uhrzeit
        d.text(((1080 - d.textlength(t, font=f)) / 2, 1010), t, fill=WHITE, font=f)
    # Quelle (fest)
    d.line([(120, 1120), (960, 1120)], fill=YELLOW, width=3)
    f = font(46); t = 'Quelle: ' + quelle
    for i, line in enumerate(wrap(d, t, f, 920)):
        d.text(((1080 - d.textlength(line, font=f)) / 2, 1150 + i * 60), line, fill=GRAY, font=f)
    im.save(out, quality=90)
    return out

if __name__ == '__main__':
    kind, ort, kontext, uhrzeit, quelle, out = sys.argv[1:7]
    print(card(kind, ort, kontext, uhrzeit, quelle, out))

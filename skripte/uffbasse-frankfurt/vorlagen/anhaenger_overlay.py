"""Blitzeranhänger-Foto mit Location-Overlay für den Sammelpost (Betreiber 12.12.2026 13:58 CET).
Gesamtpackage: echtes Archiv-/Quellenfoto + schwarzer Banner (gelb) mit
BLITZERANHÄNGER, Straße/Stadt, Details/Tempo/Richtung, Meldedatum, UFFBASSE.069.
Kennzeichen MÜSSEN vorher verpixelt sein (Archivfotos sind es); zusätzlich
--pixelate x,y,w,h (relativ 0-1, wiederholbar) für neue Fotos.

Einzel:  python3 anhaenger_overlay.py foto.jpg "Obermainanlage, Frankfurt" "Tempo 30, Ecke Weiherstraße" "gestern gemeldet 12.12.2026" out.jpg
Collage: python3 anhaenger_overlay.py --collage out.jpg foto1.jpg|"Ort 1"|"Details 1" foto2.jpg|"Ort 2"|"Details 2" ...
"""
import sys, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
YELLOW = (255, 210, 0); WHITE = (245, 245, 245); GRAY = (200, 200, 200); BLACK = (10, 10, 10)

def font(s): return ImageFont.truetype(FONT, s)

def wrap(d, text, f, max_w):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= max_w: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def pixelate(im, boxes):
    W, H = im.size
    for b in boxes:
        x, y, w, h = [float(v) for v in b.split(',')]
        box = (int(x*W), int(y*H), int((x+w)*W), int((y+h)*H))
        crop = im.crop(box).resize((max(1,(box[2]-box[0])//12), max(1,(box[3]-box[1])//12)), Image.NEAREST)
        im.paste(crop.resize((box[2]-box[0], box[3]-box[1]), Image.NEAREST), box)
    return im

def banner(im, ort, details, datum='', width=1080):
    """Foto auf width skalieren, Banner unten anhängen."""
    im = im.convert('RGB')
    h = int(im.height * width / im.width)
    im = im.resize((width, h), Image.LANCZOS)
    k = width/1080
    F = lambda n: font(max(20, int(n*k)))
    d0 = ImageDraw.Draw(Image.new('RGB', (width, 10)))
    ort_lines = wrap(d0, ort, F(52), width-64*k)
    det_lines = wrap(d0, details, F(38), width-64*k) if details else []
    dat_lines = wrap(d0, datum, F(36), width-64*k) if datum else []
    bh = int(78*k + len(ort_lines)*64*k + len(det_lines)*48*k + len(dat_lines)*46*k + 28*k)
    out = Image.new('RGB', (width, h+bh), BLACK)
    out.paste(im, (0, 0))
    d = ImageDraw.Draw(out)
    d.rectangle([0, h, width, h+max(4,int(8*k))], fill=YELLOW)
    y = h + int(22*k); x = int(32*k)
    d.text((x, y), 'BLITZERANHÄNGER', fill=YELLOW, font=F(44))
    if width >= 800:
        t = 'UFFBASSE.069'
        d.text((width-x-d.textlength(t, font=F(36)), y+int(6*k)), t, fill=GRAY, font=F(36))
    y += int(66*k)
    for ln in ort_lines:
        d.text((x, y), ln, fill=WHITE, font=F(52)); y += int(64*k)
    for ln in det_lines:
        d.text((x, y), ln, fill=GRAY, font=F(38)); y += int(48*k)
    for ln in dat_lines:
        d.text((x, y+int(4*k)), ln, fill=YELLOW, font=F(36)); y += int(46*k)
    return out

def collage(items, out_path, datum=''):
    """items: [(pfad, ort, details)] -> Gesamtpackage-Grid, max 10, je Foto eigenes Overlay."""
    items = items[:10]
    cols = 1 if len(items) == 1 else 2
    cell_w = 1080 // cols
    cells = [banner(Image.open(p), ort, det, datum, width=cell_w) for p, ort, det in items]
    rows = math.ceil(len(cells)/cols)
    row_h = [max(c.height for c in cells[r*cols:(r+1)*cols]) for r in range(rows)]
    out = Image.new('RGB', (1080, sum(row_h)), BLACK)
    y = 0
    for r in range(rows):
        for i, c in enumerate(cells[r*cols:(r+1)*cols]):
            out.paste(c, (i*cell_w, y))
        y += row_h[r]
    out.save(out_path, quality=90)
    return out_path

if __name__ == '__main__':
    args = sys.argv[1:]
    boxes = []
    while '--pixelate' in args:
        i = args.index('--pixelate'); boxes.append(args[i+1]); del args[i:i+2]
    if args and args[0] == '--collage':
        out = args[1]; datum = ''
        rest = args[2:]
        if rest and rest[0].startswith('datum='):
            datum = rest[0][6:]; rest = rest[1:]
        items = []
        for a in rest:
            p, ort, det = (a.split('|') + ['', ''])[:3]
            items.append((p, ort, det))
        print(collage(items, out, datum))
    else:
        foto, ort, details, datum, out = args[:5]
        im = pixelate(Image.open(foto), boxes) if boxes else Image.open(foto)
        banner(im, ort, details, datum).save(out, quality=90)
        print(out)

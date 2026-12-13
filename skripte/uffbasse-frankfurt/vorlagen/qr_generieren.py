#!/usr/bin/env python3
"""QR-Code ohne externe Pakete erzeugen (Byte-Mode, Fehlerkorrektur M, Version 1-6).

Anlass: 12.12.2026, kein `qrcode`/`segno`/`qrencode` auf der Maschine und
kein pip. Nur Standardbibliothek + PIL (vorhanden) fuer das PNG.
Aufruf: python3 qr_generieren.py [URL] [Zieldatei]
Standard: https://bo61462-cmd.github.io/uffbasse/
          -> qr-uffbasse-website.png (neben diesem Skript)
Selbstpruefung: Reed-Solomon-Syndrom je Block muss 0 sein, die aus der
Matrix zurueckgelesenen Codewoerter muessen die Eingabe ergeben.
"""
import sys
from pathlib import Path

# Version: (ECC-Codewoerter je Block, Anzahl Bloecke, Daten-Codewoerter gesamt,
#           Ausrichtungszentren, Rest-Bits) fuer ECC-Level M
TABLE_M = {
    1: (10, 1, 16, [], 0),
    2: (16, 1, 28, [6, 18], 7),
    3: (26, 1, 44, [6, 22], 7),
    4: (18, 2, 64, [6, 26], 7),
    5: (24, 2, 86, [6, 30], 7),
    6: (16, 4, 108, [6, 34], 7),
}

EXP = [0] * 512
LOG = [0] * 256
_x = 1
for i in range(255):
    EXP[i] = _x
    LOG[_x] = i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for i in range(255, 512):
    EXP[i] = EXP[i - 255]


def gf_mul(a, b):
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


def rs_generator(degree):
    poly = [1]
    for i in range(degree):
        poly = [gf_mul(c, EXP[i]) for c in poly] + [0]
        for j in range(len(poly) - 2, 0, -1):
            poly[j] ^= poly[j - 1]
    return poly


def rs_ecc(data, degree):
    gen = rs_generator(degree)
    result = [0] * degree
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i in range(degree):
            result[i] ^= gf_mul(gen[i + 1], factor)
    return result


def encode_data(payload: bytes, version: int) -> list[int]:
    _, _, data_total, _, _ = TABLE_M[version]
    bits = []

    def put(value, length):
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)          # Byte-Mode
    put(len(payload), 8)    # Laenge (Version < 10)
    for byte in payload:
        put(byte, 8)
    capacity = data_total * 8
    put(0, min(4, capacity - len(bits)))          # Terminator
    while len(bits) % 8:
        bits.append(0)
    codewords = []
    for i in range(0, len(bits), 8):
        byte = 0
        for bit in bits[i:i + 8]:
            byte = (byte << 1) | bit
        codewords.append(byte)
    pad = [0xEC, 0x11]
    i = 0
    while len(codewords) < data_total:
        codewords.append(pad[i % 2])
        i += 1
    return codewords


def interleave(data: list[int], version: int) -> list[int]:
    ecc_len, blocks, data_total, _, _ = TABLE_M[version]
    per_block = data_total // blocks
    data_blocks = [data[i * per_block:(i + 1) * per_block] for i in range(blocks)]
    ecc_blocks = [rs_ecc(block, ecc_len) for block in data_blocks]
    # Syndrom-Pruefung: Daten+ECC muss durch das Generatorpolynom teilbar sein
    for block, ecc in zip(data_blocks, ecc_blocks):
        assert rs_ecc(block + ecc, ecc_len) == [0] * ecc_len, "RS-Syndrom != 0"
    out = []
    for i in range(per_block):
        out.extend(block[i] for block in data_blocks)
    for i in range(ecc_len):
        out.extend(block[i] for block in ecc_blocks)
    return out


def format_bits(mask: int) -> int:
    data = (0b00 << 3) | mask  # ECC-Level M = 00
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


def build_matrix(codewords: list[int], version: int, mask: int = 0):
    _, _, _, align, remainder = TABLE_M[version]
    size = version * 4 + 17
    modules = [[None] * size for _ in range(size)]

    def set_module(x, y, value):
        if 0 <= x < size and 0 <= y < size:
            modules[y][x] = value

    def finder(cx, cy):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                dist = max(abs(dx), abs(dy))
                set_module(cx + dx, cy + dy, dist != 2 and dist != 4)

    finder(3, 3)
    finder(size - 4, 3)
    finder(3, size - 4)
    for i in range(size):  # Timing
        if modules[6][i] is None:
            modules[6][i] = i % 2 == 0
        if modules[i][6] is None:
            modules[i][6] = i % 2 == 0
    for cy in align:
        for cx in align:
            if modules[cy][cx] is not None:
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    set_module(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    # Format-Information reservieren (Werte unten gesetzt)
    for i in range(9):
        if modules[8][i] is None:
            modules[8][i] = False
        if modules[i][8] is None:
            modules[i][8] = False
    for i in range(8):
        if modules[8][size - 1 - i] is None:
            modules[8][size - 1 - i] = False
        if modules[size - 1 - i][8] is None:
            modules[size - 1 - i][8] = False
    modules[size - 8][8] = True  # dunkles Modul

    bits = []
    for byte in codewords:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    bits.extend([0] * remainder)

    def mask_bit(x, y):
        return (x + y) % 2 == 0 if mask == 0 else False

    index = 0
    upward = True
    x = size - 1
    while x > 0:
        if x == 6:
            x -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for y in rows:
            for dx in (0, -1):
                xx = x + dx
                if modules[y][xx] is None:
                    bit = bits[index] if index < len(bits) else 0
                    index += 1
                    modules[y][xx] = bool(bit) ^ mask_bit(xx, y)
        upward = not upward
        x -= 2
    assert index >= len(bits), "nicht alle Bits untergebracht"

    fmt = format_bits(mask)
    for i in range(15):
        bit = ((fmt >> i) & 1) == 1
        # Erste Kopie (L-Form oben links), modules[y][x]
        if i < 6:
            modules[i][8] = bit
        elif i == 6:
            modules[7][8] = bit
        elif i == 7:
            modules[8][8] = bit
        elif i == 8:
            modules[8][7] = bit
        else:
            modules[8][14 - i] = bit
        # Zweite Kopie (rechts in Zeile 8, unten in Spalte 8)
        if i < 8:
            modules[8][size - 1 - i] = bit
        else:
            modules[size - 15 + i][8] = bit
    modules[size - 8][8] = True  # dunkles Modul
    return modules


def read_back(modules, version, mask=0):
    """Codewoerter aus der Matrix zuruecklesen (Gegenprobe zur Platzierung)."""
    size = len(modules)
    _, _, _, align, _ = TABLE_M[version]
    function = [[False] * size for _ in range(size)]

    def mark(cx, cy, r):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    function[cy + dy][cx + dx] = True

    mark(3, 3, 4)
    mark(size - 4, 3, 4)
    mark(3, size - 4, 4)
    for i in range(size):
        function[6][i] = function[i][6] = True
    for i in list(range(9)) + list(range(size - 8, size)):
        function[8][i] = function[i][8] = True
    for cy in align:
        for cx in align:
            if not (cx <= 8 and cy <= 8) and not (cx >= size - 9 and cy <= 8) \
                    and not (cx <= 8 and cy >= size - 9):
                mark(cx, cy, 2)
    bits = []
    upward = True
    x = size - 1
    while x > 0:
        if x == 6:
            x -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for y in rows:
            for dx in (0, -1):
                xx = x + dx
                if not function[y][xx]:
                    bit = modules[y][xx] ^ ((xx + y) % 2 == 0 if mask == 0 else False)
                    bits.append(1 if bit else 0)
        upward = not upward
        x -= 2
    return [sum(bits[i + j] << (7 - j) for j in range(8))
            for i in range(0, len(bits) - 7, 8)]


def make_qr(text: str):
    payload = text.encode("utf-8")
    for version in sorted(TABLE_M):
        if len(payload) + 2 <= TABLE_M[version][2]:
            break
    else:
        raise SystemExit(f"Text zu lang ({len(payload)} Bytes, max. 106)")
    data = encode_data(payload, version)
    codewords = interleave(data, version)
    modules = build_matrix(codewords, version)
    assert read_back(modules, version)[:len(codewords)] == codewords, \
        "Ruecklese-Pruefung fehlgeschlagen"
    return modules, version


def render(modules, text, out: Path):
    from PIL import Image, ImageDraw, ImageFont

    scale, quiet = 24, 4
    size = len(modules)
    qr_px = (size + 2 * quiet) * scale
    label_h = 150
    img = Image.new("RGB", (qr_px, qr_px + label_h), "white")
    draw = ImageDraw.Draw(img)
    for y, row in enumerate(modules):
        for x, dark in enumerate(row):
            if dark:
                x0, y0 = (x + quiet) * scale, (y + quiet) * scale
                draw.rectangle([x0, y0, x0 + scale - 1, y0 + scale - 1], fill="black")

    def font(px, bold=True):
        names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
                 "NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf"]
        for name in names:
            for folder in ("/usr/share/fonts/truetype/dejavu/",
                           "/usr/share/fonts/truetype/noto/"):
                try:
                    return ImageFont.truetype(folder + name, px)
                except OSError:
                    continue
        return ImageFont.load_default()

    draw.text((qr_px / 2, qr_px + 38), "UFFBASSE – alle Gruppen & Kanäle",
              fill="black", font=font(44), anchor="mm")
    draw.text((qr_px / 2, qr_px + 102), text.replace("https://", ""),
              fill="black", font=font(36, bold=False), anchor="mm")
    img.save(out)
    return img.size


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "https://bo61462-cmd.github.io/uffbasse/"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else \
        Path(__file__).with_name("qr-uffbasse-website.png")
    modules, version = make_qr(url)
    dims = render(modules, url, out)
    print(f"OK {out} URL={url} Version={version} Module={len(modules)}x{len(modules)} "
          f"Bild={dims[0]}x{dims[1]} Bytes={out.stat().st_size} "
          f"Pruefung=RS-Syndrom0+Ruecklesen")

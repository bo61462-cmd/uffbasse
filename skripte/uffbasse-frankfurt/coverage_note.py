#!/usr/bin/env python3
"""Coverage-Zeile mit namentlich fehlenden Stationen (Klaus 29.12.2026).

Nicht nur X/Y: fehlende Stationen werden vollstaendig aufgelistet,
bei vielen kompakt als Teil x/y (nichts kuerzen/weglassen).
"""

def _chunks(names, max_chars=700, max_names=20):
    chunks, cur, cur_len = [], [], 0
    for name in names:
        add = len(name) + (2 if cur else 0)
        if cur and (len(cur) >= max_names or cur_len + add > max_chars):
            chunks.append(cur)
            cur, cur_len = [], 0
            add = len(name)
        cur.append(name)
        cur_len += add
    if cur:
        chunks.append(cur)
    return chunks


def coverage_note(ok, total, missing=None, noun="Stationen"):
    """None bei voller Abdeckung, sonst Hinweis + fehlende Namen."""
    if not total or ok >= total:
        return None
    names = list(dict.fromkeys(str(n) for n in (missing or []) if n))
    head = (f"\u26a0\ufe0f Hinweis: Aktuell nur {ok} von {total} {noun} "
            "abrufbar \u2013 Angaben k\u00f6nnen unvollst\u00e4ndig sein.")
    if not names:
        return head + f"\nNicht abrufbar: {total - ok} {noun} (Namen nicht in Quelle)."
    parts = _chunks(names)
    lines = [head]
    for i, part in enumerate(parts, 1):
        label = (f"Nicht abrufbar (Teil {i}/{len(parts)}): "
                 if len(parts) > 1 else "Nicht abrufbar: ")
        lines.append(label + ", ".join(part))
    return "\n".join(lines)

#!/usr/bin/env python3
"""Quelle @berlintraffic (VerkehrBerlinTwitterGateway, Klaus
28.12.2026 21:05 CET) fuer OePNV.VBB: BVG Bus/Tram/U-Bahn,
S-Bahn Berlin, VIZ Berlin, DB Regio BB, ODEG.
Oeffentliche Vorschau t.me/s/berlintraffic lesen (Bot ist kein
Mitglied; Klaus kann @Uffbasse_bot nur als Admin hinzufuegen
lassen, Kooperation @mirkosw angeboten). Dedup gegen VIZ
Bluesky/Textquellen ueber same_event in oepnv_post_run.py
(gleiche Region+Linie) plus eigener State.
Ausgabe wie andere Helper: regions{ÖPNV.Berlin:{candidates,suppressed}}
"""
import argparse, hashlib, html, json, os, re, sys, urllib.request
from datetime import datetime, timezone

HIDDEN = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse")
STATE = os.path.join(HIDDEN, "oepnv-berlintraffic-state.json")
URL = "https://t.me/s/berlintraffic"


def parse(html_text):
    out = []
    blocks = re.split(r'data-post="berlintraffic/(\d+)"', html_text)
    # blocks: [pre, id, body, id, body, ...]
    for i in range(1, len(blocks) - 1, 2):
        mid, body = blocks[i], blocks[i + 1]
        m = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
                      body, re.S)
        if not m:
            continue
        text = re.sub(r"<br\s*/?>", "\n", m.group(1))
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if text:
            out.append({"id": mid, "text": text})
    return out


def candidates(msgs, seen):
    cands, suppressed = [], []
    for msg in msgs:
        key = f"ÖPNV.Berlin|berlintraffic|{msg['id']}"
        line_m = re.search(r"\b([SUM]\d{1,3}|M\d{1,3}|RE\d{1,3}|RB\d{1,3})\b",
                           msg["text"])
        rec = {"key": key, "region": "ÖPNV.Berlin",
               "line": line_m.group(1) if line_m else None,
               "zeile": "🚇 " + msg["text"].replace("\n", " ")[:400]
                        + " (Quelle: @berlintraffic)",
               "cancelled": bool(re.search(
                   r"ausfall|fällt aus|eingestellt|unterbrochen|sperrung",
                   msg["text"], re.I)),
               "delay_min": 0, "kategorie_rang": 30}
        if key in seen:
            suppressed.append({**rec, "suppressed_reason": "bereits gepostet"})
        else:
            cands.append(rec)
    return cands, suppressed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    seen = {}
    try:
        seen = json.load(open(STATE)).get("seen", {})
    except Exception:
        pass
    errors = []
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        page = urllib.request.urlopen(req, timeout=30).read().decode(
            "utf-8", "replace")
        msgs = parse(page)
        if not msgs:
            errors.append("berlintraffic: Vorschau ohne Nachrichten "
                          "(Bot kein Mitglied, t.me/s leer)")
    except Exception as e:
        msgs, errors = [], [f"berlintraffic: {e}"]
    cands, suppressed = candidates(msgs, seen)
    print(json.dumps({"regions": {"ÖPNV.Berlin": {
        "candidates": cands, "suppressed": suppressed}},
        "errors": errors}, ensure_ascii=False))


if __name__ == "__main__":
    main()

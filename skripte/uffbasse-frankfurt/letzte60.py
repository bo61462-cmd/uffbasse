#!/usr/bin/env python3
"""Bonusoption /letzte60 (Klaus 27.12.2026 14:45 CET).

User sendet dem Bot "letzte 60 Minuten" (oder /letzte60) und bekommt
eine einmalige Zusammenfassung aller Meldungen der letzten 60 Minuten.
Quelle: neueste Sammelpost-Texte (run-*/texte.json) + published[].
Aufruf: letzte60.py [--minuten 60] -> Text auf stdout.
"""
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
TZ = ZoneInfo("Europe/Berlin")


def collect(minutes=60):
    now = datetime.now(TZ)
    cutoff = now - timedelta(minutes=minutes)
    lines, seen = [], set()
    # Neueste Sammelpost-Texte der letzten runs
    runs = sorted(BASE.glob("run-*/texte.json"),
                  key=lambda p: p.stat().st_mtime, reverse=True)[:3]
    for run in runs:
        if datetime.fromtimestamp(run.stat().st_mtime, TZ) < cutoff:
            continue
        try:
            texts = json.loads(run.read_text())
        except Exception:
            continue
        if isinstance(texts, dict):
            texts = list(texts.values())
        flat = []
        for item in texts:
            if isinstance(item, list):
                flat.extend(str(x) for x in item)
            else:
                flat.append(str(item))
        texts = flat
        for text in texts:
            for line in str(text).splitlines():
                line = line.strip()
                if not line or line.startswith(("🕙", "📲", "👮/📷", "🚧/⚠️")):
                    continue
                if line not in seen:
                    seen.add(line)
                    lines.append(line)
    # Einzelmeldungen aus published[]
    try:
        state = json.loads((BASE / "state.json").read_text())
        for entry in state.get("published") or []:
            ts = entry.get("published_at") or entry.get("time") or ""
            try:
                when = datetime.fromisoformat(ts)
            except Exception:
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=TZ)
            if when < cutoff:
                continue
            ort = entry.get("ort") or entry.get("text") or ""
            if ort and ort not in seen:
                seen.add(ort)
                lines.append(f"📍 {ort} ({when:%H:%M} Uhr)")
    except Exception:
        pass
    return lines[:40], now


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minuten", type=int, default=60)
    a = ap.parse_args()
    lines, now = collect(a.minuten)
    head = f"🕙 Letzte {a.minuten} Minuten bei Uffbasse (Stand {now:%H:%M} Uhr)"
    if not lines:
        print(head + "\nKeine neuen Meldungen in diesem Zeitraum. Fahrt vorsichtig! 🖤❄")
        return 0
    print(head + f" – {len(lines)} Meldungen\n" + "\n".join(lines)
          + "\n\n📩 Sichtung melden: DM an @Uffbasse_bot · 🛣️ /strecke für dein Abo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

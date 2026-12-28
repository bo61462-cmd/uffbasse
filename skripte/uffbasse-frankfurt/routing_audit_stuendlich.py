#!/usr/bin/env python3
"""Stuendlicher token-freier Routing-Audit-Lauf (Klaus, 28.12.2026 20:16 CET).

Ruft routing_audit.py fuer die letzten 2 Stunden auf (deckt die :05-/:35-
Collectives sicher ab), schreibt das Ergebnis nach
hidden_files/uffbasse/routing-audit-letzter-lauf.json und dedupliziert
harte Fehler gegen hidden_files/uffbasse/routing-audit-state.json:
jeder harte Fehler wird nur EINMAL als "neu" gemeldet, danach nie wieder
(State-Eintraege werden nach 7 Tagen verworfen). Warnungen (Heuristik)
werden nie gemeldet, nur gezaehlt.

Ausgabe: eine JSON-Zeile auf stdout:
  {"neu": [harte Fehler, noch nie gemeldet], "fehler_gesamt": n,
   "warnungen": n, "laeufe": n, "ziel_posts": n, "meldungszeilen": n,
   "zeitraum": "...", "ergebnisdatei": "..."}
Der Hook uffbasse-routing-audit-stuendlich weckt nur bei neu != []
einen Agenten, der die Fehler kompakt an Klaus (Main) meldet; sonst
bleibt der Lauf still und token-frei. Nichts wird gepostet/geloescht.

Keine Tokens/Chat-IDs im Code; internes Ziel ist in routing_audit.py
bereits als "intern" maskiert. --dry-run: State/Ergebnisdatei nicht
schreiben (Hook-Test), Dedup nur lesend pruefen.
"""
import argparse, hashlib, json, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")

HIER = Path(__file__).resolve().parent
BASIS = (Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-"
         "fahrdienst/hidden_files/uffbasse")
ERGEBNIS = BASIS / "routing-audit-letzter-lauf.json"
STATE = BASIS / "routing-audit-state.json"
STUNDEN = 2
STATE_MAX_ALTER_TAGE = 7


def fehler_hash(f: dict) -> str:
    roh = "|".join(str(f.get(k, "")) for k in
                   ("typ", "zeit", "ziel", "meldung"))
    return hashlib.sha256(roh.encode()).hexdigest()[:16]


def lade_state(pfad: Path) -> dict:
    try:
        s = json.loads(pfad.read_text())
        if isinstance(s, dict) and isinstance(s.get("gemeldet"), dict):
            return s
    except (OSError, ValueError):
        pass
    return {"gemeldet": {}}


def neue_fehler(fehler: list, state: dict, jetzt: datetime):
    """(neu, state) - neu = noch nie gemeldete harte Fehler."""
    grenze = jetzt - timedelta(days=STATE_MAX_ALTER_TAGE)
    gemeldet = {}
    for h, wann in state["gemeldet"].items():
        try:
            if datetime.fromisoformat(wann) >= grenze:
                gemeldet[h] = wann
        except (TypeError, ValueError):
            continue
    neu = []
    for f in fehler:
        h = fehler_hash(f)
        if h not in gemeldet:
            neu.append(f)
            gemeldet[h] = jetzt.isoformat(timespec="seconds")
    state["gemeldet"] = gemeldet
    return neu, state


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stunden", type=float, default=STUNDEN)
    args = ap.parse_args()
    # Run-Ordner tragen Berlin-Zeit, die VM laeuft UTC: --bis explizit
    # in Europe/Berlin uebergeben, sonst fehlt der juengste Lauf.
    jetzt = datetime.now(BERLIN).replace(tzinfo=None)

    tmp = BASIS / "routing-audit-roh.json"
    lauf = subprocess.run(
        [sys.executable, str(HIER / "routing_audit.py"),
         "--stunden", str(args.stunden),
         "--bis", jetzt.strftime("%Y-%m-%d %H:%M"),
         "--json", str(tmp)],
        capture_output=True, text=True, timeout=300)
    if lauf.returncode != 0:
        print(json.dumps({"neu": [{"typ": "audit-skript-fehler",
                                    "zeit": jetzt.isoformat(timespec="seconds"),
                                    "ziel": "-",
                                    "meldung": (lauf.stderr or lauf.stdout)[-300:]}],
                          "fehler_gesamt": -1, "warnungen": -1},
                         ensure_ascii=False))
        return 0
    ergebnis = json.loads(tmp.read_text())
    state = lade_state(STATE)
    neu, state = neue_fehler(ergebnis.get("fehler", []), state, jetzt)
    state["letzter_lauf"] = jetzt.isoformat(timespec="seconds")
    state["letzte_zahlen"] = {
        "laeufe": ergebnis.get("geprueft_laeufe"),
        "ziel_posts": ergebnis.get("geprueft_ziele_mit_text"),
        "meldungszeilen": ergebnis.get("geprueft_meldungszeilen"),
        "fehler": len(ergebnis.get("fehler", [])),
        "warnungen": len(ergebnis.get("warnungen", [])),
        "neu": len(neu)}
    if not args.dry_run:
        ERGEBNIS.write_text(json.dumps(ergebnis, ensure_ascii=False,
                                       indent=1))
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    print(json.dumps({
        "neu": neu,
        "fehler_gesamt": len(ergebnis.get("fehler", [])),
        "warnungen": len(ergebnis.get("warnungen", [])),
        "laeufe": ergebnis.get("geprueft_laeufe"),
        "ziel_posts": ergebnis.get("geprueft_ziele_mit_text"),
        "meldungszeilen": ergebnis.get("geprueft_meldungszeilen"),
        "zeitraum": ergebnis.get("zeitraum"),
        "ergebnisdatei": str(ERGEBNIS)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

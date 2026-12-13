#!/usr/bin/env python3
"""Stunden-Update Orientierung fuer das Uffbasse-Warnnetz.

Regel (Klaus, 13.12.2026 20:25-20:45 CET, nach dem Fehler 20:30 Uhr):
Das stuendliche Update um :55 geht in ALLE eigenen Gruppen/Kanaele,
aber NIEMALS generisch und NIEMALS mit fremden Regionen.

Orientierung, damit der Fehler nicht wieder passiert:
1. Soll-Liste = Community-/Gesamtpaket-Liste aller eigenen Ziele.
   Keine Gruppe / keinen Kanal verfehlen (Stand 13.12.2026:
   103 Stunden-Ziele + Hauptgruppe + Community Chat).
   Ausnahmen nur: Hauptquartier (reines Verzeichnis),
   OePNV-/Bahn-Ticker (eigener 5-Minuten-Takt), Plauder-Info (nur Promo),
   geheime Ukraine-Gruppe (nie Uffbasse-Update), fremde/Phase-out-Gruppen,
   verknuepfte Kanaele (zaehlen ueber Auto-Forward, keine Doppelposts).
   Neue eigene Chats ab Einrichtung automatisch aufnehmen.
   Dresden, Karlsruhe, Freiburg, Magdeburg, Rostock, Muenster und
   Chemnitz gehoeren ausdruecklich dazu (wurden am 13.12. vergessen).
2. Vor jedem :55-Update frisch Rock Antenne UND blitzer.de fuer
   alle Regionen pruefen, mit Beweis (Crawl-/Abrufzeit, Zahlen).
   Stundenquellen-Watermark nur bei erfolgreichem Read fortschreiben;
   Timeout = Faelligkeit bleibt, naechster Lauf holt nach, Luecke
   ehrlich nennen. blitzer.de wird oeffentlich nie genannt.
3. Meldungen streng regional je Ziel zuordnen:
   Stadt / Kreis / Region / Bundesland / Autobahn / Europa.
   Nur Meldungen aus dem eigenen Gebiet des jeweiligen Chats.
   Kein Europa-/Bundesweit-Buendel in Stadt-/Regionalchats kopieren.
4. Feste Korrekturen aus dem Fehler vom 13.12.2026 20:30 Uhr:
   - Mainz ist Rheinland-Pfalz, NICHT Hessen.
   - Elsass/Frankreich und Holland/Niederlande nur Blitzer.Europa
     (und geografisch passende Ziele), nie in Stadt-/Regionalchats.
   - Blitzer.Wien = nur Wien & Umland / Oesterreich, niemals
     Elsass, Holland oder sonstige Europa-/Transit-Meldungen.
5. "Keine neue Meldung letzte Stunde" nur nach frischem Check
   beider Quellen (Rock Antenne + blitzer.de) fuer dieses Gebiet.
   Sonst ehrlich die Luecke nennen statt Ruhe zu behaupten.
6. Dedup Stunde+Chat. Als Uebersicht kennzeichnen.
7. Fehler sofort loeschen, regional korrigieren und sich in den
   betroffenen Gruppen ehrlich entschuldigen (Schuld liegt bei
   Flöckchen, nicht bei den Usern).
8. Orte nie raten; Kennzeichen verpixeln; keine Secrets, keine
   State-/Seen-Dateien, keine geheimen Chat-IDs in diesem Skript.

Dieses Skript postet nichts. Es prueft nur Zuordnungen und gibt
die Regeln aus; Routing-/Posting-Entscheidung trifft der Monitor.
"""

from __future__ import annotations

import argparse
import json
import sys

# Ziele, die KEIN Stunden-Update bekommen (siehe Regel 1).
AUSNAHMEN = {
    "hauptquartier": "reines Verzeichnis, keine Sichtungen",
    "oepnv_ticker": "eigener 5-Minuten-Takt",
    "bahn_ticker": "eigener 5-Minuten-Takt",
    "plauder_info": "nur Promo",
    "ukraine_geheim": "nie Uffbasse-Update",
    "fremd_phaseout": "fremde/Phase-out-Gruppe",
    "verknuepfter_kanal": "zaehlt ueber Auto-Forward, kein Doppelpost",
}

# Am 13.12.2026 vergessene eigene Ziele - ausdruecklich Soll.
NICHT_VERFEHLEN = [
    "Dresden", "Karlsruhe", "Freiburg", "Magdeburg",
    "Rostock", "Münster", "Chemnitz",
]

# Feste Gebiets-Korrekturen: Ort -> erlaubte Bundesland-/Europa-Ziele.
# Verboten ist die jeweils andere Zuordnung (Fehler 13.12.2026 20:30).
FESTE_ZUORDNUNG = {
    "mainz": {"erlaubt": ["rheinland-pfalz", "mainz", "rhein-main"],
              "verboten": ["hessen"]},
    "elsass": {"erlaubt": ["europa"], "verboten": ["wien", "stadt", "region"]},
    "holland": {"erlaubt": ["europa"], "verboten": ["wien", "stadt", "region"]},
    "niederlande": {"erlaubt": ["europa"], "verboten": ["wien", "stadt", "region"]},
    "wien": {"erlaubt": ["wien", "oesterreich", "europa"],
             "verboten": ["elsass", "holland", "niederlande"]},
}


def pruefe_zuordnung(ort: str, ziel_gebiet: str) -> dict:
    """Prueft eine Ort->Ziel-Zuordnung gegen die festen Korrekturen."""
    o, z = ort.strip().lower(), ziel_gebiet.strip().lower()
    regel = FESTE_ZUORDNUNG.get(o)
    if regel is None:
        return {"ort": ort, "ziel": ziel_gebiet, "ok": None,
                "hinweis": "keine feste Regel - geografisch pruefen, nie raten"}
    if z in regel["verboten"]:
        return {"ort": ort, "ziel": ziel_gebiet, "ok": False,
                "hinweis": f"VERBOTEN: {ort} gehoert nicht nach {ziel_gebiet} "
                           f"(erlaubt: {', '.join(regel['erlaubt'])})"}
    if z in regel["erlaubt"]:
        return {"ort": ort, "ziel": ziel_gebiet, "ok": True, "hinweis": "ok"}
    return {"ort": ort, "ziel": ziel_gebiet, "ok": None,
            "hinweis": "nicht in erlaubter Liste - geografisch pruefen"}


def keine_meldung_erlaubt(rock_frisch: bool, blitzer_frisch: bool) -> dict:
    """'Keine Meldung' nur nach frischem Check beider Quellen."""
    ok = bool(rock_frisch and blitzer_frisch)
    return {"keine_meldung_erlaubt": ok,
            "hinweis": "beide Quellen frisch geprueft" if ok else
                       "Luecke ehrlich nennen, keine Ruhe behaupten"}


def soll_abgleich(soll: list[str], ist: list[str]) -> dict:
    """Community-/Gesamtpaket-Soll gegen tatsaechlich bediente Ziele."""
    fehlend = sorted(set(soll) - set(ist))
    extra = sorted(set(ist) - set(soll))
    return {"soll": len(soll), "ist": len(ist),
            "fehlend": fehlend, "extra": extra, "ok": not fehlend}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--regeln", action="store_true", help="Regeln ausgeben")
    p.add_argument("--pruefe", nargs=2, metavar=("ORT", "ZIEL"),
                   help="Zuordnung pruefen, z. B. --pruefe Mainz Hessen")
    p.add_argument("--keine-meldung", nargs=2, metavar=("ROCK", "BLITZER"),
                   help="frisch=1/0 fuer Rock Antenne und blitzer.de")
    args = p.parse_args()
    if args.pruefe:
        print(json.dumps(pruefe_zuordnung(*args.pruefe), ensure_ascii=False))
        return 0
    if args.keine_meldung:
        rock, blitzer = (v == "1" for v in args.keine_meldung)
        print(json.dumps(keine_meldung_erlaubt(rock, blitzer),
                         ensure_ascii=False))
        return 0
    # Standard: Regeln + Selbsttest der festen Korrekturen.
    tests = [pruefe_zuordnung("Mainz", "Hessen"),
             pruefe_zuordnung("Mainz", "Rheinland-Pfalz"),
             pruefe_zuordnung("Elsass", "Wien"),
             pruefe_zuordnung("Holland", "Europa"),
             pruefe_zuordnung("Wien", "Wien")]
    assert tests[0]["ok"] is False and tests[2]["ok"] is False
    assert tests[1]["ok"] is True and tests[3]["ok"] is True
    print(__doc__)
    print("Selbsttest feste Korrekturen:", json.dumps(tests, ensure_ascii=False))
    print("Nicht verfehlen:", ", ".join(NICHT_VERFEHLEN))
    return 0


if __name__ == "__main__":
    sys.exit(main())

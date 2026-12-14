#!/usr/bin/env python3
"""Zielgenauer Nachweis fuer jedes Uffbasse-Stunden-Update um :55.

Das Skript postet nichts. Es gleicht die Soll-Zielliste mit den tatsaechlich
gespeicherten Ziel-Ergebnissen eines Laufs ab und haengt einen Abschnitt an
das sichtbare Pruefprotokoll an. Eine Zeile je Ziel: Ziel, Region,
frisch gepruefte Quellen samt Status/Zeit, Ergebnis.

Pflicht-Eingaben je Lauf (JSON):
- --soll: Liste der Zielnamen der aktuellen vollstaendigen Zielliste
  (oder Objekte mit name/region).
- --ergebnisse: Liste mit name, ok, lines (Meldungszeilen), optional
  region, quellen (Text), fehler, dublette, regionsfehler.
- --quellen: Liste mit name, status, zeit, gebiet, luecke (bool).
Fehlende Ziele, Dubletten, Regionsfehler und Quellenausfaelle werden als
Luecken ausgewiesen. Eine Region gilt nur als leer, wenn lines == 0 und
keine faellige Quelle fuer sie ausgefallen ist; sonst steht in der Zeile
ausdruecklich "nicht als leer gewertet".
Keine Zugangsdaten, keine Chat-IDs, keine persoenlichen Daten im Protokoll.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REGION_SONDERFAELLE = {
    "UFFBASSE Hauptgruppe": "Rhein-Main (Hauptgruppe)",
    "Uffbasse.Community Chat": "Community (alle Regionen, Austausch)",
    "Autobahnblitzer Gruppe": "Autobahnen D/A/CH (Gruppe)",
    "Autobahnblitzer": "Autobahnen D/A/CH (Kanal)",
    "Blitzer.Europa – Transitachsen": "Europa-Transitachsen",
    "Blitzer030": "Berlin + innerhalb A10",
    "Blitzer Rhein-Neckar/Pfalz": "Rhein-Neckar/Pfalz",
    "Aschaffenburg.Spessart.Unterfranken": "Aschaffenburg/Spessart/Unterfranken",
}


def region_fuer(name: str, angegeben: str | None = None) -> str:
    if angegeben:
        return angegeben
    if name in REGION_SONDERFAELLE:
        return REGION_SONDERFAELLE[name]
    for praefix in ("Blitzer.", "Uffbasse."):
        if name.startswith(praefix):
            return name[len(praefix):]
    return name


def lade_json(pfad: str):
    return json.loads(Path(pfad).expanduser().read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lauf", required=True, help="z. B. 2026-12-14 09:55 CET")
    ap.add_argument("--soll", required=True)
    ap.add_argument("--ergebnisse", required=True)
    ap.add_argument("--quellen", required=True)
    ap.add_argument("--protokoll", required=True)
    ap.add_argument("--vorlauf", default="", help="Vergleich zum Vorlauf / offene Luecken")
    args = ap.parse_args()

    soll_roh = lade_json(args.soll)
    soll = []
    for eintrag in soll_roh:
        if isinstance(eintrag, dict):
            soll.append((eintrag["name"], eintrag.get("region")))
        else:
            soll.append((str(eintrag), None))
    ergebnisse = lade_json(args.ergebnisse)
    quellen = lade_json(args.quellen)

    namen = [e["name"] for e in ergebnisse]
    zaehler = Counter(namen)
    dubletten = sorted(n for n, c in zaehler.items() if c > 1)
    soll_namen = [n for n, _ in soll]
    fehlend = [n for n in soll_namen if n not in zaehler]
    extra = [n for n in zaehler if n not in soll_namen]
    per_name = {}
    for e in ergebnisse:
        per_name.setdefault(e["name"], e)

    quellen_luecken = [q for q in quellen if q.get("luecke")]
    quellen_text = "; ".join(
        f"{q['name']}: {q['status']} ({q.get('zeit', 'Zeit nicht gespeichert')})"
        for q in quellen
    )

    mit_meldung = leer = fehler = 0
    zeilen = []
    for name, region in soll:
        e = per_name.get(name)
        reg = region_fuer(name, (e or {}).get("region") or region)
        if e is None:
            fehler += 1
            zeilen.append((name, reg, "FEHLEND – kein Ergebnis gespeichert (Lücke)"))
            continue
        qtext = e.get("quellen") or quellen_text
        if not e.get("ok", False):
            fehler += 1
            erg = f"FEHLGESCHLAGEN – {e.get('fehler') or e.get('err') or 'Grund nicht gespeichert'} (Lücke)"
        elif int(e.get("lines", 0)) > 0:
            mit_meldung += 1
            erg = f"gepostet mit {int(e['lines'])} regionalen Meldungszeilen"
        else:
            leer += 1
            if quellen_luecken:
                erg = ("gepostet, keine regionale Meldung gefunden – wegen "
                       "Quellenausfall NICHT als leer gewertet (Lücke)")
            else:
                erg = "gepostet, leer nach frischem Check aller fälligen Quellen"
        if e.get("dublette"):
            erg += "; DUBLETTE markiert (Lücke)"
        if e.get("regionsfehler"):
            erg += f"; REGIONSFEHLER: {e['regionsfehler']} (Lücke)"
        zeilen.append((name, reg, erg, qtext))

    gesamt = len(soll)
    summe = mit_meldung + leer + fehler
    vollstaendig = (
        summe == gesamt and not fehlend and not dubletten and not extra
        and fehler == 0 and not quellen_luecken
    )

    out = []
    out.append(f"## Lauf {args.lauf}")
    out.append("")
    out.append(
        f"- Soll-Ziele: **{gesamt}** · gepostet mit Meldungen: **{mit_meldung}** · "
        f"gepostet ohne regionale Meldung: **{leer}** · fehlgeschlagen/fehlend: "
        f"**{fehler}** · Summe: **{summe}/{gesamt}**"
    )
    out.append(
        "- Vollständigkeit: "
        + ("**vollständig geprüft**" if vollstaendig else
           "**nicht vollständig – Lücken unten ausdrücklich benannt**")
    )
    if args.vorlauf:
        out.append(f"- Vorlauf/offene Lücken: {args.vorlauf}")
    out.append("")
    out.append("### Quellenbilanz")
    out.append("")
    for q in quellen:
        marke = " ⚠️ LÜCKE" if q.get("luecke") else ""
        out.append(
            f"- {q['name']}: {q['status']} · Zeit/Stand: "
            f"{q.get('zeit', 'nicht gespeichert')} · Gebiet: "
            f"{q.get('gebiet', 'nicht gespeichert')}{marke}"
        )
    out.append("")
    out.append("### Lücken")
    out.append("")
    luecken = []
    if fehlend:
        luecken.append("Fehlende Ziele: " + ", ".join(fehlend))
    if dubletten:
        luecken.append("Doppelte Ziel-Ergebnisse: " + ", ".join(dubletten))
    if extra:
        luecken.append("Ergebnisse ausserhalb der Soll-Liste: " + ", ".join(extra))
    for q in quellen_luecken:
        luecken.append(f"Quellenausfall {q['name']}: {q['status']} ({q.get('zeit', '')})")
    out.extend(f"- {x}" for x in (luecken or ["Keine Lücke in diesem Lauf."]))
    out.append("")
    out.append("### Ziel für Ziel")
    out.append("")
    out.append("| Ziel | Region | Frisch geprüfte Quellen (Status/Zeit) | Ergebnis |")
    out.append("|---|---|---|---|")
    for eintrag in zeilen:
        name, reg, erg = eintrag[0], eintrag[1], eintrag[2]
        qtext = eintrag[3] if len(eintrag) > 3 else quellen_text
        out.append(f"| {name} | {reg} | {qtext} | {erg} |")
    out.append("")

    protokoll = Path(args.protokoll).expanduser()
    protokoll.parent.mkdir(parents=True, exist_ok=True)
    if not protokoll.exists():
        protokoll.write_text(
            "# Stunden-Update Prüfprotokoll\n\n"
            "Zielgenauer Nachweis für jedes Stunden-Update um :55. "
            "Vollständigkeit wird nur nach Prüfung jedes Ziels der aktuellen "
            "vollständigen Zielliste gemeldet. Fehlende Ziele, Dubletten, "
            "Regionsfehler und Quellenausfälle stehen ausdrücklich als Lücke; "
            "keine Region wird als leer ausgewiesen, wenn fällige Quellen "
            "nicht frisch erfolgreich geprüft wurden.\n\n",
            encoding="utf-8",
        )
    with protokoll.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")

    print(json.dumps({
        "soll": gesamt, "mit_meldung": mit_meldung, "leer": leer,
        "fehler": fehler, "summe": summe, "fehlend": fehlend,
        "dubletten": dubletten, "extra": extra,
        "quellen_luecken": [q["name"] for q in quellen_luecken],
        "vollstaendig": vollstaendig,
    }, ensure_ascii=False))
    return 0 if summe == gesamt else 2


if __name__ == "__main__":
    sys.exit(main())

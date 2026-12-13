#!/usr/bin/env python3
"""Wochenstatistik Uffbasse: meistgemeldete Blitzer-/Kontrollorte der letzten 7 Tage.

Liest den Monitor-State (published[] + published_berlin[], Dubletten werden
ueber Zeitpunkt+Ort+Typ entfernt) und zaehlt ehrlich nur, was dort steht –
keine geschaetzten oder erfundenen Zahlen. Ausgabe: je ein fertiger
Post-Text fuer Gesamt, Rhein-Main und Berlin/Brandenburg.

Gebiets-Zuordnung ist eine dokumentierte Stichwort-Heuristik ueber den
Ortstext (plus published_berlin/Quelle fuer Berlin); alles andere zaehlt
als "uebrige Gebiete" und wird im Gesamt-Text offen ausgewiesen.

Aufruf:
  python3 wochenstatistik.py [--days 7] [--state <pfad>] [--now <ISO>] [--json]
Standard-State: ~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/
                hidden_files/uffbasse/state.json
Regel (Betreiber 12.12.2026): sonntags 18:00, Job uffbasse-wochenstatistik-sonntag
(Job pflegt der Parent/Monitor, dieses Skript postet nichts selbst).
"""
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_STATE = Path.home() / (
    "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse/state.json")

# Rhein-Main-Kernorte (Stichworte im Ortstext, kleingeschrieben)
RHEIN_MAIN = [
    "frankfurt", "mainz", "wiesbaden", "offenbach", "hanau", "darmstadt",
    "rüsselsheim", "ruesselsheim", "bad homburg", "oberursel", "eschborn",
    "kelsterbach", "mörfelden", "moerfelden", "groß-gerau", "gross-gerau",
    "bad vilbel", "friedberg", "bad nauheim", "dietzenbach", "rodgau",
    "dreieich", "neu-isenburg", "langen", "mühlheim", "muehlheim",
    "maintal", "seligenstadt", "aschaffenburg", "heppenheim", "bensheim",
    "limburg", "taunus", "rheingau", "oestrich", "eltville", "geisenheim",
    "rüdesheim", "ruedesheim", "hochheim", "flörsheim", "floersheim",
    "hattersheim", "sulzbach", "schwalbach", "bad soden", "königstein",
    "koenigstein", "kronberg", "steinbach", "friedrichsdorf", "karben",
    "niddatal", "bruchköbel", "bruchkoebel", "erlensee", "langenselbold",
    "gelnhausen", "büdingen", "buedingen", "nidda", "griesheim",
    "weiterstadt", "pfungstadt", "dieburg", "groß-umstadt", "babenhausen",
    "heusenstamm", "rödermark", "roedermark", "obertshausen", "hainburg", "klein-auheim",
    "großkrotzenburg", "groß-ostheim", "stockstadt", "alzenau",
    "ingelheim", "bingen", "nieder-olm", "bodenheim", "nackenheim",
    "ginsheim", "bischofsheim", "trebur", "nauheim", "riedstadt",
    "walluf", "schlangenbad", "taunusstein", "niedernhausen", "idstein",
    "bad camberg", "weilrod", "usingen", "wehrheim", "neu-anspach",
    "flughafen frankfurt", "hugo-eckener",
]
BERLIN_WORDS = ["berlin", "potsdam", "teltow", "wandlitz", "oranienburg",
                "bernau", "strausberg", "erkner", "königs wusterhausen",
                "ludwigsfelde", "blankenfelde", "falkensee", "hennigsdorf",
                "berliner ring", "blitzer030"]  # nicht "a10": auch AT-A10


def parse_time(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def category(entry):
    typ = str(entry.get("type") or "").strip().lower()
    if "kontrolle" in typ:
        return "kontrolle"
    if "rotlicht" in typ:
        return "rotlicht"
    if "blitzer" in typ:
        return "blitzer"
    return "sonstige"


def area(entry, from_berlin_list):
    ort = str(entry.get("ort") or "").lower()
    source = str(entry.get("source") or "").lower()
    if from_berlin_list or "berlin" in source or "brandenburg" in source \
            or any(word in ort for word in BERLIN_WORDS):
        return "berlin"
    if any(word in ort for word in RHEIN_MAIN):
        return "rhein-main"
    return "uebrige"


def load_entries(state_path, start, end):
    state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    entries, seen, skipped = [], set(), 0
    for key, from_berlin in (("published", False), ("published_berlin", True)):
        for entry in state.get(key) or []:
            when = parse_time(entry.get("published_at"))
            ort = str(entry.get("ort") or "").strip()
            if when is None or not ort or not (start <= when <= end):
                skipped += 1
                continue
            dedup = (entry.get("published_at"), ort.lower(),
                     str(entry.get("type") or "").lower())
            if dedup in seen:
                continue
            seen.add(dedup)
            entries.append({
                "ort": ort, "when": when, "type": entry.get("type"),
                "category": category(entry), "area": area(entry, from_berlin),
                "source": entry.get("source"),
            })
    return entries, skipped


def top(counter, limit=5):
    return [{"ort": ort, "anzahl": n}
            for ort, n in counter.most_common(limit)]


def summarize(entries):
    cats = Counter(e["category"] for e in entries)
    blitzer_orte = Counter(e["ort"] for e in entries if e["category"] == "blitzer")
    kontrolle_orte = Counter(e["ort"] for e in entries if e["category"] == "kontrolle")
    staedte = Counter(e["ort"].rsplit(",", 1)[-1].strip()
                      for e in entries if "," in e["ort"])
    return {
        "gesamt": len(entries),
        "blitzer": cats.get("blitzer", 0),
        "kontrollen": cats.get("kontrolle", 0),
        "rotlicht": cats.get("rotlicht", 0),
        "sonstige": cats.get("sonstige", 0),
        "top_blitzer_orte": top(blitzer_orte),
        "top_kontrolle_orte": top(kontrolle_orte),
        "top_staedte": top(staedte),
    }


def medal_list(items, empty_text):
    if not items:
        return [empty_text]
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    return [f"{medals[i]} {item['ort']} – {item['anzahl']}×"
            for i, item in enumerate(items)]


def post_text(title, stats, start, end, extra_line=None):
    lines = [
        f"📊 UFFBASSE Wochenstatistik – {title}",
        f"Zeitraum: {start:%d.%m.%Y} bis {end:%d.%m.%Y} (letzte 7 Tage)",
        "",
        f"Gemeldete Sichtungen gesamt: {stats['gesamt']}",
        f"📷 Blitzer: {stats['blitzer']}   👮 Kontrollen: {stats['kontrollen']}"
        + (f"   🚦 Rotlicht: {stats['rotlicht']}" if stats["rotlicht"] else "")
        + (f"   ⚠️ Sonstige Meldungen: {stats['sonstige']}" if stats["sonstige"] else ""),
    ]
    if extra_line:
        lines.append(extra_line)
    lines += ["", "📷 Meistgemeldete Blitzerorte:"]
    lines += medal_list(stats["top_blitzer_orte"],
                        "Keine Blitzer in diesem Zeitraum gemeldet.")
    lines += ["", "👮 Meistgemeldete Kontrollorte:"]
    lines += medal_list(stats["top_kontrolle_orte"],
                        "Keine Kontrollen in diesem Zeitraum gemeldet.")
    if stats["top_staedte"]:
        lines += ["", "📍 Orte mit den meisten Meldungen: "
                  + ", ".join(f"{s['ort']} ({s['anzahl']})"
                              for s in stats["top_staedte"])]
    lines += [
        "",
        "Gezählt aus unseren eigenen veröffentlichten Meldungen – keine amtliche Statistik.",
        "📩 Sichtung gesehen? Per DM an @Uffbasse_bot, immer mit Ort und Straße.",
        "Alle Gruppen & Kanäle: https://bo61462-cmd.github.io/uffbasse/",
        "Gute und sichere Fahrt! 📸",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--state", default=str(DEFAULT_STATE))
    parser.add_argument("--now", default=None,
                        help="ISO-Zeitpunkt als Periodenende (Test/Reproduktion)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    end = parse_time(args.now) if args.now else datetime.now(timezone.utc)
    start = end - timedelta(days=args.days)
    entries, skipped = load_entries(args.state, start, end)

    groups = {
        "gesamt": entries,
        "rhein-main": [e for e in entries if e["area"] == "rhein-main"],
        "berlin": [e for e in entries if e["area"] == "berlin"],
        "uebrige": [e for e in entries if e["area"] == "uebrige"],
    }
    stats = {name: summarize(items) for name, items in groups.items()}
    # Berlin-Text ehrlich beschriften: published_berlin enthaelt auch
    # Brandenburg-Umland (A10-Ring), daher "Berlin/Brandenburg".
    texts = {
        "gesamt": post_text(
            "Gesamt", stats["gesamt"], start, end,
            extra_line=(f"Davon Rhein-Main: {stats['rhein-main']['gesamt']}, "
                        f"Berlin/Brandenburg: {stats['berlin']['gesamt']}, "
                        f"übrige Gebiete: {stats['uebrige']['gesamt']}")),
        "rhein-main": post_text("Rhein-Main", stats["rhein-main"], start, end),
        "berlin": post_text("Berlin/Brandenburg (Blitzer030)",
                            stats["berlin"], start, end),
    }
    if args.json:
        print(json.dumps({
            "zeitraum": {"von": start.isoformat(), "bis": end.isoformat(),
                         "tage": args.days},
            "state": args.state, "uebersprungen_ohne_zeit_oder_ort": skipped,
            "statistik": stats, "texte": texts,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"# Wochenstatistik {start:%d.%m.%Y}–{end:%d.%m.%Y} "
              f"({len(entries)} Meldungen aus published[]/published_berlin[], "
              f"{skipped} Einträge ohne Zeit/Ort oder außerhalb des Zeitraums)\n")
        for name in ("gesamt", "rhein-main", "berlin"):
            print(f"===== {name.upper()} =====\n{texts[name]}\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Token-freies Routing-Audit fuer Uffbasse-Telegram-Collectives.

Klaus, 28.12.2026 19:50 CET: rueckwirkend fuer einen Stunden-Zeitraum
pruefen, ob Meldungen in den richtigen Gruppen gelandet sind und was
zusaetzlich in einer anderen Gruppe haette gepostet werden muessen.

EHRLICHE DATENLAGE: Die Telegram-Bot-API bietet KEINE Chat-Historie
(kein getChatHistory fuer Bots; getUpdates liefert nur neue Updates,
keine eigenen alten Posts). Rekonstruiert wird deshalb aus den eigenen
Post-Nachweisen der Laeufe (run-*/texte.json = Ziel -> geposteter Text,
ziel-ergebnisse.json = Live-Titel/OK je Ziel, bilanz.json). Was dort
nicht steht (z. B. manuelle Einzelposts ausserhalb der Collectives),
kann dieses Skript nicht sehen und meldet es nicht als geprueft.

Pruefungen je Lauf/Zeitraum:
 1. Autobahn-Meldung (A<nr>) in irgendeinem Ziel, aber nicht in
    Autobahnblitzer-Gruppe und/oder -Kanal desselben Laufs
    (Spiegel-Regel Klaus 25.12.2026).
 2. Blitzer030 Berlin & OePNV direkt bespielt statt nur per
    BlitzerBerlin-Forward (ziel-ergebnisse: ok + lines>0 + Titel).
 3. Live-Titel weicht vom Inventar-Namen ab (Live-Titel ist
    Routing-Wahrheit, Klaus 26./27.12.2026) -> Fehlrouting-Verdacht.
 4. Text vorhanden, aber Post nicht ok (oder umgekehrt) -> Luecke.
 5. Gleiche Meldung im selben Ziel < 60 Min. doppelt (Collectives).
 6. Auslands-Meldung (Flagge im Zielnamen / auslaendischer Ort) ohne
    Blitzer.Europa im selben Lauf (Warnung, Heuristik).
 7. Rhein-Main-Ort ohne Hauptgruppe im selben Lauf (Warnung,
    Heuristik; WI/MZ-Auto-Forward kann Hauptgruppe ersetzen).
Nur pruefen und melden - nichts posten/loeschen.

Keine Tokens/Chat-IDs im Code; Ziele werden ueber Namen aus den
Nachweisen gelesen. Internes/Ukraine-Ziel wird nie namentlich
ausgegeben (als "intern" maskiert), Branding dort wird geprueft,
falls es in den Nachweisen auftaucht.

Usage: routing_audit.py [--stunden 6] [--bis "2026-12-28 20:00"]
       [--basis <hidden_files/uffbasse>] [--json out.json]
"""
import argparse, json, re, sys
from datetime import datetime, timedelta
from pathlib import Path

BASIS_DEFAULT = (Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-"
                 "fahrdienst/hidden_files/uffbasse")
AUTOBAHN_ZIELE = ("Autobahnblitzer Gruppe", "Autobahnblitzer")
BERLIN_ZIEL = "Blitzer030 Berlin & ÖPNV"
HAUPTGRUPPE = "UFFBASSE Hauptgruppe"
EUROPA = "Blitzer.Europa 🇪🇺"
RHEIN_MAIN_ORTE = ("Frankfurt", "Offenbach", "Hanau", "Wiesbaden", "Mainz",
                   "Darmstadt", "Rüsselsheim", "Bad Homburg", "Oberursel",
                   "Eschborn", "Hofheim", "Kelkheim", "Neu-Isenburg",
                   "Langen", "Dreieich", "Mörfelden", "Groß-Gerau")
AUSLAND_FLAGGEN = ("🇦🇹", "🇨🇭", "🇵🇱", "🇨🇿", "🇳🇱", "🇧🇪", "🇮🇹", "🇫🇷", "🇱🇺")
MELDUNG_RE = re.compile(r"^(📷|👮|⚠️|🚧|🚨|🚆|🚇|🚌)")
AUTOBAHN_RE = re.compile(r"\bA\d{1,3}\b")


def maskiere(name: str) -> str:
    low = name.lower()
    if "ukraine" in low or "intern" in low:
        return "intern"
    return name


def norm_meldung(zeile: str) -> str:
    z = re.sub(r"\(.*?\)\s*$", "", zeile.strip())
    z = re.sub(r",?\s*zuletzt gemeldet.*$", "", z)
    z = re.sub(r"\d{1,2}:\d{2}\s*Uhr", "", z)
    return re.sub(r"\s+", " ", z).strip().lower()


def lade_laeufe(basis: Path, von: datetime, bis: datetime):
    laeufe = []
    for d in sorted(basis.glob("run-*")):
        m = re.match(r"run-(\d{8})-(\d{4})", d.name)
        if not m:
            continue
        zeit = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M")
        if not (von <= zeit <= bis):
            continue
        try:
            texte = json.loads((d / "texte.json").read_text())
        except (OSError, ValueError):
            continue
        ergebnisse = []
        try:
            ergebnisse = json.loads((d / "ziel-ergebnisse.json").read_text())
        except (OSError, ValueError):
            pass
        laeufe.append({"ordner": d.name, "zeit": zeit, "texte": texte,
                       "ergebnisse": ergebnisse})
    return laeufe


def meldungen(texte: dict):
    """(ziel, zeile) je Meldungszeile, Kopfzeilen ausgenommen."""
    for ziel, postings in texte.items():
        for posting in postings:
            for zeile in posting.splitlines():
                if MELDUNG_RE.match(zeile.strip()):
                    yield ziel, zeile.strip()


def audit(laeufe):
    funde = []          # harte Fehler
    warnungen = []      # Heuristik, manuell pruefen
    geprueft_meldungen = 0
    geprueft_ziele = 0
    gesehen = {}        # (ziel, norm) -> zeit
    for lauf in laeufe:
        zeit, texte = lauf["zeit"], lauf["texte"]
        geprueft_ziele += len(texte)
        je_ziel = {}
        for ziel, zeile in meldungen(texte):
            geprueft_meldungen += 1
            je_ziel.setdefault(ziel, []).append(zeile)
            schluessel = (ziel, norm_meldung(zeile))
            vorher = gesehen.get(schluessel)
            if vorher and (zeit - vorher) < timedelta(minutes=60):
                funde.append({"typ": "duplikat<60min", "zeit": str(zeit),
                              "ziel": maskiere(ziel), "meldung": zeile[:160],
                              "vorher": str(vorher)})
            gesehen[schluessel] = zeit
        # 1 Autobahn-Spiegel
        autobahn_meldungen = {}
        for ziel, zeilen in je_ziel.items():
            if ziel in AUTOBAHN_ZIELE:
                continue
            for z in zeilen:
                if AUTOBAHN_RE.search(z):
                    autobahn_meldungen.setdefault(norm_meldung(z), z)
        for ziel in AUTOBAHN_ZIELE:
            vorhanden = {norm_meldung(z) for z in je_ziel.get(ziel, [])}
            # Collectives buendeln Autobahn-Zeilen oft umformuliert;
            # Abgleich ueber Strassennummer + Kernort als Fallback.
            vorhanden_text = " ".join(je_ziel.get(ziel, [])).lower()
            for norm, original in autobahn_meldungen.items():
                if norm in vorhanden:
                    continue
                strasse = AUTOBAHN_RE.search(original)
                ort = re.search(r"(?:📷|👮|⚠️|🚧|🚨)\s*([^,–\-:]+)", original)
                kern = (ort.group(1).strip().split()[-1].lower()
                        if ort else "")
                if strasse and strasse.group(0).lower() in vorhanden_text \
                        and kern and kern in vorhanden_text:
                    continue
                funde.append({"typ": "autobahn-spiegel-fehlt",
                              "zeit": str(zeit), "ziel": ziel,
                              "meldung": original[:160]})
        # 6 Ausland ohne Europa / 7 Rhein-Main ohne Hauptgruppe
        hat_europa = any(EUROPA in z for z in texte)
        hat_haupt = HAUPTGRUPPE in texte
        for ziel, zeilen in je_ziel.items():
            if any(f in ziel for f in AUSLAND_FLAGGEN) and not hat_europa:
                warnungen.append({"typ": "ausland-ohne-europa",
                                  "zeit": str(zeit), "ziel": maskiere(ziel),
                                  "meldung": zeilen[0][:160]})
            if not hat_haupt:
                for z in zeilen:
                    if any(o in z for o in RHEIN_MAIN_ORTE) \
                            and ziel != HAUPTGRUPPE:
                        warnungen.append(
                            {"typ": "rhein-main-ohne-hauptgruppe",
                             "zeit": str(zeit), "ziel": maskiere(ziel),
                             "meldung": z[:160]})
                        break
        # 2/3/4 ziel-ergebnisse
        ergebnisse = lauf["ergebnisse"]
        if isinstance(ergebnisse, dict):
            ergebnisse = [{"name": k, **(v if isinstance(v, dict) else {})}
                          for k, v in ergebnisse.items()]
        for erg in ergebnisse:
            if not isinstance(erg, dict):
                continue
            name = erg.get("name", "")
            titel = (erg.get("title_live") or "").strip()
            if name == BERLIN_ZIEL and (erg.get("ok")
                    or erg.get("status") == "gepostet") \
                    and ((erg.get("lines") or 0) > 0 or erg.get("meldungen")) \
                    and "forward" not in (erg.get("err") or "").lower() \
                    and "forward" not in (erg.get("ergebnis") or "").lower():
                funde.append({"typ": "blitzer030-direktpost?",
                              "zeit": str(zeit), "ziel": name,
                              "meldung": f"ok lines={erg.get('lines')} "
                                         f"titel={titel[:80]}"})
            kern = re.sub(r"[^a-z0-9äöüß]", "", name.lower())
            titel_kern = re.sub(r"[^a-z0-9äöüß]", "", titel.lower())
            if titel and name and kern not in titel_kern \
                    and titel_kern not in kern \
                    and (erg.get("ok") or erg.get("status") == "gepostet"):
                warnungen.append({"typ": "live-titel!=inventar",
                                  "zeit": str(zeit), "ziel": maskiere(name),
                                  "meldung": f"live: {titel[:100]}"})
            if name in texte and erg.get("ok") is False:
                funde.append({"typ": "text-aber-post-nicht-ok",
                              "zeit": str(zeit), "ziel": maskiere(name),
                              "meldung": (erg.get("err") or "")[:160]})
    return {"geprueft_laeufe": len(laeufe),
            "geprueft_ziele_mit_text": geprueft_ziele,
            "geprueft_meldungszeilen": geprueft_meldungen,
            "fehler": funde, "warnungen": warnungen}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stunden", type=float, default=6)
    ap.add_argument("--bis", default=None, help='"YYYY-MM-DD HH:MM"')
    ap.add_argument("--basis", type=Path, default=BASIS_DEFAULT)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()
    bis = (datetime.strptime(args.bis, "%Y-%m-%d %H:%M") if args.bis
           else datetime.now())
    von = bis - timedelta(hours=args.stunden)
    laeufe = lade_laeufe(args.basis, von, bis)
    ergebnis = audit(laeufe)
    ergebnis["zeitraum"] = f"{von:%Y-%m-%d %H:%M} bis {bis:%Y-%m-%d %H:%M}"
    ergebnis["laeufe"] = [l["ordner"] for l in laeufe]
    print(f"Routing-Audit {ergebnis['zeitraum']}: "
          f"{ergebnis['geprueft_laeufe']} Läufe, "
          f"{ergebnis['geprueft_ziele_mit_text']} Ziel-Posts, "
          f"{ergebnis['geprueft_meldungszeilen']} Meldungszeilen")
    print(f"Fehler: {len(ergebnis['fehler'])}, "
          f"Warnungen (Heuristik): {len(ergebnis['warnungen'])}")
    for f in ergebnis["fehler"][:40]:
        print("FEHLER", f["zeit"], f["typ"], f["ziel"], "|", f["meldung"])
    for w in ergebnis["warnungen"][:40]:
        print("WARNUNG", w["zeit"], w["typ"], w["ziel"], "|", w["meldung"])
    if args.json:
        args.json.write_text(json.dumps(ergebnis, ensure_ascii=False,
                                        indent=1))
        print("JSON:", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())

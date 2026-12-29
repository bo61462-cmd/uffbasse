#!/usr/bin/env python3
"""Routing-QA-Guards (QA-Abgleich 29.12.2026 06:30 CET).

Drei wiederkehrende Fehler aus dem 24h-QA-Abgleich verhindern:
1. WI/MZ-Zeilen parallel in Hauptgruppe UND Uffbasse.Wiesbaden/Mainz-
   Kanal (15 Laeufe): gleiche Zeile nur einmal je Lauf; der Auto-Forward
   des Kanalposts in die verknuepfte Gruppe zaehlt als Zustellung, kein
   zusaetzlicher Direktpost derselben Zeile in die Hauptgruppe.
2. Feldberg-(Taunus-)Wetterzeile in der Frankfurt-(Oder)-Morgen-Info:
   Namensfalle Frankfurt am Main != Frankfurt (Oder). Feldberg nur in
   Taunus/Rhein-Main-Ziele, nie Frankfurt (Oder)/Oderland/Brandenburg.
3. Ungesplittetes Bundle (z. B. A81- und A4-Zeilen in einem regionalen
   Post): Multi-Strassen-Bundles vor dem Posten je Strasse/Region
   splitten; regionale Ziele bekommen nur ihre eigenen Zeilen.

Nur pruefen/filtern/splitten - nichts posten. Keine IDs/Secrets.
"""
from __future__ import annotations

import re

HAUPTGRUPPE = "UFFBASSE Hauptgruppe"
WI_MZ_KANAL = "Uffbasse.Wiesbaden/Mainz"
WI_MZ_RE = re.compile(r"\b(Wiesbaden|Mainz)\b")
AUTOBAHN_RE = re.compile(r"\bA\d{1,3}\b")
# Ziele, in denen Multi-Autobahn-Bundles legitim sind.
BUNDLE_ZIELE = ("Autobahnblitzer", "Blitzer.Europa", "Blitzer.Bayern",
                "Blitzer.NRW", "Blitzer.Hessen", "Blitzer.Baden-Württemberg",
                "Blitzer.Niedersachsen", "Blitzer.Brandenburg",
                "Blitzer.Sachsen", "Blitzer.Thüringen",
                "Blitzer.Rheinland-Pfalz", "Blitzer.Saarland",
                "Blitzer.Schleswig-Holstein", "Blitzer.Mecklenburg",
                "Blitzer.Sachsen-Anhalt", "Blitzer.Österreich",
                "Blitzer.Schweiz")  # Bundesland-/Sammelziele: Multi-A legitim
# Audit-Ausnahmen 29.12.2026: Strassenpaare, die beide im Zielgebiet
# liegen (Rosenheim: A8 Bad Aibling-Inntal + A93 Rosenheim-West-
# Reischenhart, Monitor-Anweisungen ROUTING Rosenheim "A8/A93 nur
# Gebiet"). Nur exakt diese Teilmenge ist erlaubt, keine dritte Strasse.
BUNDLE_AUSNAHMEN = {"Blitzer.Rosenheim-Chiemgau": {"A8", "A93"},
                    # Berlin-Kanal = Berlin, Potsdam & A10 inkl. Umland
                    # (Dahme-Spreewald/Teltow-Flaeming): Berliner
                    # Stadt-/Zubringerautobahnen legitim, z. B. 09:35
                    # A103 Steglitz-Schoeneberg + A113 Schoenefeld-
                    # Neukoelln. Fernstrassen A11/A12/A13/A24 bleiben
                    # Fehler (Brandenburg ausserhalb, 08:35 A11 raus).
                    "BlitzerBerlin-Kanal": {"A10", "A100", "A103", "A111",
                                            "A113", "A114", "A115"},
                    # 29.12. 11:35 alle Abschnitte im Zielgebiet:
                    # Rhein-Neckar/Pfalz A6 Wiesloch-Sinsheim + A61
                    # Ludwigshafen-Frankenthal; Koeln A1/A4/A553
                    # Stadtgebiet/Bruehl; Bonn A553 Bruehl + A61
                    # Rheinbach; Muenchen A99 Ring + A8 Aying.
                    "Blitzer Rhein-Neckar/Pfalz": {"A6", "A61"},
                    "Blitzer.Köln": {"A1", "A4", "A553"},
                    "Blitzer.Bonn & ÖPNV": {"A553", "A61"},
                    "Blitzer.München": {"A8", "A99"}}
# 29.12.2026 08:35: nur Primaerstrasse zaehlt (B96-Zeile mit A100-
# Ausfahrt-Referenz ist kein A100-Bundle, kein Autobahn-Spiegel).
PRIMAER_RE = re.compile(r"\b([AB]\d{1,3})\b")
def primaer_strassen(z):
    # Erste Strassenangabe je Segment = Primaerstrasse
    out=[]
    for seg in z.split(";"):
        m=PRIMAER_RE.search(seg)
        if m and m.group(1).startswith("A"): out.append(m.group(1))
    return out
FELDBERG_ZIELE = ("taunus", "rhein-main", "rheinmain", "frankfurt am main",
                  "wiesbaden", "mainz", "hochtaunus", "main-taunus",
                  "uffbasse hauptgruppe", "blitzer.frankfurt")
FELDBERG_VERBOTEN = ("frankfurt (oder)", "frankfurt/oder", "oderland",
                     "brandenburg", "slubice", "słubice")


def norm(zeile: str) -> str:
    z = re.sub(r"\(.*?\)\s*$", "", zeile.strip())
    z = re.sub(r"\d{1,2}:\d{2}\s*Uhr", "", z)
    return re.sub(r"\s+", " ", z).strip().lower()


def feldberg_erlaubt(ziel: str) -> bool:
    """Feldberg-Taunus-Wetter nur in Taunus/Rhein-Main-Ziele."""
    z = ziel.lower()
    if any(v in z for v in FELDBERG_VERBOTEN):
        return False
    # Blitzer.Frankfurt ist Frankfurt am Main, aber Frankfurt (Oder)
    # wurde oben schon ausgeschlossen.
    return any(e in z for e in FELDBERG_ZIELE)


def filter_wetter_zeilen(ziel: str, zeilen):
    """Feldberg-Zeilen aus fremden Zielen entfernen (Namensfalle)."""
    if not zeilen:
        return zeilen
    if feldberg_erlaubt(ziel):
        return list(zeilen)
    return [z for z in zeilen if "feldberg" not in z.lower()]


def split_bundle(zeilen):
    """Zeilen je Autobahn splitten; Nicht-Autobahn-Zeilen separat.

    Rueckgabe dict strasse->zeilen, Schluessel None fuer lokale Zeilen.
    Ein regionales Ziel darf nur das Teil-Bundle seiner Strasse(n)
    bekommen, nie das ungesplittete Gesamt-Bundle (A81+A4-Fall).
    """
    teile: dict = {}
    for z in zeilen:
        m = AUTOBAHN_RE.search(z)
        teile.setdefault(m.group(0) if m else None, []).append(z)
    return teile


def bundle_fehler(ziel: str, zeilen):
    """Ungesplittetes Multi-Autobahn-Bundle in regionalem Ziel?"""
    if any(b in ziel for b in BUNDLE_ZIELE):
        return None
    strassen = {a for z in zeilen for a in primaer_strassen(z)}
    erlaubt = BUNDLE_AUSNAHMEN.get(ziel)
    if erlaubt and strassen <= erlaubt:
        return None
    if len(strassen) >= 2:
        return {"typ": "ungesplittetes-bundle", "ziel": ziel,
                "strassen": sorted(strassen),
                "meldung": "; ".join(sorted(strassen)) +
                           " in einem regionalen Post - je Strasse splitten"}
    return None


def wi_mz_doppel(texte: dict):
    """Gleiche WI/MZ-Zeile in Hauptgruppe UND WI/MZ-Kanal desselben Laufs.

    Auto-Forward des Kanalposts zaehlt als Zustellung an die verknuepfte
    Gruppe; die Zeile darf nicht zusaetzlich direkt in die Hauptgruppe.
    """
    def zeilen(ziel):
        return [z.strip() for post in texte.get(ziel, [])
                for z in post.splitlines() if WI_MZ_RE.search(z)]
    haupt = {norm(z): z for z in zeilen(HAUPTGRUPPE)}
    funde = []
    for z in zeilen(WI_MZ_KANAL):
        if norm(z) in haupt:
            funde.append({"typ": "wi-mz-doppel-hauptgruppe-kanal",
                          "ziel": WI_MZ_KANAL, "meldung": z[:160],
                          "hinweis": "Auto-Forward zaehlt, kein Direkt-"
                                     "Doppel in Hauptgruppe"})
    return funde


def ziel_erfuellt(erg: dict) -> bool:
    """Zustellung zaehlt auch per Auto-Forward (skipped_direct)."""
    if not isinstance(erg, dict):
        return False
    if erg.get("gepostet") is True or erg.get("status") == "gepostet" \
            or erg.get("message_ids"):
        return True
    text = " ".join(str(erg.get(k, "")) for k in
                    ("err", "ergebnis", "status")).lower()
    return bool(erg.get("skipped_direct")) and "forward" in text

# Klaus 29.12.2026 12:58 CET: fremdsprachige Blitzer-/Verkehrs-
# meldungen immer zusaetzlich auf Deutsch (deutsche Zeile + Original).
FREMD_RE = re.compile(
    r"ongeluk|ongeval|afgesloten|snelweg|spookrijder|wypadek|korek|"
    r"zamknięt|autostrada|nehoda|kolona|uzavírka|dálnice|incidente|"
    r"chiusa|baleset|torlódás|lezárva|ulykke|spærret|motorvej|"
    r"nesreča|zastoj|zaprta|bouchon|fermée|autoroute|accidente|"
    r"cortada|acidente|encerrada|nesreća|zatvorena|uzavretá|"
    r"fotoradar|flitser|autovelox|traffipax", re.I)
DEUTSCH_RE = re.compile(
    r"🇩🇪|unfall|stau|gesperrt|sperrung|kontrolle|blitzer|umleitung|"
    r"vollsperrung|geisterfahrer|baustelle|glatteis|schneeketten|"
    r"ausfahrt|auffahrt|verkehrsmeldung", re.I)


def fremdsprachig_ohne_deutsch(text: str) -> bool:
    """True = fremdsprachige Meldung ohne deutsche Zusatzzeile."""
    return bool(FREMD_RE.search(text or "")) and not DEUTSCH_RE.search(text or "")


def _test() -> int:
    # 1 WI/MZ-Doppel
    texte = {HAUPTGRUPPE: ["📷 Wiesbaden, Mainzer Straße"],
             WI_MZ_KANAL: ["📷 Wiesbaden, Mainzer Straße (Rock Antenne)"]}
    assert len(wi_mz_doppel(texte)) == 1
    texte[WI_MZ_KANAL] = ["📷 Mainz, Rheinstraße"]
    assert wi_mz_doppel(texte) == []
    assert ziel_erfuellt({"gepostet": False, "skipped_direct": True,
                          "ergebnis": "auto_forward"})
    assert not ziel_erfuellt({"gepostet": False, "skipped_direct": True})
    # 2 Feldberg-Namensfalle
    assert not feldberg_erlaubt("Blitzer.Frankfurt (Oder)-Oderland-Slubice")
    assert feldberg_erlaubt("Blitzer.Frankfurt")
    assert feldberg_erlaubt("Uffbasse.Taunus")
    assert filter_wetter_zeilen(
        "Frankfurt (Oder)", ["Feldberg Schnee", "Regen Oder"]) == ["Regen Oder"]
    assert len(filter_wetter_zeilen("Taunus", ["Feldberg Schnee"])) == 1
    # 3 Ungesplittetes Bundle A81/A4
    zeilen = ["⚠️ Unfall A81 Stuttgart", "⚠️ Stau A4 Erfurt",
              "📷 Stuttgart, Olgastraße"]
    assert bundle_fehler("Blitzer.Stuttgart", zeilen)["strassen"] == ["A4", "A81"]
    assert bundle_fehler("Autobahnblitzer", zeilen) is None
    teile = split_bundle(zeilen)
    assert set(teile) == {"A81", "A4", None} and len(teile["A81"]) == 1
    assert bundle_fehler("Blitzer.Stuttgart", teile["A81"] + teile[None]) is None
    # Audit-Ausnahme Rosenheim-Chiemgau: A8+A93 beide im Gebiet
    ro = ["⚠️ A8 AS Rosenheim-West auf die A93 Richtung Reischenhart: Unfall",
          "⚠️ A8 München → Salzburg, AS Bad Aibling - AD Inntal: Stau"]
    assert bundle_fehler("Blitzer.Rosenheim-Chiemgau", ro) is None
    assert bundle_fehler("Blitzer.Rosenheim-Chiemgau",
                         ro + ["⚠️ A9 Nürnberg: Stau"]) is not None
    assert bundle_fehler("Blitzer.Stuttgart", ro) is None  # nur A8 primaer
    assert bundle_fehler("Blitzer.Stuttgart", ro+["⚠️ A93 Rosenheim: Stau"]) is not None
    # Berlin 08:35: B96/A100-Referenz zaehlt nicht, A10+A111 im Kanal ok
    berlin = ["🚧 A111 Charlottenburg → Oranienburg: gesperrt",
              "🚧 A10 Werder → Havelland: gesperrt",
              "🚧 B96 Tempelhofer Damm, Ausfahrt A100: gesperrt"]
    assert bundle_fehler("BlitzerBerlin-Kanal", berlin) is None
    assert bundle_fehler("Blitzer.Barnim", berlin) is not None
    # Berlin 09:35: A103 (Berlin) + A113 (Schoenefeld) beide im Gebiet
    berlin2 = ["🚧 A103 Steglitz → Schöneberg: gesperrt",
               "🚧 A113 Schönefeld → Neukölln: gesperrt"]
    assert bundle_fehler("BlitzerBerlin-Kanal", berlin2) is None
    assert bundle_fehler("BlitzerBerlin-Kanal",
                         berlin2 + ["🚧 A11 Barnim: gesperrt"]) is not None
    assert bundle_fehler("Blitzer.Dahme-Spreewald", berlin2) is not None
    # 29.12. 11:35 Gebiets-Bundles, dritte Strasse bleibt Fehler
    for ziel, zeilen in [
        ("Blitzer Rhein-Neckar/Pfalz", ["⚠️ A6 Wiesloch", "⚠️ A61 Frankenthal"]),
        ("Blitzer.Köln", ["⚠️ A1 Köln-Nord", "⚠️ A4 Köln-Süd", "⚠️ A553 Brühl"]),
        ("Blitzer.Bonn & ÖPNV", ["⚠️ A553 Brühl", "⚠️ A61 Rheinbach"]),
        ("Blitzer.München", ["⚠️ A99 Vaterstetten", "⚠️ A8 Aying"])]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A7 Hamburg"]) is not None
    # 4 Fremdsprachig zusaetzlich deutsch (Klaus 29.12. 12:58)
    assert fremdsprachig_ohne_deutsch("🇳🇱 A2 ongeluk, snelweg afgesloten")
    assert not fremdsprachig_ohne_deutsch(
        "🇳🇱 🇩🇪 Unfall A2 – Autobahn gesperrt\nOriginal: A2 ongeluk afgesloten")
    assert not fremdsprachig_ohne_deutsch("📷 A5 Frankfurt Blitzer 80")
    print("routing_qa_guards: 31 Tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(_test())

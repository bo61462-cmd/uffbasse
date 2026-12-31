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
                    # 14:35 zusaetzlich A5 Heidelberg/Walldorf +
                    # A6 Sinsheim-Sued; Paare getrennt, A5+A6+A61
                    # bleibt Fehler (keine Dreier-Ausnahme).
                    # 30.12. 20:35 zusaetzlich A6 Kreuz Walldorf-
                    # Wiesloch/Rauenberg (Rhein-Neckar-Kreis) + A8
                    # Pirmasens-Winzeln-Walshausen (Pfalz), beide
                    # im Zielgebiet Rhein-Neckar/Pfalz. Paare
                    # getrennt, A6+A8+A61 bleibt Fehler.
                    "Blitzer Rhein-Neckar/Pfalz": ({"A6", "A61"},
                                                   {"A5", "A6"},
                                                   {"A6", "A8"}),
                    # 30.12. 20:35 Saarbruecken: A6 Saartalbruecke-
                    # Saarbruecken-Fechingen + A623 Sulzbach-
                    # Altenwald (Regionalverband Saarbruecken),
                    # beide Zielgebiet.
                    # 31.12. 14:35 Saarbruecken: A8 Dreieck
                    # Friedrichsthal-Sulzbachtalbruecke + A8 Merzig-
                    # Schwemlingen (Entwarnung) + A1 Nonnweiler-
                    # Primstal-Braunshausen, alle Saarland/
                    # Saarbruecken-Korridore (A1 Saarbruecken-
                    # Trier). Paare getrennt, A1+A6+A8 bleibt Fehler.
                    "Blitzer.Saarbrücken": ({"A6", "A623"},
                                             {"A1", "A8"}),
                    # 29.12. 17:35 zusaetzlich A3 Leverkusen-Zentrum-
                    # AK Koeln-Ost + A4 Koeln-Eifeltor-Rodenkirchener
                    # Bruecke, beide Koeln/Leverkusen-Zielgebiet.
                    # Paare getrennt: A1+A3+A4+A553 bleibt Fehler.
                    # 29.12. 18:35 zusaetzlich A57 Koeln-Bickendorf-
                    # AK Koeln-Nord/Ehrenfeld-Longerich + A555 Koeln-
                    # Rodenkirchen-AK Koeln-Sued, beide Stadtgebiet.
                    # 30.12. 14:35 zusaetzlich A57 Esch-AK Koeln-
                    # Nord + A4 Unfall vor AS Koeln-Eifeltor, beide
                    # Stadtgebiet/Koeln-Korridor. Paare getrennt.
                    "Blitzer.Köln": ({"A1", "A4", "A553"}, {"A3", "A4"},
                                     {"A57", "A555"}, {"A4", "A57"}),
                    # 30.12. 14:35 Bonn (Live-Titel Blitzer.Bonn):
                    # A61 AS Rheinbach-Goldene Meile (Rhein-Sieg,
                    # Bonn-Korridor) + A3 AS Siebengebirge-AK
                    # Bonn/Siegburg, beide Bonn-Zielkorridor.
                    # Paare getrennt, A3+A553+A61 bleibt Fehler.
                    # 30.12. 15:35 Bonn/Rhein-Sieg: A61 Rheinbach/
                    # Meckenheim-Goldene Meile + A560 Siegburg-
                    # Sankt Augustin, beide Bonn/Rhein-Sieg-Korridor.
                    "Blitzer.Bonn & ÖPNV": ({"A553", "A61"},
                                            {"A3", "A61"},
                                            {"A560", "A61"}),
                    "Blitzer.Bonn": ({"A553", "A61"}, {"A3", "A61"},
                                     {"A560", "A61"}),
                    "Blitzer.Rhein-Sieg-Kreis": {"A560", "A61"},
                    # 30.12. 14:35 Heidekreis: A7 AD Walsrode-
                    # Dorfmark/Wietzenbruch + A27 Krelinger Heide-
                    # AS Walsrode-West, beide Heidekreis.
                    "Blitzer.Heidekreis": {"A7", "A27"},
                    # 30.12. 11:35 Muenchen: A9 AK Neufahrn-Aster
                    # Moos + A99 Ottobrunn/Hohenbrunn + A8 AK
                    # Muenchen-Sued-Aying, alle Muenchner Gebiet.
                    # 31.12. 13:35 Muenchen: A99 Muenchen-Nord-
                    # Muenchen-Sued (Muenchner Ring) + A94 Passau-
                    # Muenchen, AS Lengdorf-AS Forstinning bzw.
                    # Pastetten-Hohenlinden (oestliches Muenchner
                    # Umland/Erding-Ebersberg-Korridor), beide
                    # Muenchner Gebiet.
                    "Blitzer.München": ({"A8", "A9", "A99"},
                                         {"A94", "A99"}),
                    # 29.12. 12:35 alle Abschnitte im Zielgebiet/
                    # -korridor: Oberhausen A2 Koenigshardt/AK +
                    # A516 Eisenheim (Stadtgebiet); Hamm-Soest-
                    # Hellweg A1 Kamener Kreuz (Hellweg) + A44
                    # Werl-Sued (Kreis Soest); Bremen A1 Stuhr/
                    # Arsten/Hemelingen + A27 Vahr/Bremer Kreuz;
                    # Kassel A49 Borken-Wabern + A44 Marsberg-
                    # Diemelstadt (Nordhessen-Korridore nach Kassel,
                    # granulare Ziele Schwalm-Eder/Waldeck-
                    # Frankenberg/Hochsauerland zusaetzlich faellig).
                    "Blitzer.Oberhausen & ÖPNV": {"A2", "A516"},
                    "Blitzer.Oberhausen": {"A2", "A516"},
                    "Blitzer.Hamm-Soest-Hellweg": {"A1", "A44"},
                    "Blitzer.Bremen": {"A1", "A27"},
                    "Blitzer.Kassel": {"A44", "A49"},
                    # 29.12. 13:35 Luebeck-Ostholstein: A20 Karkfeld-
                    # Moisling + A1 Buddikate-Sylsbek, beide Korridor
                    # nach Luebeck im Zielgebiet.
                    "Blitzer.Lübeck-Ostholstein": {"A1", "A20"},
                    # 29.12. 14:35 Duisburg: A40 Essen-Duisburg
                    # (Muelheim-Winkhausen) + A3 AK Oberhausen-West-
                    # AK Kaiserberg, beide Zielkorridor Duisburg.
                    "Blitzer.Duisburg & ÖPNV": {"A3", "A40"},
                    "Blitzer.Duisburg": {"A3", "A40"},
                    # 29.12. 15:35 Frankfurt/Hauptgruppe: A661 AK Bad
                    # Homburger Kreuz-Frankfurt-Eckenheim + A5 AK
                    # Westkreuz Frankfurt-Frankfurt-Niederrad, beide
                    # Frankfurt/Rhein-Main; Hamburg: A1 Maschener
                    # Kreuz/Horster Dreieck-Hamburg, A7 Waltershof/
                    # Elbtunnel, A26 Horneburg-Dollern (Hamburg-Stade-
                    # Korridor), alle Zielgebiet/-korridor Hamburg.
                    # 31.12. 18:35 Frankfurt: A3 Kelsterbach-
                    # Raunheim + A5 Nordwestkreuz Frankfurt-Bad
                    # Homburger Kreuz, beide Frankfurt/Rhein-Main.
                    # Paare getrennt, A3+A5+A661 bleibt Fehler.
                    "Blitzer.Frankfurt & ÖPNV": ({"A5", "A661"},
                                                  {"A3", "A5"}),
                    "Blitzer.Frankfurt": ({"A5", "A661"},
                                           {"A3", "A5"}),
                    # 31.12. 11:35 Hauptgruppe (Rhein-Main): A66
                    # Wiesbaden-Frankfurt vor AK Nordwestkreuz
                    # Frankfurt + A60 Mainz-Ruesselsheim, beide
                    # Rhein-Main. Paare getrennt, A5+A60+A66
                    # bleibt Fehler.
                    # 31.12. 16:35 Hauptgruppe: A5 Darmstadt-
                    # Heidelberg (Verkehrsbehinderung, Abschnitt
                    # nicht genannt) + A67 Mannheim-Darmstadt
                    # Lorsch-Gernsheim, beide suedliches Rhein-
                    # Main/Bergstrasse, Hauptgruppen-Gebiet.
                    # Paare getrennt, A5+A60+A67 bleibt Fehler.
                    # 31.12. 18:35 Hauptgruppe: A3 Kelsterbach-
                    # Raunheim + A5 Nordwestkreuz Frankfurt-Bad
                    # Homburger Kreuz, beide Rhein-Main.
                    "UFFBASSE Hauptgruppe": ({"A5", "A661"},
                                             {"A60", "A66"},
                                             {"A5", "A67"},
                                             {"A3", "A5"}),
                    "Blitzer.Hamburg & ÖPNV": {"A1", "A7", "A26"},
                    # 31.12. 14:35 Hamburg: A7 Hamburg-Bahrenfeld-
                    # Hamburg-Othmarschen (Stadtgebiet) + A23
                    # Heide-Sued-Albersdorf (A23 Heide-Hamburg-
                    # Korridor, zusaetzlich in Nordfriesland-
                    # Dithmarschen/Steinburg), beide Hamburg-
                    # Zielgebiet/-korridor. Paare getrennt,
                    # A1+A7+A23 bleibt Fehler.
                    "Blitzer.Hamburg": ({"A1", "A7", "A26"},
                                         {"A7", "A23"}),
                    # 29.12. 19:35 Witten-Hagen-Maerkischer Kreis:
                    # A448 AS Witten-Stockum-AK Bochum/Witten +
                    # A45 AK Westhofener Kreuz-AS Schwerte-Ergste
                    # (Richtung Hagen), beide Zielgebiet/-korridor.
                    "Blitzer.Witten-Hagen-Märkischer Kreis":
                        ({"A45", "A448"},
                         # 30.12. 12:35 A1 Klosterholz-Volmarstein
                         # (Hagen/Wetter-Korridor) + A45
                         # Kattenschoss-Brechtsiepen (Maerkischer
                         # Kreis Richtung Hagen), beide Zielgebiet.
                         {"A1", "A45"}),
                    # 30.12. 12:35 Heilbronn-Hohenlohe: A6
                    # Wiesloch/Rauenberg-Sinsheim-Steinsfurt
                    # (Heilbronn-Korridor) + A81 Neuenstadt a. K.-
                    # Kreuz Weinsberg (Kreis Heilbronn).
                    "Blitzer.Heilbronn-Hohenlohe": {"A6", "A81"},
                    # 30.12. 12:35 Bielefeld: A33 Hilter-
                    # Harderberg (Bielefeld-Osnabrueck-Korridor)
                    # + A2 Guetersloh-AK Bielefeld-Bielefeld-Sued.
                    "Blitzer.Bielefeld": {"A2", "A33"},
                    # 30.12. 09:35 Dahme-Spreewald: A10 Koenigs
                    # Wusterhausen-Rangsdorf (KW = Dahme-Spreewald)
                    # + A13 Ragow (Mittenwalde)-Schoenefelder Kreuz
                    # (Schoenefeld = Dahme-Spreewald), beide
                    # Zielgebiet Landkreis Dahme-Spreewald.
                    "Blitzer.Dahme-Spreewald": {"A10", "A13"},
                    # 30.12. 13:35 Bochum A42 AK Herne-Herne-Crange
                    # + A40 Bochum-Wattenscheid-West-Essen-
                    # Frillendorf/Muelheim, beide Bochum-Korridor;
                    # Osnabrueck A33 Hilter-Harderberg + A1
                    # Hasetal-Osnabrueck-Nord, beide Osnabrueck;
                    # Oranienburg A24 AD Havelland-Neuruppin-Sued
                    # + A11 Lanke-Finowfurt/Joachimsthal-Warnitz,
                    # Nord-Berlin-Korridore ab Oranienburg;
                    # Karlsruhe A5 Karlsruhe-Nord-Bruchsal + A8
                    # Pforzheim-Leonberg (Karlsruhe-Stuttgart-
                    # Achse). A5 in Heilbronn und A6 in Karlsruhe
                    # waren Fehlrouten (BW-Bundle ungesplittet),
                    # Posts geloescht/korrigiert, keine Ausnahme.
                    # 30.12. 15:35 Bochum/Herne: A43 Bochum-Herne-
                    # Eickel + A42 Herne-Horsthausen-Castrop-Rauxel,
                    # beide Bochum/Herne-Korridor. A61 Rheinbach/
                    # Meckenheim in Koblenz-Mayen-Koblenz-Neuwied
                    # war Fehlroute, Post geloescht/korrigiert
                    # (nur A48), keine Ausnahme.
                    "Blitzer.Bochum & ÖPNV": ({"A40", "A42"},
                                              {"A42", "A43"}),
                    "Blitzer.Bochum": ({"A40", "A42"}, {"A42", "A43"}),
                    "Blitzer.Herne-Recklinghausen": {"A42", "A43"},
                    # 31.12. 08:35 Osnabrueck-Emsland: A30
                    # Natbergen-Kreuz Osnabrueck-Sued (Osnabrueck)
                    # + A31 Papenburg-Rhede (Ems) (Emsland),
                    # beide Zielgebiet.
                    # 31.12. 10:35 Osnabrueck-Emsland: A30
                    # Natbergen-Kreuz Osnabrueck-Sued + A1
                    # Lengerich-Tecklenburger Land (Richtung
                    # Osnabrueck), beide Zielgebiet.
                    # 31.12. 17:35 Osnabrueck-Emsland: A31
                    # Lingen-Meppen/Lathen-Doerpen (Emsland) + A1
                    # Neuenkirchen/Voerden-Bramsche (Osnabrueck),
                    # beide Zielgebiet.
                    "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱":
                        ({"A1", "A33"}, {"A30", "A31"}, {"A1", "A30"},
                         {"A1", "A31"}),
                    # 31.12. 17:35 Muenster: A31 Heek-Gronau/
                    # Ochtrup (Muensterland) + A1 Muenster-Nord-
                    # Greven (Muenster), beide Zielgebiet.
                    "Blitzer.Münster": {"A1", "A31"},
                    "Blitzer.Oranienburg": {"A11", "A24"},
                    "Blitzer.Karlsruhe": {"A5", "A8"},
                    # 30.12. 23:35 Oberfranken: A93 Regnitzlosau-
                    # Hof-Ost (LK Hof) + A9 Plech-Weidensees
                    # (LK Bayreuth), beide Oberfranken.
                    "Blitzer.Oberfranken": {"A9", "A93"},
                    # 30.12. 23:35 Segeberg: A7 Grossenaspe-Bad
                    # Bramstedt + A21 Bornhoeved-Trappenkamp,
                    # alle Orte im Kreis Segeberg.
                    "Blitzer.Segeberg": {"A7", "A21"},
                    # 31.12. 12:35 Gera-Ostthueringen: A9
                    # Dittersdorf-Bad Lobenstein (Saale-Orla-Kreis)
                    # + A4 Hermsdorf-Ost-Hermsdorfer Kreuz
                    # (Saale-Holzland-Kreis), beide Ostthueringen;
                    # Fuerth-Erlangen: A73 Moehrendorf-Erlangen-
                    # Nord + A3 Hoechstadt-Ost-Erlangen-West,
                    # beide Erlangen-Korridor; Nuernberg: A73
                    # Moehrendorf-Erlangen-Nord + A6 Roth-
                    # Schwabach-Sued + A3 Hoechstadt-Ost-Erlangen-
                    # West, alle Nuernberger Metropolregion/
                    # Zielkorridor.
                    "Blitzer.Gera-Ostthüringen": {"A4", "A9"},
                    "Blitzer.Fürth-Erlangen": {"A3", "A73"},
                    "Blitzer.Nürnberg": {"A3", "A6", "A73"},
                    # 31.12. 15:35 Harz: A36 Quedlinburg-Ost-Hoym-
                    # Nachterstedt (Nordharzvorland) + A7 Einfahrt
                    # Seesen/Harz-Rastplatz Schwalenberg-West
                    # (Westharz), beide Harz-Zielgebiet.
                    "Blitzer.Harz": {"A36", "A7"},
                    # 31.12. 15:35 Weiden/Schwandorf (Oberpfalz):
                    # A93 Weiden-Nord-Weiden-West bzw. Kreuz
                    # Oberpfaelzer Wald-Pfreimd + A6 Nabburg-West-
                    # Kreuz Oberpfaelzer Wald, beide Oberpfalz-
                    # Korridor Weiden/Schwandorf (Kreuz/Nabburg/
                    # Pfreimd LK Schwandorf, Weiden eigenes Ziel).
                    "Blitzer.Weiden": {"A6", "A93"},
                    "Blitzer.Schwandorf": {"A6", "A93"},
                    # 31.12. 15:35 Boeblingen-Sindelfingen/Stuttgart:
                    # A81 Kreuz Stuttgart-Sindelfingen-Ost
                    # (ungesicherte Unfallstelle) + A831-Referenz
                    # der Autobahn-API zum selben Unfall am Kreuz
                    # Stuttgart (A81/A831), beide Zielgebiet/
                    # -korridor Stuttgart/Sindelfingen.
                    "Blitzer.Böblingen-Sindelfingen": {"A81", "A831"},
                    "Blitzer.Stuttgart": {"A81", "A831"}}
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
# QA 30.12.2026: Grossen-Feldberg-(Taunus-)Wetter nur in diese Ziele
# (Taunus/Hauptgruppe/Main-/Rheingau-Taunus/Hochtaunus/Frankfurt am
# Main). "Frankfurt" allein ist KEIN Treffer (Namensfalle Frankfurt
# (Oder), Run-Build matchte Substring "Frankfurt").
# Bundesland-Ebene: Grosser Feldberg (Taunus) liegt in Hessen,
# deshalb ist auch der Bundesland-Kanal Blitzer.Hessen ein
# passendes Ziel (jede Sichtung an alle passenden Ebenen inkl.
# Bundesland). Exakt "blitzer.hessen", damit z. B. Mittelhessen
# nicht mitmatcht.
FELDBERG_ZIELE = ("taunus", "frankfurt am main", "hochtaunus",
                  "main-taunus", "uffbasse hauptgruppe",
                  "blitzer.frankfurt", "blitzer.hessen")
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
    if erlaubt:
        paare = erlaubt if isinstance(erlaubt, tuple) else (erlaubt,)
        if any(strassen <= paar for paar in paare):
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


# WI/MZ-Kanal @Blitzer_Hessen_Wiesbaden ist mit der Hauptgruppe
# Uffbasse069 verknuepft: Kanalposts landen per Auto-Forward in der
# Hauptgruppe (kanal-gruppen-verknuepfung-2026-12-12.md). Gleiche
# WI/MZ-Zeile direkt in Hauptgruppe + im Kanal = Doppel in der
# Hauptgruppe (QA 29./30.12.2026, 11 Laeufe). Sammelposts
# (Stunden-Update/Morgen-Info) enthalten den Kanal immer als eigenes
# Soll-Ziel, deshalb WI/MZ-Zeilen im Hauptgruppen-Sammelpost
# entfernen; der Forward liefert sie. Akute Einzelmeldungen bleiben
# (Ledger in telegram_post.py faengt Kanal-zuerst-Faelle).
_FOOTER_RE = re.compile(
    r"bit\.ly|https?://|hauptgruppe:|instagram:|wiki|bot-funktionen|"
    r"sichtung per dm|alarmierung|diese region:", re.I)


def ist_sammelpost(text: str) -> bool:
    zeilen = [z for z in (text or "").splitlines() if z.strip()]
    if "morgen-info" in (text or "").lower():
        return True
    marker = sum(1 for z in zeilen if any(m in z for m in "📷👮⚠️🚧"))
    return len(zeilen) >= 5 or marker >= 2


def wi_mz_zeilen(text: str):
    return [z for z in (text or "").splitlines()
            if WI_MZ_RE.search(z) and not _FOOTER_RE.search(z)]


_MELDUNG_MARKER = "📷👮⚠️🚧🚨"
_ZAEHLER_RE = re.compile(r"(\d+)\s+Meldungen?\b")


def kopfzeile_zaehler_anpassen(text: str, entfernt: int) -> str:
    """Header-Zaehler („N Meldungen") um entfernte Zeilen senken.

    Klaus 30.12.2026 10:14: Kopfzeile sagte „2 Meldungen", die zwei
    Wiesbaden-Zeilen waren per WI/MZ-Guard entfernt. Bleiben andere
    Meldungen, muss der Zaehler stimmen (1 = „1 Meldung").
    """
    if not text or entfernt <= 0:
        return text
    zeilen = text.splitlines()
    if not zeilen:
        return text
    m = _ZAEHLER_RE.search(zeilen[0])
    if not m:
        return text
    neu = max(int(m.group(1)) - entfernt, 0)
    zeilen[0] = (zeilen[0][:m.start()]
                 + f"{neu} Meldung" + ("" if neu == 1 else "en")
                 + zeilen[0][m.end():])
    return "\n".join(zeilen)


def ist_nur_kopfzeile(original: str, bereinigt: str) -> bool:
    """True, wenn nach Bereinigung nur Header/Footer uebrig ist.

    Dann nicht senden (skipped_direct): Der Kanal-Auto-Forward
    liefert die entfernten Zeilen bereits in die Hauptgruppe.
    """
    if not bereinigt or not bereinigt.strip():
        return True
    if bereinigt == original:
        return False
    zeilen = [z for z in bereinigt.splitlines() if z.strip()]
    inhalt = [z for z in zeilen[1:] if not _FOOTER_RE.search(z)]
    if inhalt:
        return False
    kopf = zeilen[0].lower() if zeilen else ""
    return ("meldung" in kopf or "update" in kopf
            or "morgen-info" in kopf or "info " in kopf
            or not any(m in zeilen[0] for m in _MELDUNG_MARKER))


def bereinige_hauptgruppe_wi_mz(text: str, kanal_normen=()) -> str:
    """WI/MZ-Zeilen aus Hauptgruppen-Text entfernen, die per
    Kanal-Auto-Forward schon in der Hauptgruppe landen.

    kanal_normen: norm()-Zeilen, die der WI/MZ-Kanal bereits gesendet
    hat (Ledger). Bei Sammelposts alle WI/MZ-Zeilen entfernen, weil
    der Kanal im selben Lauf als Soll-Ziel dieselben Zeilen bekommt.
    Bleibt nur die Kopfzeile (ggf. + Footer) uebrig, wird "" zurueck-
    gegeben, damit der Send-Pfad skipped_direct meldet statt eine
    leere Kopfzeile zu posten (Klaus 30.12.2026 10:14, Msg94534).
    """
    if not text:
        return text
    sammel = ist_sammelpost(text)
    raus = []
    entfernt = 0
    for i, z in enumerate(text.splitlines()):
        if not (i == 0 and sammel) and WI_MZ_RE.search(z) \
                and not _FOOTER_RE.search(z) \
                and (sammel or norm(z) in set(kanal_normen)):
            if any(m in z for m in _MELDUNG_MARKER):
                entfernt += 1
            continue
        raus.append(z)
    ergebnis = "\n".join(raus).strip("\n")
    if entfernt and ist_nur_kopfzeile(text, ergebnis):
        return ""
    return kopfzeile_zaehler_anpassen(ergebnis, entfernt)


def bereinige_wi_mz_doppel(texte: dict) -> dict:
    """Build-seitig: WI/MZ-Zeilen des Kanals aus Hauptgruppe nehmen.

    texte: {zielname: [post, ...]}. Rueckgabe neue dict, Original
    unveraendert. Reihenfolge-unabhaengig, vor dem Posten aufrufen.
    """
    kanal = {norm(z) for post in texte.get(WI_MZ_KANAL, [])
             for z in wi_mz_zeilen(post)}
    out = {k: list(v) for k, v in texte.items()}
    if kanal and HAUPTGRUPPE in out:
        out[HAUPTGRUPPE] = [
            q for p in out[HAUPTGRUPPE]
            if (q := bereinige_hauptgruppe_wi_mz(p, kanal)).strip()]
    return out


def feldberg_zeilen_bereinigen(ziel: str, text: str) -> str:
    """Grosser-Feldberg-(Taunus-)Zeilen aus fremden Zielen entfernen.

    Nur Taunus-Zeilen (Feldberg + Taunus/Grosser Feldberg), damit
    Feldberg Schwarzwald/Mecklenburg in eigenen Regionen bleibt.
    """
    if not text or feldberg_erlaubt(ziel):
        return text
    raus = []
    for z in text.splitlines():
        low = z.lower()
        if "feldberg" in low and ("taunus" in low
                                   or "großer feldberg" in low
                                   or "grosser feldberg" in low):
            continue
        raus.append(z)
    return "\n".join(raus).strip("\n")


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
    # 29.12. 12:35 Gebiets-/Korridor-Bundles, dritte Strasse Fehler
    for ziel, zeilen in [
        ("Blitzer.Oberhausen & ÖPNV",
         ["⚠️ A2 AK Oberhausen", "⚠️ A516 Oberhausen-Eisenheim"]),
        ("Blitzer.Hamm-Soest-Hellweg",
         ["⚠️ A1 Kamener Kreuz", "⚠️ A44 Werl-Süd"]),
        ("Blitzer.Bremen", ["⚠️ A1 Bremen-Arsten", "⚠️ A27 Bremen-Vahr"]),
        ("Blitzer.Kassel", ["⚠️ A44 Diemelstadt", "⚠️ A49 Wabern"])]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A7 Hamburg"]) is not None
    # 29.12. 14:35 Rhein-Neckar A5+A6 / Duisburg A3+A40
    assert bundle_fehler("Blitzer Rhein-Neckar/Pfalz",
                         ["⚠️ A5 Heidelberg", "⚠️ A6 Sinsheim-Süd"]) is None
    assert bundle_fehler("Blitzer Rhein-Neckar/Pfalz",
                         ["⚠️ A5 Heidelberg", "⚠️ A6 Sinsheim",
                          "⚠️ A61 Frankenthal"]) is not None
    for ziel in ("Blitzer.Duisburg & ÖPNV", "Blitzer.Duisburg"):
        assert bundle_fehler(ziel, ["⚠️ A40 Duisburg",
                                    "⚠️ A3 AK Kaiserberg"]) is None
        assert bundle_fehler(ziel, ["⚠️ A40 Duisburg", "⚠️ A3 Kaiserberg",
                                    "⚠️ A42 Duisburg"]) is not None
    assert bundle_fehler("Blitzer.Essen",
                         ["⚠️ A40 Duisburg", "⚠️ A3 Kaiserberg"]) is not None
    # 29.12. 15:35 Frankfurt/Hauptgruppe A5+A661, Hamburg A1+A7+A26
    for ziel in ("Blitzer.Frankfurt & ÖPNV", "Blitzer.Frankfurt",
                 "UFFBASSE Hauptgruppe"):
        assert bundle_fehler(ziel, ["⚠️ A661 Frankfurt-Eckenheim",
                                    "⚠️ A5 Westkreuz Frankfurt"]) is None
        assert bundle_fehler(ziel, ["⚠️ A661 Frankfurt-Eckenheim",
                                    "⚠️ A5 Westkreuz Frankfurt",
                                    "⚠️ A3 Frankfurt"]) is not None
    for ziel in ("Blitzer.Hamburg & ÖPNV", "Blitzer.Hamburg"):
        assert bundle_fehler(ziel, ["⚠️ A1 Hamburg-Stillhorn",
                                    "⚠️ A7 Elbtunnel Waltershof",
                                    "⚠️ A26 Horneburg-Dollern"]) is None
        assert bundle_fehler(ziel, ["⚠️ A1 Hamburg-Stillhorn",
                                    "⚠️ A7 Elbtunnel Waltershof",
                                    "⚠️ A26 Horneburg-Dollern",
                                    "⚠️ A24 Hamburg"]) is not None
    assert bundle_fehler("Blitzer.Bremen",
                         ["⚠️ A1 Hamburg", "⚠️ A7 Elbtunnel",
                          "⚠️ A26 Dollern"]) is not None
    # Fremdes Ziel mit denselben Paaren bleibt Fehler (kein Split-Ersatz)
    assert bundle_fehler("Blitzer.Dortmund",
                         ["⚠️ A2 Oberhausen", "⚠️ A516 Eisenheim"]) is not None
    # 4 Fremdsprachig zusaetzlich deutsch (Klaus 29.12. 12:58)
    assert fremdsprachig_ohne_deutsch("🇳🇱 A2 ongeluk, snelweg afgesloten")
    assert not fremdsprachig_ohne_deutsch(
        "🇳🇱 🇩🇪 Unfall A2 – Autobahn gesperrt\nOriginal: A2 ongeluk afgesloten")
    assert not fremdsprachig_ohne_deutsch("📷 A5 Frankfurt Blitzer 80")
    # 29.12. 17:35 Koeln A3+A4, Vierer-Bundle bleibt Fehler
    assert bundle_fehler("Blitzer.Köln",
                         ["⚠️ A4 Köln-Eifeltor Rodenkirchener Brücke",
                          "⚠️ A3 Leverkusen-Zentrum AK Köln-Ost"]) is None
    assert bundle_fehler("Blitzer.Köln",
                         ["⚠️ A1 Köln-Nord", "⚠️ A3 Köln-Ost",
                          "⚠️ A4 Köln-Süd", "⚠️ A553 Brühl"]) is not None
    assert bundle_fehler("Blitzer.Bonn & ÖPNV",
                         ["⚠️ A3 Köln-Ost", "⚠️ A4 Köln-Eifeltor"]) is not None
    # 29.12. 18:35 Koeln A57+A555, dritte Strasse/fremdes Ziel Fehler
    assert bundle_fehler("Blitzer.Köln",
                         ["⚠️ A57 Köln-Bickendorf AK Köln-Nord",
                          "⚠️ A555 Köln-Rodenkirchen AK Köln-Süd"]) is None
    assert bundle_fehler("Blitzer.Köln",
                         ["⚠️ A57 Köln-Bickendorf", "⚠️ A555 Köln-Süd",
                          "⚠️ A3 Köln-Ost"]) is not None
    assert bundle_fehler("Blitzer.Bonn & ÖPNV",
                         ["⚠️ A57 Köln-Bickendorf",
                          "⚠️ A555 Köln-Rodenkirchen"]) is not None
    # 29.12. 19:35 Witten A448+A45, dritte Strasse/fremdes Ziel Fehler
    assert bundle_fehler("Blitzer.Witten-Hagen-Märkischer Kreis",
                         ["⚠️ A448 Witten-Stockum Bochum/Witten",
                          "⚠️ A45 Westhofener Kreuz Schwerte-Ergste"]) is None
    assert bundle_fehler("Blitzer.Witten-Hagen-Märkischer Kreis",
                         ["⚠️ A448 Witten-Stockum",
                          "⚠️ A45 Schwerte-Ergste",
                          "⚠️ A1 Hagen"]) is not None
    assert bundle_fehler("Blitzer.Dortmund & ÖPNV",
                         ["⚠️ A448 Witten-Stockum",
                          "⚠️ A45 Schwerte-Ergste"]) is not None
    # 30.12. 09:35 Dahme-Spreewald A10+A13, dritte Strasse/fremdes
    # Ziel bleibt Fehler
    assert bundle_fehler("Blitzer.Dahme-Spreewald",
                         ["🚧 A10 Königs Wusterhausen Rangsdorf",
                          "🚧 A13 Ragow Schönefelder Kreuz"]) is None
    assert bundle_fehler("Blitzer.Dahme-Spreewald",
                         ["🚧 A10 Königs Wusterhausen Rangsdorf",
                          "🚧 A13 Ragow Schönefelder Kreuz",
                          "⚠️ A12 Fürstenwalde"]) is not None
    assert bundle_fehler("Blitzer.Teltow-Fläming",
                         ["🚧 A10 Königs Wusterhausen Rangsdorf",
                          "🚧 A13 Ragow Schönefelder Kreuz"]) is not None
    # 30.12. 11:35 Muenchen A8+A9+A99, weitere Strasse/fremdes
    # Ziel bleibt Fehler
    assert bundle_fehler("Blitzer.München",
                         ["⚠️ A9 AK Neufahrn Aster Moos",
                          "⚠️ A99 Ottobrunn Hohenbrunn",
                          "⚠️ A8 AK München-Süd Aying"]) is None
    assert bundle_fehler("Blitzer.München",
                         ["⚠️ A9 AK Neufahrn Aster Moos",
                          "⚠️ A99 Ottobrunn Hohenbrunn",
                          "⚠️ A8 AK München-Süd Aying",
                          "⚠️ A96 München-Sendling"]) is not None
    assert bundle_fehler("Blitzer.Augsburg",
                         ["⚠️ A9 AK Neufahrn Aster Moos",
                          "⚠️ A99 Ottobrunn Hohenbrunn",
                          "⚠️ A8 AK München-Süd Aying"]) is not None
    # 30.12. 12:35 Heilbronn A6+A81 / Bielefeld A2+A33 /
    # Witten-Hagen A1+A45, dritte Strasse/fremdes Ziel Fehler
    for ziel, zeilen, fremd in [
        ("Blitzer.Heilbronn-Hohenlohe",
         ["⚠️ A6 Wiesloch/Rauenberg Sinsheim-Steinsfurt",
          "⚠️ A81 Neuenstadt a. K. Kreuz Weinsberg"],
         "Blitzer.Stuttgart"),
        ("Blitzer.Bielefeld",
         ["⚠️ A33 Hilter am Teutoburger Wald Harderberg",
          "⚠️ A2 Gütersloh AK Bielefeld Bielefeld-Süd"],
         "Blitzer.Dortmund & ÖPNV"),
        ("Blitzer.Witten-Hagen-Märkischer Kreis",
         ["⚠️ A1 Klosterholz Volmarstein",
          "⚠️ A45 Kattenschoß Brachtsiepen"],
         "Blitzer.Dortmund & ÖPNV")]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A7 Hamburg"]) is not None
        assert bundle_fehler(fremd, zeilen) is not None
    # 30.12. 13:35 Bochum/Osnabrueck/Oranienburg/Karlsruhe,
    # dritte Strasse/fremdes Ziel bleibt Fehler; A5 Heilbronn
    # und A6 Karlsruhe bleiben Fehler (Fehlrouten).
    for ziel, zeilen, fremd in [
        ("Blitzer.Bochum & ÖPNV",
         ["⚠️ A42 AK Herne Herne-Crange",
          "⚠️ A40 Bochum-Wattenscheid-West Essen-Frillendorf"],
         "Blitzer.Dortmund & ÖPNV"),
        ("Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱",
         ["⚠️ A33 Hilter Harderberg",
          "⚠️ A1 Hasetal Osnabrück-Nord"],
         "Blitzer.Bielefeld"),
        ("Blitzer.Oranienburg",
         ["⚠️ A24 AD Havelland Neuruppin-Süd",
          "⚠️ A11 Lanke Finowfurt"],
         "Blitzer.Barnim"),
        ("Blitzer.Karlsruhe",
         ["⚠️ A5 Karlsruhe-Nord Bruchsal",
          "⚠️ A8 Pforzheim-West Leonberg-West"],
         "Blitzer.Stuttgart")]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A7 Hamburg"]) is not None
        assert bundle_fehler(fremd, zeilen) is not None
    assert bundle_fehler("Blitzer.Heilbronn-Hohenlohe",
                         ["⚠️ A6 Sommerhalden AK Weinsberg",
                          "⚠️ A5 Karlsruhe-Nord Bruchsal"]) is not None
    assert bundle_fehler("Blitzer.Karlsruhe",
                         ["⚠️ A5 Karlsruhe-Nord Bruchsal",
                          "⚠️ A6 Bad Rappenau Sinsheim-Steinsfurt"]
                         ) is not None
    # 30.12. 15:35 Bochum/Herne A42+A43, Bonn/Rhein-Sieg
    # A560+A61; A61 Rheinbach in Koblenz bleibt Fehler.
    for ziel, zeilen, fremd in [
        ("Blitzer.Bochum",
         ["⚠️ A43 Bochum Herne-Eickel",
          "⚠️ A42 Herne-Horsthausen Castrop-Rauxel"],
         "Blitzer.Dortmund & ÖPNV"),
        ("Blitzer.Herne-Recklinghausen",
         ["⚠️ A43 Bochum Herne-Eickel",
          "⚠️ A42 Herne-Horsthausen Castrop-Rauxel"],
         "Blitzer.Dortmund & ÖPNV"),
        ("Blitzer.Bonn",
         ["⚠️ A61 Rheinbach Goldene Meile",
          "⚠️ A560 Siegburg Sankt Augustin"],
         "Blitzer.Köln"),
        ("Blitzer.Rhein-Sieg-Kreis",
         ["⚠️ A61 Meckenheim Goldene Meile",
          "⚠️ A560 Siegburg Sankt Augustin"],
         "Blitzer.Köln")]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A7 Hamburg"]) is not None
        assert bundle_fehler(fremd, zeilen) is not None
    assert bundle_fehler("Blitzer.Koblenz-Mayen-Koblenz-Neuwied",
                         ["⚠️ A61 Rheinbach Goldene Meile",
                          "⚠️ A48 Dernbach Höhr-Grenzhausen"]
                         ) is not None
    # 30.12. 20:35 Rhein-Neckar/Pfalz A6+A8, Saarbruecken
    # A6+A623, dritte Strasse/fremdes Ziel bleibt Fehler.
    for ziel, zeilen, fremd in [
        ("Blitzer Rhein-Neckar/Pfalz",
         ["⚠️ A8 Pirmasens-Winzeln Walshausen",
          "⚠️ A6 Kreuz Walldorf Wiesloch/Rauenberg"],
         "Blitzer.Karlsruhe"),
        ("Blitzer.Saarbrücken",
         ["⚠️ A6 Saartalbrücke Saarbrücken-Fechingen",
          "🚨⚠️ A623 Sulzbach-Altenwald"],
         "Blitzer.Kaiserslautern-Westpfalz")]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A7 Hamburg"]) is not None
        assert bundle_fehler(fremd, zeilen) is not None
    assert bundle_fehler("Blitzer Rhein-Neckar/Pfalz",
                         ["⚠️ A6 Walldorf", "⚠️ A8 Pirmasens",
                          "⚠️ A61 Frankenthal"]) is not None
    # 30.12. 23:35 Oberfranken A9+A93, Segeberg A7+A21,
    # dritte Strasse/fremdes Ziel bleibt Fehler.
    for ziel, zeilen, fremd in [
        ("Blitzer.Oberfranken",
         ["⚠️ A93 Regnitzlosau Hof-Ost",
          "⚠️ A9 Plech Weidensees"],
         "Blitzer.Bayreuth"),
        ("Blitzer.Segeberg",
         ["⚠️ A7 Großenaspe Bad Bramstedt",
          "⚠️ A21 Bornhöved Trappenkamp"],
         "Blitzer.Stormarn")]:
        assert bundle_fehler(ziel, zeilen) is None
        assert bundle_fehler(ziel, zeilen + ["⚠️ A1 Hamburg"]) is not None
        assert bundle_fehler(fremd, zeilen) is not None
    # 31.12. 08:35 Osnabrueck-Emsland A30+A31, dritte
    # Strasse/fremdes Ziel bleibt Fehler.
    _os = ["⚠️ A30 Natbergen Kreuz Osnabrück-Süd",
           "⚠️ A31 Papenburg Rhede (Ems)"]
    assert bundle_fehler(
        "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱", _os) is None
    assert bundle_fehler(
        "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱",
        _os + ["⚠️ A1 Hamburg"]) is not None
    assert bundle_fehler("Blitzer.Bielefeld", _os) is not None
    # 31.12. 10:35 Osnabrueck-Emsland A1+A30, dritte
    # Strasse/fremdes Ziel bleibt Fehler.
    _os2 = ["⚠️ A30 Natbergen Kreuz Osnabrück-Süd",
            "⚠️ A1 Lengerich Tecklenburger Land Ost"]
    assert bundle_fehler(
        "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱", _os2) is None
    assert bundle_fehler(
        "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱",
        _os2 + ["⚠️ A31 Papenburg"]) is not None
    assert bundle_fehler("Blitzer.Bielefeld", _os2) is not None
    # 31.12. 11:35 Hauptgruppe A60+A66 (beide Rhein-Main),
    # dritte Strasse/fremdes Ziel bleibt Fehler.
    _hg = ["⚠️ A66 Wiesbaden → Frankfurt, vor AK Nordwestkreuz Frankfurt",
           "🚧 A60 Mainz → Rüsselsheim: Sperrung"]
    assert bundle_fehler("UFFBASSE Hauptgruppe", _hg) is None
    assert bundle_fehler("UFFBASSE Hauptgruppe",
                         _hg + ["⚠️ A5 Frankfurt"]) is not None
    assert bundle_fehler("UFFBASSE Hauptgruppe",
                         ["⚠️ A5 Frankfurt", "⚠️ A661 Frankfurt",
                          "🚧 A60 Mainz"]) is not None
    assert bundle_fehler("Blitzer.Frankfurt", _hg) is not None
    assert bundle_fehler("Blitzer.Wiesbaden", _hg) is not None
    # 31.12. 12:35 Gera-Ostthueringen A4+A9, Fuerth-Erlangen
    # A3+A73, Nuernberg A3+A6+A73 (alle Zielgebiet/-korridor),
    # zusaetzliche Strasse/fremdes Ziel bleibt Fehler.
    _gera = ["⚠️ A9 Dittersdorf Bad Lobenstein",
             "⚠️ A4 Hermsdorf-Ost Hermsdorfer Kreuz"]
    assert bundle_fehler("Blitzer.Gera-Ostthüringen", _gera) is None
    assert bundle_fehler("Blitzer.Gera-Ostthüringen",
                         _gera + ["⚠️ A71 Erfurt"]) is not None
    assert bundle_fehler("Blitzer.Jena", _gera) is not None
    _fe = ["⚠️ A73 Möhrendorf Erlangen-Nord",
           "⚠️ A3 Höchstadt-Ost Erlangen-West"]
    assert bundle_fehler("Blitzer.Fürth-Erlangen", _fe) is None
    assert bundle_fehler("Blitzer.Fürth-Erlangen",
                         _fe + ["⚠️ A6 Roth Schwabach"]) is not None
    assert bundle_fehler("Blitzer.Bamberg", _fe) is not None
    _nbg = _fe + ["⚠️ A6 Roth Schwabach-Süd"]
    assert bundle_fehler("Blitzer.Nürnberg", _nbg) is None
    assert bundle_fehler("Blitzer.Nürnberg",
                         _nbg + ["⚠️ A9 Nürnberg"]) is not None
    assert bundle_fehler("Blitzer.Nürnberger-Land", _nbg) is not None
    # 31.12. 13:35 Muenchen A94+A99 (Muenchner Ring + A94
    # Lengdorf-Forstinning/Pastetten-Hohenlinden), zusaetzliche
    # Strasse/fremdes Ziel bleibt Fehler.
    _muc = ["⚠️ A99 München-Nord → München-Süd: Gegenstände",
            "⚠️ A94 Passau → München, AS Lengdorf AS Forstinning"]
    assert bundle_fehler("Blitzer.München", _muc) is None
    assert bundle_fehler("Blitzer.München",
                         _muc + ["⚠️ A8 München-Süd Aying"]) is not None
    assert bundle_fehler("Blitzer.Erding", _muc) is not None
    # 31.12. 14:35 Hamburg A7+A23, Saarbruecken A1+A8 (beide
    # Zielgebiet/-korridor), dritte Strasse/fremdes Ziel Fehler.
    _hh = ["🚧 A7 Flensburg → Hamburg, Hamburg-Bahrenfeld "
           "Hamburg-Othmarschen: Fahrspur gesperrt",
           "⚠️ A23 Heide → Hamburg, Heide-Süd Albersdorf: Gefahr"]
    assert bundle_fehler("Blitzer.Hamburg", _hh) is None
    assert bundle_fehler("Blitzer.Hamburg",
                         _hh + ["⚠️ A1 Hamburg-Stillhorn"]) is not None
    assert bundle_fehler("Blitzer.Hamburg & ÖPNV", _hh) is not None
    assert bundle_fehler("Blitzer.Steinburg", _hh) is not None
    _sb = ["⚠️ A8 Saarlouis → Neunkirchen, Dreieck Friedrichsthal "
           "Sulzbachtalbrücke",
           "✅ Entwarnung A8 Saarlouis → Luxemburg, Merzig "
           "Merzig-Schwemlingen",
           "⚠️ A1 Saarbrücken → Trier, Nonnweiler-Primstal "
           "Nonnweiler-Braunshausen: Gefahr"]
    assert bundle_fehler("Blitzer.Saarbrücken", _sb) is None
    assert bundle_fehler("Blitzer.Saarbrücken",
                         _sb + ["⚠️ A6 Saarbrücken-Fechingen"]) is not None
    assert bundle_fehler("Blitzer.Saarlouis-Dillingen-Merzig",
                         _sb) is not None
    # 31.12. 15:35 Harz A36+A7, Weiden/Schwandorf A6+A93,
    # Boeblingen-Sindelfingen/Stuttgart A81+A831 (alle Zielgebiet/
    # -korridor), dritte Strasse/fremdes Ziel bleibt Fehler.
    _harz = ["⚠️🚨 A36 Vienenburg → Bernburg, Quedlinburg-Ost "
             "Hoym-Nachterstedt: Radfahrer",
             "⚠️ A7 Richtung Kassel, Einfahrt Seesen/Harz "
             "Rastplatz Schwalenberg-West: Gegenstände"]
    assert bundle_fehler("Blitzer.Harz", _harz) is None
    assert bundle_fehler("Blitzer.Harz",
                         _harz + ["⚠️ A2 Hannover"]) is not None
    assert bundle_fehler("Blitzer.Göttingen", _harz) is not None
    _opf = ["⚠️ A93 bei Weiden: Weiden-Nord Weiden-West; "
            "Kreuz Oberpfälzer Wald Pfreimd",
            "⚠️ A6 Nürnberg → Pilsen, Nabburg-West Kreuz "
            "Oberpfälzer Wald"]
    for _ziel in ("Blitzer.Weiden", "Blitzer.Schwandorf"):
        assert bundle_fehler(_ziel, _opf) is None
        assert bundle_fehler(_ziel,
                             _opf + ["⚠️ A9 Nürnberg"]) is not None
    assert bundle_fehler("Blitzer.Regensburg-Oberpfalz",
                         _opf) is not None
    _s = ["⚠️ A81 Stuttgart → Singen, Kreuz Stuttgart "
          "Sindelfingen-Ost: ungesicherte Unfallstelle "
          "(Quelle: VMZ, Meldung 15:23; Autobahn-API A831 "
          "Unfall 15:26)"]
    for _ziel in ("Blitzer.Böblingen-Sindelfingen",
                  "Blitzer.Stuttgart"):
        assert bundle_fehler(_ziel, _s) is None
        assert bundle_fehler(_ziel,
                             _s + ["⚠️ A8 Stuttgart"]) is not None
    assert bundle_fehler("Blitzer.Ludwigsburg", _s) is not None
    # 31.12. 16:35 Hauptgruppe A5+A67 (Darmstadt-Heidelberg +
    # Lorsch-Gernsheim, suedliches Rhein-Main/Bergstrasse),
    # dritte Strasse/fremdes Ziel bleibt Fehler.
    _hg2 = ["✅ Entwarnung B417 Wiesbaden → Diez: Straße wieder frei",
            "⚠️ A5 Darmstadt → Heidelberg: Verkehrsbehinderung",
            "⚠️ A67 Mannheim → Darmstadt, zwischen Lorsch und "
            "Gernsheim: Verkehrsmeldung"]
    assert bundle_fehler("UFFBASSE Hauptgruppe", _hg2) is None
    assert bundle_fehler("UFFBASSE Hauptgruppe",
                         _hg2 + ["⚠️ A60 Mainz"]) is not None
    assert bundle_fehler("UFFBASSE Hauptgruppe",
                         ["⚠️ A5 Darmstadt", "⚠️ A67 Lorsch",
                          "⚠️ A661 Frankfurt"]) is not None
    assert bundle_fehler("Blitzer.Darmstadt & ÖPNV", _hg2) is not None
    assert bundle_fehler("Blitzer.Bergstraße", _hg2) is not None
    # 31.12. 17:35 Muenster A1+A31 und Osnabrueck-Emsland
    # A1+A31 (beide Zielgebiet), dritte Strasse/fremdes Ziel
    # bleibt Fehler.
    _ms = ["⚠️ A31 Oberhausen → Gronau, zwischen Heek und "
           "Gronau/Ochtrup: ungesicherte Unfallstelle",
           "⚠️ A1 Hansalinie, Münster → Osnabrück, zwischen "
           "Münster-Nord und Greven: Glatteis"]
    assert bundle_fehler("Blitzer.Münster", _ms) is None
    assert bundle_fehler("Blitzer.Münster",
                         _ms + ["⚠️ A43 Münster"]) is not None
    assert bundle_fehler("Blitzer.Bielefeld", _ms) is not None
    _oe = ["🚧🚨 A31 Lingen (Ems) → Meppen, Vollsperrung; "
           "Meppen → Leer zwischen Lathen und Dörpen",
           "⚠️ A1 Bremen → Osnabrück, zwischen "
           "Neuenkirchen/Vörden und Bramsche: Unfallstelle"]
    assert bundle_fehler(
        "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱",
        _oe) is None
    assert bundle_fehler(
        "Blitzer.Osnabrück-Emsland-Emmen-Groningen 🇳🇱",
        _oe + ["⚠️ A30 Osnabrück"]) is not None
    assert bundle_fehler("Blitzer.Leer", _oe) is not None
    # 31.12. 18:35 Frankfurt/Hauptgruppe A3+A5 (Kelsterbach-
    # Raunheim + Nordwestkreuz-Bad Homburger Kreuz), dritte
    # Strasse/fremdes Ziel bleibt Fehler; Feldberg (Taunus) im
    # Bundesland-Kanal Blitzer.Hessen erlaubt, Mittelhessen
    # und Frankfurt (Oder) bleiben verboten.
    _ffm = ["⚠️ A3 Frankfurt → Köln, zwischen Kelsterbach und "
            "Raunheim: unbeleuchtetes Fahrzeug",
            "⚠️ A5 Frankfurt → Kassel, zwischen Nordwestkreuz "
            "Frankfurt und Bad Homburger Kreuz: defektes Fahrzeug"]
    for _ziel in ("Blitzer.Frankfurt", "Blitzer.Frankfurt & ÖPNV",
                  "UFFBASSE Hauptgruppe"):
        assert bundle_fehler(_ziel, _ffm) is None
        assert bundle_fehler(_ziel,
                             _ffm + ["⚠️ A661 Frankfurt"]) is not None
    assert bundle_fehler("Blitzer.Offenbach", _ffm) is not None
    assert feldberg_erlaubt("Blitzer.Hessen")
    assert not feldberg_erlaubt("Blitzer.Mittelhessen")
    assert not feldberg_erlaubt(
        "Blitzer.Frankfurt (Oder)-Oderland-Słubice 🇵🇱")
    # QA 30.12.2026 (1) WI/MZ-Doppel: Sammelpost Hauptgruppe ohne
    # WI/MZ-Zeile (Kanal-Forward liefert), akute Einzelmeldung bleibt,
    # Ledger-Zeile faellt auch akut raus, Build-Bereinigung praezise.
    sammel = ("☀️ Morgen-Info UFFBASSE Hauptgruppe – 30.12.2026\n"
              "📷 Wiesbaden, Mainzer Straße 50\n"
              "📷 Frankfurt, Miquelallee 50\n"
              "👮 Mainz, Rheinallee Kontrolle\n"
              "📲 Hauptgruppe: bit.ly/uffbasse")
    bereinigt = bereinige_hauptgruppe_wi_mz(sammel)
    assert "Wiesbaden, Mainzer" not in bereinigt
    assert "Mainz, Rheinallee" not in bereinigt
    assert "Frankfurt, Miquelallee" in bereinigt
    assert "bit.ly/uffbasse" in bereinigt
    akut = "👮 Polizeikontrolle Wiesbaden, Rheingaustraße"
    assert bereinige_hauptgruppe_wi_mz(akut) == akut
    assert bereinige_hauptgruppe_wi_mz(
        akut, {norm(akut)}) == ""
    texte2 = {HAUPTGRUPPE: [sammel],
              WI_MZ_KANAL: ["📷 Wiesbaden, Mainzer Straße 50"]}
    out2 = bereinige_wi_mz_doppel(texte2)
    assert "Wiesbaden, Mainzer" not in out2[HAUPTGRUPPE][0]
    assert "Wiesbaden, Mainzer" in texte2[HAUPTGRUPPE][0]  # Original
    # QA 30.12.2026 (2) Feldberg-Namensfalle Frankfurt (Oder)
    assert not feldberg_erlaubt(
        "Blitzer.Frankfurt (Oder)-Oderland-Słubice 🇵🇱")
    assert feldberg_erlaubt("Blitzer.Rheingau-Taunus-Kreis")
    assert feldberg_erlaubt("Blitzer.Main-Taunus-Kreis")
    assert feldberg_erlaubt("UFFBASSE Hauptgruppe")
    assert not feldberg_erlaubt("Blitzer.Wiesbaden")
    fb = ("🌦️ Wetter:\n• Großer Feldberg (Taunus): Nebel, Sicht 135 m\n"
          "• Regen an der Oder")
    assert feldberg_zeilen_bereinigen(
        "Blitzer.Frankfurt (Oder)-Oderland-Słubice 🇵🇱", fb) == \
        "🌦️ Wetter:\n• Regen an der Oder"
    assert feldberg_zeilen_bereinigen("Uffbasse.Taunus", fb) == fb
    assert "Feldberg (Schwarzwald)" in feldberg_zeilen_bereinigen(
        "Blitzer.Freiburg", "• Feldberg (Schwarzwald): Schnee")
    # Klaus 30.12.2026 10:14: nur WI-Zeilen -> leer (skipped_direct),
    # gemischt -> Zaehler angepasst, ohne WI -> unveraendert.
    nur_wi = ("🕙 Blitzer-Update 10:05 – UFFBASSE Hauptgruppe "
              "(09:05–10:05 Uhr, 2 Meldungen)\n"
              "📷 Wiesbaden, Susannastraße – 30 km/h\n"
              "📷 Wiesbaden, Frankfurter Straße – 60 km/h")
    assert bereinige_hauptgruppe_wi_mz(nur_wi) == ""
    assert ist_nur_kopfzeile(nur_wi, nur_wi.splitlines()[0])
    gemischt = ("🕙 Blitzer-Update 10:05 – UFFBASSE Hauptgruppe "
                "(09:05–10:05 Uhr, 3 Meldungen)\n"
                "📷 Wiesbaden, Susannastraße – 30 km/h\n"
                "📷 Wiesbaden, Frankfurter Straße – 60 km/h\n"
                "📷 Frankfurt, Miquelallee – 50 km/h")
    g = bereinige_hauptgruppe_wi_mz(gemischt)
    assert "1 Meldung)" in g and "Miquelallee" in g
    assert "Susannastraße" not in g and "Frankfurter Straße" not in g
    gemischt2 = gemischt.replace("3 Meldungen", "4 Meldungen") + \
        "\n👮 Offenbach, Mühlheimer Straße Kontrolle"
    g2 = bereinige_hauptgruppe_wi_mz(gemischt2)
    assert "2 Meldungen)" in g2 and "Offenbach" in g2
    ohne_wi = ("🕙 Blitzer-Update 10:05 – UFFBASSE Hauptgruppe "
               "(09:05–10:05 Uhr, 2 Meldungen)\n"
               "📷 Frankfurt, Miquelallee – 50 km/h\n"
               "👮 Offenbach, Mühlheimer Straße Kontrolle")
    assert bereinige_hauptgruppe_wi_mz(ohne_wi) == ohne_wi
    assert not ist_nur_kopfzeile(ohne_wi, ohne_wi)
    # Nur WI + Footer -> ebenfalls leer, kein Footer-Leerpost
    assert bereinige_hauptgruppe_wi_mz(
        nur_wi + "\n📲 Hauptgruppe: bit.ly/uffbasse") == ""
    print("routing_qa_guards: Tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(_test())

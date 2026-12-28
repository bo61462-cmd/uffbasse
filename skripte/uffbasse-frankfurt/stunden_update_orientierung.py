#!/usr/bin/env python3
"""Stunden-Update Orientierung fuer das Uffbasse-Warnnetz.

Regel (Klaus, 13.12.2026 20:25-20:45 CET, nach dem Fehler 20:30 Uhr):
Das stuendliche Update um :55 geht in ALLE eigenen Gruppen/Kanaele,
aber NIEMALS generisch und NIEMALS mit fremden Regionen.

Orientierung, damit der Fehler nicht wieder passiert:
1. Soll-Liste = Community-/Gesamtpaket-Liste aller eigenen Ziele.
   Keine Gruppe / keinen Kanal verfehlen (Stand 19.12.2026,
   Fix Routing: 189 oeffentliche Stunden-Ziele + 1 intern;
   143 bisher + 46 Blitzer-Regionalziele der Batches 16.12.2026).
   Soll-Liste IMMER frisch aus dem State-Inventar erzeugen
   (telegram_city_groups + telegram_own_channels), NIEMALS aus
   einem alten Snapshot/einer Vorlauf-Soll-Liste kopieren.
   Ausnahmen nur: Hauptquartier (reines Verzeichnis),
   OePNV-Ticker (28 Regionalticker inkl. OePNV.Muenster +
   OePNV.Zentrale, eigener Takt), Bahn.Ticker (eigener
   5-Minuten-Takt), FlixBus/FlixTrain.Ticker, RheinMain.Aktuell (nur
   Grosslagen-Kopplung), Talk with the Bot (Austausch, keine
   Sichtungen), Community Chat (Austausch, keine Blitzer-/Stau-
   Meldungen, Klaus 28.12.2026 23:17 CET), Plauder-Info (nur
   Promo), internes Ziel
   (eigenes internes Stunden-Update, nie oeffentlich nennen/
   verlinken, kein Uffbasse-Branding), fremde/Phase-out-Gruppen.
   KEINE Ausnahme verknuepfte Kanaele (Klaus 14.12.2026 21:52):
   BlitzerBerlin und Uffbasse.Wiesbaden/Mainz bekommen ihr
   eigenes regionales Stunden-Update direkt in den Kanal;
   Auto-Forward in die verknuepfte Gruppe ist dort Kanal-Kopie,
   kein Grund, den Kanal leer zu lassen.
   Neue eigene Chats ab Einrichtung automatisch aufnehmen.
   Dresden, Karlsruhe, Freiburg, Magdeburg, Rostock, Muenster und
   Chemnitz gehoeren ausdruecklich dazu (wurden am 13.12. vergessen).
2. Vor jedem :55-Update ALLE faelligen Quellen/APIs frisch pruefen
   (siehe QUELLEN_APIS unten), nicht nur Rock Antenne + blitzer.de:
   Autobahn-API, ADAC, NINA/KATWARN, DWD, UWZ, Bright Sky/Feldberg,
   LBM RLP, planet/FFH, Bahn/Transitous, Mobilithek offen, offene
   Verkehrsdaten, RSS Polizei/Feuerwehr, InfraNode, Bonn, AT/CH-Transit,
   RMV/Feuerwehr, Verkehrskameras (nur Schatten), openblitzer (Fest,
   Schatten/Live-Regel), Hashtag-Suche, IG/FB/Telegram-Quellen,
   Polizei-Presse/Ankuendigungen, Anhaenger-Register.
   Je Quelle Beweis (Abrufzeit Europe/Berlin, Methode, Zahlen, neu/
   Bestand/Dublette/Fehler). Watermark nur bei erfolgreichem Read;
   Timeout/429 = Faelligkeit bleibt, naechster Lauf holt nach,
   Luecke ehrlich nennen, nie Ruhe behaupten. blitzer.de und
   FFH/planet werden oeffentlich nie als Quelle genannt.
3. Meldungen streng regional je Ziel zuordnen:
   Stadt / Kreis / Region / Bundesland / Autobahn / Europa.
   Nur Meldungen aus dem eigenen Gebiet des jeweiligen Chats.
   Kein Europa-/Bundesweit-Buendel in Stadt-/Regionalchats kopieren.
4. Feste Korrekturen aus dem Fehler vom 13.12.2026 20:30 Uhr:
   - Mainz ist Rheinland-Pfalz, NICHT Hessen.
   - Grenzraum (16.12.2026): Elsass/Grand Est und Holland/Niederlande
     NICHT mehr nur Blitzer.Europa, sondern primaer ins geografisch
     passende deutsche Grenzziel (siehe ROUTING_GRENZRAUM unten),
     Europa nur zusaetzlich Transit/gravierend. Nie in fremde
     Stadt-/Regionalchats ohne Grenzbezug.
   - Blitzer.Wien = nur Wien & Umland / Oesterreich, niemals
     Elsass, Holland oder sonstige Europa-/Transit-Meldungen.
   - Keine unsplit-Bundles: Multi-Region-Meldungen je Ziel splitten,
     Buendel je Ziel aus derselben Liste erzeugen, Dedup je Ziel
     (60 Min., Bestand 120 Min. nur bei neuer Meldung), ein Ziel
     darf eine Meldung nicht auslassen, weil ein anderes sie hatte.
   - Grenzraum zweisprachig Deutsch + Landessprache mit Flagge,
     Ortsnamen original (AT/CH/LI Deutsch, FR Franzoesisch,
     NL Niederlaendisch, BE NL/FR nach Ort, LU DE/FR, PL Polnisch,
     DK Daenisch, CZ Tschechisch, HU Ungarisch, SK Slowakisch,
     IT Italienisch Suedtirol).
   - Phase-out alte Berlin-Gruppe (@Blitzer_Berlin) parallel nur bis
     einschliesslich 11.01.2027 mit Umzugs-Link zu Blitzer030/
     BlitzerBerlin, ab 12.01.2027 dort nicht mehr posten, nur Quelle.
     Kein Stunden-Update dorthin (fremd_phaseout), eigenes Ziel ist
     Berlin-Potsdam-Umland/Blitzer030 + Kanal BlitzerBerlin.
5. "Keine neue Meldung letzte Stunde" nur nach frischem Check
   ALLER fuer dieses Gebiet faelligen Quellen/APIs (mindestens
   Rock Antenne + blitzer.de + Autobahn-API bei Autobahnbezug +
   ADAC/NINA/DWD/UWZ/LBM/planet/RSS je Gebiet und Takt).
   Sonst ehrlich die Luecke nennen statt Ruhe zu behaupten.
6. Dedup Stunde+Chat. Als Uebersicht kennzeichnen.
7. Fehler sofort loeschen, regional korrigieren und sich in den
   betroffenen Gruppen ehrlich entschuldigen (Schuld liegt bei
   Flöckchen, nicht bei den Usern).
8. Orte nie raten; Kennzeichen verpixeln; keine Secrets, keine
   State-/Seen-Dateien, keine geheimen Chat-IDs in diesem Skript.
9. Zielgenauer Nachweis (Klaus, 14.12.2026): Nach jedem :55-Lauf
   alle Ziele der aktuellen Zielliste mit Ziel, Region, frisch
   geprueften Quellen samt Status/Zeit und Ergebnis abgleichen
   (stunden_update_nachweis.py), Abschnitt je Lauf ins sichtbare
   Pruefprotokoll, Summen = Gesamtzahl. Fehlende Ziele, Dubletten,
   Regionsfehler und Quellenausfaelle als Luecken benennen; keine
   Region als leer werten, wenn faellige Quellen nicht frisch
   erfolgreich geprueft wurden. Vollstaendigkeit nur nach
   vollstaendiger Pruefung melden; offene Luecken in Folgelaeufen
   weiter nennen, bis geschlossen. Bilanz an Klaus Main+WhatsApp+
   Telegram genau einmal je Kanal.

Dieses Skript postet nichts. Es prueft nur Zuordnungen und gibt
die Regeln aus; Routing-/Posting-Entscheidung trifft der Monitor.
5. Marker (Klaus, 14.12.2026 22:06/22:07 CET): Blitzer 📷,
   Polizeikontrolle 👮, Rotlichtkontrolle 👮🚨 (derselbe Polizeimann
   + rote Warnsirene, nie 📷/🔴 allein), Warnung ⚠️, Sperrung 🚧,
   akute Warnmeldung zusaetzlich 🚨 (🚨⚠️ Geisterfahrer,
   🚨🚧 Vollsperrung/Unfall mit Sperrung/akute Gefahr).
   Sammelmeldung mit Rotlicht/Kontrollen + Blitzern: erst
   👮🚨/👮, Absatz (Leerzeile), darunter 📷.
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
    "oebb_ticker": "eigener 5-Minuten-Takt (Oesterreich, oebb_verspaetungen.py)",
    "sbb_ticker": "eigener 5-Minuten-Takt (Schweiz, sbb_verspaetungen.py), NIE Blitzer-Ziel (Klaus 23.12.2026 15:16, NRW-Blitzer im SBB.Ticker)",
    "plauder_info": "nur Promo",
    "ukraine_geheim": "eigenes internes Stunden-Update, nie oeffentlich nennen/verlinken, kein Uffbasse-Branding, jede Meldung mit Laenderflagge des Meldungslandes (Klaus 27.12.2026)",
    "fremd_phaseout": "fremde/Phase-out-Gruppe",
    "flixbus_ticker": "eigener Ticker, kein Stunden-Update",
    "rheinmain_aktuell": "nur Grosslagen-Kopplung, kein Stunden-Update",
    "talk_with_the_bot": "Austausch, keine Sichtungen, kein Stunden-Update",
    "community_chat": "Austausch, keine Blitzer-/Stau-Meldungen, kein Stunden-Update (Klaus 28.12.2026 23:17 CET)",
    # KEINE Ausnahme: verknuepfte Kanaele BlitzerBerlin und
    # Uffbasse.Wiesbaden/Mainz bekommen eigenes Stunden-Update
    # direkt in den Kanal (Klaus 14.12.2026 21:52).
}

# Am 13.12.2026 vergessene eigene Ziele - ausdruecklich Soll.
NICHT_VERFEHLEN = [
    "Dresden-Sächsische Schweiz-Freiberg", "Karlsruhe-Baden-Baden-Haguenau", "Freiburg-Lörrach-Basel-Colmar-Mulhouse",
    "Magdeburg-Altmark-Salzland", "Rostock-Mittleres Mecklenburg", "Münster-Münsterland-Warendorf",
    "Chemnitz-Plauen-Vogtland-Erzgebirge", "Paderborn-Hochstift-Lippe", "Schwerin-Westmecklenburg-Parchim",
    "Trier-Eifel-Mosel-Hunsrück-Luxemburg-Belgien", "Main-Taunus-Kreis", "Rheingau-Taunus-Kreis",
    "Oberhausen-Bottrop-Mülheim", "Pforzheim-Nordschwarzwald", "Bremerhaven-Cuxhaven-Bremervörde",
    "Cottbus-Lausitz", "Kaiserslautern-Westpfalz", "Fulda-Vogelsberg",
    "Bayreuth-Bamberg-Hof", "Rosenheim-Chiemgau-Kufstein", "Witten-Hagen-Märkischer Kreis",
    "Freilassing-Salzburg", "Ludwigsburg", "Villingen-Schwenningen",
    "Minden", "Neumünster", "Göttingen-Nordhessen",
    "Bonn-Rhein-Sieg-Ahrweiler-Euskirchen", "Köln-Rhein-Erft-Bergisch Gladbach-Leverkusen", "Bergisches Städtedreieck",
    "Herne-Recklinghausen", "Bochum-Gelsenkirchen-Ennepe-Ruhr", "Düsseldorf-Neuss-Mettmann",
    "Duisburg-Moers-Kleve-Arnhem", "Nürnberg-Fürth-Erlangen", "Braunschweig-Wolfsburg-Salzgitter",
    "Hannover-Hildesheim", "Würzburg-Schweinfurt-Main-Tauber", "Kempten-Allgäu-Kleinwalsertal",
    "Landshut-Niederbayern", "Passau-Niederbayern-Braunau-Mühlviertel", "Dortmund-Kreis Unna",
    "Offenburg-Ortenau-Kehl-Strassburg", "Thüringen-Kyffhäuser", "Koblenz-Mayen-Koblenz-Neuwied",
    "Mittelhessen", "Siegen-Wittgenstein-Olpe", "Osnabrück-Emsland-Emmen-Groningen",
    "Oldenburger Münsterland", "Sangerhausen-Südharz", "Neuruppin-Prignitz",
    "Grafschaft Bentheim-Enschede-Hengelo", "Bielefeld-Gütersloh", "Schwarzwald-Freudenstadt",
    "Harz", "Coburg-Oberfranken-Südthüringen", "Burghausen-Mühldorf-Altötting-Hochburg-Ach",
    "Lüneburg-Heide", "Saarbrücken-Saarland-Metz", "Rheine-Steinfurt-Enschede",
    "Wilhelmshaven-Ostfriesland-Groningen", "Mönchengladbach-Viersen-Heinsberg-Venlo", "Krefeld-Viersen",
    "Biberach-Oberschwaben", "Arnsberg-Hochsauerland-Winterberg", "Aalen",
    "Göppingen", "Berlin-Potsdam-Umland", "Frankfurt (Oder)-Oderland-Slubice",
    "Neubrandenburg-Mecklenburgische Seenplatte", "Greifswald-Vorpommern-Rügen", "Dessau-Anhalt-Wittenberg",
    "Görlitz-Oberlausitz-Zgorzelec", "Leipzig-Borna-Torgau-Altenburg", "Halle-Saalekreis-Burgenland",
    "Garmisch-Tirol-Südtirol", "Augsburg-Bayerisch-Schwaben-Donau-Ries", "Regensburg-Oberpfalz-Cham",
    "Kiel-Rendsburg-Eckernförde-Plön", "Brandenburg-Uckermark", "Bremen-Umland-Rotenburg",
    "Tübingen-Reutlingen-Zollernalb", "Speyer-Frankenthal-Ludwigshafen", "Mannheim-Heidelberg-Rhein-Neckar",
    "Rhein-Nahe-Rheinhessen", "Stuttgart-Umland-Esslingen", "München-Umland",
    "Ingolstadt-Altmühl", "Aachen-Eifel-Maastricht-Lüttich", "Flensburg-Schleswig-Dänemark",
    "Bodensee-Vorarlberg", "Nordfriesland-Dithmarschen",
]

# OePNV-Unterticker (Ausnahme Stunden-Update, eigener 15-Min-Takt,
# oepnv_regional.py REGIONS). Stand 19.12.2026: 28 Regionalticker
# inkl. OePNV.Muenster (16.12.2026) + Zentrale + Bahn + FlixBus.
# Seit 24.12.2026 (Klaus 22:07 CET) nur noch 3 eigene OePNV-Ticker-
# Chats; Halle/Duesseldorf/Freiburg/Koeln-Bonn wie Stuttgart/Wien
# city-only in Blitzer.<Stadt> & OePNV (25 Stadt-nur-Regionen).
OEPNV_TICKER = [
    "ÖPNV.Zentrale", "🇩🇪 Bahn.Ticker", "🇦🇹 ÖBB.Ticker", "🇨🇭 SBB.Ticker", "ÖPNV.Rhein-Neckar",
    "ÖPNV.Rhein-Main", "ÖPNV.Ruhrgebiet", "FlixBus/FlixTrain.Ticker",
]


# HARTE SPERRE (Klaus 23.12.2026 15:16/15:18): Ticker-Chat-IDs aus State
# (Bahn/OeBB/SBB/OePNV 28/Zentrale/Hauptquartier/FlixBus) sind NIE
# Blitzer-/Stunden-Update-Ziel. Vor jedem Posten Soll-Liste dagegen
# pruefen; Treffer = Lauf stoppen, Ziel entfernen, Klaus melden.
# KEIN Fallback auf Vorlauf-Soll-Listen (Ursache NRW im SBB.Ticker +
# Unterfranken in Kufstein + Freiburg in Bernkastel-Wittlich 23.12.):
# Soll nur frisch aus State-Inventar, Live-Titel muss zum Soll-Namen
# passen, sonst nicht posten.
def ticker_sperre_pruefen(soll_chat_ids, ticker_chat_ids):
    treffer = sorted(set(soll_chat_ids) & set(ticker_chat_ids))
    assert not treffer, f"Ticker-Chat in Blitzer-Soll: {treffer}"
    return True

# Neue eigene Blitzer-Ziele 15.12.2026, Stunden-Update regional.
NEUE_BLITZER_ZIELE_2026_12_15 = {
    "Blitzer.Main-Taunus-Kreis": "Main-Taunus-Kreis: Hofheim, Eschborn, Bad Soden, Hattersheim, Flörsheim, Kelkheim, Kriftel, Liederbach, Schwalbach, Sulzbach, Eppstein, Hochheim; A66/A3/A671 B8/B40/B455",
    "Blitzer.Rheingau-Taunus-Kreis": "Rheingau-Taunus-Kreis: Bad Schwalbach, Eltville, Geisenheim, Idstein, Lorch, Oestrich-Winkel, Rüdesheim, Taunusstein, Walluf; A3/A66 B42/B54/B260/B417",
    "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV": "Duesseldorf, Neuss & Rhein-Kreis Neuss (Meerbusch, Kaarst, Dormagen, Grevenbroich); A44/A46/A52/A57/A59/A540, NRW",
    "Blitzer.Düren": "Kreis Dueren: Dueren, Juelich, Linnich, Kreuzau, Noervenich, Aldenhoven, Inden, Langerwehe, Merzenich, Niederzier, Titz, Vettweiss, Heimbach, Huertgenwald; A4/A44 B56/B264, NRW (ex OePNV.Koeln-Bonn, Klaus 24.12.2026)",
    "Blitzer.Wesel": "Kreis Wesel ohne Moers (Moers bleibt Duisburg-Moers): Wesel, Dinslaken, Voerde, Huenxe, Hamminkeln, Schermbeck, Kamp-Lintfort, Neukirchen-Vluyn, Rheinberg, Sonsbeck, Xanten, Alpen; A3/A40/A42/A57 B8/B58, NRW (ex OePNV.Duesseldorf)",
    "Blitzer.Kulmbach": "Landkreis Kulmbach: Kulmbach, Stadtsteinach, Thurnau, Neudrossenfeld, Mainleus, Wirsberg, Marktleugast, Presseck, Kasendorf, Trebgast; A70 B85/B289/B303, Bayern (ex OePNV.Halle)",
    "Blitzer.Günzburg": "Landkreis Guenzburg: Guenzburg, Burgau, Ichenhausen, Krumbach, Thannhausen, Leipheim, Jettingen-Scheppach, Koetz, Offingen; A8 B10/B16/B300, Bayern (ex OePNV.Freiburg)",
    "Blitzer.Duisburg-Moers-Kleve-Arnhem": "Duisburg, Moers, Kreis Wesel & Kreis Kleve (Kleve, Geldern, Goch, Emmerich, Kevelaer, Rees, Straelen) + Arnhem/Doetinchem/Nijmegen/Venlo NL Grenzraum zweisprachig DE/NL; A3/A40/A42/A57/A59, NRW/NL",
    "Blitzer.Köln-Rhein-Erft-Bergisch Gladbach-Leverkusen": "Koeln, Rhein-Erft-Kreis & Bergisch Gladbach/Rheinisch-Bergischer Kreis (Overath, Roesrath, Burscheid, Leichlingen); A1/A3/A4/A57/A59/A61, NRW",
    "Blitzer.Hannover-Hildesheim": "Hannover + Region Hannover inkl. Langenhagen, Hildesheim, Celle, Schaumburg, Hameln-Pyrmont & Nienburg/Weser; A2/A7/A37/A352 B1/B3/B6/B65/B83/B214/B217/B442, Niedersachsen. Peine/Landkreis Peine BEIDE Ziele Hannover + Braunschweig-Wolfsburg-Salzgitter, Landkreis Gifhorn komplett Braunschweig; Verden bei Bremen-Umland",
    "Blitzer.Bergisches Städtedreieck": "Wuppertal, Remscheid & Solingen; A1/A43/A46, NRW (Bergisch Gladbach laeuft ueber Koeln-Rhein-Erft-Bergisch Gladbach)",
    "Blitzer.Nürnberg-Fürth-Erlangen": "Nuernberg, Fuerth & Erlangen inkl. Landkreise Fuerth/Erlangen-Hoechstadt; A3/A6/A9/A73, Bayern",
    "Blitzer.Bayreuth-Bamberg-Hof": "Bayreuth, Bamberg & Hof inkl. Landkreise + Fichtelgebirge (Pegnitz, Hollfeld, Hallstadt, Hirschaid, Marktredwitz, Selb, Wunsiedel); A9/A70/A72/A73/A93 B2/B4/B22/B85/B303, Bayern",
    "Blitzer.Witten-Hagen-Märkischer Kreis": "Witten, Hagen & Maerkischer Kreis (Ennepe-Ruhr-Kreis gehoert zu Bochum-Gelsenkirchen-Ennepe-Ruhr) (Iserlohn, Luedenscheid, Menden, Hemer, Altena, Plettenberg, Werdohl, Meinerzhagen/Valbert, Halver, Kierspe, Schalksmuehle, Herscheid, Neuenrade, Balve, Nachrodt-Wiblingwerde); A1/A43/A44/A45/A46/A445, NRW",
        "Blitzer.Ludwigsburg": "Ludwigsburg & Landkreis Ludwigsburg (Bietigheim-Bissingen, Kornwestheim, Ditzingen, Gerlingen, Vaihingen an der Enz, Marbach, Besigheim); A81 B10/B27, Baden-Wuerttemberg",
    "Blitzer.Villingen-Schwenningen": "Villingen-Schwenningen & Schwarzwald-Baar-Kreis (Donaueschingen, Bad Duerrheim, St. Georgen, Koenigsfeld, Blumberg, Huefingen); A81 B27/B33/B523, Baden-Wuerttemberg",
    "Blitzer.Minden": "Minden & Kreis Minden-Luebbecke (Porta Westfalica, Bad Oeynhausen, Luebbecke, Espelkamp, Petershagen, Rahden); A2/A30 B61/B65/B239, NRW",
    "Blitzer.Neumünster": "Neumuenster & Umgebung (Bordesholm, Nortorf, Bad Bramstedt, Boostedt, Wasbek, Rickling); A7/A215 B205/B430, Schleswig-Holstein",
    "Blitzer.Freilassing-Salzburg": "Freilassing, Berchtesgadener Land (Bad Reichenhall, Berchtesgaden, Laufen) + Salzburg Stadt/Land AT (Flachgau, Hallein/Tennengau, Oberndorf, Pongau/Pinzgau-Grenzorte); A8/A10-AT B20/B21/B304/B305, Bayern/AT. Abgrenzung Rosenheim-Chiemgau, Wien eigenes Ziel",
    "Blitzer.Herne-Recklinghausen": "Herne, Recklinghausen & Kreis Recklinghausen (Castrop-Rauxel, Marl, Dorsten, Gladbeck, Herten, Datteln, Waltrop); A2/A42/A43/A52, NRW",
    "Blitzer.Bochum-Gelsenkirchen-Ennepe-Ruhr": "Bochum, Gelsenkirchen & Ennepe-Ruhr-Kreis (Hattingen, Sprockhoevel, Wetter/Ruhr, Herdecke, Schwelm, Gevelsberg, Ennepetal, Breckerfeld) inkl. Wattenscheid; A2/A40/A42/A43/A44/A45/A46/A52 B226/B234, NRW",
    "Blitzer.Oberhausen-Bottrop-Mülheim": "Oberhausen, Bottrop & Muelheim an der Ruhr; A2/A3/A40/A42/A516, NRW",
    "Blitzer.Braunschweig-Wolfsburg-Salzgitter": "Braunschweig, Wolfsburg, Salzgitter, Landkreis Gifhorn komplett, Peine, Helmstedt, Landkreis Wolfenbuettel & Landkreis Goslar (Goslar, Bad Harzburg, Clausthal-Zellerfeld, Langelsheim, Liebenburg, Seesen; Goslar/Harz-Grenzorte uebergreifend Blitzer.Harz; Peine BEIDE Ziele hier + Hannover-Hildesheim); A2/A36/A39/A391/A395 B4/B6/B82/B188/B248, Niedersachsen",
    "Blitzer.Würzburg-Schweinfurt-Main-Tauber": "Wuerzburg, Schweinfurt, Main-Tauber-Kreis (Tauberbischofsheim, Wertheim, Bad Mergentheim) & Neckar-Odenwald-Kreis (Mosbach, Buchen, Wallduern, Osterburken); Heilbronn Grenzorte uebergreifend; A3/A7/A70/A71/A81, Bayern/BW",
    "Blitzer.Kempten-Allgäu-Kleinwalsertal": "Kempten, Allgaeu/Oberallgaeu & Kleinwalsertal AT (Immenstadt, Sonthofen, Oberstdorf, Mittelberg/Riezlern/Hirschegg/Baad, Jungholz/Tannheimer Tal/Ausserfern-Reutte Grenzorte AT); A7 B12/B19/B309 L201, Bayern/Oesterreich",
    "Blitzer.Dortmund-Kreis Unna": "Dortmund & Kreis Unna inkl. Luenen (Unna, Kamen, Bergkamen, Schwerte, Holzwickede, Froendenberg, Selm, Werne, Boenen); A1/A2/A40/A44/A45, NRW",
    "Blitzer.Burghausen-Mühldorf-Altötting-Hochburg-Ach": "Burghausen, Altoetting, Muehldorf am Inn, Waldkraiburg, Neuoetting, Toeging + Hochburg-Ach/Ach, Ostermiething, Braunau-West AT Grenzorte; Braunau/Innviertel primaer Passau; A94 B12/B20/B299, Bayern/AT",
    "Blitzer.Lüneburg-Heide": "Lüneburg, Lüneburger Heide, Uelzen, Lüchow-Dannenberg; A39/A7 B4/B71/B191/B209/B216, Niedersachsen. Celle bei Hannover",
    "Blitzer.Saarbrücken-Saarland-Metz": "Saarbrücken & Saarland + Grand Est Metz/Forbach/Thionville/Moselle FR; Nancy/Meurthe-et-Moselle Grenzorte uebergreifend Trier, Verdun/Reims nur Transit/Europa; zweisprachig DE/FR; A1/A6/A8/A31/A62",
    "Blitzer.Bodensee-Vorarlberg": "Konstanz, Friedrichshafen, Ravensburg/Bodenseekreis, Lindau, Singen, Waldshut-Ost (Waldshut-Tiengen, Jestetten, Klettgau, Stuehlingen, Bonndorf) + Vorarlberg AT (Bregenz, Dornbirn, Hohenems, Feldkirch, Bludenz, Bregenzerwald, Montafon, Arlberg-West), Liechtenstein LI, St. Gallen CH, Schaffhausen CH; Waldshut-West bei Freiburg",
    "Blitzer.Nordfriesland-Dithmarschen": "Husum, Sylt, Föhr, Amrum, Heide, Brunsbüttel, Itzehoe/Steinburg; A23 B5/B199/B200/B203/B204",
    "Blitzer.Rheine-Steinfurt-Enschede": "Rheine & Kreis Steinfurt (Emsdetten, Neuenkirchen, Wettringen, Hoerstel, Salzbergen, Ochtrup) + Enschede/Oldenzaal NL Grenzraum zweisprachig DE/NL; A1/A30/A31 B54/B70/B481, NRW/NL",
    "Blitzer.Berlin-Potsdam-Umland": "NUR Berlin, Potsdam und direkt angrenzende Gemeinden/A10-Umfeld (Klaus 16.12.2026: Berlin nur Berlin); Oranienburg/Oberhavel NICHT hierher (noerdlich A10, lokal Blitzer.Oranienburg + Brandenburg-Uckermark), nur A10-Abschnitt/Grenzorte mit Berlin-Bezug; KEINE Brandenburg-/Uckermark-Meldungen (Prenzlau, Schwedt, Angermuende, Templin, A11 Kreuz Uckermark) in Berlin-Ziele, die nur Brandenburg-Uckermark; Cottbus/Frankfurt Oder/Neuruppin eigene Ziele",
    "Blitzer.Frankfurt (Oder)-Oderland-Slubice": "Frankfurt Oder, Maerkisch-Oderland-Ost, Oder-Spree-Ost, Eisenhuettenstadt, Seelow, Schwedt-Grenzorte + Slubice PL Grenzraum zweisprachig DE/PL; A12 B1/B5/B87/B112, PL A2/DK31",
    "Blitzer.Cottbus-Lausitz": "Cottbus, Spree-Neisse, Oberspreewald-Lausitz, Elbe-Elster, Dahme-Spreewald-Sued; A13/A15",
    "Blitzer.Neubrandenburg-Mecklenburgische Seenplatte": "Neubrandenburg, Seenplatte, Waren, Neustrelitz, Demmin; A19/A20",
    "Blitzer.Greifswald-Vorpommern-Rügen": "Greifswald, Vorpommern-Greifswald, Vorpommern-Ruegen, Stralsund, Ruegen, Usedom; A20. Mecklenburg grobkoerniger",
    "Blitzer.Dessau-Anhalt-Wittenberg": "Dessau-Rosslau, Anhalt-Bitterfeld, Lutherstadt Wittenberg + Landkreis Wittenberg; A9/A14",
    "Blitzer.Görlitz-Oberlausitz-Zgorzelec": "Goerlitz, Bautzen, Oberlausitz, Zittau, Loebau, Weisswasser, Hoyerswerda + Zgorzelec PL Grenzraum zweisprachig DE/PL; A4/A4-PL",
    "Blitzer.Neuruppin-Prignitz": "Neuruppin, Ostprignitz-Ruppin, Prignitz, Wittstock, Kyritz, Pritzwalk, Perleberg, Wittenberge; A19/A24",
    "Blitzer.Rostock-Mittleres Mecklenburg": "Rostock, Landkreis Rostock, Guestrow, Bad Doberan; A19/A20",
    "Blitzer.Schwerin-Westmecklenburg-Parchim": "Schwerin, Nordwestmecklenburg, Wismar, Ludwigslust-Parchim (Ludwigslust, Parchim, Hagenow, Boizenburg); A14/A20/A24",
    "Blitzer.Leipzig-Borna-Torgau-Altenburg": "Leipzig, Landkreis Leipzig/Borna, Nordsachsen/Torgau & Altenburger Land (Altenburg, Schmoelln, Goessnitz, Meuselwitz); Halle getrennt",
    "Blitzer.Halle-Saalekreis-Burgenland": "Halle Saale, Saalekreis & Burgenlandkreis (Naumburg, Zeitz, Weissenfels); Leipzig getrennt",
    "Blitzer.Kaiserslautern-Westpfalz": "Kaiserslautern, Landstuhl, Ramstein-Miesenbach, Kusel, Donnersbergkreis, Suedwestpfalz/Pirmasens/Zweibruecken",
    "Blitzer.Speyer-Frankenthal-Ludwigshafen": "Vorderpfalz Speyer, Frankenthal, Ludwigshafen, Rhein-Pfalz-Kreis, Bad Duerkheim, Neustadt, Landau, Suedliche Weinstrasse, Germersheim; Spiegel Mannheim<->Ludwigshafen, Worms<->Frankenthal, Suedliche Weinstrasse (Landau, Bad Bergzabern, Edenkoben, Annweiler, Herxheim, Kandel) primaer hier + Spiegel Karlsruhe-Baden-Baden-Haguenau und umgekehrt Karlsruhe/Baden-Baden-Grenzorte hierher, Dedup je Ziel, Worms/Alzey-Worms bleibt Rheinhessen",
    "Blitzer.Mannheim-Heidelberg-Rhein-Neckar": "Mannheim, Heidelberg, Rhein-Neckar-Kreis; Spiegel Ludwigshafen<->Mannheim",
    "Blitzer.Rhein-Nahe-Rheinhessen": "Worms Stadt, Landkreis Alzey-Worms, Mainz-Bingen, Bad Kreuznach, Idar-Oberstein, Birkenfeld; Spiegel Worms<->Frankenthal, Worms bleibt Rheinhessen",
    "Blitzer.Koblenz-Mayen-Koblenz-Neuwied": "Koblenz, Mayen-Koblenz, Cochem-Zell, Neuwied, Linz, Bad Hoenningen, Dierdorf, Puderbach; fliessender Uebergang",
    "Blitzer.Aachen-Eifel-Maastricht-Lüttich": "Aachen, Staedteregion inkl. Monschau, Eifel, West-Kreis Dueren + Maastricht/Heerlen/Sittard NL + Luettich BE Grenzraum zweisprachig DE/NL bzw. DE/FR, Eupen/noerdliches Ostbelgien Grenzorte uebergreifend Trier, Heinsberg-Grenzorte uebergreifend Moenchengladbach; Ost-Dueren zu Koeln",
    "Blitzer.Bonn-Rhein-Sieg-Ahrweiler-Euskirchen": "Bonn, Rhein-Sieg, Ahrweiler, Kreis Euskirchen; Zuelpich/Weilerswist Grenzorte Aachen/Koeln",
    "Blitzer.Regensburg-Oberpfalz-Cham": "Regensburg, Oberpfalz Amberg/Weiden/Schwandorf/Neumarkt & Landkreis Cham aufgeteilt West/Cham/Roding hier, Ost/Furth im Wald/Waldmuenchen CZ-Grenzraum zweisprachig DE/CS; Passau Abgrenzung; Waldviertel AT nur Transit Passau/Europa",
    "Blitzer.Pforzheim-Nordschwarzwald": "Pforzheim, Enzkreis, Calw, Nordschwarzwald",
    "Blitzer.Stuttgart-Umland-Esslingen": "Stuttgart, Rems-Murr, Boeblingen, Esslingen/Landkreis Esslingen; Ludwigsburg eigenes Ziel",
    "Blitzer.Muenchen-Umland": "Muenchen, Landkreis Muenchen, Freising, Erding, Ebersberg, Starnberg, Fuerstenfeldbruck, Dachau, Bad Toelz",
    "Blitzer.Ingolstadt-Altmuehl": "Ingolstadt, Eichstaett, Neuburg-Schrobenhausen, Pfaffenhofen, Altmuehltal; Donau-Ries-Grenzorte uebergreifend, primaer Augsburg",
    "Blitzer.Passau-Niederbayern-Braunau-Mühlviertel": "Passau, Pocking, Vilshofen, Freyung-Grafenau-Grenzorte, Regen-Grenzorte + Deggendorf nur regional zusaetzlich (lokal Blitzer.Deggendorf, Waldorte Blitzer.Bayerischer Wald) + Bezirk Braunau/Innviertel AT (Braunau, Ried, Schaerding, Simbach Grenzorte) + Muehlviertel-Grenzachse AT (Rohrbach, Aigen-Schlaegl, Kollerschlag, Julbach); Waldviertel Transit Europa; A3/A8-AT B8/B12/B85/B388, Bayern/AT",
    "Blitzer.Landshut-Niederbayern": "Landshut, Dingolfing-Landau, Rottal-Inn; West-Niederbayern",
    "Blitzer.Rosenheim-Chiemgau-Kufstein": "Rosenheim, Chiemgau, Traunstein + Bezirk Kufstein AT (Kufstein, Woergl, Kitzbuehel-/Saalfelden-Pinzgau-Grenzorte) primaer hier; Garmisch-Tirol westlich, Freilassing-Salzburg oestlich",
    "Blitzer.Coburg-Oberfranken-Südthüringen": "Coburg, Kronach, Lichtenfels & Suedthueringen (Suhl, Sonneberg, Hildburghausen, Schmalkalden-Meiningen); Bayreuth-Bamberg-Hof Abgrenzung",
    "Blitzer.Biberach-Oberschwaben": "Landkreis Biberach/Oberschwaben (Biberach an der Riss, Laupheim, Riedlingen, Ochsenhausen, Bad Buchau, Bad Schussenried, Erolzheim) + Memmingen/Unterallgaeu-Grenzorte uebergreifend; A7/A96 B30/B312/B465, BW; Dorsten bei Herne-Recklinghausen",
    "Blitzer.Arnsberg-Hochsauerland-Winterberg": "Arnsberg, Hochsauerlandkreis & Winterberg (Meschede, Brilon, Sundern, Schmallenberg, Marsberg); A46 B7/B55/B229/B236/B480, NRW. Grenz-Sonderfall Winterberg: Meldungen rundum zusaetzlich in angrenzende Gebiete (Waldeck/Goettingen-Nordhessen, Siegen-Wittgenstein-Olpe) und umgekehrt",
    "Blitzer.Aalen": "Aalen & Ostalbkreis-Ost (Ellwangen, Bopfingen, Lorch, Neresheim); Schwaebisch Gmuend lokal eigenes Ziel, hier nur regional zusaetzlich; A7 B19/B29/B466, Baden-Wuerttemberg",
    "Blitzer.Limburg-Weilburg/Westerwald-Altenkirchen": "Limburg-Weilburg, Westerwald & Landkreis Altenkirchen (Altenkirchen, Betzdorf, Wissen, Kirchen/Sieg, Herdorf, Daaden, Hamm/Sieg, Flammersfeld, Horhausen, Weyerbusch); A3 B8/B49/B54/B62/B255/B414, Hessen/Rheinland-Pfalz",
    "Blitzer.Göttingen-Nordhessen": "Goettingen, Northeim, Eichsfeld, Warburg & Nordhessen/Kassel; Muehlhausen/Unstrut-Hainich primaer Thueringen-Kyffhaeuser, Eichsfeld-Grenzorte uebergreifend hier; A7/A38/A44/A49/A569",
    "Blitzer.Paderborn-Hochstift-Lippe": "Paderborn, Hochstift/Kreis Hoexter & Kreis Lippe (Detmold, Lemgo, Bad Salzuflen, Lage, Blomberg, Horn-Bad Meinberg) OHNE Warburg (Warburg bei Goettingen-Nordhessen); A2/A33/A44 B1/B64/B66/B68/B83/B239, NRW",
    "Blitzer.Grafschaft Bentheim-Enschede-Hengelo": "Nordhorn & Landkreis Grafschaft Bentheim (Bad Bentheim, Schuettorf, Neuenhaus, Emlichheim, Uelsen) + Enschede/Hengelo/Oldenzaal NL Grenzraum zweisprachig DE/NL; A30/A31 B213/B403/B481, Niedersachsen/NL",
    "Blitzer.Bielefeld-Gütersloh": "Bielefeld, Guetersloh & Kreis Guetersloh (Rheda-Wiedenbrueck, Rietberg, Verl, Harsewinkel); A2/A33 B61/B68, NRW",
    "Blitzer.Schwarzwald-Freudenstadt": "Freudenstadt & Landkreis Freudenstadt/Nordschwarzwald (Baiersbronn, Horb, Dornstetten, Alpirsbach); B28/B294/B462/B500, Baden-Wuerttemberg",
    "Blitzer.Harz": "Harz Ober/West/Ost/Nord (Goslar, Clausthal-Zellerfeld, Osterode, Bad Harzburg, Wernigerode, Quedlinburg, Blankenburg, Thale, Braunlage, St. Andreasberg, Hahnenklee, Torfhaus/Brocken); Landkreis Goslar primaer Braunschweig-Wolfsburg-Salzgitter, Goslar/Harz-Grenzorte uebergreifend hier; B4/B6/B27/B81/B242, Niedersachsen/Sachsen-Anhalt/Thueringen",
    "Blitzer.Freiburg-Lörrach-Basel-Colmar-Mulhouse": "Freiburg, Breisgau-Hochschwarzwald, Landkreis Loerrach, Waldshut-West + Basel-Stadt/Basel-Landschaft CH + Grand Est Colmar/Mulhouse/Haut-Rhin-Sued FR zweisprachig DE/FR; Haguenau bei Karlsruhe, Strassburg bei Offenburg, Waldshut-Ost bei Bodensee",
    "Blitzer.Thüringen-Kyffhäuser": "Thueringen inkl. Kyffhaeuser, Muehlhausen/Thueringen & Unstrut-Hainich-Kreis + Gera; Eichsfeld-Grenzorte uebergreifend Goettingen-Nordhessen, Suedthueringen bei Coburg, Altenburger Land bei Leipzig",
    "Blitzer.Chemnitz-Plauen-Vogtland-Erzgebirge": "Chemnitz, Plauen, Vogtland, Zwickau, Erzgebirge & Mittelsachsen-West (Doebeln, Mittweida, Hainichen, Frankenberg) + CZ-Grenzraum Karlovy Vary/Cheb-Grenzorte zweisprachig DE/CS wo passend; Freiberg bei Dresden, Grenzorte uebergreifend",
    "Blitzer.Sangerhausen-Südharz": "Sangerhausen, Mansfeld-Suedharz & Suedharz (Eisleben, Hettstedt, Stolberg, Rossla, Kelbra, Querfurt); A38/A71 B80/B86/B180/B242, Sachsen-Anhalt",
    "Blitzer.Augsburg-Bayerisch-Schwaben-Donau-Ries": "Augsburg, Bayerisch-Schwaben & Donau-Ries (Donauwoerth, Noerdlingen, Rain, Harburg) primär hier, Ingolstadt Grenzorte uebergreifend; A8, Bayern",
    "Blitzer.Ulm-Alb-Donau": "Ulm, Neu-Ulm & Alb-Donau-Kreis (Ehingen, Blaubeuren, Laichingen, Langenau, Senden); A7/A8 B10/B19/B28/B30/B311, Baden-Wuerttemberg/Bayern",
    "Blitzer.Dresden-Sächsische Schweiz-Freiberg": "Dresden, Saechsische Schweiz, Osterzgebirge, Landkreis Meissen & Mittelsachsen-Ost/Freiberg + CZ-Grenzraum Decin/Usti-Grenzorte zweisprachig DE/CS wo passend; Doebeln/Mittweida bei Chemnitz, Grenzorte uebergreifend",
    "Blitzer.Lübeck-Ostholstein": "Luebeck & Kreis Ostholstein (Eutin, Neustadt/Holstein, Oldenburg/Holstein, Fehmarn, Bad Schwartau); A1/A20 B75/B76/B207/B432, Schleswig-Holstein",
    "Blitzer.Kiel-Rendsburg-Eckernförde-Plön": "Kiel, Kreis Rendsburg-Eckernfoerde & Kreis Ploen (Ploen, Preetz, Schoenberg, Luetjenburg); A7/A20/A21/A210/A215, Schleswig-Holstein",
    "Blitzer.Flensburg-Schleswig-Dänemark": "Flensburg, Kreis Schleswig-Flensburg + Daenemark DK Grenzraum Krusau/Padborg; A7 B5/B76/B77/B199/B200/B201, Schleswig-Holstein/DK",
    "Blitzer.Oldenburg-Ammerland": "Oldenburg & Landkreis Ammerland (Westerstede, Bad Zwischenahn, Rastede, Wiefelstede, Edewecht); A28/A29 B211/B401, Niedersachsen",
    "Blitzer.Münster-Münsterland-Warendorf": "Muenster, Muensterland & Kreis Warendorf (Warendorf, Ahlen, Beckum, Oelde, Telgte, Ostbevern, Sassenberg, Ennigerloh, Drensteinfurt, Everswinkel, Beelen, Wadersloh, Sendenhorst, Greven); A1/A43 B51/B54/B58/B64/B219/B235, NRW. Borken-Coesfeld und Rheine eigene Ziele",
    "Blitzer.Heilbronn-Hohenlohe": "Heilbronn & Hohenlohekreis (Neckarsulm, Bad Friedrichshall, Oehringen, Kuenzelsau, Neuenstein); A6/A81 B19/B27/B39/B293, Baden-Wuerttemberg",
    "Blitzer.Erfurt-Weimar-Jena": "Erfurt, Weimar & Jena (Apolda, Soemmerda, Arnstadt, Ilmenau, Eisenberg, Kahla); A4/A71 B7/B85/B87/B88, Thueringen",
    "Blitzer.Siegen-Wittgenstein-Olpe": "Siegen, Kreis Siegen-Wittgenstein & Kreis Olpe (Kreuztal, Netphen, Bad Berleburg, Olpe, Attendorn, Lennestadt); A4/A45 B54/B62/B236/B517, NRW. Grenz-Sonderfall: 15-km-Umkreis Hessen/RLP hier aufnehmen, Stadt-Siegen-Meldungen zusaetzlich Westerwald/Altenkirchen + Mittelhessen/Lahn-Dill",
    "Blitzer.Mittelhessen": "Mittelhessen: Giessen Stadt/Landkreis, Lahn-Dill-Kreis (Wetzlar, Dillenburg, Herborn, Haiger) & Marburg-Biedenkopf (Marburg, Biedenkopf, Stadtallendorf, Kirchhain); A3/A45/A480 B3/B49/B62/B255/B277, Hessen. B49 bis Wetzlar zusaetzlich Limburg-Ziel, Vogelsberg bei Fulda-Vogelsberg",
    "Blitzer.Fulda-Vogelsberg": "Fulda, Osthessen & Vogelsbergkreis (Lauterbach, Alsfeld, Schlitz, Homberg/Ohm, Huenfeld, Eichenzell); A7/A66 B27/B49/B62/B254/B275, Hessen",
    "Blitzer.Osnabrück-Emsland-Emmen-Groningen": "Osnabrueck Stadt/Landkreis & Landkreis Emsland (Meppen, Lingen, Papenburg, Haseluenne, Haren, Salzbergen) + Emmen/Groningen/Coevorden/Ter Apel NL Grenzraum zweisprachig DE/NL; A1/A30/A31/A33 B68/B70/B213/B402, Niedersachsen/NL",
    "Blitzer.Oldenburger Münsterland": "Oldenburger Muensterland Landkreise Cloppenburg & Vechta (Cloppenburg, Vechta, Lohne, Damme, Friesoythe); A1 B69/B72/B213/B401/B438, Niedersachsen",
    "Blitzer.Hamburg-Umland": "Hamburg & angrenzende Landkreise Pinneberg, Segeberg, Stormarn, Herzogtum Lauenburg, Harburg, Stade; A1/A7/A20/A21/A23/A24/A25/A26/A27, Hamburg/Schleswig-Holstein/Niedersachsen. Luebeck/Kiel/Bremerhaven eigene Ziele, Stade hier",
    "Blitzer.Bremen-Umland-Rotenburg": "Bremen, Osterholz, Verden, Diepholz, Oldenburg, Wesermarsch & Rotenburg/Wuemme Sued (Rotenburg, Zeven, Sottrum); Bremervoerde-Nord bei Bremerhaven",
    "Blitzer.Bremerhaven-Cuxhaven-Bremervörde": "Bremerhaven, Landkreis Cuxhaven & Bremervoerde/Rotenburg-Nord (Cuxhaven, Otterndorf, Dorum, Langen, Geestland, Hemmoor); A27 B6/B71/B73/B74/B437, Bremen/Niedersachsen. Stade bei Hamburg-Umland",
    "Blitzer.Wilhelmshaven-Ostfriesland-Groningen": "Wilhelmshaven, Friesland, Wittmund, Aurich/Ostfriesland, Emden & Leer links der Weser (Jever, Schortens, Varel, Aurich, Norden, Emden, Leer, Weener, Bunde) + Groningen/Delfzijl/Winschoten NL Grenzraum zweisprachig DE/NL; A28/A29/A31 B72/B210/B436, Niedersachsen/NL. Wesermarsch bei Bremen-Umland, Emsland bei Osnabrueck-Emsland",
    "Blitzer.Magdeburg-Altmark-Salzland": "Magdeburg, Altmark, Boerde, Jerichower Land & Salzlandkreis (Bernburg, Schoenebeck, Stassfurt); A2/A14/A36, Sachsen-Anhalt",
    "Blitzer.Göppingen": "Goeppingen & Landkreis Goeppingen (Geislingen/Steige, Eislingen, Uhingen, Ebersbach, Donzdorf); A8 B10/B297/B466, Baden-Wuerttemberg",
    "Blitzer.Garmisch-Tirol-Südtirol": "Garmisch-Partenkirchen, Mittenwald, Murnau, Oberammergau, Tirol AT (Innsbruck, Seefeld, Telfs, Hall, Schwaz, Landeck, Imst, Oetztal, Zillertal, Lienz/Osttirol; Reutte/Ausserfern + Kitzbuehel Grenzorte uebergreifend) & Suedtirol IT (Bozen/Bolzano, Meran/Merano, Brixen/Bressanone, Bruneck/Brunico, Sterzing/Vipiteno, Brennerachse) zweisprachig DE/IT; Woergl/Kufstein primaer Rosenheim, Freilassing-Salzburg oestlich; A12/A13/A22 A95, Bayern/AT/IT",
    "Blitzer.Brandenburg-Uckermark": "Brandenburg ausserhalb Berlin-Potsdam-Umland inkl. Uckermark (Prenzlau, Schwedt/Oder, Angermuende, Templin, A11); KEINE reinen Berlin-Meldungen (A100, Stadt Berlin) hier, die nur in Berlin-Ziele; Cottbus/Frankfurt-Oder/Neuruppin eigene Ziele; KEINE Lausitz-Meldungen hier (Klaus 28.12.2026 23:12 CET, Forst (Lausitz) fehlplatziert): Cottbus, Forst (Lausitz), Spremberg, Guben, Senftenberg, Finsterwalde, Herzberg, Luebbenau, Calau, Luckau, Elsterwerda, Bad Liebenwerda, Doberlug-Kirchhain, Neu-Seeland nur Blitzer.Cottbus-Lausitz (+ ggf. lokal Elbe-Elster-Oberspreewald), NICHT Brandenburg-Uckermark",
    "Blitzer.Tübingen-Reutlingen-Zollernalb": "Tuebingen, Reutlingen, Zollernalbkreis (Balingen, Albstadt, Hechingen) & Landkreis Sigmaringen; Bodensee Grenzorte uebergreifend, Stuttgart-Umland noerdlich",
    "Blitzer.Karlsruhe-Baden-Baden-Haguenau": "Karlsruhe, Landkreis Karlsruhe, Baden-Baden, Rastatt-Grenzorte + Grand Est Haguenau/Bas-Rhin-Nord FR (Wissembourg/Lauterbourg Grenzorte Vorderpfalz) zweisprachig DE/FR; Spiegel Landkreis Suedliche Weinstrasse (Landau, Bad Bergzabern, Edenkoben, Annweiler, Herxheim, Kandel primaer Vorderpfalz) hierher und Karlsruhe/Baden-Baden-Grenzorte Vorderpfalz, Dedup je Ziel; Strassburg bei Offenburg, Colmar/Mulhouse bei Freiburg-Basel",
    "Blitzer.Offenburg-Ortenau-Kehl-Strassburg": "Offenburg, Ortenaukreis, Kehl + Grand Est Strassburg/Bas-Rhin-Sued FR zweisprachig DE/FR; Haguenau bei Karlsruhe, Colmar/Mulhouse bei Freiburg-Basel",
    "Blitzer.Trier-Eifel-Mosel-Hunsrück-Luxemburg-Belgien": "Trier, Eifel, Mosel, Hunsrueck + Luxemburg LU + Ostbelgien/Arlon BE; Grand Est Nancy/Meurthe-et-Moselle Grenzorte uebergreifend Saarbruecken-Saarland-Metz FR zweisprachig DE/FR, Metz primaer Saarland; belgisch DE/FR bzw NL nach Ort",
    "Blitzer.Moenchengladbach-Viersen-Heinsberg-Venlo": "Moenchengladbach, Kreis Viersen, Kreis Heinsberg + Venlo/Roermond/Sittard NL Grenzraum zweisprachig DE/NL; Venlo uebergreifend Krefeld/Duisburg-Kleve, Sittard uebergreifend Aachen, primaer geografisch naechstes Ziel, keine unsplit-Bundles",
    "Blitzer.Krefeld-Viersen-Venlo": "Krefeld, Kreis Viersen + Venlo NL Grenzraum zweisprachig DE/NL; Venlo uebergreifend Moenchengladbach/Duisburg-Kleve, primaer geografisch naechstes Ziel",
    "Blitzer.Europa": "Transitachsen Europa inkl. AT Waldviertel/Weinviertel/Muehlviertel/Burgenland/Steiermark/Kaernten/Wien-Umland-Transit, CZ D1/D2/D5/D8, SK D1/D2/D4/R1, HU M0/M1/M3/M5/M7, Grand-Est-Verdun/Reims nur Transit/gravierend; zweisprachig DE+Landessprache mit Flagge, Grenzraeume primaer jeweiliges Grenzziel, Europa zusaetzlich, Dedup je Ziel",
    "Blitzer.Wien": "Wien, Niederoesterreich-Umland, Weinviertel-Sued, Burgenland-Nord Grenzorte AT, Deutsch mit Flagge; Steiermark/Kaernten/Burgenland-Sued nur Europa/Wien-Transit, nie Elsass/Holland/fremde Transitmeldungen",
}

# Neue eigene Blitzer-Regionalziele 16.12.2026 (Batches 13:47/14:02/
# 14:17/21:36/21:44), Stunden-Update regional, Einzelrouting
# lokal + regional (Eltern/Nachbarn) + Bundesland-Ziel.
# Fix 19.12.2026: diese 46 fehlten in der Stunden-Soll-Liste.
NEUE_BLITZER_ZIELE_2026_12_16 = {
    "Blitzer.Schwerin-Wismar": "Schwerin, Wismar, Nordwestmecklenburg, Ludwigslust-Parchim; Bundesland Mecklenburg-Vorpommern. Eltern Blitzer.Mecklenburg-Vorpommern; Nachbarn Schwerin-Westmecklenburg-Parchim, Rostock-Mittleres Mecklenburg, Lübeck-Ostholstein. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Konstanz-Hegau-Schaffhausen 🇨🇭": "Konstanz, Singen, Hegau, Landkreis Konstanz + Schaffhausen CH (DE/CH, Deutsch mit Flagge); Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Bodensee-Vorarlberg, Friedrichshafen, Waldshut-Hochrhein, Tuttlingen-Rottweil. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Wilhelmshaven-Friesland": "Wilhelmshaven, Landkreis Friesland, Jever, Varel; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Emden-Ostfriesland, Oldenburg-Ammerland, Wilhelmshaven-Ostfriesland-Groningen (Regional). Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Stade-Elbe-Weser": "Stade, Buxtehude, Landkreis Stade, Elbe-Weser-Dreieck; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Hamburg-Umland, Bremerhaven-Cuxhaven-Bremervörde, Bremen-Umland-Rotenburg. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Dessau-Wittenberg": "Dessau-Roßlau, Lutherstadt Wittenberg, Landkreis Wittenberg; Bundesland Sachsen-Anhalt. Eltern Blitzer.Sachsen-Anhalt; Nachbarn Dessau-Anhalt-Wittenberg (Regional), Halle-Saalekreis-Burgenland, Leipzig-Borna-Torgau-Altenburg. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Gera-Ostthüringen": "Gera, Greiz, Altenburger Land, Ostthüringen; Bundesland Thüringen. Eltern Thüringen-Kyffhäuser; Nachbarn Erfurt-Weimar-Jena, Zwickau-Plauen-Vogtland, Leipzig-Borna-Torgau-Altenburg (Altenburg-Grenzorte). Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Zwickau-Plauen-Vogtland": "Zwickau, Landkreis Zwickau, Plauen, Vogtlandkreis, Werdau, Crimmitschau, Reichenbach, Auerbach; Bundesland Sachsen. Eltern Blitzer.Sachsen; Nachbarn Chemnitz-Plauen-Vogtland-Erzgebirge (Regional), Gera-Ostthüringen, Bayreuth-Bamberg-Hof; CZ-Grenzorte DE/CS. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Emden-Ostfriesland": "Emden, Aurich, Leer, Ostfriesland; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Wilhelmshaven-Friesland, Osnabrück-Emsland-Emmen-Groningen, Wilhelmshaven-Ostfriesland-Groningen (Regional, NL DE/NL). Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Hameln-Weserbergland": "Hameln, Holzminden, Weserbergland; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Hannover-Hildesheim, Paderborn-Hochstift-Lippe, Göttingen-Nordhessen, Bielefeld-Gütersloh. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Gummersbach-Oberberg": "Gummersbach, Oberbergischer Kreis, Waldbröl, Wiehl; Bundesland Nordrhein-Westfalen. Eltern passende NRW-Regionalziele; Nachbarn Köln-Rhein-Erft-Bergisch Gladbach-Leverkusen, Bergisches Städtedreieck, Siegen-Wittgenstein-Olpe, Bonn-Rhein-Sieg-Ahrweiler-Euskirchen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Waldshut-Hochrhein 🇨🇭": "Waldshut-Tiengen, Hochrhein, Bad Säckingen + Schaffhausen CH (DE/CH); Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Konstanz-Hegau-Schaffhausen, Freiburg-Lörrach-Basel-Colmar-Mulhouse, Lörrach-Basel-Mulhouse, Bodensee-Vorarlberg. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Brandenburg-Havel": "Brandenburg an der Havel, Potsdam-Mittelmark, Havelland; Bundesland Brandenburg. Eltern Brandenburg-Uckermark (Land/Regional); Nachbarn Berlin-Potsdam-Umland/Blitzer030 nur A10/Grenzorte, Neuruppin-Prignitz, Magdeburg-Altmark-Salzland. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Eisenach-Wartburg": "Eisenach, Wartburgkreis, Bad Salzungen; Gotha ist eigenes Ziel, Grenzorte zusätzlich; Bundesland Thüringen. Eltern Thüringen-Kyffhäuser; Nachbarn Gotha, Suhl-Südthüringen, Göttingen-Nordhessen, Bad Hersfeld. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Suhl-Südthüringen": "Suhl, Südthüringen, Sonneberg, Hildburghausen; Bundesland Thüringen. Eltern Thüringen-Kyffhäuser; Nachbarn Coburg-Oberfranken-Südthüringen (Regional), Eisenach-Wartburg, Erfurt-Weimar-Jena, Bad Kissingen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Ravensburg": "Ravensburg, Weingarten, Landkreis Ravensburg, Wangen, Leutkirch, Bad Waldsee; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Friedrichshafen, Bodensee-Vorarlberg, Biberach-Oberschwaben, Memmingen-Unterallgäu. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Ansbach": "Ansbach, Landkreis Ansbach, Rothenburg ob der Tauber, Dinkelsbühl, Feuchtwangen; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Nord; Nachbarn Nürnberg-Fürth-Erlangen, Würzburg-Schweinfurt-Main-Tauber, Augsburg-Bayerisch-Schwaben-Donau-Ries, Heilbronn-Hohenlohe. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Straubing": "Straubing, Landkreis Straubing-Bogen, Bogen, Mallersdorf-Pfaffenberg; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Süd; Nachbarn Deggendorf, Bayerischer Wald, Landshut-Niederbayern, Regensburg-Oberpfalz-Cham. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Bayerischer Wald": "Bayerischer Wald: Regen, Freyung-Grafenau, Zwiesel, Viechtach, Grafenau. Abgrenzung: Deggendorf Stadt/Landkreis primär Blitzer.Deggendorf, hier nur Grenz-/Waldorte zusätzlich; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Süd; Nachbarn Deggendorf, Passau-Niederbayern-Braunau-Mühlviertel, Straubing, Regensburg-Oberpfalz-Cham; CZ-Grenzorte DE/CS. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Weiden": "Weiden in der Oberpfalz, Neustadt an der Waldnaab, Landkreis Tirschenreuth; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Nord; Nachbarn Amberg, Bayreuth-Bamberg-Hof, Regensburg-Oberpfalz-Cham; CZ-Grenzorte DE/CS. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Traunstein": "Traunstein, Landkreis Traunstein, Traunreut, Trostberg, Übersee am Chiemsee; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Süd; Nachbarn Rosenheim-Chiemgau-Kufstein, Freilassing-Salzburg, Burghausen-Mühldorf-Altötting-Hochburg-Ach. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Bautzen-Görlitz-Zittau": "Bautzen, Görlitz, Zittau, Oberlausitz, Hoyerswerda, Kamenz, Löbau; Görlitz/Zittau Spiegel Görlitz-Oberlausitz-Zgorzelec; Bundesland Sachsen. Eltern Blitzer.Sachsen; Nachbarn Görlitz-Oberlausitz-Zgorzelec (Regional/Spiegel, PL DE/PL), Dresden-Sächsische Schweiz-Freiberg, Cottbus-Lausitz, Pirna. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Amberg": "Amberg, Landkreis Amberg-Sulzbach, Sulzbach-Rosenberg; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Nord; Nachbarn Weiden, Regensburg-Oberpfalz-Cham, Nürnberg-Fürth-Erlangen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Bad Kissingen": "Bad Kissingen, Landkreis Bad Kissingen, Bad Brückenau, Hammelburg; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Nord; Nachbarn Würzburg-Schweinfurt-Main-Tauber, Suhl-Südthüringen, Fulda-Vogelsberg, Coburg-Oberfranken-Südthüringen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Schwäbisch Hall": "Schwäbisch Hall, Landkreis Schwäbisch Hall, Crailsheim, Gaildorf; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Heilbronn-Hohenlohe, Schwäbisch Gmünd, Waiblingen-Rems-Murr, Aalen, Ansbach. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Anklam-Usedom-Świnoujście 🇵🇱": "Anklam, Insel Usedom, Wolgast, Heringsdorf, Ahlbeck, Zinnowitz + Świnoujście PL (DE/PL); Bundesland Mecklenburg-Vorpommern. Eltern Blitzer.Mecklenburg-Vorpommern; Nachbarn Greifswald-Vorpommern-Rügen, Neubrandenburg-Mecklenburgische Seenplatte. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Pirna": "Pirna, Heidenau, Dohna, Sebnitz, Bad Schandau; Bundesland Sachsen. Eltern Blitzer.Sachsen; Nachbarn Dresden-Sächsische Schweiz-Freiberg (Regional), Bautzen-Görlitz-Zittau; CZ-Grenzorte DE/CS. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Lörrach-Basel-Mulhouse 🇨🇭🇫🇷": "Lörrach, Weil am Rhein, Landkreis Lörrach + Basel CH + Mulhouse/Haut-Rhin-Süd FR; A5/A35/A36/A98 B3/B317/B518; FR DE/FR, CH Deutsch mit Flagge; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Freiburg-Lörrach-Basel-Colmar-Mulhouse (Regional), Waldshut-Hochrhein. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Memmingen-Unterallgäu": "Memmingen, Unterallgäu, Mindelheim, Bad Wörishofen, Ottobeuren, Babenhausen; A7/A96 B16/B300/B312; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Süd; Nachbarn Kempten-Allgäu-Kleinwalsertal, Biberach-Oberschwaben, Ravensburg, Augsburg-Bayerisch-Schwaben-Donau-Ries, Ulm-Alb-Donau. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Neustadt-Landau-Südliche Weinstraße": "Neustadt an der Weinstraße, Landau, Südliche Weinstraße, Edenkoben, Bad Bergzabern, Germersheim-West; A65 B10/B38/B48/B272. Südliche Weinstraße primär hier lokal + Vorderpfalz regional + Karlsruhe Spiegel; Bundesland Rheinland-Pfalz. Eltern Blitzer.Rheinland-Pfalz; Nachbarn Speyer-Frankenthal-Ludwigshafen (Vorderpfalz), Karlsruhe-Baden-Baden-Haguenau (Spiegel), Kaiserslautern-Westpfalz. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Saarlouis-Dillingen-Merzig": "Saarlouis, Dillingen/Saar, Merzig-Wadern, Lebach, Beckingen, Losheim am See; A620/A8 B51/B268/B269; Bundesland Saarland. Eltern Saarbrücken-Saarland-Metz; Nachbarn Neunkirchen-Homburg, Trier-Eifel-Mosel-Hunsrück-Luxemburg-Belgien; FR-Grenzorte DE/FR. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Böblingen-Sindelfingen": "Böblingen, Sindelfingen, Landkreis Böblingen, Leonberg, Herrenberg; A8/A81 B14/B295/B464; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Stuttgart-Umland-Esslingen, Tübingen-Reutlingen-Zollernalb, Pforzheim-Nordschwarzwald, Waiblingen-Rems-Murr. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Friedrichshafen": "Friedrichshafen, Tettnang, Markdorf, Immenstaad, Meckenbeuren; B30/B31/B33/B467; Bodensee insgesamt Bodensee-Vorarlberg; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Bodensee-Vorarlberg (Regional), Ravensburg, Konstanz-Hegau-Schaffhausen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Pirmasens-Zweibrücken": "Pirmasens, Zweibrücken, Südwestpfalz, Dahn, Rodalben; A8 B10/B270; Bundesland Rheinland-Pfalz. Eltern Blitzer.Rheinland-Pfalz; Nachbarn Kaiserslautern-Westpfalz (Regional), Neustadt-Landau-Südliche Weinstraße, Neunkirchen-Homburg. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Neunkirchen-Homburg": "Neunkirchen/Saar, Homburg, Saarpfalz-Kreis, St. Ingbert, Ottweiler, Illingen; A6/A8 B41/B269/B420; Bundesland Saarland. Eltern Saarbrücken-Saarland-Metz; Nachbarn Saarlouis-Dillingen-Merzig, Pirmasens-Zweibrücken, Kaiserslautern-Westpfalz. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Tuttlingen-Rottweil": "Tuttlingen, Rottweil, Landkreis Tuttlingen, Landkreis Rottweil, Spaichingen, Schramberg; A81 B14/B27/B311/B462; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Villingen-Schwenningen, Schwarzwald-Freudenstadt, Bodensee-Vorarlberg, Konstanz-Hegau-Schaffhausen, Biberach-Oberschwaben. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Waiblingen-Rems-Murr": "Waiblingen, Rems-Murr-Kreis, Fellbach, Schorndorf, Backnang, Winnenden; B14/B29/B295; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Stuttgart-Umland-Esslingen, Schwäbisch Gmünd, Schwäbisch Hall, Ludwigsburg, Göppingen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Delmenhorst": "Delmenhorst + Umgebung; A1/A28 B75/B213/B322; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Bremen-Umland-Rotenburg (Regional), Oldenburg-Ammerland, Oldenburger Münsterland. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Gotha": "Gotha + Landkreis Gotha; A4/A71 B7/B247; Bundesland Thüringen. Eltern Thüringen-Kyffhäuser; Nachbarn Eisenach-Wartburg, Erfurt-Weimar-Jena, Nordhausen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Verden": "Verden (Aller) + Landkreis Verden; A1/A27 B215/B443; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Bremen-Umland-Rotenburg (Regional), Delmenhorst, Hannover-Hildesheim, Stade-Elbe-Weser. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Uelzen": "Uelzen + Landkreis Uelzen; B4/B71/B191/B493; Bundesland Niedersachsen. Eltern Blitzer.Niedersachsen/Bremen; Nachbarn Lüneburg-Heide (Regional), Braunschweig-Wolfsburg-Salzgitter, Schwerin-Wismar, Hamburg-Umland. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Eberswalde": "Eberswalde + Landkreis Barnim; B167/B168; Bundesland Brandenburg. Eltern Brandenburg-Uckermark; Nachbarn Blitzer030/BlitzerBerlin (Süd, A10 nur Grenzorte), Neuruppin-Prignitz, Frankfurt (Oder)-Oderland-Słubice, Greifswald-Vorpommern-Rügen. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Nordhausen": "Nordhausen + Landkreis Nordhausen/Südharz; A38/B4/B243; Bundesland Thüringen. Eltern Thüringen-Kyffhäuser; Nachbarn Harz, Göttingen-Nordhessen, Sangerhausen-Südharz, Gotha. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Deggendorf": "Deggendorf + Landkreis Deggendorf; A3/A92 B8/B11. Deggendorf Stadt/Landkreis primär hier; Bayerischer Wald (Regen/Freyung-Grafenau) abgrenzen, nur Grenz-/Waldorte zusätzlich dorthin; Bundesland Bayern. Eltern Blitzer.Bayern/Bayern-Süd; Nachbarn Bayerischer Wald, Passau-Niederbayern-Braunau-Mühlviertel (Regional), Landshut-Niederbayern, Straubing. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Schwäbisch Gmünd": "Schwäbisch Gmünd + Ostalbkreis; B29; Bundesland Baden-Württemberg. Eltern Blitzer.Baden-Württemberg; Nachbarn Aalen (Ostalb-Ost/Regional), Göppingen, Waiblingen-Rems-Murr, Heidenheim, Schwäbisch Hall. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Bad Hersfeld": "Bad Hersfeld + Hersfeld-Rotenburg; A4/A5/A7; Bundesland Hessen. Eltern Blitzer.Hessen; Nachbarn Fulda-Vogelsberg (Regional), Mittelhessen, Göttingen-Nordhessen, Eisenach-Wartburg, Thüringen-Kyffhäuser. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
    "Blitzer.Oranienburg": "Oranienburg + Landkreis Oberhavel; A10/B96. NICHT Blitzer030/BlitzerBerlin: Berlin nur Berlin, Oranienburg liegt nördlich der A10; Berlin-Ziele nur bei A10-Abschnitt/Grenzort mit Berlin-Bezug; Bundesland Brandenburg. Eltern Brandenburg-Uckermark; Nachbarn Neuruppin-Prignitz, Eberswalde, Blitzer030/BlitzerBerlin nur A10/Grenzorte. Einzelrouting: lokal hier + regional Eltern/Nachbarn + Bundesland-Ziel, Dedup je Ziel",
}

# Alle neuen Blitzer-Ziele 15.+16.12.2026 zusammen.
NEUE_BLITZER_ZIELE = {**NEUE_BLITZER_ZIELE_2026_12_15,
                     **NEUE_BLITZER_ZIELE_2026_12_16}

# Die 46 Ziele vom 16.12.2026 ausdruecklich nicht verfehlen.
NICHT_VERFEHLEN += [
    "Schwerin-Wismar",
    "Konstanz-Hegau-Schaffhausen 🇨🇭",
    "Wilhelmshaven-Friesland",
    "Stade-Elbe-Weser",
    "Dessau-Wittenberg",
    "Gera-Ostthüringen",
    "Zwickau-Plauen-Vogtland",
    "Emden-Ostfriesland",
    "Hameln-Weserbergland",
    "Gummersbach-Oberberg",
    "Waldshut-Hochrhein 🇨🇭",
    "Brandenburg-Havel",
    "Eisenach-Wartburg",
    "Suhl-Südthüringen",
    "Ravensburg",
    "Ansbach",
    "Straubing",
    "Bayerischer Wald",
    "Weiden",
    "Traunstein",
    "Bautzen-Görlitz-Zittau",
    "Amberg",
    "Bad Kissingen",
    "Schwäbisch Hall",
    "Anklam-Usedom-Świnoujście 🇵🇱",
    "Pirna",
    "Lörrach-Basel-Mulhouse 🇨🇭🇫🇷",
    "Memmingen-Unterallgäu",
    "Neustadt-Landau-Südliche Weinstraße",
    "Saarlouis-Dillingen-Merzig",
    "Böblingen-Sindelfingen",
    "Friedrichshafen",
    "Pirmasens-Zweibrücken",
    "Neunkirchen-Homburg",
    "Tuttlingen-Rottweil",
    "Waiblingen-Rems-Murr",
    "Delmenhorst",
    "Gotha",
    "Verden",
    "Uelzen",
    "Eberswalde",
    "Nordhausen",
    "Deggendorf",
    "Schwäbisch Gmünd",
    "Bad Hersfeld",
    "Oranienburg",
]
# Feste Gebiets-Korrekturen: Ort -> erlaubte Bundesland-/Europa-Ziele.
# Verboten ist die jeweils andere Zuordnung (Fehler 13.12.2026 20:30).
FESTE_ZUORDNUNG = {
    "mainz": {"erlaubt": ["rheinland-pfalz", "mainz", "rhein-main"],
              "verboten": ["hessen"]},
    # Grenzraum 16.12.2026: primaer Grenzziel, Europa nur zusaetzlich.
    "mulhouse": {"erlaubt": ["freiburg", "europa"], "verboten": ["wien", "karlsruhe", "offenburg", "saarbr"]},
    "colmar": {"erlaubt": ["freiburg", "europa"], "verboten": ["wien", "karlsruhe", "offenburg"]},
    "haguenau": {"erlaubt": ["karlsruhe", "europa"], "verboten": ["wien", "freiburg", "offenburg", "saarbr"]},
    "strassburg": {"erlaubt": ["offenburg", "europa"], "verboten": ["wien", "freiburg", "karlsruhe", "saarbr"]},
    "strasbourg": {"erlaubt": ["offenburg", "europa"], "verboten": ["wien", "freiburg", "karlsruhe"]},
    "metz": {"erlaubt": ["saarbr", "europa"], "verboten": ["wien", "freiburg", "karlsruhe", "offenburg"]},
    "nancy": {"erlaubt": ["saarbr", "trier", "europa"], "verboten": ["wien"]},
    "elsass": {"erlaubt": ["freiburg", "karlsruhe", "offenburg", "europa"],
               "verboten": ["wien"]},
    "holland": {"erlaubt": ["europa", "aachen", "duisburg", "krefeld",
                            "moenchengladbach", "mönchengladbach", "muenster",
                            "münster", "rheine", "bentheim", "osnabrueck",
                            "osnabrück", "wilhelmshaven", "ostfriesland"],
                "verboten": ["wien"]},
    "niederlande": {"erlaubt": ["europa", "aachen", "duisburg", "krefeld",
                                "moenchengladbach", "muenster", "rheine",
                                "bentheim", "osnabrueck", "wilhelmshaven"],
                    "verboten": ["wien"]},
    "eupen": {"erlaubt": ["trier", "aachen"], "verboten": ["wien"]},
    "luettich": {"erlaubt": ["aachen", "europa"], "verboten": ["wien"]},
    "maastricht": {"erlaubt": ["aachen", "europa"], "verboten": ["wien"]},
    "peine": {"erlaubt": ["hannover", "braunschweig"], "verboten": []},
    "goslar": {"erlaubt": ["braunschweig", "harz"], "verboten": []},
    "mannheim": {"erlaubt": ["mannheim", "ludwigshafen", "vorderpfalz", "speyer"], "verboten": []},
    "ludwigshafen": {"erlaubt": ["ludwigshafen", "vorderpfalz", "speyer", "mannheim"], "verboten": []},
    "worms": {"erlaubt": ["rhein-nahe", "rheinhessen", "frankenthal", "vorderpfalz"], "verboten": []},
    "frankenthal": {"erlaubt": ["frankenthal", "vorderpfalz", "worms", "rhein-nahe"], "verboten": []},
    "suedliche weinstrasse": {"erlaubt": ["vorderpfalz", "speyer", "karlsruhe"], "verboten": []},
    "wien": {"erlaubt": ["wien", "oesterreich", "österreich", "europa"],
             "verboten": ["elsass", "holland", "niederlande", "freiburg", "karlsruhe"]},
}

# Konsolidiertes Grenz-/Spiegel-Routing (Audit 16.12.2026, Klaus-Regeln
# 00:52-01:24 CET). Primaer = geografisch naechstes/passendes Ziel,
# Spiegel/Grenzorte zusaetzlich, Dedup je Ziel, keine unsplit-Bundles,
# zweisprachig DE+Landessprache mit Flagge, Ortsnamen original.
ROUTING_GRENZRAUM = {
    "grand_est": "Mulhouse/Colmar/Haut-Rhin-Sued->Freiburg-Loerrach-Basel-Colmar-Mulhouse; Haguenau/Bas-Rhin-Nord->Karlsruhe-Baden-Baden-Haguenau; Strassburg/Bas-Rhin-Sued->Offenburg-Ortenau-Kehl-Strassburg; Metz/Forbach/Thionville/Moselle->Saarbruecken-Saarland-Metz; Nancy Grenzorte Saar+Trier; Verdun/Reims nur Transit/Europa. DE/FR.",
    "belgien": "Trier-Eifel-Mosel-Hunsrueck-Luxemburg-Belgien: Ostbelgien/Deutschsprachige Gemeinschaft (Eupen, St. Vith, Malmedy, Buellingen) + Arlon primaer Trier, Eupen/Nord uebergreifend Aachen; Aachen-Eifel-Maastricht-Luettich: Luettich/Maastricht/Heerlen/Sittard primaer Aachen. BE DE/FR bzw. NL nach Ort, LU DE/FR.",
    "holland": "Alle NL-Grenzziele mit Gegenstueck: Bentheim-Enschede-Hengelo, Osnabrueck-Emsland-Emmen-Groningen, Wilhelmshaven-Ostfriesland-Groningen, Moenchengladbach-Viersen-Heinsberg-Venlo, Krefeld-Viersen-Venlo, Muenster-Muensterland-Borken-Winterswijk, Rheine-Steinfurt-Enschede, Duisburg-Moers-Kleve-Arnhem, Aachen-Maastricht/Heerlen/Sittard. Uebergreifend Groningen/Enschede/Venlo/Sittard, primaer naechstes Ziel, DE/NL.",
    "oesterreich": "Bodensee-Vorarlberg, Kempten-Kleinwalsertal, Garmisch-Tirol-Suedtirol, Rosenheim-Kufstein, Freilassing-Salzburg, Burghausen-Hochburg-Ach, Passau-Braunau-Muehlviertel, Wien eigenes Ziel; Rest AT (Wald-/Weinviertel, Burgenland, Steiermark, Kaernten) Transit Europa/Wien. Deutsch mit Flagge, Suedtirol DE/IT.",
    "schweiz_bodensee": "Freiburg-Loerrach-Basel (Basel-Stadt/Landschaft, Waldshut-West) + Bodensee-Vorarlberg (St. Gallen, Schaffhausen, Liechtenstein, Waldshut-Ost); Abgrenzung Kempten/Rosenheim/Freiburg. Deutsch, FR-Teile DE/FR.",
    "polen_tschechien_daenemark": "Goerlitz-Zgorzelec PL, Frankfurt(Oder)-Slubice PL (DE/PL); Regensburg-Cham CZ, Dresden/Chemnitz CZ-Grenzorte (DE/CS); Flensburg-Schleswig-Daenemark Krusau/Padborg (DE/DA).",
    "europa_hu_sk_cz": "Blitzer.Europa Transit CZ D1/D2/D5/D8, SK D1/D2/D4/R1, HU M0/M1/M3/M5/M7, DE+Landessprache, Dedup je Ziel; Grenzraeume primaer Grenzziel.",
    "spiegel": "Mannheim<->Ludwigshafen, Worms<->Frankenthal (Worms bleibt Rheinhessen, Spiegel nur Zusatz), Suedliche Weinstrasse primaer Vorderpfalz + Spiegel Karlsruhe und umgekehrt Karlsruhe/Baden-Baden-Grenzorte Vorderpfalz; Peine BEIDE Hannover+Braunschweig, Gifhorn komplett Braunschweig; Goslar primaer Braunschweig + Harz-Grenzorte Harz. Dedup je Ziel.",
    "phaseout_berlin": "Alte Berlin-Gruppe @Blitzer_Berlin parallel bis einschl. 11.01.2027 mit Umzugs-Link Blitzer030/BlitzerBerlin, ab 12.01.2027 nicht mehr posten (nur Quelle), kein Stunden-Update; eigenes Ziel Berlin-Potsdam-Umland/Blitzer030 + Kanal BlitzerBerlin.",
}

# Alle Quellen/APIs, die vor jedem :55-Stunden-Update faellig geprueft
# werden (Klaus, 13.12.2026 20:48 CET: "Inkl den anderen API?").
# takt = Prueftakt laut Monitor-Anweisungen; beweis = Pflichtangaben
# im Laufbericht; oeffentlich = Quellenname im Post ja/nein.
QUELLEN_APIS = [
    {"name": "Rock Antenne", "typ": "web", "takt": "10/30/60 Min. nach Tageszeit",
     "gebiet": "bundesweit, alle Regionen", "oeffentlich": "ja",
     "beweis": "Crawl-Zeit, neueste Meldung, neu/Bestand je Region"},
    {"name": "ANTENNE BAYERN", "typ": "web antenne.de Service Verkehr/Blitzer",
     "takt": "stuendlich Fallback wie Rock Antenne",
     "gebiet": "bundesweit Autobahn, Bayern Blitzer-Beschreibung ohne Liste",
     "oeffentlich": "ja",
     "beweis": "Abrufzeit, nur neue Meldungen vs Autobahn-API/Rock, Dedup 60/120"},
    {"name": "radio ffn", "typ": "web ffn.de aktuelle-verkehrsmeldungen",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Niedersachsen Blitzer + Autobahnen, Stand-Zeit",
     "oeffentlich": "ja",
     "beweis": "Stand-Zeit, Blitzer neu/Bestand, Dedup 60/120"},
    {"name": "Radio Brocken", "typ": "web radiobrocken.de/verkehr",
     "takt": "stuendlich Fallback wie Rock Antenne",
     "gebiet": "Sachsen-Anhalt Autobahn/Ausserorts, keine Blitzerliste",
     "oeffentlich": "ja",
     "beweis": "Abrufzeit, nur Neu-Diff vs Vorabruf/Autobahn-API, Dedup 60/120"},
    {"name": "CLASSIC ROCK RADIO Saarland",
     "typ": "web classicrock-radio.de/stausblitzer",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Saarland Verkehr + Blitzer mit Zeitstempel, Grenzorte RLP",
     "oeffentlich": "ja",
     "beweis": "neueste Meldung, nur <=3 Std., Dedup 60/120 vs SAARTEXT/Rock"},
    {"name": "SR SAARTEXT 599", "typ": "web saartext.de/599/01 (+/02,/03)",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Saarland Verkehr + Blitzer, Stand-Zeit auf der Seite",
     "oeffentlich": "ja",
     "beweis": "Stand-Zeit <=3 Std., nur Neu-Diff, Dedup 60/120"},
    {"name": "89.0 RTL", "typ": "web 89.0rtl.de/verkehr",
     "takt": "stuendlich Fallback wie Radio Brocken",
     "gebiet": "Sachsen-Anhalt/Sachsen Autobahn/Ausserorts, keine Blitzerliste",
     "oeffentlich": "ja",
     "beweis": "Abrufzeit, nur Neu-Diff vs Vorabruf/Autobahn-API, Dedup 60/120"},
    {"name": "Oeffentlich-regionale Radiosender Verkehr",
     "typ": "helper radio_verkehr.py Textabruf + Browser-Fallback (Klaus 25.12.2026): BR24, SWR3, WDR, NDR, MDR, rbb24, hessenschau/hr, Radio Bremen, SR SAARTEXT",
     "takt": "stuendlich wie Rock Antenne, Browser-Fallback bei API/Textabruf-Fehler",
     "gebiet": "je Sendegebiet Bayern/BW/RLP/NRW/Nord/Mitteldeutschland/Berlin-Brandenburg/Hessen/Bremen/Saarland",
     "oeffentlich": "ja, Sender nennen (FFH/planet ausgenommen)",
     "beweis": "Abrufweg Text/Browser, Stand-Zeit, neu/Bestand, Dedup 60/120, Luecke ehrlich"},
    {"name": "NRW-Lokalradios", "typ": "web Sender-Blitzerseiten (DuMont/AMS/FUNKE-Westfunk/PFD/MMS), JS-Widget, Live-Browser",
     "takt": "stuendlich wie Rock Antenne, Sender-Rotation nach Region",
     "gebiet": "NRW je Stadt/Kreis: Koeln/Erft/Leverkusen/Berg/Euskirchen/Bonn/Rur, Duesseldorf/Wuppertal/RSG/Neandertal/90,1/Niederrhein/AC, Ruhrgebiet Essen/Duisburg/Oberhausen/Muelheim/Bochum/Herne/Emscher-Lippe/Vest/K.W./Dortmund, OWL Bielefeld/Guetersloh/Lippe/Herford/Westfalica/Hochstift/WAF, Muensterland, Sauerland/Siegen/Hagen/EN, Soest",
     "oeffentlich": "ja, Sendername nennen",
     "beweis": "Sender+URL, Abrufzeit, neu/Bestand, nur <=3 Std./Neu-Diff, Dedup 60/120, Widget-Fehler als Luecke"},
    {"name": "Grenzquellen AT/Suedtirol", "typ": "web Land Tirol Fahrverbote, Salzburg ON-Ticker JS, Radio Tirol Verkehr, VMZ Suedtirol, A22 Autobrennero; ASFINAG-RSS Bestand",
     "takt": "stuendlich wie Rock Antenne, Tirol-Fahrverbote vor Reisetagen",
     "gebiet": "Salzburg, Tirol/Kufstein, Vorarlberg, Braunau/Oberoesterreich, Garmisch-Tirol-Suedtirol/Brenner; Verkehr/Sperrung, keine mobilen Blitzer live, Polizei-Presse nur Bilanz",
     "oeffentlich": "ja, Quelle nennen, zweisprachig DE/IT Suedtirol",
     "beweis": "Stand/Abrufzeit, nur <=3 Std./Neu-Diff, Dedup 60/120, JS-Fehler als Luecke"},
    {"name": "Grenzquellen CH/FL", "typ": "web Radio FM1 Verkehr, Kapo SG/BS Radar-Tabellen, SH Radar-Karte JS, LPFL-Meldungen, TCS JS Live-Browser",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Basel-Stadt/Basel-Landschaft, St. Gallen, Schaffhausen, Bodensee, Liechtenstein; Verkehr + publizierte Radarstandorte (nie als heute aktiv), keine mobilen Kontrollen live",
     "oeffentlich": "ja, Quelle nennen",
     "beweis": "Stand/Relativzeit, nur <=3 Std./Neu-Diff, Dedup 60/120, BL-Original erst Live-Browser-verifizieren"},
    {"name": "Grenzquellen FR Elsass/Lothringen", "typ": "web Info Trafic Alsace Textliste, Sanef A4 Status, Bison Fute Karten JS, DIR Est/Prefecture Moselle Ankündigungen",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Strassburg/Kehl, Colmar, Metz/Forbach; A4=Sanef, A35=CEA/Eurometropole (Vinci nur A355), keine mobilen Kontrollen live",
     "oeffentlich": "ja, Quelle nennen, zweisprachig DE/FR",
     "beweis": "Meldungszeit/Herkunft je Meldung, nur <=3 Std./Neu-Diff, Dedup 60/120, A35-Luecke ehrlich"},
    {"name": "Grenzquellen NL/BE/LU", "typ": "web ACL Luxemburg Ticker, Trafiroutes Wallonie Static, RWS straßenscharf, ANWB Prognose/JS, CITA JS, Verkeerscentrum DATEX2",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Maastricht/Limburg, Luettich, Kleve-Nijmegen/Venlo, Luxemburg; Stau/Unfall/Sperrung, keine mobilen Blitzer live",
     "oeffentlich": "ja, Quelle nennen, zweisprachig DE/NL bzw. DE/FR",
     "beweis": "Zeitstempel/Stand, nur <=3 Std./Neu-Diff, Dedup 60/120, RWS-URL-Muster vor Automatisierung verifizieren"},
    {"name": "Grenzquellen PL/CZ/DK", "typ": "web GDDKiA Lista utrudnien, Policja/Policie Presse Bilanz, dopravniinfo.cz JS, Vejdirektoratet JS/JSON",
     "takt": "stuendlich wie Rock Antenne",
     "gebiet": "Zgorzelec A4, Slubice A2/DK31 (nicht A12), Cham/Furth I/26 (nicht D5), Flensburg/Padborg E45; keine mobilen Blitzer live",
     "oeffentlich": "ja, Quelle nennen, zweisprachig DE/PL, DE/CS, DE/DA",
     "beweis": "Tabellenstand/Meldungszeit, nur <=3 Std./Neu-Diff, Dedup 60/120, Presse nur Bilanz/Aktion"},
    {"name": "DE Luecken Text/Presse", "typ": "web Blitzer in Kiel History, Radio Schwaben Baustellen, Polizei-Presse Bilanz PP Heilbronn/Ravensburg, Polizei Kleve/MV/Brandenburg, LPI Suhl, PD Chemnitz, Burgenlandkreis, gong fm Cham Artikel",
     "takt": "stuendlich wie Rock Antenne, Presse-Bilanz mit ehrlichem Alter",
     "gebiet": "Ploen B76, Donau-Ries Baustellen, Main-Tauber, Sigmaringen, Kleve, Vorpommern-Ruegen, Uckermark, Suedthueringen, Mittelsachsen, Burgenlandkreis, Cham",
     "oeffentlich": "ja, Quelle nennen, Bilanz nie als aktive Kontrolle",
     "beweis": "Listenstand/Messzeitraum, nur <=3 Std. akut bzw. Bilanz gekennzeichnet, Dedup 60/120"},
    {"name": "blitzer.de", "typ": "helper blitzer_de.py, Buckets A-D",
     "takt": "10/30/60 Min., schonend, 429=Stopp",
     "gebiet": "alle Gruppen-Zentren, alle Kontrolltypen",
     "oeffentlich": "NEIN, nie nennen",
     "beweis": "Abrufzeit, Zentren/Buckets, gesamt/frisch/neu IDs"},
    {"name": "Autobahn-API", "typ": "helper autobahn_api.py + autobahn_lifetime.py",
     "takt": "jeder Monitor-Lauf, 60-km-Kern + bundesweit stündlich",
     "gebiet": "alle Autobahnen: Sperrung/Unfall/Gefahr/Geisterfahrer/Stau>=+10",
     "oeffentlich": "ja", "beweis": "gepruefte Meldungen, neue IDs, Geisterfahrer x/y"},
    {"name": "ADAC Verkehr", "typ": "web adac.de/verkehr",
     "takt": "stuendlich Kern/Berlin/Autobahn, Regionen mind. 3-stuendlich",
     "gebiet": "bundesweit", "oeffentlich": "ja",
     "beweis": "Abrufzeit, neue Sperrungen/Unfaelle/Staus"},
    {"name": "NINA/KATWARN/BIWAPP", "typ": "helper nina_api.py",
     "takt": "stuendlich", "gebiet": "Rhein-Main-Kreise + Berlin + Warnlagen",
     "oeffentlich": "ja", "beweis": "Regionen lesbar/Timeout, Warnungen neu"},
    {"name": "DWD Warnungen", "typ": "helper dwd_warnungen.py",
     "takt": "stuendlich, Stufe>=2 verkehrsrelevant",
     "gebiet": "Rhein-Main + Berlin + betroffene Regionen",
     "oeffentlich": "ja", "beweis": "Warnstufe/Gebiet/Gueltigkeit"},
    {"name": "UWZ Unwetterzentrale", "typ": "helper uwz_warnungen.py",
     "takt": "stuendlich, orange/rot", "gebiet": "wie DWD",
     "oeffentlich": "ja", "beweis": "Stufe/Gebiet/Gueltigkeit"},
    {"name": "Bright Sky Wetter + Feldberg-Schnee",
     "typ": "helper wetter_brightsky.py + feldberg_schnee.py",
     "takt": "stuendlich", "gebiet": "Rhein-Main/Taunus, Feldberg",
     "oeffentlich": "ja", "beweis": "Messzeit, Niederschlag/Temperatur/Sicht"},
    {"name": "LBM Rheinland-Pfalz", "typ": "helper lbm_rlp_baustellen.py",
     "takt": "stuendlich", "gebiet": "RLP Baustellen/Sperrungen",
     "oeffentlich": "ja", "beweis": "Eintraege gesamt/neu"},
    {"name": "planet radio / FFH-Austausch", "typ": "web planetradio.de Blitzer+Traffic",
     "takt": "stuendlich", "gebiet": "Hessen/FFH-Gebiet",
     "oeffentlich": "NEIN, kein Quellenvermerk (Klaus-Regel)",
     "beweis": "Abrufzeit, Meldungen; Melden erst Laptop-Formular"},
    {"name": "Bahn-Verspaetungen Transitous/MOTIS",
     "typ": "helper bahn_verspaetungen.py", "takt": "alle 5 Min.",
     "gebiet": "30 Knotenbahnhoefe, Fernverkehr >30 Min., Vollliste",
     "oeffentlich": "ja, nur Bahn.Ticker/OePNV, nicht Blitzer-Gruppen",
     "beweis": "Knoten x/30, Zuege >30 vollstaendig, keine Kuerzung"},
    {"name": "Mobilithek offen / DATEX-II", "typ": "helper mobilithek_offen.py",
     "takt": "stuendlich + taeglich statisch",
     "gebiet": "Berlin VIZ, Koeln/Rheinland, Hannover, InfraNode-Proxy",
     "oeffentlich": "ja, Lizenz nennen", "beweis": "Feeds, neue IDs, All-clear"},
    {"name": "Offene Verkehrsdaten", "typ": "helper offene_verkehrsdaten.py",
     "takt": "stuendlich, Hamburg nachts 15 Min.",
     "gebiet": "Hamburg, MobiData BW, Bremen, Muenchen, LBV.SH, Stuttgart",
     "oeffentlich": "ja, Lizenz/CC-BY nennen",
     "beweis": "Quellen lesbar, neue Sperrungen/Unfaelle"},
    {"name": "RSS Polizei/Feuerwehr/Stadt", "typ": "helper rss_verkehr.py",
     "takt": "stuendlich", "gebiet": "Frankfurt/Mainz/Hessen/Hamburg/Berlin u. a.",
     "oeffentlich": "ja, mit Link", "beweis": "Feeds, Treffer <=3 Std."},
    {"name": "Polizei Brandenburg RSS", "typ": "rss polizei.brandenburg.de",
     "takt": "stuendlich", "gebiet": "Berlin/A10-Umfeld + Brandenburg",
     "oeffentlich": "ja, mit Link", "beweis": "Meldungen, relevante Treffer"},
    {"name": "InfraNode", "typ": "helper infranode_api.py",
     "takt": "stuendlich, Koeln Fluss nachts 15 Min. Schatten",
     "gebiet": "abgedeckte Staedte, Sperrungen; Fluss nur Schatten",
     "oeffentlich": "ja bei Sperrung, Fluss nie als Kontrolle",
     "beweis": "Staedte/no_data, neue Ereignisse"},
    {"name": "Bonn Verkehrslage", "typ": "helper bonn_verkehr.py",
     "takt": "stuendlich", "gebiet": "Bonn", "oeffentlich": "ja",
     "beweis": "Abrufzeit, neue Ereignisse"},
    {"name": "AT/CH Transit", "typ": "helper at_ch_transit.py + schweiz_verkehr.py",
     "takt": "stuendlich", "gebiet": "Oesterreich/Schweiz Transit, Gotthard, Wien-Umfeld",
     "oeffentlich": "ja, Attribution", "beweis": "Feeds lesbar, neue Sperrungen"},
    {"name": "Europa-Quellen DK/PL/CZ/SK/HU/FR/BE/NL/LU/IT/SI/HR/SE/NO",
     "typ": "API/Feed/Browser laut Monitor", "takt": "stuendlich/Check-Takt",
     "gebiet": "nur Blitzer.Europa inkl. AT Waldviertel/Weinviertel/Muehlviertel/Burgenland/Steiermark/Kaernten + HU/SK/CZ Transitachsen + geografisch passend, DE+Landessprache",
     "oeffentlich": "ja", "beweis": "Land/Quelle, neue Meldungen"},
    {"name": "RMV/Feuerwehr", "typ": "helper rmv_feuerwehr.py",
     "takt": "stuendlich", "gebiet": "nur Unfall/Strassenbeeintraechtigung",
     "oeffentlich": "ja", "beweis": "Treffer, keine reine OePNV-Stoerung"},
    {"name": "Verkehrskameras", "typ": "helper verkehrskameras.py",
     "takt": "nachts 15 Min., tags stuendlich, schonend",
     "gebiet": "Luxemburg CITA, DWD-Berge, Autobahn-Webcams",
     "oeffentlich": "NEIN, nur Schatten-Verdacht, nie allein posten",
     "beweis": "Kameras geprueft, Kandidaten nur intern"},
    {"name": "openblitzer Festblitzer", "typ": "helper openblitzer.py",
     "takt": "taeglich ca. 06:53, Schatten bis 3 saubere Laeufe",
     "gebiet": "Festblitzer DE, OSM/ODbL-Attribution",
     "oeffentlich": "nur Live-Regel, nie Auto-Repeat",
     "beweis": "Abgleich Bestand, Kandidaten/unterdrueckt"},
    {"name": "Hashtag-Suche #blitzer/#kontrolle u. a.",
     "typ": "IG/Threads/X/Bluesky-Suche", "takt": "stuendlich",
     "gebiet": "bundesweit, Ort nie raten", "oeffentlich": "Quelle nennen",
     "beweis": "Treffer, Sichtungen neu/Dublette"},
    {"name": "IG/FB/Telegram-Quellen + Stories",
     "typ": "Connectoren + oeffentliche Vorschau",
     "takt": "IG-DM 15 Min., FB stuendlich, Telegram 5 Min.",
     "gebiet": "alle eigenen + Quellen-Gruppen/-Accounts",
     "oeffentlich": "Quelle nennen, Kennzeichen verpixeln",
     "beweis": "neue Sichtungen, Alter <=3 Std. (Anhaenger-Story <=24)"},
    {"name": "Polizei-/Stadt-Presse Ankuendigungen",
     "typ": "Web/RSS, Mo+Fr 09:00 + Tagesmeldung 07:30",
     "takt": "alle Regionen, Kern jeder Lauf",
     "gebiet": "Mess-/Kontroll-Ankuendigungen je Gebiet",
     "oeffentlich": "ja, mit Link + Planungs-Hinweis",
     "beweis": "Regionen geprueft, neue Ankuendigungen"},
    {"name": "Blitzeranhaenger-Register",
     "typ": "blitzeranhaenger-standorte.json",
     "takt": "jeder Lauf ergaenzen, Sammelpost taeglich 07:00",
     "gebiet": "alle gemeldeten Anhaenger je Region",
     "oeffentlich": "ja", "beweis": "neue Standorte, Dedup Datum+Ort"},
    {"name": "Nachtbaustellen/Dauerbaustellen",
     "typ": "Presse/ADAC/Autobahn-API/Hessen Mobil/LBM",
     "takt": "abendlich 1 Std. vor Beginn, Hessen Mo ca. 07:24",
     "gebiet": "je Baustelle regional", "oeffentlich": "ja, mit Zeit/Richtung",
     "beweis": "Quelle + Nacht/Zeit geprueft"},
]

# Kernquellen, ohne die "keine Meldung" fuer ein Gebiet nie erlaubt ist.
KERNQUELLEN = ["Rock Antenne", "blitzer.de"]


def quellen_checkliste() -> dict:
    """Alle Quellen/APIs mit Takt und Beweis-Pflicht ausgeben."""
    return {"anzahl": len(QUELLEN_APIS),
            "kernquellen": KERNQUELLEN,
            "quellen": QUELLEN_APIS,
            "regel": "Vor jedem :55-Update alle faelligen Quellen frisch "
                     "pruefen, Beweis je Quelle, Watermark nur bei "
                     "Erfolg, Luecke ehrlich nennen."}


def keine_meldung_erlaubt_voll(geprueft_frisch: list[str],
                               faellig: list[str]) -> dict:
    """'Keine Meldung' nur, wenn alle faelligen Quellen frisch geprueft."""
    fehlend = sorted(set(faellig) - set(geprueft_frisch))
    kern_fehlt = sorted(set(KERNQUELLEN) - set(geprueft_frisch))
    ok = not fehlend and not kern_fehlt
    return {"keine_meldung_erlaubt": ok, "fehlend": fehlend,
            "kern_fehlt": kern_fehlt,
            "hinweis": "alle faelligen Quellen frisch" if ok else
                       "Luecke ehrlich nennen, keine Ruhe behaupten"}


def pruefe_zuordnung(ort: str, ziel_gebiet: str) -> dict:
    """Prueft eine Ort->Ziel-Zuordnung gegen die festen Korrekturen."""
    o, z = ort.strip().lower(), ziel_gebiet.strip().lower()
    regel = FESTE_ZUORDNUNG.get(o)
    if regel is None:
        return {"ort": ort, "ziel": ziel_gebiet, "ok": None,
                "hinweis": "keine feste Regel - geografisch pruefen, nie raten"}
    if any(v in z for v in regel["verboten"]):
        return {"ort": ort, "ziel": ziel_gebiet, "ok": False,
                "hinweis": f"VERBOTEN: {ort} gehoert nicht nach {ziel_gebiet} "
                           f"(erlaubt: {', '.join(regel['erlaubt'])})"}
    if any(e in z for e in regel["erlaubt"]):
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
    p.add_argument("--quellen", action="store_true",
                   help="alle Quellen/APIs mit Takt+Beweis ausgeben")
    args = p.parse_args()
    if args.quellen:
        print(json.dumps(quellen_checkliste(), ensure_ascii=False, indent=2))
        return 0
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
             pruefe_zuordnung("Mulhouse", "Freiburg-Loerrach-Basel-Colmar-Mulhouse"),
             pruefe_zuordnung("Mulhouse", "Wien"),
             pruefe_zuordnung("Peine", "Hannover-Hildesheim"),
             pruefe_zuordnung("Wien", "Wien")]
    assert tests[0]["ok"] is False and tests[2]["ok"] is False
    assert tests[1]["ok"] is True and tests[3]["ok"] is True
    assert tests[4]["ok"] is True and tests[5]["ok"] is False and tests[6]["ok"] is True
    print(__doc__)
    print("Selbsttest feste Korrekturen:", json.dumps(tests, ensure_ascii=False))
    print("Nicht verfehlen:", ", ".join(NICHT_VERFEHLEN))
    print("Neue Blitzer-Ziele 16.12.2026:", len(NEUE_BLITZER_ZIELE_2026_12_16),
          "-", ", ".join(NEUE_BLITZER_ZIELE_2026_12_16))
    print("OePNV-Ticker (Ausnahme):", len(OEPNV_TICKER),
          "-", ", ".join(OEPNV_TICKER))
    print("Soll Stunden-Update: 189 oeffentlich + 1 intern")
    assert len(NEUE_BLITZER_ZIELE_2026_12_16) == 46
    assert "ÖPNV.Münster" in OEPNV_TICKER
    assert "verknuepfter_kanal" not in AUSNAHMEN
    print("Quellen/APIs:", len(QUELLEN_APIS),
          "-", ", ".join(q["name"] for q in QUELLEN_APIS))
    assert keine_meldung_erlaubt_voll(
        KERNQUELLEN + ["Autobahn-API"], KERNQUELLEN + ["Autobahn-API"]
    )["keine_meldung_erlaubt"] is True
    assert keine_meldung_erlaubt_voll(
        KERNQUELLEN, KERNQUELLEN + ["NINA/KATWARN/BIWAPP"]
    )["keine_meldung_erlaubt"] is False
    return 0


if __name__ == "__main__":
    sys.exit(main())

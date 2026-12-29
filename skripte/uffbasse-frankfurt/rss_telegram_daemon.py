#!/usr/bin/env python3
"""Tokenfreier Standalone-Dienst: RSS/Bluesky -> Telegram (Klaus 27.12.2026 00:24 CET).

Kein Agent-Cron pro Lauf. Quellen (frei, kein Key):
- Presseportal Blaulicht global + Dienststellen (wie rss_verkehr.py)
- Polizei Berlin/Brandenburg/Hamburg RSS, Stadt Wiesbaden RSS
- ASFINAG Verkehr (Atom)
- VIZ Berlin offiziell via Bluesky @vizberlin.bsky.social (Public API, kein Login;
  X direkt nur mit bezahlter API/Scraping -> nicht genutzt, kein Token-Handover)
- Google News RSS-Suchen (Klaus 27.12.2026 00:34 CET): Topics Verkehr/Blitzer/
  Autobahn/OePNV-Bahn/Wetter/Rhein-Main/Berlin/Ausland-Fernstrassen, Abruf alle
  30 Min., Alter <=6 Std., strenger Ereignis-/Spamfilter, Dedup persistent.
  Nicht-akute Treffer werden gebuendelt (06-22 Uhr, alle 2 Std. im :05-Fenster,
  ein Sammelpost je Ziel, max. 8 Meldungen), akut nur Grosslage sofort einzeln.
  Erster Lauf seedet Bestand (keine Alt-Flut).

Routing: Filter erkennt Ort/Autobahn/Region, verteilt in Stadtgruppe +
Bundesland-Kanal + Autobahn-Spiegel, wo sicher ableitbar. Nie Ort raten.
Vor jedem Post Live-Titel per getChat pruefen; passt Titel nicht zum
erwarteten Gebiet, wird nicht gepostet. Berlin nur BlitzerBerlin-Kanal
(Forward nach Blitzer030), nie direkt Blitzer030, nie alte Berlin-Gruppe.
Dedup persistent eigene State-Datei + gepostete IDs in rss-verkehr-seen.json
(Monitor-Dedup). Keine Fahrdienst-Werbung, keine internen/ukrainischen Ziele.
Bot-Token nur ueber telegram_post.py/dynamic_credentials (Surrogate).

Aufruf: --seed | --once [--dry-run] | --daemon [--interval 300]
State/Log: hidden_files/uffbasse/rss-telegram-daemon-state.json / .log.jsonl
Stop: kill $(cat hidden_files/uffbasse/rss-telegram-daemon.pid)
"""
import argparse, fcntl, hashlib, json, re, subprocess, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE = Path.home() / "workspace/instagram/uffbasse-frankfurt"
HIDDEN = Path.home() / "workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse"
STATE = HIDDEN / "rss-telegram-daemon-state.json"
LOG = HIDDEN / "rss-telegram-daemon.log.jsonl"
PID = HIDDEN / "rss-telegram-daemon.pid"
LOCK = HIDDEN / "rss-telegram-daemon.lock"
RSS_SEEN = HIDDEN / "rss-verkehr-seen.json"
QUEUE = HIDDEN / "rss-telegram-queue.tsv"
GAS_CONFIG = HIDDEN / "gas-queue-config.json"  # {endpoint, secret}, nie in Git  # Sheets-Spaltenstruktur: source|||published|||feed|||title|||url|||content|||status
UFF_STATE = HIDDEN / "state.json"
sys.path.insert(0, str(BASE))
import telegram_post  # noqa: E402

UA = {"User-Agent": "Uffbasse-Monitor/1.0 (RSS Telegram Daemon)"}
FEEDS = [
    ("Presseportal Blaulicht", "https://www.presseportal.de/rss/blaulicht.rss2", ""),
    ("Feuerwehr Frankfurt am Main", "https://www.presseportal.de/rss/dienststelle_116052.rss2", "Frankfurt"),
    ("Feuerwehr Mainz", "https://www.presseportal.de/rss/dienststelle_171463.rss2", "Mainz"),
    ("Feuerwehr Stuttgart", "https://www.presseportal.de/rss/dienststelle_161590.rss2", "Stuttgart"),
    ("Stadt Wiesbaden RSS", "https://www.wiesbaden.de/?sp%3Aout=rss", "Wiesbaden"),
    ("Polizeipräsidium Frankfurt am Main", "https://www.presseportal.de/rss/dienststelle_4970.rss2", "Frankfurt"),
    ("Polizeipräsidium Südosthessen", "https://www.presseportal.de/rss/dienststelle_43561.rss2", "Offenbach"),
    ("Polizeipräsidium Südhessen", "https://www.presseportal.de/rss/dienststelle_4969.rss2", "Darmstadt"),
    ("Polizeipräsidium Westhessen", "https://www.presseportal.de/rss/dienststelle_43562.rss2", "Wiesbaden"),
    ("Polizei Mainz", "https://www.presseportal.de/rss/dienststelle_117705.rss2", "Mainz"),
    ("Polizei Hamburg", "https://www.presseportal.de/rss/dienststelle_6337.rss2", "Hamburg"),
    ("Polizei Berlin", "https://www.berlin.de/polizei/polizeimeldungen/index.php/rss", "Berlin"),
    ("Polizei Brandenburg", "https://polizei.brandenburg.de/pressemeldungen/rss", "Brandenburg"),
]
RELEVANT = re.compile(r"(sperr|vollsperr|umleitung|unfall.*(sperr|stau|behinder)|stau|geisterfahrer|"
                      r"falschfahrer|geschwindigkeitskontrolle|messstelle|blitzer|radarkontrolle|"
                      r"verkehrskontrolle|alkoholkontrolle|drogenkontrolle|evakuier|bombenentschärfung|"
                      r"verkehrsbehinder|fahrbahn.*(gesperrt|blockiert)|blockiert|gesperrt)", re.I)
EXCLUDE = re.compile(r"(zeugen|hinweise erbeten|unfallflucht|einbruch|diebstahl|vermisst|fahndung|betrug|"
                     r"raub|körperverletzung|festnahme|bilanz|verstorben|gesucht|schienenersatzverkehr)", re.I)
STRONG = re.compile(r"(sperr|umleitung|geisterfahrer|falschfahrer|evakuier|blockiert)", re.I)
OEPNV_ONLY = re.compile(r"(s-bahn|u-bahn|tram|straßenbahn|buslinie|ersatzverkehr|zugausfall|"
                        r"verspätung.*(bahn|zug)|bahnverkehr)", re.I)
ROAD_RE = re.compile(r"\b(A|B)\s?(\d{1,3})\b")
# Stadt -> (Bundesland-Name im Ziel-Titel, Hauptgruppe Rhein-Main?)
CITY_LAND = {"Frankfurt": ("Hessen", True), "Wiesbaden": ("Hessen", True),
             "Darmstadt": ("Hessen", True), "Offenbach": ("Hessen", True),
             "Hanau": ("Hessen", True), "Mainz": ("Rheinland-Pfalz", True),
             "Stuttgart": ("Baden-Württemberg", False), "Hamburg": (None, False)}
MAIN_ID = -1001201641884
BERLIN_CHANNEL = -1001398228940   # BlitzerBerlin, Forward -> Blitzer030
AUTOBAHN_CHANNEL = -1001385426530
AUTOBAHN_GROUP = -1001313009281
OESTERREICH = -1005655619854
EUROPA = -1001316443140
BRANDENBURG = -1005720049058
RHEINMAIN_AKTUELL = -1001377621906
BAHN_TICKER = -1005637985891
BERLIN_TZ = ZoneInfo("Europe/Berlin")
# Google News: (Topic, Suchanfrage). when:1d + eigener 6h-Filter gegen Altes.
GOOGLE_TOPICS = [
    ("Blitzer/Kontrollen", 'Blitzer OR Geschwindigkeitskontrolle OR Verkehrskontrolle OR Radarkontrolle Polizei when:1d'),
    ("Autobahn", 'Autobahn Vollsperrung OR Geisterfahrer OR Falschfahrer OR Massenunfall OR Stau when:1d'),
    ("ÖPNV/Bahn", 'Bahn OR S-Bahn OR ÖPNV Streik OR Großstörung OR Sperrung OR Zugausfälle when:1d'),
    ("Wetter/Unwetter", 'Unwetterwarnung OR Wetterwarnung OR Glatteis OR Hochwasser OR Sturmwarnung when:1d'),
    ("Rhein-Main", 'Frankfurt OR Wiesbaden OR Mainz OR Darmstadt OR Offenbach OR Hanau Sperrung OR Unfall OR Stau OR Kontrolle when:1d'),
    ("Berlin", 'Berlin Sperrung OR Verkehrsunfall OR Stau OR Kontrolle when:1d'),
    ("Ausland Fernstraßen", 'Österreich OR Schweiz OR Niederlande OR Belgien OR Polen OR Tschechien OR Italien Autobahn OR Fernstraße Sperrung OR Unfall OR Stau when:1d'),
]
GOOGLE_FETCH_MIN = 30          # Abruf-Takt
GOOGLE_MAX_AGE_H = 6.0
GOOGLE_BUNDLE_HOURS = (6, 22)  # Buendel nur 06-22 Uhr, alle 2 Std. :05-Fenster
GOOGLE_ACUTE = re.compile(r"(vollsperr|totalsperre|geisterfahrer|falschfahrer|evakuier|"
                          r"bombenentschärfung|großbrand|massenunfall|hochwasser|"
                          r"unwetterwarnung|streik.*(bundesweit|bahn)|großstörung)", re.I)
GOOGLE_EVENT = re.compile(r"(sperr|gesperrt|stau|unfall|geisterfahrer|falschfahrer|"
                          r"geschwindigkeitskontrolle|verkehrskontrolle|radarkontrolle|"
                          r"blitzeranhänger|messanhänger|streik|großstörung|zugausf|"
                          r"unwetter|glatteis|hochwasser|sturmwarnung|wetterwarnung|"
                          r"evakuier|großbrand|umleitung|blockiert)", re.I)
GOOGLE_EXCLUDE = re.compile(r"(wettervorhersage|regenradar|14-tage|blitzerstandorte|"
                            r"blitzerwarner|warnapp|bußgeld|ratgeber|so vermeiden|"
                            r"gewinnspiel|rabatt|angebot|kaufen|testbericht|"
                            r"meinung|kommentar|politik|legalisieren|abzocke|"
                            r"horoskop|rezept|promi|fußball|transfer|stauprognose|prognose|staumelder|verkehrslage.*überblick|"
                            r"aktuelle lage|pegel|wasserstand|niedrigwasser|2027|2028)", re.I)
# Stadt -> (Land, Hauptgruppe?) fuer Google-Routing, nur exakter Name im Titel
GOOGLE_CITIES = {
    "Frankfurt": ("Hessen", True), "Wiesbaden": ("Hessen", True),
    "Darmstadt": ("Hessen", True), "Offenbach": ("Hessen", True),
    "Hanau": ("Hessen", True), "Mainz": ("Rheinland-Pfalz", True),
    "Aschaffenburg": ("Bayern", False), "Köln": ("Nordrhein-Westfalen", False),
    "Düsseldorf": ("Nordrhein-Westfalen", False), "Dortmund": ("Nordrhein-Westfalen", False),
    "Essen": ("Nordrhein-Westfalen", False), "München": ("Bayern", False),
    "Nürnberg": ("Bayern", False), "Stuttgart": ("Baden-Württemberg", False),
    "Karlsruhe": ("Baden-Württemberg", False), "Mannheim": ("Baden-Württemberg", False),
    "Hamburg": (None, False), "Hannover": ("Niedersachsen", False),
    "Bremen": ("Niedersachsen", False), "Leipzig": ("Sachsen", False),
    "Dresden": ("Sachsen", False), "Chemnitz": ("Sachsen", False),
    "Magdeburg": ("Sachsen-Anhalt", False), "Potsdam": ("Brandenburg", False),
    "Kassel": ("Hessen", False), "Gießen": ("Hessen", False),
    "Koblenz": ("Rheinland-Pfalz", False), "Trier": ("Rheinland-Pfalz", False),
    "Freiburg": ("Baden-Württemberg", False), "Augsburg": ("Bayern", False),
    "Würzburg": ("Bayern", False), "Regensburg": ("Bayern", False),
}
GOOGLE_LANDS = ["Hessen", "Rheinland-Pfalz", "Baden-Württemberg", "Bayern",
                "Nordrhein-Westfalen", "Niedersachsen", "Sachsen-Anhalt",
                "Sachsen", "Brandenburg", "Thüringen", "Schleswig-Holstein",
                "Mecklenburg-Vorpommern", "Saarland"]
GOOGLE_FOREIGN = {"Österreich": (-1005655619854, "Österreich"),
                  "Schweiz": (-1005699619432, "Schweiz"),
                  "Niederlande": (-1005907579191, "NL"),
                  "Belgien": (-1005713539943, "BE"),
                  "Polen": (-1005917134993, "PL"),
                  "Tschechien": (-1005600958602, "CZ"),
                  "Italien": (-1005666868364, "IT")}
# GAS-RSS-Queue (Klaus 28.12.2026 20:13 CET): Queue-Reader + Direkt-Spiegel
# derselben Auslands-Feeds, bis Klaus Web-App/Freigabe eingerichtet hat.
# Dedup ueber identischen Titel-Fingerprint in beiden Wegen.
GAS_SOURCE_COUNTRY = {"Google News AT Verkehr": "Österreich", "ASFINAG": "Österreich",
    "Google News CH Verkehr": "Schweiz", "Google News NL Verkeer": "Niederlande",
    "Google News PL Ruch": "Polen", "Google News BE Verkeer": "Belgien",
    "Google News CZ Doprava": "Tschechien", "Google News IT Traffico": "Italien",
    "Google News HU Forgalom": "Ungarn", "Google News DK Trafik": "Dänemark",
    "Google News SI Promet": "Slowenien", "Google News FR Trafic": "Frankreich",
    "Google News ES Tráfico": "Spanien", "Google News PT Trânsito": "Portugal",
    "Google News HR Promet": "Kroatien", "Google News SK Doprava": "Slowakei",
    "Google News LU Trafic": "Luxemburg"}
COUNTRY_FLAG = {"Österreich": "🇦🇹", "Schweiz": "🇨🇭", "Niederlande": "🇳🇱",
    "Belgien": "🇧🇪", "Polen": "🇵🇱", "Tschechien": "🇨🇿", "Italien": "🇮🇹",
    "Ungarn": "🇭🇺", "Dänemark": "🇩🇰", "Slowenien": "🇸🇮", "Frankreich": "🇫🇷",
    "Spanien": "🇪🇸", "Portugal": "🇵🇹", "Kroatien": "🇭🇷", "Slowakei": "🇸🇰",
    "Luxemburg": "🇱🇺"}
# Klaus 28.12.2026 20:24: Rest-Europa nur relevant/akut, kein 3-km-Stau.
# Kernlaender AT/CH/CZ/HU/NL/BE/DK/SI/PL/IT/FR: relevante Fernstrassen-Lagen.
# Relevanz = Vollsperrung/Sperrung (auch Aus-/Auffahrt), Geisterfahrer,
# schwerer/toedlicher Unfall, lange Sperrung, Blockabfertigung, Kettenpflicht.
# Reiner Stau nur ab 10 km oder 60 Min. oder als gross/schwer bezeichnet.
FOREIGN_CORE = {"Österreich","Schweiz","Tschechien","Ungarn","Niederlande",
    "Belgien","Dänemark","Slowenien","Polen","Italien","Frankreich"}
RELEVANT_FOREIGN = re.compile(
    r"(vollsperr|totalsperre|gesperrt|sperrung|ausfahrt|auffahrt|geisterfahrer|"
    r"falschfahrer|schwer|tödlich|verletzte|massenunfall|blockabfertigung|"
    r"kettenpflicht|schneekette|unfall|"
    r"volledig dicht|afgesloten|zwaar ongeval|ongeval|"
    r"accident|fermée|fermeture|sortie fermée|"
    r"wypadek|zamknięt|zablokowan|nie żyje|nehoda|uzavírka|incidente|chiusa|"
    r"baleset|lezárva|ulykke|spærret|nesreča|zaprta|"
    r"accidente|cortada|cierre|acidente|encerrada|"
    r"prometna nesreća|zatvorena|nehoda|uzavretá|"
    r"gros bouchon|grote file|zwaar|heavy traffic)", re.I)
JAM_ONLY = re.compile(r"(stau|file|korek|coda|torlódás|zastoj|\bkø\b|bouchon|"
                      r"atasco|fila|zápcha|kolona|embouteillage)", re.I)
ROAD_CONTEXT = re.compile(
    r"(autobahn|schnellstraße|snelweg|autostrada|dálnice|autópálya|motorvej|"
    r"avtocesta|autoroute|autopista|autoestrada|autocesta|diaľnica|főút|"
    r"fernstraße|landstraße|hauptstraße|\b[AMNE]\s?\d{1,3}\b|\b(DK|DW)\s?\d{1,3}\b|tunnel|pass)", re.I)
def foreign_relevant(title, source):
    country = GAS_SOURCE_COUNTRY.get(source, "")
    if re.search(r"(gyárban|fabrik|factory|usine|fábrica|tvornica)", title, re.I):
        return False
    if not ROAD_CONTEXT.search(title) and not re.search(
            r"(vollsperr|geisterfahrer|falschfahrer|blockabfertigung|kettenpflicht)", title, re.I):
        return False
    if RELEVANT_FOREIGN.search(title):
        return True
    m = re.search(r"(\d+)\s*km", title, re.I)
    if m and int(m.group(1)) >= 10:
        return True
    m = re.search(r"(\d+)\s*(min|uur|heure|hora|minut)", title, re.I)
    if m and int(m.group(1)) >= 60:
        return True
    # Kernlaender: Kontrolle/Blitzer auf Fernstrasse bleibt relevant
    if country in FOREIGN_CORE and re.search(
            r"(kontrolle|blitzer|controle|kontrola|contrôle|ellenőrzés|kontrol)", title, re.I):
        return True
    return False
GAS_FOREIGN_FEEDS = [
    ("Google News AT Verkehr", "Österreich Autobahn OR Schnellstraße Sperrung OR Unfall OR Stau OR Kontrolle OR Geisterfahrer when:1d", "de", "AT"),
    ("Google News CH Verkehr", "Schweiz Autobahn Gotthard OR Brenner OR San Bernardino Sperrung OR Unfall OR Stau OR Kontrolle when:1d", "de", "CH"),
    ("Google News NL Verkeer", "Nederland snelweg file OR ongeluk OR afsluiting OR controle when:1d", "nl", "NL"),
    ("Google News PL Ruch", "Polska autostrada wypadek OR korek OR zamknięta OR kontrola when:1d", "pl", "PL"),
    ("Google News BE Verkeer", "België snelweg file OR ongeval OR afgesloten OR controle when:1d", "nl", "BE"),
    ("Google News CZ Doprava", "Česko dálnice nehoda OR kolona OR uzavírka OR kontrola when:1d", "cs", "CZ"),
    ("Google News IT Traffico", "Italia autostrada incidente OR coda OR chiusa OR controllo Brennero when:1d", "it", "IT"),
    # Klaus 28.12.2026 20:23 CET: Europa internationaler, AT/CH bleiben,
    # zusaetzlich CZ/HU/NL/BE/DK/SI/PL/IT/FR Fernstrassen
    ("Google News HU Forgalom", "Magyarország autópálya baleset OR torlódás OR lezárva OR ellenőrzés when:1d", "hu", "HU"),
    ("Google News DK Trafik", "Danmark motorvej ulykke OR kø OR spærret OR kontrol when:1d", "da", "DK"),
    ("Google News SI Promet", "Slovenija avtocesta nesreča OR zastoj OR zaprta OR kontrola when:1d", "sl", "SI"),
    ("Google News FR Trafic", "France autoroute accident OR bouchon OR fermée OR contrôle when:1d", "fr", "FR"),
    # Rest-Europa (Klaus 28.12. 20:24): nur relevant/akut, Relevanzfilter unten
    ("Google News ES Tráfico", "España autopista accidente OR cortada OR cierre when:1d", "es", "ES"),
    ("Google News PT Trânsito", "Portugal autoestrada acidente OR encerrada when:1d", "pt", "PT"),
    ("Google News HR Promet", "Hrvatska autocesta nesreća OR zatvorena when:1d", "hr", "HR"),
    ("Google News SK Doprava", "Slovensko diaľnica nehoda OR uzavretá when:1d", "sk", "SK"),
    ("Google News LU Trafic", "Luxembourg autoroute accident OR fermée when:1d", "fr", "LU"),
]
GAS_EVENT = re.compile(r"(sperr|gesperrt|stau|unfall|geisterfahrer|falschfahrer|kontrolle|"
                       r"file|ongeluk|afsluiting|wypadek|korek|zamknięt|ongeval|afgesloten|"
                       r"nehoda|kolona|uzavírka|incidente|coda|chiusa|blockiert|umleitung|"
                       r"baleset|torlódás|lezárva|ulykke|spærret|nesreča|zastoj|zaprta|"
                       r"bouchon|fermée|contrôle|ellenőrzés|kontrola)", re.I)



# Klaus 28.12.2026 20:28 CET: Ausland fuer deutschsprachige Nutzer lesbar.
# Orts-/Strassennamen original, Meldungstext deutsch, Flagge + Quelle.
# Tokenfreies Verkehrs-Glossar (NL/BE/PL/CZ/IT/HU/DK/SI/FR/ES/PT/HR/SK/LU),
# kein externer Uebersetzungsdienst, keine erfundenen Details.
FOREIGN_GLOSSARY = [
    (r"balesetről|balesethez|balesetben|balesetet", "Unfall"),
    (r"autópályán|autópályára", "auf der Autobahn"),
    (r"torlódás|torlódást", "Stau"),
    (r"volledig dicht|completamente chiusa|totalmente cortada|totalmente encerrada|potpuno zatvorena|úplne uzavretá|úplně uzavřená|całkowicie zamknięta|teljesen lezárva|helt spærret|popolnoma zaprta|entièrement fermée", "vollständig gesperrt"),
    (r"spookrijder|kierowca pod prąd|řidič v protisměru|contromano|szembehajtó|spøgelsesbilist|voznik v nasprotni smeri|conducteur à contresens|conductor en sentido contrario|condutor em contramão|vozač u suprotnom smjeru|vodič v protismere", "Geisterfahrer"),
    (r"zwaar ongeval|ciężki wypadek|vážná nehoda|incidente grave|súlyos baleset|alvorlig ulykke|huda nesreča|accident grave|accidente grave|acidente grave|teška nesreća|vážna nehoda", "schwerer Unfall"),
    (r"dodelijk ongeval|wypadek śmiertelny|smrtelná nehoda|incidente mortale|halálos baleset|dødsulykke|smrtna nesreča|accident mortel|accidente mortal|acidente mortal|smrtna nesreća|smrteľná nehoda", "tödlicher Unfall"),
    (r"afrit afgesloten|zjazd zamknięty|sjezd uzavřen|uscita chiusa|kijárat lezárva|afkørsel spærret|izvoz zaprt|sortie fermée|salida cortada|saída encerrada|izlaz zatvoren|výjazd uzavretý", "Ausfahrt gesperrt"),
    (r"oprit afgesloten|wjazd zamknięty|nájezd uzavřen|entrata chiusa|felhajtó lezárva|tilkørsel spærret|uvoz zaprt|entrée fermée|entrada cortada|entrada encerrada|ulaz zatvoren|vjazd uzavretý", "Auffahrt gesperrt"),
    (r"sneeuwkettingen|łańcuchy śniegowe|sněhové řetězy|catene da neve|hólánc|snekæder|snežne verige|chaînes à neige|cadenas de nieve|correntes de neve|lanci za snijeg|snehové reťaze", "Schneekettenpflicht"),
    (r"ongeluk|ongeval|wypadek|nehoda|incidente|baleset|ulykke|nesreča|accident|accidente|acidente|nesreća", "Unfall"),
    (r"afgesloten|afsluiting|zamknięta|zamknięty|uzavírka|uzavřená|uzavřen|chiusa|chiuso|lezárva|lezárás|spærret|afspærring|zaprta|zaprtje|fermée|fermé|fermeture|cortada|cierre|encerrada|encerramento|zatvorena|zatvoren|uzavretá|uzavretý", "gesperrt"),
    (r"file|korek|kolona|coda|torlódás|kø|zastoj|bouchon|atasco|fila|zápcha|gužva", "Stau"),
    (r"snelweg|autostrada|dálnice|autópálya|motorvej|avtocesta|autoroute|autopista|autoestrada|autocesta|diaľnica", "Autobahn"),
    (r"controle|kontrola|controllo|ellenőrzés|kontrol|contrôle|control|controlo|kontrola", "Kontrolle"),
    (r"flitser|fotoradar|radar|autovelox|traffipax|fartkontrol|hitrostna kontrola|radar automatique", "Blitzer"),
    (r"omleiding|objazd|objížďka|deviazione|terelés|omkørsel|obvoz|déviation|desvío|desvio|obilazak|obchádzka", "Umleitung"),
    (r"werkzaamheden|roboty drogowe|práce na silnici|lavori|útmunka|vejarbejde|dela na cesti|travaux|obras|radovi|práce na ceste", "Baustelle"),
    (r"gladheid|gołoledź|náledí|ghiaccio|jeges út|glatføre|poledica|verglas|hielo|gelo|poledica|poľadovica", "Glatteis"),
    (r"sneeuw|śnieg|sníh|neve|hó|sne|sneg|neige|nieve|neve|snijeg|sneh", "Schnee"),
    (r"richting|w kierunku|směr|direzione|irány|retning|smer|direction|dirección|direção|smjer|smer", "Richtung"),
    (r"bij|koło|u|presso|közelében|ved|pri|près de|cerca de|perto de|kod|pri", "bei"),
    (r"vertraging|opóźnienie|zpoždění|ritardo|késés|forsinkelse|zamuda|retard|retraso|atraso|kašnjenje|meškanie", "Verspätung"),
    (r"uur|godziny|hodiny|ore|óra|timer|ur|heures|horas|horas|sati|hodín", "Stunden"),
    (r"minuten|minut|minut|minuti|perc|minutter|minut|minutes|minutos|minutos|minuta|minút", "Minuten"),
]
FOREIGN_CATEGORY = [
    (r"geisterfahrer|spookrijder|pod prąd|protisměru|contromano|szembehajtó|spøgelsesbilist|nasprotni smeri|contresens|sentido contrario|contramão|suprotnom smjeru|protismere", "Geisterfahrer"),
    (r"vollsperr|totalsperre|volledig dicht|całkowicie zamknięta|úplně uzavřená|completamente chiusa|teljesen lezárva|helt spærret|popolnoma zaprta|entièrement fermée|totalmente cortada|totalmente encerrada|potpuno zatvorena|úplne uzavretá", "Vollsperrung"),
    (r"ausfahrt|afrit|zjazd|sjezd|uscita|kijárat|afkørsel|izvoz|sortie|salida|saída|izlaz|výjazd", "Ausfahrt gesperrt"),
    (r"auffahrt|oprit|wjazd|nájezd|entrata|felhajtó|tilkørsel|uvoz|entrée|entrada|ulaz|vjazd", "Auffahrt gesperrt"),
    (r"kettenpflicht|sneeuwkettingen|łańcuchy|sněhové řetězy|catene|hólánc|snekæder|snežne verige|chaînes|cadenas|correntes|lanci|snehové reťaze", "Schneekettenpflicht"),
    (r"blockabfertigung", "Blockabfertigung"),
    (r"tödlich|dodelijk|śmiertelny|smrtelná|mortale|halálos|døds|smrtna|mortel|mortal|smrteľná", "tödlicher Unfall"),
    (r"schwer|zwaar|ciężki|vážná|grave|súlyos|alvorlig|huda|teška|vážna", "schwerer Unfall"),
    (r"unfall|ongeluk|ongeval|wypadek|nehoda|incidente|baleset|ulykke|nesreča|accident|accidente|acidente|nesreća", "Unfall"),
    (r"gesperrt|sperrung|afgesloten|afsluiting|zamknięt|uzavírka|uzavřen|chiusa|chiuso|lezárva|lezárás|spærret|afspærring|zaprta|zaprtje|fermée|fermeture|cortada|cierre|encerrada|zatvorena|uzavretá", "Sperrung"),
    (r"kontrolle|blitzer|controle|kontrola|controllo|ellenőrzés|kontrol|contrôle|flitser|fotoradar|autovelox", "Kontrolle/Blitzer"),
    (r"stau|file|korek|kolona|coda|torlódás|\bkø\b|zastoj|bouchon|atasco|fila|zápcha", "Stau"),
    (r"umleitung|omleiding|objazd|objížďka|deviazione|terelés|omkørsel|obvoz|déviation|desvío|desvio|obilazak|obchádzka", "Umleitung"),
]
def german_foreign_title(title, source):
    """Deutsch lesbare Fassung; AT/CH (deutsch) unveraendert.
    Format: Kategorie + Strasse/Ort original, dann Original in Klammern,
    damit nichts erfunden wird und Namen auffindbar bleiben."""
    country = GAS_SOURCE_COUNTRY.get(source, "")
    if not country or country in ("Österreich", "Schweiz"):
        return title
    cat = next((de for pat, de in FOREIGN_CATEGORY if re.search(pat, title, re.I)), "Verkehrsmeldung")
    road = re.search(r"\b([AMNED])\s?(\d{1,3})\b", title)
    road_txt = f" {road.group(1)}{road.group(2)}" if road else ""
    km = re.search(r"(\d+)\s*km", title, re.I)
    extra = f", {km.group(1)} km Stau" if km and cat != "Stau" else (f" {km.group(1)} km" if km else "")
    translated = title
    for pat, de in FOREIGN_GLOSSARY:
        translated = re.sub(r"(?<!\w)(?:" + pat + r")(?!\w)", de, translated, flags=re.I)
    # Klaus 29.12.2026 12:58 CET: fremdsprachige Meldung IMMER
    # zusaetzlich auf Deutsch - eigene deutsche Zeile zuerst,
    # Original darunter (nie nur fremdsprachig, nie Original ersetzen).
    if translated.lower() != title.lower():
        return f"\U0001F1E9\U0001F1EA {cat}{road_txt}{extra} – {translated}\nOriginal: {title}"
    return f"\U0001F1E9\U0001F1EA {cat}{road_txt}{extra} ({country})\nOriginal: {title}"


# Klaus 28.12.2026 20:28 CET: Schweiz dreisprachig DE/FR/IT.
# DE Haupttext + FR/IT Kurzfassung (Kategorie + Strasse), Namen original.
SWISS_CATEGORY = [
    (r"geisterfahrer|falschfahrer|contresens|contromano", ("Geisterfahrer", "Conducteur à contresens", "Contromano")),
    (r"vollsperr|totalsperre|fermeture totale|chiusura totale", ("Vollsperrung", "Fermeture totale", "Chiusura totale")),
    (r"ausfahrt.*gesperrt|gesperrt.*ausfahrt|sortie fermée|uscita chiusa", ("Ausfahrt gesperrt", "Sortie fermée", "Uscita chiusa")),
    (r"kettenpflicht|schneekette|chaînes à neige|catene da neve", ("Schneekettenpflicht", "Chaînes à neige obligatoires", "Catene da neve obbligatorie")),
    (r"blockabfertigung", ("Blockabfertigung", "Régulation par blocs", "Regolazione a blocchi")),
    (r"unfall|accident|incidente", ("Unfall", "Accident", "Incidente")),
    (r"gesperrt|sperrung|fermée|fermeture|chiusa|chiusura", ("Sperrung", "Fermeture", "Chiusura")),
    (r"kontrolle|blitzer|radarkontrolle|contrôle|controllo|autovelox", ("Kontrolle/Blitzer", "Contrôle/radar", "Controllo/autovelox")),
    (r"stau|bouchon|coda", ("Stau", "Bouchon", "Coda")),
    (r"umleitung|déviation|deviazione", ("Umleitung", "Déviation", "Deviazione")),
    (r"baustelle|travaux|lavori", ("Baustelle", "Travaux", "Lavori")),
    (r"glatteis|verglas|ghiaccio", ("Glatteis", "Verglas", "Ghiaccio")),
]
def swiss_trilingual(title):
    cat = next((v for pat, v in SWISS_CATEGORY if re.search(pat, title, re.I)),
               ("Verkehrsmeldung", "Information trafic", "Informazione sul traffico"))
    road = re.search(r"\b([AMNE])\s?(\d{1,3})\b", title)
    road_txt = f" {road.group(1)}{road.group(2)}" if road else ""
    km = re.search(r"(\d+)\s*km", title, re.I)
    km_txt = f", {km.group(1)} km" if km else ""
    # FR/IT-Titel (nicht deutsch): deutsche Zeile zusaetzlich davor
    # (Klaus 29.12.2026 12:58 CET), Original bleibt stehen.
    if re.search(r"fermée|bouchon|sortie|entrée|contresens|chaînes|"
                 r"chiusa|coda|uscita|entrata|contromano|catene|incidente",
                 title, re.I) and not re.search(
                 r"gesperrt|unfall|stau|kontrolle|blitzer|umleitung|"
                 r"vollsperr|geisterfahrer|kettenpflicht", title, re.I):
        return (f"\U0001F1E9\U0001F1EA {cat[0]}{road_txt}{km_txt}\n{title}\n"
                f"🇫🇷 {cat[1]}{road_txt}{km_txt} · "
                f"🇮🇹 {cat[2]}{road_txt}{km_txt}")
    return (f"{title}\n🇫🇷 {cat[1]}{road_txt}{km_txt} · "
            f"🇮🇹 {cat[2]}{road_txt}{km_txt}")
def foreign_display_title(title, source):
    country = GAS_SOURCE_COUNTRY.get(source, "")
    if country == "Schweiz":
        return swiss_trilingual(title)
    return german_foreign_title(title, source)

def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def log(rec):
    rec["ts"] = datetime.now(timezone.utc).isoformat()
    with LOG.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_json(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def save_state(st):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def targets_index():
    s = load_json(UFF_STATE, {})
    idx = []
    for key in ("telegram_city_groups", "telegram_own_channels"):
        for g in s.get(key, []):
            if g.get("chat_id") and g.get("name"):
                idx.append({"name": g["name"], "chat_id": int(g["chat_id"]),
                            "city": g.get("city") or ""})
    return idx


def find_target(idx, token, prefer_city=True):
    """Ziel, dessen Inventar-Name das Gebiet enthaelt; Live-Titel wird spaeter geprueft."""
    cands = [t for t in idx if token.lower() in t["name"].lower()
             and "öpnv" not in t["name"].lower().split(token.lower())[0][-12:]]
    if prefer_city:
        exact = [t for t in cands if t["city"].lower() == token.lower()]
        if exact:
            cands = exact
    # kuerzester Name = spezifischstes Ziel, keine Kombi-Gruppen bevorzugen
    cands.sort(key=lambda t: len(t["name"]))
    return cands[0] if cands else None


def route(rep, idx):
    """Liste (chat_id, erwarteter Titel-Token, Label). Nur sichere Zuordnung."""
    out, seen_ids = [], set()

    def add(chat_id, token, label):
        if chat_id and chat_id not in seen_ids:
            seen_ids.add(chat_id)
            out.append((int(chat_id), token, label))

    blob = f"{rep['title']} {rep['text']}"
    city = rep.get("city_hint") or ""
    if rep["source"] == "ASFINAG":
        add(OESTERREICH, "Österreich", "Blitzer.Österreich")
        add(EUROPA, "Europa", "Blitzer.Europa")
        add(AUTOBAHN_CHANNEL, "Autobahnblitzer", "Autobahnblitzer-Kanal")
        add(AUTOBAHN_GROUP, "Autobahnblitzer", "Autobahnblitzer-Gruppe")
        return out
    if city == "Berlin" or rep["source"] == "VIZ Berlin (Bluesky)":
        add(BERLIN_CHANNEL, "BlitzerBerlin", "BlitzerBerlin-Kanal")
        if re.search(r"\b(Potsdam|Brandenburg|Oranienburg|Bernau|Falkensee|Königs Wusterhausen|"
                     r"Strausberg|Ludwigsfelde|Teltow|Hennigsdorf|Schönefeld)\b", blob):
            add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
    elif city == "Brandenburg":
        add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
    elif city:
        t = find_target(idx, city)
        if t:
            add(t["chat_id"], city, t["name"])
        land, main = CITY_LAND.get(city, (None, False))
        if land:
            lt = find_target(idx, land, prefer_city=False)
            if lt:
                add(lt["chat_id"], land, lt["name"])
        if main:
            add(MAIN_ID, "UFFBASSE", "Hauptgruppe 069")
    else:
        # Globaler Feed: nur exakter Stadtname aus bekannter Liste im Titel
        for known in CITY_LAND:
            if re.search(rf"\b{re.escape(known)}\b", rep["title"]):
                t = find_target(idx, known)
                if t:
                    add(t["chat_id"], known, t["name"])
                land, main = CITY_LAND[known]
                if land:
                    lt = find_target(idx, land, prefer_city=False)
                    if lt:
                        add(lt["chat_id"], land, lt["name"])
                if main:
                    add(MAIN_ID, "UFFBASSE", "Hauptgruppe 069")
                break
    if re.search(r"\bA\s?\d{1,3}\b", blob) and ("autobahn" in blob.lower()
                                                 or rep["source"] == "VIZ Berlin (Bluesky)"):
        add(AUTOBAHN_CHANNEL, "Autobahnblitzer", "Autobahnblitzer-Kanal")
        add(AUTOBAHN_GROUP, "Autobahnblitzer", "Autobahnblitzer-Gruppe")
    return out


def collect(max_age_h=3.0):
    now = datetime.now(timezone.utc)
    reports, sources = [], []
    for name, url, hint in FEEDS:
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            sources.append({"name": name, "status": f"error: {e}"})
            continue
        items = list(root.iter("item"))
        sources.append({"name": name, "status": "ok", "count": len(items)})
        for it in items:
            title, desc, link = clean(it.findtext("title")), clean(it.findtext("description")), clean(it.findtext("link"))
            try:
                pub = parsedate_to_datetime(it.findtext("pubDate") or "")
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= max_age_h):
                continue
            blob = f"{title} {desc}"
            if not RELEVANT.search(blob) or (EXCLUDE.search(blob) and not STRONG.search(blob)):
                continue
            rid = "rss-" + hashlib.sha1((link or title).encode()).hexdigest()[:16]
            reports.append({"id": rid, "source": name, "city_hint": hint, "title": title,
                            "text": desc[:500], "url": link, "published": pub.isoformat()})
    # ASFINAG Atom, nur schwere Lage
    try:
        root = ET.fromstring(fetch("https://publiccontent.asfinag.at/rss/feed/de/trafficmessages"))
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entries = root.findall("a:entry", ns)
        sources.append({"name": "ASFINAG", "status": "ok", "count": len(entries)})
        for e in entries:
            title = clean(e.findtext("a:title", "", ns))
            content = clean(e.findtext("a:content", "", ns))
            upd = e.findtext("a:updated", "", ns) or ""
            try:
                pub = datetime.fromisoformat(upd.replace("Z", "+00:00"))
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= max_age_h):
                continue
            if not re.search(r"(vollsperr|gesperrt|geisterfahrer|falschfahrer|unfall|blockiert|totalsperre)",
                             f"{title} {content}", re.I):
                continue
            rid = "asfinag-" + hashlib.sha1((e.findtext("a:id", "", ns) or title).encode()).hexdigest()[:16]
            reports.append({"id": rid, "source": "ASFINAG", "city_hint": "", "title": title,
                            "text": content[:500], "url": "", "published": pub.isoformat()})
    except Exception as e:
        sources.append({"name": "ASFINAG", "status": f"error: {e}"})
    # VIZ Berlin via Bluesky Public API (offiziell, kein Login/Token)
    try:
        data = json.loads(fetch("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
                                "?actor=vizberlin.bsky.social&limit=30"))
        feed = data.get("feed", [])
        sources.append({"name": "VIZ Berlin (Bluesky)", "status": "ok", "count": len(feed)})
        for item in feed:
            post = item.get("post", {})
            rec = post.get("record", {})
            text = clean(rec.get("text"))
            try:
                pub = datetime.fromisoformat((rec.get("createdAt") or "").replace("Z", "+00:00"))
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= max_age_h):
                continue
            if not RELEVANT.search(text):
                continue
            if OEPNV_ONLY.search(text) and not re.search(r"(straße|strasse|autobahn|\bA\d+\b|sperrung.*(straße|fahrbahn))",
                                                         text, re.I):
                continue
            rid = "viz-" + hashlib.sha1((post.get("uri") or text).encode()).hexdigest()[:16]
            reports.append({"id": rid, "source": "VIZ Berlin (Bluesky)", "city_hint": "Berlin",
                            "title": text[:180], "text": text[:500],
                            "url": "https://bsky.app/profile/vizberlin.bsky.social",
                            "published": pub.isoformat()})
    except Exception as e:
        sources.append({"name": "VIZ Berlin (Bluesky)", "status": f"error: {e}"})
    reports.sort(key=lambda r: r["published"], reverse=True)
    return reports, sources


def route_google(rep, idx):
    """Google-News-Routing: nur exakter Stadt-/Land-/Landesname im Titel."""
    out, seen_ids = [], set()

    def add(chat_id, token, label):
        if chat_id and int(chat_id) not in seen_ids:
            seen_ids.add(int(chat_id))
            out.append((int(chat_id), token, label))

    title, blob = rep["title"], f"{rep['title']} {rep['text']}"
    # Uebersichts-Ticker ("Verkehr in Hessen: ...") sind keine akute
    # Einzelmeldung, wiederholen sich und veralten schnell -> nie routen.
    if re.match(r"Verkehr in (Hessen|Mittelhessen|Nordhessen|Südhessen|"
                r"Rhein-Main|Deutschland)\b", title):
        return []
    for country, (cid, token) in GOOGLE_FOREIGN.items():
        if re.search(rf"\b{re.escape(country)}\b", title):
            add(cid, token, f"Blitzer.{token}")
            add(EUROPA, "Europa", "Blitzer.Europa")
            break
    if re.search(r"Offenbach\s+a\.?\s*d\.?\s+Queich|Offenbach an der Queich", title):
        # Offenbach a. d. Queich ist Rheinland-Pfalz, nie Offenbach/Hessen/Hauptgruppe
        lt = find_target(idx, "Rheinland-Pfalz", prefer_city=False)
        if lt:
            add(lt["chat_id"], "Rheinland-Pfalz", lt["name"])
    elif re.search(r"Frankfurt\s*\(Oder\)|Frankfurt/Oder", title):
        # Klaus 28.12.2026: Frankfurt (Oder) ist Brandenburg, nie Hauptgruppe 069
        add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
    elif re.search(r"\bBerlin\b", title):
        add(BERLIN_CHANNEL, "BlitzerBerlin", "BlitzerBerlin-Kanal")
        if re.search(r"\b(Potsdam|Brandenburg)\b", title):
            add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
    else:
        for city, (land, main) in GOOGLE_CITIES.items():
            alias = {"Köln": "Kölner", "Frankfurt": "Frankfurter", "Mainz": "Mainzer",
                     "Wiesbaden": "Wiesbadener", "München": "Münchner",
                     "Hamburg": "Hamburger", "Stuttgart": "Stuttgarter"}.get(city, city)
            if re.search(rf"\b({re.escape(city)}|{re.escape(alias)})\b", title):
                if city == "Potsdam":
                    add(BRANDENBURG, "Brandenburg", "Blitzer.Brandenburg-Uckermark")
                else:
                    t = find_target(idx, city)
                    if t:
                        add(t["chat_id"], city, t["name"])
                if land:
                    lt = find_target(idx, land, prefer_city=False)
                    if lt:
                        add(lt["chat_id"], land, lt["name"])
                if main:
                    add(MAIN_ID, "UFFBASSE", "Hauptgruppe 069")
                    add(RHEINMAIN_AKTUELL, "RheinMain", "RheinMain.Aktuell")
                break
        else:
            for land in GOOGLE_LANDS:
                if re.search(rf"\b{re.escape(land)}\b", title):
                    lt = find_target(idx, land, prefer_city=False)
                    if lt:
                        add(lt["chat_id"], land, lt["name"])
                    if land in ("Hessen", "Rheinland-Pfalz"):
                        add(RHEINMAIN_AKTUELL, "RheinMain", "RheinMain.Aktuell")
                    break
    if re.search(r"\bRhein-Main\b", title):
        add(RHEINMAIN_AKTUELL, "RheinMain", "RheinMain.Aktuell")
        add(MAIN_ID, "UFFBASSE", "Hauptgruppe 069")
    if rep["topic"] == "ÖPNV/Bahn" and re.search(
            r"(streik|großstörung|strecke gesperrt|bundesweit)", blob, re.I):
        add(BAHN_TICKER, "Bahn.Ticker", "🇩🇪 Bahn.Ticker")
    if re.search(r"\bA\s?\d{1,3}\b", blob) and re.search(
            r"(autobahn|sperr|unfall|stau|geisterfahrer)", blob, re.I):
        add(AUTOBAHN_CHANNEL, "Autobahnblitzer", "Autobahnblitzer-Kanal")
        add(AUTOBAHN_GROUP, "Autobahnblitzer", "Autobahnblitzer-Gruppe")
    return out


def collect_google_news():
    """Google News RSS je Topic; strenger Filter, Alter <=6 Std."""
    now = datetime.now(timezone.utc)
    reports, sources = [], []
    for topic, query in GOOGLE_TOPICS:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": query, "hl": "de", "gl": "DE", "ceid": "DE:de"})
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            sources.append({"name": f"Google News {topic}", "status": f"error: {e}"})
            continue
        items = list(root.iter("item"))[:25]
        kept = 0
        for it in items:
            raw_title = clean(it.findtext("title"))
            desc, link = clean(it.findtext("description")), clean(it.findtext("link"))
            src_el = it.find("source")
            publisher = clean(src_el.text if src_el is not None else "")
            title = re.sub(rf"\s+-\s+{re.escape(publisher)}$", "", raw_title) if publisher else raw_title
            try:
                pub = parsedate_to_datetime(it.findtext("pubDate") or "")
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= GOOGLE_MAX_AGE_H):
                continue
            blob = f"{title} {desc}"
            if not GOOGLE_EVENT.search(title) or GOOGLE_EXCLUDE.search(blob):
                continue
            if EXCLUDE.search(blob) and not STRONG.search(blob):
                continue
            fingerprint = hashlib.sha1(
                re.sub(r"[^a-z0-9äöüß ]", "", title.lower()).encode()).hexdigest()[:16]
            rid = "gnews-" + fingerprint
            reports.append({"id": rid, "fingerprint": fingerprint,
                            "source": f"Google News ({publisher or 'News'})",
                            "publisher": publisher, "topic": topic, "city_hint": "",
                            "title": title, "text": "", "url": link,
                            "published": pub.isoformat(),
                            "acute": bool(GOOGLE_ACUTE.search(title))})
            kept += 1
        sources.append({"name": f"Google News {topic}", "status": "ok",
                        "count": len(items), "kept": kept})
    # Cross-Topic-Dedup im Lauf
    uniq, fps = [], set()
    for r in sorted(reports, key=lambda x: x["published"], reverse=True):
        if r["fingerprint"] not in fps:
            fps.add(r["fingerprint"])
            uniq.append(r)
    return uniq, sources


def strip_publisher(title):
    """Google-News-Titel enden auf " - Publisher"/" | Publisher"; Queue behaelt
    ihn, Direkt-Spiegel strippt ihn. Einheitlich strippen, sonst kein Dedup
    zwischen Queue und Direkt-Spiegel und Publisher-Orte (Frankfurter
    Rundschau) routen falsch."""
    t = re.sub(r"\s+[\-\|]\s+[^\-\|]{2,40}$", "", (title or "").strip())
    return t.strip() or (title or "").strip()


def gas_fingerprint(title):
    t = strip_publisher(title).lower()
    return hashlib.sha1(re.sub(r"[^a-z0-9äöüß ]", "", t).encode()).hexdigest()[:16]


def route_gas(rep, idx):
    """GAS-Queue-Routing: Ausland -> Land + Europa + Autobahn-Spiegel (beide);
    Inland streng regional ueber route_google, Entwarnungen nur eigenes Gebiet."""
    country = GAS_SOURCE_COUNTRY.get(rep["source"])
    out, seen_ids = [], set()
    def add(cid, token, label):
        if cid and int(cid) not in seen_ids:
            seen_ids.add(int(cid)); out.append((int(cid), token, label))
    if country:
        # Grenzfall: deutscher Ort im Titel schlaegt Feed-Land (streng regional).
        # Auch Grenzorte ohne eigene Stadtgruppe (z. B. Siegsdorf/Bayern im
        # AT-Feed) nie ins Ausland routen.
        if re.search(r"\b(Siegsdorf|Traunstein|Rosenheim|Passau|Freilassing|"
                     r"Berchtesgaden|Garmisch|Kempten|Lindau|Füssen|Bad Reichenhall|"
                     r"Mühldorf|Altötting|Deggendorf|Straubing)\b", rep["title"]):
            rep2 = dict(rep); rep2.setdefault("topic", "Ausland Fernstraßen")
            return route_google(rep2, idx)
        for city in GOOGLE_CITIES:
            if re.search(rf"\b{re.escape(city)}\b", rep["title"]):
                rep2 = dict(rep); rep2.setdefault("topic", "Ausland Fernstraßen")
                return route_google(rep2, idx)
        if country in GOOGLE_FOREIGN:
            cid, token = GOOGLE_FOREIGN[country]
            add(cid, token, f"Blitzer.{token}")
        # HU/DK/SI/FR ohne eigenen Kanal: Europa ist das Ziel (Klaus 28.12.)
        add(EUROPA, "Europa", "Blitzer.Europa")
        if re.search(r"\bA\s?\d{1,3}\b|autobahn|snelweg|autostrada|dálnice|autópálya|motorvej|avtocesta|autoroute", f"{rep['title']} {rep['text']}", re.I):
            add(AUTOBAHN_CHANNEL, "Autobahnblitzer", "Autobahnblitzer-Kanal")
            add(AUTOBAHN_GROUP, "Autobahnblitzer", "Autobahnblitzer-Gruppe")
        return out
    rep2 = dict(rep); rep2.setdefault("topic", "Rhein-Main")
    return route_google(rep2, idx)


def _sheets_cli(*args, timeout=60):
    """Sheets-Connector-CLI (Klaus 28.12.2026 20:41: Tabelle fuer
    Connector-Konto freigeben, das Einfache). Kein Secret im Code."""
    out = subprocess.run(["/opt/hatch/bin/hatch_gws_cli", "sheets", *args],
                         capture_output=True, text=True, timeout=timeout)
    txt = out.stdout.strip()
    # CLI haengt retrieved_at an / gibt JSON; erstes JSON-Objekt parsen
    try:
        return json.loads(txt)
    except Exception:
        i = txt.find("{")
        if i >= 0:
            try:
                return json.loads(txt[i:])
            except Exception:
                pass
    raise RuntimeError((out.stderr or txt or "sheets cli leer")[:300])


def _gas_sheet_rows(cfg):
    sid = cfg.get("spreadsheet_id")
    if not sid:
        return None
    data = _sheets_cli("spreadsheets", "values", "get", "--params",
                       json.dumps({"spreadsheetId": sid,
                                   "range": "GAS-RSS-Queue!A1:I10000"}))
    if data.get("error"):
        raise RuntimeError(str(data["error"])[:300])
    vals = data.get("values", [])
    if not vals:
        return []
    head = [str(h).strip() for h in vals[0]]
    rows = []
    for n, v in enumerate(vals[1:], start=2):
        row = {head[i]: (v[i] if i < len(v) else "") for i in range(len(head))}
        row["_sheet_row"] = n
        if str(row.get("status", "")).strip() == "new":
            rows.append(row)
    return rows  # alle status=new; gepruefte Zeilen werden routed markiert


def collect_gas_queue(test_file=None):
    """Liest status=new: bevorzugt Sheets-Connector (Tabelle freigegeben),
    sonst GAS-Web-App (Config hidden) oder Test-JSON."""
    if test_file:
        data = json.loads(Path(test_file).read_text())
        rows = data.get("rows", data if isinstance(data, list) else [])
        return rows, {"status": "test_file", "rows": len(rows)}
    cfg = load_json(GAS_CONFIG, {})
    if cfg.get("spreadsheet_id"):
        try:
            rows = _gas_sheet_rows(cfg)
            return rows, {"status": "ok_sheets_connector", "rows": len(rows)}
        except Exception as e:
            return [], {"status": f"error_sheets: {e}",
                        "hint": "Tabelle IFTTT-Sammelstelle fuer Connector-Konto freigeben"}
    if not cfg.get("endpoint") or not cfg.get("secret"):
        return [], {"status": "not_configured",
                    "hint": "Tabelle fuer Connector-Konto freigeben oder GAS-Web-App bereitstellen"}
    url = cfg["endpoint"] + "?" + urllib.parse.urlencode(
        {"secret": cfg["secret"], "limit": 200})
    data = json.loads(fetch(url))
    if data.get("error"):
        return [], {"status": f"error: {data['error']}"}
    return data.get("rows", []), {"status": "ok", "rows": len(data.get("rows", []))}


def gas_mark_routed(fingerprints):
    cfg = load_json(GAS_CONFIG, {})
    if not fingerprints:
        return None
    if cfg.get("spreadsheet_id"):
        # status-Spalte G auf routed setzen (braucht Bearbeiten-Freigabe)
        rows = _gas_sheet_rows(cfg) or []
        fps = set(fingerprints)
        sheet_rows = sorted(r["_sheet_row"] for r in rows
                            if r.get("fingerprint") in fps)
        if not sheet_rows:
            return {"marked": 0}
        # Zusammenhaengende Zeilen als EIN Bereich (200 Einzel-Ranges
        # liefen 28.12. in den 60s-Timeout der Freigabekarte).
        data, start, prev = [], sheet_rows[0], sheet_rows[0]
        for n in sheet_rows[1:] + [None]:
            if n is None or n != prev + 1:
                data.append({"range": f"GAS-RSS-Queue!G{start}:G{prev}",
                             "values": [["routed"]] * (prev - start + 1)})
                start = n
            prev = n if n is not None else prev
        marked = 0
        for i in range(0, len(data), 50):
            chunk = data[i:i + 50]
            res = _sheets_cli("spreadsheets", "values", "batchUpdate", "--params",
                              json.dumps({"spreadsheetId": cfg["spreadsheet_id"]}),
                              "--json", json.dumps({"valueInputOption": "RAW",
                                                    "data": chunk}),
                              timeout=300)
            if res.get("error"):
                raise RuntimeError(str(res["error"])[:300])
            marked += sum(len(c["values"]) for c in chunk)
        return {"marked": marked, "ranges": len(data)}
    if not cfg.get("endpoint") or not cfg.get("secret"):
        return None
    req = urllib.request.Request(cfg["endpoint"], method="POST",
        data=json.dumps({"secret": cfg["secret"], "fingerprints": fingerprints}).encode(),
        headers={**UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read())


def collect_gas_foreign_direct():
    """Direkt-Spiegel der 7 GAS-Auslands-Feeds (gleiche Queries wie Code.gs)."""
    now = datetime.now(timezone.utc)
    reports, sources = [], []
    for source, query, hl, gl in GAS_FOREIGN_FEEDS:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": query, "hl": hl, "gl": gl, "ceid": f"{gl}:{hl}"})
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            sources.append({"name": source, "status": f"error: {e}"}); continue
        items = list(root.iter("item"))[:25]; kept = 0
        for it in items:
            raw = clean(it.findtext("title")); link = clean(it.findtext("link"))
            src_el = it.find("source")
            publisher = clean(src_el.text if src_el is not None else "")
            title = re.sub(rf"\s+-\s+{re.escape(publisher)}$", "", raw) if publisher else raw
            title = strip_publisher(title)
            try:
                pub = parsedate_to_datetime(it.findtext("pubDate") or "")
                if pub.tzinfo is None: pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= GOOGLE_MAX_AGE_H):
                continue
            if not GAS_EVENT.search(title) or GOOGLE_EXCLUDE.search(title):
                continue
            if not foreign_relevant(title, source):
                continue
            fp = gas_fingerprint(title)
            reports.append({"id": "gas-" + fp, "fingerprint": fp, "source": source,
                            "publisher": publisher, "topic": "Ausland Fernstraßen",
                            "city_hint": "", "title": title, "text": "", "url": link,
                            "published": pub.isoformat(),
                            "acute": bool((OEPNV_ACUTE if source in OEPNV_SOURCE_VERBUND else GOOGLE_ACUTE).search(title))})
            kept += 1
        sources.append({"name": source, "status": "ok", "count": len(items), "kept": kept})
    uniq, fps = [], set()
    for r in sorted(reports, key=lambda x: x["published"], reverse=True):
        if r["fingerprint"] not in fps:
            fps.add(r["fingerprint"]); uniq.append(r)
    return uniq, sources


# Klaus 28.12.2026 21:29 CET: Betriebsstoerungen aller Verkehrsverbuende /
# relevanter Unternehmen automatisch in GAS-Sheet-Queue aufnehmen und im
# Daemon-Rhythmus (30-Min-Fetch, akut sofort, Rest 2h-Buendel 06-22)
# weiterverteilen. GAS Code.gs enthaelt dieselben Feeds; bis Klaus die
# neue Code.gs deployed, Direkt-Spiegel derselben Feeds (Dedup Titel-FP).
# Chat None = noch kein Verbund-Kanal (Platzhalter-Bedarf): nur Unfall-
# Spiegel in normale Gruppen, Betriebsstoerung nicht in Stadtgruppe.
OEPNV_VERBUND = {
 "RMV": (-1005659556784, "RMV OR Rhein-Main-Verkehrsverbund OR traffiQ OR VGF Frankfurt OR ESWE OR HEAG mobilo OR S-Bahn Rhein-Main"),
 "RNN": (-1005887043914, "RNN Rhein-Nahe OR Rhein-Nahe-Nahverkehrsverbund OR Mainzer Mobilität OR KRN Bus"),
 "VRR": (-1006007130792, "VRR OR Verkehrsverbund Rhein-Ruhr OR Rheinbahn OR DSW21 OR Bogestra OR Ruhrbahn OR WSW mobil"),
 "VRN": (-1006053935371, "VRN OR Verkehrsverbund Rhein-Neckar OR RNV Rhein-Neckar-Verkehr"),
 "VBB": (-1006050542337, "VBB OR Verkehrsverbund Berlin-Brandenburg OR BVG OR S-Bahn Berlin OR ODEG"),
 "VRS": (-1005984482883, "VRS Verkehrsverbund Rhein-Sieg OR KVB Köln OR Stadtwerke Bonn SWB OR REVG OR RVK"),
 "HVV": (-1005758293557, "HVV OR Hamburger Verkehrsverbund OR Hamburger Hochbahn OR S-Bahn Hamburg OR AKN OR VHH"),
 "MVV": (-1005829887578, "MVV München OR Münchner Verkehrsverbund OR MVG München OR S-Bahn München"),
 "VVS": (-1005815329122, "VVS Stuttgart OR Verkehrsverbund Stuttgart OR SSB Stuttgart OR S-Bahn Stuttgart"),
 "VGN": (-1006053361111, "VGN OR Verkehrsverbund Großraum Nürnberg OR VAG Nürnberg OR infra Fürth"),
 "GVH": (-1005723755991, "GVH Hannover OR üstra OR RegioBus Hannover OR S-Bahn Hannover"),
 "MDV": (-1006025613931, "MDV OR Mitteldeutscher Verkehrsverbund OR LVB Leipzig OR HAVAG Halle OR S-Bahn Mitteldeutschland"),
 "VAB": (None, "VAB Aschaffenburg OR Verkehrsgemeinschaft Bayerischer Untermain OR Stadtwerke Aschaffenburg"),
 "VSN": (None, "VSN Goettingen OR Verkehrsverbund Süd-Niedersachsen OR GöVB"),
 "VRT": (None, "VRT Trier OR Verkehrsverbund Region Trier OR Stadtwerke Trier SWT"),
 "NVM": (None, "NVM Würzburg OR Nahverkehr Mainfranken OR WVV Würzburg"),
}
OEPNV_EVENT_Q = "Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall"
OEPNV_VERBUND_FEEDS = [
    (f"Google News ÖPNV {code}", f"{terms} {OEPNV_EVENT_Q} when:1d", "de", "DE")
    for code, (_cid, terms) in OEPNV_VERBUND.items()
]
# Freie Unternehmens-RSS zusaetzlich (wo vorhanden, kein Key)
OEPNV_DIRECT_RSS = [
    ("MVB Verkehrsmelder", "https://mvb-verkehrsmelder.de/feed/", "MDV"),
]
OEPNV_SOURCE_VERBUND = {f"Google News ÖPNV {c}": c for c in OEPNV_VERBUND}
OEPNV_SOURCE_VERBUND.update({n: c for n, _u, c in OEPNV_DIRECT_RSS})
OEPNV_EVENT = re.compile(r"(betriebsstörung|großstörung|grossstoerung|streik|sperr|ausfäll|ausfall|ersatzverkehr|unterbrech|unterbrochen|verspät|unfall|notarzteinsatz|person(en)? im gleis|oberleitung|stellwerk|signalstörung|weichenstörung|schienenbruch|polizeieinsatz|störung)", re.I)
OEPNV_EXCLUDE = re.compile(r"(fahrplanwechsel|ticket|preiserhöhung|angebot|gewinnspiel|ratgeber|prognose|neue linie|eröffnung|jubiläum|karriere|stellenangebot)", re.I)
OEPNV_ACUTE = re.compile(r"(vollsperr|großstörung|grossstoerung|streik|person(en)? im gleis|unfall|unterbrochen|ersatzverkehr|notarzteinsatz|streckensperrung)", re.I)
# Verbund -> Region fuer Unfall-Spiegel (oepnv_stadt_routing.CITY_TARGETS)
OEPNV_SPIEGEL_REGION = {"RMV":"ÖPNV.Rhein-Main","RNN":"ÖPNV.Rhein-Main",
 "VRR":"ÖPNV.Ruhrgebiet","VRN":"ÖPNV.Rhein-Neckar","VBB":"ÖPNV.Berlin",
 "VRS":"ÖPNV.Köln-Bonn","HVV":"ÖPNV.Hamburg","MVV":"ÖPNV.München",
 "VVS":"ÖPNV.Stuttgart","VGN":"ÖPNV.Nürnberg","GVH":"ÖPNV.Hannover",
 "MDV":"ÖPNV.Leipzig","VAB":"ÖPNV.VAB","VSN":"ÖPNV.VSN",
 "VRT":"ÖPNV.VRT","NVM":"ÖPNV.NVM"}

def route_oepnv_verbund(rep):
    """Verbund-Ticker-Ziele; Wiesbaden/Mainz RMV+RNN gespiegelt."""
    code = OEPNV_SOURCE_VERBUND.get(rep.get("source",""))
    out, seen_ids = [], set()
    def add(c):
        cid = OEPNV_VERBUND.get(c, (None,))[0]
        if cid and cid not in seen_ids:
            seen_ids.add(cid); out.append((cid, f"ÖPNV.{c}", f"ÖPNV.{c}"))
    if code:
        add(code)
    if re.search(r"\b(wiesbaden|mainz)\b", rep.get("title",""), re.I):
        add("RMV"); add("RNN")
    return out

def oepnv_unfall_spiegel(rep, dry=False):
    """Unfall/Sperrung mit Strassenbezug zusaetzlich regional in
    normale Gruppen (Klaus 28.12. 21:29), reine Verspaetung nie."""
    code = OEPNV_SOURCE_VERBUND.get(rep.get("source",""))
    if not code:
        return None
    try:
        from oepnv_strassen_spiegel import spiegle, klassifiziere
    except Exception as e:
        return {"error": str(e)}
    cand = {"zeile": rep["title"], "region": OEPNV_SPIEGEL_REGION[code],
            "key": "gas-" + rep.get("fingerprint",""), "station": rep["title"]}
    if not klassifiziere(cand):
        return None
    def post_fn(chat_id, text):
        res = telegram_post.call("sendMessage", {"chat_id": chat_id, "text": text})
        return (res.get("result") or {}).get("message_id") if res.get("ok") else None
    return spiegle([cand], post_fn, dry_run=dry)

def collect_oepnv_direct():
    """Direkt-Spiegel der GAS-OePNV-Feeds, bis Code.gs deployed ist."""
    now = datetime.now(timezone.utc)
    reports, sources = [], []
    feeds = [(src, "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": hl, "gl": gl, "ceid": f"{gl}:{hl}"}))
        for src, q, hl, gl in OEPNV_VERBUND_FEEDS] + \
        [(n, u) for n, u, _c in OEPNV_DIRECT_RSS]
    for source, url in feeds:
        time.sleep(1.0)  # Google-429 schonen (32 Feeds/Lauf)
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            sources.append({"name": source, "status": f"error: {e}"}); continue
        items = list(root.iter("item"))[:25]; kept = 0
        for it in items:
            raw = clean(it.findtext("title")); link = clean(it.findtext("link"))
            src_el = it.find("source")
            publisher = clean(src_el.text if src_el is not None else "")
            title = strip_publisher(raw)
            try:
                pub = parsedate_to_datetime(it.findtext("pubDate") or "")
                if pub.tzinfo is None: pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (-1 <= (now - pub).total_seconds() / 3600 <= GOOGLE_MAX_AGE_H):
                continue
            if not OEPNV_EVENT.search(title) or OEPNV_EXCLUDE.search(title):
                continue
            fp = gas_fingerprint(title)
            reports.append({"id": "gas-" + fp, "fingerprint": fp, "source": source,
                "publisher": publisher, "topic": f"ÖPNV {OEPNV_SOURCE_VERBUND[source]}",
                "city_hint": "", "title": title, "text": clean(it.findtext("description"))[:400],
                "url": link, "published": pub.isoformat(),
                "acute": bool(OEPNV_ACUTE.search(title))})
            kept += 1
        sources.append({"name": source, "status": "ok", "count": len(items), "kept": kept})
    uniq, fps = [], set()
    for r in sorted(reports, key=lambda x: x["published"], reverse=True):
        if r["fingerprint"] not in fps:
            fps.add(r["fingerprint"]); uniq.append(r)
    return uniq, sources


def format_bundle(items, label):
    lines = [f"📰 Google News – {label}"]
    for rep in items[:8]:
        flag = COUNTRY_FLAG.get(GAS_SOURCE_COUNTRY.get(rep.get("source", ""), ""), "")
        lines.append(f"• {flag + ' ' if flag else ''}[{rep['topic']}] {foreign_display_title(rep['title'], rep.get('source',''))}"
                     + (f" ({rep['publisher']})" if rep.get("publisher") else "")
                     + (f"\n{rep['url']}" if rep.get("url") else ""))
    return "\n".join(lines)[:3500]


def format_post(rep):
    icon = "👮" if re.search(r"(kontrolle|messstelle|blitzer)", rep["title"], re.I) else "🚧"
    flag = COUNTRY_FLAG.get(GAS_SOURCE_COUNTRY.get(rep.get("source", ""), ""), "")
    lines = [f"{flag + ' ' if flag else ''}{icon} {foreign_display_title(rep['title'], rep.get('source',''))}"]
    if rep["text"] and rep["text"][:120] not in rep["title"]:
        lines.append(rep["text"][:400])
    lines.append(f"Quelle: {rep['source']}" + (f" – {rep['url']}" if rep["url"] else ""))
    return "\n".join(lines)[:3500]


def live_title(chat_id):
    res = telegram_post.call("getChat", {"chat_id": chat_id})
    if res.get("ok"):
        return (res.get("result") or {}).get("title") or ""
    return None


def send_to_targets(text, targets, dry=False):
    posts = []
    for chat_id, token, label in targets:
        if dry:
            posts.append({"chat_id": chat_id, "label": label, "dry_run": True})
            continue
        title = live_title(chat_id)
        if title is None or token.lower() not in title.lower():
            posts.append({"chat_id": chat_id, "label": label,
                          "error": f"Live-Titel passt nicht: {title!r} != {token}"})
            continue
        res = telegram_post.call("sendMessage", {"chat_id": chat_id, "text": text,
                                                 "disable_web_page_preview": False})
        if res.get("ok"):
            posts.append({"chat_id": chat_id, "label": label, "live_title": title,
                          "message_id": (res.get("result") or {}).get("message_id")})
        else:
            posts.append({"chat_id": chat_id, "label": label,
                          "error": res.get("description") or str(res)[:200]})
        time.sleep(0.4)
    return posts


def run_once(dry=False, seed=False, google_force=False, gas_test_file=None):
    st = load_json(STATE, {"seen": [], "posted": [], "runs": 0})
    seen = set(st.get("seen", []))
    rss_seen = load_json(RSS_SEEN, {})
    monitor_seen = set(rss_seen.get("seen_ids", []))
    reports, sources = collect()
    idx = targets_index()
    result = {"sources": sources, "found": len(reports), "posted": [], "skipped": []}
    if seed:
        greports, gsources = collect_google_news()
        st["seen"] = sorted(seen | {r["id"] for r in reports} | {r["id"] for r in greports})
        st["seeded_at"] = datetime.now(timezone.utc).isoformat()
        st["google_news_seeded_at"] = st["seeded_at"]
        st["google_news_last_fetch"] = st["seeded_at"]
        save_state(st)
        result["seeded"] = len(reports)
        result["google_seeded"] = len(greports)
        result["sources"] = sources + gsources
        log({"event": "seed", **result})
        return result
    for rep in reports:
        if rep["id"] in seen or rep["id"] in monitor_seen:
            result["skipped"].append({"id": rep["id"], "reason": "dedup"})
            continue
        targets = route(rep, idx)
        if not targets:
            # Nicht in Monitor-Seen schreiben: Monitor darf spaeter routen.
            seen.add(rep["id"])
            result["skipped"].append({"id": rep["id"], "title": rep["title"][:80],
                                      "reason": "kein sicheres Routing"})
            continue
        text = format_post(rep)
        posts = []
        for chat_id, token, label in targets:
            if dry:
                posts.append({"chat_id": chat_id, "label": label, "dry_run": True})
                continue
            title = live_title(chat_id)
            if title is None or token.lower() not in title.lower():
                posts.append({"chat_id": chat_id, "label": label,
                              "error": f"Live-Titel passt nicht: {title!r} != {token}"})
                continue
            res = telegram_post.call("sendMessage", {"chat_id": chat_id, "text": text,
                                                     "disable_web_page_preview": False})
            if res.get("ok"):
                posts.append({"chat_id": chat_id, "label": label, "live_title": title,
                              "message_id": (res.get("result") or {}).get("message_id")})
            else:
                posts.append({"chat_id": chat_id, "label": label,
                              "error": res.get("description") or str(res)[:200]})
            time.sleep(0.4)
        ok_posts = [p for p in posts if p.get("message_id")]
        if dry or ok_posts:
            seen.add(rep["id"])
        if ok_posts:
            monitor_seen.add(rep["id"])
            st.setdefault("posted", []).append({"id": rep["id"], "title": rep["title"],
                                                "source": rep["source"], "posts": ok_posts,
                                                "at": datetime.now(timezone.utc).isoformat()})
        result["posted"].append({"id": rep["id"], "title": rep["title"][:100], "posts": posts})
    # --- Google News: 30-Min-Abruf, Seed beim ersten Mal, akut sofort, Rest Buendel ---
    now_utc = datetime.now(timezone.utc)
    last_fetch = st.get("google_news_last_fetch")
    fetch_due = google_force or dry
    if last_fetch and not fetch_due:
        try:
            fetch_due = (now_utc - datetime.fromisoformat(last_fetch)) >= timedelta(minutes=GOOGLE_FETCH_MIN)
        except Exception:
            fetch_due = True
    elif not last_fetch:
        fetch_due = True
    result["google"] = {"fetch_due": fetch_due, "found": 0, "acute_posted": [],
                        "queued": 0, "queued_titles": [], "bundles": [], "skipped": []}
    if fetch_due:
        greports, gsources = collect_google_news()
        sources.extend(gsources)
        result["google"]["found"] = len(greports)
        result["google"]["sources"] = gsources
        if not dry:
            st["google_news_last_fetch"] = now_utc.isoformat()
        if not st.get("google_news_seeded_at") and not dry:
            # Erster Lauf: Bestand seeden, keine Alt-Flut posten.
            for rep in greports:
                seen.add(rep["id"])
            st["google_news_seeded_at"] = now_utc.isoformat()
            result["google"]["seeded"] = len(greports)
            greports = []
        pending = st.setdefault("google_pending", [])
        pending_ids = {p["id"] for p in pending}
        acute_count = 0
        for rep in greports:
            if rep["id"] in seen or rep["id"] in monitor_seen or rep["id"] in pending_ids:
                result["google"]["skipped"].append({"id": rep["id"], "reason": "dedup"})
                continue
            targets = route_google(rep, idx)
            if not targets:
                seen.add(rep["id"])
                result["google"]["skipped"].append(
                    {"id": rep["id"], "title": rep["title"][:80],
                     "reason": "kein sicheres Routing"})
                continue
            if rep["acute"] and acute_count < 5:
                posts = send_to_targets(format_post(rep), targets, dry=dry)
                ok = [p for p in posts if p.get("message_id")]
                if dry or ok:
                    seen.add(rep["id"])
                    acute_count += 1
                if ok:
                    monitor_seen.add(rep["id"])
                    st.setdefault("posted", []).append(
                        {"id": rep["id"], "title": rep["title"], "source": rep["source"],
                         "posts": ok, "at": now_utc.isoformat()})
                result["google"]["acute_posted"].append(
                    {"id": rep["id"], "title": rep["title"][:100], "posts": posts})
            else:
                seen.add(rep["id"])
                if not dry:
                    pending.append({**rep, "targets": [list(t) for t in targets],
                                    "queued_at": now_utc.isoformat()})
                result["google"]["queued"] += 1
                result["google"]["queued_titles"].append(rep["title"][:100])
        # Abgelaufene Pending (>6 Std.) verwerfen
        fresh_pending = []
        for p in pending:
            try:
                age_h = (now_utc - datetime.fromisoformat(p["published"])).total_seconds() / 3600
            except Exception:
                age_h = 99
            if age_h <= GOOGLE_MAX_AGE_H:
                fresh_pending.append(p)
        st["google_pending"] = fresh_pending
        pending = fresh_pending
    else:
        pending = st.get("google_pending", [])
    # --- GAS-Queue + Auslands-Direkt-Spiegel (Klaus 28.12.2026 20:13 CET) ---
    result["gas_queue"] = {"acute_posted": [], "queued": 0, "skipped": []}
    if fetch_due:
        try:
            qrows, qstat = collect_gas_queue(test_file=gas_test_file)
        except Exception as e:
            qrows, qstat = [], {"status": f"error: {e}"}
        result["gas_queue"].update(qstat)
        greps = []
        routed_fps = []  # jede gepruefte Queue-Zeile wird routed markiert,
        # sonst bleibt der Rueckstau (status=new) fuer immer stehen und
        # das Lesefenster kommt nie bei frischen Zeilen an.
        skipped_counts = {}
        def gas_skip(reason, title=""):
            skipped_counts[reason] = skipped_counts.get(reason, 0) + 1
            if len(result["gas_queue"]["skipped"]) < 50:
                result["gas_queue"]["skipped"].append(
                    {"title": title[:60], "reason": reason})
        for row in qrows:
            title = clean(row.get("title"))
            if str(row.get("source", "")).startswith("Google News"):
                title = strip_publisher(title)
            if not title:
                if row.get("fingerprint"):
                    routed_fps.append(row["fingerprint"])
                gas_skip("kein Titel")
                continue
            try:
                pub = parsedate_to_datetime(row.get("published") or "")
                if pub.tzinfo is None: pub = pub.replace(tzinfo=timezone.utc)
            except Exception:
                try:
                    pub = datetime.fromisoformat(str(row.get("received_at")).replace("Z", "+00:00"))
                except Exception:
                    if row.get("fingerprint"):
                        routed_fps.append(row["fingerprint"])
                    gas_skip("kein Datum", title)
                    continue
            if not (-1 <= (now_utc - pub).total_seconds() / 3600 <= GOOGLE_MAX_AGE_H):
                if row.get("fingerprint"):
                    routed_fps.append(row["fingerprint"])
                gas_skip("zu alt", title)
                continue
            if row.get("source") in OEPNV_SOURCE_VERBUND:
                if not OEPNV_EVENT.search(title) or OEPNV_EXCLUDE.search(title):
                    if row.get("fingerprint"):
                        routed_fps.append(row["fingerprint"])
                    gas_skip("kein ÖPNV-Ereignis", title)
                    continue
            elif not GAS_EVENT.search(title) and not GOOGLE_EVENT.search(title):
                if row.get("fingerprint"):
                    routed_fps.append(row["fingerprint"])
                gas_skip("kein Ereignis", title)
                continue
            if row.get("source") in GAS_SOURCE_COUNTRY and not foreign_relevant(title, row.get("source","")):
                if row.get("fingerprint"):
                    routed_fps.append(row["fingerprint"])
                gas_skip("nicht relevant/akut (kein kleiner Stau)", title)
                continue
            fp = gas_fingerprint(title)
            greps.append({"id": "gas-" + fp, "fingerprint": fp,
                          "queue_fingerprint": row.get("fingerprint", ""),
                          "source": row.get("source", "GAS-Queue"), "publisher": "",
                          "topic": ("ÖPNV " + OEPNV_SOURCE_VERBUND[row["source"]]) if row.get("source") in OEPNV_SOURCE_VERBUND else ("Ausland Fernstraßen" if row.get("source") in GAS_SOURCE_COUNTRY else "Rhein-Main"),
                          "city_hint": "", "title": title,
                          "text": clean(row.get("content"))[:400], "url": row.get("url", ""),
                          "published": pub.isoformat(),
                          "acute": bool((OEPNV_ACUTE if row.get("source") in OEPNV_SOURCE_VERBUND else GOOGLE_ACUTE).search(title))})
        direct, dsources = ([], []) if gas_test_file else collect_gas_foreign_direct()
        queue_has_oepnv = any(r.get("source") in OEPNV_SOURCE_VERBUND for r in qrows)
        odirect, osources = ([], [{"name": "ÖPNV-Direktspiegel", "status": "skipped_gas_deployed"}]) if (gas_test_file or queue_has_oepnv) else collect_oepnv_direct()
        direct = direct + odirect; dsources = dsources + osources
        result["gas_queue"]["direct_sources"] = dsources
        result["gas_queue"]["direct_found"] = len(direct)
        pending = st.setdefault("google_pending", [])
        pending_ids = {p["id"] for p in pending}
        foreign_bundle = {}  # Ausland sofort buendeln, nie ueber Nacht parken
        # Dedup auch gegen bereits gepostete Titel (normalisiert): alte
        # Direkt-Posts koennen Publisher-Suffix im Titel haben.
        posted_fps = {gas_fingerprint(x.get("title", ""))
                      for x in st.get("posted", [])}
        for rep in greps + direct:
            if (rep["id"] in seen or rep["id"] in monitor_seen
                    or rep["id"] in pending_ids
                    or rep.get("fingerprint") in posted_fps):
                gas_skip("dedup", rep["title"])
                if rep.get("queue_fingerprint"):
                    routed_fps.append(rep["queue_fingerprint"])
                continue
            is_oepnv = rep.get("source") in OEPNV_SOURCE_VERBUND
            targets = route_oepnv_verbund(rep) if is_oepnv else route_gas(rep, idx)
            if is_oepnv:
                sp = oepnv_unfall_spiegel(rep, dry=dry)
                if sp:
                    result["gas_queue"].setdefault("oepnv_unfall_spiegel", []).append(
                        {"title": rep["title"][:80], "spiegel": sp})
            if not targets:
                seen.add(rep["id"])
                gas_skip("ÖPNV-Verbund ohne Kanal (Platzhalter)" if is_oepnv else "kein sicheres Routing", rep["title"])
                if rep.get("queue_fingerprint"):
                    routed_fps.append(rep["queue_fingerprint"])
                continue
            if rep["acute"]:
                posts = send_to_targets(format_post(rep), targets, dry=dry)
                ok = [p for p in posts if p.get("message_id")]
                if dry or ok:
                    seen.add(rep["id"])
                if ok:
                    monitor_seen.add(rep["id"])
                    st.setdefault("posted", []).append(
                        {"id": rep["id"], "title": rep["title"], "source": rep["source"],
                         "posts": ok, "at": now_utc.isoformat()})
                    if rep.get("queue_fingerprint"):
                        routed_fps.append(rep["queue_fingerprint"])
                result["gas_queue"]["acute_posted"].append(
                    {"id": rep["id"], "title": rep["title"][:100],
                     "targets": [t[2] for t in targets], "posts": posts})
            elif rep["source"] in GAS_SOURCE_COUNTRY:
                # Klaus 28.12.2026 20:22: Europa international fuettern.
                # Auslands-Meldungen je Ziel sofort als Buendel (30-Min-Fetch),
                # sonst verfallen sie im 06-20-Uhr-Buendelfenster ueber Nacht.
                seen.add(rep["id"])
                for t in targets:
                    foreign_bundle.setdefault(t, []).append(rep)
                result["gas_queue"]["queued"] += 1
            else:
                seen.add(rep["id"])
                if not dry:
                    pending.append({**rep, "targets": [list(t) for t in targets],
                                    "queued_at": now_utc.isoformat()})
                    pending_ids.add(rep["id"])
                    if rep.get("queue_fingerprint"):
                        routed_fps.append(rep["queue_fingerprint"])
                result["gas_queue"]["queued"] += 1
        result["gas_queue"]["foreign_bundles"] = []
        for (chat_id, token, label), items in foreign_bundle.items():
            for i in range(0, len(items), 8):  # nie kuerzen: 8er-Teile posten
                chunk = items[i:i + 8]
                posts = send_to_targets(format_bundle(chunk, label),
                                        [(chat_id, token, label)], dry=dry)
                if any(p.get("message_id") for p in posts):
                    for rep in chunk:
                        if rep.get("queue_fingerprint"):
                            routed_fps.append(rep["queue_fingerprint"])
                        monitor_seen.add(rep["id"])
                        st.setdefault("posted", []).append(
                            {"id": rep["id"], "title": rep["title"], "source": rep["source"],
                             "posts": [p for p in posts if p.get("message_id")],
                             "at": now_utc.isoformat()})
                result["gas_queue"]["foreign_bundles"].append(
                    {"label": label, "items": len(chunk),
                     "titles": [r["title"][:80] for r in chunk], "posts": posts})
        result["gas_queue"]["skipped_counts"] = skipped_counts
        if routed_fps and not dry and not gas_test_file:
            try:
                result["gas_queue"]["marked"] = gas_mark_routed(routed_fps)
            except Exception as e:
                result["gas_queue"]["mark_error"] = str(e)
    # Buendel-Fenster: 06-22 Uhr Berlin, gerade Stunde, Minute <10, einmal je Fenster
    local = now_utc.astimezone(BERLIN_TZ)
    bundle_key = local.strftime("%Y-%m-%dT%H")
    bundle_due = (GOOGLE_BUNDLE_HOURS[0] <= local.hour < GOOGLE_BUNDLE_HOURS[1]
                  and local.hour % 2 == 0 and local.minute < 10
                  and st.get("google_last_bundle") != bundle_key)
    result["google"]["bundle_due"] = bundle_due
    result["google"]["pending"] = len(pending)
    if bundle_due and pending:
        by_target = {}
        for p in pending:
            for chat_id, token, label in p["targets"]:
                by_target.setdefault((chat_id, token, label), []).append(p)
        sent_ids = set()
        for (chat_id, token, label), items in by_target.items():
            posts = send_to_targets(format_bundle(items, label),
                                    [(chat_id, token, label)], dry=dry)
            result["google"]["bundles"].append(
                {"label": label, "items": len(items[:8]), "posts": posts})
            if dry or any(p.get("message_id") for p in posts):
                sent_ids.update(p["id"] for p in items[:8])
        if not dry:
            st["google_last_bundle"] = bundle_key
            st["google_pending"] = [p for p in pending if p["id"] not in sent_ids]
            for pid in sent_ids:
                monitor_seen.add(pid)
        result["google"]["pending_after"] = len(st.get("google_pending", [])) if not dry else len(pending)
    st["seen"] = sorted(seen)[-8000:]
    st["runs"] = st.get("runs", 0) + 1
    st["last_run"] = datetime.now(timezone.utc).isoformat()
    st["last_sources"] = sources
    if not dry:
        save_state(st)
        rss_seen["seen_ids"] = sorted(monitor_seen)
        RSS_SEEN.write_text(json.dumps(rss_seen, ensure_ascii=False, indent=1))
    if not dry:
        with QUEUE.open("a") as q:
            for rep in reports:
                status = "posted" if any(x["id"] == rep["id"] and any(p.get("message_id") for p in x["posts"]) for x in result["posted"]) else "skipped/dedup"
                q.write("|||".join([rep["source"], rep["published"], rep["source"],
                                    rep["title"].replace("|", "/"), rep["url"],
                                    rep["text"].replace("|", "/")[:300], status]) + "\n")
    log({"event": "dry_run" if dry else "run", "found": result["found"],
         "posted": result["posted"], "skipped": result["skipped"],
         "google": result.get("google"), "gas_queue": result.get("gas_queue"), "sources": sources})
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--daemon", action="store_true")
    ap.add_argument("--interval", type=int, default=300)
    ap.add_argument("--gas-test-file", help="GAS-Queue-Test-JSON statt Endpoint")
    ap.add_argument("--google-force", action="store_true",
                    help="Google-News-Abruf erzwingen (Test)")
    args = ap.parse_args()
    HIDDEN.mkdir(parents=True, exist_ok=True)
    lock_f = LOCK.open("w")
    try:
        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(json.dumps({"ok": False, "error": "already running"}))
        return 1
    if args.daemon:
        PID.write_text(str(__import__("os").getpid()))
        log({"event": "daemon_start", "interval": args.interval})
        while True:
            try:
                print(json.dumps(run_once(), ensure_ascii=False), flush=True)
            except Exception as e:
                log({"event": "error", "error": str(e)})
            time.sleep(args.interval)
    else:
        print(json.dumps(run_once(dry=args.dry_run, seed=args.seed,
                                  google_force=args.google_force, gas_test_file=args.gas_test_file),
                         ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

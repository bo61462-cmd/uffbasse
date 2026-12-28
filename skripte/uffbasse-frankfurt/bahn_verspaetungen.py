#!/usr/bin/env python3
"""Fern- und Regionalverkehr >30 Min. plus Ausfälle für den Bahn.Ticker.

Klaus 14.12.2026 22:24 CET: auch Regionalzüge (RE/RB/IRE) >30 Min.,
Zugausfälle Fern+Regional außerhalb des städtischen Nahverkehrs
(keine U-Bahn/Tram/Bus – die bleiben Regional-/Stadtverkehr-Ticker;
S-Bahn-AUSFÄLLE seit Klaus 24.12.2026 22:31 CET zusätzlich hier im
Bahn.Ticker, S-Bahn-Verspätungen ab +30 Min. seit Klaus 24.12.2026
22:37 CET ebenfalls hier (kleinere S-Bahn-Verspätungen ÖPNV-Ticker).
Post-Text optisch gegliedert in post_text/candidates_text (Klaus 22:37).
und Stellwerk-/Signal-/Streckenstörungen aus API-Alerts, nichts erfinden.

Quelle ohne Key: Transitous/MOTIS (api.transitous.org, offene Fahrplan- und
Echtzeitdaten, u. a. DELFI/DB). Abgefragt werden die großen Knotenbahnhöfe;
jeder Fernzug (ICE/IC/EC/Nachtzug) erscheint dort, Dedup über Zug+Datum.
Verspätungsbegründung: nur wenn die API Alerts/Hinweise liefert (Transitous
liefert meist keine Begründung). Offizielle DB-Begründungen gibt es über
DB API Marketplace OpenBoards (kostenloser Key, DB-Client-Id/DB-Api-Key) –
ohne Key ehrlich ohne Begründung, nichts erfinden. Kein HAFAS-/bahn.de-Scraping.
Ausgabe JSON: candidates = neu oder deutlich verschlechtert (Dedup-State).

Sortierung (Klaus 14.12.2026 22:43 CET): Ausfälle zuerst, dann
Verspätungen; je Block nach Zugkategorie (ICE, IC, EC, NJ/Nightjet,
FlixTrain, TGV, RJ, sonstiger Fernverkehr, IRE, RE, RB, MEX, sonstiger
Regionalverkehr, zuletzt S-Bahnen – Klaus 22:50 CET, falls S-Bahn-
Treffer überhaupt auftauchen; städtischer Nahverkehr bleibt sonst
ÖPNV-Ticker). Ausfälle je Kategorie nach planmäßiger Zeit,
Verspätungen je Kategorie nach Verspätung absteigend, dann Planzeit.
Vollliste all_found vollständig, ggf. in Teilen posten, nichts kürzen.
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coverage_note import coverage_note

BERLIN = ZoneInfo("Europe/Berlin")
BASE = "https://api.transitous.org/api"
UA = {"User-Agent": "Uffbasse-BahnTicker/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
STATIONS = ["Berlin Hbf", "Hamburg Hbf", "München Hbf", "Köln Hbf",
            "Frankfurt (Main) Hbf", "Stuttgart Hbf", "Düsseldorf Hbf",
            "Hannover Hbf", "Leipzig Hbf", "Dresden Hbf", "Nürnberg Hbf",
            "Dortmund Hbf", "Essen Hbf", "Bremen Hbf", "Mannheim Hbf",
            "Karlsruhe Hbf", "Freiburg Hbf", "Kassel-Wilhelmshöhe",
            "Würzburg Hbf", "Erfurt Hbf", "Halle (Saale) Hbf", "Bonn Hbf",
            "Augsburg Hbf", "Regensburg Hbf", "Ulm Hbf", "Münster Hbf",
            "Bielefeld Hbf", "Göttingen", "Wolfsburg Hbf", "Rostock Hbf",
            "Passau Hbf", "Rosenheim", "Lindau-Reutin", "Konstanz",
            "Aachen Hbf", "Saarbrücken Hbf", "Flensburg", "Kiel Hbf"]
# Klaus 25.12.2026 02:17 CET: Fernzuege Richtung Deutschland gehoeren
# schon vor der Grenze in den deutschen Bahn.Ticker, wenn sie dort
# bereits >30 Min. verspaetet sind (Beispiel IC 417 Carpatia
# Przemysl -> Muenchen, +51 Min. ab Wien Hbf, fehlte im Bahn.Ticker).
# Darum zusaetzlich Auslands-Gateway-Bahnhoefe abfragen und dort NUR
# Fernverkehr mit deutschem Ziel (tripTo/headsign) uebernehmen;
# rein auslaendische Zuege bleiben OeBB-/SBB-Ticker.
AUSLAND_STATIONS = ["Wien Hbf", "Wien Meidling", "Salzburg Hbf",
                    "Innsbruck Hbf", "Linz Hbf", "Kufstein", "Bregenz",
                    "Villach Hbf", "Zürich HB", "Basel SBB",
                    "Amsterdam Centraal", "Bruxelles-Midi", "Strasbourg",
                    "Praha hlavní nádraží", "Warszawa Centralna",
                    "Poznań Główny", "Szczecin Główny", "København H",
                    "Luxembourg"]
DE_ZIELE = ("münchen", "munich", "frankfurt", "berlin", "hamburg", "köln",
            "stuttgart", "nürnberg", "dresden", "leipzig", "hannover",
            "dortmund", "düsseldorf", "passau", "regensburg", "augsburg",
            "ulm", "mannheim", "karlsruhe", "freiburg", "würzburg",
            "erfurt", "halle", "bonn", "essen", "bremen", "münster",
            "bielefeld", "göttingen", "wolfsburg", "rostock",
            "saarbrücken", "aachen", "flensburg", "kiel", "lübeck",
            "schwerin", "magdeburg", "chemnitz", "kassel", "heidelberg",
            "darmstadt", "mainz", "wiesbaden", "koblenz", "trier",
            "kaiserslautern", "ingolstadt", "rosenheim", "lindau",
            "konstanz", "offenburg", "baden-baden", "pforzheim",
            "heilbronn", "garmisch", "berchtesgaden", "oberstdorf",
            "westerland", "binz", "warnemünde", "heringsdorf")
MODES = "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL,REGIONAL_RAIL,SUBURBAN,BUS"
# Schienenersatzverkehr (Klaus 25.12.2026 02:25 CET): SEV/EV-Busse
# und Ersatzverkehr-Hinweise in Alerts erkennen, Bahn.Ticker +
# regional. Reine Stadtbusse am Bahnhof bleiben draussen.
SEV_RE = re.compile(r"schienenersatz|ersatzverkehr|\\bSEV\\b|\\bEV\\s*\\d", re.I)
FERN_MODES = {"HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL"}
STOERUNG_WORTE = ("stellwerk", "signal", "weiche", "streckensperrung",
                  "strecke gesperrt", "oberleitung", "fahrzeugstörung",
                  "technische störung", "polizeieinsatz", "notarzteinsatz")
# Zugkategorie-Reihenfolge für die Bahn.Ticker-Liste (Klaus 22:43 CET).
# Längste/spezifischste Präfixe zuerst prüfen (ICE vor IC, ECE vor EC).
KATEGORIEN = [
    (10, "ICE", ("ICE",)),
    (20, "IC", ("IC",)),
    (30, "EC", ("ECE", "EC")),
    (40, "NJ/Nightjet", ("NIGHTJET", "NJ", "EN")),
    (50, "FlixTrain", ("FLIXTRAIN", "FLX")),
    (60, "TGV", ("TGV",)),
    (70, "RJ", ("RJX", "RJ")),
    (90, "IRE", ("IRE",)),
    (100, "RE", ("RE",)),
    (110, "RB", ("RB",)),
    (120, "MEX", ("MEX",)),
]
SORTIERUNG = ("Ausfälle zuerst, dann Verspätungen; je Block nach Zugkategorie "
              "(ICE, IC, EC, NJ/Nightjet, FlixTrain, TGV, RJ, sonstiger "
              "Fernverkehr, IRE, RE, RB, MEX, sonstiger Regionalverkehr, "
              "zuletzt S-Bahnen); "
              "Ausfälle je Kategorie nach Planzeit, Verspätungen je "
              "Kategorie nach Verspätung absteigend, dann Planzeit")

# Klaus 25.12.2026 03:09 CET: Bahn.Ticker-Texte deutsch;
# fremdsprachige Quellen-Gruende (z. B. Polnisch bei PKP-Zuegen)
# uebersetzt posten statt im Original.
GRUND_UEBERSETZUNG = [
    ("Awaria elementów infrastruktury kolejowej",
     "Störung an der Eisenbahninfrastruktur"),
    ("Awaria urządzeń sterowania ruchem kolejowym",
     "Störung der Zugsteuerungsanlagen"),
    ("Wydłużone przygotowanie wagonów do drogi",
     "Verlängerte Vorbereitung der Wagen"),
    ("Interwencja służb porządkowych",
     "Einsatz der Ordnungskräfte"),
    ("Kolizja ze zwierzętami", "Kollision mit Tieren"),
    ("Awaria taboru", "Fahrzeugstörung"),
    ("Wstrzymany ruch pociągów", "Zugverkehr eingestellt"),
    ("Przepraszamy za utrudnienia",
     "Wir bitten um Entschuldigung für die Unannehmlichkeiten"),
    ("Opóźnienie", "Verspätung"),
    ("Odwołany", "Fällt aus"),
    # Französisch (SNCF, ICE Frankfurt-Paris, Klaus 25.12.2026 03:13 CET)
    ("Francfort sur le Main", "Frankfurt am Main"),
    ("Sarrebruck", "Saarbrücken"),
    ("Paris Est", "Paris Ostbahnhof"),
    ("Paris Gare du Nord", "Paris Nordbahnhof"),
    ("Paris Nord", "Paris Nordbahnhof"),
    ("Retard", "Verspätung"),
    ("Supprimé", "Fällt aus"),
    ("Incident technique", "Technische Störung"),
    ("Panne de train", "Fahrzeugstörung"),
    ("Obstacle sur les voies", "Hindernis auf den Gleisen"),
    ("Acte de malveillance", "Vandalismus"),
    ("Conditions météorologiques", "Witterungsbedingungen"),
    ("Nous vous prions de nous excuser", "Wir bitten um Entschuldigung"),
]


def grund_deutsch(reason):
    if not reason:
        return reason
    out = reason
    # Platzhalter, damit Ersetzungen nicht erneut getroffen werden
    # (z. B. Paris Gare du Nord -> Paris Nordbahnhof, nicht -bahnhofbahnhof)
    for i, (pl, de) in enumerate(GRUND_UEBERSETZUNG):
        out = out.replace(pl, f"\x00{i}\x00")
    for i, (pl, de) in enumerate(GRUND_UEBERSETZUNG):
        out = out.replace(f"\x00{i}\x00", de)
    return out


def zugkategorie(train, category, mode=""):
    """(Rang, Label) aus dem Zugnamen, z. B. 'ICE 929' -> (10, 'ICE').

    S-Bahnen zuletzt (Klaus 14.12.2026 22:50 CET): Rang 140, nach
    RB/MEX/sonstigem Regionalverkehr, falls sie überhaupt auftauchen.
    """
    name = "".join(ch for ch in str(train).upper() if ch.isalpha() or ch.isdigit())
    if mode == "SUBURBAN" or name.startswith("SBAHN") or \
            (len(name) >= 2 and name[0] == "S" and name[1].isdigit()):
        return 140, "S-Bahn"
    for rank, label, prefixes in KATEGORIEN:
        if any(name.startswith(p) for p in prefixes):
            return rank, label
    if category == "Fernverkehr":
        return 80, "Sonstiger Fernverkehr"
    return 130, "Sonstiger Regionalverkehr"

def sort_key(rec):
    planned = f"{rec.get('date') or '9999-99-99'} {rec.get('planned') or '99:99'}"
    if rec["cancelled"]:
        return (0, rec["kategorie_rang"], planned, rec["train"])
    return (1, rec["kategorie_rang"], -rec["delay_min"], planned, rec["train"])

def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)

def _norm_name(s):
    return " ".join(str(s or "").lower().replace(".", " ").split())

def resolve_route(st, station):
    """(from, to, corrected) – Plausibilitaets-Guard (Klaus 25.12.2026 02:37 CET).

    Transitous teilt Zuege am Betreiberwechsel (z. B. Basel SBB DB/SBB):
    tripFrom == tripTo == Basel SBB, obwohl der Zug z. B. Frankfurt ->
    Basel SBB -> Zuerich HB -> Chur faehrt (ICE 277, Ausfall ab Zuerich).
    from == to darf nie gepostet werden: echten Gesamtverlauf ueber
    /v6/trip (legs[0].from/to) holen, sonst headsign bzw. Abfragestation
    als Abschnitt; nichts erfinden.
    """
    frm = (st.get("tripFrom") or {}).get("name")
    to = (st.get("tripTo") or {}).get("name") or st.get("headsign")
    if frm and to and _norm_name(frm) != _norm_name(to):
        return frm, to, False
    tid = st.get("tripId")
    if tid:
        try:
            legs = get("/v6/trip", {"tripId": tid}).get("legs") or []
            if legs:
                lf = (legs[0].get("from") or {}).get("name")
                lt = (legs[-1].get("to") or {}).get("name")
                if lf and lt and _norm_name(lf) != _norm_name(lt):
                    return lf, lt, True
        except Exception:
            pass
    head = st.get("headsign")
    if head and _norm_name(head) != _norm_name(frm):
        return frm or station, head, True
    if station and _norm_name(station) != _norm_name(to):
        return station, to, True
    return frm, None, True


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

def alerts_of(obj):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("alerts", "remarks", "notices") and isinstance(v, list):
                for a in v:
                    if isinstance(a, dict):
                        txt = a.get("headerText") or a.get("descriptionText") or a.get("text") or a.get("summary")
                        if txt: out.append(str(txt).strip())
                    elif isinstance(a, str):
                        out.append(a.strip())
            else:
                out += alerts_of(v)
    elif isinstance(obj, list):
        for v in obj: out += alerts_of(v)
    return [a for a in dict.fromkeys(out) if a]


def format_post(records, stand=None):
    """Optisch gegliederter Bahn.Ticker-Text (Klaus 24.12.2026 22:37 CET).

    Bloecke Ausfaelle/Verspaetungen, darin Kategorie-Zwischenzeilen,
    je Zug zwei Zeilen (Zug+Route, Planzeit/Station bzw. Grund).
    Sortierung bleibt sort_key (S-Bahn zuletzt). Leer = leerer Text.
    """
    if not records:
        return ""
    stand = stand or datetime.now(BERLIN).strftime("%H:%M")
    lines = [f"🇩🇪🚆 Bahn.Ticker – Stand {stand} Uhr", ""]
    for cancelled, title, art in ((True, "❌ Komplettausfälle", "komplett"),
                                  (True, "◐ Teilausfälle", "teilweise"),
                                  (False, "⏱️ Verspätungen über 30 Minuten", None)):
        block = [r for r in records if bool(r["cancelled"]) == cancelled
                 and (art is None or (r.get("ausfall_art") or "komplett") == art)]
        if not block:
            continue
        lines.append(f"━━ {title} ({len(block)}) ━━")
        last_kat = None
        for r in block:
            if r["zugkategorie"] != last_kat:
                last_kat = r["zugkategorie"]
                lines.append(f"▸ {last_kat}")
            route = " → ".join(x for x in (r.get("from"), r.get("to")) if x)
            icon = "🚌" if r.get("sev") else ("◐" if art == "teilweise" else "❌" if cancelled else "⏱️")
            head = f"{icon} {r['train']}"
            if not cancelled:
                head += f"  +{r['delay_min']} Min."
            if route:
                head += f" · {route}"
            lines.append(head)
            sub = []
            if r.get("planned"):
                sub.append(f"🕐 planmäßig {r['planned']} Uhr")
            if r.get("station"):
                sub.append(f"📍 {r['station']}")
            if sub:
                lines.append("   " + " · ".join(sub))
            if r.get("reason"):
                lines.append(f"   ℹ️ {r['reason']}")
        lines.append("")
    lines.append("📸 Quelle: Transitous/MOTIS (offene Echtzeitdaten)")
    return "\n".join(lines).strip()

# Klaus 25.12.2026 02:23 CET: Bahn.Ticker-Meldungen (S-Bahn/Regional
# Ausfall oder >=30 Min.) IMMER auch regional/lokal mitverteilen, wo
# ein lokales OePNV-Ziel vorhanden ist (S6 Frankfurt->Darmstadt ->
# OePNV.Rhein-Main + Stadtgruppen Frankfurt/Darmstadt, S-Bahn Leipzig
# -> Blitzer.Leipzig & OePNV). Verdrahtung: 3 eigene OePNV-Ticker
# (Rhein-Main/Ruhrgebiet/Rhein-Neckar) + 25 Stadt-Regionen
# (Blitzer.<Stadt> & OePNV, Chat-ID aus Inventar, nie geraten).
# Fernverkehr bleibt Bahn.Ticker (kein Regional-Flooding).
# Verbund-Umbau Klaus 28.12.2026: lokaler OePNV NUR in reine
# Verbund-Ticker, NICHT mehr in Stadtgruppen mit Verbund-Kanal
# (Fehlrouten 28.12. 21:37: Duesseldorf/Dortmund/Hanau/RNN statt RMV).
# Wiesbaden/Mainz gegenseitig RMV+RNN gespiegelt.
REGIONAL_TICKER = {
    "ÖPNV.RMV": (-1005659556784,
                 ("frankfurt", "wiesbaden", "mainz", "darmstadt",
                  "offenbach", "hanau")),
    "ÖPNV.RNN": (-1005887043914, ("wiesbaden", "mainz")),
    "ÖPNV.VRR": (-1006007130792,
                 ("essen", "dortmund", "bochum", "duisburg",
                  "oberhausen", "gelsenkirchen", "düsseldorf",
                  "neuss")),
    "ÖPNV.VRN": (-1006053935371,
                 ("mannheim", "heidelberg", "ludwigshafen",
                  "speyer")),
    "ÖPNV.VBB": (-1006050542337,
                 ("berlin", "frankfurtoder", "potsdam", "cottbus")),
    "ÖPNV.VRS": (-1005984482883, ("köln", "bonn")),
    "ÖPNV.HVV": (-1005758293557, ("hamburg",)),
    "ÖPNV.MVV": (-1005829887578, ("münchen",)),
    "ÖPNV.VVS": (-1005815329122, ("stuttgart",)),
    "ÖPNV.VGN": (-1006053361111, ("nürnberg",)),
    "ÖPNV.GVH": (-1005723755991, ("hannover",)),
    "ÖPNV.VAB": (-1006003898135, ("aschaffenburg",)),
    "ÖPNV.VSN": (-1006042609406, ("göttingen",)),
    # Verbund-Umbau 28.12.2026 spaet: alle weiteren live Ticker.
    # Fehlrouten 22:29: Frankfurt (Oder) -> VBB, Leipzig -> MDV.
    "ÖPNV.MDV": (-1006025613931, ("leipzig", "halle")),
    "ÖPNV.NVM": (-1001442826238, ("würzburg", "schweinfurt")),
    "ÖPNV.AVV Augsburg": (-1001255218299, ("augsburg",)),
    "ÖPNV.NVV": (-5496494354, ("kassel",)),
    "ÖPNV.VRT": (-1001118821233, ("trier",)),
    "ÖPNV.KVV": (-1001343687756, ("karlsruhe",)),
    "ÖPNV.VVO": (-1001405903304, ("dresden",)),
    "ÖPNV.marego": (-1001480713977, ("magdeburg",)),
    "ÖPNV.VMT": (-1001432770808,
                 ("erfurt", "weimar", "jena", "gera")),
    "ÖPNV.NAH.SH": (-1005858975587,
                    ("kiel", "lübeck", "flensburg")),
    "ÖPNV.VVW": (-1005753135934,
                 ("rostock", "schwerin", "greifswald",
                  "stralsund", "neubrandenburg", "wismar")),
    "ÖPNV.VOR Wien": (-1005957774836, ("wien",)),
    "ÖPNV.OWL": (-1005872755602, ("bielefeld",)),
    "ÖPNV.VBN": (-1005906376632,
                 ("bremen", "bremerhaven", "oldenburg")),
    "ÖPNV.AVV Aachen": (-1005896856765, ("aachen",)),
    # Klaus 28.12.2026 23:18 CET: letzte 5 city-only -> Verbund.
    "ÖPNV.WestfalenTarif": (-1005980449469, ("münster",)),
    "ÖPNV.VMS": (-1005600518302, ("chemnitz", "zwickau")),
    "ÖPNV.VRB": (-1005923487442, ("braunschweig", "wolfsburg",
                                    "salzgitter")),
    "ÖPNV.saarVV": (-1005605416498, ("saarbrücken",)),
    "ÖPNV.RVF": (-1005912067075, ("freiburg",)),
}
# Stadt-Regionen OHNE eigenen Verbund-Ticker: Keyword -> Inventarname.
REGIONAL_STADT = {}  # 28.12.2026 23:18: keine city-only mehr
HIDDEN = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse")
REGIONAL_STATE = os.path.join(HIDDEN, "bahn-regional-state.json")


def _inventory():
    try:
        s = json.load(open(os.path.join(HIDDEN, "state.json")))
    except Exception:
        return {}
    out = {}
    for coll in ("telegram_city_groups", "telegram_own_channels"):
        for e in s.get(coll, []):
            if e.get("name") and e.get("chat_id"):
                out[e["name"]] = e["chat_id"]
    return out


POOL_FILE = os.path.join(HIDDEN, "bahn-stationen-pool.json")
RAIL_MODES = {"HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL",
              "REGIONAL_RAIL", "SUBURBAN"}


def _pool_tile(args):
    la, lo, dla, dlo = args
    try:
        data = get("/v6/map/stops",
                   {"min": f"{la},{lo}", "max": f"{la+dla},{lo+dlo}"})
        return data, None
    except Exception as e:
        if dla > 0.3:  # 422/zu gross: Kachel teilen
            out, errs = [], []
            for sub in ((la, lo, dla/2, dlo/2), (la+dla/2, lo, dla/2, dlo/2),
                        (la, lo+dlo/2, dla/2, dlo/2),
                        (la+dla/2, lo+dlo/2, dla/2, dlo/2)):
                d, err = _pool_tile(sub)
                out += d
                if err: errs.append(err)
            return out, "; ".join(errs) or None
        return [], str(e)


def station_pool(refresh=False):
    """Alle Bahn-Halte DE aus Transitous-Map (Klaus 25.12.2026
    02:25 CET: Abdeckung grossflaechig auf alle Bahnhoefe).
    Cache 7 Tage; Kacheln 0.6x1.0 Grad, parallel, Dedup Name+Koord.,
    de-DELFI-Eltern-ID bevorzugt."""
    if not refresh and os.path.exists(POOL_FILE):
        try:
            if time.time() - os.path.getmtime(POOL_FILE) < 7 * 86400:
                return json.load(open(POOL_FILE)), []
        except Exception:
            pass
    tiles = [(round(47 + 0.6 * i, 2), round(5.8 + 1.0 * j, 2), 0.6, 1.0)
             for i in range(14) for j in range(10)]
    stops, errors = {}, []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for data, err in ex.map(_pool_tile, tiles):
            if err: errors.append(err)
            for st in data:
                if not set(st.get("modes") or []) & RAIL_MODES:
                    continue
                if st.get("tz") not in (None, "Europe/Berlin"):
                    continue
                name = re.sub(r"\s+", " ", st["name"].strip().lower())
                key = (name, round(st["lat"], 2), round(st["lon"], 2))
                score = (st["stopId"].startswith("de-DELFI"),
                         -len(st["stopId"]), st.get("importance") or 0)
                if key not in stops or score > stops[key][0]:
                    stops[key] = (score, {"name": st["name"],
                                          "stopId": st["stopId"],
                                          "modes": st.get("modes") or []})
    pool = sorted((v for _, v in stops.values()),
                  key=lambda x: x["name"].lower())
    if pool:
        os.makedirs(HIDDEN, exist_ok=True)
        json.dump(pool, open(POOL_FILE, "w"), ensure_ascii=False)
    return pool, errors



try:
    from oepnv_region_cutoff import target_left as _target_left
except Exception:
    def _target_left(rec, keyword, now=None):
        return False


def regional_targets(rec, inventory=None, now=None):
    """[(Region/Zielname, chat_id)] sicher aus Station/Route.

    Nur Regionalverkehr (S-Bahn/RE/RB/MEX/IRE). Kein Treffer oder
    Ziel nicht im Inventar = nur Bahn.Ticker, nichts raten.
    """
    if rec.get("category") == "Fernverkehr" and not rec.get("sev"):
        return []
    inv = inventory if inventory is not None else _inventory()
    txt = " ".join(str(rec.get(f) or "") for f in
                   ("station", "from", "to")).lower()
    # Gleichnamige Stadt (25.12.2026 07:02: RB36 Frankfurt (Oder)
    # faelschlich Rhein-Main/Frankfurt am Main): Oder-Form zu einem
    # eigenen Token verschmelzen, damit "frankfurt" nicht trifft.
    txt = re.sub(r"frankfurt\s*\(oder\)|frankfurt\s*/\s*oder",
                 "frankfurtoder", txt)
    # Wortgrenzen statt Substring (25.12.2026 03:xx: "essen" in
    # "Langen (Hessen)" und "münster" in "Neumünster" fehlgeroutet).
    def _hit(keyword):
        return re.search(r"(?<![a-zäöüß])" + re.escape(keyword)
                         + r"(?![a-zäöüß])", txt) is not None
    out, seen_ids = [], set()
    for region, (chat_id, keywords) in REGIONAL_TICKER.items():
        # 30-Min.-Cutoff: Region nur streichen, wenn Abfahrtsort dort
        # liegt und kein Zielort derselben Region mehr folgt.
        hits = [k for k in keywords if _hit(k)]
        if hits and not all(_target_left(rec, k, now) for k in hits) \
                and chat_id not in seen_ids:
            out.append((region, chat_id)); seen_ids.add(chat_id)
    for keyword, name in REGIONAL_STADT.items():
        # Herkunftsort hinter dem Zug (Station ist Zwischenhalt):
        # nicht mehr dorthin posten (Frankfurt->Darmstadt->Mannheim).
        _behind = (_hit(keyword)
                   and keyword in str(rec.get("from") or "").lower()
                   and keyword not in str(rec.get("station") or "").lower()
                   and keyword not in str(rec.get("to") or "").lower())
        if _hit(keyword) and not _behind \
                and not _target_left(rec, keyword, now) \
                and name in inv and inv[name] not in seen_ids:
            out.append((name, inv[name])); seen_ids.add(inv[name])
    return out


_ALREADY_KEYS_CACHE = None


def _already_keys():
    """OePNV-/Queue-Schluessel einmal je Prozess laden.

    Vorher wurden die beiden grossen State-Dateien (zusammen >75 MB)
    fuer jeden Kandidaten neu geparst; ein Stundenlauf brauchte damit
    allein fuer die Dedup-Pruefung mehrere Minuten (25.12.2026)."""
    global _ALREADY_KEYS_CACHE
    if _ALREADY_KEYS_CACHE is not None:
        return _ALREADY_KEYS_CACHE
    global_keys, queue_keys, queue_seen = [], {}, []
    for fn in ("oepnv-regional-state.json", "oepnv-gtfsde-state.json"):
        try:
            seen = json.load(open(os.path.join(HIDDEN, fn))).get("seen", {})
        except Exception:
            continue
        global_keys.extend(seen)
    try:
        q = json.load(open(os.path.join(HIDDEN, "oepnv-stadt-queue.json")))
    except Exception:
        q = {}
    for cid, items in (q.get("queue") or {}).items():
        queue_keys[str(cid)] = [str(i.get("key") or "") for i in items]
    queue_seen = list(q.get("seen") or {})
    _ALREADY_KEYS_CACHE = (tuple(global_keys), queue_keys, tuple(queue_seen))
    return _ALREADY_KEYS_CACHE


def _already_regional(rec, chat_id):
    """Dedup gegen OePNV-Ticker-State + Stadt-Queue (gleiche Fahrt
    schon regional gepostet/gequeued -> kein Doppelpost)."""
    train = str(rec.get("train") or "").split()[0]
    date, planned = rec.get("date"), rec.get("planned")
    if not (train and date and planned):
        return False
    global_keys, queue_keys, queue_seen = _already_keys()
    needle_train, needle_when = f"|{train}|", f"|{date}|{planned}"
    if any(needle_train in k and needle_when in k for k in global_keys):
        return True
    if any(needle_train in k and needle_when in k
           for k in queue_keys.get(str(chat_id), [])):
        return True
    return any(needle_train in k and needle_when in k
               for k in queue_seen if k.startswith(f"{chat_id}|"))


def distribute_regional(candidates, post_fn, dry_run=False,
                        state_path=REGIONAL_STATE, inventory=None):
    """Kandidaten zusaetzlich regional posten (je Ziel gebuendelt).

    Dedup je Ziel+Fahrt mit Verschlechterungs-Regel wie Bahn.Ticker:
    erneuter Post bei neuem Ausfall, +15 Min. oder 30-/60-Schwelle.
    """
    try:
        state = json.load(open(state_path))
    except Exception:
        state = {}
    seen = state.setdefault("seen", {})
    per_target, report = {}, {"posted": {}, "skipped_dedup": 0,
                              "no_target": [], "errors": {}}
    for rec in candidates:
        # Veraltete Fahrten (Planzeit >60 Min. vorbei) nicht regional
        # nachposten.
        try:
            plan = datetime.fromisoformat(
                f"{rec['date']}T{rec['planned']}").replace(tzinfo=BERLIN)
            if plan < datetime.now(BERLIN) - timedelta(minutes=60):
                continue
        except Exception:
            pass
        targets = regional_targets(rec, inventory)
        if not targets and (rec.get("category") != "Fernverkehr" or rec.get("sev")):
            report["no_target"].append(rec["key"])
        for name, chat_id in targets:
            key = f"{chat_id}|{rec['key']}"
            prev = seen.get(key)
            worse = (not prev
                     or rec["delay_min"] >= prev.get("delay_min", 0) + 15
                     or any(prev.get("delay_min", 0) < s <= rec["delay_min"]
                            for s in (30, 60))
                     or (rec["cancelled"] and not prev.get("cancelled")))
            if not worse or _already_regional(rec, chat_id):
                report["skipped_dedup"] += 1
                if not prev:
                    seen[key] = {**rec, "target": name,
                                 "via": "oepnv-dedup"}
                continue
            per_target.setdefault((name, chat_id), []).append(rec)
    def save_state():
        # Nach jedem erfolgreichen Ziel speichern: Bricht ein spaeteres
        # Ziel ab, sind fruehere Posts im Dedup-State belegt und werden
        # im naechsten Lauf nicht doppelt gepostet (25.12.2026 17:02:
        # Abbruch ohne State-Schreiben, Erfolg der Vorziele unbelegt).
        if dry_run:
            return
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        tmp = state_path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, state_path)

    now = datetime.now(BERLIN)
    for (name, chat_id), recs in per_target.items():
        lines = []
        for r in sorted(recs, key=sort_key):
            route = " → ".join(x for x in (r.get("from"), r.get("to")) if x)
            head = f"{'❌' if r['cancelled'] else '⏱️'} {r['train']}"
            if not r["cancelled"]:
                head += f"  +{r['delay_min']} Min."
            if route:
                head += f" · {route}"
            sub = []
            if r.get("planned"):
                _d = str(r.get("date") or "")
                _when = (f"{_d[8:10]}.{_d[5:7]}. {r['planned']}"
                         if len(_d) == 10
                         and _d != f"{now:%Y-%m-%d}"
                         else r["planned"])
                sub.append(f"planmäßig {_when} Uhr")
            if r.get("station"):
                sub.append(f"ab {r['station']}")
            if r["cancelled"]:
                sub.append("Teilausfall" if r.get("ausfall_art") == "teilweise" else "fällt komplett aus")
            lines.append("• " + head + (f", {', '.join(sub)}" if sub else ""))
        region = name.replace("Blitzer.", "ÖPNV ").replace(" & ÖPNV", "")
        header = f"🚊 {region} – Großlage {now:%H:%M} Uhr"
        footer = ("\n\nQuelle: Transitous/MOTIS (offene Echtzeitdaten)"
                  "\nSichtung: DM @Uffbasse_bot")
        text = header + "\n\n" + "\n".join(lines) + footer
        # Telegram-Limit 4096 Zeichen: lange Grosslagen (z. B.
        # Magdeburg 25.12.2026, 4307 Zeichen) in Teilen posten statt
        # still zu kuerzen oder das Ziel ganz zu verlieren.
        chunks, cur = [], []
        for line in lines:
            trial = header + " (Teil 99/99)\n\n" + "\n".join(cur + [line]) + footer
            if cur and len(trial) > 3900:
                chunks.append(cur)
                cur = [line]
            else:
                cur.append(line)
        if cur:
            chunks.append(cur)
        texts = []
        for i, part in enumerate(chunks, 1):
            head = header + (f" (Teil {i}/{len(chunks)})"
                             if len(chunks) > 1 else "")
            texts.append(head + "\n\n" + "\n".join(part) + footer)
        if dry_run:
            report["posted"][str(chat_id)] = {"target": name,
                                              "preview": text,
                                              "chunks": len(texts)}
            continue
        msg_ids = []
        try:
            for part_text in texts:
                msg_ids.append(post_fn(chat_id, part_text))
        except Exception as e:
            # Ein fehlgeschlagenes Ziel darf die uebrigen nicht
            # blockieren; Fehler + evtl. Teilposts ehrlich ausweisen.
            # Seen erst bei vollstaendigem Ziel setzen.
            report["errors"][str(chat_id)] = {
                "target": name, "error": str(e)[:300],
                "partial_msg_ids": msg_ids,
                "keys": [r["key"] for r in recs]}
            continue
        report["posted"][str(chat_id)] = {
            "target": name, "msg_id": msg_ids[-1] if msg_ids else None,
            "msg_ids": msg_ids, "keys": [r["key"] for r in recs]}
        for r in recs:
            seen[f"{chat_id}|{r['key']}"] = {
                **r, "target": name,
                "msg_id": msg_ids[-1] if msg_ids else None,
                "msg_ids": msg_ids, "posted_at": now.isoformat()}
        save_state()
    save_state()
    return report


def _telegram_post(chat_id, text):
    import subprocess
    p = subprocess.run([sys.executable, os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "telegram_post.py"),
        "send-message", "--chat-id", str(chat_id), "--text", text],
        capture_output=True, text=True, timeout=120)
    try:
        out = json.loads(p.stdout)
    except Exception:
        # Leere/ungueltige stdout (Subprozess-Crash, z. B. Netzwerk)
        # nicht als kryptischen JSON-Fehler weiterreichen, sondern
        # mit rc + stderr-Schwanz belegen; Ergebnis ist unbekannt.
        detail = re.sub(r"hsurr:[^\s/]+|bot[^\s/]+/",
                        "<redacted>", (p.stderr or "").strip())[-300:]
        raise RuntimeError(
            f"telegram_post rc={p.returncode} ohne JSON-Antwort"
            + (f": {detail}" if detail else ""))
    if not out.get("ok"):
        raise RuntimeError(str(out)[:300])
    return out["result"]["message_id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.environ.get(
        "BAHN_STATE", os.path.expanduser(
            "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/bahn-verspaetungen-state.json")))
    ap.add_argument("--threshold", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true", help="State nicht schreiben, alle Treffer zeigen")
    ap.add_argument("--all", action="store_true", help="alle Treffer als candidates (vollständige Liste, keine Kürzung)")
    ap.add_argument("--batch", type=int, default=400,
                    help="rotierende Regional/S-Bahn-Stationen je Lauf")
    ap.add_argument("--refresh-pool", action="store_true")
    ap.add_argument("--no-regional", action="store_true",
                    help="regionale Mitverteilung aus (Default: an, Klaus 25.12.2026)")
    args = ap.parse_args()
    state = {}
    if os.path.exists(args.state):
        try: state = json.load(open(args.state))
        except Exception: state = {}
    cache = state.setdefault("station_ids", {})
    seen = state.setdefault("seen", {})
    errors, ok, found, missing_stations = [], 0, {}, []
    # Alle Bahnhoefe (Klaus 25.12.2026 02:25 CET): Fernverkehr-Halte
    # aus dem Pool jeden Lauf, Regional/S-Bahn-Halte in Rotation
    # (--batch je Lauf, Index im State; voller Durchlauf =
    # ceil(Regionalhalte/batch) Laeufe), plus Knoten-/Auslandsliste.
    pool, pool_errors = station_pool(refresh=args.refresh_pool)
    errors += [f"pool: {e}" for e in pool_errors[:5]]
    fern_pool = [x for x in pool if set(x["modes"]) & FERN_MODES]
    reg_pool = [x for x in pool if not set(x["modes"]) & FERN_MODES]
    rot = int(state.get("rotation_index") or 0) % max(1, len(reg_pool))
    batch = (reg_pool[rot:rot + args.batch]
             + reg_pool[:max(0, rot + args.batch - len(reg_pool))])
    if not args.dry_run and reg_pool:
        state["rotation_index"] = (rot + args.batch) % len(reg_pool)
    coverage = {"pool_total": len(pool), "fern_stations": len(fern_pool),
                "regional_pool": len(reg_pool), "batch": len(batch),
                "rotation_from": rot,
                "full_cycle_runs": -(-len(reg_pool) // max(1, args.batch))}
    jobs = []  # (name, stopId|None, ausland)
    seen_ids = set()
    for x in fern_pool + batch:
        if x["stopId"] not in seen_ids:
            seen_ids.add(x["stopId"]); jobs.append((x["name"], x["stopId"], False))
    for name in STATIONS + AUSLAND_STATIONS:
        jobs.append((name, cache.get(name), name in AUSLAND_STATIONS))

    def fetch(job):
        name, sid, ausland = job
        try:
            if not sid:
                res = get("/v1/geocode", {"text": name, "type": "STOP"})
                cand = [r for r in res if set(r.get("modes") or []) &
                        {"HIGHSPEED_RAIL", "LONG_DISTANCE"}]
                if not cand: raise ValueError("kein Fernverkehrstreffer")
                sid = cand[0]["id"]
            data = get("/v6/stoptimes", {"stopId": sid, "n": 50,
                                         "mode": MODES,
                                         "withAlerts": "true"})
            return name, sid, ausland, data, None
        except Exception as e:
            return name, sid, ausland, None, str(e)

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(fetch, jobs))
    for name, sid, ausland, data, err in results:
        if err:
            errors.append(f"{name}: {err}")
            missing_stations.append(name)
            continue
        if sid and name in STATIONS + AUSLAND_STATIONS:
            cache[name] = sid
        ok += 1
        for st in data.get("stopTimes", []):
            cancelled = bool(st.get("cancelled") or st.get("tripCancelled"))
            if not st.get("realTime") and not cancelled:
                continue
            p = st.get("place") or {}
            delays = []
            for real, plan in (("departure", "scheduledDeparture"),
                               ("arrival", "scheduledArrival")):
                a, b = parse_ts(p.get(real)), parse_ts(p.get(plan))
                if a and b: delays.append((a - b).total_seconds() / 60)
            delay = round(max(delays)) if delays else 0
            mode = st.get("mode") or ""
            train0 = st.get("displayName") or st.get("tripShortName") or ""
            reason0 = "; ".join(alerts_of(st))
            sev = bool(SEV_RE.search(
                f"{train0} {st.get('headsign') or ''} {reason0}"))
            if mode == "BUS" and not sev:
                continue  # Stadtbus am Bahnhof, kein SEV
            # Klaus 24.12.2026: Ausfall immer, Verspaetung >=30 Min.
            # (S-Bahn ebenso); SEV immer (Klaus 25.12.2026 02:25).
            if not cancelled and not sev and delay < 30:
                continue
            if not cancelled and not sev and delay <= args.threshold and \
                    not (mode == "SUBURBAN" and delay >= 30):
                continue
            category = "Fernverkehr" if mode in FERN_MODES else "Regionalverkehr"
            if ausland:
                ziel = ((st.get("tripTo") or {}).get("name")
                        or st.get("headsign") or "").lower()
                if category != "Fernverkehr" or not any(
                        z in ziel for z in DE_ZIELE):
                    continue
            train = train0 or "Zug"
            if sev and not SEV_RE.search(train):
                train = f"SEV {train}" if mode == "BUS" else train
            sched = parse_ts(p.get("scheduledDeparture") or p.get("scheduledArrival"))
            tid = str(st.get("tripId") or "")
            date = (f"{tid[:4]}-{tid[4:6]}-{tid[6:8]}" if tid[:8].isdigit()
                    else sched.astimezone(BERLIN).date().isoformat() if sched else "?")
            planned_hm = sched.astimezone(BERLIN).strftime("%H:%M") if sched else "?"
            # Klaus 29.12.2026: Ausfall einmal je Kurs, nicht je Haltestelle.
            # tripId ist die Kurs-ID; ohne sie alter Schluessel als Fallback.
            key = (f"{train}|{date}|{tid}" if tid else
                   f"{train}|{date}" if category == "Fernverkehr"
                   else f"{train}|{date}|{planned_hm}|{st.get('headsign') or ''}")
            reason = grund_deutsch(reason0[:300]) or None
            kat_rang, kat_label = zugkategorie(train, category, mode)
            if sev:
                kat_label = "Schienenersatzverkehr"
            route_from, route_to, route_corrected = resolve_route(
                st, p.get("name") or name)
            rec = {"key": key, "trip_id": tid or None, "train": train, "date": date, "delay_min": delay,
                   "category": category, "zugkategorie": kat_label,
                   "kategorie_rang": kat_rang,
                   "mode": mode, "cancelled": cancelled, "sev": sev,
                   "ausfall_art": ("komplett" if st.get("tripCancelled") else "teilweise") if cancelled else None,
                   "disruption": bool(reason and any(
                       w in reason.lower() for w in STOERUNG_WORTE)),
                   "station": grund_deutsch(p.get("name") or name),
                   "from": grund_deutsch(route_from), "to": grund_deutsch(route_to),
                   "route_corrected": route_corrected,
                   "planned": planned_hm if sched else None,
                   "actual_departure_iso": (
                       parse_ts(p.get("departure")).isoformat()
                       if parse_ts(p.get("departure")) else None),
                   "planned_departure_iso": (
                       parse_ts(p.get("scheduledDeparture")).isoformat()
                       if parse_ts(p.get("scheduledDeparture")) else None),
                   "reason": reason,
                   "source": "Transitous/MOTIS (offene Echtzeitdaten)"}
            if key not in found:
                found[key] = rec
            elif cancelled:
                # Frueheste gesehene Haltestelle = naechste am Start zeigen.
                old = found[key].get("planned_departure_iso") or "9999"
                new = rec.get("planned_departure_iso") or "9999"
                if not found[key].get("cancelled") or new < old:
                    found[key] = rec
            elif delay > found[key]["delay_min"]:
                found[key] = rec
    now = datetime.now(timezone.utc).isoformat()
    candidates = []
    for rec in sorted(found.values(), key=sort_key):
        key = rec["key"]
        prev = seen.get(key)
        # Klaus 25.12.2026 01:30 CET: Schwellenueberschreitung (30/60 Min.)
        # erneut melden, auch wenn die Verschlechterung <15 Min. ist
        # (S3 +26 -> +31 Min. darf nicht unterdrueckt werden).
        if args.dry_run or args.all or not prev or rec["delay_min"] >= prev.get("delay_min", 0) + 15 \
                or any(prev.get("delay_min", 0) < s <= rec["delay_min"]
                       for s in (30, 60)) \
                or (rec["cancelled"] and not prev.get("cancelled")) \
                or (rec.get("sev") and not prev.get("sev")) \
                or (rec["reason"] and not prev.get("reason")):
            candidates.append(rec)
        seen[key] = {**rec, "last_seen": now}
    # alte Einträge (>2 Tage) aufräumen
    cutoff = datetime.now(BERLIN).date().toordinal() - 2
    for k in list(seen):
        try:
            if datetime.fromisoformat(seen[k]["date"]).date().toordinal() < cutoff:
                del seen[k]
        except Exception: pass
    state["last_check"] = now
    if not args.dry_run:
        os.makedirs(os.path.dirname(args.state), exist_ok=True)
        json.dump(state, open(args.state, "w"), ensure_ascii=False, indent=1)
    # Regionale Mitverteilung aus ALLEN Treffern (eigene Dedup), damit
    # eine frueher nur im Bahn.Ticker gelandete Meldung regional
    # nachgeholt wird statt am Bahn-Dedup zu haengen.
    regional = {"skipped": "dry-run/no-regional"}
    if not args.dry_run and not args.no_regional:
        try:
            regional = distribute_regional(
                sorted(found.values(), key=sort_key), _telegram_post)
        except Exception as e:
            regional = {"error": str(e)[:300]}
    print(json.dumps({"checked_at": now, "stations_ok": ok,
                      "regional": regional,
                      "stations_total": len(jobs), "coverage": coverage, "errors": errors,
                      "stations_missing": list(dict.fromkeys(missing_stations)), "coverage_note": coverage_note(ok, len(jobs), missing_stations),
                      "threshold_min": args.threshold,
                      "found_total": len(found), "sortierung": SORTIERUNG,
                      "candidates": candidates,
                      "candidates_text": format_post(candidates),
                      "post_text": format_post(sorted(found.values(), key=sort_key)),
                      "all_found": sorted(found.values(), key=sort_key)},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

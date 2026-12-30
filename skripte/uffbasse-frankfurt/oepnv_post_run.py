#!/usr/bin/env python3
"""Produktiv-Lauf OePNV-Ticker (Klaus 15.12.2026 21:36 CET: Wien-API +
Textquellen + gtfs.de produktiv, Transitous bleibt Ergaenzung/Fallback).

Fuehrt die vier Helper im Dry-Run aus (oepnv_regional, oepnv_wien,
oepnv_textquellen, oepnv_gtfsde), mischt Kandidaten je Region,
dedupliziert quellenuebergreifend (gleiche Region+Linie+Kategorie+
Ausfall bzw. Verspaetung +-5 Min. = dieselbe Meldung, reichere Zeile
gewinnt, unterdrueckte Kennungen werden ausgewiesen), postet je Region
einen Sammelpost (Teil 1/2 usw. ab >15 Zeilen, nichts gekuerzt) und
markiert Kennungen erst nach erfolgreichem Post als gesehen.
Ausfall-Buendelung (Klaus 15.12.2026 22:59 CET): gleiche Linie/Linienweg
nur mit den einzelnen Planabfahrten ab Startbahnhof gebuendelt
("plan 22:57 und 23:12 ab F Suedbahnhof: fallen aus"), nie blank
"xN Fahrten" ohne Zeiten; ohne Planzeit in der Quelle ehrlich je Fahrt
eine Zeile mit Vermerk. Identische Zeile inkl. Planzeit = dieselbe
Fahrt (Dedup, kein xN).
(State-Dateien der Helper). Wien zusaetzlich gegen
oepnv-wien-web-seen.json (alte Web-Check-Kennungen) abgeglichen.
Kein Post bei fatal/State-Fehler der jeweiligen Quelle. Bericht JSON
mit Msg-IDs je Region, geposteten/unterdrueckten Kennungen, Fehlern.
"""
import argparse, collections, json, os, re, subprocess, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_operator import merge_operator as _merge_operator
from oepnv_stadt_routing import CITY_TARGETS, route_candidates as _stadt_route
from oepnv_region_cutoff import target_left
from oepnv_strassen_spiegel import spiegle as _strassen_spiegel

BERLIN = ZoneInfo("Europe/Berlin")
HERE = os.path.dirname(os.path.abspath(__file__))
HIDDEN = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse")
# Reihenfolge = Zeilen-Reichtum (Station/Ziel/Planzeit zuerst)
SOURCES = [
    ("transitous", "oepnv_regional.py", "oepnv-regional-state.json",
     "offene Echtzeitdaten der Verkehrsverbünde (Transitous/MOTIS)"),
    ("wien", "oepnv_wien.py", "oepnv-wien-state.json",
     "Wiener Linien Echtzeit-API (Open Data, CC BY 4.0)"),
    ("text", "oepnv_textquellen.py", "oepnv-textquellen-state.json",
     "Textmeldungen der Verkehrsunternehmen (Bluesky/RSS)"),
    ("berlintraffic", "oepnv_berlintraffic.py",
     "oepnv-berlintraffic-state.json",
     "Telegram-Kanal @berlintraffic (BVG/S-Bahn/VIZ/DB)"),
    ("gtfsde", "oepnv_gtfsde.py", "oepnv-gtfsde-state.json",
     "DELFI e.V. via gtfs.de (CC BY-SA 4.0)"),
]
# Klaus 28.12.2026 21:04 CET: OePNV-Ticker nach Verkehrsverbuenden.
# Alte reine Ticker zu Verbund-Tickern erweitert (Ruhrgebiet->VRR,
# Rhein-Neckar->VRN, Rhein-Main->RNN), neue Kanaele RMV + 3x123
# (VBB/VRS/HVV). Regionen ohne Verbund-Kanal bleiben city-only
# (Grosslagen Stadtgruppe), bis Klaus Platzhalter erstellt.
VERBUND_CHATS = {
    "ÖPNV.RMV": -1005659556784,
    "ÖPNV.RNN": -1005887043914,
    "ÖPNV.VRR": -1006007130792,
    "ÖPNV.VRN": -1006053935371,
    "ÖPNV.VBB": -1006050542337,
    "ÖPNV.VRS": -1005984482883,
    "ÖPNV.HVV": -1005758293557,
    # Klaus 28.12.2026 21:25 CET: 3 neue 123-Platzhalter, groesste
    # offene Verbunde zuerst (MVV/VVS/VGN vor VAB/VSN/VRT/NVM).
    "ÖPNV.MVV": -1005829887578,
    "ÖPNV.VVS": -1005815329122,
    "ÖPNV.VGN": -1006053361111,
    # Klaus 28.12.2026 21:29 CET: 2 neue 123-Platzhalter,
    # groesste offene Verbunde GVH Hannover + MDV Leipzig/Halle.
    "ÖPNV.GVH": -1005723755991,
    "ÖPNV.MDV": -1006025613931,
    # Klaus 28.12.2026 21:31 CET: Sammelbecken umgewidmet (Bayern
    # Nord/Sued -> ein Blitzer.Bayern; kleine Bundesland-Kanaele ->
    # Verbund-Ticker, 069 + Niedersachsen/Bremen bleiben).
    "ÖPNV.NVM": -1001442826238,
    "ÖPNV.AVV Augsburg": -1001255218299,
    "ÖPNV.NVV": -5496494354,
    "ÖPNV.VRT": -1001118821233,
    "ÖPNV.KVV": -1001343687756,
    "ÖPNV.VVO": -1001405903304,
    "ÖPNV.marego": -1001480713977,
    "ÖPNV.VMT": -1001432770808,
    "ÖPNV.NAH.SH": -1005858975587,
    "ÖPNV.VVW": -1005753135934,
    # Klaus 28.12.2026 21:48 CET: drei offene Kanaele, groesste
    # offene Verbunde VAB/VSN/VOR Wien (3x123 bleiben frei).
    "ÖPNV.VAB": -1006003898135,
    "ÖPNV.VSN": -1006042609406,
    "ÖPNV.VOR Wien": -1005957774836,
    # Klaus 28.12.2026 21:52 CET: drei freie 123-Platzhalter,
    # groesste city-only Verbunde OWL/VBN/AVV Aachen.
    "ÖPNV.OWL": -1005872755602,
    "ÖPNV.VBN": -1005906376632,
    "ÖPNV.AVV Aachen": -1005896856765,
    # Klaus 28.12.2026 23:18 CET: uebrige 5 freie 123er, groesste
    # city-only Verbunde zuerst. Jetzt 33 Verbund-Ticker, 0 city-only.
    "ÖPNV.WestfalenTarif": -1005980449469,
    "ÖPNV.VMS": -1005600518302,
    "ÖPNV.VRB": -1005923487442,
    "ÖPNV.saarVV": -1005605416498,
    "ÖPNV.RVF": -1005912067075,
}
REGION_VERBUND = {
    "ÖPNV.Rhein-Main": ["ÖPNV.RMV"],
    "ÖPNV.Ruhrgebiet": ["ÖPNV.VRR"],
    "ÖPNV.Düsseldorf": ["ÖPNV.VRR"],
    "ÖPNV.Rhein-Neckar": ["ÖPNV.VRN"],
    "ÖPNV.Berlin": ["ÖPNV.VBB"],
    "ÖPNV.Köln-Bonn": ["ÖPNV.VRS"],
    "ÖPNV.Hamburg": ["ÖPNV.HVV"],
    "ÖPNV.München": ["ÖPNV.MVV"],
    "ÖPNV.Stuttgart": ["ÖPNV.VVS"],
    "ÖPNV.Nürnberg": ["ÖPNV.VGN"],
    "ÖPNV.Hannover": ["ÖPNV.GVH"],
    "ÖPNV.Leipzig": ["ÖPNV.MDV"],
    "ÖPNV.Halle": ["ÖPNV.MDV"],
    "ÖPNV.NVM": ["ÖPNV.NVM"],
    "ÖPNV.Augsburg": ["ÖPNV.AVV Augsburg"],
    "ÖPNV.Kassel": ["ÖPNV.NVV"],
    "ÖPNV.VRT": ["ÖPNV.VRT"],
    "ÖPNV.Karlsruhe": ["ÖPNV.KVV"],
    "ÖPNV.Dresden": ["ÖPNV.VVO"],
    "ÖPNV.Magdeburg": ["ÖPNV.marego"],
    "ÖPNV.VMT": ["ÖPNV.VMT"],
    "ÖPNV.Kiel": ["ÖPNV.NAH.SH"],
    "ÖPNV.VVW": ["ÖPNV.VVW"],
    "ÖPNV.VAB": ["ÖPNV.VAB"],
    "ÖPNV.VSN": ["ÖPNV.VSN"],
    "ÖPNV.Wien": ["ÖPNV.VOR Wien"],
    "ÖPNV.Bielefeld": ["ÖPNV.OWL"],
    "ÖPNV.Bremen": ["ÖPNV.VBN"],
    "ÖPNV.Aachen": ["ÖPNV.AVV Aachen"],
    "ÖPNV.Münster": ["ÖPNV.WestfalenTarif"],
    "ÖPNV.Chemnitz": ["ÖPNV.VMS"],
    "ÖPNV.Braunschweig": ["ÖPNV.VRB"],
    "ÖPNV.Saarbrücken": ["ÖPNV.saarVV"],
    "ÖPNV.Freiburg": ["ÖPNV.RVF"],
}
# Sonderfall Klaus: Wiesbaden (RMV) und Mainz (RNN) gegenseitig
# gespiegelt - Meldungen mit Wiesbaden/Mainz in beiden Tickern.
# Fix 29.12.2026 22:17 CET (Klaus): Linie 68 Budenheim<->Hochheim
# (Mainzer Mobilität, ueber Mainz/Wiesbaden) stand nur im RMV, weil
# weder "Wiesbaden" noch "Mainz" woertlich in Station/Route stand.
# Darum Betreiber der beiden Stadtnetze (Mainzer Mobilitaet/ESWE)
# und Budenheim (RNN, Mainz-Bingen) als Spiegel-Signale mitnehmen.
RNN_MIRROR_WORDS = ("wiesbaden", "mainz", "budenheim", "mainzer",
                    "eswe")
# Klaus 28.12.2026 21:20 CET: recherchierte Verbund-Zuordnung,
# noch OHNE eigenen Kanal -> Platzhalter-Bedarf, bis dahin city-only.
# Aschaffenburg-Spessart: Stadt/Lkr. Aschaffenburg + Miltenberg = VAB,
# RMV nur VAB-RMV-Uebergangstarif (kein RMV-Gebiet); Spessart-Orte
# ausserhalb VAB nach Ort (Main-Spessart=NVM, Hessen=RMV), nie pauschal.
# Wuerzburg: VVM seit 1.1.2025 durch NVM abgeloest (inkl. Schweinfurt).
VERBUND_PLATZHALTER_BEDARF = {}  # VAB/VSN live 28.12. 21:48
CHATS = {r: VERBUND_CHATS[v[0]] for r, v in REGION_VERBUND.items()}
CITY_ONLY_REGIONS = sorted(set(CITY_TARGETS) - set(REGION_VERBUND))


def verbund_targets(cand):
    out = list(REGION_VERBUND.get(cand.get("region"), []))
    if cand.get("region") == "ÖPNV.Rhein-Main":
        txt = " ".join(str(cand.get(f) or "") for f in
                       ("station", "from", "to", "agency",
                        "operator")).lower()
        txt += " " + (cand.get("zeile") or "").lower()
        if any(re.search(r"(?<![a-zäöüß])(?<![a-zäöüß]-)" + w
                         + r"(?![a-zäöüß])", txt)
               for w in RNN_MIRROR_WORDS):
            out.append("ÖPNV.RNN")
    return out


def run_helper(script):
    # 30.12.2026: Transitous-Timeout (600 s) riss den ganzen Lauf ab,
    # statt nur diese Quelle als Luecke zu melden (Fatal-Regel).
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, script),
                            "--dry-run"], capture_output=True, text=True,
                           timeout=600)
    except subprocess.TimeoutExpired:
        return {"fatal": f"{script} Timeout nach 600 s",
                "regions": {}}
    if p.returncode != 0:
        return {"fatal": f"{script} exit {p.returncode}: {p.stderr[-300:]}",
                "regions": {}}
    try:
        return json.loads(p.stdout)
    except Exception as e:
        return {"fatal": f"{script} Ausgabe unlesbar: {e}", "regions": {}}


def norm_line(line):
    s = re.sub(r"\(.*?\)", "", str(line or "")).upper()
    s = re.sub(r"^(RNV|STR|BUS)\s*", "", s.strip())
    return re.sub(r"[^A-Z0-9]", "", s)


def same_event(a, b):
    if not (set(verbund_targets(a)) & set(verbund_targets(b))) \
            and a["region"] != b["region"]:
        return False
    if not a.get("line") or not b.get("line"):
        return False
    if norm_line(a["line"]) != norm_line(b["line"]):
        return False
    if a.get("kategorie_rang") != b.get("kategorie_rang"):
        return False
    # Liniennummern kommen im Verbund mehrfach vor (Klaus 22:26 CET):
    # unterschiedlicher Linienweg = andere Fahrt, keine Dublette.
    def norm_route(r):
        return re.sub(r"[^a-z0-9]", "",
                      f"{r.get('from') or ''}{r.get('to') or ''}".lower())
    ra, rb = norm_route(a), norm_route(b)
    if ra and rb and ra != rb:
        return False
    # Unterschiedliche Planabfahrt = andere Fahrt (Klaus 22:59 CET),
    # auch bei gleicher Linie/Linienweg/Ausfall.
    if a.get("planned") and b.get("planned") \
            and a["planned"] != b["planned"]:
        return False
    if bool(a.get("cancelled")) and bool(b.get("cancelled")):
        return True
    if a.get("cancelled") or b.get("cancelled"):
        return False
    return abs(int(a.get("delay_min") or 0)
               - int(b.get("delay_min") or 0)) <= 5


def mark_seen(state_file, records):
    path = os.path.join(HIDDEN, state_file)
    state = {}
    if os.path.exists(path):
        state = json.load(open(path))
    seen = state.setdefault("seen", {})
    now = datetime.now(timezone.utc).isoformat()
    for r in records:
        # Private Laufzeit-Felder (_source, _verbund_ok als set usw.)
        # nie in den State schreiben (Crash 28.12.2026 21:29 CET:
        # set nicht JSON-serialisierbar, State-Datei zerstoert).
        seen[r["key"]] = {**{k: v for k, v in r.items()
                             if not k.startswith("_")},
                          "last_seen": now}
    state["last_check"] = now
    os.makedirs(HIDDEN, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def post(chat_id, text):
    p = subprocess.run([sys.executable,
                        os.path.join(HERE, "telegram_post.py"),
                        "send-message", "--chat-id", str(chat_id),
                        "--text", text], capture_output=True, text=True,
                       timeout=120)
    out = json.loads(p.stdout)
    if not out.get("ok"):
        raise RuntimeError(str(out)[:300])
    return out["result"]["message_id"]


# Klaus 27.12.2026 18:28 + 29.12.2026 22:17 CET: Schienen-
# Stoerungsmeldungen aus den Verbund-Tickern (z. B. RMV: Polizeieinsatz
# Frankfurt Flughafen Fernbf-Koeln, keine Zugfahrten) gehoeren auch in
# den Bahn.Ticker. Bisher war er hier gar nicht verdrahtet; die
# gtfs.de-Alerts liefen nur in die Verbund-Ticker. Linienfahrten
# (RE/RB/ICE/S-Bahn) postet bahn_verspaetungen.py selbst - hier nur
# linienlose Stoerungsmeldungen mit klarem Bahnbezug, sonst Dubletten.
# Bus/Tram/U-Bahn bleibt im OePNV-Ticker.
BAHN_TICKER_CHAT = -1005637985891
BAHN_SPIEGEL_STATE = "oepnv-bahn-spiegel-state.json"
_RAIL_ALERT_RE = re.compile(
    r"bahnverkehr|zugfahrten|fernbf|hauptbahnhof|\bhbf\b|"
    r"strecke.*(?:gesperrt|beeinträchtigt)|sperrung.*strecke",
    re.IGNORECASE)


def bahn_spiegel_kandidaten(cands):
    """Linienlose Schienen-Stoerungsmeldungen, je Ereignis die
    reichste (laengste) Zeile - Kurz-/Langfassung desselben Alerts
    (gtfs.de liefert beide) nur einmal."""
    by_core = {}
    for c in cands:
        if c.get("line"):
            continue
        if c.get("kategorie") != "Störungsmeldung" \
                and "gtfsde-alert" not in str(c.get("key") or ""):
            continue
        text = c.get("zeile") or c.get("reason") or ""
        if not _RAIL_ALERT_RE.search(text):
            continue
        core = re.sub(r"^⚠️\s*(störung\.?\s*–\s*)?", "", text,
                      flags=re.IGNORECASE)
        core = re.split(r"\.\s", core)[0].strip().lower()
        key = core[:90]
        old = by_core.get(key)
        if old is None or len(text) > len(old.get("zeile") or ""):
            by_core[key] = c
    return list(by_core.values())


def live_title(chat_id):
    p = subprocess.run([sys.executable,
                        os.path.join(HERE, "telegram_post.py"),
                        "get-chat", "--chat-id", str(chat_id)],
                       capture_output=True, text=True, timeout=60)
    out = json.loads(p.stdout)
    if not out.get("ok"):
        raise RuntimeError(str(out)[:300])
    return out["result"].get("title") or ""


def bahn_spiegel(cands, now, dry_run=False):
    """Schienen-Stoerungen zusaetzlich in den Bahn.Ticker, Dedup
    ueber eigenen State (Text-Hash/Alert-ID), Live-Titel-Check."""
    treffer = bahn_spiegel_kandidaten(cands)
    result = {"geprueft": len(cands), "treffer": len(treffer),
              "gepostet": [], "skipped_dedup": 0}
    if not treffer:
        return result
    path = os.path.join(HIDDEN, BAHN_SPIEGEL_STATE)
    state = {"seen": {}}
    if os.path.exists(path):
        state = json.load(open(path))
    seen = state.setdefault("seen", {})
    neu = []
    for c in treffer:
        dedup_key = c.get("text_hash") or c.get("alert_id") \
            or c.get("key")
        if dedup_key in seen:
            result["skipped_dedup"] += 1
        else:
            neu.append((dedup_key, c))
    if not neu:
        return result
    if dry_run:
        result["preview"] = [c.get("zeile") for _k, c in neu]
        return result
    title = live_title(BAHN_TICKER_CHAT)
    if "Bahn.Ticker" not in title:
        raise RuntimeError(f"Live-Titel passt nicht: {title!r}")
    lines = ["• " + (c.get("zeile") or c.get("reason") or "")
             for _k, c in neu]
    src_labels = sorted({label for src, _s, _f, label in SOURCES
                         if src in {c.get("_source") for _k, c in neu}})
    text = (f"🇩🇪🚆 Bahn.Ticker – Störung {now:%H:%M} Uhr "
            f"(aus den Verbund-Tickern)\n\n" + "\n".join(lines)
            + "\n\nQuelle: " + "; ".join(src_labels))
    msg_id = post(BAHN_TICKER_CHAT, text)
    stamp = datetime.now(timezone.utc).isoformat()
    for dedup_key, c in neu:
        seen[dedup_key] = {"key": c.get("key"), "msg_id": msg_id,
                           "posted_at": stamp}
        result["gepostet"].append({"key": c.get("key"),
                                    "msg_id": msg_id})
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return result


def bundle_lines(cands):
    """Zeilen eines Sammelposts. Ausfaelle gleicher Linie/Linienweg
    nur mit einzelnen Planabfahrten buendeln (Klaus 22:59 CET)."""
    lines, groups, order = [], {}, []
    # Klaus 29.12.2026: Ausfall einmal je Kurs (trip_id), frueheste
    # Haltestelle/Planzeit, nicht je Haltestelle (S4 MDV unuebersichtlich).
    _agg = {}
    for c in cands:
        if c.get("cancelled") and c.get("trip_id"):
            k = (c["trip_id"], c.get("date"))
            old = _agg.get(k)
            if old is None or (c.get("planned") or "99:99") < (old.get("planned") or "99:99"):
                _agg[k] = c
    if _agg:
        _seen = set(); _cands = []
        for c in cands:
            if c.get("cancelled") and c.get("trip_id"):
                k = (c["trip_id"], c.get("date"))
                if k in _seen: continue
                _seen.add(k); _cands.append(_agg[k])
            else:
                _cands.append(c)
        cands = _cands
    for c in cands:
        zeile = c["zeile"]
        if c.get("cancelled") and c.get("planned") and c.get("station") \
                and f", plan {c['planned']} ab {c['station']}: fällt aus" in zeile:
            base = zeile.replace(
                f", plan {c['planned']} ab {c['station']}: fällt aus",
                ": fällt aus", 1)
            gkey = (base, c["station"])
            if gkey not in groups:
                groups[gkey] = {"base": base, "station": c["station"],
                                "times": []}
                order.append(("group", gkey))
            if c["planned"] not in groups[gkey]["times"]:
                groups[gkey]["times"].append(c["planned"])
        elif c.get("cancelled") and "fällt aus" in zeile \
                and not c.get("planned"):
            # Keine Planzeit in Quelle: je Fahrt eigene Zeile, ehrlich.
            order.append(("line", zeile + " (Planabfahrt nicht in Quelle)"))
        else:
            order.append(("line", zeile))
    counts = collections.Counter(v for kind, v in order if kind == "line")
    done = set()
    for kind, v in order:
        if kind == "group":
            if v in done:
                continue
            done.add(v)
            g = groups[v]
            times = sorted(g["times"])
            if len(times) == 1:
                lines.append(g["base"].replace(
                    ": fällt aus",
                    f", plan {times[0]} ab {g['station']}: fällt aus", 1))
            else:
                joined = ", ".join(times[:-1]) + f" und {times[-1]}"
                lines.append(g["base"].replace(
                    ": fällt aus",
                    f", plan {joined} ab {g['station']}: fallen aus", 1))
        else:
            if v in done:
                continue
            done.add(v)
            n = counts[v]
            # Identische Ausfall-Zeile ohne Zeit: nicht als xN buendeln,
            # sondern je Fahrt wiederholen (order enthaelt sie n-mal,
            # done wuerde sie schlucken) -> hier n Zeilen ausgeben.
            if "Planabfahrt nicht in Quelle" in v:
                lines.extend([v] * n)
            else:
                lines.append(v + (f" ×{n} Fahrten" if n > 1 else ""))
    return ["• " + ln for ln in lines]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="nur mischen/prüfen, nichts posten/markieren")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    now = datetime.now(BERLIN)
    report = {"checked_at": now.isoformat(), "dry_run": args.dry_run,
              "sources": {}, "regions": {}, "errors": [],
              "wiring": {"ticker_chats": sorted(VERBUND_CHATS),
                         "region_verbund": REGION_VERBUND,
                         "city_only_regions": CITY_ONLY_REGIONS,
                         "verbund_platzhalter_bedarf": VERBUND_PLATZHALTER_BEDARF}}
    # Alte Wien-Web-Kennungen (Doppel-Dedup)
    wien_web_seen = {}
    try:
        wien_web_seen = json.load(open(os.path.join(
            HIDDEN, "oepnv-wien-web-seen.json"))).get("seen", {})
    except Exception as e:
        report["errors"].append(f"oepnv-wien-web-seen.json unlesbar: {e}")
    accepted, suppressed_cross = [], []
    per_source_records = collections.defaultdict(list)
    for src, script, state_file, label in SOURCES:
        data = run_helper(script)
        info = {"label": label, "errors": data.get("errors", []),
                "fatal": data.get("fatal"), "candidates": 0,
                "suppressed": 0, "suppressed_keys": []}
        if data.get("stats"):
            info["stats"] = data["stats"]
        # Klaus 29.12.2026: fehlende Stationen namentlich, nicht nur X/Y
        cov = {}
        for region, reg in data.get("regions", {}).items():
            if reg.get("coverage_note"):
                cov[region] = {"stations_ok": reg.get("stations_ok"),
                               "stations_total": reg.get("stations_total"),
                               "stations_missing": reg.get("stations_missing", []),
                               "coverage_note": reg["coverage_note"]}
        if cov:
            info["coverage"] = cov
            report.setdefault("coverage_notes", {}).update(cov)
        report["sources"][src] = info
        if data.get("fatal"):
            report["errors"].append(f"{src}: {data['fatal']}")
            continue
        for region, reg in data.get("regions", {}).items():
            for rec in reg.get("suppressed", []):
                info["suppressed"] += 1
                info["suppressed_keys"].append({
                    "region": region,
                    "key": rec.get("key"),
                    "grund": rec.get("suppressed_reason")
                    or "bereits gepostet",
                })
            for cand in reg.get("candidates", []):
                cand = {**cand, "_source": src}
                info["candidates"] += 1
                # Wien: alte Web-Check-Kennung zur selben Linie/Störung
                if src == "wien" and wien_web_seen:
                    wl_id = cand["key"].split("|")[2].lower() \
                        if cand["key"].count("|") >= 2 else ""
                    hit = [k for k, v in wien_web_seen.items()
                           if wl_id and wl_id in k.lower()
                           and str(v.get("line")) == str(cand.get("line"))]
                    # Nur Störungsmeldungen (keine Verspätungs-Fahrten)
                    if hit and "|WL|" in cand["key"]:
                        suppressed_cross.append(
                            {"key": cand["key"], "region": region,
                             "source": src,
                             "grund": f"Wien-Web-Kennung {hit[0]} bereits "
                                      f"gepostet"})
                        per_source_records[src].append(cand)
                        continue
                dup = next((a for a in accepted
                            if a["_source"] != src
                            and same_event(a, cand)), None)
                if dup:
                    _merge_operator(dup, cand)
                    suppressed_cross.append(
                        {"key": cand["key"], "region": region,
                         "source": src, "duplicate_of": dup["key"],
                         "duplicate_of_source": dup["_source"],
                         "grund": f"quellenübergreifend doppelt zu "
                                  f"{dup['key']}"})
                    per_source_records[src].append(cand)
                else:
                    accepted.append(cand)
                    per_source_records[src].append(cand)
    report["suppressed_cross"] = suppressed_cross
    # Klaus 27.12.2026 00:30: 30 Min. nach tatsaechlicher Abfahrt
    # keine weiteren Meldungen in der verlassenen Region. Ticker-
    # Region nur streichen, wenn Abfahrtsstadt zu ihr gehoert und
    # das Ziel nicht ebenfalls in ihr liegt (Wiesbaden->Frankfurt
    # bleibt Rhein-Main; Frankfurt->Kassel faellt aus Rhein-Main).
    # Stadtziele filtert oepnv_stadt_routing je Ziel; Kandidat bleibt
    # fuer Stadt-Routing neuer Regionen erhalten.
    ticker_suppressed = []
    for cand in accepted:
        kws = [kw for kw, _n in CITY_TARGETS.get(cand["region"], [])]
        cand["_ticker_cutoff"] = bool(kws) and all(
            target_left(cand, kw, now) for kw in kws
            if kw in str(cand.get("station") or "").lower()) and any(
            kw in str(cand.get("station") or "").lower() for kw in kws)
        if cand["_ticker_cutoff"]:
            ticker_suppressed.append(
                {"key": cand["key"], "region": cand["region"],
                 "grund": "30 Min. nach tatsaechlicher Abfahrt, "
                          "Region verlassen"})
    report["suppressed_region_cutoff"] = ticker_suppressed
    # Verbund-Gruppierung: Kandidat kann in 2 Verbund-Ticker
    # (Wiesbaden/Mainz RMV+RNN). City-only-Regionen ohne Verbund
    # bleiben als eigene Eintraege fuer Stadt-Routing/Report.
    by_region = collections.defaultdict(list)
    for cand in accepted:
        if cand.get("_ticker_cutoff"):
            continue
        targets = verbund_targets(cand)
        cand["_verbund_targets"] = targets
        cand["_verbund_ok"] = set()
        if targets:
            for t in targets:
                by_region[t].append(cand)
        else:
            by_region[cand["region"]].append(cand)
    posted_records = collections.defaultdict(list)
    for region in sorted(by_region):
        cands = sorted(by_region[region],
                       key=lambda r: (r.get("kategorie_rang", 90),
                                      not r.get("cancelled"),
                                      -int(r.get("delay_min") or 0),
                                      r.get("line") or ""))
        chat_id = VERBUND_CHATS.get(region)
        entry = {"chat_id": chat_id, "candidates": len(cands),
                 "keys": [c["key"] for c in cands], "msg_ids": [],
                 "sources": sorted({c["_source"] for c in cands}),
                 "mode": "ticker" if chat_id else "city_only"}
        report["regions"][region] = entry
        if not chat_id:
            if region in CITY_ONLY_REGIONS:
                entry["disposition"] = (
                    "kein eigener Ticker; Grosslagen via Stadt-Routing, "
                    "uebrige Kandidaten begrenzt verworfen")
            else:
                entry["error"] = ("keine Chat-ID verdrahtet, "
                                  "Kandidaten nicht gepostet")
                report["errors"].append(f"{region}: keine Chat-ID")
            continue
        lines = bundle_lines(cands)
        entry["lines"] = len(lines)
        src_labels = [label for src, _s, _f, label in SOURCES
                      if src in entry["sources"]]
        # Teil 1/2 ab >15 Zeilen oder wenn ein Teil zu lang wuerde
        # (lange Alert-Texte, Telegram-Limit 4096 Zeichen)
        chunks, cur, cur_len = [], [], 0
        for ln in lines:
            if cur and (len(cur) >= 15 or cur_len + len(ln) + 1 > 3500):
                chunks.append(cur)
                cur, cur_len = [], 0
            cur.append(ln)
            cur_len += len(ln) + 1
        if cur:
            chunks.append(cur)
        if args.dry_run:
            entry["preview"] = chunks[0][:5] if chunks else []
            continue
        try:
            for idx, chunk in enumerate(chunks, 1):
                teil = (f" Teil {idx}/{len(chunks)}"
                        if len(chunks) > 1 else "")
                cov_notes = []
                for src_region in sorted({c.get("region") for c in cands}):
                    note = (report.get("coverage_notes") or {}).get(src_region, {}).get("coverage_note")
                    if note and note not in cov_notes:
                        cov_notes.append(note)
                cov_text = ("\n\n" + "\n".join(cov_notes)) if cov_notes and idx == len(chunks) else ""
                text = (f"🚇 {region} – Störungen "
                        f"{now:%H:%M} Uhr{teil}\n\n"
                        + "\n".join(chunk)
                        + cov_text
                        + "\n\nQuelle: " + "; ".join(src_labels))
                entry["msg_ids"].append(post(chat_id, text))
            for c in cands:
                c.setdefault("_verbund_ok", set()).add(region)
                if set(c.get("_verbund_targets") or []) <= c["_verbund_ok"]:
                    posted_records[c["_source"]].append(c)
        except Exception as e:
            entry["error"] = str(e)
            report["errors"].append(f"{region}: Post-Fehler {e}")
    # Stadt-Routing nur noch fuer Regionen OHNE Verbund-Kanal
    # (Klaus 28.12.2026: lokaler OePNV raus aus Stadtgruppen,
    # sobald Verbund-Alternative vorhanden ist).
    stadt_ok = True
    try:
        report["stadt_oepnv"] = _stadt_route(
            [c for c in accepted if not verbund_targets(c)],
            post, dry_run=args.dry_run, now=now,
            covered_regions=set(REGION_VERBUND))
    except Exception as e:
        stadt_ok = False
        report["stadt_oepnv"] = {"error": str(e)}
        report["errors"].append(f"stadt_oepnv: {e}")
    # Klaus 28.12.2026 21:29 CET: Verkehrsunfaelle/Sperrungen/
    # Gefahren mit Strassenbezug aus OePNV-Tickern regional in die
    # normalen Blitzer/Stadt/Autobahn-Gruppen spiegeln, reine
    # OePNV-Verspaetungen nicht (oepnv_strassen_spiegel.py).
    try:
        report["strassen_spiegel"] = _strassen_spiegel(
            accepted, post, dry_run=args.dry_run, now=now)
    except Exception as e:
        report["strassen_spiegel"] = {"error": str(e)}
        report["errors"].append(f"strassen_spiegel: {e}")
    # Klaus 29.12.2026 22:17 CET: Schienen-Stoerungen aus den
    # Verbund-Tickern zusaetzlich in den Bahn.Ticker (s. oben).
    try:
        report["bahn_spiegel"] = bahn_spiegel(
            accepted, now, dry_run=args.dry_run)
    except Exception as e:
        report["bahn_spiegel"] = {"error": str(e)}
        report["errors"].append(f"bahn_spiegel: {e}")
    if not args.dry_run:
        # Kennungen erst nach Erfolg markieren; quellenübergreifend
        # unterdrückte ebenfalls (sonst kämen sie jeden Lauf wieder).
        # City-only-Kandidaten erst nach erfolgreichem Stadt-Routing:
        # Grosslagen sind dann gequeued/gepostet, Nicht-Grosslagen
        # werden nach Klaus' Begrenzung bewusst nicht weitergefuehrt.
        state_files = {src: f for src, _s, f, _l in SOURCES}
        posted_keys = {c["key"] for recs in posted_records.values()
                       for c in recs}
        suppressed_keys = {s["key"] for s in suppressed_cross} | {
            c["key"] for c in accepted if c.get("_ticker_cutoff")}
        city_only_keys = {c["key"] for c in accepted
                          if c["region"] in CITY_ONLY_REGIONS} \
            if stadt_ok else set()
        for src, records in per_source_records.items():
            ok = [r for r in records
                  if r["key"] in posted_keys
                  or r["key"] in suppressed_keys
                  or r["key"] in city_only_keys]
            if ok:
                mark_seen(state_files[src], ok)
    out = json.dumps(report, ensure_ascii=False, indent=1,
                     default=lambda o: sorted(o)
                     if isinstance(o, (set, frozenset)) else str(o))
    if args.report:
        with open(args.report, "w") as f:
            f.write(out + "\n")
    print(out)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Staedtischer OePNV on top in Stadt-Blitzergruppen (Klaus 23.12.2026
14:01 CET): nur Grosslagen, max. 1 Sammelpost je Stadtgruppe/Stunde
(Buendelung im :35-Fenster), akut (Sperrung/Person im Gleis) sofort.
Kandidaten kommen aus oepnv_post_run.py (regionale Ticker-Laeufe);
hier Queue + Dedup-State je Stadtgruppe, Zeilen begrenzt (max. 8)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oepnv_region_cutoff import target_left, keyword_in, cutoff_passed
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
HIDDEN = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse")
QUEUE_FILE = os.path.join(HIDDEN, "oepnv-stadt-queue.json")
MAX_LINES = 8
AKUT = ("person im gleis", "personen im gleis", "streckensperrung",
        "liniensperrung", "gesperrt", "sperrung")
GROSS = AKUT + ("ersatzverkehr", "großstörung", "grossstoerung",
                "notarzteinsatz", "polizeieinsatz", "oberleitung",
                "stellwerk", "signalstörung", "signalstoerung")
# Region -> [(Stadt-Schluesselwort im Kandidatentext, Zielname im Inventar)]
CITY_TARGETS = {
    "ÖPNV.Rhein-Main": [("frankfurt", "Blitzer.Frankfurt & ÖPNV"),
                        ("wiesbaden", "Blitzer.Wiesbaden & ÖPNV"),
                        ("mainz", "Blitzer.Mainz & ÖPNV"),
                        ("darmstadt", "Blitzer.Darmstadt & ÖPNV"),
                        ("offenbach", "Blitzer.Offenbach & ÖPNV"),
                        ("hanau", "Blitzer.Hanau & ÖPNV")],
    "ÖPNV.Berlin": [("berlin", "Blitzer030 Berlin & ÖPNV")],
    "ÖPNV.Hamburg": [("hamburg", "Blitzer.Hamburg & ÖPNV")],
    "ÖPNV.München": [("münchen", "Blitzer.München"),
                     ("muenchen", "Blitzer.München")],
    "ÖPNV.Köln-Bonn": [("köln", "Blitzer.Köln & ÖPNV"),
                       ("bonn", "Blitzer.Bonn & ÖPNV")],
    # Stuttgart/Wien zusammengelegt (Klaus 23.12.2026): kein eigener
    # OePNV-Ticker, Grosslagen in den gemeinsamen Blitzer-&-OePNV-Chat.
    "ÖPNV.Stuttgart": [("stuttgart", "Blitzer.Stuttgart")],
    "ÖPNV.Wien": [("wien", "Blitzer.Wien & ÖPNV 🇦🇹")],
    "ÖPNV.Hannover": [("hannover", "Blitzer.Hannover & ÖPNV")],
    "ÖPNV.Ruhrgebiet": [("essen", "Blitzer.Essen & ÖPNV"),
                        ("dortmund", "Blitzer.Dortmund & ÖPNV"),
                        ("bochum", "Blitzer.Bochum & ÖPNV"),
                        ("duisburg", "Blitzer.Duisburg & ÖPNV"),
                        ("oberhausen", "Blitzer.Oberhausen & ÖPNV"),
                        ("gelsenkirchen", "Blitzer.Bochum & ÖPNV")],
    "ÖPNV.Rhein-Neckar": [("mannheim", "Blitzer.Mannheim & ÖPNV"),
                          ("heidelberg", "Blitzer.Mannheim & ÖPNV"),
                          ("ludwigshafen", "Blitzer.Speyer & ÖPNV"),
                          ("speyer", "Blitzer.Speyer & ÖPNV")],
    "ÖPNV.Nürnberg": [("nürnberg", "Blitzer.Nürnberg")],
    "ÖPNV.Leipzig": [("leipzig", "Blitzer.Leipzig & ÖPNV")],
    "ÖPNV.Dresden": [("dresden", "Blitzer.Dresden")],
    "ÖPNV.Bremen": [("bremen", "Blitzer.Bremen & ÖPNV")],
    "ÖPNV.Karlsruhe": [("karlsruhe", "Blitzer.Karlsruhe")],
    "ÖPNV.Aachen": [("aachen", "Blitzer.Aachen & ÖPNV")],
    "ÖPNV.Bielefeld": [("bielefeld", "Blitzer.Bielefeld & ÖPNV")],
    "ÖPNV.Kassel": [("kassel", "Blitzer.Kassel")],
    "ÖPNV.Augsburg": [("augsburg", "Blitzer.Augsburg")],
    "ÖPNV.Braunschweig": [("braunschweig", "Blitzer.Braunschweig & ÖPNV"),
                          ("wolfsburg", "Blitzer.Braunschweig & ÖPNV")],
    "ÖPNV.Chemnitz": [("chemnitz", "Blitzer.Chemnitz & ÖPNV")],
    "ÖPNV.Kiel": [("kiel", "Blitzer.Kiel")],
    # Duesseldorf integriert (Klaus 24.12.2026): kein eigener Ticker,
    # Grosslagen in die lokale Gruppe (inkl. Neuss/Kreis Mettmann).
    "ÖPNV.Düsseldorf": [("düsseldorf", "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV"),
                        ("neuss", "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV"),
                        ("mettmann", "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV")],
    "ÖPNV.Halle": [("halle", "Blitzer.Halle & ÖPNV")],
    "ÖPNV.Magdeburg": [("magdeburg", "Blitzer.Magdeburg")],
    "ÖPNV.Freiburg": [("freiburg", "Blitzer.Freiburg & ÖPNV")],
    "ÖPNV.Saarbrücken": [("saarbrücken", "Blitzer.Saarbrücken & ÖPNV")],
    "ÖPNV.Münster": [("münster", "Blitzer.Münster & ÖPNV")],
    # Klaus 28.12.2026 21:20 CET: Verbund recherchiert, noch kein
    # eigener Verbund-Kanal -> Grosslagen city-only Stadtgruppe,
    # Platzhalter-Bedarf OePNV.VAB/VSN/VRT/NVM (siehe oepnv_post_run).
    "ÖPNV.VAB": [("aschaffenburg", "Blitzer.Aschaffenburg-Spessart & ÖPNV"),
                 ("miltenberg", "Blitzer.Aschaffenburg-Spessart & ÖPNV")],
    "ÖPNV.VSN": [("göttingen", "Blitzer.Göttingen & ÖPNV"),
                 ("northeim", "Blitzer.Göttingen & ÖPNV")],
    "ÖPNV.VRT": [("trier", "Blitzer.Trier")],
    "ÖPNV.NVM": [("würzburg", "Blitzer.Würzburg"),
                 ("schweinfurt", "Blitzer.Würzburg")],
    "ÖPNV.VMT": [("erfurt", "Blitzer.Erfurt"), ("jena", "Blitzer.Jena")],
    "ÖPNV.VVW": [("rostock", "Blitzer.Rostock-Mittleres Mecklenburg")],
}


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


def is_grosslage(cand):
    txt = (cand.get("zeile") or "").lower()
    if any(k in txt for k in GROSS):
        return True
    if cand.get("cancelled") and cand.get("kategorie_rang", 90) <= 40:
        return True  # Ausfall Regional/S-Bahn/U-Bahn/Tram, kein Bus-Minutenkram
    return int(cand.get("delay_min") or 0) > 30


def is_akut(cand):
    txt = (cand.get("zeile") or "").lower()
    # Geplante kuenftige Sperrungen sind nicht akut (Stunden-Buendelung)
    if re.search(r"am (samstag|sonntag|montag|dienstag|mittwoch|"
                 r"donnerstag|freitag),? \d{1,2}\.", txt):
        return False
    return any(k in txt for k in AKUT)


def targets_for(cand, inventory=None, now=None):
    inv = inventory if inventory is not None else _inventory()
    # Stadt nur aus Station/Route, nicht aus Alert-Volltext
    # (sonst z. B. Stuttgarter Stadtteil Muenster -> Muenster-Gruppe)
    # Klaus 25.12.2026 02:28 CET: ALLE betroffenen lokalen Ziele
    # (Bus 671 Darmstadt->Gross-Umstadt gehoert auch nach Darmstadt),
    # nicht nur das erste passende. Zeilenkopf mitpruefen (Route
    # steht dort), Alert-Volltext weiterhin nicht (Muenster-Falle).
    txt = " ".join(str(cand.get(f) or "") for f in
                   ("station", "from", "to")).lower()
    txt += " " + (cand.get("zeile") or "")[:120].lower()
    # Frankfurt (Oder) ist nicht Frankfurt am Main (25.12.2026).
    txt = re.sub(r"frankfurt\s*\(oder\)|frankfurt\s*/\s*oder",
                 "frankfurtoder", txt)
    if not txt.strip():
        txt = (cand.get("zeile") or "")[:60].lower()
    out = []
    targets = CITY_TARGETS.get(cand.get("region"), [])
    # Ein-Stadt-Regionen sind durch die Quellenregion bereits sicher
    # zugeordnet; Routennamen muessen den Stadtnamen nicht enthalten.
    unique_names = {name for _keyword, name in targets}
    if len(unique_names) == 1:
        name = next(iter(unique_names))
        # Ein-Stadt-Region: Cutoff nur, wenn Abfahrtsstation diese
        # Stadt ist und Ziel ausserhalb liegt.
        if any(target_left(cand, kw, now) for kw, _n in targets):
            return []
        return [inv[name]] if name in inv else []
    for keyword, name in targets:
        # Wortgrenzen statt Substring (Klaus 25.12.2026 03:09 CET:
        # "essen" in "Langen (Hessen)" -> Essen/Ruhrgebiet und
        # "münster" in "Neumünster" -> Münster fehlgeroutet).
        if re.search(r"(?<![a-zäöüß])" + re.escape(keyword)
                     + r"(?![a-zäöüß])", txt) \
                and not target_left(cand, keyword, now) \
                and not (keyword_in(keyword, cand.get("from"))
                         and not keyword_in(keyword, cand.get("station"))
                         and not keyword_in(keyword, cand.get("to"))) \
                and name in inv and inv[name] not in out:
            out.append(inv[name])
    return out


def origin_targets_for(cand, inventory=None, now=None):
    """Ziele der Abfahrtsstation (Herkunft). Klaus 27.12.2026:
    Wiesbaden-Meldung stand im Rhein-Main-Ticker, fehlte aber in
    Wiesbaden, weil Stadt-Routing nur stuendlich buendelt. Herkunft
    ist sofort faellig (max. 1/Stunde/Ziel bleibt), Zielstaedte
    weiter gebuendelt."""
    inv = inventory if inventory is not None else _inventory()
    out = []
    for keyword, name in CITY_TARGETS.get(cand.get("region"), []):
        if keyword_in(keyword, cand.get("station")) \
                and not target_left(cand, keyword, now) \
                and not (keyword_in(keyword, cand.get("from"))
                         and not keyword_in(keyword, cand.get("station"))
                         and not keyword_in(keyword, cand.get("to"))) \
                and name in inv and inv[name] not in out:
            out.append(inv[name])
    return out


def _load():
    try:
        return json.load(open(QUEUE_FILE))
    except Exception:
        return {"queue": {}, "seen": {}, "last_post": {}}


def _save(state):
    os.makedirs(HIDDEN, exist_ok=True)
    json.dump(state, open(QUEUE_FILE, "w"), ensure_ascii=False, indent=1)


def route_candidates(cands, post_fn, dry_run=False, now=None,
                     covered_regions=None):
    """Grosslagen in Stadt-Queue; akut sofort, Rest im :35-Fenster
    (erster Lauf ab Minute 35, max. 1 Post/Stadtgruppe/Stunde).
    covered_regions: Regionen mit eigenem Verbund-Ticker (Klaus
    28.12.2026 Verbund-Umbau) - Alt-Queue-Eintraege solcher Regionen
    verwerfen, nie in die reine Blitzer-Stadtgruppe senden
    (Fehlroute Blitzer030 Msg1086 28.12.2026 22:06 CET)."""
    now = now or datetime.now(BERLIN)
    inv = _inventory()
    state = _load()
    covered = set(covered_regions or ())
    dropped = 0
    for _cid in list(state["queue"]):
        _before = len(state["queue"][_cid])
        state["queue"][_cid] = [x for x in state["queue"][_cid]
                                if x.get("region") not in covered]
        dropped += _before - len(state["queue"][_cid])
    report = {"queued": 0, "posted": {}, "skipped_dedup": 0,
              "dropped_covered_queue": dropped, "targets": {}}
    # Queue fuellen (Dedup 60 Min. je Stadtgruppe+Key)
    # Klaus 25.12.2026 02:29 CET: mehrere Meldungen derselben Linie
    # alle verteilen (Bus 671 +88 UND +24 Min. nach Darmstadt) -
    # wer dieselbe Linie+Region wie eine Grosslage im selben Lauf
    # hat, wird mitverteilt, auch unter der >30-Schwelle.
    # Alt-Queue migrieren (RB10 Wiesbaden 27.12.2026): Herkunft aus
    # Zeile erkennen, Planzeit/Datum aus Key/Zeile fuer Cutoff.
    for _cid, _q in state["queue"].items():
        for _x in _q:
            if "origin" not in _x:
                _x["origin"] = False
                for _kw, _name in CITY_TARGETS.get(_x.get("region"), []):
                    if inv.get(_name) == int(_cid) and (
                            keyword_in(_kw, _x.get("station"))
                            or f"ab {_kw}" in str(_x.get("zeile") or "").lower()):
                        _x["origin"] = True
                        _x.setdefault("station", _kw)
            if not _x.get("planned"):
                _m = re.search(r"\bplan (\d{2}:\d{2})\b",
                               str(_x.get("zeile") or ""))
                if _m:
                    _x["planned"] = _m.group(1)
            if not _x.get("date"):
                _m = re.search(r"\|(\d{4}-\d{2}-\d{2})\|",
                               str(_x.get("key") or ""))
                if _m:
                    _x["date"] = _m.group(1)
    gross_lines = {(c.get("region"), str(c.get("line") or ""))
                   for c in cands if is_grosslage(c) and c.get("line")}
    for cand in cands:
        if not is_grosslage(cand) and (cand.get("region"),
                str(cand.get("line") or "")) not in gross_lines:
            continue
        origin_ids = set(origin_targets_for(cand, inv, now))
        for chat_id in targets_for(cand, inv, now):
            key = f"{chat_id}|{cand.get('key')}"
            seen_at = state["seen"].get(key)
            if seen_at and datetime.fromisoformat(seen_at) > \
                    now - timedelta(minutes=60):
                report["skipped_dedup"] += 1
                continue
            q = state["queue"].setdefault(str(chat_id), [])
            # Identische Zeile je Ziel nur einmal (Msg342 27.12.2026:
            # gtfs.de-Alert mit rotierender ID zweimal im selben Post).
            norm_zeile = re.sub(r"\s+", " ",
                                str(cand.get("zeile") or "")).strip().lower()
            if any(x["key"] == cand.get("key") for x in q) or any(
                    re.sub(r"\s+", " ", str(x.get("zeile") or "")
                           ).strip().lower() == norm_zeile for x in q):
                report["skipped_dedup"] += 1
                continue
            q.append({"key": cand.get("key"), "zeile": cand.get("zeile"),
                      "region": cand.get("region"),
                      "station": cand.get("station"),
                      "from": cand.get("from"), "to": cand.get("to"),
                      "date": cand.get("date"),
                      "planned": cand.get("planned"),
                      "planned_arrival": cand.get("planned_arrival"),
                      "actual_departure_iso":
                          cand.get("actual_departure_iso"),
                      "origin": chat_id in origin_ids,
                      "akut": is_akut(cand),
                      "delay_min": int(cand.get("delay_min") or 0),
                      "cancelled": bool(cand.get("cancelled")),
                      "queued_at": now.isoformat()})
            report["queued"] += 1
    # Senden: akut immer, sonst nur :35-:59 und 1/Stunde/Ziel
    for chat_id, q in list(state["queue"].items()):
        # alte Queue (>3 Std.) vor der Faelligkeit verwerfen; ebenso
        # Fahrten, deren Planzeit (Key ...|YYYY-MM-DD|HH:MM) schon
        # >60 Min. vorbei ist (Backlog darf nicht stale posten).
        def _fresh(x):
            if datetime.fromisoformat(x["queued_at"]) \
                    <= now - timedelta(hours=3):
                return False
            m = re.search(r"\|(\d{4}-\d{2}-\d{2})\|(\d{2}:\d{2})$",
                          str(x.get("key") or ""))
            if m:
                plan = datetime.fromisoformat(
                    f"{m.group(1)}T{m.group(2)}").replace(tzinfo=BERLIN)
                if plan < now - timedelta(minutes=60):
                    return False
                return True
            # Fallback: "plan HH:MM" in der Zeile, Datum = Queue-Tag
            m = re.search(r"\bplan (\d{2}):(\d{2})\b",
                          str(x.get("zeile") or ""))
            if m:
                queued = datetime.fromisoformat(x["queued_at"])
                plan = queued.replace(hour=int(m.group(1)),
                                      minute=int(m.group(2)),
                                      second=0, microsecond=0)
                if plan < queued - timedelta(hours=6):
                    plan += timedelta(days=1)
                elif plan > queued + timedelta(hours=12):
                    plan -= timedelta(days=1)
                if plan < now - timedelta(minutes=60):
                    return False
            return True
        q = [x for x in q if _fresh(x)
             and not (x.get("origin") and cutoff_passed(x, now)
                      and not (str(x.get("station") or "").split()[:1]
                               and str(x.get("station")).split()[0].lower()
                               in str(x.get("to") or "").lower()))]
        state["queue"][chat_id] = q
        if not q:
            continue
        akut = [x for x in q if x["akut"]]
        last = state["last_post"].get(chat_id)
        hour_ok = not last or datetime.fromisoformat(last) <= \
            now - timedelta(minutes=55)
        # Klaus 25.12.2026 02:23 CET: S6 Frankfurt->Darmstadt hing in
        # der Stadt-Queue, weil der stuendliche Weihnachts-/Wochenend-
        # OePNV-Lauf (:21) nie ins :35-Fenster faellt. Darum auch
        # senden, wenn der aelteste Queue-Eintrag >45 Min. wartet
        # (Buendelung bleibt, max. 1 Post/Stadtgruppe/Stunde bleibt).
        oldest = min((datetime.fromisoformat(x["queued_at"])
                      for x in q), default=now)
        waited = oldest <= now - timedelta(minutes=45)
        origin_due = hour_ok and any(x.get("origin") for x in q)
        due = bool(akut) or origin_due or \
            (hour_ok and (35 <= now.minute or waited))
        if not due:
            continue
        _seen_zeilen, _dedup_q = set(), []
        for x in sorted(q, key=lambda x: (not x["akut"],
                                          not x["cancelled"],
                                          -x["delay_min"])):
            nz = re.sub(r"\s+", " ",
                        str(x.get("zeile") or "")).strip().lower()
            if nz in _seen_zeilen:
                continue
            _seen_zeilen.add(nz); _dedup_q.append(x)
        items = _dedup_q[:MAX_LINES]
        def _short(z):
            z = re.sub(r"^[^\w]*", "", z or "")
            return z if len(z) <= 300 else z[:297] + "…"
        lines = ["• 🚊 " + _short(x["zeile"]) for x in items]
        text = (f"🚊 ÖPNV {items[0]['region'].replace('ÖPNV.', '')} – "
                f"Großlage {now:%H:%M} Uhr\n\n" + "\n".join(lines) +
                "\n\nSichtung: DM @Uffbasse_bot")
        report["targets"][chat_id] = {"lines": len(lines),
                                      "akut": bool(akut),
                                      "preview": lines[:3]}
        if dry_run:
            continue
        msg_id = post_fn(int(chat_id), text)
        report["posted"][chat_id] = msg_id
        state["last_post"][chat_id] = now.isoformat()
        for x in items:
            state["seen"][f"{chat_id}|{x['key']}"] = now.isoformat()
        state["queue"][chat_id] = [x for x in q if x not in items]
    if not dry_run:
        _save(state)
    return report

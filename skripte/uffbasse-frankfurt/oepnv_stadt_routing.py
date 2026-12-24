#!/usr/bin/env python3
"""Staedtischer OePNV on top in Stadt-Blitzergruppen (Klaus 23.12.2026
14:01 CET): nur Grosslagen, max. 1 Sammelpost je Stadtgruppe/Stunde
(Buendelung im :35-Fenster), akut (Sperrung/Person im Gleis) sofort.
Kandidaten kommen aus oepnv_post_run.py (regionale Ticker-Laeufe);
hier Queue + Dedup-State je Stadtgruppe, Zeilen begrenzt (max. 8)."""
import json, os, re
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
    "ÖPNV.München": [("münchen", "Blitzer.München & ÖPNV"),
                     ("muenchen", "Blitzer.München & ÖPNV")],
    "ÖPNV.Köln-Bonn": [("köln", "Blitzer.Köln & ÖPNV"),
                       ("bonn", "Blitzer.Bonn & ÖPNV")],
    # Stuttgart/Wien zusammengelegt (Klaus 23.12.2026): kein eigener
    # OePNV-Ticker, Grosslagen in den gemeinsamen Blitzer-&-OePNV-Chat.
    "ÖPNV.Stuttgart": [("stuttgart", "Blitzer.Stuttgart & ÖPNV")],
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
    "ÖPNV.Nürnberg": [("nürnberg", "Blitzer.Nürnberg & ÖPNV")],
    "ÖPNV.Leipzig": [("leipzig", "Blitzer.Leipzig & ÖPNV")],
    "ÖPNV.Dresden": [("dresden", "Blitzer.Dresden & ÖPNV")],
    "ÖPNV.Bremen": [("bremen", "Blitzer.Bremen & ÖPNV")],
    "ÖPNV.Karlsruhe": [("karlsruhe", "Blitzer.Karlsruhe & ÖPNV")],
    "ÖPNV.Aachen": [("aachen", "Blitzer.Aachen & ÖPNV")],
    "ÖPNV.Bielefeld": [("bielefeld", "Blitzer.Bielefeld & ÖPNV")],
    "ÖPNV.Kassel": [("kassel", "Blitzer.Kassel & ÖPNV")],
    "ÖPNV.Augsburg": [("augsburg", "Blitzer.Augsburg & ÖPNV")],
    "ÖPNV.Braunschweig": [("braunschweig", "Blitzer.Braunschweig & ÖPNV"),
                          ("wolfsburg", "Blitzer.Braunschweig & ÖPNV")],
    "ÖPNV.Chemnitz": [("chemnitz", "Blitzer.Chemnitz & ÖPNV")],
    "ÖPNV.Kiel": [("kiel", "Blitzer.Kiel & ÖPNV")],
    # Duesseldorf integriert (Klaus 24.12.2026): kein eigener Ticker,
    # Grosslagen in die lokale Gruppe (inkl. Neuss/Kreis Mettmann).
    "ÖPNV.Düsseldorf": [("düsseldorf", "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV"),
                        ("neuss", "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV"),
                        ("mettmann", "Blitzer.Düsseldorf-Neuss-Mettmann & ÖPNV")],
    "ÖPNV.Halle": [("halle", "Blitzer.Halle & ÖPNV")],
    "ÖPNV.Magdeburg": [("magdeburg", "Blitzer.Magdeburg & ÖPNV")],
    "ÖPNV.Freiburg": [("freiburg", "Blitzer.Freiburg & ÖPNV")],
    "ÖPNV.Saarbrücken": [("saarbrücken", "Blitzer.Saarbrücken & ÖPNV")],
    "ÖPNV.Münster": [("münster", "Blitzer.Münster & ÖPNV")],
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


def targets_for(cand, inventory=None):
    inv = inventory if inventory is not None else _inventory()
    # Stadt nur aus Station/Route, nicht aus Alert-Volltext
    # (sonst z. B. Stuttgarter Stadtteil Muenster -> Muenster-Gruppe)
    txt = " ".join(str(cand.get(f) or "") for f in
                   ("station", "from", "to")).lower()
    if not txt.strip():
        txt = (cand.get("zeile") or "")[:60].lower()
    out = []
    targets = CITY_TARGETS.get(cand.get("region"), [])
    # Ein-Stadt-Regionen sind durch die Quellenregion bereits sicher
    # zugeordnet; Routennamen muessen den Stadtnamen nicht enthalten.
    unique_names = {name for _keyword, name in targets}
    if len(unique_names) == 1:
        name = next(iter(unique_names))
        return [inv[name]] if name in inv else []
    for keyword, name in targets:
        if keyword in txt and name in inv and inv[name] not in out:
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


def route_candidates(cands, post_fn, dry_run=False, now=None):
    """Grosslagen in Stadt-Queue; akut sofort, Rest im :35-Fenster
    (erster Lauf ab Minute 35, max. 1 Post/Stadtgruppe/Stunde)."""
    now = now or datetime.now(BERLIN)
    inv = _inventory()
    state = _load()
    report = {"queued": 0, "posted": {}, "skipped_dedup": 0,
              "targets": {}}
    # Queue fuellen (Dedup 60 Min. je Stadtgruppe+Key)
    for cand in cands:
        if not is_grosslage(cand):
            continue
        for chat_id in targets_for(cand, inv):
            key = f"{chat_id}|{cand.get('key')}"
            seen_at = state["seen"].get(key)
            if seen_at and datetime.fromisoformat(seen_at) > \
                    now - timedelta(minutes=60):
                report["skipped_dedup"] += 1
                continue
            q = state["queue"].setdefault(str(chat_id), [])
            if any(x["key"] == cand.get("key") for x in q):
                continue
            q.append({"key": cand.get("key"), "zeile": cand.get("zeile"),
                      "region": cand.get("region"),
                      "akut": is_akut(cand),
                      "delay_min": int(cand.get("delay_min") or 0),
                      "cancelled": bool(cand.get("cancelled")),
                      "queued_at": now.isoformat()})
            report["queued"] += 1
    # Senden: akut immer, sonst nur :35-:59 und 1/Stunde/Ziel
    for chat_id, q in list(state["queue"].items()):
        if not q:
            continue
        akut = [x for x in q if x["akut"]]
        last = state["last_post"].get(chat_id)
        hour_ok = not last or datetime.fromisoformat(last) <= \
            now - timedelta(minutes=55)
        due = bool(akut) or (35 <= now.minute and hour_ok)
        # alte Queue (>3 Std.) verwerfen
        q = [x for x in q if datetime.fromisoformat(x["queued_at"])
             > now - timedelta(hours=3)]
        state["queue"][chat_id] = q
        if not q or not due:
            continue
        items = sorted(q, key=lambda x: (not x["akut"],
                                         not x["cancelled"],
                                         -x["delay_min"]))[:MAX_LINES]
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

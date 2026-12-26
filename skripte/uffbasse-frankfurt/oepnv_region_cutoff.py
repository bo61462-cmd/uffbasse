#!/usr/bin/env python3
"""Klaus 27.12.2026 00:30 CET: Hat ein Zug eine Region/Stadt verlassen,
werden weitere Meldungen zu dieser Verbindung 30 Minuten nach der
tatsaechlichen Abfahrtszeit dort nicht mehr gepostet. Neue Regionen
entlang der Route (Ziel/naechste Orte) bleiben zustaendig.

Nur mit echter Zeit aus der Quelle: actual_departure_iso, sonst
Planabfahrt (date+planned, keine Ankunft) + Verspaetung. Ohne diese
Daten kein Cutoff (nichts raten). Ausfaelle haben keine tatsaechliche
Abfahrt -> kein Cutoff.
"""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
CUTOFF_MIN = 30


def _parse_iso(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=BERLIN)


def actual_departure(rec):
    """Tatsaechliche Abfahrt an rec['station'] oder None."""
    if rec.get("cancelled"):
        return None
    dt = _parse_iso(rec.get("actual_departure_iso"))
    if dt:
        return dt
    if rec.get("planned_arrival"):
        return None
    date, planned = rec.get("date"), rec.get("planned")
    if not (date and planned and re.match(r"^\d{2}:\d{2}$", str(planned))):
        return None
    try:
        plan = datetime.fromisoformat(f"{date}T{planned}").replace(
            tzinfo=BERLIN)
    except Exception:
        return None
    # Planzeit kurz nach Mitternacht kann zum Vortag gehoeren (date =
    # Betriebstag); nur korrigieren, wenn sonst >12h in der Zukunft.
    return plan + timedelta(minutes=int(rec.get("delay_min") or 0))


def cutoff_passed(rec, now=None):
    dep = actual_departure(rec)
    if dep is None:
        return False
    now = now or datetime.now(BERLIN)
    if now.tzinfo is None:
        now = now.replace(tzinfo=BERLIN)
    return now > dep + timedelta(minutes=CUTOFF_MIN)


def _norm_txt(s):
    s = str(s or "").lower()
    return re.sub(r"frankfurt\s*\(oder\)|frankfurt\s*/\s*oder",
                  "frankfurtoder", s)


def keyword_in(keyword, text):
    return re.search(r"(?<![a-zäöüß])" + re.escape(keyword.lower())
                     + r"(?![a-zäöüß])", _norm_txt(text)) is not None


def target_left(rec, keyword, now=None):
    """True, wenn keyword die Abfahrtsstation ist, der Cutoff vorbei
    ist und das Ziel nicht ebenfalls dort liegt (dann bleibt die
    Region weiter zustaendig, z. B. Wiesbaden -> Frankfurt in
    Rhein-Main bzw. Zielstadt selbst)."""
    if not cutoff_passed(rec, now):
        return False
    if not keyword_in(keyword, rec.get("station")):
        return False
    return not keyword_in(keyword, rec.get("to"))

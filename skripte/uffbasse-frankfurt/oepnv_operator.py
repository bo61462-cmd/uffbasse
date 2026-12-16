#!/usr/bin/env python3
"""Ausführendes Unternehmen vs. Verbund/Besteller (Klaus 16.12.2026 01:15 CET).

Quellen liefern in agency/agencyName teils den Linienbetreiber
(Transitous: z. B. DB Regio AG, S-Bahn Berlin GmbH), teils nur den
Verbund/Besteller (gtfs.de: z. B. Verkehrsverbund Rhein-Sieg, RMV,
traffiQ). Nie ein Unternehmen erfinden: Betreiber nur, wenn die Quelle
ihn nennt oder ein eindeutiges Quellen-Label ihn sicher bezeichnet;
sonst ehrlich nur Verbund/Besteller nennen.
"""
import re

# Eindeutige Quellen-Labels -> ausführendes Unternehmen
OPERATOR_LABELS = {
    "bus (ssb)": "SSB",
    "hochbahn bus": "Hamburger Hochbahn",
    "hochbahn u-bahn": "Hamburger Hochbahn",
    "u-bahn münchen": "Stadtwerke München (MVG)",
    "kölner vb": "Kölner Verkehrs-Betriebe AG",
    "dvb-straßenbahn": "Dresdner Verkehrsbetriebe AG",
    "essener verkehrs ag, straßenbahn": "Essener Verkehrs-AG",
    "rheinbahn stadtbahn": "Rheinbahn AG",
    "rheinbahn strab": "Rheinbahn AG",
}
OPERATOR_PREFIXES = (
    ("rnv ", "Rhein-Neckar-Verkehr GmbH (rnv)"),
)
# Reine Modus-Labels bezeichnen kein Unternehmen
GENERIC = {"straßenbahn", "stadtbahn", "bus", "tram", "u-bahn", "s-bahn"}
VERBUND_PATTERNS = (
    "verkehrsverbund", "tarifverbund", "tarifverb",
    "münchner verkehrs- und tarifverbund", "hamburger verkehrsverbund",
    "großraumverkehr hannover", "traffiq",
)
VERBUND_EXACT = {"rmv", "mittelsachsen", "verkehrsverbund mittelsachsen"}


def classify(agency, line=None, mode=None, text=None):
    """-> (operator, verbund). Genau eines oder keines, nie geraten."""
    a = (agency or "").strip()
    if not a:
        return None, None
    low = a.lower()
    if low in OPERATOR_LABELS:
        return OPERATOR_LABELS[low], None
    for prefix, op in OPERATOR_PREFIXES:
        if low.startswith(prefix):
            return op, None
    if low in GENERIC:
        return None, None
    if low in VERBUND_EXACT or any(p in low for p in VERBUND_PATTERNS):
        return None, a
    if a == "BVG/S-Bahn Berlin":
        # Textquelle Berlin: Linie entscheidet sicher (S = S-Bahn Berlin,
        # U/Tram/Bus = BVG), ohne Linienangabe ehrlich unentschieden.
        t = f"{line or ''} {text or ''}"
        if re.search(r"\bS\s?\d{1,2}\b", t):
            return "S-Bahn Berlin GmbH", None
        if re.search(r"\b(U\s?\d|Tram|Straßenbahn|Bus|M\d|N\d)", t):
            return "Berliner Verkehrsbetriebe (BVG)", None
        return None, None
    if a == "Wiener Linien" and (mode or "").upper() == "BUS":
        # Bus-Subunternehmer stehen nicht in der API -> nicht erfinden,
        # Wiener Linien nur als Agency nennen (kein operator/verbund).
        return None, None
    return a, None


def enrich(rec):
    """operator/verbund/agency_suffix in rec setzen, Suffix zurückgeben."""
    operator, verbund = classify(rec.get("agency"), rec.get("line"),
                                 rec.get("mode"), rec.get("reason"))
    # Bereits angereicherte Felder (quellenübergreifend) nicht verlieren
    operator = rec.get("operator") or operator
    verbund = rec.get("verbund") or verbund
    rec["operator"], rec["verbund"] = operator, verbund
    if operator and verbund and operator != verbund:
        suffix = f"(ausführend: {operator}, Verbund: {verbund})"
    elif operator:
        suffix = f"(ausführend: {operator})"
    elif verbund:
        suffix = f"(Verbund: {verbund})"
    elif rec.get("agency") and (rec["agency"].strip().lower() not in GENERIC):
        suffix = f"({rec['agency']})"
    else:
        suffix = ""
    rec["agency_suffix"] = suffix
    return suffix


def merge_operator(accepted, dup):
    """Betreiber/Verbund einer quellenübergreifenden Dublette in die
    behaltene Meldung übernehmen und Zeilen-Suffix aktualisieren."""
    enrich(accepted)
    enrich(dup)
    changed = False
    for field in ("operator", "verbund"):
        if not accepted.get(field) and dup.get(field):
            accepted[field] = dup[field]
            changed = True
    if not changed:
        return accepted
    old = accepted.get("agency_suffix") or ""
    # enrich() würde operator/verbund behalten, Suffix neu bauen:
    operator, verbund = accepted.get("operator"), accepted.get("verbund")
    if operator and verbund and operator != verbund:
        new = f"(ausführend: {operator}, Verbund: {verbund})"
    elif operator:
        new = f"(ausführend: {operator})"
    elif verbund:
        new = f"(Verbund: {verbund})"
    else:
        new = old
    if old and old in accepted.get("zeile", ""):
        accepted["zeile"] = accepted["zeile"].replace(old, new, 1)
    elif new:
        accepted["zeile"] = accepted.get("zeile", "") + f" {new}"
    accepted["agency_suffix"] = new
    return accepted

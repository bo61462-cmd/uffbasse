#!/usr/bin/env python3
"""Autobahn-Zielspiegel: jede Autobahnmeldung in Kanal UND Gruppe (Kopplung geloest,
kein Auto-Forward), internes Ziel nur ueber State-ID, nie im oeffentlichen Code benannt."""
import json, os, re, sys
KANAL = -1001385426530   # Autobahnblitzer (Kanal)
GRUPPE = -1001313009281  # Autobahnblitzer Gruppe

def ist_autobahn(text):
    return bool(re.search(r"\bA\d{1,3}\b|Autobahn|Brenner|Luegbr", text or "", re.I))

def ziele(text, intern_id=None):
    """Pflichtziele fuer eine Autobahnmeldung; [] wenn kein Autobahnbezug."""
    if not ist_autobahn(text):
        return []
    z = [KANAL, GRUPPE]
    if intern_id:
        z.append(intern_id)
    return z

def fehlende(text, bereits_gepostet_ids, intern_id=None):
    return [z for z in ziele(text, intern_id) if z not in set(bereits_gepostet_ids)]

if __name__ == "__main__":
    text = " ".join(sys.argv[1:])
    intern = int(os.environ["UFFBASSE_INTERN_AUTOBAHN_ID"]) if os.environ.get("UFFBASSE_INTERN_AUTOBAHN_ID") else None
    print(json.dumps({"autobahn": ist_autobahn(text), "ziele": ziele(text, intern)}))

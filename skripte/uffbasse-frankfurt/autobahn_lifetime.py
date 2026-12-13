#!/usr/bin/env python3
"""Lifetime-Pruefung aktiver Autobahn-Warnungen (Betreiber, 12.12.2026 16:11 CET).

Liest state.autobahn_warnungen_aktiv[] (vom Monitor beim Start-Post angelegt)
und prueft jede Warnung UNGEFILTERT gegen die Autobahn-API: nur die
betroffene Strasse + Service wird abgerufen, kein Alters-/Kategorie-Filter –
sonst wuerde eine Warnung, die nur aus dem 3-Stunden-Fenster faellt, faelschlich
als beendet gelten.

Ausgabe JSON:
  still_active[]  Warnung ist noch in der API (mit aktuellem end/delay/category)
  missing[]       Warnung fehlt bei erfolgreichem Abruf -> Kandidat fuer
                  Entwarnung (Monitor verlangt 2 erfolgreiche Fehl-Pruefungen
                  in Folge, ausser das API-Enddatum ist bereits vorbei)
  unknown[]       Abruf fehlgeschlagen -> KEINE Entwarnung, aktiv lassen
Der Helper aendert den State nicht; Posten/State-Update macht der Monitor.

Aufruf: python3 autobahn_lifetime.py [--state PFAD]
"""
import argparse, json, os, sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from autobahn_api import fetch, to_report, categorize  # noqa: E402

DEFAULT_STATE = os.path.expanduser(
    "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/"
    "hidden_files/uffbasse/state.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=DEFAULT_STATE)
    args = ap.parse_args()

    try:
        with open(args.state, encoding="utf-8") as f:
            state = json.load(f)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"state lesen: {e}"},
                         ensure_ascii=False))
        return 1

    active = state.get("autobahn_warnungen_aktiv") or []
    # Nur Eintraege mit id+road+service sind pruefbar
    checkable = [a for a in active
                 if isinstance(a, dict) and a.get("id")
                 and a.get("road") and a.get("service")]
    uncheckable = [a.get("id") for a in active if a not in checkable]

    # Je (road, service) einmal abrufen
    cache, errors = {}, {}
    for road, service in sorted({(a["road"], a["service"]) for a in checkable}):
        try:
            items = fetch(road, service)
            reps = {}
            for it in items:
                rep = to_report(road, service, it)
                reps[rep["id"]] = rep
            cache[(road, service)] = reps
        except Exception as e:  # Netz/API-Fehler: unbekannt, nicht beendet
            errors[f"{road}/{service}"] = str(e)

    now = datetime.now(timezone.utc).isoformat()
    still, missing, unknown = [], [], []
    for a in checkable:
        key = (a["road"], a["service"])
        base = {"id": a["id"], "road": a["road"], "service": a["service"],
                "category": a.get("category"), "ort": a.get("ort"),
                "start": a.get("start"), "end": a.get("end"),
                "first_posted_at": a.get("first_posted_at"),
                "first_missing_at": a.get("first_missing_at"),
                "targets": a.get("targets") or []}
        if key in errors:
            unknown.append({**base, "error": errors[key]})
        elif a["id"] in cache[key]:
            rep = cache[key][a["id"]]
            text = " ".join([rep["title"] or "", rep["subtitle"] or ""] +
                            [d for d in rep["description"]
                             if isinstance(d, str)])
            still.append({**base, "end": rep["end"],
                          "delay_minutes": rep["delay_minutes"],
                          "is_blocked": rep["is_blocked"],
                          "category_now": categorize(text) or a.get("category"),
                          "title": rep["title"], "subtitle": rep["subtitle"]})
        else:
            missing.append(base)

    print(json.dumps({
        "ok": not errors, "checked_at": now,
        "active_count": len(active), "checkable_count": len(checkable),
        "uncheckable_ids": uncheckable,
        "still_active": still, "missing": missing, "unknown": unknown,
        "errors": errors,
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

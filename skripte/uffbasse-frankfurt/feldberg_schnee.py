#!/usr/bin/env python3
"""Schneefall-Wächter Großer Feldberg (Taunus, 881 m), kein Key.

Betreiber 12.12.2026 11:02 CET: „Kannst du ein zusätzliches Gadget für
Rhein-Main einrichten? Wenn Schneefall einsetzt auf dem Großen Feldberg?"
Korrektur 11:02 CET: „Nicht an mich, nur in die Uffbasse Rhein Main" –
Meldung nur als Uffbasse-Post, keine Nachricht an Betreiber, kein
Straßen-Check-Hinweis. Ablauf/Dedup stehen in den Monitor-Anweisungen
(Schritt 3n-ter), dieser Helper liefert nur den Zustand.

Quelle: Bright Sky (DWD Open Data, api.brightsky.dev) für
50.232, 8.458 – nächste Station Kleiner Feldberg/Taunus (02601,
822 m), Vorhersagepunkt Großer Feldberg (880 m).
- /current_weather: aktuelle Meldung (condition, Temperatur,
  Niederschlag letzte 10 Min., Sichtweite)
- /weather: stündlich letzte 12 Std. (Beobachtung) + nächste 12 Std.
  (Vorhersage) für Beginn/Ende des Schneefalls
- /alerts: amtliche DWD-Warnungen am Punkt

Schneefall aktiv = condition "snow" ODER Niederschlag > 0 bei
Temperatur <= 1 °C (Schnee/Schneeregen an der Station).
Beginn = erste Stunde der zusammenhängenden Schnee-/Schneeregen-
Stunden bis jetzt. Voraussichtliches Ende = Ende der
zusammenhängenden Schnee-Stunden in der Vorhersage.

Nutzung: python3 feldberg_schnee.py [--text]
Ausgabe: JSON {ok, checked_at, ort, station, aktuell{...},
schneefall{aktiv, basis, beginn, voraussichtliches_ende},
vorhersage{...}, warnungen[]}
"""
import argparse, json, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

LAT, LON = 50.232, 8.458
ORT = "Großer Feldberg (Taunus)"
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
BERLIN = ZoneInfo("Europe/Berlin")
SNOW_CONDITIONS = ("snow", "sleet")


def get(path, params):
    url = "https://api.brightsky.dev" + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def parse_ts(ts):
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def iso_berlin(dt):
    return dt.astimezone(BERLIN).isoformat() if dt else None


def is_snow_hour(w):
    """Stundenwert: Schnee/Schneeregen oder Niederschlag bei <= 1 °C."""
    cond = (w.get("condition") or "").lower()
    temp = w.get("temperature")
    precip = w.get("precipitation") or 0
    if cond == "snow":
        return True
    if cond == "sleet" and precip > 0:
        return True
    return precip > 0 and temp is not None and temp <= 1.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", action="store_true", help="Kurztext statt JSON")
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    out = {"ok": True, "checked_at": iso_berlin(now), "ort": ORT,
           "lat": LAT, "lon": LON}

    # Aktuelle Meldung
    cur = {}
    try:
        data = get("/current_weather", {"lat": LAT, "lon": LON})
        cur = data.get("weather") or {}
        sources = data.get("sources") or []
        if sources:
            s = sources[0]
            out["station"] = {
                "name": s.get("station_name"), "dwd_station_id": s.get("dwd_station_id"),
                "height_m": s.get("height"), "distance_m": s.get("distance"),
            }
    except Exception as e:
        out["current_error"] = str(e)
    temp = cur.get("temperature")
    cond = (cur.get("condition") or "").lower() or None
    precip10 = cur.get("precipitation_10")
    out["aktuell"] = {
        "timestamp": iso_berlin(parse_ts(cur.get("timestamp"))),
        "temperatur_c": temp, "condition": cond, "icon": cur.get("icon"),
        "niederschlag_10min_mm": precip10,
        "sichtweite_m": cur.get("visibility"),
        "luftfeuchte_prozent": cur.get("relative_humidity"),
        "wolken_prozent": cur.get("cloud_cover"),
        "wind_kmh": cur.get("wind_speed"),
    }

    # Stundenverlauf + Vorhersage
    hours = []
    try:
        data = get("/weather", {
            "lat": LAT, "lon": LON,
            "date": (now - timedelta(hours=12)).isoformat(),
            "last_date": (now + timedelta(hours=12)).isoformat(),
        })
        for w in data.get("weather") or []:
            ts = parse_ts(w.get("timestamp"))
            if ts is None:
                continue
            hours.append({
                "timestamp": iso_berlin(ts), "_dt": ts,
                "temperatur_c": w.get("temperature"),
                "condition": (w.get("condition") or "").lower() or None,
                "niederschlag_mm": w.get("precipitation"),
                "niederschlag_wahrscheinlichkeit": w.get("precipitation_probability"),
                "sichtweite_m": w.get("visibility"),
                "schnee": is_snow_hour(w),
                "vorhersage": ts > now,
            })
        hours.sort(key=lambda h: h["_dt"])
    except Exception as e:
        out["weather_error"] = str(e)

    # Aktiv? Aktuelle Meldung zuerst, sonst letzte beobachtete Stunde.
    basis = None
    aktiv = False
    if cond == "snow":
        aktiv, basis = True, "condition snow (aktuelle Stationsmeldung)"
    elif precip10 and precip10 > 0 and temp is not None and temp <= 1.0:
        aktiv, basis = True, "Niederschlag bei <= 1 °C (aktuelle Stationsmeldung)"
    past = [h for h in hours if not h["vorhersage"]]
    if not aktiv and past and past[-1]["schnee"]:
        # Stationsmeldung kann hinterherhinken; letzte Stunde zählt,
        # wenn sie höchstens 2 Std. alt ist.
        if now - past[-1]["_dt"] <= timedelta(hours=2):
            aktiv = True
            basis = "letzte beobachtete Stunde Schnee/Schneeregen"

    # Beginn: zusammenhängende Schnee-Stunden rückwärts ab letzter
    # beobachteter Stunde (eine Lückenstunde ohne Niederschlag bei
    # weiter snow-condition zählt nicht als Unterbrechung, weil
    # is_snow_hour condition snow immer als Schnee wertet).
    beginn = None
    if aktiv and past:
        run = []
        for h in reversed(past):
            if h["schnee"]:
                run.append(h)
            else:
                break
        if run:
            beginn = run[-1]["timestamp"]

    # Vorhersage nächste 6 Stunden + voraussichtliches Ende
    future = [h for h in hours if h["vorhersage"]]
    next6 = future[:6]
    ende = None
    if aktiv:
        last_snow = None
        for h in future:
            if h["schnee"]:
                last_snow = h
            elif last_snow is not None:
                break
            else:
                # erste Vorhersagestunde ohne Schnee: Ende ~ jetzt
                break
        if last_snow is not None:
            ende = iso_berlin(last_snow["_dt"] + timedelta(hours=1))
        elif future:
            ende = future[0]["timestamp"]
    out["schneefall"] = {
        "aktiv": aktiv, "basis": basis, "beginn": beginn,
        "voraussichtliches_ende": ende,
    }
    out["vorhersage"] = {
        "naechste_6h": [{k: v for k, v in h.items() if k != "_dt"}
                        for h in next6],
        "schnee_stunden_6h": sum(1 for h in next6 if h["schnee"]),
        "niederschlag_summe_6h_mm": round(
            sum(h["niederschlag_mm"] or 0 for h in next6), 1),
    }

    # Amtliche DWD-Warnungen am Punkt
    warnungen = []
    try:
        data = get("/alerts", {"lat": LAT, "lon": LON})
        for a in data.get("alerts") or []:
            warnungen.append({
                "event": a.get("event_de"), "headline": a.get("headline_de"),
                "severity": a.get("severity"),
                "onset": iso_berlin(parse_ts(a.get("onset"))),
                "expires": iso_berlin(parse_ts(a.get("expires"))),
            })
    except Exception as e:
        out["alerts_error"] = str(e)
    out["warnungen"] = warnungen

    if args.text:
        a = out["aktuell"]
        s = out["schneefall"]
        print(f"{ORT}: {'Schneefall aktiv' if s['aktiv'] else 'kein Schneefall'}"
              f" – {a['temperatur_c']} °C, {a['condition']},"
              f" Niederschlag 10 Min. {a['niederschlag_10min_mm']} mm,"
              f" Sicht {a['sichtweite_m']} m"
              + (f", Beginn {s['beginn']}" if s["beginn"] else "")
              + (f", Ende ca. {s['voraussichtliches_ende']}"
                 if s["voraussichtliches_ende"] else ""))
    else:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

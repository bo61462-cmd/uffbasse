#!/usr/bin/env python3
"""Bright Sky (DWD Open Data): aktuelles Wetter + amtliche Warnungen, kein Key.

Nutzung: python3 wetter_brightsky.py [--lat 50.09856 --lon 8.92718 --name Klein-Auheim]
Ohne Argumente: Klein-Auheim (Basis) und Frankfurt Flughafen.
Ausgabe: JSON {ok, places[]: name, current{...}, alerts[]}
Relevante Warnungen (Schnee/Eis/Sturm/Starkregen/Glatteis) in alerts mit
relevant=true markiert.
"""
import argparse, json, urllib.request, urllib.parse

PLACES = [
    ("Klein-Auheim", 50.09856, 8.92718),
    ("Frankfurt Flughafen", 50.0379, 8.5622),
]
UA = {"User-Agent": "Uffbasse-Monitor/1.0 (Blitzer Rhein-Main)"}
RELEVANT = ("schnee", "eis", "glatt", "sturm", "orkan", "starkregen", "gewitter",
            "nebel", "frost", "hagel", "regen")

def get(path, params):
    url = "https://api.brightsky.dev" + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def place(name, lat, lon):
    out = {"name": name, "lat": lat, "lon": lon}
    try:
        cur = get("/current_weather", {"lat": lat, "lon": lon})
        w = cur.get("weather") or {}
        out["current"] = {k: w.get(k) for k in
                          ("timestamp", "temperature", "condition", "icon",
                           "wind_speed", "wind_gust_speed", "precipitation_10",
                           "visibility", "cloud_cover", "relative_humidity")}
        out["sources"] = cur.get("sources")
    except Exception as e:
        out["current_error"] = str(e)
    try:
        al = get("/alerts", {"lat": lat, "lon": lon})
        alerts = []
        for a in al.get("alerts") or []:
            text = f"{a.get('event_de','')} {a.get('headline_de','')}".lower()
            alerts.append({
                "event": a.get("event_de"), "headline": a.get("headline_de"),
                "description": a.get("description_de"),
                "severity": a.get("severity"), "urgency": a.get("urgency"),
                "onset": a.get("onset"), "expires": a.get("expires"),
                "relevant": any(k in text for k in RELEVANT),
            })
        out["alerts"] = alerts
    except Exception as e:
        out["alerts_error"] = str(e)
        out["alerts"] = []
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--name", default="Ort")
    args = ap.parse_args()
    places = [(args.name, args.lat, args.lon)] if args.lat is not None else PLACES
    result = [place(n, la, lo) for n, la, lo in places]
    print(json.dumps({"ok": True, "places": result}, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

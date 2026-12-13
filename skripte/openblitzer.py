#!/usr/bin/env python3
"""openblitzer (codextde/openblitzer, MIT; fixed data © OpenStreetMap contributors, ODbL).

Daily source for fixed cameras. Shadow mode first: compares the fixed dataset
and community `fixed_camera` reports against the known stock, posts nothing.
Live mode (after clean shadow runs): only re-reported fixed cameras
(confirmedAt newer than last seen) become candidates; 120-minute repost rule,
60-minute same-place dedup, no auto-repeat without a new report.
Attribution "© OpenStreetMap contributors" must be shown wherever data is shown.
No code copied from upstream; only the public API (docs/API.md) is used.
"""
import argparse, json, math, os, sys, urllib.request
from datetime import datetime, timezone

API = "https://api.openblitzer.codext.de"
UA = {"User-Agent": "Uffbasse/1.0 (+https://bo61462-cmd.github.io/uffbasse/)"}
BASE = os.path.expanduser("~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse")
STATE = os.path.join(BASE, "openblitzer-state.json")
MAIN_STATE = os.path.join(BASE, "state.json")
FIXED_CACHE = os.path.join(BASE, "openblitzer-fixed.json")
# Report centres (radius 150 km max per API), covering DE + near abroad groups.
CENTERS = [(50.11,8.68),(52.52,13.40),(53.55,9.99),(48.14,11.58),(50.94,6.96),
 (48.78,9.18),(51.34,12.37),(52.37,9.73),(49.45,11.08),(47.99,7.84),
 (51.31,9.49),(49.24,6.99),(51.05,13.74),(54.09,12.14),(54.32,10.14),
 (50.98,11.03),(52.12,11.63),(53.08,8.80),(51.51,7.47),(49.49,8.47),
 (50.85,4.35),(52.37,4.90),(48.21,16.37),(47.38,8.54),(52.23,21.01),
 (50.08,14.44),(48.86,2.35),(55.68,12.57)]
SHADOW_CLEAN_RUNS_TO_LIVE = 3

def get(path):
    req = urllib.request.Request(API + path, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def haversine_m(a, b, c, d):
    R = 6371000; p = math.radians
    h = math.sin(p(c-a)/2)**2 + math.cos(p(a))*math.cos(p(c))*math.sin(p(d-b)/2)**2
    return 2 * R * math.asin(math.sqrt(h))

def load(p, default):
    try: return json.load(open(p))
    except Exception: return default

def save(p, obj):
    tmp = p + ".tmp"; json.dump(obj, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, p)

def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

def decide(report, matched_id, st, now):
    """Return (eligible, reason). Pure function, covered by --selftest."""
    rid = report["id"]; confirmed = parse_ts(report["confirmedAt"])
    seen = st.get("reports", {}).get(rid, {})
    if seen.get("confirmed_at") and confirmed <= parse_ts(seen["confirmed_at"]):
        return False, "keine_neue_meldung"          # no auto-repeat
    if not matched_id:
        return False, "unklare_zuordnung"            # not in fixed stock: skip, report gap
    last_post = st.get("last_post_at", {}).get(matched_id)
    if last_post and (now - parse_ts(last_post)).total_seconds() < 120*60:
        return False, "120min_regel"
    for place, ts in st.get("last_place_post_at", {}).items():
        lat, lon = (float(x) for x in place.split(","))
        if haversine_m(report["lat"], report["lon"], lat, lon) < 300 \
           and (now - parse_ts(ts)).total_seconds() < 60*60:
            return False, "60min_dedup"
    return True, "erneut_gemeldet"

def run(mode_override=None):
    now = datetime.now(timezone.utc)
    st = load(STATE, {"mode": "shadow", "clean_shadow_runs": 0, "reports": {},
                      "last_post_at": {}, "last_place_post_at": {},
                      "suppressed": [], "shadow_runs": [], "dataset_version": None})
    mode = mode_override or st["mode"]
    health = get("/v1/health"); meta = get("/v1/fixed/meta")
    fixed = load(FIXED_CACHE, None)
    if not fixed or fixed.get("version") != meta["version"]:
        fixed = get("/v1/fixed"); save(FIXED_CACHE, fixed)
    cams = fixed["cameras"]
    prev_ids = set(st.get("fixed_ids", [])); ids = {c[0] for c in cams}
    kinds = {}
    for c in cams: kinds[c[3]] = kinds.get(c[3], 0) + 1
    de = [c for c in cams if 47.2 <= c[1] <= 55.1 and 5.8 <= c[2] <= 15.1]
    # community reports, fixed_camera only (distinguishable by type)
    reports, seen_rid = [], set()
    for lat, lon in CENTERS:
        for r in get(f"/v1/reports?lat={lat}&lon={lon}&radius=150")["reports"]:
            if r["type"] == "fixed_camera" and r["id"] not in seen_rid:
                seen_rid.add(r["id"]); reports.append(r)
    # grid index for 200 m matching against fixed stock
    grid = {}
    for c in cams: grid.setdefault((round(c[1],2), round(c[2],2)), []).append(c)
    def match(r):
        best = None
        for dla in (-0.01,0,0.01):
            for dlo in (-0.01,0,0.01):
                for c in grid.get((round(r["lat"]+dla,2), round(r["lon"]+dlo,2)), []):
                    d = haversine_m(r["lat"], r["lon"], c[1], c[2])
                    if d <= 200 and (best is None or d < best[1]): best = (c, d)
        return best
    main = load(MAIN_STATE, {})
    bestand_ids = len(main.get("seen_blitzer_de", []))
    candidates, suppressed, unclear = [], [], []
    for r in reports:
        m = match(r); mid = m[0][0] if m else None
        ok, reason = decide(r, mid, st, now)
        entry = {"report_id": r["id"], "lat": r["lat"], "lon": r["lon"],
                 "maxspeed": r.get("maxspeed"), "heading": r.get("heading"),
                 "confirmed_at": r["confirmedAt"], "up": r.get("up"),
                 "matched_fixed_id": mid,
                 "matched_kind": m[0][3] if m else None,
                 "matched_maxspeed": m[0][4] if m else None,
                 "distance_m": round(m[1]) if m else None, "reason": reason}
        if ok and mode == "live": candidates.append(entry)
        elif ok: suppressed.append({**entry, "reason": "schattenmodus"})
        else:
            suppressed.append(entry)
            if reason == "unklare_zuordnung": unclear.append(entry)
        st["reports"][r["id"]] = {"confirmed_at": r["confirmedAt"],
                                  "matched_fixed_id": mid, "last_seen": now.isoformat()}
    result = {"at": now.isoformat(), "mode": mode, "health": health,
              "dataset_version": meta["version"], "dataset_generated_at": meta["generatedAt"],
              "fixed_total": len(cams), "fixed_de_bbox": len(de), "kinds": kinds,
              "fixed_new_vs_prev": len(ids - prev_ids) if prev_ids else None,
              "fixed_removed_vs_prev": len(prev_ids - ids) if prev_ids else None,
              "bestand_blitzer_de_ids": bestand_ids,
              "community_fixed_reports": len(reports),
              "matched_to_stock": sum(1 for r in reports if match(r)),
              "candidates": candidates, "suppressed": suppressed, "unclear": unclear,
              "attribution": "© OpenStreetMap contributors (ODbL)"}
    clean = bool(health.get("ok")) and meta["count"] == len(cams)
    if mode == "shadow":
        st["clean_shadow_runs"] = st.get("clean_shadow_runs", 0) + (1 if clean else 0)
        if not clean: st["clean_shadow_runs"] = 0
        st["shadow_runs"] = (st.get("shadow_runs", []) + [
            {k: result[k] for k in ("at","dataset_version","fixed_total","fixed_de_bbox",
             "community_fixed_reports","matched_to_stock","bestand_blitzer_de_ids")}])[-30:]
        if st["clean_shadow_runs"] >= SHADOW_CLEAN_RUNS_TO_LIVE:
            st["mode"] = "live"; result["transition"] = "live ab naechstem Lauf"
    st["fixed_ids"] = sorted(ids); st["dataset_version"] = meta["version"]
    st["last_check_at"] = now.isoformat()
    st["suppressed"] = (st.get("suppressed", []) + suppressed)[-200:]
    save(STATE, st)
    return result

def selftest():
    now = datetime(2026,12,13,15,0,tzinfo=timezone.utc)
    base = {"id":"1","lat":50.11,"lon":8.68,"confirmedAt":"2026-12-13T14:50:00Z"}
    st = {"reports":{}, "last_post_at":{}, "last_place_post_at":{}}
    cases = [
        ("erneut gemeldet, Bestand, frei", base, "n1", st, True),
        ("keine neue Meldung", base, "n1",
         {**st,"reports":{"1":{"confirmed_at":"2026-12-13T14:50:00Z"}}}, False),
        ("unklar, nicht im Bestand", base, None, st, False),
        ("120-Min-Regel", base, "n1",
         {**st,"last_post_at":{"n1":"2026-12-13T13:30:00+00:00"}}, False),
        ("60-Min-Dedup gleicher Ort", base, "n1",
         {**st,"last_place_post_at":{"50.1105,8.6805":"2026-12-13T14:30:00+00:00"}}, False),
        ("nach 121 Min wieder frei", base, "n1",
         {**st,"last_post_at":{"n1":"2026-12-13T12:59:00+00:00"},
          "last_place_post_at":{"50.1105,8.6805":"2026-12-13T13:59:00+00:00"}}, True),
    ]
    out = []
    for name, r, mid, s, want in cases:
        ok, reason = decide(r, mid, s, now)
        out.append({"case": name, "eligible": ok, "reason": reason, "pass": ok == want})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if all(c["pass"] for c in out) else 1

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--mode", choices=["shadow","live"])
    a = ap.parse_args()
    if a.selftest: sys.exit(selftest())
    print(json.dumps(run(a.mode), ensure_ascii=False, indent=1))

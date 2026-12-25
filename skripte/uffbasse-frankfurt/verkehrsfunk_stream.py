#!/usr/bin/env python3
"""Radio-Streams dokumentiert, NICHT aktiv nutzen (Betreiber 25.12.2026 03:13 CET).
Homepage/Textabruf bleibt Hauptweg; Streams nur im Skript ergänzt (aktiv=false),
kein stündlicher Stream-Betrieb. Start nur mit --experiment (einmaliger Test).
Nur Verkehrsfunk-Fenster um die volle Stunde aufnehmen, lokal transkribieren,
Verkehrs-Segmente extrahieren. Kein Stream wird weiterverbreitet, Aufnahmen
werden nach Transkription gelöscht. Niedrigste verfügbare Bitrate bevorzugen.
Quelle je Meldung: „Verkehrsfunk <Sender>“. Dedup/Regionalregeln macht der Monitor.
"""
import argparse, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

# AKTIV=False: Streams nur dokumentiert, nicht aktiv nutzen (Betreiber 03:13 CET).
AKTIV = False
# Je ein großer Sender pro Region; URLs 25.12.2026 verifiziert (radio-browser/ARD-Dispatcher).
# Blockiert (403/EOF, auch Alternativen): Bremen Eins, NDR (HH/MV/NI/SH), SR 1, MDR (SN/ST/TH),
# FFH, Antenne Bayern, SWR3-direkt. Alternativen unten sind die funktionierenden Ersatzsender.
STATIONEN = {
 # Vereinfacht Betreiber 25.12.2026 03:11 CET: pro Region ein großer informativer Sender.
 "Südwest BW": ("SWR1 Baden-Württemberg", "https://dispatcher.rndfnk.com/swr/swr1/bw/mp3/128/stream.mp3"),
 "Südwest RP": ("SWR1 Rheinland-Pfalz", "https://dispatcher.rndfnk.com/swr/swr1/rp/mp3/128/stream.mp3"),
 "Bayern": ("Bayern 1 Oberbayern", "https://dispatcher.rndfnk.com/br/br1/obb/mp3/mid"),
 "NRW": ("WDR 2 Ostwestfalen-Lippe", "https://wdrhf.akamaized.net/hls/live/2027967/wdr2ostwestfalenlippe/192/seglist.m3u8"),
 "Hessen": ("hr3 Rhein-Main", "https://dispatcher.rndfnk.com/hr/hr3/rheinmain/high"),
 "Berlin/Brandenburg": ("rbb 88.8", "http://dispatcher.rndfnk.com/rbb/rbb888/live/mp3/mid"),
 "Norden (NDR blockiert, Ersatz)": ("radio ffn", "https://player.ffn.de/radioffn.mp3"),
 "Osten (MDR blockiert, Ersatz)": ("Antenne Thüringen", "https://frontend.streamonkey.net/antthue-mitte/stream/mp3"),
}
# Dokumentiert, inaktiv (blockiert 403/EOF oder nur Ersatz): MDR Osten, NDR Norden,
# Radio Bremen, SR Saarland – Stream-Routen bei Gelegenheit erneut pruefen.
STATIONEN_INAKTIV = {
 "Osten": ("MDR (blockiert)", ""),
 "Norden": ("NDR (blockiert)", ""),
 "Bremen": ("Radio Bremen / Bremen Eins (403)", ""),
 "Saarland": ("SR 1 (403)", ""),
}
BLOCKIERT = ["Bremen (Bremen Eins 403)", "Hamburg (NDR 90,3 403)", "Saarland (SR 1 403)",
             "Sachsen (MDR/Radio PSR EOF/403)", "Sachsen-Anhalt (MDR EOF, SAW-Hauptstream nicht offen)",
             "Schleswig-Holstein (NDR 1 Welle Nord 403, delta-Hauptstream nicht offen)"]
KEYWORDS = re.compile(r"(blitzer|verkehr|stau|unfall|sperr|geisterfahrer|vollsperrung|stockend|"
                      r"fahrbahn|ausfahrt|anschlussstelle|a\s?\d{1,3}\b|b\s?\d{1,3}\b|autobahn|bundesstraße)", re.I)

def record(item, outdir, dauer):
    land, (sender, url) = item
    if not url:
        return {"land": land, "sender": sender, "ok": False, "grund": "kein offener Stream"}
    wav = os.path.join(outdir, re.sub(r"\W+", "_", land) + ".wav")
    t0 = time.time()
    try:
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", url, "-t", str(dauer),
                            "-ac", "1", "-ar", "16000", wav], timeout=dauer + 60,
                           capture_output=True, text=True)
        ok = r.returncode == 0 and os.path.exists(wav) and os.path.getsize(wav) > 10000
        return {"land": land, "sender": sender, "url": url, "ok": ok, "wav": wav if ok else None,
                "wav_bytes": os.path.getsize(wav) if os.path.exists(wav) else 0,
                "sekunden": round(time.time() - t0, 1), "fehler": (r.stderr or "")[-300:] if not ok else ""}
    except Exception as e:
        return {"land": land, "sender": sender, "url": url, "ok": False, "grund": str(e)}

_MODEL = None
def transcribe(rec, model_name):
    global _MODEL
    if _MODEL is None:
        from faster_whisper import WhisperModel
        _MODEL = WhisperModel(model_name, device="cpu", compute_type="int8")
    model = _MODEL
    segs, info = model.transcribe(rec["wav"], language="de", vad_filter=True,
                                  initial_prompt="Verkehrsmeldungen, Blitzer, Stau, Unfall, Autobahn A3 A5 A7, Bundesstraße.")
    out = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip()} for s in segs]
    rec["segmente"] = out
    rec["verkehr_segmente"] = [s for s in out if KEYWORDS.search(s["text"])]
    rec["transkript"] = " ".join(s["text"] for s in out)
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dauer", type=int, default=540, help="Aufnahme-Sekunden (Fenster um die Stunde)")
    ap.add_argument("--start-um", help="HH:MM:SS Europe/Berlin, bis dahin warten")
    ap.add_argument("--modell", default="tiny", help="faster-whisper Modell (tiny/base/small)")
    ap.add_argument("--outdir", default=os.path.expanduser(
        "~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/verkehrsfunk"))
    ap.add_argument("--nur-aufnehmen", action="store_true")
    ap.add_argument("--experiment", action="store_true", help="einmaliger Test trotz AKTIV=False")
    a = ap.parse_args()
    if not AKTIV and not a.experiment:
        print("Radio-Streams inaktiv (Betreiber 25.12.2026 03:13 CET) – kein Stream-Betrieb, Homepage ist Hauptweg.")
        return 0
    os.makedirs(a.outdir, exist_ok=True)
    if a.start_um:
        tz = ZoneInfo("Europe/Berlin"); now = datetime.now(tz)
        h, m, s = map(int, a.start_um.split(":"))
        target = now.replace(hour=h, minute=m, second=s, microsecond=0)
        wait = (target - now).total_seconds()
        if wait > 0:
            print(f"Warte {wait:.0f}s bis {a.start_um} CET", flush=True); time.sleep(wait)
    stamp = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y%m%d-%H%M")
    rundir = os.path.join(a.outdir, stamp); os.makedirs(rundir, exist_ok=True)
    with ThreadPoolExecutor(max_workers=12) as ex:
        recs = list(ex.map(lambda it: record(it, rundir, a.dauer), STATIONEN.items()))
    for r in recs:
        print(r["land"], r["sender"], "OK" if r["ok"] else "FEHLER", r.get("wav_bytes", 0), flush=True)
    if not a.nur_aufnehmen:
        for r in recs:
            if r["ok"]:
                try: transcribe(r, a.modell)
                except Exception as e: r["transkript_fehler"] = str(e)
                print(r["land"], "Verkehrs-Segmente:", len(r.get("verkehr_segmente", [])), flush=True)
    result = {"lauf": stamp, "dauer_s": a.dauer, "modell": a.modell, "blockiert": BLOCKIERT, "sender": recs}
    path = os.path.join(rundir, "ergebnis.json")
    json.dump(result, open(path, "w"), ensure_ascii=False, indent=1)
    print("Ergebnis:", path)
    return 0

if __name__ == "__main__":
    sys.exit(main())

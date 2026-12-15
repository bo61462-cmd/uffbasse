#!/usr/bin/env python3
"""Harte Vorab-Pruefung vor Benennung/Umwidmung eines Platzhalters.

Klaus, 15.12.2026 23:22 CET: „Das bitte zukünftig immer erst überprüfen.“
Vor jeder Benennung/Umwidmung muss der Kandidat gegen den vollstaendigen
Bestand aller eigenen Telegram-Gruppen/Kanaele/Ticker plus State und
Gesamtpaket geprueft werden, inkl. normalisierter Schreibvarianten und
Kombi-Gruppen, die den Ort bereits abdecken. Nur nachweislich fehlende
Orte/Themen duerfen vergeben werden.

Aufruf:
  platzhalter_gate.py "Blitzer.Neuss" [--exclude-chat-id -100...] [--claim-chat-id -100...]

Exit 0 = Kandidat nachweislich fehlend, Vergabe erlaubt.
Exit 2 = ABBRUCH: Kandidat existiert bereits / ist durch Kombi abgedeckt.
Exit 3 = ABBRUCH: Bestand nicht lesbar (nie ungeprueft benennen).
Mit --claim-chat-id wird die Vergabe unter Dateisperre in state.json
(platzhalter_gate_claims) beansprucht, damit Parallellaeufe denselben
Kandidaten nicht doppelt vergeben.
"""
import argparse, fcntl, json, os, re, sys, unicodedata
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
STATE = HOME + "/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/state.json"
GESAMTPAKET = HOME + "/workspace/instagram/uffbasse-frankfurt/gesamtpaket-alle-gruppen-2026-12-12.txt"
PREFIXE = ("blitzer.", "uffbasse.", "oepnv.", "öpnv.")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s).lower()).replace("ß", "ss")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def ort_aus_titel(titel):
    t = norm(titel)
    for p in PREFIXE:
        pn = norm(p)
        if t.startswith(pn + " "):
            return t[len(pn) + 1:].strip()
    return t


def state_titel(state, exclude_ids):
    """Alle Chat-Titel/Namen mit Chat-ID aus dem State (rekursiv)."""
    treffer = []

    def walk(o):
        if isinstance(o, dict):
            cid = o.get("chat_id", o.get("id"))
            titel = o.get("title") or o.get("name") or o.get("titel")
            if isinstance(cid, int) and titel and cid not in exclude_ids:
                treffer.append((str(titel), cid))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(state)
    # Claims anderer Laeufe zaehlen als Bestand.
    for claim in state.get("platzhalter_gate_claims", []):
        if isinstance(claim, dict) and claim.get("chat_id") not in exclude_ids:
            treffer.append((str(claim.get("name", "")), claim.get("chat_id")))
    return treffer


def gesamtpaket_labels(text):
    labels = []
    for zeile in text.splitlines():
        if "t.me/" in zeile or "bit.ly/" in zeile or "kutt.it/" in zeile:
            label = re.split(r"https?://|bit\.ly/|kutt\.it/", zeile)[0].strip(" :")
            if label:
                labels.append(label)
    return labels


def pruefe(kandidat, exclude_ids):
    ort = ort_aus_titel(kandidat)
    if not ort:
        return 3, "Kandidat ohne erkennbaren Ort/Thema"
    try:
        state = json.load(open(STATE, encoding="utf-8"))
        gp = open(GESAMTPAKET, encoding="utf-8").read()
    except Exception as e:  # Bestand unlesbar = Abbruch, nie raten
        return 3, f"Bestand nicht lesbar: {e}"
    konflikte = []
    for titel, cid in state_titel(state, exclude_ids):
        t_ort = ort_aus_titel(titel)
        if ort == t_ort or ort in t_ort.split(" ") or (
            " " in ort and ort in t_ort
        ):
            konflikte.append(f"State-Titel '{titel}'")
    for label in gesamtpaket_labels(gp):
        l_ort = ort_aus_titel(label)
        # Kombi-Abdeckung: Ort steht in Label/Klammer/Slash-Liste.
        if ort == l_ort or re.search(r"(^|[\s/(\-])" + re.escape(ort) + r"($|[\s/)\-])", l_ort):
            konflikte.append(f"Gesamtpaket-Label '{label}'")
    if konflikte:
        return 2, "ABBRUCH, Kandidat bereits vorhanden/abgedeckt: " + "; ".join(sorted(set(konflikte))[:6])
    return 0, f"OK: '{kandidat}' (Ort '{ort}') fehlt im Bestand (State-Titel + Gesamtpaket geprueft)"


def claim(kandidat, chat_id):
    with open(STATE, "r+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        state = json.load(f)
        claims = state.setdefault("platzhalter_gate_claims", [])
        ort = ort_aus_titel(kandidat)
        for c in claims:
            if isinstance(c, dict) and ort_aus_titel(c.get("name", "")) == ort and c.get("chat_id") != chat_id:
                return 2, f"ABBRUCH: '{kandidat}' bereits von Parallellauf beansprucht"
        claims[:] = [c for c in claims if not (isinstance(c, dict) and c.get("chat_id") == chat_id)]
        claims.append({
            "name": kandidat, "chat_id": chat_id,
            "claimed_at": datetime.now(timezone.utc).astimezone().isoformat(),
            "gate": "platzhalter_gate.py Exit 0",
        })
        f.seek(0); json.dump(state, f, ensure_ascii=False, indent=1); f.truncate()
    return 0, f"Claim eingetragen: {kandidat}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kandidat")
    ap.add_argument("--exclude-chat-id", type=int, action="append", default=[])
    ap.add_argument("--claim-chat-id", type=int)
    a = ap.parse_args()
    exclude = set(a.exclude_chat_id)
    if a.claim_chat_id:
        exclude.add(a.claim_chat_id)
    code, msg = pruefe(a.kandidat, exclude)
    print(msg)
    if code != 0:
        sys.exit(code)
    if a.claim_chat_id:
        code, msg = claim(a.kandidat, a.claim_chat_id)
        print(msg)
        sys.exit(code)


if __name__ == "__main__":
    main()

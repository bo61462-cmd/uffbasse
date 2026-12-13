# Uffbasse 🚔📷

**Blitzer, Polizeikontrollen und Verkehrswarnungen – Website, Gruppen-Übersicht und offene Helper-Skripte.**

Uffbasse ist ein Community-Warnnetz für Blitzer 📷, Polizeikontrollen 👮, Sperrungen 🚧 und Gefahren ⚠️. Schwerpunkt ist Frankfurt/Rhein-Main, dazu Berlin (Blitzer030), viele Stadt- und Regionalgruppen, ein bundesweiter Autobahn-Kanal und Transitachsen rund um Deutschland (Blitzer.Europa).

🌐 **Website / alle Gruppen:** https://bo61462-cmd.github.io/uffbasse/
📲 **Telegram-Hauptgruppe:** https://bit.ly/uffbasse
🛣️ **Telegram Autobahn-Gruppe:** https://kutt.it/BundesBlitzer
📩 **Sichtungen melden:** per DM an den Bot `@Uffbasse_bot` auf Telegram oder an `@uffbasse.069` auf Instagram

> English summary: Uffbasse is a community traffic-warning network (speed cameras, police checks, closures, hazards) centred on Frankfurt/Rhine-Main and Berlin, with regional groups, a nationwide motorway channel and European transit corridors. This repository contains the public website and the open helper scripts used to collect, deduplicate and route reports. See `skripte/` and the MIT licence note below.

## Was ist in diesem Repo?

| Pfad | Inhalt |
|---|---|
| `index.html` | Öffentliche Website mit Links zu allen Gruppen/Kanälen (GitHub Pages) |
| `robots.txt` | Crawler-Hinweise für die Website |
| `skripte/uffbasse-frankfurt/` | Helper-Skripte: Quellen abrufen, Meldungen filtern/deduplizieren, Telegram-Posts, Textkarten |
| `skripte/uffbasse-website/` | Generator für die Gruppen-Übersicht (`generate_index.py`) |
| `skripte/README.md` | Übersicht und Regeln zu den Skripten |

## Skripte (Auswahl)

Alle Skripte sind Python-3-Helper ohne eigene Server-Infrastruktur. Sie lesen öffentliche bzw. offene Quellen, geben strukturierte Meldungen aus und überlassen Posting-/Routing-Entscheidungen dem aufrufenden Monitor.

- **Verkehr & Sperrungen:** `autobahn_api.py`, `autobahn_lifetime.py` (Autobahn-API inkl. Lebenszyklus/Entwarnungen), `lbm_rlp_baustellen.py`, `bonn_verkehr.py`, `offene_verkehrsdaten.py`, `mobilithek_offen.py`, `infranode_api.py`
- **Blitzer/Kontrollen-Quellen:** `blitzer_de.py`, `rss_verkehr.py` (Polizei-/Feuerwehr-RSS), `verkehrskameras.py` (offene Verkehrskameras, schonendes Limit)
- **Wetter & Warnungen:** `dwd_warnungen.py`, `uwz_warnungen.py`, `nina_api.py`, `wetter_brightsky.py`, `feldberg_schnee.py`
- **Transit Europa:** `at_ch_transit.py`, `schweiz_verkehr.py`
- **Veröffentlichen & Medien:** `telegram_post.py`, `vorlagen/textkarte.py`, `vorlagen/anhaenger_overlay.py`, `vorlagen/qr_generieren.py`, `voice_transcribe.py`, `wochenstatistik.py`
- **Optional mit eigenem API-Key:** `tomtom_api.py` (`TOMTOM_API_KEY`), `ticketmaster_events.py` (`TICKETMASTER_API_KEY`), Schweiz-Quelle (`OPENTRANSPORTDATA_API_KEY`) – Keys nur über Umgebungsvariablen, niemals im Code.

## Quellen

Genutzt werden u. a. die Autobahn-API des Bundes, offene Daten von Ländern/Städten (u. a. Berlin VIZ, Hamburg, Köln, MobiData BW, LBV.SH, Stuttgart, LBM Rheinland-Pfalz), Mobilithek-/InfraNode-Offen-Daten, DWD/UWZ/NINA-Warnungen, Polizei-/Feuerwehr-RSS, ASFINAG und weitere europäische Transitquellen sowie Sichtungen der Community.

**Wichtig:** Für jede Quelle gelten ihre eigenen Nutzungsbedingungen und Lizenzen (z. B. CC BY, dl-de/by-2-0, Quellenangabe). Wer die Skripte nutzt, muss die Bedingungen der jeweiligen Quelle selbst einhalten, Rate-Limits respektieren und Quellenangaben übernehmen. Dieses Repo gewährt keine Rechte an fremden Daten.

## Regeln des Projekts

- Nur frische, konkrete Meldungen (in der Regel höchstens 3 Stunden alt); Bestand/Alt-Meldungen werden nicht als neu gepostet.
- Keine Doppelposts: gleiche Meldung je Ziel nur einmal im Zeitfenster (mobil/Kontrolle 60 Minuten, fester Blitzer 120 Minuten und nur bei neuer Meldung).
- Orte werden aus Quelle/Kontext/Koordinaten bestimmt – **nie geraten**. Ist der Ort nicht eindeutig, wird nicht gepostet.
- Kennzeichen werden verpixelt, fremde QR-Codes ersetzt, keine privaten Daten veröffentlicht.
- Verdachtssignale (z. B. dunkelroter Verkehrsabschnitt nachts, Kamera-Stillstand) sind **kein** Kontrollnachweis und werden nie allein als 👮 Kontrolle gepostet.
- Keine Umgehung von Logins, Paywalls, Zertifikaten oder technischen Schutzmaßnahmen; nur legitime, offene Zugänge.
- Quellen schonend abfragen: Caching, Rotation und Stopp bei HTTP 429/403 statt Hammering.

## Für andere Nutzer

Die Skripte dürfen gern als Ausgangspunkt für eigene Community-/Verkehrsprojekte genutzt werden:

1. Repo klonen oder einzelne Skripte aus `skripte/` übernehmen.
2. Python 3 installieren; einzelne Helper nennen ihre Abhängigkeiten im Kopf der Datei.
3. Eigene Keys (falls nötig) als Umgebungsvariable setzen – **niemals** Tokens, Passwörter oder State-Dateien committen.
4. Zielgruppen, Orte und Filter an das eigene Gebiet anpassen.
5. Vor dem ersten Posten: Bestand still seeden (als gesehen markieren), damit keine Alt-Meldungs-Flut entsteht.

Es gibt keinen Support-Anspruch und keine Gewähr für Richtigkeit, Vollständigkeit oder Verfügbarkeit der Meldungen. Verkehrsmeldungen ersetzen keine amtlichen Warnungen und keine eigene Aufmerksamkeit im Straßenverkehr.

## Keine Secrets

In diesem Repo liegen **keine** Tokens, API-Keys, Passwörter, State-/Seen-/Queue-Dateien, Kundendaten oder geheimen Chat-IDs. Zugangsdaten werden ausschließlich über Umgebungsvariablen bzw. die jeweilige Laufzeitumgebung bereitgestellt. Bitte keine Secrets in Issues oder Pull Requests posten.

## Lizenz

Der Code in diesem Repository steht unter der **MIT-Lizenz** (siehe `LICENSE`), sofern in einer Datei nichts anderes angegeben ist. Die Lizenz gilt nur für den Code – **nicht** für fremde Daten, Bilder, Marken oder Inhalte der genutzten Quellen; dafür gelten die Bedingungen der jeweiligen Anbieter.

## Mitmachen

Sichtungen bitte über die oben genannten Kanäle melden (Ort, Straße, Richtung, Zeit). Fehler oder neue offene Quellen gern als GitHub-Issue vorschlagen – bitte ohne persönliche Daten und ohne Kennzeichenfotos.

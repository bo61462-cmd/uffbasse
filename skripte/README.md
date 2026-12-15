# Uffbasse Helper-Skripte

Offene Python-3-Helper für das Uffbasse-Warnnetz (Blitzer 📷, Polizeikontrollen 👮, Sperrungen 🚧, Gefahren ⚠️). Übersicht, Website und Regeln: siehe [`../README.md`](../README.md) und https://bo61462-cmd.github.io/uffbasse/

## Inhalt

- `uffbasse-frankfurt/` – Quellen-Helper (Autobahn-API, offene Verkehrsdaten, Mobilithek/InfraNode, RSS Polizei/Feuerwehr, DWD/UWZ/NINA, Verkehrskameras, Transit AT/CH u. a.), Telegram-Posting, Textkarten-/QR-/Overlay-Vorlagen, Wochenstatistik.
- `uffbasse-frankfurt/stunden_update_orientierung.py` – Orientierung Stunden-Update (:55, alle eigenen Gruppen/Kanäle): Community-/Gesamtpaket-Soll abgleichen (keine verfehlen), vor jedem Update frisch Rock Antenne + blitzer.de alle Regionen, streng regional (Mainz = Rheinland-Pfalz, nicht Hessen; Elsass/Holland nur Europa; Wien nur Wien/Österreich), „keine Meldung“ nur nach frischem Check beider Quellen, nie generisch in alle Gruppen.
- `uffbasse-frankfurt/oepnv_regional.py` – ÖPNV-Ticker Transitous/MOTIS (offene Echtzeitdaten, Unternehmensname in jeder Zeile, Schwelle ≥15 Min./Bus ≥20 plus Ausfälle).
- `uffbasse-frankfurt/oepnv_wien.py` – Wiener Linien Echtzeit-API ohne Key (Open Data, CC BY 4.0, Quellenangabe Pflicht; keine Ausfälle in der API).
- `uffbasse-frankfurt/oepnv_textquellen.py` – Text-Störungsmeldungen der Unternehmen via Bluesky/RSS (≤3 Std., Dedup-State).
- `uffbasse-frankfurt/oepnv_gtfsde.py` – gtfs.de/DELFI GTFS-Realtime produktiv (CC BY-SA 4.0, Attribution „DELFI e.V. via gtfs.de“; Kassel ohne Echtzeit, Leipzig nur Bus).
- `uffbasse-frankfurt/gtfsde_abdeckung.py` – Abdeckungs-Messung des gtfs.de-Feeds je Region (nur Test/Messung).
- `uffbasse-frankfurt/oepnv_post_run.py` – Merger aller ÖPNV-Quellen: quellenübergreifende Dedup, ein Sammelpost je Region (Teil 1/2, nichts gekürzt), Kennungen erst nach Post-Erfolg als gesehen. Ziel-Chat-IDs lokal aus `oepnv_chats.json` (gitignored) oder `OEPNV_CHATS`, nie im Repo.
- `uffbasse-website/generate_index.py` – erzeugt die öffentliche Gruppen-Übersicht der Website.

Die Helper lesen öffentliche/offene Quellen, filtern und deduplizieren Meldungen und geben sie strukturiert aus. Routing- und Posting-Entscheidungen trifft der aufrufende Monitor, nicht das einzelne Skript.

## Nutzung durch andere

1. Python 3 bereitstellen; Abhängigkeiten stehen im Kopf der jeweiligen Datei.
2. Optional eigene API-Keys als Umgebungsvariable setzen (`TOMTOM_API_KEY`, `TICKETMASTER_API_KEY`, `OPENTRANSPORTDATA_API_KEY`).
3. Orte, Zielgruppen und Filter an das eigene Gebiet anpassen.
4. Bestand beim ersten Lauf still seeden, damit keine Alt-Meldungen gepostet werden.
5. Quellenbedingungen, Lizenzen (z. B. CC BY, dl-de/by-2-0) und Rate-Limits der jeweiligen Anbieter einhalten; bei HTTP 429/403 stoppen statt weiter abzufragen.

## Regeln

- Keine Secrets in diesem Ordner: keine Tokens/API-Keys/Passwörter, keine State-/Seen-/Queue-Dateien, keine persönlichen/Kundendaten, keine geheimen Chat-IDs, keine Sync-Records.
- API-Keys werden nur über Umgebungsvariablen gelesen.
- Orte nie raten; Kennzeichen verpixeln; keine privaten Daten veröffentlichen.
- Verdachtssignale (Verkehrslage/Kamera) nie allein als Polizeikontrolle posten.
- Keine Umgehung von Logins, Paywalls, Zertifikaten oder Schutzmaßnahmen.

## Lizenz

Code unter MIT-Lizenz (siehe [`../LICENSE`](../LICENSE)). Fremde Daten/Inhalte der genutzten Quellen sind davon nicht umfasst; es gelten die Bedingungen der jeweiligen Anbieter. Keine Gewähr für Richtigkeit oder Vollständigkeit der Meldungen.

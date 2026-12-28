# Uffbasse GAS-RSS-Backup

Klaus-Wahl 27.12.2026, Idee 2: Google Apps Script als tokenfreies RSS-Backup statt IFTTT/Latenode.

## Was es tut

- Holt alle 10 Minuten Presseportal Blaulicht, ASFINAG und zwei Google-News-RSS-Suchen (Rhein-Main Verkehr sowie Bahn/Wetter).
- Schreibt neue Einträge dedupliziert in das Tabellenblatt `GAS-RSS-Queue`.
- Erster Lauf seedet den Bestand mit Status `seeded`, damit keine Alt-Flut entsteht. Danach Status `new`.
- Kein Telegram-Token, kein Direkt-Post. Flöckchen/Monitor liest die Queue, prüft und routet.

Spalten: `source | published | feed | title | url | content | status | fingerprint | received_at`

## Einrichtung in Klaus' Google-Konto

1. Google-Tabelle **IFTTT-Sammelstelle** öffnen.
2. **Erweiterungen → Apps Script**.
3. Inhalt von `Code.gs` in das Apps-Script-Projekt einfügen.
4. Funktion `setup()` ausführen und Google-Berechtigungen bestätigen.
5. Prüfen: Tabellenblatt `GAS-RSS-Queue` vorhanden, Trigger `collectRss` alle 10 Minuten vorhanden, `health()` zeigt Zeilen/Trigger im Log.

Optional: Script-Eigenschaft `SPREADSHEET_ID` setzen, wenn das Skript nicht direkt an die Tabelle gebunden ist. Keine Tokens oder Passwörter in Code, Tabelle oder Chat eintragen.

## Grenzen

- Apps-Script-Quoten und Google-News-HTTP-503 können einzelne Läufe ausfallen lassen; der nächste 10-Minuten-Lauf holt neue Einträge nach, Dedup verhindert Doppelzeilen.
- Das Backup ersetzt nicht den Monitor: Routing, Live-Titel-Check, Alters-/Dublettenregeln und Posts bleiben bei Flöckchen/Daemon.

## Queue-Lesezugang (28.12.2026)

`Code.gs` enthaelt `doGet`/`doPost` mit `QUEUE_SECRET` (Script-Eigenschaft).
Einmalig durch Klaus: neuen Code einfuegen, Bereitstellen -> Web-App
(Ausfuehren als ich, Zugriff jeder mit Link), `QUEUE_SECRET` setzen,
Web-App-URL + Secret an Floeckchen geben (landet nur in
`hidden_files/uffbasse/gas-queue-config.json`, nie in Git).
Daemon `rss_telegram_daemon.py` liest dann `status=new`, routet streng
regional (Ausland: Land + Europa + Autobahn-Spiegel), Dedup per
Titel-Fingerprint und markiert Zeilen per POST als `routed`.
Bis dahin spiegelt der Daemon dieselben 7 Auslands-Feeds direkt
(identischer Dedup-Fingerprint, keine Doppel bei Aktivierung).

## ÖPNV-Betriebsstörungen aller Verbünde (Klaus, 28.12.2026 21:29 CET)
Code.gs enthält zusätzlich 16 Google-News-Feeds `Google News ÖPNV <Verbund>`
(RMV, RNN, VRR, VRN, VBB, VRS, HVV, MVV, VVS, VGN, GVH, MDV, VAB, VSN,
VRT, NVM; je Verbund + relevante Unternehmen) + MVB-Verkehrsmelder-RSS.
Daemon liest die Queue (Sheets-Connector), routet akut sofort in den
Verbund-Ticker, Rest im 2h-Bündel 06–22 Uhr, Wiesbaden/Mainz RMV+RNN,
Unfall/Sperrung mit Straßenbezug zusätzlich regional in normale Gruppen.
VAB/VSN/VRT/NVM noch ohne Kanal: nur Unfall-Spiegel, kein Stadtgruppen-Post.
**Deploy nötig:** neue Code.gs in Apps Script einfügen + setup()/Trigger
prüfen; bis dahin Direkt-Spiegel derselben Feeds im Daemon (Dedup Titel-FP,
Direktspiegel schaltet ab, sobald Queue ÖPNV-Zeilen trägt).

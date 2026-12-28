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

# Quellen & Qualität

Öffentliche Quellen (Polizei-Presse, Autobahn-API, Radio, Verkehrsbetriebe, offizielle Stellen im Ausland) plus Community per DM an [@Uffbasse_bot](https://t.me/Uffbasse_bot). Regeln: wortgetreu mit Quelle, Kennzeichen verpixelt (Anhänger ausgenommen), keine Dubletten, feste Blitzer frühestens nach 2 Stunden, Gemeinde nie geraten, falsche Meldungen gelöscht/korrigiert/entschuldigt, keine Leerposts. Takt werktags :05 Blitzer / :35 Verkehr, Wochenende 90 Minuten, Akutes sofort.

## Qualitätssicherung
- **Live-Titel ist Routing-Wahrheit:** Vor jedem Post wird der aktuelle Gruppen-/Kanal-Titel geprüft; passt die Meldung nicht zum Live-Gebiet, wird sie dort nicht gepostet.
- **Routing-Audit:** Stündlich prüft ein tokenfreies Skript rückwirkend, ob Meldungen in den richtigen Gruppen gelandet sind (Autobahn-Spiegel, Berlin-Weiterleitung, Dubletten, Europa) und meldet nur harte Fehler.
- **Entwarnungen & News streng regional:** All-Clear- und Nachrichten-Zeilen erscheinen nur im eigenen Gebiet, die Hauptgruppe nur Rhein-Main – keine Entwarnungen aus fremden Regionen in falschen Gruppen.
- **Bestätigungs-Buttons:** ✅ „Steht noch“ / ❌ „Ist weg“ an Meldungen helfen allen; Hinweis dazu in jeder Morgen-Info.
- **Facebook-Quellgruppen-Rotation:** Alle Quellgruppen werden regelmäßig rotiert geprüft, älteste zuerst, damit keine Gruppe tagelang ungeprüft bleibt.
- **Drehscheibe (DSO):** Alte Threads mit nur neuen Kommentaren werden nicht als neue Lage gepostet; nur echte Lageänderungen erscheinen als gekennzeichnetes Update.
- **GAS-RSS-Backup:** Ein Google-Apps-Script sammelt RSS-Feeds (u. a. Presseportal, ASFINAG, Auslands-Verkehr) alle 10 Minuten dedupliziert in eine Tabelle; der Daemon liest die Queue und routet streng regional bzw. ins Ausland nach [Ausland](Ausland.md).
- **Ausland deutsch lesbar:** Übersetzung/Erklärung auf Deutsch, Namen original, Flagge und Quelle; Schweiz dreisprachig DE/FR/IT.

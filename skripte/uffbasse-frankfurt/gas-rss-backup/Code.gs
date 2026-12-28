/**
 * Uffbasse GAS-RSS-Backup (Klaus, 27.12.2026)
 *
 * Tokenfreies Backup statt IFTTT/Latenode: Google Apps Script holt RSS/Atom
 * alle 10 Minuten und schreibt neue Einträge dedupliziert in ein Google Sheet.
 * Kein Telegram-Token, kein Direkt-Post. Flöckchen/Monitor liest die Queue,
 * prüft, routet und markiert den Status.
 *
 * Einrichtung: Siehe README.md. Danach einmal setup() ausführen und
 * die Google-Berechtigungen bestätigen.
 */

const SHEET_NAME = 'GAS-RSS-Queue';
const HEADERS = ['source', 'published', 'feed', 'title', 'url', 'content', 'status', 'fingerprint', 'received_at'];
const MAX_DEDUP_ROWS = 3000;

const FEEDS = [
  {
    source: 'Presseportal Blaulicht',
    feed: 'Presseportal Blaulicht RSS',
    url: 'https://www.presseportal.de/rss/blaulicht.rss2'
  },
  {
    source: 'ASFINAG',
    feed: 'ASFINAG Verkehr Österreich',
    url: 'https://publiccontent.asfinag.at/rss/feed/de/trafficmessages'
  },
  {
    source: 'Google News Rhein-Main',
    feed: 'Google News Rhein-Main Verkehr',
    url: 'https://news.google.com/rss/search?q=' +
      encodeURIComponent('Frankfurt OR Wiesbaden OR Mainz OR Darmstadt OR Offenbach OR Hanau Sperrung OR Unfall OR Stau OR Kontrolle when:1d') +
      '&hl=de&gl=DE&ceid=DE:de'
  },
  {
    source: 'Google News Bahn/Wetter',
    feed: 'Google News Bahn Wetter Rhein-Main',
    url: 'https://news.google.com/rss/search?q=' +
      encodeURIComponent('Frankfurt OR Rhein-Main Bahn OR S-Bahn OR Unwetter OR Glatteis Großstörung OR Streik OR Sperrung OR Zugausfälle when:1d') +
      '&hl=de&gl=DE&ceid=DE:de'
  }  ,
  // Auslaendische Kanaele (Klaus, 27.12.2026 14:31 CET): CH/PL/BE/AT/CZ/NL/IT
  // je Land ein Google-News-Verkehrsfeed, Quelle traegt das Land fuer Routing
  // in den passenden Auslands-Kanal + Europa + Autobahn-Spiegel.
  { source: 'Google News AT Verkehr', feed: 'Google News Österreich Verkehr',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Österreich Autobahn OR Schnellstraße Sperrung OR Unfall OR Stau OR Kontrolle OR Geisterfahrer when:1d') + '&hl=de&gl=AT&ceid=AT:de' },
  { source: 'Google News CH Verkehr', feed: 'Google News Schweiz Verkehr',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Schweiz Autobahn Gotthard OR Brenner OR San Bernardino Sperrung OR Unfall OR Stau OR Kontrolle when:1d') + '&hl=de&gl=CH&ceid=CH:de' },
  { source: 'Google News NL Verkeer', feed: 'Google News Nederland Verkeer',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Nederland snelweg file OR ongeluk OR afsluiting OR controle when:1d') + '&hl=nl&gl=NL&ceid=NL:nl' },
  { source: 'Google News PL Ruch', feed: 'Google News Polska Ruch',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Polska autostrada wypadek OR korek OR zamknięta OR kontrola when:1d') + '&hl=pl&gl=PL&ceid=PL:pl' },
  { source: 'Google News BE Verkeer', feed: 'Google News België Verkeer',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('België snelweg file OR ongeval OR afgesloten OR controle when:1d') + '&hl=nl&gl=BE&ceid=BE:nl' },
  { source: 'Google News CZ Doprava', feed: 'Google News Česko Doprava',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Česko dálnice nehoda OR kolona OR uzavírka OR kontrola when:1d') + '&hl=cs&gl=CZ&ceid=CZ:cs' },
  { source: 'Google News IT Traffico', feed: 'Google News Italia Traffico',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Italia autostrada incidente OR coda OR chiusa OR controllo Brennero when:1d') + '&hl=it&gl=IT&ceid=IT:it' },
  // Klaus 28.12.2026 20:23/20:24: Europa internationaler (AT/CH bleiben),
  // CZ/HU/NL/BE/DK/SI/FR + Rest-Europa nur relevant/akut (Filter im Daemon)
  { source: 'Google News HU Forgalom', feed: 'Google News Magyarország Forgalom',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Magyarország autópálya baleset OR torlódás OR lezárva OR ellenőrzés when:1d') + '&hl=hu&gl=HU&ceid=HU:hu' },
  { source: 'Google News DK Trafik', feed: 'Google News Danmark Trafik',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Danmark motorvej ulykke OR kø OR spærret OR kontrol when:1d') + '&hl=da&gl=DK&ceid=DK:da' },
  { source: 'Google News SI Promet', feed: 'Google News Slovenija Promet',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Slovenija avtocesta nesreča OR zastoj OR zaprta OR kontrola when:1d') + '&hl=sl&gl=SI&ceid=SI:sl' },
  { source: 'Google News FR Trafic', feed: 'Google News France Trafic',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('France autoroute accident OR bouchon OR fermée OR contrôle when:1d') + '&hl=fr&gl=FR&ceid=FR:fr' },
  { source: 'Google News ES Tráfico', feed: 'Google News España Tráfico',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('España autopista accidente OR cortada OR cierre when:1d') + '&hl=es&gl=ES&ceid=ES:es' },
  { source: 'Google News PT Trânsito', feed: 'Google News Portugal Trânsito',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Portugal autoestrada acidente OR encerrada when:1d') + '&hl=pt&gl=PT&ceid=PT:pt' },
  { source: 'Google News HR Promet', feed: 'Google News Hrvatska Promet',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Hrvatska autocesta nesreća OR zatvorena when:1d') + '&hl=hr&gl=HR&ceid=HR:hr' },
  { source: 'Google News SK Doprava', feed: 'Google News Slovensko Doprava',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Slovensko diaľnica nehoda OR uzavretá when:1d') + '&hl=sk&gl=SK&ceid=SK:sk' },
  { source: 'Google News LU Trafic', feed: 'Google News Luxembourg Trafic',
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent('Luxembourg autoroute accident OR fermée when:1d') + '&hl=fr&gl=LU&ceid=LU:fr' },
  // Klaus 28.12.2026 21:29 CET: Betriebsstoerungen aller
  // Verkehrsverbuende/relevanter Unternehmen automatisch aufnehmen,
  // Daemon verteilt im Rhythmus in Verbund-Ticker (+Unfall-Spiegel).
  { source: "Google News ÖPNV RMV", feed: "Google News ÖPNV RMV Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("RMV OR Rhein-Main-Verkehrsverbund OR traffiQ OR VGF Frankfurt OR ESWE OR HEAG mobilo OR S-Bahn Rhein-Main Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV RNN", feed: "Google News ÖPNV RNN Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("RNN Rhein-Nahe OR Rhein-Nahe-Nahverkehrsverbund OR Mainzer Mobilität OR KRN Bus Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VRR", feed: "Google News ÖPNV VRR Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VRR OR Verkehrsverbund Rhein-Ruhr OR Rheinbahn OR DSW21 OR Bogestra OR Ruhrbahn OR WSW mobil Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VRN", feed: "Google News ÖPNV VRN Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VRN OR Verkehrsverbund Rhein-Neckar OR RNV Rhein-Neckar-Verkehr Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VBB", feed: "Google News ÖPNV VBB Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VBB OR Verkehrsverbund Berlin-Brandenburg OR BVG OR S-Bahn Berlin OR ODEG Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VRS", feed: "Google News ÖPNV VRS Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VRS Verkehrsverbund Rhein-Sieg OR KVB Köln OR Stadtwerke Bonn SWB OR REVG OR RVK Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV HVV", feed: "Google News ÖPNV HVV Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("HVV OR Hamburger Verkehrsverbund OR Hamburger Hochbahn OR S-Bahn Hamburg OR AKN OR VHH Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV MVV", feed: "Google News ÖPNV MVV Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("MVV München OR Münchner Verkehrsverbund OR MVG München OR S-Bahn München Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VVS", feed: "Google News ÖPNV VVS Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VVS Stuttgart OR Verkehrsverbund Stuttgart OR SSB Stuttgart OR S-Bahn Stuttgart Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VGN", feed: "Google News ÖPNV VGN Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VGN OR Verkehrsverbund Großraum Nürnberg OR VAG Nürnberg OR infra Fürth Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV GVH", feed: "Google News ÖPNV GVH Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("GVH Hannover OR üstra OR RegioBus Hannover OR S-Bahn Hannover Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV MDV", feed: "Google News ÖPNV MDV Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("MDV OR Mitteldeutscher Verkehrsverbund OR LVB Leipzig OR HAVAG Halle OR S-Bahn Mitteldeutschland Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VAB", feed: "Google News ÖPNV VAB Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VAB Aschaffenburg OR Verkehrsgemeinschaft Bayerischer Untermain OR Stadtwerke Aschaffenburg Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VSN", feed: "Google News ÖPNV VSN Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VSN Goettingen OR Verkehrsverbund Süd-Niedersachsen OR GöVB Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV VRT", feed: "Google News ÖPNV VRT Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("VRT Trier OR Verkehrsverbund Region Trier OR Stadtwerke Trier SWT Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "Google News ÖPNV NVM", feed: "Google News ÖPNV NVM Betriebsstörungen",
    url: 'https://news.google.com/rss/search?q=' + encodeURIComponent("NVM Würzburg OR Nahverkehr Mainfranken OR WVV Würzburg Betriebsstörung OR Großstörung OR Streik OR Sperrung OR Zugausfälle OR Ausfälle OR Ersatzverkehr OR Unterbrechung OR Verspätungen OR Unfall when:1d") + '&hl=de&gl=DE&ceid=DE:de' },
  { source: "MVB Verkehrsmelder", feed: "MVB Verkehrsmelder RSS", url: "https://mvb-verkehrsmelder.de/feed/" },
];

function setup() {
  const sheet = getOrCreateSheet_();
  ensureHeaders_(sheet);
  installTrigger_();
  collectRss();
  Logger.log('Uffbasse GAS-RSS-Backup eingerichtet: ' + sheet.getName());
}

function installTrigger_() {
  ScriptApp.getProjectTriggers()
    .filter(trigger => trigger.getHandlerFunction() === 'collectRss')
    .forEach(trigger => ScriptApp.deleteTrigger(trigger));
  ScriptApp.newTrigger('collectRss')
    .timeBased()
    .everyMinutes(10)
    .create();
}

function collectRss() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) {
    Logger.log('collectRss übersprungen: anderer Lauf aktiv');
    return;
  }
  try {
    const sheet = getOrCreateSheet_();
    ensureHeaders_(sheet);
    const known = knownFingerprints_(sheet);
    const firstRun = sheet.getLastRow() <= 1;
    const rows = [];
    const now = new Date().toISOString();

    FEEDS.forEach(feed => {
      try {
        fetchFeed_(feed).forEach(entry => {
          const fingerprint = fingerprint_(feed.source, entry.url || entry.title);
          if (known.has(fingerprint)) return;
          known.add(fingerprint);
          rows.push([
            feed.source,
            entry.published || '',
            feed.feed,
            entry.title || '',
            entry.url || '',
            (entry.content || '').slice(0, 1000),
            firstRun ? 'seeded' : 'new',
            fingerprint,
            now
          ]);
        });
      } catch (error) {
        Logger.log(feed.source + ' Fehler: ' + error.message);
      }
    });

    if (rows.length) {
      sheet.getRange(sheet.getLastRow() + 1, 1, rows.length, HEADERS.length).setValues(rows);
    }
    Logger.log('collectRss fertig: ' + rows.length + ' neue Zeilen, firstRun=' + firstRun);
  } finally {
    lock.releaseLock();
  }
}

function health() {
  const sheet = getOrCreateSheet_();
  const result = {
    sheet: sheet.getName(),
    rows: Math.max(0, sheet.getLastRow() - 1),
    triggers: ScriptApp.getProjectTriggers().map(trigger => trigger.getHandlerFunction())
  };
  Logger.log(JSON.stringify(result));
  return result;
}

function getSpreadsheet_() {
  const id = PropertiesService.getScriptProperties().getProperty('SPREADSHEET_ID');
  return id ? SpreadsheetApp.openById(id) : SpreadsheetApp.getActiveSpreadsheet();
}

function getOrCreateSheet_() {
  const spreadsheet = getSpreadsheet_();
  if (!spreadsheet) {
    throw new Error('Kein Spreadsheet: Script an Tabelle binden oder SPREADSHEET_ID setzen.');
  }
  return spreadsheet.getSheetByName(SHEET_NAME) || spreadsheet.insertSheet(SHEET_NAME);
}

function ensureHeaders_(sheet) {
  const current = sheet.getRange(1, 1, 1, HEADERS.length).getValues()[0];
  if (current.join('|') !== HEADERS.join('|')) {
    sheet.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]);
    sheet.setFrozenRows(1);
  }
}

function knownFingerprints_(sheet) {
  const lastRow = sheet.getLastRow();
  if (lastRow <= 1) return new Set();
  const start = Math.max(2, lastRow - MAX_DEDUP_ROWS + 1);
  const values = sheet.getRange(start, 8, lastRow - start + 1, 1).getValues();
  return new Set(values.map(row => String(row[0] || '')).filter(Boolean));
}

function fetchFeed_(feed) {
  const response = UrlFetchApp.fetch(feed.url, {
    method: 'get',
    muteHttpExceptions: true,
    followRedirects: true,
    headers: { 'User-Agent': 'Uffbasse-Monitor/1.0 (GAS RSS Backup)' }
  });
  const code = response.getResponseCode();
  if (code < 200 || code >= 300) {
    throw new Error('HTTP ' + code);
  }
  const root = XmlService.parse(response.getContentText()).getRootElement();
  const items = [];
  collectElements_(root, ['item', 'entry'], items);
  return items.slice(0, 50).map(item => ({
    title: clean_(childText_(item, ['title'])),
    url: clean_(childText_(item, ['link', 'id'])),
    published: clean_(childText_(item, ['pubDate', 'published', 'updated', 'date'])),
    content: clean_(childText_(item, ['description', 'summary', 'content']))
  })).filter(entry => entry.title);
}

function collectElements_(element, names, out) {
  if (names.indexOf(element.getName()) !== -1) out.push(element);
  element.getChildren().forEach(child => collectElements_(child, names, out));
}

function childText_(element, names) {
  const children = element.getChildren();
  for (let i = 0; i < children.length; i++) {
    if (names.indexOf(children[i].getName()) !== -1) {
      const href = children[i].getAttribute('href');
      return href ? href.getValue() : children[i].getText();
    }
  }
  return '';
}

function clean_(value) {
  return String(value || '')
    .replace(/<[^>]*>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function fingerprint_(source, value) {
  const bytes = Utilities.computeDigest(
    Utilities.DigestAlgorithm.SHA_1,
    source + '|' + value,
    Utilities.Charset.UTF_8
  );
  return bytes.map(byte => {
    const hex = (byte < 0 ? byte + 256 : byte).toString(16);
    return hex.length === 1 ? '0' + hex : hex;
  }).join('').slice(0, 24);
}

/**
 * Queue-Lesezugang fuer den Daemon (Klaus, 28.12.2026 20:13 CET).
 * Web-App bereitstellen (Ausfuehren als: ich; Zugriff: jeder mit Link),
 * Script-Eigenschaft QUEUE_SECRET setzen, URL + Secret nur in
 * hidden_files/uffbasse/gas-queue-config.json auf der VM ablegen.
 * GET  ?secret=...&limit=200  -> JSON {rows:[{row,source,published,feed,
 *        title,url,content,status,fingerprint,received_at}]} nur status=new
 * POST {secret, fingerprints:[...]} -> markiert Zeilen status=routed
 */
function doGet(e) {
  if (!queueSecretOk_(e && e.parameter && e.parameter.secret)) return jsonOut_({error: 'forbidden'});
  const limit = Math.min(500, parseInt((e.parameter.limit || '200'), 10) || 200);
  const sheet = getOrCreateSheet_();
  const last = sheet.getLastRow();
  const rows = [];
  if (last > 1) {
    const values = sheet.getRange(2, 1, last - 1, HEADERS.length).getValues();
    for (let i = values.length - 1; i >= 0 && rows.length < limit; i--) {
      if (String(values[i][6]) !== 'new') continue;
      const rec = {row: i + 2};
      HEADERS.forEach((h, j) => rec[h] = String(values[i][j] || ''));
      rows.push(rec);
    }
    rows.reverse();
  }
  return jsonOut_({rows: rows, total_new: rows.length});
}

function doPost(e) {
  let body = {};
  try { body = JSON.parse(e.postData.contents || '{}'); } catch (err) { /* leer */ }
  if (!queueSecretOk_(body.secret)) return jsonOut_({error: 'forbidden'});
  const fps = {};
  (body.fingerprints || []).forEach(fp => fps[String(fp)] = true);
  const sheet = getOrCreateSheet_();
  const last = sheet.getLastRow();
  let marked = 0;
  if (last > 1 && Object.keys(fps).length) {
    const range = sheet.getRange(2, 7, last - 1, 2); // status, fingerprint
    const values = range.getValues();
    values.forEach(v => {
      if (fps[String(v[1])] && String(v[0]) === 'new') { v[0] = 'routed'; marked++; }
    });
    range.setValues(values);
  }
  return jsonOut_({marked: marked});
}

function queueSecretOk_(given) {
  const secret = PropertiesService.getScriptProperties().getProperty('QUEUE_SECRET');
  return !!secret && !!given && String(given) === String(secret);
}

function jsonOut_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

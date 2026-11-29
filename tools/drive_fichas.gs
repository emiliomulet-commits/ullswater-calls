/**
 * Ullswater · one Google Drive folder per V-Valley IT tender (Google Apps Script, runs as the Drive owner).
 *
 * Setup (once, about 5 minutes, from a computer):
 *  1. Open https://script.google.com → New project → paste this whole file → Save.
 *  2. Run «instalar» (top bar) and accept the permissions it asks for (Drive and external URLs).
 *  That is all: it creates «LICITACIONES_TI_VVALLEY» inside the anchor folder and then keeps it up to date
 *  every 15 minutes (a few hundred tenders per run; the first full pass takes a few runs).
 *
 * Each tender folder «<id> · <title>» holds:
 *  - 00_INDICE.md      metadata, full contents of the ficha (with document + page for each fact),
 *                      the «Servicios TI, IA y digitales» section and the FAQ: what the AI assistant reads.
 *  - ficha-<id>.pdf    the ficha in PDF.
 *  - metadatos.json    the machine-readable facts (id, buyer, deadline, IT score, links).
 * A folder is rewritten only when the ficha has been reviewed again (field «reviewed»).
 */
var SITE = 'https://ullswater-tenders-preview.emilio-mulet-b52.workers.dev'; // after publishing: https://tenders.ullswaterinvestments.com
var PROD = 'https://tenders.ullswaterinvestments.com';
var ANCHOR_ID = '1LqP8NiRTALTK79BgF4G27eEWAVqZIdne'; // 00_ANCLAS / CONSULTAS_LICITACIONES_ES_CONTEXTO
var ROOT_NAME = 'LICITACIONES_TI_VVALLEY';
var MAX_MS = 4.5 * 60 * 1000; // Apps Script stops a run at 6 minutes

function instalar() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('sincronizar').timeBased().everyMinutes(15).create();
  sincronizar();
}

function url_(u) { return String(u || '').replace(PROD, SITE); }

function root_() {
  var anchor = DriveApp.getFolderById(ANCHOR_ID), it = anchor.getFoldersByName(ROOT_NAME);
  return it.hasNext() ? it.next() : anchor.createFolder(ROOT_NAME);
}

function put_(folder, name, blob) {
  var it = folder.getFilesByName(name);
  while (it.hasNext()) it.next().setTrashed(true);
  folder.createFile(blob.setName(name));
}

function sincronizar() {
  var t0 = Date.now(), props = PropertiesService.getScriptProperties();
  var list = JSON.parse(UrlFetchApp.fetch(SITE + '/data/es/fichas/ti-drive.json', { muteHttpExceptions: false }).getContentText());
  var root = root_(), done = 0, skipped = 0, rows = [];
  for (var i = 0; i < list.length; i++) {
    var x = list[i], key = 'r_' + x.id;
    rows.push([x.id, x.title, x.buyer, x.deadline, x.ti_score, (x.ti_cats || []).join(', '), url_(x.page)]);
    if (props.getProperty(key) === String(x.reviewed)) { skipped++; continue; }
    if (Date.now() - t0 > MAX_MS) continue; // next run carries on
    var name = x.id + ' · ' + String(x.title || '').replace(/[\/\\]/g, '-').slice(0, 90);
    var it = root.searchFolders("title contains '" + x.id + " · '"), folder = it.hasNext() ? it.next() : root.createFolder(name);
    if (folder.getName() !== name) folder.setName(name);
    var md = UrlFetchApp.fetch(url_(x.md), { muteHttpExceptions: true });
    if (md.getResponseCode() === 200) {
      var head = '---\n' + Object.keys(x).map(function (k) { return k + ': ' + JSON.stringify(k === 'page' || k === 'pdf' || k === 'md' || k === 'json' ? url_(x[k]) : x[k]); }).join('\n') + '\n---\n';
      put_(folder, '00_INDICE.md', Utilities.newBlob(head + md.getContentText('UTF-8'), 'text/markdown'));
    }
    var pdf = UrlFetchApp.fetch(url_(x.pdf), { muteHttpExceptions: true });
    if (pdf.getResponseCode() === 200) put_(folder, 'ficha-' + x.id + '.pdf', pdf.getBlob());
    put_(folder, 'metadatos.json', Utilities.newBlob(JSON.stringify(x, null, 1), 'application/json'));
    props.setProperty(key, String(x.reviewed));
    done++;
  }
  // one index of every folder, for people and for the assistant
  var idx = '# Licitaciones TI para V-Valley\n\nActualizado: ' + new Date().toISOString().slice(0, 16).replace('T', ' ') + ' · ' + list.length + ' licitaciones\n\n' +
    '| id | licitación | órgano | plazo | interés TI | categorías | ficha |\n|---|---|---|---|---|---|---|\n' +
    rows.map(function (r) { return '| ' + r.map(function (c) { return String(c == null ? '' : c).replace(/\|/g, '/'); }).join(' | ') + ' |'; }).join('\n') + '\n';
  put_(root, '00_INDICE_LICITACIONES_TI.md', Utilities.newBlob(idx, 'text/markdown'));
  Logger.log('updated ' + done + ', unchanged ' + skipped + ', total ' + list.length);
}

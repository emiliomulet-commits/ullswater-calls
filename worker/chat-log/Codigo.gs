/**
 * Ullswater · Conversaciones de los chats de la web
 * Apps Script pegado en la hoja de cálculo (Extensiones > Apps Script). Recibe cada pregunta y respuesta del
 * asistente de la web (Worker ullswater-ai) y la añade como una fila en la pestaña «Conversaciones».
 * Borra automáticamente las filas de más de 12 meses (función purgar, activada por instalar()).
 *
 * CLAVE: la misma que va al final de la dirección CHAT_LOG_URL del Worker (…/exec?k=CLAVE). No la publiques.
 */
const CLAVE = 'PEGA_AQUI_LA_CLAVE';
const PESTANA = 'Conversaciones';
const MESES = 12;
const CAMPOS = ['ts', 'sid', 'turn', 'site', 'lang', 'country', 'kind', 'page', 'title', 'code', 'topic', 'q', 'a', 'sources', 'engine', 'secs', 'error', 'lead'];

function doPost(e) {
  const clave = CLAVE;
  if (!clave || clave === 'PEGA_AQUI_LA_CLAVE' || !e || !e.parameter || e.parameter.k !== clave) return salida({ ok: false });
  let datos;
  try { datos = JSON.parse(e.postData.contents); } catch (err) { return salida({ ok: false }); }
  const filas = (Array.isArray(datos) ? datos : [datos]).slice(0, 50).map(function (r) {
    return CAMPOS.map(function (c) {
      if (c === 'ts') return r.ts ? new Date(r.ts) : new Date();
      let v = r[c] === undefined || r[c] === null ? '' : r[c];
      if (typeof v === 'string') { v = v.slice(0, 45000); if (/^[=+\-@]/.test(v)) v = "'" + v; } // nunca como fórmula
      return v;
    });
  });
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const hoja = SpreadsheetApp.getActive().getSheetByName(PESTANA);
    hoja.getRange(hoja.getLastRow() + 1, 1, filas.length, CAMPOS.length).setValues(filas);
  } finally { lock.releaseLock(); }
  return salida({ ok: true });
}

function salida(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

/** Borra las conversaciones de más de 12 meses (RGPD). Se ejecuta cada noche. */
function purgar() {
  const hoja = SpreadsheetApp.getActive().getSheetByName(PESTANA);
  const n = hoja.getLastRow() - 1;
  if (n < 1) return;
  const limite = new Date(); limite.setMonth(limite.getMonth() - MESES);
  const fechas = hoja.getRange(2, 1, n, 1).getValues();
  let viejas = 0;
  while (viejas < n && fechas[viejas][0] instanceof Date && fechas[viejas][0] < limite) viejas++;
  if (viejas) hoja.deleteRows(2, viejas);
}

/** Ejecútala UNA vez: activa el borrado automático nocturno. */
function instalar() {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'purgar') ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('purgar').timeBased().everyDays(1).atHour(4).create();
}

/** Prueba: añade una fila de ejemplo para comprobar que todo funciona (bórrala después). */
function probar() {
  doPost({ parameter: { k: CLAVE }, postData: { contents: JSON.stringify({ sid: 'prueba', turn: 1, site: 'www', lang: 'es', country: 'ES', kind: 'Portada',
    page: 'www.ullswaterinvestments.com/es/', title: 'Prueba', topic: 'General', q: 'Pregunta de prueba', a: 'Respuesta de prueba', engine: 'prueba' }) } });
}

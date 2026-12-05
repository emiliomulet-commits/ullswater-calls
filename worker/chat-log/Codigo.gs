/**
 * Ullswater · Conversaciones de los chats de la web
 * Apps Script de la hoja (Extensiones > Apps Script). Cada 10 minutos trae del Worker ullswater-ai las preguntas y
 * respuestas nuevas de todos los chats de la web y las añade a la pestaña «Conversaciones».
 * Cada noche borra las filas de más de 12 meses (RGPD).
 * Puesta en marcha: pegar este código, poner la CLAVE y ejecutar instalar() una vez.
 */
const CLAVE = 'PEGA_AQUI_LA_CLAVE'; // la misma que la fila chatlog_key de la tabla config (D1). No la publiques.
const ORIGEN = 'https://ullswater-ai.emilio-mulet-b52.workers.dev/chatlog';
const PESTANA = 'Conversaciones';
const MESES = 12;
const CAMPOS = ['ts', 'sid', 'turn', 'site', 'lang', 'country', 'kind', 'page', 'title', 'code', 'topic', 'q', 'a', 'sources', 'engine', 'secs', 'error', 'lead'];

/** Trae las conversaciones nuevas (se ejecuta sola cada 10 minutos). */
function traer() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(5000)) return;
  try {
    const props = PropertiesService.getScriptProperties();
    const hoja = SpreadsheetApp.getActive().getSheetByName(PESTANA);
    for (let vuelta = 0; vuelta < 20; vuelta++) {
      const ultimo = Number(props.getProperty('ULTIMO') || 0);
      const r = UrlFetchApp.fetch(ORIGEN + '?after=' + ultimo + '&k=' + encodeURIComponent(CLAVE), { muteHttpExceptions: true });
      if (r.getResponseCode() !== 200) throw new Error('Worker ' + r.getResponseCode() + ': ' + r.getContentText().slice(0, 200));
      const filas = JSON.parse(r.getContentText()).rows || [];
      if (!filas.length) return;
      const valores = filas.map(function (f) {
        return CAMPOS.map(function (c) {
          if (c === 'ts') return f.ts ? new Date(f.ts) : new Date();
          let v = f[c] === undefined || f[c] === null ? '' : f[c];
          if (typeof v === 'string') { v = v.slice(0, 45000); if (/^[=+\-@]/.test(v)) v = "'" + v; } // nunca como fórmula
          return v;
        });
      });
      hoja.getRange(hoja.getLastRow() + 1, 1, valores.length, CAMPOS.length).setValues(valores);
      props.setProperty('ULTIMO', String(filas[filas.length - 1].id));
      if (filas.length < 500) return;
    }
  } finally { lock.releaseLock(); }
}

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

/** Ejecútala UNA vez: activa la copia cada 10 minutos y el borrado nocturno, y trae ya lo que haya. */
function instalar() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('traer').timeBased().everyMinutes(10).create();
  ScriptApp.newTrigger('purgar').timeBased().everyDays(1).atHour(4).create();
  traer();
}

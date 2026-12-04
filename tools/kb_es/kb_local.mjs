// Pruebas locales de las herramientas del chat sobre la base KB (sin Cloudflare): node tools/kb_es/kb_local.mjs <kb_es.sqlite> <tool> '<json>'
// Carga worker/ullswater-ai.js como módulo y sustituye D1 por node:sqlite (misma API prepare/bind/all).
import { DatabaseSync } from "node:sqlite";
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
export function d1(path) {
  const db = new DatabaseSync(path, { readOnly: true });
  return { prepare: sql => { const st = db.prepare(sql); let b = []; const o = { bind: (...x) => { b = x; return o; }, all: async () => ({ results: st.all(...b) }), first: async () => st.get(...b) }; return o; } };
}
export async function loadWorker(tmp = "/tmp/kb_worker.mjs") {
  writeFileSync(tmp, readFileSync(new URL("../../worker/ullswater-ai.js", import.meta.url), "utf8") + "\nexport { runKbTool, runAgent, KB_TOOLS };\n");
  return await import(pathToFileURL(tmp).href);
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const w = await loadWorker();
  console.log(JSON.stringify(await w.runKbTool(process.argv[3], JSON.parse(process.argv[4] || "{}"), { KB: d1(process.argv[2]) }), null, 1));
}

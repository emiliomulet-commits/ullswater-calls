// Prueba de extremo a extremo en local, sin claves reales: Stripe, VIES y las fichas se simulan con un servidor en el puerto 8790.
// Uso (desde la raíz del repo, con Node 22):  node worker-cuentas/prueba/prueba_local.mjs
// Arranca `wrangler dev` con ullswater-cuentas + ullswater-fichas (D1 local, emails en modo DRY RUN) y recorre:
// acceso por email → empresa con NIF → 2 fichas gratis → sin crédito → alta Básico (webhook) → pack → tope de 50 → chat →
// reembolso → disputa → caducidad → firma de webhook incorrecta → eventos repetidos.
import { spawn } from "node:child_process";
import http from "node:http";
import { mkdtempSync, cpSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createHmac, webcrypto as wc } from "node:crypto";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const MOCK = 8790, PORT = 8797, BASE = `http://127.0.0.1:${PORT}`;
const WHSEC = "whsec_prueba", FKEY = Buffer.from(wc.getRandomValues(new Uint8Array(32))).toString("base64");
let fails = 0, logs = "";
const ok = (c, m) => { console.log((c ? "  ✓ " : "  ✗ ") + m); if (!c) fails++; };

// ---------- servidor simulado (Stripe + VIES + fichas)
const pdf = Buffer.from("%PDF-1.4 ficha de prueba");
const key = await wc.subtle.importKey("raw", Buffer.from(FKEY, "base64"), "AES-GCM", false, ["encrypt"]);
const iv = wc.getRandomValues(new Uint8Array(12));
const bin = Buffer.concat([Buffer.from(iv), Buffer.from(await wc.subtle.encrypt({ name: "AES-GCM", iv }, key, pdf))]);
const stripeCalls = []; let nextId = 1;
const legacy = { "antiguo@cliente.es": { cus: "cus_old", sub: "sub_old" } };
http.createServer((req, res) => {
  let body = ""; req.on("data", c => body += c); req.on("end", () => {
    const u = new URL(req.url, "http://x"), send = (o, s = 200) => { res.writeHead(s, { "Content-Type": "application/json" }); res.end(typeof o === "string" ? o : JSON.stringify(o)); };
    stripeCalls.push({ m: req.method, p: u.pathname, q: u.search, b: decodeURIComponent(body) });
    if (u.pathname === "/fichas/index.json") return send({ fichas: { "TEST-1": { f: "test-1", k: "es" }, "TEST-2": { f: "test-1", k: "es" }, "TEST-3": { f: "test-1", k: "es" }, "ROTA": { f: "no-existe", k: "es" } } });
    if (u.pathname === "/fichas/test-1.bin") { res.writeHead(200); return res.end(bin); }
    if (u.pathname.startsWith("/fichas/")) return send("no", 404);
    if (u.pathname.startsWith("/ms/")) { const [, , pais, , num] = u.pathname.split("/"); return send({ isValid: pais === "IT" || num === "B00000000", name: "EMPRESA DE PRUEBA" }); }
    if (u.pathname === "/v1/prices") return send({ data: ["ullswater_basico_mensual", "ullswater_pack_10", "ullswater_pack_25", "ullswater_pack_50"].map(k => ({ id: "price_" + k, lookup_key: k })) });
    if (u.pathname === "/v1/customers" && req.method === "GET") { const e = legacy[u.searchParams.get("email")]; return send({ data: e ? [{ id: e.cus }] : [] }); }
    if (u.pathname === "/v1/subscriptions" && req.method === "GET") return send({ data: u.searchParams.get("customer") === "cus_old" ? [{ id: "sub_old", status: "active", current_period_end: Math.floor(Date.now() / 1000) + 20 * 86400 }] : [] });
    if (u.pathname.startsWith("/v1/subscriptions/")) return send({ id: "sub_old" });
    if (u.pathname === "/v1/customers") return send({ id: "cus_" + nextId++ });
    if (u.pathname === "/v1/checkout/sessions") { const id = "cs_test_" + nextId++; return send({ id, url: "https://checkout.stripe.com/c/pay/" + id }); }
    if (u.pathname === "/v1/tax/settings") return send({ status: "active" });
    if (u.pathname === "/v1/billing_portal/sessions") return send({ url: "https://billing.stripe.com/p/session/test" });
    send({ error: { message: "no simulado " + u.pathname } }, 404);
  });
}).listen(MOCK);

// ---------- wrangler dev con los dos Workers (copias en un directorio temporal, con .dev.vars de prueba)
const tmp = mkdtempSync(join(tmpdir(), "cuentas-"));
cpSync(join(ROOT, "worker-cuentas"), join(tmp, "worker-cuentas"), { recursive: true });
cpSync(join(ROOT, "worker-fichas"), join(tmp, "worker-fichas"), { recursive: true });
writeFileSync(join(tmp, "worker-cuentas", ".dev.vars"), `STRIPE_SECRET_KEY=sk_test_x\nSTRIPE_WEBHOOK_SECRET=${WHSEC}\nSESSION_KEY=abc\nADMIN_KEY=adm\nSTRIPE_API=http://127.0.0.1:${MOCK}\nVIES_API=http://127.0.0.1:${MOCK}\n`);
writeFileSync(join(tmp, "worker-fichas", ".dev.vars"), `FICHAS_KEY=${FKEY}\nRESEND_API_KEY=x\nMAIL_DRY_RUN=1\nFICHAS_BASE=http://127.0.0.1:${MOCK}\n`);
const bin_ = process.env.WRANGLER || "wrangler";
const wr = spawn(bin_, ["dev", "-c", "worker-cuentas/wrangler.toml", "-c", "worker-fichas/wrangler.toml", "--port", String(PORT), "--ip", "127.0.0.1", "--persist-to", join(tmp, "state")],
  { cwd: tmp, env: { ...process.env, NO_PROXY: "127.0.0.1,localhost", no_proxy: "127.0.0.1,localhost", WRANGLER_SEND_METRICS: "false", CI: "1" } });
wr.stdout.on("data", d => logs += d); wr.stderr.on("data", d => logs += d);
const sleep = ms => new Promise(r => setTimeout(r, ms));
for (let i = 0; i < 90; i++) { try { const r = await fetch(BASE + "/salud"); if (r.ok) break; } catch {} await sleep(1000); }

// ---------- cliente con cookies
let jar = "";
async function go(path, opts = {}) {
  const h = { Origin: BASE, ...(opts.headers || {}) }; if (jar) h.Cookie = jar;
  const r = await fetch(BASE + path, { redirect: "manual", ...opts, headers: h });
  const sc = r.headers.get("set-cookie"); if (sc) { const m = /__Host-uw_s=([^;]*)/.exec(sc); if (m) jar = m[1] ? "__Host-uw_s=" + m[1] : ""; }
  return r;
}
const post = (p, data) => go(p, { method: "POST", body: new URLSearchParams(data) });
async function hook(type, object, id = "evt_" + Math.random().toString(36).slice(2)) {
  const body = JSON.stringify({ id, type, data: { object } }), t = Math.floor(Date.now() / 1000);
  const sig = createHmac("sha256", WHSEC).update(`${t}.${body}`).digest("hex");
  return (await fetch(BASE + "/stripe/webhook", { method: "POST", body, headers: { "Stripe-Signature": `t=${t},v1=${sig}` } })).text();
}
const admin = async (p, b) => (await fetch(BASE + p, { method: "POST", body: JSON.stringify(b), headers: { "X-Admin-Key": "adm" } })).json();
async function login(email) {
  jar = ""; const before = logs.length;
  await post("/entrar", { email, privacy: "1", lang: "es" });
  await sleep(500);
  const link = /DRY RUN mail to \S+ (\S+confirmar\S+)/.exec(logs.slice(before))?.[1];
  const t = new URL(link).searchParams.get("t");
  return post("/entrar/confirmar", { t, lang: "es" });
}
const estado = async () => (await go("/api/estado")).json();

try {
  console.log("Salud"); const s = await (await fetch(BASE + "/salud")).json(); ok(s.ok && s.modo === "prueba", JSON.stringify(s));
  console.log("Acceso");
  let r = await go("/"); ok((await r.text()).includes("Acceda a su cuenta"), "sin sesión muestra el acceso");
  r = await login("ana@empresa.es"); ok(r.status === 303 && jar, "el enlace abre la sesión");
  r = await post("/entrar/confirmar", { t: "x" }); ok((await r.text()).includes("no es válido"), "un enlace inventado no entra");
  r = await fetch(BASE + "/entrar", { method: "POST", body: "email=a@b.es&privacy=1", headers: { Origin: "https://malo.example", "Content-Type": "application/x-www-form-urlencoded" } });
  ok(r.status === 403, "POST desde otro origen rechazado");
  console.log("Empresa");
  r = await go("/"); ok((await r.text()).includes("Datos de la empresa"), "pide la empresa");
  r = await post("/empresa", { nombre: "Prueba SL", pais: "ES", nif: "B12345678", b2b: "1" }); ok((await r.text()).includes("no es válido"), "rechaza un CIF con dígito de control erróneo");
  r = await post("/empresa", { nombre: "Prueba SL", pais: "ES", nif: "B00000000", b2b: "1" }); ok(r.status === 303, "acepta un CIF válido");
  let e = await estado(); ok(e.plan === "gratuito" && e.saldo === 2, "plan gratuito con 2 créditos: " + JSON.stringify(e));
  console.log("Fichas");
  r = await go("/ficha?id=TEST-1"); ok(r.headers.get("content-type") === "application/pdf", "ficha 1 entregada (PDF)");
  r = await go("/ficha?id=TEST-1"); ok(r.headers.get("content-type") === "application/pdf" && (await estado()).saldo === 1, "volver a descargar la misma ficha no gasta");
  r = await go("/ficha?id=ROTA"); ok(r.status === 303 && (await estado()).saldo === 1, "si la entrega falla, se devuelve el crédito");
  r = await go("/ficha?id=TEST-2"); ok(r.headers.get("content-type") === "application/pdf", "ficha 2 entregada");
  r = await go("/ficha?id=TEST-3"); ok(r.headers.get("location")?.includes("e=no_credit"), "sin crédito no hay ficha");
  console.log("Packs sin Básico");
  r = await post("/comprar", { producto: "pack10" }); ok(r.headers.get("location")?.includes("e=pack_need"), "pack rechazado sin plan Básico");
  console.log("Alta en Básico");
  r = await post("/comprar", { producto: "basico" }); ok(r.headers.get("location")?.startsWith("https://checkout.stripe.com/"), "redirige a Stripe Checkout");
  const cs = stripeCalls.filter(c => c.p === "/v1/checkout/sessions").at(-1).b;
  ok(cs.includes("automatic_tax[enabled]=true") && cs.includes("mode=subscription") && cs.includes("price_ullswater_basico_mensual"), "Checkout con Stripe Tax y el precio Básico");
  const emp = 1;
  await hook("checkout.session.completed", { id: "cs_test_2", mode: "subscription", subscription: "sub_1", customer: "cus_1", metadata: { empresa: emp, producto: "basico" }, payment_status: "paid" });
  const inv = { id: "in_1", customer: "cus_1", parent: { subscription_details: { subscription: "sub_1", metadata: { empresa: String(emp) } } }, lines: { data: [{ period: { end: Math.floor(Date.now() / 1000) + 30 * 86400 } }] } };
  await hook("invoice.paid", inv, "evt_inv1"); await hook("invoice.paid", inv, "evt_inv1"); await hook("invoice.paid", inv, "evt_inv1b");
  e = await estado(); ok(e.plan === "basico" && e.saldo === 10, "Básico activo con 10 créditos, sin dobles abonos: " + JSON.stringify(e));
  console.log("Packs y tope");
  for (const [p, n] of [["pack25", 25], ["pack25", 25]]) {
    r = await post("/comprar", { producto: p }); const sid = r.headers.get("location").split("/").pop();
    await hook("checkout.session.completed", { id: sid, mode: "payment", payment_status: "paid", payment_intent: "pi_" + sid, customer: "cus_1", metadata: { empresa: emp, producto: p } });
  }
  e = await estado(); ok(e.saldo === 60, "10 + 25 + 25 = 60 créditos: " + e.saldo);
  r = await post("/comprar", { producto: "pack10" }); ok(r.headers.get("location")?.includes("e=pack_cap"), "tope de 50 créditos extra al mes");
  console.log("Reembolso y disputa");
  const pis = stripeCalls.filter(c => c.p === "/v1/checkout/sessions").slice(-2).map(c => c);
  const lotes = (await admin("/admin/empresa", { empresa: emp })).lotes.filter(l => l.tipo === "compra_pack");
  await hook("charge.refunded", { payment_intent: lotes[0].ref_pago, refunded: true });
  ok((await estado()).saldo === 35, "reembolso retira los créditos del pack");
  await hook("charge.dispute.created", { payment_intent: lotes[1].ref_pago });
  ok((await estado()).saldo === 10, "disputa congela el pack");
  await hook("charge.dispute.closed", { payment_intent: lotes[1].ref_pago, status: "won" });
  ok((await estado()).saldo === 35, "disputa ganada lo descongela");
  console.log("Orden de gasto");
  await go("/ficha?id=TEST-3");
  const l2 = (await admin("/admin/empresa", { empresa: emp })).lotes;
  ok(l2.find(l => l.tipo === "cuota_mensual").saldo === 9, "gasta primero la cuota mensual (caduca antes que el pack)");
  console.log("Chat");
  const chatPage = await (await go("/")).text(); ok(chatPage.includes("Preguntas de chat este mes: 0 de 150"), "panel muestra la cuota de chat");
  console.log("Webhook");
  r = await fetch(BASE + "/stripe/webhook", { method: "POST", body: "{}", headers: { "Stripe-Signature": "t=1,v1=00" } }); ok(r.status === 400, "firma incorrecta rechazada");
  console.log("Baja");
  await hook("customer.subscription.deleted", { id: "sub_1", customer: "cus_1", status: "canceled", metadata: { empresa: String(emp) } });
  e = await estado(); ok(e.plan === "gratuito", "baja del Básico → plan gratuito; conserva los packs: " + e.saldo);
  r = await post("/comprar", { producto: "pack10" }); ok(r.headers.get("location")?.includes("e=pack_need"), "tras la baja no puede comprar packs");
  console.log("Cliente del Payment Link anterior");
  r = await login("antiguo@cliente.es");
  r = await post("/empresa", { nombre: "Cliente Antiguo SRL", pais: "IT", nif: "IT00743110157", b2b: "1" });
  e = await estado(); ok(e.plan === "basico" && e.saldo === 10, "se enlaza su suscripción y recibe la cuota del mes: " + JSON.stringify(e));
  console.log("Portugal");
  r = await login("rui@empresa.pt");
  r = await post("/empresa", { nombre: "Empresa Lda", pais: "PT", nif: "501964843", b2b: "1" }); ok((await r.text()).includes("VIES"), "NIF portugués válido de formato pero no en VIES → rechazado");
  console.log("Página del panel");
  r = await go("/"); const csp = r.headers.get("content-security-policy"); ok(csp?.includes("form-action 'self' https://checkout.stripe.com"), "CSP propia del panel");
} catch (err) { console.log("ERROR", err); fails++; }
finally {
  wr.kill("SIGINT");
  if (fails) console.log("\n--- registro de wrangler ---\n" + logs.slice(-4000));
  console.log(fails ? `\n${fails} comprobaciones fallidas` : "\nTodo correcto");
  process.exit(fails ? 1 : 0);
}

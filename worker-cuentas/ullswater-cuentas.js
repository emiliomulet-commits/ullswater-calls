import { WorkerEntrypoint } from "cloudflare:workers";
/**
 * ullswater-cuentas — cuentas de cliente, créditos y pagos (Stripe Checkout + Billing + portal de cliente)
 * Diseño: capítulos 2, 4, 5 y 8 del documento de la plataforma; modelo de negocio aprobado el 5 dic 2026.
 *
 * Qué hace
 *   - Acceso sin contraseña: enlace de un solo uso por email (15 min), sesión en cookie __Host- (30 días).
 *   - Empresa obligatoria (solo empresas y autónomos con NIF de España, Italia o Portugal; NIF validado y VIES).
 *   - Monedero de créditos = libro mayor (cta_movimientos). Nunca se guarda un saldo editable.
 *       1 crédito = 1 ficha estándar o 25 preguntas de chat por encima de la cuota.
 *       Plan gratuito: 2 créditos al mes (caducan a fin de mes).
 *       Plan Básico 90 €/mes: 10 créditos por periodo de Stripe (caducan al final del periodo) + 150 preguntas de chat al mes.
 *       Packs 39/89/159 € = 10/25/50 créditos (caducan a 12 meses), solo con Básico activo y como mucho 50 créditos extra al mes.
 *       Se gasta primero el crédito que antes caduca. Consumo y entrega van juntos: si la entrega falla se escribe la devolución.
 *   - Cobro: el Worker crea cada sesión de Stripe Checkout después de comprobar las reglas. Los créditos solo se abonan
 *     con avisos firmados de Stripe (webhook), con el id del pago/factura como clave única (sin dobles abonos).
 *   - Portal de cliente de Stripe para cambiar tarjeta, ver facturas y dar de baja el plan.
 *   - Puntos PQL (uso intensivo) → aviso a ventas a 60 puntos (ofrecer cita) y a 100 (llamar). Botón «Hablar con un consultor».
 *
 * Bindings / secretos (ver worker-cuentas/README.md)
 *   DB      D1 ullswater-ai-ue (jurisdicción UE); tablas cta_* creadas en el primer uso
 *   FICHAS  servicio ullswater-fichas, entrypoint FichaPdf (descifra la ficha)
 *   CORREO  servicio ullswater-fichas, entrypoint Correo (envía con Resend; la clave vive solo en ullswater-fichas)
 *   STRIPE_SECRET_KEY      secreto: sk_test_… (modo prueba) o, más adelante, una clave restringida de producción
 *   STRIPE_WEBHOOK_SECRET  secreto: whsec_… del endpoint /stripe/webhook
 *   SESSION_KEY            secreto: 32 bytes aleatorios en base64 (firma del enlace de baja y huella de dispositivos)
 *   ADMIN_KEY              secreto opcional: habilita /admin/* (ajustes manuales, plan Enterprise)
 *   Vars: CITA_URL, CONDICIONES_URL, PRIVACIDAD_URL, VENTAS_EMAIL, CHECKOUT_TERMS ("1" si las condiciones están configuradas en Stripe)
 */

// ---------------------------------------------------------------- configuración
const SITES = ["https://calls.ullswaterinvestments.com", "https://www.ullswaterinvestments.com", "https://ullswaterinvestments.com",
  "https://tenders.ullswaterinvestments.com"];
const PRIVACY_VERSION = "2026-11";
const LOGIN_MIN = 15;            // validez del enlace de acceso
const SESSION_DAYS = 30;
const PACK_CAP = 50;             // créditos extra (packs) por mes natural
const PACK_DAYS = 365;           // caducidad de los packs (12 meses)
const FREE_MONTHLY = 2;          // plan gratuito
const BASICO_CREDITS = 10;       // plan Básico, por periodo
const BASICO_CHAT = 150;         // preguntas de chat incluidas al mes en Básico
const CHAT_BLOCK = 25;           // preguntas por crédito por encima de la cuota
const REDOWNLOAD_DAYS = 30;      // volver a descargar la misma ficha no gasta otro crédito
const PQL = { window: 90, offer: 60, call: 100 };
const LIMITS = { ip: { hour: 10, day: 40 }, email: { hour: 4, day: 10 }, ficha: { day: 60 } };
const PRODUCTS = {
  basico: { lookup: "ullswater_basico_mensual", mode: "subscription" },
  pack10: { lookup: "ullswater_pack_10", mode: "payment", credits: 10 },
  pack25: { lookup: "ullswater_pack_25", mode: "payment", credits: 25 },
  pack50: { lookup: "ullswater_pack_50", mode: "payment", credits: 50 },
};
const COUNTRIES = ["ES", "IT", "PT"];

// ---------------------------------------------------------------- textos (ES/EN/IT/PT; IT y PT pendientes de revisión humana)
const T = {
  es: {
    title: "Mi cuenta", login_h: "Acceda a su cuenta", login_p: "Le enviaremos un enlace de acceso a su email. No necesita contraseña.",
    email: "Email profesional", privacy: "He leído la <a href=\"{p}\">política de privacidad</a>.", send: "Enviarme el enlace",
    sent_h: "Revise su email", sent_p: "Si la dirección es correcta, recibirá un enlace válido durante {m} minutos. Puede cerrar esta página.",
    confirm_h: "Confirmar el acceso", confirm_p: "Pulse el botón para entrar en su cuenta.", confirm_b: "Entrar",
    bad_link: "El enlace no es válido, ya se ha usado o ha caducado. Pida uno nuevo.",
    mail_s: "Su enlace de acceso a Ullswater Investments", mail_h: "Acceda a su cuenta", mail_b: "Entrar en mi cuenta",
    mail_n: "El enlace es válido durante {m} minutos y solo puede usarse una vez. Si no lo ha pedido usted, ignore este mensaje.",
    company_h: "Datos de la empresa", company_p: "El autoservicio es solo para empresas y profesionales con NIF de España, Italia o Portugal.",
    company: "Razón social", country: "País", nif: "NIF / Partita IVA / NIF (PT)", b2b: "Declaro que contrato en nombre de una empresa o como profesional.",
    save: "Guardar", nif_bad: "El NIF no es válido para el país elegido.", nif_vies: "El número no figura como válido en VIES (necesario para Italia y Portugal).",
    nif_used: "Ya existe una cuenta con este NIF. Pida acceso a su titular.", missing: "Faltan datos obligatorios.",
    plan: "Plan", plan_gratuito: "Gratuito", plan_basico: "Básico · 90 €/mes", plan_enterprise: "Enterprise",
    balance: "Créditos disponibles", expires: "caducan el {d}", frozen: "congelados por una disputa",
    chat_used: "Preguntas de chat este mes: {n} de {q} incluidas", moves: "Últimos movimientos", none: "Sin movimientos todavía.",
    buy_basico: "Contratar el plan Básico (90 €/mes + IVA)", buy_pack: "Comprar {c} créditos ({p} € + IVA)",
    pack_need: "Los packs de créditos solo están disponibles con el plan Básico activo.", pack_cap: "Este mes ya ha comprado {u} de los {c} créditos extra permitidos.",
    terms: "Acepto las <a href=\"{c}\">condiciones de contratación</a>.", portal: "Facturas, tarjeta y baja del plan",
    cita: "Hablar con un consultor", cita_p: "¿Necesita un informe a medida, un análisis de su empresa o más volumen? Nuestro equipo le propone un plan Enterprise.",
    logout: "Salir", ok_paid: "Pago recibido. Los créditos aparecerán en unos segundos (recargue la página).", cancelled: "Pago cancelado. No se ha cobrado nada.",
    no_credit: "No le quedan créditos.", ficha_none: "La ficha no está disponible.", ficha_err: "No se pudo entregar la ficha. No se ha descontado ningún crédito.",
    t_cuota_mensual: "Cuota del plan Básico", t_gratis: "Créditos gratuitos del mes", t_compra_pack: "Compra de pack", t_consumo_ficha: "Ficha descargada",
    t_consumo_chat: "Bloque de 25 preguntas de chat", t_devolucion: "Devolución", t_caducidad: "Caducidad", t_ajuste_manual: "Ajuste", t_retirada: "Retirada (reembolso o disputa)",
    t_migracion: "Cuota del mes (cliente anterior)", rate: "Demasiados intentos. Espere unos minutos.", member: "Usuario", company_l: "Empresa",
  },
  en: {
    title: "My account", login_h: "Sign in to your account", login_p: "We will email you a sign-in link. No password needed.",
    email: "Business email", privacy: "I have read the <a href=\"{p}\">privacy policy</a>.", send: "Send me the link",
    sent_h: "Check your email", sent_p: "If the address is correct you will receive a link valid for {m} minutes. You can close this page.",
    confirm_h: "Confirm sign-in", confirm_p: "Press the button to enter your account.", confirm_b: "Sign in",
    bad_link: "This link is not valid, has been used or has expired. Ask for a new one.",
    mail_s: "Your Ullswater Investments sign-in link", mail_h: "Sign in to your account", mail_b: "Open my account",
    mail_n: "The link is valid for {m} minutes and can be used once. If you did not ask for it, ignore this message.",
    company_h: "Company details", company_p: "Self-service is only for businesses and professionals with a tax number from Spain, Italy or Portugal.",
    company: "Company name", country: "Country", nif: "Tax number (NIF / Partita IVA / NIF)", b2b: "I am contracting on behalf of a business or as a professional.",
    save: "Save", nif_bad: "The tax number is not valid for the selected country.", nif_vies: "The number is not valid in VIES (required for Italy and Portugal).",
    nif_used: "An account with this tax number already exists. Ask its owner for access.", missing: "Required fields are missing.",
    plan: "Plan", plan_gratuito: "Free", plan_basico: "Basic · €90/month", plan_enterprise: "Enterprise",
    balance: "Available credits", expires: "expire on {d}", frozen: "frozen by a dispute",
    chat_used: "Chat questions this month: {n} of {q} included", moves: "Latest movements", none: "No movements yet.",
    buy_basico: "Subscribe to the Basic plan (€90/month + VAT)", buy_pack: "Buy {c} credits (€{p} + VAT)",
    pack_need: "Credit packs are only available with an active Basic plan.", pack_cap: "This month you have already bought {u} of the {c} extra credits allowed.",
    terms: "I accept the <a href=\"{c}\">terms of sale</a>.", portal: "Invoices, card and plan cancellation",
    cita: "Talk to a consultant", cita_p: "Need a tailored report, an analysis of your company or more volume? Our team will propose an Enterprise plan.",
    logout: "Sign out", ok_paid: "Payment received. Credits will appear in a few seconds (reload the page).", cancelled: "Payment cancelled. Nothing was charged.",
    no_credit: "You have no credits left.", ficha_none: "This factsheet is not available.", ficha_err: "The factsheet could not be delivered. No credit was used.",
    t_cuota_mensual: "Basic plan quota", t_gratis: "Free monthly credits", t_compra_pack: "Pack purchase", t_consumo_ficha: "Factsheet downloaded",
    t_consumo_chat: "Block of 25 chat questions", t_devolucion: "Refund", t_caducidad: "Expiry", t_ajuste_manual: "Adjustment", t_retirada: "Withdrawal (refund or dispute)",
    t_migracion: "Month quota (existing customer)", rate: "Too many attempts. Wait a few minutes.", member: "User", company_l: "Company",
  },
  it: {
    title: "Il mio account", login_h: "Accedi al tuo account", login_p: "Ti invieremo un link di accesso via email. Nessuna password.",
    email: "Email aziendale", privacy: "Ho letto l'<a href=\"{p}\">informativa sulla privacy</a>.", send: "Inviami il link",
    sent_h: "Controlla la tua email", sent_p: "Se l'indirizzo è corretto riceverai un link valido per {m} minuti. Puoi chiudere questa pagina.",
    confirm_h: "Conferma l'accesso", confirm_p: "Premi il pulsante per entrare nel tuo account.", confirm_b: "Entra",
    bad_link: "Il link non è valido, è già stato usato o è scaduto. Richiedine uno nuovo.",
    mail_s: "Il tuo link di accesso a Ullswater Investments", mail_h: "Accedi al tuo account", mail_b: "Apri il mio account",
    mail_n: "Il link è valido per {m} minuti e si può usare una sola volta. Se non l'hai richiesto, ignora questo messaggio.",
    company_h: "Dati dell'azienda", company_p: "Il self-service è riservato a imprese e professionisti con partita IVA di Spagna, Italia o Portogallo.",
    company: "Ragione sociale", country: "Paese", nif: "Partita IVA / NIF", b2b: "Dichiaro di acquistare per conto di un'impresa o come professionista.",
    save: "Salva", nif_bad: "Il numero fiscale non è valido per il paese scelto.", nif_vies: "Il numero non risulta valido in VIES (necessario per Italia e Portogallo).",
    nif_used: "Esiste già un account con questo numero. Chiedi l'accesso al titolare.", missing: "Mancano dati obbligatori.",
    plan: "Piano", plan_gratuito: "Gratuito", plan_basico: "Base · 90 €/mese", plan_enterprise: "Enterprise",
    balance: "Crediti disponibili", expires: "scadono il {d}", frozen: "congelati per una contestazione",
    chat_used: "Domande in chat questo mese: {n} di {q} incluse", moves: "Ultimi movimenti", none: "Ancora nessun movimento.",
    buy_basico: "Attiva il piano Base (90 €/mese + IVA)", buy_pack: "Acquista {c} crediti ({p} € + IVA)",
    pack_need: "I pacchetti di crediti sono disponibili solo con il piano Base attivo.", pack_cap: "Questo mese hai già acquistato {u} dei {c} crediti extra consentiti.",
    terms: "Accetto le <a href=\"{c}\">condizioni di vendita</a>.", portal: "Fatture, carta e disdetta del piano",
    cita: "Parla con un consulente", cita_p: "Ti serve un report su misura, un'analisi della tua azienda o più volume? Il nostro team ti propone un piano Enterprise.",
    logout: "Esci", ok_paid: "Pagamento ricevuto. I crediti compariranno tra pochi secondi (ricarica la pagina).", cancelled: "Pagamento annullato. Non è stato addebitato nulla.",
    no_credit: "Non hai più crediti.", ficha_none: "La scheda non è disponibile.", ficha_err: "Non è stato possibile consegnare la scheda. Nessun credito è stato usato.",
    t_cuota_mensual: "Quota del piano Base", t_gratis: "Crediti gratuiti del mese", t_compra_pack: "Acquisto pacchetto", t_consumo_ficha: "Scheda scaricata",
    t_consumo_chat: "Blocco di 25 domande in chat", t_devolucion: "Rimborso crediti", t_caducidad: "Scadenza", t_ajuste_manual: "Rettifica", t_retirada: "Ritiro (rimborso o contestazione)",
    t_migracion: "Quota del mese (cliente esistente)", rate: "Troppi tentativi. Attendi qualche minuto.", member: "Utente", company_l: "Azienda",
  },
  pt: {
    title: "A minha conta", login_h: "Aceda à sua conta", login_p: "Enviaremos um link de acesso para o seu email. Não precisa de palavra-passe.",
    email: "Email profissional", privacy: "Li a <a href=\"{p}\">política de privacidade</a>.", send: "Enviar-me o link",
    sent_h: "Verifique o seu email", sent_p: "Se o endereço estiver correto, receberá um link válido durante {m} minutos. Pode fechar esta página.",
    confirm_h: "Confirmar o acesso", confirm_p: "Carregue no botão para entrar na sua conta.", confirm_b: "Entrar",
    bad_link: "O link não é válido, já foi usado ou expirou. Peça um novo.",
    mail_s: "O seu link de acesso à Ullswater Investments", mail_h: "Aceda à sua conta", mail_b: "Abrir a minha conta",
    mail_n: "O link é válido durante {m} minutos e só pode ser usado uma vez. Se não o pediu, ignore esta mensagem.",
    company_h: "Dados da empresa", company_p: "O autosserviço destina-se apenas a empresas e profissionais com NIF de Espanha, Itália ou Portugal.",
    company: "Denominação social", country: "País", nif: "NIF / NIPC", b2b: "Declaro que contrato em nome de uma empresa ou como profissional.",
    save: "Guardar", nif_bad: "O NIF não é válido para o país escolhido.", nif_vies: "O número não consta como válido no VIES (necessário para Itália e Portugal).",
    nif_used: "Já existe uma conta com este NIF. Peça acesso ao titular.", missing: "Faltam dados obrigatórios.",
    plan: "Plano", plan_gratuito: "Gratuito", plan_basico: "Básico · 90 €/mês", plan_enterprise: "Enterprise",
    balance: "Créditos disponíveis", expires: "expiram a {d}", frozen: "congelados por uma disputa",
    chat_used: "Perguntas no chat este mês: {n} de {q} incluídas", moves: "Últimos movimentos", none: "Ainda sem movimentos.",
    buy_basico: "Subscrever o plano Básico (90 €/mês + IVA)", buy_pack: "Comprar {c} créditos ({p} € + IVA)",
    pack_need: "Os packs de créditos só estão disponíveis com o plano Básico ativo.", pack_cap: "Este mês já comprou {u} dos {c} créditos extra permitidos.",
    terms: "Aceito as <a href=\"{c}\">condições de contratação</a>.", portal: "Faturas, cartão e cancelamento do plano",
    cita: "Falar com um consultor", cita_p: "Precisa de um relatório à medida, de uma análise da sua empresa ou de mais volume? A nossa equipa propõe-lhe um plano Enterprise.",
    logout: "Sair", ok_paid: "Pagamento recebido. Os créditos aparecerão dentro de segundos (recarregue a página).", cancelled: "Pagamento cancelado. Não foi cobrado nada.",
    no_credit: "Não lhe restam créditos.", ficha_none: "A ficha não está disponível.", ficha_err: "Não foi possível entregar a ficha. Não foi descontado nenhum crédito.",
    t_cuota_mensual: "Quota do plano Básico", t_gratis: "Créditos gratuitos do mês", t_compra_pack: "Compra de pack", t_consumo_ficha: "Ficha descarregada",
    t_consumo_chat: "Bloco de 25 perguntas no chat", t_devolucion: "Devolução", t_caducidad: "Expiração", t_ajuste_manual: "Ajuste", t_retirada: "Retirada (reembolso ou disputa)",
    t_migracion: "Quota do mês (cliente anterior)", rate: "Demasiadas tentativas. Aguarde alguns minutos.", member: "Utilizador", company_l: "Empresa",
  },
};
const PACK_PRICES = { pack10: 39, pack25: 89, pack50: 159 };
function tr(lang, k, vars = {}) { return String((T[lang] || T.es)[k] ?? T.es[k] ?? k).replace(/\{(\w)\}/g, (_, v) => vars[v] ?? ""); }
function pickLang(req, url) {
  const q = url.searchParams.get("lang");
  if (T[q]) return q;
  const c = cookie(req, "ulang");
  if (T[c]) return c;
  const a = (req.headers.get("Accept-Language") || "").toLowerCase().slice(0, 2);
  return T[a] ? a : "es";
}

// ---------------------------------------------------------------- utilidades
const enc = new TextEncoder();
function now() { return Math.floor(Date.now() / 1000); }
function b64url(bytes) { let s = ""; for (const b of bytes) s += String.fromCharCode(b); return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
function rand(n = 32) { return b64url(crypto.getRandomValues(new Uint8Array(n))); }
async function sha256(s) { return b64url(new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)))); }
async function hmacHex(secret, msg) {
  const k = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return [...new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(msg)))].map(b => b.toString(16).padStart(2, "0")).join("");
}
function safeEqual(a, b) { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; }
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]); }
function cookie(req, name) {
  for (const p of (req.headers.get("Cookie") || "").split(";")) { const [k, ...v] = p.trim().split("="); if (k === name) return v.join("="); }
  return "";
}
const EMAIL_RE = /^[^\s@<>()[\]\\,;:"]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;
function monthKey(t = now()) { return new Date(t * 1000).toISOString().slice(0, 7); }
function monthEnd(t = now()) { const d = new Date(t * 1000); return Math.floor(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1) / 1000); }
function monthStart(t = now()) { const d = new Date(t * 1000); return Math.floor(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1) / 1000); }
function fmtDate(t, lang) { return new Date(t * 1000).toLocaleDateString({ es: "es-ES", en: "en-GB", it: "it-IT", pt: "pt-PT" }[lang] || "es-ES", { day: "numeric", month: "short", year: "numeric", timeZone: "Europe/Madrid" }); }

// ---------------------------------------------------------------- NIF (formato y dígito de control)
export function nifValido(pais, raw) {
  const v = String(raw || "").toUpperCase().replace(/[\s.\-]/g, "").replace(new RegExp("^" + pais), "");
  if (pais === "ES") {
    const L = "TRWAGMYFPDXBNJZSQVHLCKE";
    if (/^\d{8}[A-Z]$/.test(v)) return L[+v.slice(0, 8) % 23] === v[8] ? v : null;                      // DNI (autónomos)
    if (/^[XYZ]\d{7}[A-Z]$/.test(v)) return L[+("XYZ".indexOf(v[0]) + v.slice(1, 8)) % 23] === v[8] ? v : null; // NIE
    const m = /^([ABCDEFGHJNPQRSUVW])(\d{7})([0-9A-J])$/.exec(v);                                          // CIF (sociedades)
    if (!m) return null;
    let sum = 0;
    for (let i = 0; i < 7; i++) { const d = +m[2][i]; if (i % 2 === 0) { const x = d * 2; sum += Math.floor(x / 10) + (x % 10); } else sum += d; }
    const c = (10 - (sum % 10)) % 10, letter = "JABCDEFGHI"[c];
    if ("PQRSNW".includes(m[1])) return m[3] === letter ? v : null;
    if ("ABEH".includes(m[1])) return m[3] === String(c) ? v : null;
    return m[3] === String(c) || m[3] === letter ? v : null;
  }
  if (pais === "IT") {                                                                                     // Partita IVA
    if (!/^\d{11}$/.test(v)) return null;
    let s = 0;
    for (let i = 0; i < 10; i++) { let d = +v[i]; if (i % 2 === 1) { d *= 2; if (d > 9) d -= 9; } s += d; }
    return (10 - (s % 10)) % 10 === +v[10] ? v : null;
  }
  if (pais === "PT") {                                                                                     // NIF / NIPC
    if (!/^[1235689]\d{8}$/.test(v)) return null;
    let s = 0; for (let i = 0; i < 8; i++) s += +v[i] * (9 - i);
    const r = 11 - (s % 11);
    return (r >= 10 ? 0 : r) === +v[8] ? v : null;
  }
  return null;
}
// VIES (servicio REST de la Comisión). Devuelve "valido" | "no_valido" | "no_disponible".
async function vies(env, pais, nif) {
  try {
    const r = await fetch(`${env.VIES_API || "https://ec.europa.eu/taxation_customs/vies/rest-api"}/ms/${pais}/vat/${nif}`, { headers: { Accept: "application/json" } });
    if (!r.ok) return { estado: "no_disponible" };
    const j = await r.json();
    if (j.userError && j.userError !== "VALID" && j.userError !== "INVALID") return { estado: "no_disponible" };
    return { estado: j.isValid ? "valido" : "no_valido", nombre: j.name && j.name !== "---" ? String(j.name).slice(0, 200) : "" };
  } catch { return { estado: "no_disponible" }; }
}

// ---------------------------------------------------------------- base de datos
let schemaReady = false;
async function schema(env) {
  if (schemaReady) return;
  await env.DB.batch([
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_empresas (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, pais TEXT NOT NULL,
      nif TEXT NOT NULL, vies TEXT, vies_nombre TEXT, created INTEGER NOT NULL, plan TEXT NOT NULL DEFAULT 'gratuito', plan_estado TEXT,
      stripe_customer TEXT UNIQUE, stripe_sub TEXT, periodo_fin INTEGER, pql_aviso60 INTEGER, pql_aviso100 INTEGER, UNIQUE (pais, nif))`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, created INTEGER NOT NULL,
      verified INTEGER, empresa INTEGER, rol TEXT, lang TEXT, privacy_at INTEGER, privacy_ver TEXT, b2b_at INTEGER, last_login INTEGER, lead INTEGER)`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_login (h TEXT PRIMARY KEY, usuario INTEGER NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL,
      used INTEGER, dest TEXT)`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_sesiones (h TEXT PRIMARY KEY, usuario INTEGER NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL,
      last INTEGER, disp TEXT)`),
    // Libro mayor: cada abono crea un lote (con caducidad) y su movimiento positivo; el saldo de un lote es la suma de sus movimientos.
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_lotes (id INTEGER PRIMARY KEY AUTOINCREMENT, empresa INTEGER NOT NULL, tipo TEXT NOT NULL,
      creditos INTEGER NOT NULL, caduca INTEGER NOT NULL, origen TEXT UNIQUE NOT NULL, ref_pago TEXT, congelado INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL)`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_movimientos (id INTEGER PRIMARY KEY AUTOINCREMENT, empresa INTEGER NOT NULL, lote INTEGER NOT NULL,
      ts INTEGER NOT NULL, tipo TEXT NOT NULL, cantidad INTEGER NOT NULL, ref TEXT, usuario INTEGER, motivo TEXT)`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_checkouts (id TEXT PRIMARY KEY, empresa INTEGER NOT NULL, producto TEXT NOT NULL, creditos INTEGER NOT NULL DEFAULT 0,
      created INTEGER NOT NULL, expires INTEGER NOT NULL, estado TEXT NOT NULL DEFAULT 'abierta')`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_chat (empresa INTEGER NOT NULL, mes TEXT NOT NULL, preguntas INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (empresa, mes))`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_pql (id INTEGER PRIMARY KEY AUTOINCREMENT, empresa INTEGER NOT NULL, senal TEXT NOT NULL, puntos INTEGER NOT NULL,
      ts INTEGER NOT NULL, clave TEXT UNIQUE NOT NULL)`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_stripe_eventos (id TEXT PRIMARY KEY, tipo TEXT NOT NULL, ts INTEGER NOT NULL, resultado TEXT)`),
    env.DB.prepare(`CREATE TABLE IF NOT EXISTS cta_hits (k TEXT NOT NULL, ts INTEGER NOT NULL)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_hits_k ON cta_hits (k, ts)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_mov_lote ON cta_movimientos (lote)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_mov_emp ON cta_movimientos (empresa, ts)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_lotes_emp ON cta_lotes (empresa, caduca)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_lotes_pago ON cta_lotes (ref_pago)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_pql_emp ON cta_pql (empresa, ts)`),
    env.DB.prepare(`CREATE INDEX IF NOT EXISTS cta_ses_usr ON cta_sesiones (usuario, created)`),
  ]);
  schemaReady = true;
}
async function overLimit(env, key, lim) {
  const t = now();
  const r = await env.DB.prepare("SELECT SUM(ts > ?1) AS h, COUNT(*) AS d FROM cta_hits WHERE k = ?2 AND ts > ?3").bind(t - 3600, key, t - 86400).first();
  if ((lim.hour && (r?.h || 0) >= lim.hour) || (r?.d || 0) >= lim.day) return true;
  await env.DB.prepare("INSERT INTO cta_hits (k, ts) VALUES (?1, ?2)").bind(key, t).run();
  return false;
}
async function ipKey(req) {
  const ip = req.headers.get("CF-Connecting-IP") || "x";
  return "ip:" + (await sha256("ullswater-cuentas|" + ip + "|" + new Date().toISOString().slice(0, 10))).slice(0, 16);
}

// ---------------------------------------------------------------- monedero (libro mayor)
// Crea un lote y su movimiento de abono una sola vez por «origen» (id de factura, sesión de Stripe, mes…): idempotente.
async function abonar(env, empresa, tipo, creditos, caduca, origen, refPago = null, motivo = null) {
  const t = now();
  await env.DB.batch([
    env.DB.prepare(`INSERT OR IGNORE INTO cta_lotes (empresa, tipo, creditos, caduca, origen, ref_pago, created) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)`)
      .bind(empresa, tipo, creditos, caduca, origen, refPago, t),
    env.DB.prepare(`INSERT INTO cta_movimientos (empresa, lote, ts, tipo, cantidad, ref, motivo)
      SELECT l.empresa, l.id, ?2, l.tipo, l.creditos, l.origen, ?3 FROM cta_lotes l
      WHERE l.origen = ?1 AND NOT EXISTS (SELECT 1 FROM cta_movimientos m WHERE m.lote = l.id)`).bind(origen, t, motivo),
  ]);
}
// Gasta 1 crédito del lote que antes caduca, en una sola sentencia (no hay carrera entre la comprobación y el cargo).
async function cargar(env, empresa, tipo, ref, usuario) {
  const t = now();
  return env.DB.prepare(`INSERT INTO cta_movimientos (empresa, lote, ts, tipo, cantidad, ref, usuario)
    SELECT ?1, l.id, ?2, ?3, -1, ?4, ?5 FROM cta_lotes l
    WHERE l.empresa = ?1 AND l.caduca > ?2 AND l.congelado = 0 AND (SELECT COALESCE(SUM(m.cantidad), 0) FROM cta_movimientos m WHERE m.lote = l.id) >= 1
    ORDER BY l.caduca ASC, l.id ASC LIMIT 1 RETURNING id, lote`).bind(empresa, t, tipo, ref, usuario).first();
}
async function devolver(env, mov, motivo) {
  await env.DB.prepare(`INSERT INTO cta_movimientos (empresa, lote, ts, tipo, cantidad, ref, usuario, motivo)
    SELECT empresa, lote, ?2, 'devolucion', 1, 'mov:' || id, usuario, ?3 FROM cta_movimientos WHERE id = ?1`).bind(mov.id, now(), motivo).run();
}
async function lotes(env, empresa) {
  const { results } = await env.DB.prepare(`SELECT l.id, l.tipo, l.creditos, l.caduca, l.congelado, l.origen, l.ref_pago, l.created,
      (SELECT COALESCE(SUM(m.cantidad), 0) FROM cta_movimientos m WHERE m.lote = l.id) AS saldo
    FROM cta_lotes l WHERE l.empresa = ?1 AND l.caduca > ?2 ORDER BY l.caduca`).bind(empresa, now()).all();
  return results.filter(l => l.saldo > 0);
}
async function saldo(env, empresa) { return (await lotes(env, empresa)).filter(l => !l.congelado).reduce((s, l) => s + l.saldo, 0); }
// Plan gratuito: 2 créditos por mes natural, creados la primera vez que se consulta la cuenta ese mes.
async function asegurarGratis(env, emp) {
  if (emp.plan !== "gratuito") return;
  await abonar(env, emp.id, "gratis", FREE_MONTHLY, monthEnd(), `gratis:${emp.id}:${monthKey()}`);
}
// Créditos de pack comprados (o en un pago abierto) este mes natural: para el tope de 50.
async function packsDelMes(env, empresa) {
  const t = now(), ms = monthStart(t);
  const a = await env.DB.prepare("SELECT COALESCE(SUM(creditos), 0) AS n FROM cta_lotes WHERE empresa = ?1 AND tipo = 'compra_pack' AND created >= ?2").bind(empresa, ms).first();
  const b = await env.DB.prepare("SELECT COALESCE(SUM(creditos), 0) AS n FROM cta_checkouts WHERE empresa = ?1 AND estado = 'abierta' AND expires > ?2 AND creditos > 0").bind(empresa, t).first();
  return (a?.n || 0) + (b?.n || 0);
}
function basicoActivo(emp) { return emp.plan === "basico" && ["active", "trialing", "past_due"].includes(emp.plan_estado || ""); }

// ---------------------------------------------------------------- puntos PQL
async function pql(env, emp, senal, puntos, clave) {
  await env.DB.prepare("INSERT OR IGNORE INTO cta_pql (empresa, senal, puntos, ts, clave) VALUES (?1, ?2, ?3, ?4, ?5)").bind(emp.id, senal, puntos, now(), clave).run();
  const total = await pqlPuntos(env, emp.id), t = now(), win = PQL.window * 86400;
  const fresh = (x) => !x || x < t - win;
  let nivel = null;
  if (total >= PQL.call && fresh(emp.pql_aviso100)) nivel = 100;
  else if (total >= PQL.offer && fresh(emp.pql_aviso60)) nivel = 60;
  if (!nivel) return total;
  const col = nivel === 100 ? "pql_aviso100" : "pql_aviso60";
  const upd = await env.DB.prepare(`UPDATE cta_empresas SET ${col} = ?2 WHERE id = ?1 AND (${col} IS NULL OR ${col} < ?3)`).bind(emp.id, t, t - win).run();
  if (upd.meta?.changes) await avisoVentas(env, emp, nivel, total, senal).catch(e => console.log("pql mail", e.message));
  return total;
}
async function pqlPuntos(env, empresa) {
  const r = await env.DB.prepare("SELECT COALESCE(SUM(puntos), 0) AS p FROM cta_pql WHERE empresa = ?1 AND ts > ?2").bind(empresa, now() - PQL.window * 86400).first();
  return r?.p || 0;
}
async function avisoVentas(env, emp, nivel, total, senal) {
  if (!env.CORREO) return;
  const u = await env.DB.prepare("SELECT email FROM cta_usuarios WHERE empresa = ?1 AND rol = 'titular' LIMIT 1").bind(emp.id).first();
  const { results: ev } = await env.DB.prepare("SELECT senal, puntos, ts FROM cta_pql WHERE empresa = ?1 AND ts > ?2 ORDER BY ts DESC LIMIT 20")
    .bind(emp.id, now() - PQL.window * 86400).all();
  const accion = nivel === 100 ? "LLAMAR (prioridad alta)" : "Ofrecer cita";
  const html = `<div style="font-family:Arial,sans-serif;font-size:14px;color:#0b1f3a"><h2 style="color:#233567">${accion}: ${esc(emp.nombre)}</h2>
<p>Empresa: <b>${esc(emp.nombre)}</b> (${esc(emp.pais)} ${esc(emp.nif)}) · plan ${esc(emp.plan)} · titular ${esc(u?.email || "")}</p>
<p>Puntos PQL (90 días): <b>${total}</b> · última señal: ${esc(senal)}</p><ul>${ev.map(e => `<li>${esc(e.senal)}: ${e.puntos} (${new Date(e.ts * 1000).toISOString().slice(0, 10)})</li>`).join("")}</ul>
<p style="font-size:12px;color:#4b5563">Responda a este email para escribir directamente al cliente. Aviso automático de cuenta.ullswaterinvestments.com.</p></div>`;
  await env.CORREO.send({ to: env.VENTAS_EMAIL || "eufunding@ullswaterinvestments.com", subject: `[PQL ${nivel}] ${accion}: ${emp.nombre}`.slice(0, 200), html,
    from: "Ullswater Investments <ventas@ullswaterinvestments.com>", replyTo: u?.email });
}

// ---------------------------------------------------------------- Stripe (API REST con fetch; sin dependencias)
function form(obj, prefix = "", out = []) {
  for (const [k, v] of Object.entries(obj)) {
    if (v === undefined || v === null) continue;
    const key = prefix ? `${prefix}[${k}]` : k;
    if (typeof v === "object") form(v, key, out); else out.push(encodeURIComponent(key) + "=" + encodeURIComponent(String(v)));
  }
  return out.join("&");
}
async function stripe(env, method, path, params, idem) {
  const base = env.STRIPE_API || "https://api.stripe.com";
  const url = base + path + (method === "GET" && params ? "?" + form(params) : "");
  const headers = { Authorization: "Bearer " + env.STRIPE_SECRET_KEY };
  if (method !== "GET") headers["Content-Type"] = "application/x-www-form-urlencoded";
  if (idem) headers["Idempotency-Key"] = idem;
  const r = await fetch(url, { method, headers, body: method === "GET" ? undefined : form(params || {}) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`Stripe ${path} ${r.status}: ${j.error?.message || ""}`.slice(0, 300));
  return j;
}
let priceCache = null, priceCacheAt = 0;
async function prices(env) {
  if (priceCache && Date.now() - priceCacheAt < 600_000) return priceCache;
  const keys = Object.values(PRODUCTS).map(p => p.lookup);
  const j = await stripe(env, "GET", "/v1/prices", { active: "true", limit: 10, lookup_keys: Object.fromEntries(keys.map((k, i) => [i, k])) });
  priceCache = Object.fromEntries((j.data || []).map(p => [p.lookup_key, p.id])); priceCacheAt = Date.now();
  return priceCache;
}
// Stripe Tax solo se activa en Checkout cuando su configuración está completa (si no, Stripe rechaza la sesión).
let taxCache = null, taxCacheAt = 0;
async function taxActive(env) {
  if (taxCache !== null && Date.now() - taxCacheAt < 600_000) return taxCache;
  const j = await stripe(env, "GET", "/v1/tax/settings").catch(() => ({}));
  taxCache = j.status === "active"; taxCacheAt = Date.now();
  return taxCache;
}
// Firma del webhook: cabecera Stripe-Signature "t=…,v1=…"; HMAC-SHA256 de "t.cuerpo" con el secreto whsec_…; 5 min de tolerancia.
export async function verifyStripe(secret, header, body, tolerance = 300) {
  let t = "", sigs = [];
  for (const p of String(header || "").split(",")) { const [k, v] = p.split("="); if (k === "t") t = v; if (k === "v1") sigs.push(v); }
  if (!t || !sigs.length || Math.abs(now() - Number(t)) > tolerance) return false;
  const expected = await hmacHex(secret, `${t}.${body}`);
  return sigs.some(s => safeEqual(s, expected));
}
async function stripeCustomer(env, emp, user) {
  if (emp.stripe_customer) return emp.stripe_customer;
  const tax = emp.pais === "ES" ? { type: "es_cif", value: emp.nif } : { type: "eu_vat", value: emp.pais + emp.nif };
  const c = await stripe(env, "POST", "/v1/customers", {
    email: user.email, name: emp.nombre, address: { country: emp.pais }, preferred_locales: { 0: user.lang || "es" },
    metadata: { empresa: emp.id, nif: emp.nif }, tax_id_data: { 0: tax },
  }, `cus-${emp.id}`);
  await env.DB.prepare("UPDATE cta_empresas SET stripe_customer = ?2 WHERE id = ?1 AND stripe_customer IS NULL").bind(emp.id, c.id).run();
  return c.id;
}
// Clientes del Payment Link anterior (90 €/mes): si el email del titular ya tiene una suscripción activa en Stripe, se enlaza
// y se abona la cuota del mes en curso (una vez por periodo).
async function enlazarSuscripcionAnterior(env, emp, user) {
  if (!env.STRIPE_SECRET_KEY || emp.stripe_sub) return;
  const cs = await stripe(env, "GET", "/v1/customers", { email: user.email, limit: 5 }).catch(() => ({ data: [] }));
  for (const c of cs.data || []) {
    const subs = await stripe(env, "GET", "/v1/subscriptions", { customer: c.id, status: "active", limit: 5 }).catch(() => ({ data: [] }));
    const s = (subs.data || [])[0];
    if (!s) continue;
    const fin = s.current_period_end || s.items?.data?.[0]?.current_period_end || monthEnd();
    const ok = await env.DB.prepare(`UPDATE cta_empresas SET stripe_customer = COALESCE(stripe_customer, ?2), stripe_sub = ?3, plan = 'basico', plan_estado = ?4, periodo_fin = ?5
      WHERE id = ?1 AND stripe_sub IS NULL AND NOT EXISTS (SELECT 1 FROM cta_empresas WHERE stripe_sub = ?3)`).bind(emp.id, c.id, s.id, s.status, fin).run();
    if (ok.meta?.changes) {
      await abonar(env, emp.id, "migracion", BASICO_CREDITS, fin, `migracion:${s.id}:${fin}`);
      await stripe(env, "POST", `/v1/subscriptions/${s.id}`, { metadata: { empresa: emp.id } }).catch(() => {});
    }
    return;
  }
}

// ---------------------------------------------------------------- sesión
async function currentUser(req, env) {
  const raw = cookie(req, "__Host-uw_s");
  if (!raw) return null;
  await schema(env);
  const s = await env.DB.prepare(`SELECT s.h, u.* FROM cta_sesiones s JOIN cta_usuarios u ON u.id = s.usuario WHERE s.h = ?1 AND s.expires > ?2`)
    .bind(await sha256(raw), now()).first();
  return s || null;
}
async function empresaDe(env, user) {
  if (!user?.empresa) return null;
  return env.DB.prepare("SELECT * FROM cta_empresas WHERE id = ?1").bind(user.empresa).first();
}
function sessionCookie(value, maxAge) { return `__Host-uw_s=${value}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`; }
function sameOrigin(req) {
  const o = req.headers.get("Origin");
  return o ? o === new URL(req.url).origin : req.headers.get("Sec-Fetch-Site") === "same-origin";
}

// ---------------------------------------------------------------- HTML
const CSP = "default-src 'none'; style-src 'self'; img-src 'self' data:; form-action 'self' https://checkout.stripe.com https://billing.stripe.com; frame-ancestors 'none'; base-uri 'none'";
const CSS = `:root{--navy:#233567;--gold:#c9a646;--ink:#1f2937;--mute:#6b7280;--line:#e5e7eb}*{box-sizing:border-box}
body{margin:0;font-family:Inter,system-ui,-apple-system,"Segoe UI",Arial,sans-serif;background:#f4f5f7;color:var(--ink);line-height:1.5}
header{background:var(--navy);color:#fff;padding:14px 24px;display:flex;justify-content:space-between;align-items:center}
header a{color:#fff;text-decoration:none;font-weight:600}header small{color:#edbc6c;letter-spacing:1px;font-size:11px;display:block}
main{max-width:760px;margin:28px auto;padding:0 16px}section{background:#fff;border-radius:12px;padding:24px;margin-bottom:18px;border-top:4px solid var(--gold)}
h1{color:var(--navy);font-size:22px;margin:0 0 10px}h2{color:var(--navy);font-size:17px;margin:0 0 10px}p{margin:0 0 12px}
label{display:block;font-weight:600;font-size:14px;margin:12px 0 4px}label.chk{font-weight:400;display:flex;gap:8px;align-items:flex-start}
input[type=email],input[type=text],select{width:100%;padding:10px 12px;border:1px solid #cbd2dc;border-radius:8px;font:inherit}
button{background:var(--gold);color:#fff;border:0;border-radius:8px;padding:11px 18px;font:inherit;font-weight:700;cursor:pointer;margin-top:14px}
button.sec{background:#fff;color:var(--navy);border:1px solid var(--navy)}button:disabled{opacity:.45;cursor:not-allowed}
.big{font-size:40px;font-weight:800;color:var(--navy);line-height:1}.mute{color:var(--mute);font-size:13px}.msg{background:#eef6ee;border-left:4px solid #3b8a3b;padding:10px 14px;border-radius:6px}
.err{background:#fdeeee;border-left:4px solid #b42318;padding:10px 14px;border-radius:6px}table{width:100%;border-collapse:collapse;font-size:14px}
td{padding:6px 4px;border-bottom:1px solid var(--line)}td.n{text-align:right;font-variant-numeric:tabular-nums}.row{display:flex;flex-wrap:wrap;gap:10px}.row form{margin:0}
footer{max-width:760px;margin:0 auto 30px;padding:0 16px;font-size:12px;color:var(--mute)}footer a{color:var(--navy)}`;
function html(env, lang, body, status = 200, extra = {}) {
  const page = `<!doctype html><html lang="${lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${esc(tr(lang, "title"))} · Ullswater Investments</title><link rel="stylesheet" href="/estilo.css"></head>
<body><header><a href="/?lang=${lang}">Ullswater Investments<small>${esc(tr(lang, "title")).toUpperCase()}</small></a>
<span>${["es", "en", "it", "pt"].map(l => l === lang ? `<b>${l.toUpperCase()}</b>` : `<a href="?lang=${l}">${l.toUpperCase()}</a>`).join(" · ")}</span></header>
<main>${body}</main><footer>Ullswater Investments S.L. · <a href="${esc(env.PRIVACIDAD_URL || "https://www.ullswaterinvestments.com/privacy/")}">Privacidad</a>
${env.CONDICIONES_URL ? ` · <a href="${esc(env.CONDICIONES_URL)}">Condiciones</a>` : ""}</footer></body></html>`;
  return new Response(page, { status, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "Set-Cookie": `ulang=${lang}; Path=/; Secure; SameSite=Lax; Max-Age=31536000`, ...extra } });
}
function redirect(to, extra = {}) { return new Response(null, { status: 303, headers: { Location: to, "Cache-Control": "no-store", ...extra } }); }
function json(data, req, status = 200) {
  const o = req.headers.get("Origin") || "";
  const h = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", Vary: "Origin" };
  if (SITES.includes(o)) { h["Access-Control-Allow-Origin"] = o; h["Access-Control-Allow-Credentials"] = "true"; }
  return new Response(JSON.stringify(data), { status, headers: h });
}
function safeDest(d) {
  d = String(d || "");
  if (/^\/(?!\/)[^\s\\]*$/.test(d)) return d.slice(0, 500);       // ruta propia, p. ej. /ficha?id=…
  try { const u = new URL(d); return SITES.includes(u.origin) ? u.href : ""; } catch { return ""; }
}

function loginPage(env, lang, msg = "", dest = "") {
  return html(env, lang, `<section><h1>${esc(tr(lang, "login_h"))}</h1><p>${esc(tr(lang, "login_p"))}</p>${msg}
<form method="post" action="/entrar"><input type="hidden" name="lang" value="${lang}"><input type="hidden" name="dest" value="${esc(dest)}">
<label for="email">${esc(tr(lang, "email"))}</label><input id="email" name="email" type="email" required autocomplete="email" maxlength="200">
<input type="text" name="hp" value="" tabindex="-1" autocomplete="off" hidden>
<label class="chk"><input type="checkbox" name="privacy" value="1" required> <span>${tr(lang, "privacy", { p: esc(env.PRIVACIDAD_URL || "https://www.ullswaterinvestments.com/privacy/") })}</span></label>
<button type="submit">${esc(tr(lang, "send"))}</button></form></section>`);
}
function companyPage(env, lang, user, msg = "", v = {}) {
  const opts = COUNTRIES.map(c => `<option value="${c}"${(v.pais || { es: "ES", it: "IT", pt: "PT" }[lang]) === c ? " selected" : ""}>${{ ES: "España", IT: "Italia", PT: "Portugal" }[c]}</option>`).join("");
  return html(env, lang, `<section><h1>${esc(tr(lang, "company_h"))}</h1><p>${esc(tr(lang, "company_p"))}</p>${msg}
<form method="post" action="/empresa"><input type="hidden" name="lang" value="${lang}">
<label for="nombre">${esc(tr(lang, "company"))}</label><input id="nombre" name="nombre" type="text" required maxlength="200" value="${esc(v.nombre || "")}">
<label for="pais">${esc(tr(lang, "country"))}</label><select id="pais" name="pais">${opts}</select>
<label for="nif">${esc(tr(lang, "nif"))}</label><input id="nif" name="nif" type="text" required maxlength="20" value="${esc(v.nif || "")}">
<label class="chk"><input type="checkbox" name="b2b" value="1" required> <span>${esc(tr(lang, "b2b"))}</span></label>
<button type="submit">${esc(tr(lang, "save"))}</button></form><p class="mute">${esc(user.email)}</p></section>`);
}

// ---------------------------------------------------------------- handlers: acceso
async function postEntrar(req, env, lang) {
  const f = await req.formData();
  lang = T[f.get("lang")] ? f.get("lang") : lang;
  const dest = safeDest(String(f.get("dest") || ""));
  if (f.get("hp")) return html(env, lang, `<section><h1>${esc(tr(lang, "sent_h"))}</h1><p>${esc(tr(lang, "sent_p", { m: LOGIN_MIN }))}</p></section>`);
  const email = String(f.get("email") || "").trim().toLowerCase();
  if (!EMAIL_RE.test(email) || email.length > 200 || f.get("privacy") !== "1") return loginPage(env, lang, `<p class="err">${esc(tr(lang, "missing"))}</p>`, dest);
  await schema(env);
  if (await overLimit(env, await ipKey(req), LIMITS.ip) || await overLimit(env, "em:" + (await sha256(email)).slice(0, 16), LIMITS.email))
    return loginPage(env, lang, `<p class="err">${esc(tr(lang, "rate"))}</p>`, dest);
  const t = now();
  const lead = await env.DB.prepare("SELECT id FROM ficha_leads WHERE email = ?1").bind(email).first().catch(() => null);
  await env.DB.prepare(`INSERT INTO cta_usuarios (email, created, lang, privacy_at, privacy_ver, lead) VALUES (?1, ?2, ?3, ?2, ?4, ?5)
    ON CONFLICT(email) DO UPDATE SET lang = ?3, privacy_at = ?2, privacy_ver = ?4, lead = COALESCE(lead, ?5)`).bind(email, t, lang, PRIVACY_VERSION, lead?.id ?? null).run();
  const u = await env.DB.prepare("SELECT id FROM cta_usuarios WHERE email = ?1").bind(email).first();
  const raw = rand();
  await env.DB.prepare("INSERT INTO cta_login (h, usuario, created, expires, dest) VALUES (?1, ?2, ?3, ?4, ?5)")
    .bind(await sha256(raw), u.id, t, t + LOGIN_MIN * 60, dest).run();
  const link = `${new URL(req.url).origin}/entrar/confirmar?t=${raw}&lang=${lang}`;
  const body = `<!doctype html><html><body style="margin:0;background:#f4f5f7;font-family:Arial,Helvetica,sans-serif;color:#1f2937">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border-radius:10px;overflow:hidden">
<tr><td style="background:#233567;padding:22px 28px;color:#ffffff;font-size:20px;font-weight:bold">Ullswater Investments</td></tr>
<tr><td style="padding:28px"><h1 style="font-size:20px;color:#233567;margin:0 0 18px">${esc(tr(lang, "mail_h"))}</h1>
<p style="margin:0 0 22px"><a href="${link}" style="display:inline-block;background:#c9a646;color:#ffffff;text-decoration:none;font-weight:bold;padding:13px 22px;border-radius:6px">${esc(tr(lang, "mail_b"))}</a></p>
<p style="font-size:12px;color:#6b7280;margin:0">${esc(tr(lang, "mail_n", { m: LOGIN_MIN }))}</p></td></tr>
<tr><td style="border-top:3px solid #c9a646;padding:16px 28px;font-size:11px;color:#6b7280">Ullswater Investments S.L. · Calle Ramírez de Arellano 17, 28043 Madrid</td></tr>
</table></td></tr></table></body></html>`;
  try { await env.CORREO.send({ to: email, subject: tr(lang, "mail_s"), html: body }); }
  catch (e) { console.log("login mail", e.message); }
  return html(env, lang, `<section><h1>${esc(tr(lang, "sent_h"))}</h1><p>${esc(tr(lang, "sent_p", { m: LOGIN_MIN }))}</p></section>`);
}
// GET muestra un botón (los filtros de correo que abren enlaces no gastan el enlace); POST lo consume y abre la sesión.
async function confirmar(req, env, lang) {
  const url = new URL(req.url);
  if (req.method === "GET") {
    const t = url.searchParams.get("t") || "";
    return html(env, lang, `<section><h1>${esc(tr(lang, "confirm_h"))}</h1><p>${esc(tr(lang, "confirm_p"))}</p>
<form method="post" action="/entrar/confirmar"><input type="hidden" name="t" value="${esc(t)}"><input type="hidden" name="lang" value="${lang}">
<button type="submit">${esc(tr(lang, "confirm_b"))}</button></form></section>`);
  }
  const f = await req.formData();
  const raw = String(f.get("t") || "");
  await schema(env);
  const row = raw && await env.DB.prepare("SELECT * FROM cta_login WHERE h = ?1").bind(await sha256(raw)).first();
  const t = now();
  if (!row || row.used || row.expires < t) return loginPage(env, lang, `<p class="err">${esc(tr(lang, "bad_link"))}</p>`);
  const used = await env.DB.prepare("UPDATE cta_login SET used = ?2 WHERE h = ?1 AND used IS NULL").bind(row.h, t).run();
  if (!used.meta?.changes) return loginPage(env, lang, `<p class="err">${esc(tr(lang, "bad_link"))}</p>`);
  const sess = rand();
  const disp = (await sha256((req.headers.get("User-Agent") || "") + "|" + (env.SESSION_KEY || ""))).slice(0, 12);
  await env.DB.batch([
    env.DB.prepare("INSERT INTO cta_sesiones (h, usuario, created, expires, last, disp) VALUES (?1, ?2, ?3, ?4, ?3, ?5)").bind(await sha256(sess), row.usuario, t, t + SESSION_DAYS * 86400, disp),
    env.DB.prepare("UPDATE cta_usuarios SET verified = COALESCE(verified, ?2), last_login = ?2 WHERE id = ?1").bind(row.usuario, t),
  ]);
  // Señal PQL: la cuenta se usa desde 3 o más dispositivos en 30 días.
  const u = await env.DB.prepare("SELECT empresa FROM cta_usuarios WHERE id = ?1").bind(row.usuario).first();
  if (u?.empresa) {
    const d = await env.DB.prepare(`SELECT COUNT(DISTINCT s.disp) AS n FROM cta_sesiones s JOIN cta_usuarios x ON x.id = s.usuario WHERE x.empresa = ?1 AND s.created > ?2`)
      .bind(u.empresa, t - 30 * 86400).first();
    const emp = await env.DB.prepare("SELECT * FROM cta_empresas WHERE id = ?1").bind(u.empresa).first();
    if ((d?.n || 0) >= 3 && emp) await pql(env, emp, "3 o más dispositivos en 30 días", 20, `disp:${emp.id}:${monthKey()}`);
  }
  return redirect(row.dest || `/?lang=${lang}`, { "Set-Cookie": sessionCookie(sess, SESSION_DAYS * 86400) });
}
async function salir(req, env) {
  const raw = cookie(req, "__Host-uw_s");
  if (raw) { await schema(env); await env.DB.prepare("DELETE FROM cta_sesiones WHERE h = ?1").bind(await sha256(raw)).run(); }
  return redirect("/", { "Set-Cookie": sessionCookie("", 0) });
}

// ---------------------------------------------------------------- handlers: empresa y panel
async function postEmpresa(req, env, lang, user) {
  const f = await req.formData();
  const v = { nombre: String(f.get("nombre") || "").trim().slice(0, 200), pais: String(f.get("pais") || ""), nif: String(f.get("nif") || "") };
  if (!v.nombre || !COUNTRIES.includes(v.pais) || f.get("b2b") !== "1") return companyPage(env, lang, user, `<p class="err">${esc(tr(lang, "missing"))}</p>`, v);
  const nif = nifValido(v.pais, v.nif);
  if (!nif) return companyPage(env, lang, user, `<p class="err">${esc(tr(lang, "nif_bad"))}</p>`, v);
  const vi = await vies(env, v.pais, nif);
  // Italia y Portugal: inversión del sujeto pasivo → el NIF-IVA debe ser válido en VIES. Si VIES no responde, se acepta y se revisa en el cron.
  if (v.pais !== "ES" && vi.estado === "no_valido") return companyPage(env, lang, user, `<p class="err">${esc(tr(lang, "nif_vies"))}</p>`, v);
  const t = now();
  const ins = await env.DB.prepare(`INSERT OR IGNORE INTO cta_empresas (nombre, pais, nif, vies, vies_nombre, created) VALUES (?1, ?2, ?3, ?4, ?5, ?6) RETURNING id`)
    .bind(v.nombre, v.pais, nif, vi.estado, vi.nombre || null, t).first();
  if (!ins) return companyPage(env, lang, user, `<p class="err">${esc(tr(lang, "nif_used"))}</p>`, v);
  await env.DB.prepare("UPDATE cta_usuarios SET empresa = ?2, rol = 'titular', b2b_at = ?3 WHERE id = ?1 AND empresa IS NULL").bind(user.id, ins.id, t).run();
  const emp = await env.DB.prepare("SELECT * FROM cta_empresas WHERE id = ?1").bind(ins.id).first();
  await enlazarSuscripcionAnterior(env, emp, user).catch(e => console.log("enlazar", e.message));
  return redirect(`/?lang=${lang}`);
}
async function panel(req, env, lang, user, emp) {
  await asegurarGratis(env, emp);
  const url = new URL(req.url);
  const ls = await lotes(env, emp.id);
  const total = ls.filter(l => !l.congelado).reduce((s, l) => s + l.saldo, 0);
  const { results: mv } = await env.DB.prepare("SELECT ts, tipo, cantidad, ref FROM cta_movimientos WHERE empresa = ?1 ORDER BY id DESC LIMIT 20").bind(emp.id).all();
  const chat = await env.DB.prepare("SELECT preguntas FROM cta_chat WHERE empresa = ?1 AND mes = ?2").bind(emp.id, monthKey()).first();
  const used = await packsDelMes(env, emp.id), activo = basicoActivo(emp);
  const msg = url.searchParams.get("pago") === "ok" ? `<p class="msg">${esc(tr(lang, "ok_paid"))}</p>` : url.searchParams.get("pago") === "cancelado" ? `<p class="msg">${esc(tr(lang, "cancelled"))}</p>`
    : url.searchParams.get("e") ? `<p class="err">${esc(tr(lang, url.searchParams.get("e")))}</p>` : "";
  const terms = env.CONDICIONES_URL ? `<label class="chk"><input type="checkbox" name="terms" value="1" required> <span>${tr(lang, "terms", { c: esc(env.CONDICIONES_URL) })}</span></label>` : "";
  const packs = Object.keys(PACK_PRICES).map(k => {
    const c = PRODUCTS[k].credits, ok = activo && used + c <= PACK_CAP;
    return `<form method="post" action="/comprar"><input type="hidden" name="producto" value="${k}"><input type="hidden" name="lang" value="${lang}">${ok ? terms : ""}
<button type="submit" class="sec"${ok ? "" : " disabled"}>${esc(tr(lang, "buy_pack", { c, p: PACK_PRICES[k] }))}</button></form>`;
  }).join("");
  const buy = emp.plan === "enterprise" ? "" : !activo
    ? `<form method="post" action="/comprar"><input type="hidden" name="producto" value="basico"><input type="hidden" name="lang" value="${lang}">${terms}<button type="submit">${esc(tr(lang, "buy_basico"))}</button></form>
<p class="mute">${esc(tr(lang, "pack_need"))}</p><div class="row">${packs}</div>`
    : `<div class="row">${packs}</div><p class="mute">${esc(tr(lang, "pack_cap", { u: used, c: PACK_CAP }))}</p>`;
  return html(env, lang, `${msg}<section><h1>${esc(emp.nombre)}</h1><p class="mute">${esc(tr(lang, "company_l"))}: ${esc(emp.pais)} ${esc(emp.nif)} · ${esc(tr(lang, "member"))}: ${esc(user.email)}</p>
<p>${esc(tr(lang, "plan"))}: <b>${esc(tr(lang, "plan_" + emp.plan))}</b>${emp.plan_estado && emp.plan !== "gratuito" ? ` <span class="mute">(${esc(emp.plan_estado)})</span>` : ""}</p>
<p class="mute">${esc(tr(lang, "balance"))}</p><p class="big">${total}</p>
<p class="mute">${ls.map(l => `${l.saldo} · ${esc(tr(lang, "t_" + l.tipo))} · ${l.congelado ? esc(tr(lang, "frozen")) : esc(tr(lang, "expires", { d: fmtDate(l.caduca, lang) }))}`).join("<br>")}</p>
${emp.plan === "basico" ? `<p class="mute">${esc(tr(lang, "chat_used", { n: chat?.preguntas || 0, q: BASICO_CHAT }))}</p>` : ""}
${buy}
${emp.stripe_customer ? `<form method="post" action="/portal"><input type="hidden" name="lang" value="${lang}"><button type="submit" class="sec">${esc(tr(lang, "portal"))}</button></form>` : ""}</section>
<section><h2>${esc(tr(lang, "cita"))}</h2><p>${esc(tr(lang, "cita_p"))}</p><form method="post" action="/cita"><input type="hidden" name="lang" value="${lang}"><button type="submit">${esc(tr(lang, "cita"))}</button></form></section>
<section><h2>${esc(tr(lang, "moves"))}</h2>${mv.length ? `<table>${mv.map(m => `<tr><td>${fmtDate(m.ts, lang)}</td><td>${esc(tr(lang, "t_" + m.tipo))}${m.tipo === "consumo_ficha" ? ` <span class="mute">${esc(m.ref)}</span>` : ""}</td><td class="n">${m.cantidad > 0 ? "+" : ""}${m.cantidad}</td></tr>`).join("")}</table>` : `<p class="mute">${esc(tr(lang, "none"))}</p>`}
<form method="post" action="/salir"><button type="submit" class="sec">${esc(tr(lang, "logout"))}</button></form></section>`);
}

// ---------------------------------------------------------------- handlers: compra y portal
async function comprar(req, env, lang, user, emp) {
  const f = await req.formData();
  const producto = String(f.get("producto") || ""), p = PRODUCTS[producto];
  if (!p) return redirect(`/?lang=${lang}`);
  if (env.CONDICIONES_URL && f.get("terms") !== "1") return redirect(`/?lang=${lang}&e=missing`);
  if (emp.plan === "enterprise") return redirect(`/?lang=${lang}`);
  if (p.mode === "subscription" && basicoActivo(emp)) return redirect(`/?lang=${lang}`);
  if (p.mode === "payment") {
    if (!basicoActivo(emp)) return redirect(`/?lang=${lang}&e=pack_need`);
    if (await packsDelMes(env, emp.id) + p.credits > PACK_CAP) {
      await pql(env, emp, "Llega al tope de 50 créditos extra", 40, `tope:${emp.id}:${monthKey()}`);
      return redirect(`/?lang=${lang}&e=pack_cap`);
    }
  }
  const price = (await prices(env))[p.lookup];
  if (!price) throw new Error("precio no configurado en Stripe: " + p.lookup);
  const customer = await stripeCustomer(env, emp, user);
  const origin = new URL(req.url).origin, t = now(), expires = t + 31 * 60;
  const params = {
    mode: p.mode, customer, client_reference_id: emp.id, locale: lang === "en" ? "en" : lang,
    line_items: { 0: { price, quantity: 1 } },
    success_url: `${origin}/?lang=${lang}&pago=ok`, cancel_url: `${origin}/?lang=${lang}&pago=cancelado`,
    automatic_tax: { enabled: (await taxActive(env)) ? "true" : "false" }, billing_address_collection: "required",
    customer_update: { address: "auto", name: "auto" }, tax_id_collection: { enabled: "true" },
    metadata: { empresa: emp.id, producto, usuario: user.id }, expires_at: expires,
  };
  if (p.mode === "subscription") params.subscription_data = { metadata: { empresa: emp.id } };
  else { params.invoice_creation = { enabled: "true", invoice_data: { metadata: { empresa: emp.id, producto } } }; params.payment_intent_data = { metadata: { empresa: emp.id, producto } }; }
  if (env.CHECKOUT_TERMS === "1") params.consent_collection = { terms_of_service: "required" };
  const s = await stripe(env, "POST", "/v1/checkout/sessions", params);
  await env.DB.prepare("INSERT INTO cta_checkouts (id, empresa, producto, creditos, created, expires) VALUES (?1, ?2, ?3, ?4, ?5, ?6)")
    .bind(s.id, emp.id, producto, p.credits || 0, t, expires).run();
  return redirect(s.url);
}
async function portal(req, env, lang, emp) {
  if (!emp.stripe_customer) return redirect(`/?lang=${lang}`);
  const s = await stripe(env, "POST", "/v1/billing_portal/sessions", { customer: emp.stripe_customer, return_url: `${new URL(req.url).origin}/?lang=${lang}`, locale: lang });
  return redirect(s.url);
}
async function cita(req, env, lang, emp) {
  await pql(env, emp, "Pide hablar con un consultor", 100, `cita:${emp.id}:${new Date().toISOString().slice(0, 10)}`);
  return redirect(env.CITA_URL || `https://www.ullswaterinvestments.com/${lang === "en" ? "en" : lang}/contacto/`);
}

// ---------------------------------------------------------------- handlers: ficha (1 crédito)
async function ficha(req, env, lang, user, emp) {
  const id = new URL(req.url).searchParams.get("id") || "";
  if (!id || id.length > 200) return redirect(`/?lang=${lang}&e=ficha_none`);
  if (!(await env.FICHAS.exists(id))) return redirect(`/?lang=${lang}&e=ficha_none`);
  if (await overLimit(env, "fi:" + emp.id, LIMITS.ficha)) return redirect(`/?lang=${lang}&e=rate`);
  await asegurarGratis(env, emp);
  const t = now();
  const prev = await env.DB.prepare(`SELECT m.id FROM cta_movimientos m WHERE m.empresa = ?1 AND m.tipo = 'consumo_ficha' AND m.ref = ?2 AND m.ts > ?3
    AND NOT EXISTS (SELECT 1 FROM cta_movimientos d WHERE d.ref = 'mov:' || m.id) LIMIT 1`).bind(emp.id, id, t - REDOWNLOAD_DAYS * 86400).first();
  let mov = null;
  if (!prev) {
    mov = await cargar(env, emp.id, "consumo_ficha", id, user.id);
    if (!mov) return redirect(`/?lang=${lang}&e=no_credit`);
  }
  let r;
  try { r = await env.FICHAS.get(id); } catch (e) { r = { error: e.message }; }
  if (!r || r.error) {
    if (mov) await devolver(env, mov, "entrega fallida: " + (r?.error || ""));
    return redirect(`/?lang=${lang}&e=ficha_err`);
  }
  return new Response(r.pdf, { headers: { "Content-Type": "application/pdf", "Content-Disposition": `attachment; filename="${r.name}"`, "Cache-Control": "private, no-store" } });
}

// ---------------------------------------------------------------- webhook de Stripe
function invoiceSub(inv) { return inv.subscription || inv.parent?.subscription_details?.subscription || inv.lines?.data?.[0]?.parent?.subscription_item_details?.subscription || null; }
async function empresaPor(env, { meta, customer, sub }) {
  if (meta && +meta > 0) { const e = await env.DB.prepare("SELECT * FROM cta_empresas WHERE id = ?1").bind(+meta).first(); if (e) return e; }
  if (sub) { const e = await env.DB.prepare("SELECT * FROM cta_empresas WHERE stripe_sub = ?1").bind(sub).first(); if (e) return e; }
  if (customer) return env.DB.prepare("SELECT * FROM cta_empresas WHERE stripe_customer = ?1").bind(customer).first();
  return null;
}
async function retirarLote(env, lote, motivo) {
  await env.DB.prepare(`INSERT INTO cta_movimientos (empresa, lote, ts, tipo, cantidad, ref, motivo)
    SELECT l.empresa, l.id, ?2, 'retirada', -s.saldo, l.origen, ?3 FROM cta_lotes l
    JOIN (SELECT lote, SUM(cantidad) AS saldo FROM cta_movimientos WHERE lote = ?1 GROUP BY lote) s ON s.lote = l.id WHERE l.id = ?1 AND s.saldo > 0`).bind(lote.id, now(), motivo).run();
  await env.DB.prepare("UPDATE cta_lotes SET congelado = 0 WHERE id = ?1").bind(lote.id).run();
}
async function webhook(req, env) {
  const body = await req.text();
  if (!env.STRIPE_WEBHOOK_SECRET || !(await verifyStripe(env.STRIPE_WEBHOOK_SECRET, req.headers.get("Stripe-Signature"), body))) return new Response("bad signature", { status: 400 });
  const ev = JSON.parse(body), o = ev.data?.object || {};
  await schema(env);
  if (await env.DB.prepare("SELECT 1 FROM cta_stripe_eventos WHERE id = ?1").bind(ev.id).first()) return new Response("duplicate", { status: 200 });
  let res = "ignorado";
  switch (ev.type) {
    case "checkout.session.completed":
    case "checkout.session.async_payment_succeeded": {
      const emp = await empresaPor(env, { meta: o.metadata?.empresa || o.client_reference_id, customer: o.customer });
      if (!emp) { res = "sin empresa"; break; }
      await env.DB.prepare("UPDATE cta_checkouts SET estado = 'pagada' WHERE id = ?1").bind(o.id).run();
      const prod = PRODUCTS[o.metadata?.producto];
      if (o.mode === "payment" && prod?.credits && o.payment_status === "paid") {
        await abonar(env, emp.id, "compra_pack", prod.credits, now() + PACK_DAYS * 86400, `checkout:${o.id}`, o.payment_intent || null);
        const n = await env.DB.prepare("SELECT COUNT(*) AS n FROM cta_lotes WHERE empresa = ?1 AND tipo = 'compra_pack' AND created > ?2").bind(emp.id, now() - 60 * 86400).first();
        if ((n?.n || 0) >= 2) await pql(env, emp, "Compra 2 o más packs en 60 días", 25, `packs2:${emp.id}:${monthKey()}`);
        if (await packsDelMes(env, emp.id) >= PACK_CAP) await pql(env, emp, "Llega al tope de 50 créditos extra", 40, `tope:${emp.id}:${monthKey()}`);
        res = "pack abonado";
      } else if (o.mode === "subscription" && o.subscription) {
        await env.DB.prepare("UPDATE cta_empresas SET stripe_sub = ?2, plan = 'basico', plan_estado = COALESCE(plan_estado, 'active'), stripe_customer = COALESCE(stripe_customer, ?3) WHERE id = ?1")
          .bind(emp.id, o.subscription, o.customer).run();
        res = "suscripción enlazada";
      }
      break;
    }
    case "checkout.session.expired":
      await env.DB.prepare("UPDATE cta_checkouts SET estado = 'caducada' WHERE id = ?1").bind(o.id).run(); res = "caducada"; break;
    case "invoice.paid": {
      const sub = invoiceSub(o);
      if (!sub) { res = "factura sin suscripción"; break; }
      const emp = await empresaPor(env, { meta: o.subscription_details?.metadata?.empresa || o.parent?.subscription_details?.metadata?.empresa, customer: o.customer, sub });
      if (!emp) { res = "sin empresa"; break; }
      const line = (o.lines?.data || []).find(l => l.period?.end) || {};
      const fin = line.period?.end || now() + 31 * 86400;
      await env.DB.prepare("UPDATE cta_empresas SET stripe_sub = COALESCE(stripe_sub, ?2), plan = 'basico', plan_estado = 'active', periodo_fin = ?3 WHERE id = ?1").bind(emp.id, sub, fin).run();
      // Si este periodo ya se abonó al enlazar un cliente del Payment Link anterior, no se abona dos veces.
      const migr = await env.DB.prepare("SELECT 1 FROM cta_lotes WHERE origen = ?1").bind(`migracion:${sub}:${fin}`).first();
      if (!migr) await abonar(env, emp.id, "cuota_mensual", BASICO_CREDITS, fin, `invoice:${o.id}`, o.payment_intent || null);
      res = "cuota abonada";
      break;
    }
    case "customer.subscription.created":
    case "customer.subscription.updated":
    case "customer.subscription.deleted": {
      const emp = await empresaPor(env, { meta: o.metadata?.empresa, customer: o.customer, sub: o.id });
      if (!emp) { res = "sin empresa"; break; }
      if (emp.stripe_sub && emp.stripe_sub !== o.id && ev.type !== "customer.subscription.created") { res = "otra suscripción"; break; }
      const fin = o.current_period_end || o.items?.data?.[0]?.current_period_end || null;
      const fuera = ev.type === "customer.subscription.deleted" || ["canceled", "incomplete_expired", "unpaid"].includes(o.status);
      await env.DB.prepare("UPDATE cta_empresas SET stripe_sub = ?2, plan = ?3, plan_estado = ?4, periodo_fin = COALESCE(?5, periodo_fin) WHERE id = ?1 AND plan != 'enterprise'")
        .bind(emp.id, o.id, fuera ? "gratuito" : "basico", o.status, fin).run();
      res = fuera ? "baja" : "estado " + o.status;
      break;
    }
    case "charge.dispute.created":
    case "charge.dispute.closed":
    case "charge.refunded": {
      const pi = o.payment_intent;
      const lote = pi && await env.DB.prepare("SELECT * FROM cta_lotes WHERE ref_pago = ?1").bind(pi).first();
      if (!lote) { res = "pago sin lote"; break; }
      if (ev.type === "charge.dispute.created") { await env.DB.prepare("UPDATE cta_lotes SET congelado = 1 WHERE id = ?1").bind(lote.id).run(); res = "congelado"; }
      else if (ev.type === "charge.dispute.closed" && o.status === "won") { await env.DB.prepare("UPDATE cta_lotes SET congelado = 0 WHERE id = ?1").bind(lote.id).run(); res = "descongelado"; }
      else if (ev.type === "charge.dispute.closed" && o.status === "lost") { await retirarLote(env, lote, "disputa perdida"); res = "retirado"; }
      else if (ev.type === "charge.refunded" && o.refunded) { await retirarLote(env, lote, "reembolso"); res = "retirado"; }
      break;
    }
  }
  await env.DB.prepare("INSERT OR IGNORE INTO cta_stripe_eventos (id, tipo, ts, resultado) VALUES (?1, ?2, ?3, ?4)").bind(ev.id, ev.type, now(), res).run();
  return new Response(res, { status: 200 });
}

// ---------------------------------------------------------------- administración (ADMIN_KEY)
async function admin(req, env, path) {
  const k = req.headers.get("X-Admin-Key") || "";
  if (!env.ADMIN_KEY || !safeEqual(k, env.ADMIN_KEY)) return new Response("forbidden", { status: 403 });
  await schema(env);
  const b = await req.json().catch(() => ({}));
  const emp = await env.DB.prepare("SELECT * FROM cta_empresas WHERE id = ?1").bind(+b.empresa || 0).first();
  if (!emp) return Response.json({ error: "empresa" }, { status: 404 });
  if (path === "/admin/ajuste") {
    const n = Math.trunc(+b.cantidad || 0), motivo = String(b.motivo || "").slice(0, 300);
    if (!n || !motivo) return Response.json({ error: "cantidad y motivo" }, { status: 400 });
    if (n > 0) await abonar(env, emp.id, "ajuste_manual", n, now() + (+b.dias || 365) * 86400, `ajuste:${rand(9)}`, null, motivo);
    else for (let i = 0; i < -n; i++) { if (!(await cargar(env, emp.id, "ajuste_manual", motivo, null))) break; }
    return Response.json({ ok: true, saldo: await saldo(env, emp.id) });
  }
  if (path === "/admin/plan") {
    if (!["enterprise", "gratuito"].includes(b.plan)) return Response.json({ error: "plan" }, { status: 400 });
    await env.DB.prepare("UPDATE cta_empresas SET plan = ?2, plan_estado = ?3 WHERE id = ?1").bind(emp.id, b.plan, b.plan === "enterprise" ? "contrato" : null).run();
    return Response.json({ ok: true });
  }
  if (path === "/admin/empresa") return Response.json({ empresa: emp, saldo: await saldo(env, emp.id), lotes: await lotes(env, emp.id), pql: await pqlPuntos(env, emp.id) });
  return new Response("not found", { status: 404 });
}

// ---------------------------------------------------------------- entrypoint para el chat (ullswater-ai, por service binding)
// Cuenta una pregunta de chat de una empresa. Básico: 150 al mes incluidas; después, y en los demás planes, cada bloque de 25
// preguntas gasta 1 crédito (se cobra al empezar el bloque). Devuelve { ok, restantes } u { ok: false, motivo: "sin_credito" }.
export class Cuentas extends WorkerEntrypoint {
  async preguntaChat(empresa) {
    const env = this.env; await schema(env);
    const emp = await env.DB.prepare("SELECT * FROM cta_empresas WHERE id = ?1").bind(+empresa).first();
    if (!emp) return { ok: false, motivo: "empresa" };
    if (emp.plan === "enterprise") return { ok: true };
    const mes = monthKey();
    const r = await env.DB.prepare(`INSERT INTO cta_chat (empresa, mes, preguntas) VALUES (?1, ?2, 1) ON CONFLICT(empresa, mes) DO UPDATE SET preguntas = preguntas + 1 RETURNING preguntas`)
      .bind(emp.id, mes).first();
    const n = r.preguntas, incl = basicoActivo(emp) ? BASICO_CHAT : 0;
    if (n <= incl) return { ok: true, incluidas: incl - n };
    if ((n - incl - 1) % CHAT_BLOCK === 0) {
      await asegurarGratis(env, emp);
      const mov = await cargar(env, emp.id, "consumo_chat", `${mes}:${n}`, null);
      if (!mov) { await env.DB.prepare("UPDATE cta_chat SET preguntas = preguntas - 1 WHERE empresa = ?1 AND mes = ?2").bind(emp.id, mes).run(); return { ok: false, motivo: "sin_credito" }; }
    }
    return { ok: true, bloque: CHAT_BLOCK - ((n - incl - 1) % CHAT_BLOCK) - 1 };
  }
  async saldo(empresa) { await schema(this.env); return saldo(this.env, +empresa); }
}

// ---------------------------------------------------------------- tarea diaria
async function diaria(env) {
  await schema(env);
  const t = now();
  // Caducidad: deja constancia en el libro mayor de los créditos que han caducado sin usarse.
  await env.DB.prepare(`INSERT INTO cta_movimientos (empresa, lote, ts, tipo, cantidad, ref)
    SELECT l.empresa, l.id, ?1, 'caducidad', -s.saldo, l.origen FROM cta_lotes l
    JOIN (SELECT lote, SUM(cantidad) AS saldo FROM cta_movimientos GROUP BY lote) s ON s.lote = l.id
    WHERE l.caduca <= ?1 AND s.saldo > 0`).bind(t).run();
  await env.DB.batch([
    env.DB.prepare("DELETE FROM cta_login WHERE created < ?1").bind(t - 7 * 86400),
    env.DB.prepare("DELETE FROM cta_sesiones WHERE expires < ?1").bind(t),
    env.DB.prepare("DELETE FROM cta_hits WHERE ts < ?1").bind(t - 2 * 86400),
    env.DB.prepare("UPDATE cta_checkouts SET estado = 'caducada' WHERE estado = 'abierta' AND expires < ?1").bind(t),
  ]);
  // NIF de Italia/Portugal que VIES no pudo comprobar al alta: se reintenta.
  const { results } = await env.DB.prepare("SELECT id, pais, nif FROM cta_empresas WHERE vies = 'no_disponible' LIMIT 20").all();
  for (const e of results) { const v = await vies(env, e.pais, e.nif); if (v.estado !== "no_disponible") await env.DB.prepare("UPDATE cta_empresas SET vies = ?2 WHERE id = ?1").bind(e.id, v.estado).run(); }
}

// ---------------------------------------------------------------- router
export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(diaria(env)); },
  async fetch(req, env) {
    const url = new URL(req.url), path = url.pathname;
    if (path === "/estilo.css") return new Response(CSS, { headers: { "Content-Type": "text/css; charset=utf-8", "Cache-Control": "public, max-age=3600" } });
    if (path === "/salud") return Response.json({ service: "ullswater-cuentas", ok: true, stripe: !!env.STRIPE_SECRET_KEY, webhook: !!env.STRIPE_WEBHOOK_SECRET, correo: !!env.CORREO, fichas: !!env.FICHAS,
      iva: env.STRIPE_SECRET_KEY ? await taxActive(env) : false, modo: String(env.STRIPE_SECRET_KEY || "").startsWith("sk_live") || String(env.STRIPE_SECRET_KEY || "").startsWith("rk_live") ? "produccion" : "prueba" });
    if (req.method === "OPTIONS") return json({}, req);
    const lang = pickLang(req, url);
    try {
      if (path === "/stripe/webhook" && req.method === "POST") return await webhook(req, env);
      if (path.startsWith("/admin/") && req.method === "POST") return await admin(req, env, path);
      if (req.method === "POST" && !sameOrigin(req)) return new Response("forbidden", { status: 403 });
      if (path === "/entrar" && req.method === "POST") return await postEntrar(req, env, lang);
      if (path === "/entrar/confirmar") return await confirmar(req, env, lang);
      if (path === "/salir" && req.method === "POST") return await salir(req, env);
      const user = await currentUser(req, env);
      if (path === "/api/estado") {
        if (!user) return json({ sesion: false }, req);
        const emp = await empresaDe(env, user);
        if (emp) await asegurarGratis(env, emp);
        return json({ sesion: true, empresa: !!emp, plan: emp?.plan || null, saldo: emp ? await saldo(env, emp.id) : 0 }, req);
      }
      if (!user) {
        if (path === "/ficha") return loginPage(env, lang, "", safeDest(path + url.search));
        return loginPage(env, lang, "", safeDest(url.searchParams.get("dest") || ""));
      }
      const emp = await empresaDe(env, user);
      if (path === "/empresa" && req.method === "POST" && !emp) return await postEmpresa(req, env, lang, user);
      if (!emp) return companyPage(env, lang, user);
      if (path === "/comprar" && req.method === "POST") return await comprar(req, env, lang, user, emp);
      if (path === "/portal" && req.method === "POST") return await portal(req, env, lang, emp);
      if (path === "/cita" && req.method === "POST") return await cita(req, env, lang, emp);
      if (path === "/ficha") return await ficha(req, env, lang, user, emp);
      return await panel(req, env, lang, user, emp);
    } catch (e) {
      console.log("error", path, e.message);
      return html(env, lang, `<section><p class="err">Error (${esc(path)}). <a href="/?lang=${lang}">←</a></p></section>`, 500);
    }
  },
};

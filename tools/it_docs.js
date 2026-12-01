// Download the public tender documents of Italian tenders from their e-procurement platform, with a real browser.
// node tools/it_docs.js <jobs.json> <out_dir>
//   jobs.json: [{"id": "...", "urls": ["https://platform/gara/123", ...]}]
//   writes <out_dir>/<id>/manifest.json + the files + page.txt (the text of the platform page itself)
// Rules (Emilio, 29-11-2026): only what anyone can see without an account. No login, no registration, no captcha,
// no tricks around blocks: if a platform refuses, the ficha is written from the official notice and links to the platform.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const [, , JOBS, OUT] = process.argv;
const jobs = JSON.parse(fs.readFileSync(JOBS, 'utf8'));
const MAX_FILES = 60, MAX_BYTES = 60e6, MAX_TOTAL = 300e6, PAR = +(process.env.IT_DOCS_PAR || 4);
const DOCLIKE = /\.(pdf|p7m|zip|rar|7z|docx?|xlsx?|odt|ods|rtf)(\b|$)|download|alleg|scarica|getdoc|attach|displayattach|documento|fileid|open\.php/i;
// site-wide papers, guides and forms nobody needs to understand the tender
const SKIP = /codice[ _-]?etico|i valori di|modello di organizzazione|privacy|cookie|manual|guida|istruzion|accessibil|231|politica|informativa|regolamento[ _-]?(albo|piattaforma)|norme[ _-]?tecniche|condizioni[ _-]?generali[ _-]?d.uso|verifica[ _-]?hash|faq\b|logo|brochure|carta[ _-]?dei[ _-]?servizi|bilancio|organigramma/i;
const RANK = [/disciplinar/i, /capitolat/i, /lettera[ _-]?(d.)?invito/i, /\bbando\b|avviso/i, /progett|relazione|tecnic|specific/i, /contratt|accordo/i, /criteri|offerta[ _-]?tecnica|griglia/i, /allegat/i];
const FORMS = /fac[ _-]?simile|modulo|modello|dichiaraz|dgue|istanza|domanda[ _-]?di|patto[ _-]?di[ _-]?integr|offerta[ _-]?economica|schema[ _-]?di[ _-]?offerta/i;
const SUBPAGE = /documentazion|documenti|allegati|atti di gara|dettaglio/i;
const EXPAND = /document|allegat|atti di gara|da compilare|da sottoscrivere/i;

const rank = (s) => { if (FORMS.test(s)) return 50; const i = RANK.findIndex(r => r.test(s)); return i < 0 ? 30 : i; };
// old Office files (.doc/.xls) start with the OLE signature D0 CF 11 E0; Word 2007+ / ODF are zips
const kind = (b, name = '') => b.slice(0, 4).toString('latin1') === '%PDF' ? 'pdf'
  : b.slice(0, 2).toString('latin1') === 'PK' ? (/\.(docx|xlsx|odt|ods|pptx)$/i.exec(name) || ['', 'zip'])[1].toLowerCase()
  : b.slice(0, 4).toString('hex') === 'd0cf11e0' ? (/\.xlsx?$/i.test(name) ? 'xls' : 'doc')
  : b.slice(0, 4).toString('latin1') === 'Rar!' ? 'rar' : b.slice(0, 2).toString('latin1') === '7z' ? '7z'
  : (b[0] === 0x30 && (b[1] & 0x80)) ? 'p7m' : /^MI[IG]/.test(b.slice(0, 4).toString('latin1')) ? 'p7m' : b.slice(0, 5).toString('latin1') === '{\\rtf' ? 'rtf' : null;
const wait = (ms) => new Promise(r => setTimeout(() => r(null), ms));

async function linksOf(page) {
  const out = [];
  for (const f of page.frames()) {
    try {
      out.push(...await f.$$eval('a[href]', els => els.map(e => [e.href, (e.innerText || e.title || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 160)])));
    } catch (e) { /* detached frame */ }
  }
  return out.filter(([h]) => /^https?:/.test(h));
}

// Some platforms (Consip / acquistinretepa) send the public documents to the page as base64 inside JSON
// ({"payload": {"nomeDocumento": "...pdf", "file": "JVBERi0..."}}): keep them as they arrive.
function listenJson(page, sink) {
  page.on('response', async r => {
    try {
      if (!/json/.test(r.headers()['content-type'] || '') || sink.length > 40) return;
      const j = await r.json();
      const walk = (o, d) => {
        if (!o || typeof o !== 'object' || d > 6) return;
        const f = o.file || o.content || o.contenuto || o.base64;
        const name = o.nomeDocumento || o.nomeFile || o.fileName || o.filename || o.name || '';
        if (typeof f === 'string' && f.length > 1000 && /^(JVBER|UEsDB|MI)/.test(f)) sink.push({ label: String(name), b64: f, url: r.url() });
        else Object.values(o).forEach(v => walk(v, d + 1));
      };
      walk(j, 0);
    } catch (e) { /* not JSON or body gone */ }
  });
}

async function open(ctx, url, sink) {
  const page = await ctx.newPage();
  if (sink) listenJson(page, sink);
  try {
    await page.goto(url, { timeout: 60000, waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
    await page.waitForTimeout(2500);
  } catch (e) { await page.close(); return null; }
  return page;
}

async function one(ctx, job) {
  const dir = path.join(OUT, job.id);
  fs.mkdirSync(dir, { recursive: true });
  const man = { id: job.id, pages: [], files: [], refused: [] };
  const cand = new Map(), clicked = [], inline = [];
  let text = '';
  const seen = new Set();
  const queue = (job.urls || []).filter(Boolean).map(u => [u, 0]);
  while (queue.length && man.pages.length < 5) {
    const [u, depth] = queue.shift();
    if (seen.has(u)) continue; seen.add(u);
    const page = await open(ctx, u, inline);
    if (!page) { man.refused.push(u); continue; }
    const body = await page.evaluate(() => document.body ? document.body.innerText : '').catch(() => '');
    const final = page.url();
    man.pages.push({ url: u, final, chars: body.length });
    if (/login|accedi|autentica|registra/i.test(final) && body.length < 3000) { man.refused.push(u); await page.close(); continue; }
    text += `\n\n=== ${final} ===\n` + body.slice(0, 120000);
    const host = new URL(final).host;
    const harvest = async () => {
      for (const [h, t] of await linksOf(page)) {
        const s = h + ' ' + t;
        if (DOCLIKE.test(s) && !SKIP.test(s) && !cand.has(h)) cand.set(h, { url: h, label: t, rank: rank(s) });
        else if (depth === 0 && SUBPAGE.test(t) && new URL(h).host === host && !seen.has(h) && !/login|registra/i.test(h)) queue.push([h, 1]);
      }
    };
    await harvest();
    // documents often sit in collapsed boxes or tabs (Consip «Documenti di gara»): open them, as long as the page stays put
    let moved = false;
    for (const f of page.frames()) {
      const els = await f.$$('button, [role=tab], a[href^="#"], a[href*="%("], [data-toggle], [data-bs-toggle], summary').catch(() => []);
      for (const el of els.slice(0, 60)) {
        const t = ((await el.innerText().catch(() => '')) || '').trim();
        if (t.length < 60 && EXPAND.test(t)) {
          await el.click({ timeout: 3000, noWaitAfter: true }).catch(() => {});
          await page.waitForTimeout(1200);
          if (page.url() !== final) { moved = true; break; }
        }
      }
      if (moved) break;
    }
    if (!moved) {
      await harvest();
      // documents behind a script click (Consip: ng-click="getDocument(…)"): click, keep the download or the window it opens
      for (const f of page.frames()) {
        const btns = await f.$$('[ng-click*="getDocument"], [data-ng-click*="getDocument"], [ng-click*="ownload"], [onclick*="ownload"], [onclick*="llegat"]').catch(() => []);
        for (const el of btns.slice(0, 25)) {
          const label = ((await el.innerText().catch(() => '')) || (await el.getAttribute('title').catch(() => '')) || '').trim().replace(/\s+/g, ' ').slice(0, 160);
          if (SKIP.test(label)) continue;
          const dl = page.waitForEvent('download', { timeout: 9000 }).catch(() => null);
          const pop = page.waitForEvent('popup', { timeout: 9000 }).catch(() => null);
          await el.click({ timeout: 3000, noWaitAfter: true }).catch(() => {});
          const got = await Promise.race([dl, pop, wait(9000)]);
          if (got && got.suggestedFilename) {
            const p = await got.path().catch(() => null);
            if (p) clicked.push({ label: got.suggestedFilename() || label, path: p, url: got.url() });
          } else if (got && got.url) {
            await got.waitForLoadState('domcontentloaded', { timeout: 10000 }).catch(() => {});
            const pu = got.url();
            if (/^https?:/.test(pu) && !cand.has(pu)) cand.set(pu, { url: pu, label, rank: rank(label) });
            await got.close().catch(() => {});
          }
          if (page.url() !== final) break;
        }
      }
    }
    await page.close();
  }
  fs.writeFileSync(path.join(dir, 'page.txt'), text);
  const list = [...cand.values()].sort((a, b) => a.rank - b.rank).slice(0, 150);
  let total = 0, n = 0;
  const keep = (b, name, label, url) => {
    const k = kind(b, name || label || '');
    if (!k || b.length > MAX_BYTES || b.length < 800) return;
    const file = `${String(++n).padStart(2, '0')}.${k}`;
    fs.writeFileSync(path.join(dir, file), b);
    total += b.length;
    man.files.push({ file, name: (name || '').trim().slice(0, 200), label, url, bytes: b.length, kind: k });
  };
  for (const c of list) {
    if (man.files.length >= MAX_FILES || total > MAX_TOTAL) break;
    try {
      const r = await ctx.request.get(c.url, { timeout: 90000, maxRedirects: 5 });
      if (!r.ok()) continue;
      const b = await r.body();
      const disp = r.headers()['content-disposition'] || '';
      let name = (disp.match(/filename\*?=(?:UTF-8'')?"?([^";]+)/i) || [])[1] || c.label || decodeURIComponent(new URL(c.url).pathname.split('/').pop() || '');
      try { name = decodeURIComponent(name); } catch (e) { /* keep */ }
      keep(b, name, c.label, c.url);
    } catch (e) { /* timeout or refused: skip */ }
  }
  for (const c of clicked) {
    if (man.files.length >= MAX_FILES || total > MAX_TOTAL) break;
    keep(fs.readFileSync(c.path), c.label, c.label, c.url);
  }
  inline.sort((a, b) => rank(a.label) - rank(b.label));
  const names = new Set(man.files.map(x => x.name));
  for (const c of inline) {
    if (man.files.length >= MAX_FILES || total > MAX_TOTAL) break;
    if (SKIP.test(c.label) || names.has(c.label)) continue;
    names.add(c.label);
    keep(Buffer.from(c.b64, 'base64'), c.label, c.label, c.url);
  }
  fs.writeFileSync(path.join(dir, 'manifest.json'), JSON.stringify(man, null, 1));
  console.log(job.id, 'pages', man.pages.length, 'files', man.files.length, 'refused', man.refused.length);
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ locale: 'it-IT', acceptDownloads: true,
    userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36' });
  let i = 0;
  await Promise.all(Array.from({ length: PAR }, async () => {
    while (i < jobs.length) {
      const job = jobs[i++];
      try { await Promise.race([one(ctx, job), new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 8 * 60000))]); }
      catch (e) { console.log(job.id, 'error', e.message); }
    }
  }));
  await browser.close();
})();

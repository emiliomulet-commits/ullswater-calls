// Prueba con Chrome real de /cascade-board/ publicado: ventana del asesor, descargas en Word y PDF, y vídeos.
// Uso: npm i --no-save playwright-core && node qa/web_cascade.js   (hace una pregunta real al asesor)
const { chromium } = require('playwright-core'), fs = require('fs');
const U = 'https://calls.ullswaterinvestments.com/cascade-board/', S = 'qa/salida/';
let mal = 0; const ok = (n, v, d = '') => { if (!v) mal++; console.log(v ? 'bien ' : 'FALLO', n, d); };
(async () => {
  fs.mkdirSync(S, { recursive: true });
  const b = await chromium.launch({ channel: 'chrome', args: ['--autoplay-policy=user-gesture-required'] }), er = [];
  const c = await b.newContext({ viewport: { width: 1280, height: 900 }, acceptDownloads: true, locale: 'es-ES' });
  await c.addInitScript(() => { window.print = () => { window.__p = document.title; }; });
  const p = await c.newPage(); p.on('pageerror', e => er.push(e.message));
  const baja = async (sel, f) => { const [d] = await Promise.all([p.waitForEvent('download', { timeout: 20000 }), p.click(sel)]); await d.saveAs(S + f); return [d.suggestedFilename(), fs.statSync(S + f).size, fs.readFileSync(S + f).subarray(0, 2).toString()]; };
  await p.goto(U + '#ficha-coppilot'); await p.waitForSelector('[data-doc=word]');
  let r = await baja('[data-doc=word]', 'ficha.docx'); ok('ficha en Word', r[2] === 'PK' && r[1] > 5000, r.join(' '));
  await p.click('[data-doc=pdf]'); await p.waitForTimeout(500); ok('ficha en PDF', await p.evaluate(() => !!window.__p), await p.evaluate(() => window.__p)); await p.evaluate(() => dispatchEvent(new Event('afterprint')));
  await p.waitForSelector('#uaa-b', { timeout: 20000 }); await p.click('#uaa-b'); ok('se abre el asesor', await p.locator('#uaa-p').isVisible());
  await p.screenshot({ path: S + 'asesor.png' });
  const caja = () => p.locator('#uaa-p').boundingBox(), q0 = await caja();
  await p.mouse.move(q0.x + 90, q0.y + 16); await p.mouse.down(); await p.mouse.move(q0.x - 300, q0.y + 40, { steps: 8 }); await p.mouse.up(); const q1 = await caja(); ok('mover', q0.x - q1.x > 200, `${q0.x} a ${q1.x}`);
  await p.click('#uaa-mn'); ok('minimizar', (await caja()).height < 150, (await caja()).height); await p.click('#uaa-mn');
  await p.click('#uaa-mx'); ok('maximizar', (await caja()).width > q0.width * 1.5, (await caja()).width); await p.click('#uaa-mx');
  await p.fill('#uaa-i', 'Cree un análisis breve de esta convocatoria, en formato documento, de unas 500 palabras.'); await p.press('#uaa-i', 'Enter');
  await p.waitForSelector('.uaa-doc', { timeout: 120000 }).catch(() => {}); ok('respuesta con botones de descarga', await p.locator('.uaa-doc').count() === 1); await p.screenshot({ path: S + 'respuesta.png' });
  if (await p.locator('.uaa-doc').count()) {
    r = await baja('.uaa-doc button >> nth=0', 'asesor.docx'); ok('respuesta en Word', r[2] === 'PK' && r[1] > 3000, r.join(' '));
    await p.evaluate(() => { window.__p = ''; }); await p.click('.uaa-doc button >> nth=1'); await p.waitForTimeout(500); ok('respuesta en PDF', await p.evaluate(() => !!window.__p), await p.evaluate(() => window.__p)); await p.evaluate(() => dispatchEvent(new Event('afterprint')));
  }
  await p.click('#uaa-x'); ok('cerrar', !await p.locator('#uaa-p').isVisible());
  await p.reload(); await p.waitForSelector('#uaa-b'); await p.click('#uaa-b'); ok('recuerda la conversación al recargar', await p.locator('#uaa-m .msg.me').count() > 0); await p.click('#uaa-x');
  // vídeos reales
  await p.goto(U + '#convocatorias'); await p.waitForSelector('.vb'); console.log('filas con PLAY:', await p.locator('.vb').count());
  await p.locator('.vb').first().click(); await p.waitForFunction(() => document.querySelector('dialog video')?.currentTime > 1, null, { timeout: 40000 }).catch(() => {});
  ok('vídeo desde la lista', await p.evaluate(() => document.querySelector('dialog video')?.currentTime > 1)); await p.screenshot({ path: S + 'video.png' }); await p.keyboard.press('Escape');
  await p.goto(U + '#ficha-ai4govx'); await p.waitForSelector('.vid .play'); await p.screenshot({ path: S + 'marca.png' }); await p.click('.vid .play'); await p.waitForFunction(() => document.querySelector('.vid video').currentTime > 1, null, { timeout: 40000 }).catch(() => {});
  ok('vídeo desde la marca de agua', await p.evaluate(() => document.querySelector('.vid video').currentTime > 1));
  const m = await (await b.newContext({ viewport: { width: 375, height: 760 } })).newPage(); m.on('pageerror', e => er.push('móvil ' + e.message));
  await m.goto(U + '#ficha-coppilot'); await m.waitForSelector('#uaa-b'); await m.click('#uaa-b'); await m.waitForTimeout(400); const k = await m.locator('#uaa-p').boundingBox(); ok('asesor en móvil', k.x >= 0 && k.x + k.width <= 376 && k.y >= 0, JSON.stringify(k)); await m.screenshot({ path: S + 'movil.png' });
  ok('sin errores de la página', !er.length, er.join(' | ')); await b.close(); process.exit(mal ? 1 : 0);
})().catch(e => { console.log('FALLO', e.message); process.exit(1); });

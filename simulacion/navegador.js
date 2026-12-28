// La pantalla real, con las dos semanas de reportes: cuánto tarda, si hay errores y cuánto tarda en verse un reporte nuevo.
// Lo llama correr.py:  node navegador.js http://127.0.0.1:9550 token clave carpeta
const { chromium } = require('playwright');
(async () => {
  const [url, token, clave, dir] = process.argv.slice(2), out = { errores: [] };
  const b = await chromium.launch();
  const nueva = async (ancho, alto) => {
    const cx = await b.newContext({ viewport: { width: ancho, height: alto } });
    const p = await cx.newPage();
    p.on('pageerror', e => out.errores.push(String(e)));
    p.on('console', m => m.type() === 'error' && out.errores.push(m.text()));
    await p.request.post(url + '/api/sesion', { data: { usuario: 'coord', clave } });
    return p;
  };
  const p = await nueva(1366, 768);
  const contar = async sel => { try { await p.waitForFunction(s => document.querySelectorAll(s).length > 5, sel, { timeout: 15000 }); } catch { out.errores.push('no cargó ' + p.url()); } };
  let t = Date.now();
  await p.goto(url + '/');
  await p.waitForFunction(() => document.body.innerText.includes('Urgentes ahora'), null, { timeout: 15000 });
  out.inicio_ms = Date.now() - t;
  await p.waitForTimeout(900);
  await p.screenshot({ path: dir + '/pantalla.png' });
  t = Date.now();
  await p.goto(url + '/hoja');
  await contar('tbody tr');
  out.hoja_ms = Date.now() - t;
  await p.waitForTimeout(900);
  await p.screenshot({ path: dir + '/hoja.png' });
  const verse = async veces => {
    const esperas = [];
    for (let i = 0; i < veces; i++) {
      const marca = `marca${Date.now()}`;
      t = Date.now();
      await p.request.post(url + '/api/mensajes', { headers: { 'X-Token': token }, data: { texto: `${marca} falta garrafón`, canal: 'Correo' } });
      try {
        await p.waitForFunction(m => document.body.innerText.includes(m), marca, { timeout: 7000, polling: 50 });
        esperas.push(Date.now() - t);
      } catch { esperas.push(null); }
      await p.waitForTimeout(700);
    }
    return esperas;
  };
  out.verse_al_abrir_ms = await verse(1);               // tal como abre la pantalla
  await p.locator('button', { hasText: /Todos\s*\d+ reportes/ }).first().click();
  await p.waitForTimeout(800);
  out.verse_en_todos_ms = await verse(6);
  const c = await nueva(390, 844);
  t = Date.now();
  await c.goto(url + '/');
  await c.waitForTimeout(2500);
  out.celular_se_sale = await c.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  await c.screenshot({ path: dir + '/celular.png' });
  console.log(JSON.stringify(out));
  await b.close();
})();

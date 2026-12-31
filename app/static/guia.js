"use strict";
/* Guía de la primera vez: oscurece la pantalla y señala el botón de verdad, un paso a la vez.
   Mientras está abierta no se mueve nada más (ver refrescar() en ui.js). */
window.Guia = (() => {
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches, alcance = document.querySelector(".app");
  let caja = null, pasos = [], i = 0, alCerrar = null;
  const visible = s => [...document.querySelectorAll(s)].find(e => e.getClientRects().length);
  function colocar() {
    if (!caja) return;
    const h = caja.querySelector(".guia-hueco"), t = caja.querySelector(".guia-carta"), el = visible(pasos[i].en), W = innerWidth, H = innerHeight;
    if (!el) { h.style.cssText = `left:50%;top:50%;width:0;height:0`; t.style.left = (W - t.offsetWidth) / 2 + "px"; t.style.top = (H - t.offsetHeight) / 2 + "px"; return; }
    const r = DOMRect.fromRect(el.getBoundingClientRect()), ult = pasos[i].hasta && el.querySelector(pasos[i].hasta), m = 6;
    if (ult) r.height = ult.getBoundingClientRect().bottom - r.top;                // de una lista larga basta señalar el primero
    const aba = Math.min(r.bottom, H - 8), arr = Math.max(r.top, 8);
    h.style.cssText = `left:${r.left - m}px;top:${arr - m}px;width:${r.width + 2 * m}px;height:${aba - arr + 2 * m}px`;
    const w = t.offsetWidth, a = t.offsetHeight, tope = (v, max) => Math.max(12, Math.min(v, max - 12));
    let x = r.left + r.width / 2 - w / 2, y = aba + 20;
    if (r.width < 320 && r.left < W / 3 && r.right + w + 40 < W) { x = r.right + 22; y = r.top - 10; }          // botones del menú: a un lado
    else if (y + a > H - 12) y = arr - a - 20 > 12 ? arr - a - 20 : H - a - 12;
    t.style.left = tope(x, W - w) + "px"; t.style.top = tope(y, H - a) + "px";
  }
  function pintar() {
    const p = pasos[i], fin = i === pasos.length - 1, t = caja.querySelector(".guia-carta");
    t.innerHTML = `<p class="guia-n">${i + 1} de ${pasos.length}</p><h2 id="guiaT">${p.titulo}</h2><p id="guiaP">${p.texto}</p>${p.extra || ""}
      <div class="pie">${fin ? "" : `<button type="button" class="btn texto" data-g="fin">Saltar</button>`}<button type="button" class="btn pri" data-g="sig">${fin ? "Entendido" : "Siguiente"}</button></div>`;
    visible(p.en)?.scrollIntoView({block: p.hasta ? "start" : "center"});
    colocar(); t.querySelector("[data-g=sig]").focus({preventScroll: true});
  }
  function cerrar() {
    if (!caja) return;
    caja.remove(); caja = null; alcance.inert = false; removeEventListener("resize", colocar); alCerrar?.();
  }
  function abrir(lista, fin) {
    if (caja) return;
    pasos = lista; i = 0; alCerrar = fin;
    caja = document.createElement("div"); caja.className = "guia" + (quieto ? " guia-q" : "");
    caja.innerHTML = `<div class="guia-hueco"></div><section class="guia-carta" role="dialog" aria-modal="true" aria-labelledby="guiaT" aria-describedby="guiaP"></section>`;
    document.body.append(caja); alcance.inert = true;
    caja.addEventListener("click", e => { const g = e.target.closest("[data-g]")?.dataset.g; if (g === "fin" || (g && i === pasos.length - 1)) cerrar(); else if (g) { i++; pintar(); } });
    caja.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Escape") cerrar(); });
    addEventListener("resize", colocar); pintar();
  }
  return {abrir, activa: () => !!caja};
})();

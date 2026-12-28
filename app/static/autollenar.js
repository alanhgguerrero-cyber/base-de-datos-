"use strict";
/* Campo que se completa solo: se escribe el principio y Tab pone el resto.
   Lo usan la lista (/hoja), el detalle, el formulario y la pantalla sencilla.

   Autollenar.poner(input, {
     ops: () => ["…"],          opciones, en orden
     valor: "…",                lo que tiene ahora
     fin: (v, tecla) => …,      v = lo elegido, o null si no cambió · tecla: Tab, Shift+Tab, Enter, Ctrl+Enter, Escape, clic, salir
     crear: async texto => v,   (opcional) permite agregar lo que no está en la lista
     lista: "áreas",            (opcional) nombre de la lista, para «Agregar … a áreas»
     libre: true,               (opcional) acepta cualquier texto; las opciones solo son sugerencias
     celda: true,               (opcional) está en la cuadrícula: ella decide a dónde ir después de Tab o Enter
   }) */
const Autollenar = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const plano = s => String(s ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const palabras = s => plano(s).split(/[^a-z0-9]+/).filter(Boolean);
  const limpio = s => plano(s).trim().replace(/\s+/g, " ");

  function errores(a, b) {                        // letras cambiadas, de más, de menos o volteadas
    let ant = [], fila = Array.from({length: b.length + 1}, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const nueva = [i];
      for (let j = 1; j <= b.length; j++) {
        nueva[j] = Math.min(fila[j] + 1, nueva[j - 1] + 1, fila[j - 1] + (a[i - 1] !== b[j - 1]));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) nueva[j] = Math.min(nueva[j], ant[j - 2] + 1);
      }
      ant = fila; fila = nueva;
    }
    return fila[b.length];
  }
  function nivel(op, n, ps) {                     // 1 es la mejor coincidencia; 0 es que no coincide
    const o = limpio(op), po = palabras(op);
    if (o.startsWith(n)) return 1;
    if (ps.length && ps.every(p => po.some(x => x.startsWith(p)))) return 2;            // «central», «expl h»
    if (n.length > 1 && po.length > 1 && po.map(x => x[0]).join("").startsWith(n)) return 3;    // iniciales: «fg»
    if (n.length > 2 && o.includes(n)) return 4;
    // con faltas: «mantenimeinto». Palabra por palabra, y las cortas exactas: «Salón 2» no es «Salón 1»
    const parecida = p => { const max = p.length > 7 ? 2 : p.length > 3 ? 1 : 0; return po.some(x => x.startsWith(p) || max && [0, 1, -1].some(d => x.length >= p.length + d && errores(p, x.slice(0, p.length + d)) <= max)); };
    return ps.some(p => p.length > 3) && ps.every(parecida) ? 5 : 0;
  }
  function buscar(ops, q) {                       // → [{v, x: nivel}], lo más parecido primero
    const n = limpio(q), ps = palabras(q);
    if (!n) return ops.map(v => ({v}));
    return ops.map((v, i) => ({v, i, x: nivel(v, n, ps)})).filter(o => o.x).sort((a, b) => a.x - b.x || a.i - b.i);
  }

  let A = null;                                   // el campo que se está llenando: {inp, cfg, pop, vis, i, escrito, movio}
  const CFGS = new WeakMap();
  const mouse = matchMedia("(pointer:fine)");

  function pintar() {
    const {inp, cfg, pop} = A, q = A.escrito ? inp.value : "", res = buscar(cfg.ops(), q).slice(0, 80), hallados = res.map(o => o.v);
    const exacto = hallados.find(v => limpio(v) === limpio(q));
    A.vis = res.map(o => ({v: o.v, duda: o.x === 5}));
    if (cfg.crear && q.trim() && !exacto) A.vis.push({crear: q.trim().replace(/\s+/g, " ")});
    if (!A.movio) A.i = cfg.libre ? -1 : !A.escrito ? A.vis.findIndex(o => o.v === cfg.valor) : exacto ? hallados.indexOf(exacto) : 0;
    A.i = Math.min(A.i, A.vis.length - 1);
    // lo que falta por escribir, en gris dentro del campo
    const sug = A.movio ? A.vis[A.i]?.v : hallados[0];
    A.sug = A.escrito && q && sug && plano(sug).startsWith(plano(q)) && plano(sug).length === sug.length ? sug : null;
    if (A.sug && !A.movio && !exacto && !cfg.libre) A.i = 0;
    A.fan.innerHTML = A.sug && A.sug.length > q.length ? `<i>${esc(q)}</i>${esc(A.sug.slice(q.length))}` : "";
    const tecla = '<kbd>Tab</kbd>';
    pop.innerHTML = A.vis.map((o, i) => `<div class="au-op${i === A.i ? " act" : ""}${o.crear ? " au-mas" : ""}" role="option" id="au-${i}" data-i="${i}" aria-selected="${i === A.i}">`
        + (o.crear ? `<span><b>+</b> Agregar «${esc(o.crear)}»${cfg.lista ? ` a ${cfg.lista}` : ""}</span>${i === A.i ? "<kbd>Enter</kbd>" : ""}`
          : `<span>${o.duda ? "<small>¿Quisiste decir</small> " : ""}${esc(o.v)}${o.duda ? "<small>?</small>" : ""}</span>${i === A.i && (A.escrito || A.movio) || cfg.libre && o.v === A.sug ? tecla : o.v === cfg.valor ? "<small>actual</small>" : ""}`) + "</div>").join("")
      || (cfg.libre ? "" : `<div class="au-nada">No está en la lista</div>`);
    if (mouse.matches && pop.innerHTML && !A.escrito && !A.movio) pop.innerHTML += `<div class="au-pie">Escribe las primeras letras y pulsa <kbd>Tab</kbd></div>`;
    pop.hidden = !pop.innerHTML;
    inp.setAttribute("aria-expanded", !pop.hidden);
    A.i >= 0 ? inp.setAttribute("aria-activedescendant", "au-" + A.i) : inp.removeAttribute("aria-activedescendant");
    pop.querySelector(".act")?.scrollIntoView({block: "nearest"});
    colocar();
  }
  function colocar() {
    if (!A || A.pop.hidden) return;
    const r = A.inp.getBoundingClientRect(), p = A.pop, alto = visualViewport?.height || innerHeight;
    if (r.bottom < 0 || r.top > alto) return;
    p.style.minWidth = Math.max(210, r.width) + "px";
    const abajo = alto - r.bottom - 10, arriba = r.top - 10, sube = abajo < Math.min(p.scrollHeight, 230) && arriba > abajo;
    p.style.maxHeight = Math.max(90, Math.min(410, sube ? arriba : abajo)) + "px";
    p.style.left = Math.max(8, Math.min(r.left, innerWidth - p.offsetWidth - 8)) + "px";
    p.style.top = (sube ? r.top - p.offsetHeight - 3 : r.bottom + 3) + "px";
  }
  addEventListener("scroll", e => { if (A && !A.pop.contains(e.target)) colocar(); }, true);
  addEventListener("resize", colocar);
  window.visualViewport?.addEventListener("resize", colocar);

  function abrir(inp, escrito = false) {
    if (A?.inp === inp) return;
    soltar();
    const pop = document.createElement("div");
    pop.className = "au-pop"; pop.id = "au-lista"; pop.setAttribute("role", "listbox");
    pop.addEventListener("mousedown", e => {      // mousedown: antes de que el campo pierda el foco
      e.preventDefault();
      const o = e.target.closest("[data-i]"); if (!o || !A) return;
      A.i = +o.dataset.i; A.movio = true; resolver("clic");
    });
    (inp.closest("dialog") || document.body).append(pop);
    const fan = inp.previousElementSibling, st = getComputedStyle(inp);
    for (const k of ["font", "letterSpacing", "paddingLeft", "borderLeftWidth"]) fan.style[k] = st[k];
    A = {inp, cfg: CFGS.get(inp), pop, fan, vis: [], i: 0, escrito, movio: false};
    pintar();
  }
  function soltar() {                             // cierra sin guardar ni avisar
    if (!A) return;
    A.pop.remove(); A.fan.innerHTML = "";
    A.inp.setAttribute("aria-expanded", "false"); A.inp.removeAttribute("aria-activedescendant");
    A = null;
  }
  function terminar(inp, cfg, v, tecla) {
    const cambio = v != null && v !== cfg.valor;
    if (cambio) cfg.valor = v;
    inp.value = cfg.valor;
    cfg.fin(cambio ? v : null, tecla);
  }
  function resolver(tecla) {                      // false: todavía no se puede salir del campo
    const {inp, cfg, vis, i, escrito, movio, sug} = A, o = vis[i], q = inp.value;
    let v = null;
    if (cfg.libre) v = movio && o ? o.v : tecla.endsWith("Tab") && sug ? sug : escrito ? q.trim() : null;
    else if (tecla === "salir") v = escrito && q.trim() ? salida(vis, q) : null;
    else if (o?.crear && (movio || !tecla.endsWith("Tab"))) {
      soltar();
      Promise.resolve(cfg.crear(o.crear)).catch(() => null).then(n => terminar(inp, cfg, n, tecla));
      return true;
    } else if (o?.crear || (!o && escrito && q.trim())) {      // Tab nunca agrega por accidente algo mal escrito
      A.pop.classList.remove("aviso"); void A.pop.offsetWidth; A.pop.classList.add("aviso");
      return false;
    } else if (movio || (escrito && q.trim())) v = o?.v ?? null;
    soltar(); terminar(inp, cfg, v, tecla);
    return true;
  }
  function salida(vis, q) {                       // clic en otro lado: solo se acepta si no hay duda de cuál era
    const xs = vis.filter(o => o.v), n = limpio(q);
    return (xs.find(o => limpio(o.v) === n) || (xs.length === 1 && limpio(xs[0].v).startsWith(n) ? xs[0] : null))?.v ?? null;
  }

  function poner(inp, cfg) {
    CFGS.set(inp, cfg);
    if (!inp.parentElement?.classList.contains("au")) {
      const caja = document.createElement("span"); caja.className = "au";
      inp.replaceWith(caja); caja.innerHTML = '<span class="au-fan" aria-hidden="true"></span>'; caja.append(inp);
    }
    inp.type = "text"; inp.autocomplete = "off"; inp.spellcheck = false;
    inp.setAttribute("autocapitalize", "off");
    for (const [k, v] of [["role", "combobox"], ["aria-autocomplete", "both"], ["aria-expanded", "false"], ["aria-controls", "au-lista"]]) inp.setAttribute(k, v);
    inp.value = cfg.valor ??= "";
    let recien = false;                           // el primer clic elige todo el texto; el segundo ya pone el cursor
    const mia = () => A?.inp === inp;
    inp.addEventListener("focus", () => { if (inp._callado) { inp._callado = false; return; } if (!cfg.celda) { recien = true; inp.select(); abrir(inp); } });
    inp.addEventListener("click", () => { abrir(inp); if (recien && !A.escrito) inp.select(); recien = false; });
    inp.addEventListener("input", () => { if (!mia()) abrir(inp, true); A.escrito = true; A.movio = false; A.i = 0; pintar(); });
    inp.addEventListener("blur", () => { if (mia() && inp.isConnected) resolver("salir"); });
    inp.addEventListener("keydown", e => {
      if (cfg.celda) e.stopPropagation();
      if (e.isComposing) return;
      const k = e.key, ctrl = e.ctrlKey || e.metaKey;
      if (k === "ArrowDown" || k === "ArrowUp") {
        e.preventDefault();
        if (!mia()) return abrir(inp);
        const n = A.vis.length; if (!n) return;
        A.i = A.i < 0 ? (k === "ArrowDown" ? 0 : n - 1) : (A.i + (k === "ArrowDown" ? 1 : -1) + n) % n;
        A.movio = true; pintar();
      } else if (!mia()) return;
      else if (k === "ArrowRight" && A.sug && A.sug !== inp.value && inp.selectionStart === inp.value.length) { e.preventDefault(); inp.value = A.sug; A.movio = false; pintar(); }
      else if (k === "Escape") { e.preventDefault(); e.stopPropagation(); soltar(); terminar(inp, cfg, null, "Escape"); }
      else if (k === "Enter") { e.preventDefault(); resolver(ctrl ? "Ctrl+Enter" : e.shiftKey ? "Shift+Enter" : "Enter"); }
      else if (k === "Tab" && (!resolver(e.shiftKey ? "Shift+Tab" : "Tab") || cfg.celda)) e.preventDefault();
    });
  }

  // ---------- agregar una opción a las listas del equipo ----------
  const LISTAS = {tipo: "tipos", area: "áreas", persona: "personas"};
  function preguntarBandeja(valor, buckets) {
    return new Promise(res => {
      const d = document.createElement("dialog"); d.className = "au-d";
      d.innerHTML = `<form method="dialog"><h2>Nuevo tipo: «${esc(valor)}»</h2><p>¿Quién lo atiende? Los reportes de este tipo irán a esa bandeja.</p>
        <div class="au-ban">${buckets.filter(b => b.id !== "urgente").map(b => `<label><input type="radio" name="b" value="${b.id}" required><span><b>${esc(b.nombre)}</b><small>${esc(b.descripcion)}</small></span></label>`).join("")}</div>
        <div class="au-acc"><button value="no" formnovalidate>Cancelar</button><button value="si" class="prim">Agregar tipo</button></div></form>`;
      document.body.append(d); d.showModal(); d.querySelector("input").focus();
      d.addEventListener("close", () => { res(d.returnValue === "si" ? d.querySelector("input:checked")?.value || "" : ""); d.remove(); });
    });
  }
  /** Guarda la opción nueva y actualiza las listas de `cfg`. Devuelve cómo quedó escrita, o null si se canceló. */
  async function agregar(api, cfg, campo, valor) {
    const bandeja = campo === "tipo" ? await preguntarBandeja(valor, cfg.buckets) : "";
    if (campo === "tipo" && !bandeja) return null;
    const r = await api("/api/catalogo", {method: "POST", body: {campo, valor, bandeja}});
    Object.assign(cfg, r.opciones);
    return r.valor;
  }

  return {
    poner, soltar, buscar, agregar, LISTAS,
    abierto: () => !!A,
    abrir,
    /** Cambia el valor desde afuera; si la persona está escribiendo ahí, no se lo quita. */
    valor(inp, v) { const c = CFGS.get(inp); c.valor = v; if (A?.inp !== inp) inp.value = v; },
    /** Para volver a dibujar un panel sin perder lo que se está escribiendo. */
    estado: () => A && {texto: A.inp.value, escrito: A.escrito},
    retomar(inp, e) {
      inp._callado = true; inp.focus({preventScroll: true}); inp._callado = false;
      if (!e) return;
      if (e.escrito) { inp.value = e.texto; inp.setSelectionRange(e.texto.length, e.texto.length); } else inp.select();
      abrir(inp, e.escrito);
    },
  };
})();

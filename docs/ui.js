"use strict";
{
// ======================= utilidades =======================
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
const espera = ms => new Promise(r => setTimeout(r, quieto ? 0 : ms));
async function api(url, opt = {}) {
  let r;
  try { r = await fetch(url, {headers: {"Content-Type": "application/json"}, ...opt, body: opt.body ? JSON.stringify(opt.body) : undefined}); }
  catch { enLinea(false); throw Object.assign(new Error("Sin conexión. No se guardó; intenta de nuevo cuando vuelva."), {red: true}); }
  if ([502, 503, 504].includes(r.status)) { enLinea(false); throw Object.assign(new Error("El sistema no responde en este momento. Intenta de nuevo en un minuto."), {red: true}); }
  enLinea(true);
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 || d.falta === "dos_pasos") { location.href = "index.html" + location.hash; throw new Error("Tu sesión terminó."); }
  if (!r.ok) throw new Error(d.error || d.detail || "Algo salió mal (" + r.status + ").");
  return d;
}
// ---------- sin conexión: se avisa arriba, y los reportes nuevos se guardan en el equipo y se mandan solos al volver ----------
let LINEA = true;
const COLA = "rep.cola";
const enCola = () => { try { return JSON.parse(localStorage.getItem(COLA) || "[]"); } catch { return []; } };
const miCola = () => enCola().filter(x => x.de === YO?.id);
function enLinea(si) { if (si !== LINEA) { LINEA = si; if (si) setTimeout(mandarCola, 50); } pintarLinea(); }
function pintarLinea() {
  const n = miCola().length, b = $("sinRed"); if (!b) return;
  b.hidden = LINEA && !n;
  b.textContent = (LINEA ? "" : "Sin conexión con el sistema. ") + (n ? `${n === 1 ? "Un reporte guardado" : n + " reportes guardados"} en este equipo; se ${n === 1 ? "enviará solo" : "enviarán solos"}${LINEA ? "" : " cuando vuelva"}.` : "Lo que ves puede no estar al día.");
}
let mandando = false;
async function mandarCola() {
  if (mandando || !YO || !miCola().length) return;
  mandando = true; let n = 0;
  for (const x of miCola()) {
    try { await api("/api/ingresar", {method: "POST", body: x.cuerpo}); n++; }
    catch (e) { if (e.red) break; aviso(`Un reporte guardado sin conexión no se pudo enviar: ${e.message} «${x.cuerpo.texto.slice(0, 80)}»`, {err: true}); }
    try { localStorage.setItem(COLA, JSON.stringify(enCola().filter(y => y.cuerpo.externo_id !== x.cuerpo.externo_id))); } catch {}
  }
  mandando = false; pintarLinea();
  if (n) { aviso(n === 1 ? "Volvió la conexión: se envió el reporte que faltaba." : `Volvió la conexión: se enviaron ${n} reportes.`); refrescar().catch(() => {}); }
}
const unico = () => [...crypto.getRandomValues(new Uint8Array(12))].map(b => b.toString(16).padStart(2, "0")).join("");
const patch = (id, campo, valor) => api(`/api/reportes/${id}`, {method: "PATCH", body: {campo, valor}});
const slug = s => String(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
const ico = (id, cls = "i") => `<svg class="${cls}"><use href="#${id}"/></svg>`;
const icoTipo = t => ico(t in C_TIPO ? "t-" + slug(t) : "t-otro");      // los tipos que agrega el equipo usan el dibujo general
const colorTipo = t => C_TIPO[t] || "#64748b";
const icoCanal = c => ico("c-" + slug(c));
const local = s => { const [d, t = "0:0:0"] = String(s).split(" "); const [y, m, dd] = d.split("-").map(Number); const [h, mi, se] = t.split(":").map(Number); return new Date(y, m - 1, dd, h, mi || 0, se || 0); };
const hoyTxt = () => { const d = new Date(), p = n => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
function hace(s) {
  if (!s) return "";
  const m = Math.max(0, Math.round((Date.now() - local(s)) / 60000));
  if (m < 1) return "hace un momento";
  if (m < 60) return `hace ${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return `hace ${h} h`;
  const d = Math.floor(h / 24);
  return d === 1 ? "ayer" : `hace ${d} días`;
}
const duracion = m => { if (m == null) return "—"; m = Math.round(m); if (m < 60) return `${m} min`; const h = Math.floor(m / 60); if (h < 24) return `${h} h${m % 60 ? " " + (m % 60) + " min" : ""}`; const d = Math.floor(h / 24); return `${d} d${h % 24 ? " " + (h % 24) + " h" : ""}`; };
const fechaLarga = s => { const d = local(s); return d.toLocaleDateString("es-MX", {weekday: "long", day: "numeric", month: "long"}) + " · " + d.toLocaleTimeString("es-MX", {hour: "2-digit", minute: "2-digit"}); };
const mayus = t => t.charAt(0).toUpperCase() + t.slice(1);
const primerNombre = n => String(n || "").trim().split(/\s+/)[0];
const iniciales = n => (String(n || "").match(/[\p{L}\p{N}]+/gu) || ["?"]).slice(0, 2).map(p => p[0]).join("").toUpperCase();
const PALETA = ["#0b7a75", "#2563eb", "#8b5cf6", "#d9480f", "#0e8a4f", "#b4387a", "#a16207", "#0369a1"];
const colorDe = n => PALETA[[...String(n)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % PALETA.length];
const avatar = (n, cls = "") => `<span class="avatar ${cls}" style="--c:${colorDe(n)}" aria-hidden="true">${esc(iniciales(n))}</span>`;

const C_TIPO = {"Falta garrafón": "#0ea5e9", "Traslado": "#2563eb", "Evento": "#8b5cf6", "Limpieza": "#14b8a6",
  "Mantenimiento": "#f59e0b", "Seguridad": "#ef4444", "Objeto perdido": "#a16207", "Otro": "#64748b"};
const C_BK = {urgente: "#e5484d", revision: "#f59e0b", logistica: "#2563eb", eventos: "#8b5cf6", instalaciones: "#14b8a6", perdidos: "#a16207"};
const CERR = ["Atendido", "Cancelado"];
let CFG, YO, D = null, VERSION = "", BK = {};
const hojaD = id => D?.hojas?.[id];
const SE = "Sin especificar";
const abierto = f => !CERR.includes(f.estado);
const compartidoCon = id => D?.compartidos?.find(c => c.reporte_id === id);          // lo que me compartieron
const esMio = f => f.asignado_id === YO.id;
const puedeEditar = f => (hojaD(f.tabla_id)?.editable ?? true) || esMio(f) || !!compartidoCon(f.id)?.puede_editar;
const persona = id => D?.equipo?.find(p => p.id === id);
const enlace = id => location.href.split("#")[0] + "#reporte/" + id;
const nombreHoja = id => hojaD(id)?.nombre || "";

// ---------- avisos y confirmaciones ----------
function aviso(msg, {err = false, deshacer = null, boton = "Deshacer"} = {}) {
  const a = document.createElement("div");
  a.className = "aviso" + (err ? " err" : "");
  a.innerHTML = `<span>${esc(msg)}</span>` + (deshacer ? `<button type="button">${esc(boton)}</button>` : "");
  $("avisos").append(a);
  const quitar = () => { a.classList.add("va"); setTimeout(() => a.remove(), 300); };
  if (deshacer) a.querySelector("button").onclick = async () => { quitar(); await deshacer(); };
  setTimeout(quitar, deshacer ? 8000 : err ? 6000 : 3500);
}
function pedirTexto(titulo, valor) {               // null si se cancela
  return new Promise(res => {
    const d = $("dTexto"); $("txTit").textContent = titulo; $("txVal").value = valor; d.returnValue = ""; d.showModal(); $("txVal").focus();
    d.addEventListener("close", () => res(d.returnValue === "si" ? $("txVal").value.trim() : null), {once: true});
  });
}
function pregunta(titulo, texto, si = "Sí") {
  return new Promise(res => {
    const d = $("dSiNo"); $("snTit").textContent = titulo; $("snTxt").textContent = texto; $("snSi").textContent = si;
    d.returnValue = ""; d.showModal();
    d.addEventListener("close", () => res(d.returnValue === "si"), {once: true});
  });
}
/** Menú de opciones junto a un botón. `ops`: [icono, texto, función, clase]. */
function menuDe(b, ops) {
  const ya = $("menuO"), mismo = ya?.dueno === b; ya?.cerrar(); if (mismo) return;
  const m = document.createElement("div"); m.id = "menuO"; m.className = "menu-g"; m.setAttribute("role", "menu"); m.dueno = b;
  m.innerHTML = ops.filter(Boolean).map(([i, t, , c]) => `<button type="button" role="menuitem" class="${c || ""}">${ico(i)}${esc(t)}</button>`).join("");
  const afuera = e => { if (!m.contains(e.target) && !b.contains(e.target)) m.cerrar(); };
  m.cerrar = () => { m.remove(); b.setAttribute("aria-expanded", "false"); document.removeEventListener("click", afuera, true); };
  b.parentElement.classList.add("con-menu"); b.parentElement.append(m); b.setAttribute("aria-expanded", "true");
  const bs = [...m.children], vis = ops.filter(Boolean);
  if (m.getBoundingClientRect().bottom > innerHeight - 90) m.classList.add("arriba-m");
  bs.forEach((x, i) => x.onclick = () => { m.cerrar(); vis[i][2](); });
  m.onkeydown = e => { const i = bs.indexOf(document.activeElement); if (e.key === "Escape") { m.cerrar(); b.focus(); } else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); bs[(i + (e.key === "ArrowDown" ? 1 : -1) + bs.length) % bs.length].focus(); } };
  document.addEventListener("click", afuera, true); bs[0].focus({preventScroll: true});
}
// efecto de onda al pulsar cualquier botón
document.addEventListener("pointerdown", e => {
  const b = e.target.closest(".btn,.tile,.kpi,.chip,.formato,.tema-op"); if (!b || b.disabled || quieto) return;
  const r = b.getBoundingClientRect(), s = Math.max(r.width, r.height), o = document.createElement("span");
  o.className = "onda-clic"; o.style.cssText = `width:${s}px;height:${s}px;left:${e.clientX - r.left - s / 2}px;top:${e.clientY - r.top - s / 2}px`;
  if (getComputedStyle(b).position === "static") b.style.position = "relative";
  b.style.overflow = "hidden"; b.append(o); setTimeout(() => o.remove(), 650);
});
// números que cuentan hasta su valor
function contar(el, hasta) {
  const desde = +el.dataset.v || 0; el.dataset.v = hasta;
  if (quieto || desde === hasta) { el.textContent = hasta; return; }
  const t0 = performance.now(), dur = 700;
  const paso = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - (1 - k) ** 3; el.textContent = Math.round(desde + (hasta - desde) * e); if (k < 1) requestAnimationFrame(paso); };
  requestAnimationFrame(paso);
}
const ondasSVG = `<div class="mar" aria-hidden="true">
  <svg class="o1" viewBox="0 0 2880 200" preserveAspectRatio="none"><path d="M0 90C240 20 480 20 720 90S1200 160 1440 90 1920 20 2160 90 2640 160 2880 90V200H0Z"/></svg>
  <svg class="o2" viewBox="0 0 2880 200" preserveAspectRatio="none"><path d="M0 110C240 60 480 60 720 110S1200 160 1440 110 1920 60 2160 110 2640 160 2880 110V200H0Z"/></svg>
  <svg class="o3" viewBox="0 0 2880 200" preserveAspectRatio="none"><path d="M0 120C240 80 480 80 720 120S1200 160 1440 120 1920 80 2160 120 2640 160 2880 120V200H0Z"/></svg></div>`;

// ======================= datos =======================
async function cargar() { D = await api("/api/tablero"); VERSION = D.version; if (CFG) Object.assign(CFG, D.opciones); if (YO) avisarNuevos(); }
// ---------- avisar cuando me toca algo ----------
let VISTOS = null;                               // reportes que ya eran míos (o ya me habían compartido)
function avisarNuevos() {
  const mios = D.filas.filter(f => abierto(f) && esMio(f)), comp = D.compartidos.filter(c => !c.visto);
  const antes = VISTOS; VISTOS = new Set([...mios.map(f => "a" + f.id), ...D.compartidos.map(c => "c" + c.reporte_id)]);
  if (!antes) return;
  const nuevos = mios.filter(f => !antes.has("a" + f.id) && f.asignado_por !== YO.nombre).sort(orden), c = comp.filter(x => !antes.has("c" + x.reporte_id));
  if (nuevos.length) {
    const f = nuevos[0], urge = nuevos.some(x => x.bucket === "urgente");
    const txt = nuevos.length > 1 ? `Te tocan ${nuevos.length} reportes nuevos${urge ? ", hay urgentes" : ""}.` : `${urge ? "URGENTE · " : ""}Te toca: ${f.tipo}${f.area !== SE ? " en " + f.area : ""}.`;
    aviso(txt, {boton: "Ver", deshacer: () => { location.hash = nuevos.length > 1 ? "#reportes/todos/mios" : "#reporte/" + f.id; }});
    if (urge) sonar();
    notificar(txt, f.mensaje, f.id);
  }
  if (c.length) { const x = c[0]; aviso(`${x.por} te compartió el reporte #${x.reporte_id}.`, {boton: "Ver", deshacer: () => { location.hash = "#reporte/" + x.reporte_id; }}); notificar(`${x.por} te compartió un reporte`, x.nota || "", x.reporte_id); }
}
function sonar() {
  try {
    const a = new (window.AudioContext || window.webkitAudioContext)(), t = a.currentTime;
    for (const [i, hz] of [[0, 740], [.18, 990]]) { const o = a.createOscillator(), g = a.createGain(); o.frequency.value = hz; o.connect(g).connect(a.destination); g.gain.setValueAtTime(.0001, t + i); g.gain.exponentialRampToValueAtTime(.18, t + i + .02); g.gain.exponentialRampToValueAtTime(.0001, t + i + .16); o.start(t + i); o.stop(t + i + .18); }
    setTimeout(() => a.close(), 900);
  } catch {}
}
function notificar(tit, txt, id, abrir) {
  if (!("Notification" in window) || Notification.permission !== "granted" || document.hasFocus()) return;
  try { const n = new Notification(tit, {body: String(txt).slice(0, 140), tag: abrir ? tit : "rep" + id}); n.onclick = () => { focus(); abrir ? abrir() : location.hash = "#reporte/" + id; n.close(); }; } catch {}
}
const PRI = {Alta: 0, Media: 1, Baja: 2};
const orden = (a, b) => (b.vencido - a.vencido) || (PRI[a.prioridad] - PRI[b.prioridad]) || (local(a.fecha) - local(b.fecha));
function grupos() {
  const f = D.filas, hoy = hoyTxt();
  return {
    atender: f.filter(x => x.estado === "Pendiente").sort(orden),
    confirmar: f.filter(x => x.estado === "Por revisar").sort(orden),
    proceso: f.filter(x => x.estado === "En proceso").sort(orden),
    terminados: f.filter(x => x.estado === "Atendido").sort((a, b) => local(b.atendido_en || b.fecha) - local(a.atendido_en || a.fecha)),
    todos: [...f].sort((a, b) => b.id - a.id),
    hoyTerminados: f.filter(x => x.estado === "Atendido" && String(x.atendido_en).startsWith(hoy)),
  };
}
// camino en el autómata para "Deshacer" (búsqueda en anchura)
function camino(desde, hasta) {
  const cola = [[desde]], visto = new Set([desde]);
  while (cola.length) {
    const r = cola.shift(), u = r[r.length - 1];
    if (u === hasta) return r.slice(1);
    for (const v of Object.keys(CFG.transiciones[u] || {})) if (!visto.has(v)) { visto.add(v); cola.push([...r, v]); }
  }
  return [];
}
const ACCION = {   // estado → [destino, texto del botón, mensaje]
  "Pendiente": ["En proceso", "Empezar", "Quedó en proceso."],
  "En proceso": ["Atendido", "Ya quedó", "¡Listo! Reporte atendido."],
  "Atendido": ["Pendiente", "Reabrir", "Reabierto: quedó como pendiente."],
  "Cancelado": ["Pendiente", "Reabrir", "Reabierto: quedó como pendiente."],
};
async function moverEstado(f, destino, msg) {
  if (destino === "Atendido") return terminar(f);
  const antes = f.estado;
  await patch(f.id, "estado", destino);
  aviso(msg, {deshacer: async () => {
    try { for (const p of camino(destino, antes)) await patch(f.id, "estado", p); await refrescar(); aviso("Listo, se deshizo."); }
    catch (e) { aviso(e.message, {err: true}); }
  }});
}
/** Al terminar se anota cómo se resolvió (si se quiere) y se cierran de una vez los que avisaban de lo mismo. */
function terminar(f) {
  const raiz = f.parecido_a || f.id, otros = D.filas.filter(x => x.id !== f.id && abierto(x) && (x.parecido_a || x.id) === raiz && puedeEditar(x));
  const d = $("dFin");
  $("finTit").textContent = `Ya quedó: ${f.tipo}${f.area !== SE ? " · " + f.area : ""}`; $("finNota").value = f.solucion || "";
  $("finOtros").innerHTML = otros.length ? `<p class="etq">Avisan de lo mismo. ¿También quedaron?</p>` + otros.map(x => `<label class="casilla"><input type="checkbox" value="${x.id}" checked><span>#${x.id} · ${esc(x.mensaje.slice(0, 90))}</span></label>`).join("") : "";
  d.returnValue = ""; d.showModal(); $("finNota").focus();
  return new Promise((ok, no) => d.addEventListener("close", async () => {
    if (d.returnValue !== "si") return ok(false);
    const nota = $("finNota").value.trim(), ids = [f.id, ...[...$("finOtros").querySelectorAll("input:checked")].map(i => +i.value)], antes = ids.map(id => [id, D.filas.find(x => x.id === id)?.estado || f.estado]);
    try {
      for (const id of ids) { if (nota && (id !== f.id || nota !== (f.solucion || ""))) await patch(id, "solucion", nota); await patch(id, "estado", "Atendido"); }
      aviso(ids.length > 1 ? `¡Listo! ${ids.length} reportes atendidos.` : "¡Listo! Reporte atendido.", {deshacer: async () => {
        try { for (const [id, e] of antes) for (const p of camino("Atendido", e === "Por revisar" ? "Pendiente" : e)) await patch(id, "estado", p); await refrescar(); aviso("Listo, se deshizo."); } catch (e) { aviso(e.message, {err: true}); }
      }});
      ok(true);
    } catch (e) { no(e); }
  }, {once: true}));
}
async function confirmarIA(f) {
  await api(`/api/reportes/${f.id}/confirmar`, {method: "POST"});
  aviso("Gracias. Quedó como pendiente.");
}

// ======================= menú y rutas =======================
const NAV = [
  {id: "inicio", t: "Inicio", i: "i-inicio"},
  {id: "nuevo", t: "Nuevo reporte", i: "i-nuevo"},
  {id: "reportes", t: "Reportes", i: "i-reportes", n: () => D ? D.filas.filter(f => !CERR.includes(f.estado)).length : 0},
  {id: "asignacion", t: "Asignación", i: "i-asignar", admin: true, n: () => D ? D.filas.filter(f => abierto(f) && !f.asignado_id).length : 0, alerta: true},
  {chat: true},
  {id: "equipo", t: "Equipo", i: "i-equipo", admin: true},
];                                              // lo de cada día; lo demás está en «Más» (abrirMas)
const EN_MAS = () => ["descargar", "cuenta", ...(YO.rol === "admin" ? [] : ["asignacion"])];
const TITULOS = {inicio: "Inicio", nuevo: "Nuevo reporte", reportes: "Reportes", reporte: "Reporte", asignacion: "Asignación", descargar: "Descargar", equipo: "Equipo", cuenta: "Mi cuenta"};
function ruta() { const [v, a, b] = location.hash.replace(/^#/, "").split("/"); return {v: TITULOS[v] ? v : "inicio", a, b}; }
function pintarMenu() {
  const r = ruta(), actual = r.v === "reporte" ? "reportes" : r.v;
  $("nav").innerHTML = NAV.filter(n => !n.admin || YO.rol === "admin").map(n => n.chat ? `<button type="button" data-chat>${ico("i-chat")}Mensajes</button>` :
    `<a href="#${n.id}" ${n.id === actual ? 'aria-current="page"' : ""}>${ico(n.i)}${n.t}${n.n && n.n() ? `<span class="cuenta-n${n.alerta ? " al" : ""}"${n.alerta ? ' title="Sin responsable"' : ""}>${n.n()}</span>` : ""}</a>`).join("")
    + `<button type="button" data-mas aria-haspopup="dialog" ${EN_MAS().includes(actual) ? 'aria-current="page"' : ""}>${ico("i-mas")}Más</button>`;
  $("navAbajo").innerHTML = [["inicio", "Inicio", "i-inicio"], ["reportes", "Reportes", "i-reportes"]].map(([id, t, i]) =>
    `<a href="#${id}" ${id === actual ? 'aria-current="page"' : ""}>${ico(i)}${t}</a>`).join("")
    + `<a href="#nuevo" class="fab" aria-label="Nuevo reporte" ${actual === "nuevo" ? 'aria-current="page"' : ""}><span class="c">${ico("i-nuevo")}</span></a>`
    + (YO.rol === "admin" ? `<a href="#asignacion" ${actual === "asignacion" ? 'aria-current="page"' : ""}>${ico("i-asignar")}Asignación</a>` : `<button type="button" data-chat>${ico("i-chat")}Mensajes</button>`)
    + `<button type="button" data-mas aria-haspopup="dialog" ${["equipo", ...EN_MAS()].includes(actual) ? 'aria-current="page"' : ""}>${ico("i-mas")}Más</button>`;
  Chat.marcar();
  $("tituloMovil").textContent = TITULOS[r.v];
  const mios = D ? D.filas.filter(f => abierto(f) && esMio(f)).length : 0;
  document.title = (mios ? `(${mios}) ` : "") + TITULOS[r.v] + " · Reportes";
}
function pintarYo() {
  $("avatar").outerHTML = avatar(YO.nombre).replace('class="avatar ', 'id="avatar" class="avatar ');
  $("avatarMovil").style.setProperty("--c", colorDe(YO.nombre)); $("avatarMovil").textContent = iniciales(YO.nombre);
  document.body.classList.toggle("equipo", YO.rol !== "admin");
  $("yoNombre").textContent = YO.nombre; $("yoRol").textContent = YO.rol === "admin" ? "Administrador" : "Equipo";
  pintarTema();
}
const T_ICO = {claro: "i-sol", oscuro: "i-luna", auto: "i-auto"}, T_NOM = {claro: "Claro", oscuro: "Oscuro", auto: "Automático"};
function pintarTema() { for (const id of ["bTema", "bTemaMovil"]) { $(id).innerHTML = ico(T_ICO[Tema.get()]); $(id).title = "Tema: " + T_NOM[Tema.get()]; } }
function ponerTema(t) { Tema.set(t); pintarTema(); api("/api/yo", {method: "PATCH", body: {tema: t}}).catch(() => {}); if (ruta().v === "cuenta") vCuenta(ruta()); }
const ciclarTema = () => { const o = ["claro", "oscuro", "auto"]; ponerTema(o[(o.indexOf(Tema.get()) + 1) % 3]); aviso("Tema: " + T_NOM[Tema.get()]); };
$("bTema").onclick = ciclarTema; $("bTemaMovil").onclick = ciclarTema;
async function salir() {
  if (miCola().length && !(await pregunta("Faltan reportes por enviar", "Se guardaron sin conexión en este equipo. Si sales, se enviarán hasta que vuelvas a entrar aquí con tu cuenta.", "Salir"))) return;
  try { await fetch("/api/sesion", {method: "DELETE"}); } catch { return aviso("Sin conexión: la sesión sigue abierta. Intenta de nuevo cuando vuelva.", {err: true}); }
  try { localStorage.removeItem("rep.borrador"); } catch {}          // no se queda para quien use el equipo después
  location.href = "index.html";
}
document.addEventListener("click", e => {
  if (e.target.closest("[data-salir]")) return salir();
  if (e.target.closest("[data-mas]")) return $("mas").hidden ? abrirMas() : ($("mas").hidden = true);
  if (e.target.closest("[data-cerrar]") || e.target.closest("#masCaja a")) $("mas").hidden = true;
});
function abrirMas() {
  const admin = YO.rol === "admin";
  $("masCaja").innerHTML = (admin ? `<a href="#equipo" class="solo-cel">${ico("i-equipo")}Equipo</a>` : `<a href="#asignacion">${ico("i-asignar")}Asignación</a>`)
    + `<a href="#descargar">${ico("i-descargar")}Descargar</a><a href="hoja.html"${admin ? ' class="solo-cel"' : ""}>${ico("i-hoja")}Lista completa</a>`
    + `<a href="#cuenta">${ico("i-cuenta")}Mi cuenta</a><button type="button" id="masGuia">${ico("i-ayuda")}Cómo se usa</button>`
    + `<button type="button" id="masTema">${ico(T_ICO[Tema.get()])}Tema: ${T_NOM[Tema.get()]}</button>`
    + `<button type="button" data-salir>${ico("i-salir")}Cerrar sesión</button>`;
  $("mas").hidden = false;
  const c = $("masCaja"), b = [...document.querySelectorAll("#nav [data-mas]")].find(x => x.offsetParent);          // en computadora se abre junto a su botón
  c.style.cssText = b ? `bottom:auto;top:${Math.max(12, Math.min(b.getBoundingClientRect().bottom + 6, innerHeight - c.offsetHeight - 12))}px` : "";
  $("masTema").onclick = () => { ciclarTema(); abrirMas(); };
  $("masGuia").onclick = () => { $("mas").hidden = true; if (ruta().v === "inicio") return verGuia(); history.pushState(null, "", "#inicio"); mostrar(); verGuia(); };
  [...$("masCaja").children].find(x => x.offsetParent)?.focus({preventScroll: true});
}
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("mas").hidden) { $("mas").hidden = true; [...document.querySelectorAll("[data-mas]")].find(x => x.offsetParent)?.focus(); } });
/** La guía de la primera vez. Señala los botones reales del Inicio, que hasta entonces se muestra en su versión más corta. */
function verGuia() {
  const admin = YO.rol === "admin", cel = innerWidth <= 900;
  Guia.abrir([
    {en: ".hero .btn", titulo: "Registra lo que pasa", texto: "Escríbelo con tus palabras. El sistema llena lo demás."},
    {en: ".parati", hasta: ".lista-mini a", titulo: "Atiende lo que te toca", texto: "Aparece solo en Inicio. Toca «Empezar» al ir y «Ya quedó» al acabar.", extra: `<p class="guia-ej" aria-hidden="true"><span class="btn suave chico">Empezar</span>${ico("i-flecha")}<span class="btn pri chico">Ya quedó</span></p>`},
    {en: "[data-chat]", titulo: "Habla con tu equipo", texto: "Mándales un mensaje cuando lo necesites." + (admin ? "" : " Lo demás, y esta guía, está en «Más».")},
    ...(admin ? [{en: cel ? "[data-mas]" : `#nav [href="#equipo"]`, titulo: "Suma a tu equipo", texto: `En «${cel ? "Más» → «" : ""}Equipo» creas sus cuentas y eliges qué atiende cada quien.`}] : []),
  ], () => {
    if (!YO.guia) { YO.guia = true; api("/api/yo", {method: "PATCH", body: {guia: true}}).catch(() => {}); }
    mostrar();
  });
}

function mostrar() {
  if (!YO || !D) return;                       // aún cargando: el arranque llamará a mostrar()
  $("mas").hidden = true;
  const r = ruta();
  pintarMenu();
  const v = $("vista");
  v.classList.remove("vista-entra"); void v.offsetWidth; v.classList.add("vista-entra");
  ({inicio: vInicio, nuevo: vNuevo, reportes: vReportes, reporte: vDetalle, asignacion: vAsignacion, descargar: vDescargar, equipo: vEquipo, cuenta: vCuenta})[r.v](r);
  scrollTo(0, 0);
  const h = v.querySelector("h1"); if (h) { h.tabIndex = -1; h.focus({preventScroll: true}); }
}
addEventListener("hashchange", mostrar);
async function refrescar() {
  if (Guia.activa()) return;                    // lo que señala la guía no debe moverse; al cerrarla se pone al día
  await cargar(); pintarMenu();
  const r = ruta();
  if (r.v === "inicio") vInicio(r, false);
  else if (r.v === "reportes") pintarLista(false);
  else if (r.v === "asignacion" && !ARRASTRE) vAsignacion(r, false);
  else if (r.v === "reporte" && !DET.sucio && !Autollenar.abierto()) vDetalle(r, false);
}

// ======================= INICIO =======================
function vInicio(r, anim = true) {
  const g = grupos(), h = new Date().getHours();
  const saludo = h < 12 ? "Buenos días" : h < 19 ? "Buenas tardes" : "Buenas noches";
  const abiertos = g.atender.length + g.confirmar.length + g.proceso.length;
  const urg = D.filas.filter(f => f.bucket === "urgente" && !CERR.includes(f.estado));
  const frase = abiertos ? `Hoy llegaron <b>${D.hoy.total}</b> ${D.hoy.total === 1 ? "reporte" : "reportes"}. Quedan <b>${abiertos}</b> por resolver${urg.length ? `, <b>${urg.length} ${urg.length === 1 ? "urgente" : "urgentes"}</b>` : ""}${D.kpi.vencidos ? ` y <b>${D.kpi.vencidos}</b> ${D.kpi.vencidos === 1 ? "ya pasó" : "ya pasaron"} su tiempo` : ""}.`
    : "Todo al día: no hay reportes pendientes.";
  const e = i => anim ? ` class="entra" style="--i:${i}"` : "";
  const kpis = [["atender", g.atender.length, g.atender.length === 1 ? "pendiente" : "pendientes", "#2563eb"], ["confirmar", g.confirmar.length, "por revisar", "#f59e0b"],
    ["proceso", g.proceso.length, "en proceso", "#8b5cf6"], ["terminados", g.hoyTerminados.length, g.hoyTerminados.length === 1 ? "atendido hoy" : "atendidos hoy", "#0e8a4f"]];
  const tipos = Object.entries(D.hoy.por_tipo).slice(0, 5), max = Math.max(1, ...tipos.map(t => t[1]));
  const ev = D.piloto.eventos.slice(0, 5);
  const mios = D.filas.filter(f => abierto(f) && esMio(f)).sort((a, b) => (b.estado === "En proceso") - (a.estado === "En proceso") || (b.bucket === "urgente") - (a.bucket === "urgente") || orden(a, b));
  const corto = YO.rol !== "admin" || !YO.guia;       // el equipo (y quien entra por primera vez) ve solo lo suyo; los números son para coordinar
  const urgM = mios.filter(f => f.bucket === "urgente").length, urgO = D.filas.filter(f => f.bucket === "urgente" && f.estado === "Pendiente" && !esMio(f)).length;
  const mia = mios.length ? `Te ${mios.length === 1 ? "toca" : "tocan"} <b>${mios.length}</b> ${mios.length === 1 ? "reporte" : "reportes"}${urgM ? `, <b>${urgM} ${urgM === 1 ? "urgente" : "urgentes"}</b>` : ""}.` : "No tienes nada pendiente.";
  const comp = D.compartidos.map(c => ({c, f: D.filas.find(x => x.id === c.reporte_id)})).filter(x => x.f && abierto(x.f));
  const yo = persona(YO.id), recibo = yo?.recibe;
  $("vista").innerHTML = `
  ${YO.guia ? avisosSeguridad() : ""}
  <section class="hero${anim ? " entra" : ""}">
    ${ondasSVG}
    <div class="hero-cont"><div><h1>${saludo}, ${esc(primerNombre(YO.nombre))}</h1><p>${corto ? mia : frase}</p></div>
      <a class="btn pri grande" href="#nuevo">${ico("i-nuevo")}Registrar un reporte</a></div>
  </section>
  ${corto ? "" : `<nav class="kpis" aria-label="Reportes por estado">${kpis.map(([dest, n, txt, c]) => `<a class="kpi" style="--c:${c}" href="#reportes/${dest}"><b data-cuenta="${n}">0</b><span>${txt}</span></a>`).join("")}</nav>`}
  ${corto || mios.length || comp.length || recibo ? `<section class="caja parati"${e(4)}><header><h2>Para ti</h2>${recibo ? `<label class="casilla vino"><input type="checkbox" id="iVino" ${yo.ausente ? "" : "checked"}>Hoy estoy trabajando</label>` : ""}</header>
    ${mios.length ? `<div class="lista-mini">${mios.slice(0, 6).map(f => filaMini(f, f.estado === "Por revisar" ? "Revisar" : f.estado === "En proceso" ? "Ya quedó" : "Empezar")).join("")}</div>${mios.length > 6 ? `<a class="btn texto chico" href="#reportes/todos/mios">Ver los ${mios.length}</a>` : ""}`
      : `<p class="mut">${yo?.ausente ? "Marcaste que hoy no vienes: lo tuyo pasó a otras personas." : "Cuando te toque un reporte, aparecerá aquí con un aviso."}</p>`}
    ${comp.length ? `<h3 class="sub-h">Compartidos contigo</h3><div class="lista-mini">${comp.slice(0, 5).map(({c, f}) => filaMini(f, "", `${c.por}${c.nota ? `: «${c.nota}»` : " te lo compartió"}`, !c.visto)).join("")}</div>` : ""}</section>` : ""}
  ${corto ? (urgO && YO.guia ? `<a class="nota-hoja enlace-n" href="#reportes/atender">${ico("i-alerta")}<span class="t"><b>${urgO} ${urgO === 1 ? "urgente" : "urgentes"} del equipo sin empezar.</b> Mira si puedes ayudar.</span>${ico("i-flecha")}</a>` : "") : `<div class="grid2">
    <section class="caja"${e(5)}><header><h2>Urgentes ahora</h2>${urg.length ? `<a class="btn texto chico" href="#reportes/atender">Ver todos</a>` : ""}</header>
      ${urg.length ? `<div class="lista-mini">${urg.sort(orden).slice(0, 5).map(f => `<a href="#reporte/${f.id}"><span class="ic" style="--c:${colorTipo(f.tipo)}">${icoTipo(f.tipo)}</span>
        <span class="t"><b>${esc(f.tipo)}${f.area !== "Sin especificar" ? " · " + esc(f.area) : ""}</b><small>${esc(f.estado)} · ${esc(nombreDe(f) || "sin responsable")} · llegó ${esc(hace(f.fecha))}</small></span>
        ${f.vencido ? `<span class="insignia ven">Pasó su tiempo</span>` : ""}${ico("i-flecha")}</a>`).join("")}</div>`
        : `<div class="vacio">${ico("i-check")}<b>Nada urgente</b>Cuando llegue algo urgente aparecerá aquí.</div>`}
    </section>
    <section class="caja"${e(6)}><h2>Lo más reportado hoy</h2>
      ${tipos.length ? `<div class="barras">${tipos.map(([t, n]) =>
        `<div class="barra"><span>${esc(t)}</span><span class="pista"><i data-ancho="${n / max * 100}" style="background:${colorTipo(t)}"></i></span><em>${n}</em></div>`).join("")}</div>` : `<p class="mut">Hoy todavía no llegan reportes.</p>`}
      ${D.resumen_hoy.length && D.hoy.total ? `<details class="plegado"><summary>Resumen del día</summary><ul class="resumen">${D.resumen_hoy.map(t => `<li>${esc(t)}</li>`).join("")}</ul></details>` : ""}
    </section>
  </div>
  <details class="caja plegado grande" ${e(7).replace('class="entra"', "")}><summary>Lo que el sistema hizo solo${D.piloto.activo ? "" : ` <span class="insignia rev">Apagado</span>`}</summary>
    ${ev.length ? `<ul class="tiempo">${ev.map(x => `<li>${esc(x.texto)}<small>${esc(fechaLarga(x.fecha + ":00"))}</small></li>`).join("")}</ul>` : `<p class="mut">Aún no hay actividad.</p>`}
  </details>`}`;
  $("vista").querySelectorAll("[data-cuenta]").forEach(el => { if (!anim) el.dataset.v = el.dataset.cuenta; contar(el, +el.dataset.cuenta); });
  requestAnimationFrame(() => $("vista").querySelectorAll("[data-ancho]").forEach(i => i.style.width = i.dataset.ancho + "%"));
  $("sFuiYo")?.addEventListener("click", async () => { try { await api("/api/yo/reconocer", {method: "POST"}); D.aviso_acceso = null; vInicio(r, false); } catch (err) { aviso(err.message, {err: true}); } });
  if ($("iVino")) $("iVino").onchange = ev => marcarFalta(YO.id, !ev.target.checked);
  $("vista").querySelectorAll("[data-mini]").forEach(b => b.onclick = async ev => {
    ev.preventDefault(); const f = D.filas.find(x => x.id === +b.dataset.mini);
    if (f.estado === "Por revisar") { location.hash = `#reporte/${f.id}/editar`; return; }
    b.disabled = true;
    try { await moverEstado(f, ACCION[f.estado][0], ACCION[f.estado][2]); await refrescar(); } catch (err) { aviso(err.message, {err: true}); }
    b.disabled = false;
  });
}
/** Lo que la persona debe saber antes que nada: alguien entró a su cuenta desde otro equipo, o al servidor le queda poco disco. */
function avisosSeguridad() {
  const a = D.aviso_acceso, disco = YO.rol === "admin" && D.piloto.disco?.poco;
  return (a ? `<div class="nota-hoja" role="status">${ico("i-llave-cand")}<span class="t"><b>Entraron a tu cuenta desde un equipo nuevo:</b> ${esc(a.dispositivo)}, ${esc(hace(a.fecha))}. ¿Fuiste tú?</span>
      <span class="acc"><button class="btn sec chico" id="sFuiYo">Sí, fui yo</button><a class="btn peligro chico" href="#cuenta/proteger">No fui yo</a></span></div>` : "")
    + (disco ? `<div class="nota-hoja">${ico("i-alerta")}<span class="t">Al servidor le quedan ${D.piloto.disco.libre_mb} MB de espacio. Conviene ampliar el disco.</span></div>` : "");
}
const nombreDe = f => f.asignado || persona(f.asignado_id)?.nombre || "";
const filaMini = (f, boton, nota, nuevo) => `<a href="#reporte/${f.id}"><span class="ic" style="--c:${colorTipo(f.tipo)}">${icoTipo(f.tipo)}</span>
  <span class="t"><b>${esc(f.tipo)}${f.area !== SE ? " · " + esc(f.area) : ""}${f.bucket === "urgente" ? ` <span class="insignia urg">Urgente</span>` : ""}${nuevo ? ` <span class="insignia pri">Nuevo</span>` : ""}</b><small>${esc(nota || f.mensaje)}</small></span>
  ${boton ? `<button type="button" class="btn ${f.estado === "En proceso" ? "pri" : "suave"} chico" data-mini="${f.id}">${boton}</button>` : ico("i-flecha")}</a>`;

// ======================= NUEVO REPORTE =======================
const CAMPOS = [["tipo", "Tipo de reporte", "tipos"], ["area", "¿Dónde?", "areas"], ["persona", "¿Quién lo reporta?", "personas"], ["prioridad", "¿Qué tan urgente?", "prioridades"]];
let F = null, tIA = null;
function borradorVacio() { return {texto: "", canal: "WhatsApp", remitente: "", elegidos: {}, ia: null, pensando: false, hoja: "", num: unico()}; }
function guardarBorrador() { try { localStorage.setItem("rep.borrador", JSON.stringify({...F, ia: null, pensando: false})); } catch {} }
const otroCampo = k => `<input class="entrada au-in au-otro" data-au="${k}" placeholder="Escribir otro…" aria-label="Escribir otro">`;
const cortas = xs => xs.length <= 12 ? xs : [...xs.slice(0, 11), xs.at(-1)];        // con listas largas, el resto se encuentra escribiendo
/** Activa los campos «Escribir otro…» de `caja`; `elegir(campo, valor)` recibe lo que se escribió. */
function activarOtros(caja, elegir) {
  caja.querySelectorAll(".au-otro").forEach(i => {
    const k = i.dataset.au, l = CAMPOS.find(c => c[0] === k)[2];
    Autollenar.poner(i, {ops: () => CFG[l], valor: "", lista: Autollenar.LISTAS[k], fin: v => v != null && elegir(k, v), crear: async v => {
      try { const n = await Autollenar.agregar(api, CFG, k, v); if (n) aviso(`«${n}» ya está en la lista de ${Autollenar.LISTAS[k]}.`); return n; } catch (e) { aviso(e.message, {err: true}); return null; }
    }});
  });
}
const pintarOtro = (caja, k, valor) => { const i = caja.querySelector(`.au-otro[data-au="${k}"]`); if (i) Autollenar.valor(i, valor && !caja.querySelector(`[data-campo="${k}"] [data-v="${CSS.escape(valor)}"]`) ? valor : ""); };
function opcionesCampo(k, lista, compacto) {
  if (k === "tipo" && !compacto) return `<div class="tiles" data-campo="tipo">${cortas(lista).map(v => `<button type="button" class="tile" style="--c:${colorTipo(v)}" data-v="${esc(v)}" aria-pressed="false">
      <span class="ic">${icoTipo(v)}</span>${esc(v)}</button>`).join("")}</div>${otroCampo(k)}`;
  if (k === "prioridad") return `<div class="segmento" data-campo="prioridad">${["Baja", "Media", "Alta"].map(v => `<button type="button" data-v="${v}" aria-pressed="false">${v}</button>`).join("")}</div>`;
  return `<div class="chips" data-campo="${k}">${cortas(lista).map(v => `<button type="button" class="chip" data-v="${esc(v)}" aria-pressed="false">${k === "tipo" ? icoTipo(v) : ""}${esc(v)}</button>`).join("")}</div>${otroCampo(k)}`;
}
/** Renglones «dato · valor · Cambiar»: se lee de un vistazo y las opciones solo se abren si hacen falta. */
const filasDatos = (campos, compacto) => campos.map(([k, t, l]) => `<div class="dato" data-fila="${k}"><button type="button" class="dato-b" aria-expanded="false" aria-controls="ops-${k}"><span class="k">${t}</span><span class="v"></span><span class="c">Cambiar</span></button>
    <div class="dato-o" id="ops-${k}" hidden>${opcionesCampo(k, CFG[l], compacto)}</div></div>`).join("");
const iconoDato = (k, v) => k === "tipo" ? `<span class="ic" style="--c:${colorTipo(v)}">${icoTipo(v)}</span>` : k === "canal" ? icoCanal(v) : k === "prioridad" ? `<span class="punto" style="color:${{Alta: "var(--rojo)", Media: "var(--ambar)", Baja: "var(--verde)"}[v]}"></span>` : "";
function pintarDato(caja, k, valor, nota = "", duda = false) {
  const f = caja.querySelector(`[data-fila="${k}"]`); if (!f) return;
  f.classList.toggle("duda-d", duda);
  f.querySelector(".v").innerHTML = valor ? `${iconoDato(k, valor)}<b>${esc(valor === SE ? "No lo dice" : valor)}</b>${nota ? `<small>${esc(nota)}</small>` : ""}` : `<span class="mut">${esc(nota || "—")}</span>`;
}
function abrirDato(caja, k, si = true) {
  caja.querySelectorAll("[data-fila]").forEach(f => { const a = f.dataset.fila === k && si; f.querySelector(".dato-o").hidden = !a; const b = f.querySelector(".dato-b"); b.setAttribute("aria-expanded", a); b.querySelector(".c").textContent = a ? "Cerrar" : "Cambiar"; });
}
const clicDato = (caja, e) => { const b = e.target.closest(".dato-b"); if (!b) return false; abrirDato(caja, b.closest("[data-fila]").dataset.fila, b.getAttribute("aria-expanded") !== "true"); return true; };
function vNuevo() {
  if (!F) { try { F = {...borradorVacio(), ...JSON.parse(localStorage.getItem("rep.borrador") || "{}")}; } catch { F = borradorVacio(); } }
  F.num ||= unico();
  const hojas = Object.values(D.hojas).filter(h => h.editable && !h.propia || (h.propia && h.origen !== "personal")).sort((a, b) => b.propia - a.propia || b.id - a.id).slice(0, 30);
  $("vista").innerHTML = `
  <form class="form-r" id="fNuevo" novalidate>
    <h1>Nuevo reporte</h1>
    <section class="caja">
      <div class="campo"><label for="nTexto" class="grande-l">¿Qué pasó?</label>
        <textarea class="entrada" id="nTexto" rows="4" placeholder="Escríbelo como te lo dijeron. Ej.: Andrea dice que en la plaza norte ya no hay agua">${esc(F.texto)}</textarea></div>
      <div class="estado-ia" id="nIA" aria-live="polite"></div>
      <div class="datos-l" id="nDatos">${filasDatos(CAMPOS)}
        <div class="dato" data-fila="canal"><button type="button" class="dato-b" aria-expanded="false" aria-controls="ops-canal"><span class="k">¿Por dónde llegó?</span><span class="v"></span><span class="c">Cambiar</span></button>
          <div class="dato-o" id="ops-canal" hidden><div class="chips" data-campo="canal">${CFG.canales.map(c => `<button type="button" class="chip" data-v="${esc(c)}" aria-pressed="false">${icoCanal(c)}${esc(c)}</button>`).join("")}</div></div></div></div>
      <details class="plegado" ${F.remitente || F.hoja ? "open" : ""}><summary>Más datos (opcional)</summary><div class="campos-det">
        <div class="campo"><label for="nRem">Teléfono o correo de quien avisó</label>
          <input class="entrada" id="nRem" value="${esc(F.remitente)}" autocomplete="off"></div>
        ${hojas.length ? `<div class="campo"><label for="nHoja">Guardar en la hoja</label>
          <select class="entrada" id="nHoja"><option value="">Mi hoja</option>${hojas.map(h => `<option value="${h.id}" ${String(F.hoja) === String(h.id) ? "selected" : ""}>${esc(h.nombre)}${h.compartida ? " (Entrada del área)" : ""}</option>`).join("")}</select></div>` : ""}</div></details>
    </section>
    <div class="barra-guardar"><button type="button" class="btn texto" id="nLimpiar">Limpiar</button><button type="button" class="btn pri grande" id="nGuardar" title="Ctrl + Enter">${ico("i-check")}Guardar reporte</button></div>
  </form>`;
  const ta = $("nTexto");
  ta.addEventListener("input", () => { F.texto = ta.value; guardarBorrador(); pintarNuevo(); pedirIA(); });
  ta.addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") guardarNuevo(); });
  $("nRem").addEventListener("input", e => { F.remitente = e.target.value; guardarBorrador(); });
  $("nHoja")?.addEventListener("change", e => { F.hoja = e.target.value; guardarBorrador(); });
  $("fNuevo").addEventListener("click", e => {
    if (clicDato($("nDatos"), e)) return;
    const b = e.target.closest("[data-v]"); if (!b) return;
    const k = b.closest("[data-campo]").dataset.campo, v = b.dataset.v;
    if (k === "canal") F.canal = v;
    else if (F.elegidos[k] === v) delete F.elegidos[k];        // tocar otra vez deja que decida la IA
    else F.elegidos[k] = v;
    guardarBorrador(); pintarNuevo(); abrirDato($("nDatos"), k, false); $("nDatos").querySelector(`[data-fila="${k}"] .dato-b`).focus({preventScroll: true});
  });
  activarOtros($("fNuevo"), (k, v) => { F.elegidos[k] = v; guardarBorrador(); pintarNuevo(); abrirDato($("nDatos"), k, false); });
  $("nLimpiar").onclick = () => { F = borradorVacio(); guardarBorrador(); vNuevo(); $("nTexto").focus(); };
  $("nGuardar").onclick = guardarNuevo;
  pintarNuevo();
  if (F.texto.trim().length >= 6) pedirIA(true);
  setTimeout(() => ta.focus({preventScroll: true}), 50);
}
function pintarNuevo() {
  if (!$("fNuevo")) return;
  const ia = F.ia;
  for (const [k] of [...CAMPOS, ["canal"]]) {
    const grupo = document.querySelector(`#fNuevo [data-campo="${k}"]`);
    const valor = k === "canal" ? F.canal : (F.elegidos[k] ?? ia?.[k]);
    grupo.querySelectorAll("[data-v]").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === valor));
    if (k === "canal") { pintarDato($("nDatos"), k, valor); continue; }
    pintarOtro($("fNuevo"), k, valor);
    const duda = !F.elegidos[k] && ia && k !== "prioridad" && ia.conf[k] < CFG.umbral && (ia[k] !== SE || k === "tipo");
    pintarDato($("nDatos"), k, valor, duda ? "¿Es correcto?" : "", !!duda);
  }
  const n = $("nIA"), largo = F.texto.trim().length;
  n.className = "estado-ia" + (ia && !F.pensando ? " listo" : "");
  n.innerHTML = F.pensando ? `${ico("i-chispa")}Leyendo<span class="puntos"><i></i><i></i><i></i></span>`
    : ia ? `${ico("i-check")}Esto entendió el sistema. Cambia lo que no esté bien.`
    : `${ico("i-chispa")}Lo demás se llena solo mientras escribes.`;
  // los renglones aparecen cuando ya hay algo que mostrar
  for (const [k] of CAMPOS) $("nDatos").querySelector(`[data-fila="${k}"]`).hidden = !ia && !Object.keys(F.elegidos).length && (F.pensando || !largo);
  $("nGuardar").disabled = !largo;
}
function pedirIA(ya) {
  clearTimeout(tIA);
  if (F.texto.trim().length < 6) { F.ia = null; F.pensando = false; pintarNuevo(); return; }
  F.pensando = true; pintarNuevo();
  tIA = setTimeout(async () => {
    const texto = F.texto;
    try {
      const c = await api("/api/clasificar", {method: "POST", body: {texto}});
      if (!F || F.texto !== texto) return;
      F.ia = {tipo: c.tipo, area: c.area, persona: c.persona, prioridad: c.prioridad,
        conf: Object.fromEntries(Object.entries(c.detalle).map(([k, v]) => [k, v.confianza]))};
    } catch {}
    if (F) { F.pensando = false; pintarNuevo(); }
  }, ya ? 0 : 450);
}
async function guardarNuevo() {
  if (!F.texto.trim()) return;
  const b = $("nGuardar"); b.disabled = true; b.innerHTML = `<span class="gira"></span>Guardando…`;
  const cuerpo = {texto: F.texto, canal: F.canal, remitente: F.remitente, elegidos: F.elegidos, tabla_id: F.hoja ? +F.hoja : null, externo_id: F.num};
  try {
    const r = await api("/api/ingresar", {method: "POST", body: cuerpo});
    F = null; try { localStorage.removeItem("rep.borrador"); } catch {}
    await cargar().catch(() => {}); pintarMenu();
    exito(r);
  } catch (e) {
    if (e.red) try {                                   // sin conexión: se queda en el equipo y sale solo después
      localStorage.setItem(COLA, JSON.stringify([...enCola(), {de: YO.id, cuerpo}])); localStorage.removeItem("rep.borrador");
      F = null; pintarLinea(); return sinRed();
    } catch {}
 aviso(e.message, {err: true}); b.disabled = false; b.innerHTML = `${ico("i-check")}Guardar reporte`; }
}
function sinRed() {
  $("vista").innerHTML = `<div class="exito vista-entra">${ico("i-reloj")}<h1 tabindex="-1">Guardado en este equipo</h1>
    <p class="mut">No hay conexión. El reporte se enviará solo en cuanto vuelva. Si cierras esta página, se enviará cuando la abras de nuevo en este equipo.</p>
    <div class="acc"><button class="btn pri grande" id="eOtro">${ico("i-nuevo")}Registrar otro</button></div></div>`;
  $("eOtro").onclick = () => { F = borradorVacio(); vNuevo(); };
}
function exito(r) {
  const p = r.asignado_id && persona(r.asignado_id);
  $("vista").innerHTML = `<div class="exito vista-entra">
    <svg class="check-anim" viewBox="0 0 88 88" aria-hidden="true"><circle cx="44" cy="44" r="40"/><path d="M27 45l11 11 23-24"/></svg>
    <h1 tabindex="-1">${r.repetido ? "Ese reporte ya estaba" : "Reporte registrado"}</h1>
    <p><b>${esc(r.tipo)}${r.area !== SE ? " · " + esc(r.area) : ""}</b>${r.prioridad === "Alta" ? ` <span class="insignia urg">Urgente</span>` : ""}</p>
    ${r.estado === "Por revisar" ? `<p class="mut">El sistema tuvo dudas, así que quedó en «Por revisar».</p>` : ""}
    ${r.repetido ? "" : `<div class="tocado">${p ? `${avatar(p.nombre)}<span>Le tocó a <b>${esc(r.asignado_id === YO.id ? "ti" : p.nombre)}</b></span>` : `${ico("i-alerta")}<span><b>Quedó sin responsable</b><small>${esc(r.asignado_motivo || "")}</small></span>`}<button class="btn texto chico" id="eCambiar">Cambiar</button></div>`}
    <div class="acc"><button class="btn pri grande" id="eOtro">${ico("i-nuevo")}Registrar otro</button>
      <a class="btn sec grande" href="#reporte/${r.id}">Ver el reporte</a></div></div>`;
  $("vista").querySelector("h1").focus({preventScroll: true});
  $("eOtro").onclick = () => { F = borradorVacio(); vNuevo(); };
  $("eCambiar")?.addEventListener("click", async () => { const x = await elegirResponsable(r); if (x) exito({...r, ...x}); });
}

// ======================= REPORTES =======================
const PEST = [["atender", "Pendientes", "Nadie los ha empezado. Lo urgente va primero."],
  ["confirmar", "Por revisar", "El sistema tuvo dudas. Dile si entendió bien."],
  ["proceso", "En proceso", "Alguien los está atendiendo."],
  ["terminados", "Atendidos", "Lo resuelto en los últimos 30 días."],
  ["todos", "Todos", "Lo abierto y lo cerrado en los últimos 30 días. Lo anterior está en la lista completa."]];
const FILTRO = {tab: "atender", q: "", area: "", bucket: "", resp: "", limite: 30};
const FILTRO_RESP = {mios: f => esMio(f), sin: f => !f.asignado_id && abierto(f), comp: f => !!compartidoCon(f.id)};
const pasaResp = f => !FILTRO.resp || (FILTRO_RESP[FILTRO.resp] || (x => x.asignado_id === +FILTRO.resp))(f);
function vReportes(r) {
  if (r.a && PEST.some(p => p[0] === r.a)) FILTRO.tab = r.a;
  if (r.b) FILTRO.resp = r.b;
  $("vista").innerHTML = `
  <div class="encabezado"><div><h1>Reportes</h1><p id="rAyuda"></p></div><a class="btn pri" href="#nuevo">${ico("i-nuevo")}Nuevo reporte</a></div>
  <div class="pestanas" role="tablist" id="pest"><span class="indicador" id="indic"></span></div>
  <div class="filtros">
    <div class="buscador">${ico("i-buscar")}<input class="entrada" id="q" type="search" placeholder="Buscar" title="Atajo: /" value="${esc(FILTRO.q)}" aria-label="Buscar en los reportes"></div>
    <button type="button" class="btn sec" id="bFil" aria-expanded="false" aria-controls="masFil">${ico("i-filtro")}Filtros<em id="nFil" hidden></em></button>
    <div class="mas-fil" id="masFil" hidden>
    <select class="entrada" id="fR" aria-label="Responsable">${[["", "De todas las personas"], ["mios", "Los míos"], ["comp", "Compartidos conmigo"], ["sin", "Sin responsable"], ...D.equipo.filter(p => p.id !== YO.id && (p.recibe || p.abiertos)).map(p => [p.id, p.nombre])].map(([v, t]) => `<option value="${v}" ${String(v) === String(FILTRO.resp) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>
    <select class="entrada" id="fA" aria-label="Área"><option value="">Todas las áreas</option>${CFG.areas.map(a => `<option ${a === FILTRO.area ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
    <select class="entrada" id="fB" aria-label="Bandeja"><option value="">Todas las bandejas</option>${CFG.buckets.map(b => `<option value="${b.id}" ${b.id === FILTRO.bucket ? "selected" : ""}>${esc(b.nombre)}</option>`).join("")}</select>
    <button type="button" class="btn texto" id="bSin">Quitar filtros</button></div>
  </div>
  <div class="tarjetas" id="lista" aria-live="polite"></div>`;
  let tq;
  $("q").oninput = e => { clearTimeout(tq); tq = setTimeout(() => { FILTRO.q = e.target.value.trim(); FILTRO.limite = 30; pintarLista(true); }, 150); };
  const verFil = si => { $("masFil").hidden = !si; $("bFil").setAttribute("aria-expanded", si); };
  $("bFil").onclick = () => verFil($("masFil").hidden);
  $("bSin").onclick = () => { Object.assign(FILTRO, {resp: "", area: "", bucket: "", limite: 30}); for (const x of ["fR", "fA", "fB"]) $(x).value = ""; verFil(false); pintarLista(true); };
  verFil(!!(FILTRO.resp || FILTRO.area || FILTRO.bucket));
  $("fR").onchange = e => { FILTRO.resp = e.target.value; FILTRO.limite = 30; pintarLista(true); };
  $("fA").onchange = e => { FILTRO.area = e.target.value; pintarLista(true); };
  $("fB").onchange = e => { FILTRO.bucket = e.target.value; pintarLista(true); };
  $("pest").onclick = e => { const b = e.target.closest("[data-tab]"); if (!b) return; history.replaceState(null, "", "#reportes/" + b.dataset.tab); FILTRO.tab = b.dataset.tab; FILTRO.limite = 30; pintarLista(true); };
  $("lista").onclick = clicTarjeta;
  pintarLista(true);
}
function tarjeta(f, anim, i) {
  const lugar = f.area !== "Sin especificar" ? ` · ${f.area}` : "";
  const ins = [];                                 // solo lo que cambia lo que hay que hacer; lo demás está al abrirlo
  if (f.prioridad === "Alta" || f.bucket === "urgente") ins.push(`<span class="insignia urg">Urgente</span>`);
  if (f.vencido) ins.push(`<span class="insignia ven">${ico("i-reloj")}Pasó su tiempo</span>`);
  if (FILTRO.tab === "todos") ins.push(`<span class="insignia">${esc(f.estado)}</span>`);
  let acc = "", duda = "";
  if (f.estado === "Por revisar") {
    acc = `<button class="btn pri chico" data-a="confirmar">${ico("i-check")}Sí, es correcto</button><a class="btn sec chico" href="#reporte/${f.id}/editar">Corregir</a>`;
    duda = `<div class="duda">¿Es <b>${esc(f.tipo)}</b>${f.area !== "Sin especificar" ? ` en <b>${esc(f.area)}</b>` : ", sin lugar"}${f.persona !== "Sin especificar" ? `, reportado por <b>${esc(f.persona)}</b>` : ""}?</div>`;
  } else if (ACCION[f.estado]) acc = `<button class="btn ${CERR.includes(f.estado) ? "sec" : "pri"} chico" data-a="mover">${esc(ACCION[f.estado][1])}</button>`;
  if (f.estado === "Pendiente" && !esMio(f)) acc = `<button class="btn suave chico" data-a="tomar">Yo lo atiendo</button>`;
  else if (!puedeEditar(f)) acc = "";
  const quien = nombreDe(f), resp = f.estado === "Cancelado" ? "" : quien ? `<span class="resp${esMio(f) ? " mio" : ""}">${avatar(quien, "mini-a")}${esMio(f) ? "Te toca a ti" : (f.estado === "Atendido" ? "Lo atendió " : f.estado === "En proceso" ? "Lo atiende " : "Le toca a ") + esc(quien)}</span>` : abierto(f) ? `<span class="resp sin">${ico("i-alerta")}Sin responsable</span>` : "";
  const cuando = f.estado === "Atendido" && f.atendido_en ? `atendido ${hace(f.atendido_en)}` : `llegó ${hace(f.fecha)}`;
  return `<article class="tj${anim ? " entra" : ""}" style="--c:${C_BK[f.bucket] || "#888"};--i:${i}" data-id="${f.id}" tabindex="0" aria-label="Reporte ${f.id}: ${esc(f.tipo)}">
    <span class="ic" style="--c:${colorTipo(f.tipo)}">${icoTipo(f.tipo)}</span>
    <div><h3>${esc(f.tipo)}${esc(lugar)} ${ins.join("")}</h3><p class="msg">${esc(f.mensaje)}</p>
      <div class="meta">${resp}<span>${esc(mayus(cuando))}</span></div></div>
    <div class="acc">${acc}</div>${duda}</article>`;
}
function pintarLista(anim) {
  if (!$("lista")) return;
  const g = grupos();
  $("pest").innerHTML = `<span class="indicador" id="indic"></span>` + PEST.map(([id, t]) =>
    `<button role="tab" data-tab="${id}" aria-selected="${id === FILTRO.tab}">${t}<em>${g[id].filter(pasaResp).length}</em></button>`).join("");
  const act = $("pest").querySelector("[aria-selected=true]");
  $("indic").style.cssText = `left:${act.offsetLeft}px;width:${act.offsetWidth}px`;
  const nf = [FILTRO.resp, FILTRO.area, FILTRO.bucket].filter(Boolean).length; $("nFil").hidden = !nf; $("nFil").textContent = nf; $("bSin").hidden = !nf;
  act.scrollIntoView({block: "nearest", inline: "center"});
  $("rAyuda").textContent = PEST.find(p => p[0] === FILTRO.tab)[2];
  const q = FILTRO.q.toLowerCase(), hayFiltro = q || FILTRO.area || FILTRO.bucket || FILTRO.resp;
  const lista = g[FILTRO.tab].filter(f => pasaResp(f) && (!FILTRO.area || f.area === FILTRO.area) && (!FILTRO.bucket || f.bucket === FILTRO.bucket) &&
    (!q || [f.mensaje, f.tipo, f.area, f.persona, f.remitente, nombreDe(f), "#" + f.id].join(" ").toLowerCase().includes(q)));
  const vis = lista.slice(0, FILTRO.limite);
  $("lista").innerHTML = vis.length ? vis.map((f, i) => tarjeta(f, anim, i)).join("")
    + (lista.length > vis.length ? `<button class="btn sec" id="verMas" style="justify-self:center">Ver ${lista.length - vis.length} más</button>` : "")
    : `<div class="vacio">${ico(hayFiltro ? "i-buscar" : "i-check")}<b>${hayFiltro ? "Nada coincide" : {atender: "No hay pendientes", confirmar: "Nada por revisar", proceso: "Nadie está atendiendo algo ahora", terminados: "Nada atendido en los últimos 30 días", todos: "Aún no hay reportes"}[FILTRO.tab]}</b>
      ${hayFiltro ? "Prueba con otra palabra o quita los filtros." : "Cuando llegue algo nuevo aparecerá aquí solo."}</div>`;
}
async function clicTarjeta(e) {
  if (e.target.id === "verMas") { FILTRO.limite += 30; pintarLista(false); return; }
  const t = e.target.closest(".tj"); if (!t) return;
  const f = D.filas.find(x => x.id === +t.dataset.id);
  const b = e.target.closest("button[data-a]");
  if (!b) { if (!e.target.closest("a")) location.hash = `#reporte/${f.id}`; return; }
  b.disabled = true;
  try {
    if (b.dataset.a === "confirmar") await confirmarIA(f);
    else if (b.dataset.a === "tomar") await tomar(f);
    else { const [dst, , msg] = ACCION[f.estado]; if (await moverEstado(f, dst, msg) === false) { b.disabled = false; return; } }
    t.classList.add("sale"); await espera(330); await refrescar();
  } catch (err) { b.disabled = false; aviso(err.message, {err: true}); }
}
document.addEventListener("keydown", e => {
  const enCampo = e.target.closest("input,textarea,select,[contenteditable]");
  if (e.key === "Enter" && e.target.classList?.contains("tj")) location.hash = `#reporte/${e.target.dataset.id}`;
  if (enCampo || e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
  if (e.key === "n") { e.preventDefault(); location.hash = "#nuevo"; }
  if (e.key === "/" && $("q")) { e.preventDefault(); $("q").focus(); }
});

// ======================= ASIGNACIÓN =======================
const EST = {turno: ["En turno", "ok"], sin_senales: ["Aún no entra al sistema", "rev"], fuera: ["Fuera de turno", ""], ausente: ["No vino hoy", "urg"]};
const estadoDe = p => p.estado === "fuera" && p.entra ? `Entra ${p.entra.includes(" ") ? p.entra : "a las " + p.entra}` : EST[p.estado][0];
const DIAS_T = {L: "lunes", M: "martes", X: "miércoles", J: "jueves", V: "viernes", S: "sábado", D: "domingo"};
const atiendeTxt = p => p.atiende.length ? p.atiende.join(", ") : "Atiende de todo";
const turnoTxt = p => [p.turno ? p.turno.replace("-", " a ") : "Sin horario fijo", !p.dias || p.dias.length === 7 ? "" : p.dias === "LMXJV" ? "lunes a viernes" : p.dias === "LMXJVS" ? "lunes a sábado" : [...p.dias].map(d => DIAS_T[d]).join(", ")].filter(Boolean).join(" · ");
const ORDEN_EST = {turno: 0, sin_senales: 1, fuera: 2, ausente: 3};
const ASIG = {todos: new Set()};                 // personas con la lista completa abierta
let ARRASTRE = null;
async function hacer(fn, msg) { try { const x = await fn(); await refrescar(); if (msg) aviso(typeof msg === "function" ? msg(x) : msg); return x ?? true; } catch (e) { aviso(e.message, {err: true}); await refrescar().catch(() => {}); return null; } }
const tomar = async f => { await api(`/api/reportes/${f.id}/tomar`, {method: "POST"}); aviso("Es tuyo. Quedó en proceso."); };
const marcarFalta = (id, falta) => hacer(() => api(`/api/equipo/${id}`, {method: "PATCH", body: {ausente: falta}}), x => {
  const n = x.movidos.de_ausentes + x.movidos.asignados, q = id === YO.id ? "" : persona(id)?.nombre + ": ";
  return falta ? `${q}hoy no viene. ${n ? `${n} ${n === 1 ? "reporte pasó" : "reportes pasaron"} a otras personas.` : "No tenía reportes que pasar."}` : `${q}hoy sí está. Ya puede recibir reportes.`;
});
const quienesPueden = f => D.equipo.filter(p => p.recibe || p.id === f.asignado_id).sort((a, b) => {
  const k = p => ORDEN_EST[p.estado] * 100 + (f.estado === "Por revisar" && p.atiende.includes(CFG.revisar) ? 0 : p.atiende.includes(f.tipo) ? 10 : p.atiende.length ? 40 : 20) + p.abiertos;
  return k(a) - k(b);
});
async function asignarA(f, uid, nota = "") {
  const antes = f.asignado_id, quien = uid && persona(uid)?.nombre;
  return hacer(async () => {
    const x = await api(`/api/reportes/${f.id}/asignar`, {method: "POST", body: {usuario_id: uid || null, nota}});
    if (!uid) await api("/api/reportes/repartir", {method: "POST"});
    aviso(uid ? `#${f.id} es de ${uid === YO.id ? "ti" : quien}.` : `El sistema volvió a asignar el #${f.id}.`, {deshacer: async () => { await hacer(() => api(`/api/reportes/${f.id}/asignar`, {method: "POST", body: {usuario_id: antes || null}})); }});
    return x;
  });
}
/** Pregunta a quién y lo asigna. Devuelve el reporte cambiado, o null. */
function elegirResponsable(f) {
  const d = $("dAsignar"), ps = quienesPueden(f), rec = ps.find(p => p.estado === "turno" && p.id !== f.asignado_id);
  $("asSub").textContent = `#${f.id} · ${f.tipo}${f.area !== SE ? " · " + f.area : ""}`; $("asNota").value = "";
  $("asLista").innerHTML = ps.map(p => `<button type="submit" value="${p.id}" class="as-p" ${p.id === f.asignado_id ? "disabled" : ""}>${avatar(p.nombre, "chico")}<span class="t"><b>${esc(p.nombre)}${p.id === YO.id ? " (tú)" : ""}</b><small>${esc(estadoDe(p))} · ${p.abiertos} ${p.abiertos === 1 ? "pendiente" : "pendientes"} · ${esc(atiendeTxt(p))}</small></span>
    ${p.id === f.asignado_id ? `<span class="insignia">Lo tiene</span>` : p === rec ? `<span class="insignia ok">Recomendado</span>` : ""}</button>`).join("")
    || `<p class="mut">Nadie recibe reportes todavía. Actívalo en Equipo.</p>`;
  $("asAuto").hidden = !f.asignado_id || f.asignado_por === "automático";
  d.returnValue = ""; d.showModal(); d.querySelector(".as-p:not(:disabled)")?.focus();
  return new Promise(ok => d.addEventListener("close", async () => { const v = d.returnValue; ok(v === "auto" ? await asignarA(f, null) : +v ? await asignarA(f, +v, $("asNota").value) : null); }, {once: true}));
}
function vAsignacion(r, anim = true) {
  const ab = D.filas.filter(abierto).sort((a, b) => (b.estado === "En proceso") - (a.estado === "En proceso") || (b.bucket === "urgente") - (a.bucket === "urgente") || orden(a, b));
  const sin = ab.filter(f => !f.asignado_id), de = id => ab.filter(f => f.asignado_id === id), admin = YO.rol === "admin";
  const activos = D.equipo.filter(p => p.recibe || de(p.id).length).sort((a, b) => ORDEN_EST[a.estado] - ORDEN_EST[b.estado] || b.abiertos - a.abiertos || a.nombre.localeCompare(b.nombre));
  const resto = D.equipo.filter(p => !activos.includes(p)), enTurno = activos.filter(p => p.estado === "turno").length, faltan = activos.filter(p => p.estado === "ausente").length;
  const urg = ab.filter(f => f.bucket === "urgente").length, max = Math.max(6, ...activos.map(p => p.abiertos));
  const mini = f => `<li class="asig${f.vencido ? " tarde" : ""}" draggable="true" data-rep="${f.id}" style="--c:${colorTipo(f.tipo)}"><span class="ic">${icoTipo(f.tipo)}</span>
    <a href="#reporte/${f.id}" draggable="false"><b>${esc(f.tipo)}${f.area !== SE ? " · " + esc(f.area) : ""}</b><small>${f.bucket === "urgente" ? `<em class="u">Urgente</em> · ` : ""}${f.estado === "En proceso" ? `<em class="p">En proceso</em> · ` : f.estado === "Por revisar" ? "Por revisar · " : ""}${esc(hace(f.fecha).replace("hace ", ""))}${f.vencido ? " · pasó su tiempo" : ""}</small></a>
    <button type="button" class="icono" data-pasar="${f.id}" aria-label="${f.asignado_id ? "Pasar" : "Asignar"} el reporte ${f.id}" title="${f.asignado_id ? "Pasar a otra persona" : "Asignar"}">${ico(f.asignado_id ? "i-pasar" : "i-asignar")}</button></li>`;
  const alto = scrollY;
  $("vista").innerHTML = `
  <div class="encabezado"><div><h1>Asignación</h1><p>Los reportes se reparten solos. Para cambiar uno, arrástralo a otra persona o usa su botón.</p></div>
    ${sin.length ? `<button class="btn pri" id="aRepartir">${ico("i-chispa")}Repartir ${sin.length === 1 ? "el que falta" : `los ${sin.length} que faltan`}</button>` : ""}</div>
  <div class="as-cifras"><span><b>${enTurno}</b> en turno</span>${faltan ? `<span class="urg"><b>${faltan}</b> ${faltan === 1 ? "no vino" : "no vinieron"}</span>` : ""}<span><b>${ab.length}</b> ${ab.length === 1 ? "reporte abierto" : "reportes abiertos"}</span><span class="${urg ? "urg" : ""}"><b>${urg}</b> ${urg === 1 ? "urgente" : "urgentes"}</span><span class="${sin.length ? "amb" : ""}"><b>${sin.length}</b> sin responsable</span></div>
  ${sin.length ? `<section class="caja sin-resp" data-suelta="0"><header><h2>Sin responsable</h2></header><p class="mut peq">${esc(sin[0].asignado_motivo || "Todavía no se reparten.")}</p><ul class="asigs ancha">${sin.slice(0, ASIG.todos.has(0) ? 999 : 6).map(mini).join("")}</ul>${sin.length > 6 && !ASIG.todos.has(0) ? `<button class="btn texto chico" data-todos="0">Ver ${sin.length - 6} más</button>` : ""}</section>` : ""}
  <div class="tablero">${activos.map((p, i) => { const xs = de(p.id), ver = ASIG.todos.has(p.id) ? xs : xs.slice(0, 4), [, cl] = EST[p.estado];
    return `<section class="caja gente${p.estado === "turno" ? "" : " baja"}${anim ? " entra" : ""}" style="--i:${i}" data-suelta="${p.id}" aria-label="${esc(p.nombre)}">
      <header>${avatar(p.nombre)}<div class="t"><h2>${esc(p.nombre)}${p.id === YO.id ? " (tú)" : ""}</h2><span class="insignia ${cl}"><span class="punto"></span>${esc(estadoDe(p))}</span></div>
        ${admin || p.id === YO.id ? `<button type="button" class="icono" data-gente="${p.id}" aria-haspopup="menu" aria-label="Opciones de ${esc(p.nombre)}">${ico("i-mas")}</button>` : ""}</header>
      <p class="peq mut que">${esc(atiendeTxt(p))}</p>
      <div class="carga" title="${xs.length} abiertos"><span class="pista"><i style="width:${xs.length / max * 100}%"></i></span><b>${xs.length}</b></div>
      ${xs.length ? `<ul class="asigs">${ver.map(mini).join("")}</ul>${xs.length > ver.length ? `<button class="btn texto chico" data-todos="${p.id}">Ver ${xs.length - ver.length} más</button>` : ""}` : `<p class="libre">${p.estado === "ausente" ? "Sus reportes pasaron a otras personas" : "Sin pendientes"}</p>`}</section>`; }).join("")}</div>
  ${!activos.length ? `<div class="vacio">${ico("i-equipo")}<b>Nadie recibe reportes todavía</b>${admin ? `<a class="btn sec" href="#equipo">Ir a Equipo</a>` : "Pide a un administrador que active a las personas."}</div>` : ""}
  ${resto.length ? `<p class="mut peq" style="margin-top:18px">No reciben reportes: ${resto.map(p => esc(p.nombre)).join(", ")}.${admin ? ` Se cambia en <a href="#equipo">Equipo</a>.` : ""}</p>` : ""}`;
  if (!anim) scrollTo(0, alto);
  $("aRepartir")?.addEventListener("click", ev => { ev.target.disabled = true; hacer(() => api("/api/reportes/repartir", {method: "POST"}), x => { const n = x.asignados + x.de_ausentes; return n ? `${n} ${n === 1 ? "reporte asignado" : "reportes asignados"}.` : "Nadie de los que están hoy atiende esos tipos. Asígnalos a mano o cambia quién los atiende en Equipo."; }); });
}
document.addEventListener("click", async e => {
  if (ruta().v !== "asignacion") return;
  const b = e.target.closest("[data-pasar],[data-todos],[data-gente]"); if (!b) return $("menuG")?.remove();
  if (b.dataset.pasar) return elegirResponsable(D.filas.find(f => f.id === +b.dataset.pasar));
  if (b.dataset.todos) { ASIG.todos.add(+b.dataset.todos); return vAsignacion(ruta(), false); }
  const abierto_ = $("menuG")?.dataset.de === b.dataset.gente; $("menuG")?.remove(); if (abierto_) return;
  const p = persona(+b.dataset.gente), m = document.createElement("div"); m.id = "menuG"; m.className = "menu-g"; m.dataset.de = p.id;
  m.innerHTML = `<button type="button" data-o="falta">${ico(p.ausente ? "i-check" : "i-x")}${p.ausente ? "Sí vino hoy" : "No vino hoy"}</button>${YO.rol === "admin" ? `<button type="button" data-o="cfg">${ico("i-lapiz")}Qué atiende y su turno</button>` : ""}<a href="#reportes/todos/${p.id === YO.id ? "mios" : p.id}">${ico("i-reportes")}Ver sus reportes</a>`;
  b.closest("section").append(m); m.querySelector("button").focus();
  m.onclick = ev => { const o = ev.target.closest("[data-o]")?.dataset.o; if (!o) return; m.remove(); o === "falta" ? marcarFalta(p.id, !p.ausente) : configurarPersona(p); };
});
// arrastrar un reporte hasta otra persona (con el dedo se usa el botón)
document.addEventListener("dragstart", e => { const x = e.target.closest?.("[data-rep]"); if (!x) return; ARRASTRE = +x.dataset.rep; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", "#" + ARRASTRE); x.classList.add("va-en-aire"); $("vista").classList.add("soltando"); });
document.addEventListener("dragover", e => { const z = ARRASTRE && e.target.closest?.("[data-suelta]"); document.querySelectorAll(".aqui").forEach(x => x !== z && x.classList.remove("aqui")); if (z && +z.dataset.suelta) { e.preventDefault(); z.classList.add("aqui"); } });
document.addEventListener("dragend", () => { ARRASTRE = null; document.querySelectorAll(".aqui,.va-en-aire").forEach(x => x.classList.remove("aqui", "va-en-aire")); $("vista").classList.remove("soltando"); });
document.addEventListener("drop", e => {
  const z = ARRASTRE && e.target.closest?.("[data-suelta]"); if (!z) return; e.preventDefault();
  const f = D.filas.find(x => x.id === ARRASTRE), uid = +z.dataset.suelta; ARRASTRE = null;
  if (f && uid && uid !== f.asignado_id) asignarA(f, uid);
});
// ---------- qué atiende cada quien, su turno y sus días ----------
function configurarPersona(p, luego) {
  const d = $("dAtiende"), ops = [...CFG.tipos.filter(t => t !== "Otro"), "Otro", CFG.revisar], [a, b] = (p.turno || "-").split("-");
  $("atTit").textContent = p.nombre; $("atRecibe").checked = p.recibe;
  $("atTipos").innerHTML = ops.map(t => `<button type="button" class="chip" data-v="${esc(t)}" aria-pressed="${p.atiende.includes(t)}">${t === CFG.revisar ? ico("i-chispa") : icoTipo(t)}${esc(t)}</button>`).join("");
  $("atDias").innerHTML = Object.entries(DIAS_T).map(([k, n]) => `<button type="button" class="chip" data-v="${k}" title="${n}" aria-label="${n}" aria-pressed="${!p.dias || p.dias.includes(k)}">${k}</button>`).join("");
  $("atDe").value = a; $("atA").value = b;
  const pinta = () => { $("atMas").hidden = !$("atRecibe").checked; $("atNota").textContent = $("atTipos").querySelector('[aria-pressed="true"]') ? "Solo recibe lo marcado (y lo parecido, si no hay nadie más)." : "Sin nada marcado, atiende de todo."; };
  d.onclick = e => { const c = e.target.closest(".chip"); if (c) { c.setAttribute("aria-pressed", c.getAttribute("aria-pressed") !== "true"); pinta(); } };
  $("atRecibe").onchange = pinta; pinta();
  $("fAtiende").onsubmit = async e => {
    if (e.submitter?.value !== "si") return;
    e.preventDefault();
    const el = c => [...$(c).querySelectorAll('[aria-pressed="true"]')].map(x => x.dataset.v), dias = el("atDias").join(""), t1 = $("atDe").value, t2 = $("atA").value;
    if (!t1 !== !t2) return aviso("Escribe las dos horas del turno, o deja las dos vacías.", {err: true});
    if (!dias) return aviso("Marca al menos un día.", {err: true});
    if (await hacer(() => api(`/api/equipo/${p.id}`, {method: "PATCH", body: {recibe: $("atRecibe").checked, atiende: el("atTipos"), turno: t1 ? `${t1}-${t2}` : "", dias: dias.length === 7 ? "" : dias}}), `Listo: se guardó lo que atiende ${p.nombre}.`)) { d.close(); luego?.(); }
  };
  d.showModal();
}

// ======================= COMPARTIR =======================
function textoCompartir(f) {                     // sin el teléfono ni el correo de quien avisó
  return `Reporte #${f.id}: ${f.tipo}${f.area !== SE ? " en " + f.area : ""}\n«${f.mensaje.slice(0, 500)}»\nUrgencia: ${f.prioridad} · Estado: ${f.estado}${nombreDe(f) ? " · Responsable: " + nombreDe(f) : ""}\nLlegó: ${fechaLarga(f.fecha)}`;
}
function compartir(f, luego) {
  const d = $("dCompartir"), ya = new Set((f.compartido || []).map(c => c.usuario_id)), con = new Set();
  const gente = D.equipo.filter(p => p.id !== YO.id);
  $("coSub").textContent = `#${f.id} · ${f.tipo}${f.area !== SE ? " · " + f.area : ""}`; $("coNota").value = ""; $("coEdita").checked = false; $("coEditaF").hidden = !f.editable;
  const pinta = () => { $("coGente").innerHTML = gente.map(p => `<button type="button" class="chip" data-p="${p.id}" aria-pressed="${con.has(p.id)}">${avatar(p.nombre, "mini-a")}${esc(p.nombre)}${ya.has(p.id) ? " ✓" : ""}</button>`).join("") || `<p class="mut">Aún no hay más cuentas en el equipo.</p>`; $("coOk").disabled = !con.size; $("coOk").textContent = con.size > 1 ? `Compartir con ${con.size} personas` : con.size ? `Compartir con ${primerNombre(persona([...con][0]).nombre)}` : "Compartir"; };
  $("coGente").onclick = e => { const b = e.target.closest("[data-p]"); if (!b) return; const id = +b.dataset.p; con.has(id) ? con.delete(id) : con.add(id); pinta(); $("coGente").querySelector(`[data-p="${id}"]`).focus(); };
  pinta();
  const txt = textoCompartir(f), url = enlace(f.id), todo = `${txt}\n${url}`;
  $("coWa").href = "https://wa.me/?text=" + encodeURIComponent(todo);
  $("coCorreo").href = `mailto:?subject=${encodeURIComponent(`Reporte #${f.id}: ${f.tipo}`)}&body=${encodeURIComponent(todo.replace(/\n/g, "\r\n"))}`;
  const copiar = async (t, m) => { try { await navigator.clipboard.writeText(t); aviso(m); } catch { aviso("El navegador no dejó copiar.", {err: true}); } };
  $("coCopiar").onclick = () => copiar(todo, "Copiado. Pégalo donde quieras."); $("coEnlace").onclick = () => copiar(url, "Enlace copiado.");
  $("coMas").hidden = !navigator.share; $("coMas").onclick = () => navigator.share({title: `Reporte #${f.id}`, text: txt, url}).catch(() => {});
  $("fCompartir").onsubmit = async e => {
    if (e.submitter?.value !== "si") return;
    e.preventDefault();
    const x = await hacer(() => api(`/api/reportes/${f.id}/compartir`, {method: "POST", body: {usuarios: [...con], nota: $("coNota").value, puede_editar: $("coEdita").checked}}), "Compartido. Le aparece en «Para ti».");
    if (x) { d.close(); luego?.(x); }
  };
  d.showModal();
}

// ======================= DETALLE =======================
const DET = {R: null, edit: {}, sucio: false};
const PASOS = ["Por revisar", "Pendiente", "En proceso", "Atendido"];
async function vDetalle(r, anim = true) {
  const id = +r.a;
  if (anim) $("vista").innerHTML = `<div class="esqueleto" style="height:80px;margin-bottom:18px"></div><div class="esqueleto" style="height:260px"></div>`;
  let R;
  try { R = await api(`/api/reportes/${id}`); }
  catch (e) { $("vista").innerHTML = `<a class="atras" href="#reportes">${ico("i-atras")}Reportes</a><div class="vacio">${ico("i-alerta")}<b>No se encontró el reporte</b>${esc(e.message)}</div>`; return; }
  if (ruta().v !== "reporte" || +ruta().a !== id) return;
  DET.R = R; DET.edit = {tipo: R.tipo, area: R.area, persona: R.persona, prioridad: R.prioridad}; DET.sucio = false;
  const tabDe = {"Por revisar": "confirmar", "Pendiente": "atender", "En proceso": "proceso", "Atendido": "terminados"}[R.estado] || "todos";
  const idx = PASOS.indexOf(R.estado);
  const sig = CFG.transiciones[R.estado] || {};
  const principal = R.estado === "Por revisar" ? null : ACCION[R.estado]?.[0];
  const acciones = (R.estado === "Pendiente" && !esMio(R) ? `<button class="btn ${R.editable ? "sec" : "pri"}" data-tomar>Yo lo atiendo</button>` : "") + (!R.editable ? "" : (R.estado === "Por revisar" ? `<button class="btn pri" data-confirmar>${ico("i-check")}Sí, es correcto</button>` : "")
    + Object.entries(sig).filter(([d]) => !(R.estado === "Por revisar" && d === "Pendiente")).map(([d, ev]) =>
      `<button class="btn ${d === principal ? "pri" : d === "Cancelado" ? "texto" : "sec"}" data-dst="${esc(d)}">${esc(d === principal ? ACCION[R.estado][1] : CFG.eventos[ev] || d)}</button>`).join(""));
  const resp = nombreDe(R), motivo = R.asignado_por === "automático" ? R.asignado_motivo : R.asignado_por ? `Lo asignó ${R.asignado_por}${R.asignado_motivo ? `: ${R.asignado_motivo}` : ""}` : R.asignado_motivo;
  const conf = R.ia.tipo;
  const historial = R.historial.map(h => {
    const txt = h.evento === "asignar" ? `${h.usuario === "automático" ? "El sistema lo asignó a" : h.usuario + " lo asignó a"} ${h.nota || "nadie"}` : h.evento === "compartir" ? `${h.usuario} lo compartió. ${h.nota || ""}` : h.evento === "ingreso" ? (h.usuario === "IA" ? "Llegó el reporte y la IA lo clasificó" : `Lo registró ${h.usuario}`)
      : `${CFG.eventos[h.evento] || h.evento} → ${h.destino} · ${h.usuario}`;
    return `<li>${esc(txt)}<small>${esc(fechaLarga(h.fecha))}</small></li>`;
  }).join("");
  const situacion = R.estado === "Atendido" ? (R.a_tiempo === "Sí" ? `<span class="insignia ok">A tiempo</span>` : `<span class="insignia urg">Fuera de tiempo</span>`)
    : R.estado === "Cancelado" ? `<span class="insignia">Cancelado</span>` : R.vencido ? `<span class="insignia ven">Pasó su tiempo</span>` : `<span class="insignia ok">En tiempo</span>`;
  $("vista").innerHTML = `
  <a class="atras" href="#reportes/${tabDe}">${ico("i-atras")}Reportes</a>
  <div class="det-cab"><span class="ic" style="--c:${colorTipo(R.tipo)}">${icoTipo(R.tipo)}</span>
    <div class="t"><h1>${esc(R.tipo)}${R.area !== "Sin especificar" ? " · " + esc(R.area) : ""}</h1>
      <div class="ins">${R.prioridad === "Alta" || R.bucket === "urgente" ? `<span class="insignia urg">Urgente</span>` : ""}${CERR.includes(R.estado) || R.vencido ? situacion : ""}<span class="mut">Reporte #${R.id} · llegó ${esc(hace(R.fecha))}</span></div></div></div>
  ${!R.editable ? `<div class="nota-hoja">${ico("i-llave-cand")}<span>Este reporte está en <b>«${esc(R.hoja?.nombre || "")}»</b>, la hoja de ${esc(R.hoja?.dueno_nombre || "otra persona")}. Puedes verlo, compartirlo o tomarlo; para cambiar sus datos hay que tenerlo asignado.</span></div>` : ""}
  <section class="caja${anim ? " entra" : ""}" style="margin-bottom:18px"><h2>Seguimiento</h2>
    ${R.estado === "Cancelado" ? `<p class="mut" style="margin-bottom:12px">Este reporte se canceló. Puedes reabrirlo si fue un error.</p>` :
    `<div class="pasos">${PASOS.map((p, i) => `<div class="paso ${i < idx ? "hecho" : i === idx ? "actual" : ""}"><span class="bola">${i < idx ? ico("i-check") : ""}</span>${p}</div>`).join("")}</div>`}
    <div class="quien">${resp ? avatar(resp) : `<span class="avatar nadie">?</span>`}<div class="t"><b>${resp ? (esMio(R) ? "Te toca a ti" : esc(resp)) : "Sin responsable"}</b><small>${esc(motivo || "Todavía no se asigna.")}</small></div>
      ${CERR.includes(R.estado) ? "" : `<button class="btn texto chico" id="dPasar">${resp ? "Cambiar" : "Asignar"}</button>`}<button class="btn sec chico" id="dCompartirB">${ico("i-compartir")}Compartir</button></div>
    ${acciones ? `<div class="acciones" style="margin-top:16px" id="dAcc">${acciones}</div>` : ""}</section>
  <div class="det-grid">
    <div class="pila">
      <section class="caja${anim ? " entra" : ""}" style="--i:1"><h2>Mensaje</h2><div class="cita">${esc(R.mensaje)}</div>
        ${R.adjunto ? `<p class="mut peq" style="margin-top:8px">Llegó con un archivo (${esc(R.adjunto)}). Ábrelo en WhatsApp para verlo.</p>` : ""}
        ${R.solucion || R.estado === "Atendido" ? `<div class="solucion"><div><span>Cómo se resolvió</span><p>${R.solucion ? esc(R.solucion) : `<span class="mut">Nadie lo anotó.</span>`}</p></div>${R.editable ? `<button class="btn texto chico" id="dSol">${R.solucion ? "Editar" : "Anotar"}</button>` : ""}</div>` : ""}
        <div class="datos"><div><span>Llegó</span><b>${esc(fechaLarga(R.fecha))}</b></div><div><span>Canal</span><b>${esc(R.canal)}</b></div>
          ${R.remitente ? `<div><span>Remitente</span><b>${esc(R.remitente)}</b></div>` : ""}
          <div><span>Hoja</span><b>${esc(R.hoja?.nombre || "—")}</b></div></div></section>
      <section class="caja${anim ? " entra" : ""}" style="--i:2" id="dClas"><h2>Datos</h2>
        <div class="datos-l" id="dCampos">${filasDatos(CAMPOS, true)}</div>
        <div class="acciones" style="margin-top:16px"><button class="btn pri" id="dGuardar" disabled>Guardar cambios</button><button class="btn texto" id="dDescartar" hidden>Descartar</button></div>
        <p class="ayuda" style="margin-top:8px">El sistema estaba ${Math.round(conf.confianza * 100)}% seguro del tipo. Si lo corriges, aprende.</p></section>
    </div>
    <div class="pila">
      ${R.compartido.length ? `<section class="caja"><h2>Compartido con</h2><div class="comp-l">${R.compartido.map(c => `<div>${avatar(c.nombre, "chico")}<span class="t"><b>${esc(c.nombre)}${c.usuario_id === YO.id ? " (tú)" : ""}</b><small>${c.puede_editar ? "Puede cambiarlo" : "Solo lo ve"} · ${c.visto ? "ya lo vio" : "aún no lo abre"}${c.nota ? ` · «${esc(c.nota)}»` : ""}</small></span>${R.editable || c.por_id === YO.id || c.usuario_id === YO.id ? `<button class="icono" data-quitar="${c.usuario_id}" aria-label="Dejar de compartir con ${esc(c.nombre)}" title="Dejar de compartir">${ico("i-x")}</button>` : ""}</div>`).join("")}</div></section>` : ""}
      ${R.parecidos.length ? `<section class="caja"><h2>Avisan de lo mismo</h2><div class="lista-mini">${R.parecidos.map(x => `<a href="#reporte/${x.id}"><span class="t"><b>#${x.id} · ${esc(x.estado)}</b><small>${esc(x.mensaje.slice(0, 110))}</small></span>${ico("i-flecha")}</a>`).join("")}</div></section>` : ""}
      <section class="caja${anim ? " entra" : ""}" style="--i:4"><h2>Historial</h2><ul class="tiempo">${historial}</ul>
        <p class="ayuda" style="margin-top:12px">${R.estado === "Atendido" ? `Se resolvió en ${duracion(R.min_para_resolver)}` : !CERR.includes(R.estado) ? `Lleva ${duracion(R.espera_min)} esperando` : "Cancelado"} · tiempo objetivo: ${duracion(R.objetivo_min)}</p></section>
      ${YO.rol === "admin" ? `<div><button class="btn texto chico" id="dBorrar">${ico("i-basura")}Eliminar reporte</button></div>` : ""}
    </div>
  </div>`;
  activarOtros($("dCampos"), (k, v) => { DET.edit[k] = v; pintarCampos(); abrirDato($("dCampos"), k, false); });
  pintarCampos();
  $("dCampos").onclick = e => { if (!R.editable || clicDato($("dCampos"), e)) return; const b = e.target.closest("[data-v]"); if (!b) return; const k = b.closest("[data-campo]").dataset.campo; DET.edit[k] = b.dataset.v; pintarCampos(); abrirDato($("dCampos"), k, false); $("dCampos").querySelector(`[data-fila="${k}"] .dato-b`).focus({preventScroll: true}); };
  if (!R.editable) { $("dCampos").classList.add("fijo"); $("dCampos").querySelectorAll("button,input").forEach(b => b.disabled = true); $("dGuardar").hidden = true; }
  $("dGuardar").onclick = guardarDetalle;
  $("dDescartar").onclick = () => { DET.edit = {tipo: R.tipo, area: R.area, persona: R.persona, prioridad: R.prioridad}; pintarCampos(); };
  $("dPasar")?.addEventListener("click", () => elegirResponsable(R));
  $("dCompartirB").onclick = () => compartir(R, () => vDetalle(ruta(), false));
  if (r.b === "compartir") { history.replaceState(null, "", "#reporte/" + R.id); compartir(R, () => vDetalle(ruta(), false)); }
  $("dSol")?.addEventListener("click", async () => { const t = await pedirTexto("¿Cómo se resolvió?", R.solucion || ""); if (t != null) hacer(() => patch(R.id, "solucion", t), "Anotado."); });
  $("vista").querySelectorAll("[data-quitar]").forEach(b => b.onclick = () => hacer(() => api(`/api/reportes/${R.id}/compartir/${b.dataset.quitar}`, {method: "DELETE"}), "Ya no está compartido.").then(() => vDetalle(ruta(), false)));
  if ($("dAcc")) $("dAcc").onclick = async e => {
    const b = e.target.closest("button"); if (!b) return;
    try {
      if (b.hasAttribute("data-tomar")) await tomar(R);
      else if (b.hasAttribute("data-confirmar")) await confirmarIA(R);
      else if (b.dataset.dst === "Cancelado" && !(await pregunta("¿Cancelar este reporte?", "Úsalo si fue un error o un duplicado. Se puede reabrir después.", "Sí, cancelar"))) return;
      else await moverEstado(R, b.dataset.dst, b.dataset.dst === "Cancelado" ? "Reporte cancelado." : (ACCION[R.estado]?.[0] === b.dataset.dst ? ACCION[R.estado][2] : `Ahora está «${b.dataset.dst}».`));
      await refrescar();
    } catch (err) { aviso(err.message, {err: true}); }
  };
  $("dBorrar")?.addEventListener("click", async () => {
    if (!(await pregunta("¿Eliminar este reporte?", "Se borra junto con su historial. No se puede deshacer.", "Eliminar"))) return;
    try { await api(`/api/reportes/${R.id}`, {method: "DELETE"}); aviso("Reporte eliminado."); location.hash = "#reportes/" + tabDe; } catch (err) { aviso(err.message, {err: true}); }
  });
  if (r.b === "editar" && anim) setTimeout(() => $("dClas").scrollIntoView({behavior: quieto ? "auto" : "smooth", block: "start"}), 250);
}
function pintarCampos() {
  const R = DET.R;
  document.querySelectorAll("#dCampos [data-campo]").forEach(g => g.querySelectorAll("[data-v]").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === DET.edit[g.dataset.campo])));
  CAMPOS.forEach(([k]) => { pintarOtro($("dCampos"), k, DET.edit[k]); const duda = R.estado === "Por revisar" && k !== "prioridad" && DET.edit[k] === R.ia[k]?.valor && R.ia[k].confianza < CFG.umbral; pintarDato($("dCampos"), k, DET.edit[k], DET.edit[k] !== R[k] ? "Sin guardar" : duda ? "¿Es correcto?" : "", duda); });
  DET.sucio = Object.keys(DET.edit).some(k => DET.edit[k] !== R[k]);
  $("dGuardar").disabled = !DET.sucio; $("dDescartar").hidden = !DET.sucio;
}
async function guardarDetalle() {
  const R = DET.R, b = $("dGuardar"); b.disabled = true; b.innerHTML = `<span class="gira"></span>Guardando…`;
  try {
    for (const k of Object.keys(DET.edit)) if (DET.edit[k] !== R[k]) await patch(R.id, k, DET.edit[k]);
    DET.sucio = false; aviso("Cambios guardados. La IA aprenderá de esto.");
    await refrescar(); vDetalle(ruta(), false);
  } catch (e) { aviso(e.message, {err: true}); b.disabled = false; b.textContent = "Guardar cambios"; }
}

// ======================= DESCARGAR =======================
const DES = {per: "hoy", fmt: "xlsx", desde: "", hasta: hoyTxt()};
const FORMATOS = [["xlsx", "Excel", "Todo en un archivo: resumen con gráficas, cada reporte, pendientes e historial.", []],
  ["pdf", "PDF", "Para imprimir o mandar por correo.", []], ["docx", "Word", "Un documento que se puede editar.", []], ["csv", "CSV", "Datos simples para otros programas.", []]];
function vDescargar() {
  const inf = D.piloto.informes;
  $("vista").innerHTML = `
  <div class="encabezado"><div><h1>Descargar reportes</h1><p>Elige el periodo y el formato.</p></div></div>
  <div class="pila">
    <section class="caja paso-d entra"><h2><span class="num">1</span>¿De qué periodo?</h2>
      <div class="chips" id="dPer">${[["hoy", "Hoy"], ["ayer", "Ayer"], ["semana", "Últimos 7 días"], ["mes", "Últimos 30 días"], ["todo", "Todo"], ["fechas", "Elegir fechas"]].map(([v, t]) =>
        `<button type="button" class="chip" data-v="${v}" aria-pressed="${v === DES.per}">${t}</button>`).join("")}</div>
      <div class="fechas" id="dFechas" ${DES.per === "fechas" ? "" : "hidden"}><div class="campo"><label for="dDesde">Desde</label><input class="entrada" type="date" id="dDesde" value="${DES.desde}"></div>
        <div class="campo"><label for="dHasta">Hasta</label><input class="entrada" type="date" id="dHasta" value="${DES.hasta}"></div></div>
      <div class="campo" style="max-width:440px"><label for="dDe">O descarga una hoja o un proyecto completo</label>
        <select class="entrada" id="dDe"><option value="">— Usar el periodo de arriba —</option>
          ${(D.proyectos || []).length ? `<optgroup label="Proyectos (varias hojas juntas)">${D.proyectos.map(x => `<option value="p${x.id}" ${DES.de === "p" + x.id ? "selected" : ""}>${esc(x.nombre)} · ${x.hojas.length} hojas</option>`).join("")}</optgroup>` : ""}
          <optgroup label="Hojas">${Object.values(D.hojas).sort((a, b) => b.propia - a.propia || b.id - a.id).map(h => `<option value="${h.id}" ${String(DES.de) === String(h.id) ? "selected" : ""}>${esc(h.nombre)}${h.propia ? " (tuya)" : h.compartida ? " (Entrada del área)" : " · " + esc(h.dueno_nombre)}</option>`).join("")}</optgroup>
        </select></div></section>
    <section class="caja paso-d entra" style="--i:1"><h2><span class="num">2</span>¿En qué formato?</h2>
      <div class="formatos" id="dFmt" role="radiogroup">${FORMATOS.map(([v, t, d, l]) => `<button type="button" class="formato" role="radio" data-v="${v}" aria-checked="${v === DES.fmt}">
        <b>${t}${v === "xlsx" ? ` <span class="insignia pri">Recomendado</span>` : ""}</b><span>${d}</span>${l.length ? `<ul>${l.map(x => `<li>${x}</li>`).join("")}</ul>` : ""}</button>`).join("")}</div></section>
    <div class="barra-guardar entra" style="--i:2;margin-top:0"><span class="ayuda" id="dResumen"></span><div class="acc"><button class="btn pri grande" id="dOk">${ico("i-descargar")}Descargar</button></div></div>
    <details class="caja entra plegado grande" style="--i:3" id="dSoltar"><summary>Subir un Excel que corregiste</summary>
      <p class="mut" style="margin:6px 0 14px">¿Descargaste una tabla, la corregiste o le agregaste filas en Excel? Súbela y el sistema actualiza lo que cambiaste y agrega lo nuevo.</p>
      <div class="soltar">${ico("i-descargar")}<span><b>Arrastra aquí tu archivo</b> (Excel o CSV)<br><span class="mut">o</span></span>
        <button class="btn sec" id="dAbrir" type="button">Elegir archivo</button><input type="file" id="dArchivo" accept=".xlsx,.csv,.tsv,.txt" hidden></div></details>
    <details class="caja entra plegado grande" style="--i:4"><summary>Informes de cada día</summary>
      <p class="mut" style="margin-bottom:10px">El sistema genera solo el Excel de cada día a las ${esc(D.piloto.proximo_informe.slice(11))}.</p>
      ${inf.length ? `<div class="lista-mini">${inf.map(n => `<a href="/api/piloto/informes/${encodeURIComponent(n)}" download><span class="ic" style="--c:#0e8a4f">${ico("i-descargar")}</span><span class="t"><b>${esc(n.replace("informe_", "Informe del ").replace(".xlsx", ""))}</b><small>Excel completo</small></span></a>`).join("")}</div>`
        : `<p class="ayuda">Todavía no hay informes guardados; el primero aparecerá hoy a las ${esc(D.piloto.proximo_informe.slice(11))}.</p>`}</details>
  </div>`;
  const resumen = () => { const de = DES.de ? (DES.de[0] === "p" ? "Proyecto «" + (D.proyectos.find(x => "p" + x.id === DES.de)?.nombre || "") + "»" : "Hoja «" + nombreHoja(+DES.de) + "»") : null;
    $("dResumen").textContent = `${de || ({hoy: "Reportes de hoy", ayer: "Reportes de ayer", semana: "Últimos 7 días", mes: "Últimos 30 días", todo: "Todo el registro", fechas: "Fechas elegidas"})[DES.per]} · ${FORMATOS.find(f => f[0] === DES.fmt)[1]}`; };
  $("dPer").onclick = e => { const b = e.target.closest("[data-v]"); if (!b) return; DES.per = b.dataset.v; $("dPer").querySelectorAll("[data-v]").forEach(x => x.setAttribute("aria-pressed", x === b)); $("dFechas").hidden = DES.per !== "fechas"; resumen(); };
  $("dFmt").onclick = e => { const b = e.target.closest("[data-v]"); if (!b) return; DES.fmt = b.dataset.v; $("dFmt").querySelectorAll("[data-v]").forEach(x => x.setAttribute("aria-checked", x === b)); resumen(); };
  $("dDesde").onchange = e => DES.desde = e.target.value; $("dHasta").onchange = e => DES.hasta = e.target.value;
  $("dDe").onchange = e => { DES.de = e.target.value; resumen(); };
  $("dAbrir").onclick = () => $("dArchivo").click();
  $("dArchivo").onchange = e => { Importar.abrir(e.target.files[0]); e.target.value = ""; };
  $("dOk").onclick = () => {
    let q = "periodo=" + (DES.per === "fechas" ? "todo" : DES.per);
    if (DES.de) q = DES.de[0] === "p" ? "proyecto=" + DES.de.slice(1) : "tabla=" + DES.de;
    else if (DES.per === "fechas") {
      if (!DES.desde && !DES.hasta) return aviso("Elige al menos una fecha.", {err: true});
      if (DES.desde && DES.hasta && DES.desde > DES.hasta) return aviso("La fecha «desde» va antes que «hasta».", {err: true});
      q += (DES.desde ? "&desde=" + DES.desde : "") + (DES.hasta ? "&hasta=" + DES.hasta : "");
    }
    const a = document.createElement("a"); a.href = `/api/exportar/${DES.fmt}?${q}`; a.download = ""; document.body.append(a); a.click(); a.remove();
    aviso("Preparando tu archivo… se descargará con la fecha en el nombre.");
  };
  resumen();
}

// ======================= EQUIPO (administradores) =======================
const ORIGEN = {local: "Cuenta propia", microsoft: "Microsoft", google: "Google"};
async function vEquipo() {
  if (YO.rol !== "admin") { $("vista").innerHTML = `<div class="vacio">${ico("i-llave-cand")}<b>Solo para administradores</b>Pide a un administrador que te dé acceso.</div>`; return; }
  $("vista").innerHTML = `
  <div class="encabezado"><div><h1>Equipo</h1><p>Quién puede entrar y qué atiende cada persona.</p></div>
    <button class="btn pri" id="eAbrir">${ico("i-nuevo")}Agregar persona</button></div>
  <div id="eTemporal"></div>
  <form class="caja" id="eForm" hidden novalidate style="margin-bottom:18px"><h2>Agregar persona</h2>
    <div class="form-linea" style="margin-top:12px">
      <div class="campo"><label for="eNombre">Nombre</label><input class="entrada" id="eNombre" autocomplete="off" required></div>
      <div class="campo"><label for="eUsuario">Usuario</label><input class="entrada" id="eUsuario" autocapitalize="none" spellcheck="false" autocomplete="off" required></div>
      <div class="campo"><label for="eCorreo">Correo <span class="mut peq">(opcional)</span></label><input class="entrada" id="eCorreo" type="email" autocomplete="off"></div>
      <div class="campo"><span class="etq">Rol</span><div class="segmento" id="eRol"><button type="button" data-v="equipo" aria-pressed="true">Equipo</button><button type="button" data-v="admin" aria-pressed="false">Administrador</button></div></div>
    </div>
    <div class="acciones" style="margin-top:16px"><button class="btn pri" id="eCrear">Crear y obtener enlace</button><button type="button" class="btn texto" id="eCancelar">Cancelar</button></div>
  </form>
  <section class="caja"><div class="personas" id="ePersonas"><div class="esqueleto" style="height:60px"></div></div></section>
  <section class="caja" style="margin-top:18px"><h2>Seguridad del equipo</h2><div id="eSeg"></div>
    <details class="plegado" id="eAcc"><summary>Quién ha entrado y qué cambió</summary><div id="eAccesos"></div></details>
    <details class="plegado"><summary>Guardar una copia fuera del servidor</summary>
      <p class="mut">El sistema ya se respalda solo cada hora, pero en el mismo servidor. Descarga una copia de vez en cuando y guárdala en otro lugar seguro: contiene todos los reportes (sin contraseñas).</p>
      <form id="eCopia" class="form-linea" novalidate><div class="campo"><label for="eCopiaC">Confirma tu contraseña</label><input class="entrada" id="eCopiaC" type="password" autocomplete="current-password"></div><div><button class="btn sec">${ico("i-descargar")}Descargar copia</button></div></form></details>
    <details class="plegado"><summary>Entrar con la cuenta de la organización</summary><p class="mut">${CFG.proveedores.length
    ? `Las personas pueden entrar con su cuenta de ${esc(CFG.proveedores.join(" o "))}. Si su correo aún no está en la lista, se agregan solas con rol «Equipo».`
    : "Se puede usar la cuenta de Microsoft 365 o Google Workspace en lugar de otra contraseña. Lo configura quien administra esas cuentas; los pasos están en el README, sección «Cuenta institucional»."}</p></details></section>`;
  let rol = "equipo";
  $("eAbrir").onclick = () => { $("eForm").hidden = false; $("eNombre").focus(); };
  $("eCancelar").onclick = () => { $("eForm").hidden = true; $("eForm").reset(); };
  $("eNombre").oninput = () => { if (!$("eUsuario").dataset.t) $("eUsuario").value = primerNombre($("eNombre").value).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9._-]/g, ""); };
  $("eUsuario").oninput = () => $("eUsuario").dataset.t = "1";
  $("eRol").onclick = e => { const b = e.target.closest("[data-v]"); if (!b) return; rol = b.dataset.v; $("eRol").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); };
  $("eForm").onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await api("/api/usuarios", {method: "POST", body: {nombre: $("eNombre").value, usuario: $("eUsuario").value, correo: $("eCorreo").value, rol}});
      $("eForm").hidden = true; $("eForm").reset(); delete $("eUsuario").dataset.t; await cargar();
      mostrarEnlace(r.usuario.nombre, r.enlace, r.horas, true); pintarPersonas();
    } catch (err) { aviso(err.message, {err: true}); }
  };
  $("ePersonas").onclick = accionPersona;
  $("eAcc").ontoggle = async () => { if ($("eAcc").open) try { $("eAccesos").innerHTML = listaAccesos(await api("/api/accesos"), true); } catch (err) { aviso(err.message, {err: true}); } };
  $("eCopia").onsubmit = async e => {
    e.preventDefault(); const b = e.target.querySelector("button"); b.disabled = true;
    try {
      const x = await fetch("/api/respaldo", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({clave: $("eCopiaC").value})});
      if (!x.ok) throw new Error((await x.json().catch(() => ({}))).error || "No se pudo descargar.");
      const a = document.createElement("a"); a.href = URL.createObjectURL(await x.blob()); a.download = `respaldo_${hoyTxt()}.db.gz`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      e.target.reset(); aviso("Copia descargada. Guárdala en un lugar seguro.");
    } catch (err) { aviso(err.message, {err: true}); }
    b.disabled = false;
  };
  pintarPersonas();
}
function mostrarEnlace(nombre, enlace, horas, nueva) {
  const url = location.href.split("#")[0].replace(/[^/]*$/, "") + enlace.replace(/^https?:\/\/[^/]+\//, ""), corto = primerNombre(nombre);
  $("eTemporal").innerHTML = `<section class="caja entra enlace-c" style="margin-bottom:18px"><h2>${nueva ? `Cuenta creada. Manda este enlace a ${esc(corto)}` : `Enlace nuevo para ${esc(corto)}`}</h2>
    <p class="mut">Con él elige su propia contraseña. Sirve una sola vez y vence en ${Math.round(horas / 24)} días. Mándaselo solo a ${esc(corto)}: quien lo abra primero entra con su cuenta.</p>
    ${/^(localhost|127\.|\[::1\])/.test(location.hostname) ? `<p class="nota-hoja">${ico("i-alerta")}<span>Abriste el sistema como «${esc(location.hostname)}», así que este enlace solo funciona en esta computadora. Para mandarlo, entra con la dirección que usan los demás.</span></p>` : ""}
    <input class="entrada" id="eEnlace" readonly value="${esc(url)}" aria-label="Enlace de invitación">
    <div class="acciones"><button class="btn pri" id="eCopiar">${ico("i-copiar")}Copiar enlace</button>${navigator.share ? `<button class="btn sec" id="eMandar">${ico("i-compartir")}Enviar</button>` : ""}<button class="btn texto" id="eListo">Listo</button></div></section>`;
  $("eEnlace").onfocus = e => e.target.select();
  $("eCopiar").onclick = async () => { if (await Seguro.copiar(url)) aviso("Enlace copiado."); else { $("eEnlace").focus(); aviso("Selecciónalo y cópialo a mano.", {err: true}); } };
  $("eMandar")?.addEventListener("click", () => navigator.share({title: "Tu acceso a Reportes", text: `Hola, ${corto}. Con este enlace eliges tu contraseña para entrar a Reportes (vence en ${Math.round(horas / 24)} días):`, url}).catch(() => {}));
  $("eListo").onclick = () => $("eTemporal").innerHTML = "";
  scrollTo({top: 0, behavior: quieto ? "auto" : "smooth"});
}
const SUCESO = {entro: "Entró", fallo: "Intento fallido", salio: "Cerró sesión", clave: "Cambió la contraseña", dos_pasos_si: "Activó los dos pasos", dos_pasos_no: "Se quitaron los dos pasos",
  respaldo_usado: "Usó un código de respaldo", enlace: "Enlace de acceso", alta: "Cuenta creada", cuenta: "Cambio en la cuenta", cerro: "Se cerraron sesiones", copia: "Descargó una copia de los datos"};
const listaAccesos = (xs, conNombre) => xs.length ? `<ul class="accesos">${xs.map(a => `<li class="${a.evento === "fallo" || a.nuevo ? "ojo" : ""}"><span class="t"><b>${conNombre ? esc(a.nombre || "Cuenta que no existe") + " · " : ""}${SUCESO[a.evento] || esc(a.evento)}</b><small>${esc([a.nota, a.dispositivo, a.nuevo ? "equipo nuevo" : ""].filter(Boolean).join(" · "))}</small></span><small title="${esc(a.fecha)}${a.ip ? " · dirección " + esc(a.ip) : ""}">${esc(hace(a.fecha))}</small></li>`).join("")}</ul>` : `<p class="mut">Todavía no hay nada.</p>`;
let PERSONAS = [];
async function pintarPersonas() {
  try { PERSONAS = await api("/api/usuarios"); } catch (e) { return aviso(e.message, {err: true}); }
  if (!$("ePersonas")) return;
  $("ePersonas").innerHTML = PERSONAS.map(u => {
    const p = persona(u.id), ins = [u.rol === "admin" ? `<span class="insignia pri">Administrador</span>` : "", !u.activo ? `<span class="insignia">Desactivada</span>` : u.acceso === "invitado" ? `<span class="insignia rev">Falta que abra su enlace</span>` : u.acceso === "sin_acceso" ? `<span class="insignia urg">Su enlace venció</span>` : ""].join("");
    return `<div class="persona${u.activo ? "" : " inactiva"}" data-id="${u.id}">${avatar(u.nombre)}
      <div class="t"><b>${esc(u.nombre)}${u.id === YO.id ? " (tú)" : ""} ${ins}</b><small>${p?.recibe ? esc(atiendeTxt(p)) + (p.turno ? " · " + esc(turnoTxt(p)) : "") : "No recibe reportes"}</small>
        <small>Usuario: ${esc(u.usuario)} · ${u.ultimo_acceso ? "entró " + esc(hace(u.ultimo_acceso)) : "aún no entra"}${u.dos_pasos ? " · con dos pasos" : ""}</small></div>
      <div><button type="button" class="icono" data-op aria-haspopup="menu" aria-expanded="false" aria-label="Opciones de ${esc(u.nombre)}">${ico("i-mas")}</button></div></div>`;
  }).join("");
  const act = PERSONAS.filter(u => u.activo && u.origen === "local"), con = act.filter(u => u.dos_pasos).length, adm = act.filter(u => u.rol === "admin" && !u.dos_pasos), pend = act.filter(u => u.acceso === "sin_acceso").length;
  $("eSeg").innerHTML = `<ul class="revision">${[[!adm.length, adm.length ? `${adm.length === 1 ? esc(adm[0].nombre) + " es administrador y no tiene" : adm.length + " administradores no tienen"} verificación en dos pasos` : "Los administradores usan verificación en dos pasos"],
    [con === act.length, `${con} de ${act.length} ${act.length === 1 ? "persona usa" : "personas usan"} dos pasos`], ...(pend ? [[false, `${pend} ${pend === 1 ? "persona tiene" : "personas tienen"} el enlace vencido: mándales uno nuevo`]] : []),
    ...(D.piloto.ultimo_respaldo ? [[true, `Último respaldo del día: ${esc(D.piloto.ultimo_respaldo)}`]] : [])].map(([ok, t]) => `<li class="${ok ? "ok" : "falta"}">${ico(ok ? "i-check" : "i-alerta")}<span>${t}</span></li>`).join("")}</ul>`;
}
function accionPersona(e) {
  const b = e.target.closest("[data-op]"); if (!b) return;
  const u = PERSONAS.find(x => x.id === +b.closest(".persona").dataset.id), p = persona(u.id), yo = u.id === YO.id, ruta_ = `/api/usuarios/${u.id}`;
  const hazlo = (tit, txt, si, fn) => async () => { if (tit && !(await pregunta(tit, txt, si))) return; try { await fn(); await cargar(); await pintarPersonas(); } catch (err) { aviso(err.message, {err: true}); } };
  menuDe(b, [p && u.activo && ["i-asignar", "Qué atiende y su turno", () => configurarPersona(p, pintarPersonas)],
    yo && ["i-cuenta", "Mi cuenta", () => { location.hash = "#cuenta"; }],
    !yo && u.activo && u.origen === "local" && ["i-enlace", u.acceso === "ok" ? "Olvidó su contraseña" : "Mandar otro enlace", hazlo(u.acceso === "ok" && `¿Enlace nuevo para ${u.nombre}?`, "Su contraseña actual dejará de servir y se cerrarán sus sesiones. Con el enlace elige otra.", "Crear enlace", async () => { const r = await api(ruta_ + "/enlace", {method: "POST"}); mostrarEnlace(u.nombre, r.enlace, r.horas); })],
    !yo && u.dos_pasos && ["i-llave-cand", "Perdió su teléfono", hazlo(`¿Quitar los dos pasos a ${u.nombre}?`, "Hazlo solo si te lo pidió en persona. Entrará con su contraseña y podrá activarlos de nuevo.", "Quitar", async () => { await api(ruta_ + "/dos-pasos", {method: "DELETE"}); aviso("Listo. Ya puede entrar con su contraseña."); })],
    !yo && u.activo && u.ultimo_acceso && ["i-salir", "Cerrar sus sesiones", hazlo(`¿Cerrar las sesiones de ${u.nombre}?`, "Tendrá que volver a entrar en todos sus equipos.", "Cerrar", async () => { const r = await api(ruta_ + "/sesiones", {method: "DELETE"}); aviso(r.cerradas ? "Sesiones cerradas." : "No tenía sesiones abiertas."); })],
    !yo && u.activo && ["i-equipo", u.rol === "admin" ? "Quitar administrador" : "Hacer administrador", hazlo(u.rol === "admin" ? `¿Quitar administrador a ${u.nombre}?` : `¿Hacer administrador a ${u.nombre}?`,
      u.rol === "admin" ? "Seguirá usando el sistema como parte del equipo." : "Podrá agregar personas, eliminar reportes y descargar todos los datos.", "Sí", async () => { await api(ruta_, {method: "PATCH", body: {rol: u.rol === "admin" ? "equipo" : "admin"}}); aviso("Listo."); })],
    !yo && (u.activo ? ["i-x", "Desactivar", hazlo(`¿Desactivar a ${u.nombre}?`, "Ya no podrá entrar. Sus reportes y su historial se conservan.", "Desactivar", async () => { await api(ruta_, {method: "PATCH", body: {activo: false}}); aviso("Cuenta desactivada."); }), "rojo"]
      : ["i-check", "Activar de nuevo", hazlo("", "", "", async () => { await api(ruta_, {method: "PATCH", body: {activo: true}}); aviso("Cuenta activada."); })])]);
}

// ======================= MI CUENTA =======================
function vCuenta(r) {
  const t = Tema.get();
  $("vista").innerHTML = `
  <div class="cuenta">
    <section class="caja"><div class="perfil">${avatar(YO.nombre, "grande")}<div class="t"><h1>${esc(YO.nombre)}</h1><p class="mut">${esc(YO.usuario)} · ${YO.rol === "admin" ? "Administrador" : "Equipo"}</p></div>
      <div class="acc"><button class="btn sec chico" id="cNombre">${ico("i-lapiz")}Cambiar nombre</button><button class="btn sec chico" data-salir>${ico("i-salir")}Cerrar sesión</button></div></div></section>
    <section class="caja" id="cSeg"><h2>Seguridad</h2><div class="esqueleto" style="height:150px"></div></section>
    <section class="caja"><h2>Apariencia</h2><div class="segmento" id="cTemas" role="radiogroup" aria-label="Tema">${[["claro", "Claro"], ["oscuro", "Oscuro"], ["auto", "Automático"]].map(([v, n]) => `<button type="button" role="radio" data-v="${v}" aria-checked="${v === t}" aria-pressed="${v === t}">${ico(T_ICO[v])}${n}</button>`).join("")}</div></section>
    ${!("Notification" in window) ? "" : `<section class="caja linea-c"><div><h2>Avisos</h2><p class="mut">${Notification.permission === "granted" ? "Te avisa cuando te toca un reporte, aunque estés en otra ventana." : Notification.permission === "denied" ? "Este navegador los tiene bloqueados. Se activan en el candado junto a la dirección." : "Que te avise cuando te toca un reporte, aunque estés en otra ventana."}</p></div>${Notification.permission === "default" ? `<button class="btn sec" id="cAvisos">Activar</button>` : ""}</section>`}
  </div>`;
  $("cTemas").onclick = e => { const b = e.target.closest("[data-v]"); if (b) { ponerTema(b.dataset.v); $("cTemas").querySelectorAll("button").forEach(x => { x.setAttribute("aria-checked", x === b); x.setAttribute("aria-pressed", x === b); }); } };
  $("cAvisos")?.addEventListener("click", async () => { await Notification.requestPermission(); vCuenta(); });
  $("cNombre").onclick = async () => {
    const n = await pedirTexto("Tu nombre", YO.nombre); if (!n || n === YO.nombre) return;
    try { YO = await api("/api/yo", {method: "PATCH", body: {nombre: n}}); pintarYo(); vCuenta(); aviso("Nombre actualizado."); } catch (err) { aviso(err.message, {err: true}); }
  };
  pintarSeguridad(r?.a);
}
const desde = seg => hace(new Date(seg * 1000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 19).replace("T", " "));
/** Cada renglón dice cómo está y trae un solo botón. Lo que no está bien se marca. */
async function pintarSeguridad(abrir) {
  let s; try { s = await api("/api/yo/seguridad"); } catch (e) { return aviso(e.message, {err: true}); }
  if (!$("cSeg")) return;
  const otras = s.sesiones.filter(x => !x.actual), inst = s.metodo !== "clave" && !s.con_clave;
  const reng = (id, ok, tit, txt, boton) => `<div class="seg-r ${ok ? "" : "falta"}" id="${id}"><span class="est">${ico(ok ? "i-check" : "i-alerta")}</span><div class="t"><b>${tit}</b><small>${txt}</small></div>${boton || ""}<div class="seg-caja" hidden></div></div>`;
  $("cSeg").innerHTML = `<h2>Seguridad</h2>` + (inst ? reng("sClave", true, "Entras con la cuenta de tu organización", `La contraseña y la verificación se cambian en ${esc(ORIGEN[s.metodo] || "tu organización")}.`)
    : reng("sClave", true, "Contraseña", s.clave_en ? `Cambiada ${esc(hace(s.clave_en))}` : "Solo tú la conoces", `<button class="btn sec chico" data-s="clave">Cambiar</button>`)
      + reng("sDos", s.dos_pasos && s.respaldos > 2, "Verificación en dos pasos", !s.dos_pasos ? "Aunque alguien sepa tu contraseña, no podrá entrar sin tu teléfono." : s.respaldos > 2 ? `Activada. Te quedan ${s.respaldos} códigos de respaldo.` : `Activada, pero solo te ${s.respaldos === 1 ? "queda 1 código" : `quedan ${s.respaldos} códigos`} de respaldo.`,
        s.dos_pasos ? `<button class="btn sec chico" data-s="opciones" aria-haspopup="menu" aria-expanded="false">Opciones</button>` : `<button class="btn pri chico" data-s="dos">Activar</button>`))
    + reng("sSes", true, "Dónde está abierta tu sesión", otras.length ? `En este equipo y en ${otras.length} más` : "Solo en este equipo", otras.length ? `<button class="btn sec chico" data-s="todas">Cerrar las demás</button>` : "")
    + `<ul class="accesos">${s.sesiones.map(x => `<li><span class="t"><b>${esc(x.dispositivo || "Equipo desconocido")}</b><small>${x.actual ? "Este equipo" : `Última vez ${esc(desde(x.usada))}`}</small></span>${x.actual ? "" : `<button class="btn texto chico" data-cierra="${x.id}">Cerrar</button>`}</li>`).join("")}</ul>
    <details class="plegado"><summary>Actividad de tu cuenta</summary>${listaAccesos(s.accesos)}</details>`;
  const caja = id => { const c = $(id).querySelector(".seg-caja"); c.hidden = false; return c; }, cierra = () => pintarSeguridad();
  const con = (id, boton, fn) => { const c = caja(id); c.innerHTML = `<form class="dp" novalidate><div class="campo"><label for="sC">Confirma tu contraseña</label><input class="entrada" id="sC" type="password" autocomplete="current-password"></div><div class="acciones"><button class="btn pri">${boton}</button><button type="button" class="btn texto" data-no>Cancelar</button></div></form>`;
    $("sC").focus(); c.querySelector("[data-no]").onclick = cierra; c.querySelector("form").onsubmit = async e => { e.preventDefault(); try { await fn($("sC").value, c); } catch (err) { aviso(err.message, {err: true}); $("sC")?.select(); } }; };
  const pedir = (url, body) => api(url, {method: "POST", body}), activar = () => Seguro.activar(caja("sDos"), {pedir, listo: () => { aviso("Verificación en dos pasos activada."); cierra(); }, cancelar: cierra});
  const cambiar = () => {
    const c = caja("sClave");
    c.innerHTML = `<form class="dp" novalidate><div class="campo"><label for="cA">Contraseña actual</label><input class="entrada" id="cA" type="password" autocomplete="current-password"></div>
      <div class="campo"><label for="cB">Contraseña nueva</label><input class="entrada" id="cB" type="password" autocomplete="new-password"><div id="cMide"></div></div>
      <label class="casilla"><input type="checkbox" id="cVer"><span>Mostrar lo que escribo</span></label>
      <div class="acciones"><button class="btn pri">Cambiar contraseña</button><button type="button" class="btn texto" data-no>Cancelar</button></div></form>`;
    Seguro.medidor($("cB"), $("cMide"), () => YO.nombre + " " + YO.usuario); $("cA").focus();
    $("cVer").onchange = e => { for (const x of ["cA", "cB"]) $(x).type = e.target.checked ? "text" : "password"; };
    c.querySelector("[data-no]").onclick = cierra;
    c.querySelector("form").onsubmit = async e => { e.preventDefault(); try { await pedir("/api/yo/clave", {actual: $("cA").value, nueva: $("cB").value}); aviso("Contraseña cambiada. Se cerraron tus otras sesiones."); D.aviso_acceso = null; pedir("/api/yo/reconocer").catch(() => {}); cierra(); } catch (err) { aviso(err.message, {err: true}); } };
  };
  $("cSeg").onclick = async e => {
    const b = e.target.closest("[data-s],[data-cierra]"); if (!b) return;
    try {
      if (b.dataset.cierra) { await api("/api/yo/sesiones/" + b.dataset.cierra, {method: "DELETE"}); aviso("Sesión cerrada."); cierra(); }
      else if (b.dataset.s === "clave") cambiar();
      else if (b.dataset.s === "dos") activar();
      else if (b.dataset.s === "todas") { await api("/api/yo/sesiones", {method: "DELETE"}); aviso("Se cerraron las demás sesiones."); cierra(); }
      else menuDe(b, [["i-copiar", "Nuevos códigos de respaldo", () => con("sDos", "Crear códigos", async (clave, c) => Seguro.codigos(c, (await pedir("/api/yo/dos-pasos/respaldo", {clave})).codigos, cierra))],
        ["i-cuenta", "Cambié de teléfono", activar], !s.exige && ["i-x", "Desactivar", () => con("sDos", "Desactivar", async clave => { await pedir("/api/yo/dos-pasos/quitar", {clave}); aviso("Verificación en dos pasos desactivada."); cierra(); }), "rojo"]]);
    } catch (err) { aviso(err.message, {err: true}); }
  };
  if (abrir === "proteger" && !inst) { cambiar(); aviso("Cambia tu contraseña: eso cierra la sesión en los demás equipos."); }
}

// ======================= arranque =======================
(async () => {
  try {
    [CFG] = await Promise.all([api("/api/config"), cargar()]);
    YO = CFG.yo; CFG.buckets.forEach(b => BK[b.id] = b.nombre);
    if (YO.tema && YO.tema !== Tema.get()) Tema.set(YO.tema);
    pintarYo(); avisarNuevos(); mostrar(); pintarLinea(); mandarCola();
    Chat.iniciar({avisar: (nombre, abrir) => { aviso(`${nombre} te mandó un mensaje.`, {boton: "Leer", deshacer: abrir}); notificar(`Mensaje de ${nombre}`, "Ábrelo en el sistema.", null, abrir); }});
    $("ondasTexto").textContent = `Hola, ${primerNombre(YO.nombre)}`;
    Importar.iniciar({alTerminar: res => { location.href = "hoja.html?tabla=" + res.tabla_id; }});
  } catch (e) { aviso("No se pudo cargar: " + e.message, {err: true}); }
  await Ondas.ocultar(YO && !YO.guia ? 300 : 1700);
  if (YO && D && !YO.guia && ruta().v === "inicio") verGuia();
  setInterval(async () => { try { const v = await api("/api/version"); Chat.version(v.chat); if (v.version !== VERSION) await refrescar(); } catch {} }, 3000);
  setInterval(() => { if (!document.querySelector("dialog[open]") && ["inicio", "reportes", "asignacion"].includes(ruta().v) && !$("menuG")) refrescar().catch(() => {}); }, 60000);
})();
}

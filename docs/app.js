"use strict";
{
// ================== utilidades ==================
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const api = async (url, opt = {}) => {
  const r = await fetch(url, {headers: {"Content-Type": "application/json"}, ...opt, body: opt.body ? JSON.stringify(opt.body) : undefined});
  if (r.status === 401) { location.href = "index.html"; throw new Error("Tu sesión terminó."); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || d.detail || ("Error " + r.status));
  return d;
};
let tt;
const toast = (msg, err) => { const t = $("toast"); t.textContent = msg; t.className = "toast" + (err ? " err" : "");
  t.hidden = false; clearTimeout(tt); tt = setTimeout(() => t.hidden = true, err ? 6500 : 2800); };
const guardarLS = (k, v) => { try { localStorage.setItem("rep." + k, JSON.stringify(v)); } catch {} };
const leerLS = (k, d) => { try { return JSON.parse(localStorage.getItem("rep." + k)) ?? d; } catch { return d; } };
const letra = i => { let s = ""; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = (i - m - 1) / 26; } return s; };
const p2 = n => String(n).padStart(2, "0");
const hoyISO = () => { const d = new Date(); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; };
const ahoraTxt = () => { const d = new Date(); return `${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()} ${p2(d.getHours())}:${p2(d.getMinutes())}`; };
const fechaVer = s => { const m = String(s || "").match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/); return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : String(s || ""); };

// ================== estado ==================
let CFG = null, FILAS = [], TABLAS = [], PROYECTOS = [], VISTA = [], VERSION = "", BK = {}, BK_ID = {};
let TABLA = "todas";            // "todas" · número = una hoja · "p7" = proyecto 7 (varias hojas juntas)
const COLOR_BK = {urgente:"#c00000", revision:"#e07b39", logistica:"#2b6cb0", eventos:"#7b4bb7", instalaciones:"#2f855a", perdidos:"#8a6d1f"};
const anchos = leerLS("anchos", {});
let sel = {r: 0, c: 0}, ancla = null, editando = null, arrastrando = false;
let filtros = {}, verFiltros = leerLS("verFiltros", true), orden = leerLS("orden", {k: "id", d: -1}), busqueda = "";
let PILA_DESHACER = [], PILA_REHACER = [];
let NUEVA = {};                                  // borrador de la fila nueva (la última, con *)
let nuevos = new Set(), idsPrevios = null;

const nombreTabla = id => TABLAS.find(t => t.id === id)?.nombre || "";
const hojaDe = id => TABLAS.find(t => t.id === id);
const esProyecto = () => typeof TABLA === "string" && TABLA[0] === "p";
const proyectoActual = () => esProyecto() ? PROYECTOS.find(x => x.id === +TABLA.slice(1)) : null;
const hojasVista = () => TABLA === "todas" ? null : esProyecto() ? (proyectoActual()?.hojas || []) : [TABLA];
const enVista = f => { const h = hojasVista(); return !h || h.includes(f.tabla_id); };
const editableHoja = id => hojaDe(id)?.editable ?? true;
const editableFila = f => !f || editableHoja(f.tabla_id);
const hojaParaNuevos = () => typeof TABLA === "number" && editableHoja(TABLA) ? TABLA : null;   // null → tu propia hoja
const avisoSoloLectura = f => toast(`Esta fila está en «${nombreTabla(f.tabla_id)}», de ${hojaDe(f.tabla_id)?.dueno_nombre || "otra persona"}: solo la puede cambiar su dueño.`, true);
const nombreVista = () => TABLA === "todas" ? "Todas las hojas" : esProyecto() ? `Proyecto: ${proyectoActual()?.nombre || ""}` : nombreTabla(TABLA);
const estadosPosibles = desde => {            // estados alcanzables por el autómata (para la lista)
  const vistos = new Set([desde]), cola = [desde];
  while (cola.length) for (const v of Object.keys(CFG.transiciones[cola.shift()] || {})) if (!vistos.has(v)) { vistos.add(v); cola.push(v); }
  return CFG.estados.filter(e => vistos.has(e));
};
const COLS = [
  {k:"id", t:"ID", w:52, tipo:"ro", num:true},
  {k:"fecha", t:"Fecha/hora", w:128, tipo:"texto", ver:v => fechaVer(v), clave:f => f.fecha},
  {k:"canal", t:"Canal", w:96, tipo:"lista", op:() => CFG.canales},
  {k:"remitente", t:"Remitente", w:150, tipo:"texto", vacio:true},
  {k:"mensaje", t:"Mensaje original", w:360, tipo:"texto"},
  {k:"tipo", t:"Tipo de reporte", w:130, tipo:"lista", op:() => CFG.tipos},
  {k:"area", t:"Área", w:130, tipo:"lista", op:() => CFG.areas},
  {k:"persona", t:"Persona", w:110, tipo:"lista", op:() => CFG.personas},
  {k:"prioridad", t:"Prioridad", w:80, tipo:"lista", op:() => CFG.prioridades},
  {k:"bucket", t:"Bucket", w:130, tipo:"lista", op:() => CFG.buckets.map(b => b.nombre), ver:v => BK[v] || v || ""},
  {k:"confianza", t:"Confianza IA", w:96, tipo:"ro", num:true, ver:v => v == null ? "" : Math.round(v * 100) + "%"},
  {k:"revisar", t:"Revisar", w:70, tipo:"lista", op:() => ["Sí", "No"], ver:v => v === true || v === 1 ? "Sí" : v === false || v === 0 ? "No" : String(v ?? "")},
  {k:"estado", t:"Estado", w:104, tipo:"lista", op:f => f ? estadosPosibles(f.estado) : CFG.estados},
  {k:"tabla_id", t:"Hoja", w:150, tipo:"lista", op:() => TABLAS.filter(t => t.editable).map(t => t.nombre), ver:v => nombreTabla(v)},
];
const iCol = k => COLS.findIndex(c => c.k === k);
const texto = (f, c) => c.ver ? c.ver(f[c.k]) : String(f[c.k] ?? "");
// valor que entiende el servidor a partir de lo que se ve o se escribe
const aServidor = (k, v) => k === "tabla_id" ? String(TABLAS.find(t => t.nombre === v || String(t.id) === String(v))?.id ?? v) : String(v ?? "");
// valor crudo guardado en la fila → lo que hay que mandar para restaurarlo (deshacer)
const crudoAServidor = (k, v) => k === "revisar" ? (v ? "Sí" : "No") : String(v ?? "");
const editable = c => c.tipo !== "ro";
const filaNueva = r => r === VISTA.length;
const conFilaNueva = () => typeof TABLA !== "number" || editableHoja(TABLA);
const totalFilas = () => VISTA.length + (conFilaNueva() ? 1 : 0);

// ================== datos ==================
async function cargar() {
  const [d, t, pr] = await Promise.all([api("/api/reportes"), api("/api/tablas"), api("/api/proyectos")]);
  PROYECTOS = pr;
  const antes = idsPrevios;
  idsPrevios = new Set(d.filas.map(f => f.id));
  nuevos = antes ? new Set(d.filas.filter(f => !antes.has(f.id)).map(f => f.id)) : new Set();
  FILAS = d.filas; TABLAS = t; VERSION = d.version;
  if (typeof TABLA === "number" && !TABLAS.some(x => x.id === TABLA)) TABLA = tablaDeHoy();
  if (esProyecto() && !proyectoActual()) TABLA = "todas";
  pintarSim(d.simulador);
  entrenandoUI(d.entrenando);
  refrescar();
}
async function sondeo() {
  try {
    const v = await api("/api/version");
    if (v.version !== VERSION && !editando && !lista && !document.querySelector(".tab-ed")) await cargar();
    entrenandoUI(v.entrenando);
  } catch {}
  setTimeout(sondeo, 2000);
}
const tablaDeHoy = () => TABLAS.find(t => t.propia)?.id ?? TABLAS.filter(t => t.compartida && t.fecha === hoyISO()).sort((a, b) => b.id - a.id)[0]?.id ?? "todas";

// ================== vista (tabla + filtros + orden) ==================
function calcularVista() {
  const q = busqueda.toLowerCase();
  VISTA = FILAS.filter(f => {
    if (!enVista(f)) return false;
    for (const [k, set] of Object.entries(filtros)) if (set && !set.has(texto(f, COLS[iCol(k)]))) return false;
    if (q && !COLS.some(c => texto(f, c).toLowerCase().includes(q))) return false;
    return true;
  });
  const c = COLS[iCol(orden.k)] || COLS[0];
  VISTA.sort((a, b) => {
    const x = c.num ? (a[c.k] || 0) : c.clave ? c.clave(a) : texto(a, c), y = c.num ? (b[c.k] || 0) : c.clave ? c.clave(b) : texto(b, c);
    return (c.num ? x - y : String(x).localeCompare(String(y), "es")) * orden.d;
  });
}
function refrescar() {
  const idSel = VISTA[sel.r]?.id;
  calcularVista();
  if (idSel != null) { const i = VISTA.findIndex(f => f.id === idSel); if (i >= 0) sel.r = i; }
  sel.r = Math.max(0, Math.min(sel.r, totalFilas() - 1));
  dibujarTabla();
  pintarTabs();
  const h = document.querySelector("#vistas .activo")?.dataset.hoja || "reportes";
  if (h !== "reportes") dibujarHoja(h);
}

// ================== rejilla ==================
function dibujarTabla() {
  const cols = COLS.map(c => `<col style="width:${anchos[c.k] || c.w}px">`).join("");
  const letras = COLS.map((c, i) => `<th data-c="${i}">${letra(i)}<span class="redim" data-c="${i}" title="Arrastra para cambiar el ancho; doble clic para ajustar"></span></th>`).join("");
  const cabs = COLS.map((c, i) => {
    const act = filtros[c.k] || orden.k === c.k;
    const flecha = orden.k === c.k ? (orden.d > 0 ? "▲" : "▼") : "▾";
    return `<th data-c="${i}" title="${esc(c.t)}${editable(c) ? "" : " (lo calcula el sistema)"}">${esc(c.t)}${verFiltros ? `<button class="flt${act ? " act" : ""}" data-f="${i}" aria-label="Filtrar ${esc(c.t)}">${flecha}</button>` : ""}</th>`;
  }).join("");
  let cuerpo = VISTA.map((f, r) => {
    const cls = [f.estado === "Cancelado" ? "can" : f.estado === "Atendido" ? "ok" : f.revisar ? "rev" : "", nuevos.has(f.id) ? "nuevo" : ""].join(" ");
    return `<tr class="${cls}"><th>${r + 2}</th>` + COLS.map((c, i) => celda(f, c, r, i)).join("") + "</tr>";
  }).join("");
  const rn = VISTA.length, hayBorrador = Object.keys(NUEVA).length > 0;
  if (conFilaNueva()) cuerpo += `<tr class="nueva"><th title="Fila nueva${hojaParaNuevos() ? "" : ": irá a tu hoja"}">*</th>` + COLS.map((c, i) => {
    const v = NUEVA[c.k];
    const txt = v != null ? esc(c.k === "tabla_id" ? nombreTabla(+v) || v : v) : c.k === "mensaje" && !hayBorrador ? `<span class="ph">Escribe aquí para agregar un reporte${hojaParaNuevos() ? "" : " (irá a tu hoja)"}…</span>` : "";
    return `<td class="${c.tipo === "lista" ? "lista" : ""}${c.tipo === "ro" ? " ro" : ""}" data-r="${rn}" data-c="${i}">${txt}</td>`;
  }).join("") + "</tr>";
  $("tabla").innerHTML = `<colgroup><col style="width:46px">${cols}</colgroup><thead><tr class="letras"><th class="esq"></th>${letras}</tr><tr class="cabs"><th class="esq">1</th>${cabs}</tr></thead><tbody>${cuerpo}</tbody>`;
  nuevos.clear();
  pintarSel();
  const enTabla = FILAS.filter(enVista).length;
  $("eCuenta").textContent = VISTA.length === enTabla ? `${enTabla} reportes` : `${VISTA.length} de ${enTabla} reportes (filtrado)`;
  $("tituloLibro").textContent = nombreVista();
  const h = typeof TABLA === "number" ? hojaDe(TABLA) : null;
  $("avisoHoja").hidden = !(h && !h.editable) && !(esProyecto() && proyectoActual()?.hojas.some(i => !editableHoja(i)));
  $("avisoHoja").innerHTML = h && !h.editable ? `<b>Solo lectura.</b> Esta hoja es de ${esc(h.dueno_nombre)}: puedes verla, copiarla y descargarla; solo esa persona o un administrador la cambian.`
    : `Este proyecto junta hojas de varias personas. Las filas en gris son de hojas ajenas: se ven, pero no se pueden cambiar.`;
}
function celda(f, c, r, i) {
  let cls = c.tipo === "lista" ? "lista" : "";
  if (c.num) cls += " num";
  if (c.tipo === "ro") cls += " ro";
  if (!editableFila(f)) cls += " bloq";
  if (c.k === "prioridad" && f.prioridad === "Alta") cls += " alta";
  let html = esc(texto(f, c));
  if (c.k === "confianza") {
    const p = Math.round((f.confianza || 0) * 100);
    html = `<span class="barra${f.confianza < CFG.umbral ? " baja" : ""}" style="width:${p}%"></span><span class="ntxt">${p}%</span>`;
  } else if (c.k === "bucket") html = `<span class="bk" style="background:${COLOR_BK[f.bucket] || "#999"}"></span>` + html;
  return `<td class="${cls}" data-r="${r}" data-c="${i}">${html}</td>`;
}
const td = (r, c) => $("tabla").querySelector(`td[data-r="${r}"][data-c="${c}"]`);
const rango = () => { const a = ancla || sel;
  return {r1: Math.min(a.r, sel.r), r2: Math.max(a.r, sel.r), c1: Math.min(a.c, sel.c), c2: Math.max(a.c, sel.c)}; };

function pintarSel() {
  const T = $("tabla");
  T.querySelectorAll(".sel,.rango,.colsel,.filsel").forEach(e => e.classList.remove("sel", "rango", "colsel", "filsel"));
  const g = rango();
  if (g.r1 !== g.r2 || g.c1 !== g.c2)
    for (let r = g.r1; r <= g.r2; r++) for (let c = g.c1; c <= g.c2; c++) td(r, c)?.classList.add("rango");
  td(sel.r, sel.c)?.classList.add("sel");
  for (let c = g.c1; c <= g.c2; c++) T.querySelectorAll(`thead th[data-c="${c}"]`).forEach(h => h.classList.add("colsel"));
  const filas = T.tBodies[0].rows;
  for (let r = g.r1; r <= g.r2; r++) filas[r]?.cells[0].classList.add("filsel");
  const f = VISTA[sel.r], c = COLS[sel.c];
  $("nombreCelda").value = g.r1 !== g.r2 || g.c1 !== g.c2 ? `${letra(g.c1)}${g.r1 + 2}:${letra(g.c2)}${g.r2 + 2}` : `${letra(sel.c)}${sel.r + 2}`;
  $("fx").value = f ? texto(f, c) : (NUEVA[c.k] ?? "");
  $("fx").readOnly = c.tipo !== "texto";
  $("fx").placeholder = filaNueva(sel.r) ? "Fila nueva: escribe el mensaje para crear el reporte" : "";
  barraEstado(g);
  botonesEstado();
}
function barraEstado(g) {
  const n = (Math.min(g.r2, VISTA.length - 1) - g.r1 + 1) * (g.c2 - g.c1 + 1);
  let s = n > 1 ? `Recuento: ${n}` : "";
  if (n > 1 && g.c1 === g.c2 && COLS[g.c1].num) {
    const v = VISTA.slice(g.r1, g.r2 + 1).map(f => f[COLS[g.c1].k] || 0);
    const suma = v.reduce((a, b) => a + b, 0);
    s += COLS[g.c1].k === "confianza" ? `   Promedio: ${Math.round(suma / v.length * 100)}%` : `   Suma: ${suma}`;
  }
  $("eSel").textContent = s;
}
function ver() {
  const c = td(sel.r, sel.c); if (!c) return;
  const R = $("rejilla"), cr = c.getBoundingClientRect(), rr = R.getBoundingClientRect();
  const arriba = rr.top + 44 * parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--z") || 1), izq = rr.left + 46;
  if (cr.top < arriba) R.scrollTop -= arriba - cr.top;
  else if (cr.bottom > rr.bottom - 14) R.scrollTop += cr.bottom - rr.bottom + 14;
  if (cr.left < izq) R.scrollLeft -= izq - cr.left;
  else if (cr.right > rr.right - 14) R.scrollLeft += cr.right - rr.right + 14;
}
function mover(dr, dc, extender) {
  if (extender) ancla = ancla || {...sel}; else ancla = null;
  sel.r = Math.max(0, Math.min(totalFilas() - 1, sel.r + dr));
  sel.c = Math.max(0, Math.min(COLS.length - 1, sel.c + dc));
  pintarSel(); ver();
}
function seleccionar(r1, c1, r2, c2) { ancla = {r: r1, c: c1}; sel = {r: r2, c: c2}; pintarSel(); }

// ================== guardar (todo pasa por lotes) ==================
// cambios: [{f, k, valor}]  ·  nuevos: [{mensaje, ...}]
async function guardarLote(cambios, nuevosL = [], {registrar = true, aviso = ""} = {}) {
  cambios = cambios.filter(x => String(x.f[x.k] ?? "") !== String(x.valor) && crudoAServidor(x.k, x.f[x.k]) !== String(x.valor));
  if (!cambios.length && !nuevosL.length) return {creados: []};
  const antes = cambios.map(x => ({id: x.f.id, k: x.k, antes: x.f[x.k]}));
  $("eListo").textContent = "Guardando…";
  let res;
  try {
    res = await api("/api/reportes/lote", {method: "POST", body: {
      cambios: cambios.map(x => ({id: x.f.id, campo: x.k, valor: x.valor})), nuevos: nuevosL,
      tabla_id: hojaParaNuevos()}});
  } catch (e) { toast(e.message, true); $("eListo").textContent = "Listo"; return {creados: []}; }
  for (const f of res.filas) { const x = FILAS.find(y => y.id === f.id); if (x) Object.assign(x, f); }
  FILAS.push(...res.creados);
  idsPrevios?.add && res.creados.forEach(f => idsPrevios.add(f.id));
  if (registrar) {
    const grupo = antes.map(a => ({...a, despues: FILAS.find(f => f.id === a.id)?.[a.k]})).filter(a => String(a.antes) !== String(a.despues));
    const creados = res.creados.map(f => f.id);
    if (grupo.length || creados.length) { PILA_DESHACER.push({cambios: grupo, creados}); PILA_REHACER = []; }
  }
  refrescar();
  const nCamb = res.filas.length, nCre = res.creados.length, nErr = res.errores.length;
  if (nErr) toast(`${nErr === 1 ? "Un cambio no se pudo aplicar" : nErr + " cambios no se pudieron aplicar"}: ${res.errores[0].error}`, true);
  else if (aviso) toast(aviso.replace("{n}", nCamb).replace("{c}", nCre));
  else if (cambios.some(x => ["tipo", "area", "persona", "prioridad"].includes(x.k))) toast("Corrección guardada: la red aprenderá de ella.");
  $("eListo").textContent = "Listo";
  return res;
}
const guardar = (f, k, valor) => guardarLote([{f, k, valor: aServidor(k, valor)}]);

// ---------- deshacer / rehacer ----------
async function aplicarGrupo(g, hacia) {
  const cambios = g.cambios.map(a => ({f: FILAS.find(f => f.id === a.id), k: a.k, valor: crudoAServidor(a.k, hacia === "antes" ? a.antes : a.despues)})).filter(x => x.f);
  await guardarLote(cambios, [], {registrar: false});
}
async function undo() {
  const g = PILA_DESHACER.pop();
  if (!g) return toast("No hay nada que deshacer.");
  await aplicarGrupo(g, "antes");
  if (g.creados.length) {
    try {
      for (const id of g.creados) await api(`/api/reportes/${id}`, {method: "DELETE"});
      FILAS = FILAS.filter(f => !g.creados.includes(f.id)); refrescar();
    } catch (e) {
      toast("Las filas nuevas solo las puede quitar un administrador; se dejaron como están.", true);
      g.creados = [];
    }
  }
  if (g.cambios.length) PILA_REHACER.push(g);
  toast("Se deshizo el último cambio.");
}
async function redo() {
  const g = PILA_REHACER.pop();
  if (!g) return toast("No hay nada que rehacer.");
  await aplicarGrupo(g, "despues");
  PILA_DESHACER.push({...g, creados: []});
  toast("Se rehízo el cambio.");
}

// ================== edición de una celda ==================
function editarTexto(inicial) {
  const c = COLS[sel.c], f = VISTA[sel.r], nueva = filaNueva(sel.r);
  if (!nueva && !editableFila(f)) return avisoSoloLectura(f);
  if (c.tipo === "ro") { toast(c.k === "id" ? "El ID lo pone el sistema y no se cambia." : "La confianza la calcula la IA."); return; }
  if (c.tipo === "lista") { abrirLista(inicial); return; }
  const cel = td(sel.r, sel.c);
  const inp = document.createElement("input");
  inp.className = "ed";
  inp.value = inicial ?? (nueva ? (NUEVA[c.k] ?? "") : texto(f, c));
  cel.append(inp); inp.focus();
  if (inicial == null) inp.select(); else inp.setSelectionRange(inp.value.length, inp.value.length);
  editando = {inp, f, c, nueva, r: sel.r};
  inp.addEventListener("keydown", e => {
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && e.key === "Enter") { e.preventDefault(); llenarSeleccion(inp.value); return; }
    if (ctrl && (e.key === ";" || e.key === ":")) { e.preventDefault(); insertarEnCursor(inp, e.key === ";" ? ahoraTxt().slice(0, 10) : ahoraTxt().slice(11)); return; }
    if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); terminar(true); mover(e.key === "Tab" ? 0 : (e.shiftKey ? -1 : 1), e.key === "Tab" ? (e.shiftKey ? -1 : 1) : 0); }
    else if (e.key === "Escape") { e.preventDefault(); terminar(false); }
    e.stopPropagation();
  });
  inp.addEventListener("blur", () => terminar(true));
}
function insertarEnCursor(inp, t) { const a = inp.selectionStart, b = inp.selectionEnd; inp.value = inp.value.slice(0, a) + t + inp.value.slice(b); inp.setSelectionRange(a + t.length, a + t.length); }
function terminar(ok) {
  if (!editando) return;
  const {inp, f, c, nueva} = editando; editando = null;
  const v = inp.value; inp.remove();
  $("rejilla").focus();
  if (!ok) return;
  if (nueva) return valorFilaNueva(c.k, v);
  if (!v.trim() && !c.vacio) { toast(`«${c.t}» no puede quedar vacío.`, true); return; }
  guardar(f, c.k, v);
}
async function valorFilaNueva(k, v) {
  if (v === "" || v == null) delete NUEVA[k]; else NUEVA[k] = k === "tabla_id" ? aServidor(k, v) : v;
  if (NUEVA.mensaje && String(NUEVA.mensaje).trim()) {
    const datos = {...NUEVA}; NUEVA = {};
    const res = await guardarLote([], [datos], {aviso: "Reporte agregado. La IA llenó lo que faltaba."});
    const id = res.creados?.[0]?.id;
    if (id) { const i = VISTA.findIndex(x => x.id === id); if (i >= 0) { sel.r = VISTA.length; pintarSel(); } }
  } else { dibujarTabla(); if (Object.keys(NUEVA).length) toast("Ahora escribe el mensaje para crear el reporte."); }
}

// ---------- lista desplegable ----------
let lista = null;
function abrirLista(filtroTxt) {
  const c = COLS[sel.c], f = VISTA[sel.r], nueva = filaNueva(sel.r);
  const cel = td(sel.r, sel.c); if (!cel) return;
  if (!nueva && !editableFila(f)) return avisoSoloLectura(f);
  const ops = c.op(nueva ? null : f);
  if (!ops.length) return;
  const actual = nueva ? (NUEVA[c.k] ?? "") : texto(f, c);
  const p = $("pop"); p.className = "pop";
  lista = {f, c, nueva, ops, i: Math.max(0, ops.indexOf(actual)), q: (filtroTxt || "").toLowerCase()};
  const pintar = () => {
    const vis = lista.ops.filter(o => !lista.q || o.toLowerCase().startsWith(lista.q));
    lista.vis = vis; lista.i = Math.min(lista.i, Math.max(0, vis.length - 1));
    p.innerHTML = vis.map((o, i) => `<div class="op${i === lista.i ? " act" : ""}" data-v="${esc(o)}">${esc(o)}${o === actual ? "<small>actual</small>" : ""}</div>`).join("")
      || `<div class="op">Sin coincidencias</div>`;
  };
  lista.pintar = pintar; pintar();
  const r = cel.getBoundingClientRect();
  p.hidden = false;
  p.style.left = Math.min(r.left, innerWidth - p.offsetWidth - 8) + "px";
  p.style.top = (r.bottom + p.offsetHeight > innerHeight ? r.top - p.offsetHeight : r.bottom) + "px";
}
function cerrarLista() { $("pop").hidden = true; lista = null; }
function elegirLista(v) {
  const {f, c, nueva} = lista; cerrarLista();
  if (nueva) valorFilaNueva(c.k, v); else guardar(f, c.k, v);
}
$("pop").addEventListener("mousedown", e => {
  const o = e.target.closest(".op[data-v]");
  if (o && lista) { e.preventDefault(); elegirLista(o.dataset.v); }
});

// ================== operaciones de varias celdas ==================
function celdasSeleccion(soloEditables = true) {
  const g = rango(), out = [];
  for (let r = g.r1; r <= Math.min(g.r2, VISTA.length - 1); r++)
    for (let c = g.c1; c <= g.c2; c++) if (!soloEditables || (editable(COLS[c]) && editableFila(VISTA[r]))) out.push({f: VISTA[r], c: COLS[c], r, ci: c});
  return out;
}
function llenarSeleccion(valor) {                 // Ctrl+Enter: el mismo valor en todas las celdas elegidas
  editando && (editando.inp.remove(), editando = null, $("rejilla").focus());
  const cs = celdasSeleccion();
  if (cs.some(x => !x.c.vacio && !String(valor).trim())) return toast("Esas columnas no pueden quedar vacías.", true);
  guardarLote(cs.map(x => ({f: x.f, k: x.c.k, valor: aServidor(x.c.k, valor)})), [], {aviso: "Listo: {n} filas actualizadas."});
}
function llenarAbajo() {                          // Ctrl+D
  const g = rango();
  const origen = g.r1 === g.r2 ? g.r1 - 1 : g.r1, desde = g.r1 === g.r2 ? g.r1 : g.r1 + 1;
  if (origen < 0 || !VISTA[origen]) return toast("Selecciona varias filas: se copia la primera hacia abajo.");
  const cambios = [];
  for (let r = desde; r <= Math.min(g.r2, VISTA.length - 1); r++)
    for (let c = g.c1; c <= g.c2; c++) {
      if (!editableFila(VISTA[r])) continue;
      const col = COLS[c]; if (!editable(col) || col.k === "mensaje") continue;
      cambios.push({f: VISTA[r], k: col.k, valor: crudoAServidor(col.k, VISTA[origen][col.k])});
    }
  if (!cambios.length) return toast("No hay celdas que llenar (el mensaje y el ID no se copian).");
  guardarLote(cambios, [], {aviso: "Llenado hacia abajo: {n} filas."});
}
function borrarContenido() {                      // Supr
  const cs = celdasSeleccion(), vaciables = cs.filter(x => x.c.vacio);
  if (!vaciables.length) return toast("Solo «Remitente» puede quedar vacío. Para quitar una fila usa Ctrl + − (menos).", true);
  guardarLote(vaciables.map(x => ({f: x.f, k: x.c.k, valor: ""})), [], {aviso: "Contenido borrado."});
}
// --- copiar / cortar / pegar (compatibles con Excel) ---
const celdaTSV = v => /[\t\n"]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
function seleccionTSV() {
  const g = rango(), lineas = [];
  for (let r = g.r1; r <= Math.min(g.r2, VISTA.length - 1); r++) {
    const fila = [];
    for (let c = g.c1; c <= g.c2; c++) fila.push(celdaTSV(texto(VISTA[r], COLS[c])));
    lineas.push(fila.join("\t"));
  }
  return lineas.join("\r\n");
}
function leerTSV(t) {
  const filas = [[]]; let celdaAct = "", dentro = false;
  t = t.replace(/\r\n?/g, "\n").replace(/\n$/, "");
  for (let i = 0; i < t.length; i++) {
    const ch = t[i];
    if (dentro) { if (ch === '"' && t[i + 1] === '"') { celdaAct += '"'; i++; } else if (ch === '"') dentro = false; else celdaAct += ch; }
    else if (ch === '"' && celdaAct === "") dentro = true;
    else if (ch === "\t") { filas[filas.length - 1].push(celdaAct); celdaAct = ""; }
    else if (ch === "\n") { filas[filas.length - 1].push(celdaAct); filas.push([]); celdaAct = ""; }
    else celdaAct += ch;
  }
  filas[filas.length - 1].push(celdaAct);
  return filas;
}
async function pegar(texto_) {
  const m = leerTSV(texto_);
  if (!m.length || (m.length === 1 && m[0].length === 1 && m[0][0] === "")) return;
  const g = rango();
  if (m.length === 1 && m[0].length === 1 && (g.r1 !== g.r2 || g.c1 !== g.c2)) return llenarSeleccion(m[0][0]);
  const cambios = [], nuevosL = [];
  let omitidas = 0;
  m.forEach((fila, i) => {
    const r = g.r1 + i;
    if (r < VISTA.length) {
      fila.forEach((v, j) => {
        const col = COLS[g.c1 + j];
        if (!col) return;
        if (!editable(col) || !editableFila(VISTA[r])) { omitidas++; return; }
        if (!v.trim() && !col.vacio) { omitidas++; return; }
        cambios.push({f: VISTA[r], k: col.k, valor: aServidor(col.k, v)});
      });
    } else {
      const n = {};
      fila.forEach((v, j) => { const col = COLS[g.c1 + j]; if (col && editable(col) && v.trim()) n[col.k] = col.k === "tabla_id" ? aServidor(col.k, v) : v; });
      if (n.mensaje) nuevosL.push(n); else if (Object.keys(n).length) omitidas++;
    }
  });
  if (!cambios.length && !nuevosL.length) return toast(omitidas ? "Esas celdas no se pueden cambiar (solo lectura, ID o confianza)." : "No había nada que pegar ahí. Para agregar filas, pega incluyendo la columna «Mensaje original».", true);
  await guardarLote(cambios, nuevosL, {aviso: `Pegado: {n} filas cambiadas${nuevosL.length ? ", {c} reportes nuevos" : ""}${omitidas ? ` (${omitidas} celdas se omitieron: ID, confianza o vacías)` : ""}.`});
  seleccionar(g.r1, g.c1, Math.min(g.r1 + m.length - 1, totalFilas() - 1), Math.min(g.c1 + Math.max(...m.map(x => x.length)) - 1, COLS.length - 1));
}
const enRejilla = () => document.activeElement === $("rejilla") && !editando;
// Portapapeles: un cuadro de texto oculto recibe lo copiado/pegado; así funciona igual en
// Chrome, Edge, Firefox y Safari, y lo copiado se pega tal cual en Excel (columnas separadas).
const PP = document.createElement("textarea");
PP.className = "portapapeles"; PP.setAttribute("aria-hidden", "true"); PP.tabIndex = -1;
document.body.append(PP);
function vaciarCortado() {
  const vaciables = celdasSeleccion().filter(x => x.c.vacio);
  if (vaciables.length) guardarLote(vaciables.map(x => ({f: x.f, k: x.c.k, valor: ""})), [], {aviso: "Cortado."});
  else toast("Copiado. (Las columnas obligatorias no se vacían al cortar.)");
}
function prepararCopia(cortar) {
  PP.value = seleccionTSV(); PP.focus(); PP.select();
  setTimeout(() => { R.focus(); if (cortar) vaciarCortado(); else toast("Copiado. Puedes pegarlo en Excel."); }, 0);
}
function prepararPegado() { PP.value = ""; PP.focus(); }
PP.addEventListener("paste", e => { e.preventDefault(); const t = e.clipboardData.getData("text/plain"); R.focus(); pegar(t); });
PP.addEventListener("blur", () => { PP.value = ""; });
async function copiarBoton() { try { await navigator.clipboard.writeText(seleccionTSV()); toast("Copiado. Puedes pegarlo en Excel."); } catch { R.focus(); toast("Usa Ctrl+C en la tabla para copiar.", true); } }
async function cortarBoton() { try { await navigator.clipboard.writeText(seleccionTSV()); vaciarCortado(); } catch { R.focus(); toast("Usa Ctrl+X en la tabla para cortar.", true); } }
async function pegarBoton() { try { R.focus(); pegar(await navigator.clipboard.readText()); } catch { toast("El navegador pidió permiso. Haz clic en la tabla y usa Ctrl+V.", true); } }

// ================== filtros ==================
function abrirFiltro(i, boton) {
  const c = COLS[i], p = $("pop");
  const base = FILAS.filter(enVista);
  const vals = [...new Set(base.map(f => texto(f, c)))].sort((a, b) => a.localeCompare(b, "es", {numeric: true}));
  const act = filtros[c.k];
  p.className = "pop filtro";
  p.innerHTML = `<div class="op" data-o="1">Ordenar A → Z</div><div class="op" data-o="-1">Ordenar Z → A</div><hr>
    <input type="search" placeholder="Buscar" aria-label="Buscar valores">
    <div class="lst"><label><input type="checkbox" class="todos" ${!act ? "checked" : ""}> (Seleccionar todo)</label>
    ${vals.map(v => `<label><input type="checkbox" value="${esc(v)}" ${!act || act.has(v) ? "checked" : ""}> ${esc(v) || "(vacías)"}</label>`).join("")}</div>
    <div class="fila"><button class="cancel">Cancelar</button><button class="prim ok">Aceptar</button></div>`;
  const r = boton.getBoundingClientRect();
  p.hidden = false;
  p.style.left = Math.max(8, Math.min(r.right - 240, innerWidth - 248)) + "px";
  p.style.top = r.bottom + 4 + "px";
  const cajas = () => [...p.querySelectorAll(".lst input:not(.todos)")];
  p.querySelector(".todos").onchange = e => cajas().forEach(x => x.checked = e.target.checked);
  p.querySelector("input[type=search]").oninput = e => { const q = e.target.value.toLowerCase(); cajas().forEach(x => x.parentElement.hidden = !x.value.toLowerCase().includes(q)); };
  p.querySelectorAll("[data-o]").forEach(o => o.onclick = () => { orden = {k: c.k, d: +o.dataset.o}; guardarLS("orden", orden); p.hidden = true; refrescar(); });
  p.querySelector(".cancel").onclick = () => p.hidden = true;
  p.querySelector(".ok").onclick = () => {
    const marcados = cajas().filter(x => x.checked).map(x => x.value);
    if (marcados.length === vals.length) delete filtros[c.k]; else filtros[c.k] = new Set(marcados);
    p.hidden = true; refrescar(); sincronizarRapidos();
  };
}
function alternarFiltros() {
  verFiltros = !verFiltros; guardarLS("verFiltros", verFiltros);
  if (!verFiltros) { filtros = {}; sincronizarRapidos(); }
  refrescar(); toast(verFiltros ? "Filtros activados (flecha ▾ en cada encabezado)." : "Filtros quitados.");
}

// ================== ratón ==================
const R = $("rejilla");
R.addEventListener("mousedown", e => {
  if (e.button !== 0) return;
  const f = e.target.closest(".flt");
  if (f) { e.preventDefault(); abrirFiltro(+f.dataset.f, f); return; }
  const rd = e.target.closest(".redim");
  if (rd) { e.preventDefault(); redimensionar(+rd.dataset.c, e.clientX); return; }
  const h = e.target.closest("thead th[data-c]");
  if (h) { seleccionar(0, +h.dataset.c, Math.max(0, VISTA.length - 1), +h.dataset.c); return; }
  const fh = e.target.closest("tbody th");
  if (fh) { const r = fh.parentElement.rowIndex - 2; seleccionar(r, 0, r, COLS.length - 1); return; }
  const c = e.target.closest("td[data-r]"); if (!c) return;
  if (editando && c.contains(editando.inp)) return;
  cerrarLista();
  const p = {r: +c.dataset.r, c: +c.dataset.c};
  if (e.shiftKey) { ancla = ancla || {...sel}; sel = p; } else { ancla = null; sel = p; }
  arrastrando = true; pintarSel(); R.focus();
});
R.addEventListener("mouseover", e => {
  if (!arrastrando) return;
  const c = e.target.closest("td[data-r]"); if (!c) return;
  ancla = ancla || {...sel}; sel = {r: +c.dataset.r, c: +c.dataset.c}; pintarSel();
});
addEventListener("mouseup", () => arrastrando = false);
R.addEventListener("dblclick", e => {
  const rd = e.target.closest(".redim");
  if (rd) { autoAjustar(+rd.dataset.c); return; }
  if (!editando && e.target.closest("td[data-r]")) editarTexto();
});
R.addEventListener("contextmenu", e => {
  const c = e.target.closest("td[data-r]"); if (!c) return;
  e.preventDefault();
  const r = +c.dataset.r;
  if (r < rango().r1 || r > rango().r2) { ancla = null; sel = {r, c: +c.dataset.c}; pintarSel(); }
  menuContextual(e.clientX, e.clientY);
});
function redimensionar(i, x0) {
  const k = COLS[i].k, w0 = anchos[k] || COLS[i].w, col = $("tabla").querySelectorAll("colgroup col")[i + 1];
  const mv = e => { anchos[k] = Math.max(40, w0 + e.clientX - x0); col.style.width = anchos[k] + "px"; };
  const up = () => { removeEventListener("mousemove", mv); removeEventListener("mouseup", up); guardarLS("anchos", anchos); };
  addEventListener("mousemove", mv); addEventListener("mouseup", up);
}
function autoAjustar(i) {                          // doble clic en el borde: ancho justo, como en Excel
  const c = COLS[i], cx = document.createElement("canvas").getContext("2d");
  cx.font = getComputedStyle(R).font;
  const textos = [c.t, ...VISTA.slice(0, 400).map(f => texto(f, c))];
  anchos[c.k] = Math.min(600, Math.max(50, ...textos.map(t => cx.measureText(t).width + 30)));
  guardarLS("anchos", anchos); dibujarTabla();
}

// ================== teclado (atajos de Excel) ==================
R.addEventListener("keydown", e => {
  if (editando) return;
  if (lista) {
    if (e.key === "ArrowDown") { lista.i = Math.min(lista.i + 1, lista.vis.length - 1); lista.pintar(); }
    else if (e.key === "ArrowUp") { lista.i = Math.max(lista.i - 1, 0); lista.pintar(); }
    else if (e.key === "Enter" || e.key === "Tab") { const v = lista.vis[lista.i]; if (v) elegirLista(v); else cerrarLista(); if (e.key === "Tab") mover(0, 1); }
    else if (e.key === "Escape") cerrarLista();
    else if (e.key === "Backspace") { lista.q = lista.q.slice(0, -1); lista.pintar(); }
    else if (e.key.length === 1) { lista.q += e.key.toLowerCase(); lista.i = 0; lista.pintar(); }
    e.preventDefault(); return;
  }
  const ctrl = e.ctrlKey || e.metaKey, k = e.key, kl = k.toLowerCase(), pag = Math.max(1, Math.floor(R.clientHeight / 23) - 3);
  const mapa = {ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]};
  if (e.altKey && k === "ArrowDown") abrirLista();
  else if (mapa[k]) { const [a, b] = mapa[k]; ctrl ? mover(a * 1e6, b * 1e6, e.shiftKey) : mover(a, b, e.shiftKey); }
  else if (k === "Tab") mover(0, e.shiftKey ? -1 : 1);
  else if (k === "Enter" && ctrl) editarTexto();
  else if (k === "Enter") mover(e.shiftKey ? -1 : 1, 0);
  else if (ctrl && k === "PageDown") cambiarTabla(1);
  else if (ctrl && k === "PageUp") cambiarTabla(-1);
  else if (k === "PageDown") mover(pag, 0, e.shiftKey);
  else if (k === "PageUp") mover(-pag, 0, e.shiftKey);
  else if (k === "Home") ctrl ? mover(-1e6, -1e6, e.shiftKey) : mover(0, -1e6, e.shiftKey);
  else if (k === "End") ctrl ? mover(1e6, 1e6, e.shiftKey) : mover(0, 1e6, e.shiftKey);
  else if (k === "F2") editarTexto();
  else if (k === "F1" || (k === "?" && !ctrl)) abrirAtajos();
  else if (k === "F11" && e.shiftKey) nuevaTabla();
  else if ((k === "F10" && e.shiftKey) || k === "ContextMenu") { const r = td(sel.r, sel.c)?.getBoundingClientRect(); if (r) menuContextual(r.left + 20, r.bottom); }
  else if (k === " " && ctrl) seleccionar(0, sel.c, Math.max(0, VISTA.length - 1), sel.c);
  else if (k === " " && e.shiftKey) seleccionar(sel.r, 0, sel.r, COLS.length - 1);
  else if (ctrl && e.shiftKey && kl === "l") alternarFiltros();
  else if (ctrl && kl === "z") e.shiftKey ? redo() : undo();
  else if (ctrl && kl === "y") redo();
  else if (ctrl && kl === "a") seleccionar(0, 0, Math.max(0, VISTA.length - 1), COLS.length - 1);
  else if (ctrl && kl === "d") llenarAbajo();
  else if (ctrl && kl === "h") abrirReemplazar();
  else if (ctrl && kl === "s") toast("No hace falta guardar: cada cambio se guarda solo al momento. ✓");
  else if (ctrl && kl === "p") window.print();
  else if (ctrl && kl === "o") $("archivo").click();
  else if (ctrl && (k === "-" || k === "Subtract")) borrar();
  else if (ctrl && (k === "+" || k === "=" || k === "Add")) irFilaNueva();
  else if (ctrl && (k === ";" || k === ":")) fechaHoraEnCelda(k === ":");
  else if (k === "Delete") borrarContenido();
  else if (k === "Backspace") { if (COLS[sel.c].tipo === "texto") editarTexto(""); else borrarContenido(); }
  else if (ctrl && kl === "c") return prepararCopia(false);           // sin preventDefault: el navegador copia
  else if (ctrl && kl === "x") return prepararCopia(true);
  else if (ctrl && kl === "v") return prepararPegado();
  else if (k.length === 1 && !ctrl && !e.altKey) editarTexto(k);
  else return;
  e.preventDefault();
});
addEventListener("keydown", e => {
  const ctrl = e.ctrlKey || e.metaKey;
  if (ctrl && e.key.toLowerCase() === "f") { e.preventDefault(); $("buscar").focus(); $("buscar").select(); }
  if (e.key === "F1") { e.preventDefault(); abrirAtajos(); }
  if (e.key === "Escape") { $("menu").hidden = true; if (!lista) $("pop").hidden = true; }
  if (!enRejilla() && !e.target.closest("input,textarea,select,dialog")) {      // atajos que sirven fuera de la tabla
    if (ctrl && e.key.toLowerCase() === "o") { e.preventDefault(); $("archivo").click(); }
    if (ctrl && e.key.toLowerCase() === "p") { e.preventDefault(); window.print(); }
  }
});
addEventListener("mousedown", e => {
  if (!e.target.closest("#menu")) $("menu").hidden = true;
  if (!e.target.closest("#pop") && !e.target.closest(".flt") && !e.target.closest("td.sel")) { $("pop").hidden = true; lista = null; }
});
function fechaHoraEnCelda(soloHora) {
  if (COLS[sel.c].k !== "fecha") return toast("Ctrl + ; escribe la fecha de hoy en la columna «Fecha/hora».");
  const f = VISTA[sel.r];
  if (!f) return valorFilaNueva("fecha", ahoraTxt());
  const actual = fechaVer(f.fecha);
  guardar(f, "fecha", soloHora ? `${actual.slice(0, 10)} ${ahoraTxt().slice(11)}` : `${ahoraTxt().slice(0, 10)} ${actual.slice(11) || ahoraTxt().slice(11)}`);
}
function irFilaNueva() { ancla = null; sel = {r: VISTA.length, c: iCol("mensaje")}; pintarSel(); ver(); R.focus(); toast("Fila nueva: escribe el mensaje y pulsa Enter."); }

// ---------- barra de fórmulas y búsqueda ----------
$("fx").addEventListener("keydown", e => {
  if (e.key === "Enter") {
    e.preventDefault();
    const c = COLS[sel.c];
    if (c.tipo === "texto") { if (filaNueva(sel.r)) valorFilaNueva(c.k, $("fx").value); else if ($("fx").value.trim() || c.vacio) guardar(VISTA[sel.r], c.k, $("fx").value); }
    R.focus();
  }
  if (e.key === "Escape") { pintarSel(); R.focus(); }
});
let tb;
$("buscar").addEventListener("input", e => { clearTimeout(tb); tb = setTimeout(() => { busqueda = e.target.value.trim(); sel.r = 0; refrescar(); }, 150); });

// ================== menú contextual ==================
function menuContextual(x, y) {
  const f = VISTA[sel.r], m = $("menu");
  const otras = TABLAS.filter(t => f && t.id !== f.tabla_id && t.editable).slice(0, 8);
  m.innerHTML = `<div class="op" data-a="cortarM">Cortar <kbd>Ctrl+X</kbd></div><div class="op" data-a="copiarBoton">Copiar <kbd>Ctrl+C</kbd></div><div class="op" data-a="pegarBoton">Pegar <kbd>Ctrl+V</kbd></div>
    <div class="op" data-a="llenarAbajo">Llenar hacia abajo <kbd>Ctrl+D</kbd></div><div class="op" data-a="borrarContenido">Borrar contenido <kbd>Supr</kbd></div><hr>
    ${f && !editableFila(f) ? `<div class="sub-t">Solo lectura: hoja de ${esc(hojaDe(f.tabla_id)?.dueno_nombre || "otra persona")}</div>` : f ? `<div class="op${f.revisar ? "" : " des"}" data-a="confirmar">Confirmar clasificación</div>
    <div class="op" data-a="reclasificar">Reclasificar con la red neuronal</div>
    <div class="op" data-a="historial">Ver historial del reporte</div><hr>
    ${otras.length ? `<div class="sub-t">Mover a la tabla…</div>${otras.map(t => `<div class="op" data-mover="${t.id}">${esc(t.nombre)}</div>`).join("")}<hr>` : ""}
    <div class="op" data-a="borrar">Eliminar fila <kbd>Ctrl+−</kbd></div>` : `<div class="op" data-a="irFilaNueva">Escribir un reporte nuevo</div>`}`;
  m.hidden = false;
  m.style.left = Math.min(x, innerWidth - m.offsetWidth - 8) + "px";
  m.style.top = Math.min(y, innerHeight - m.offsetHeight - 8) + "px";
}
$("menu").addEventListener("click", e => {
  const o = e.target.closest(".op"); if (!o) return;
  $("menu").hidden = true; R.focus();
  if (o.dataset.mover) { const ids = celdasSeleccion(false).map(x => x.f); return guardarLote([...new Set(ids)].map(f => ({f, k: "tabla_id", valor: o.dataset.mover})), [], {aviso: "Movido a «" + nombreTabla(+o.dataset.mover) + "»."}); }
  ({cortarM: cortarBoton, copiarBoton, pegarBoton, llenarAbajo, borrarContenido, confirmar, reclasificar, historial, borrar, irFilaNueva})[o.dataset.a]?.();
});
async function confirmar() {
  const f = VISTA[sel.r]; if (!f) return;
  try { Object.assign(f, await api(`/api/reportes/${f.id}/confirmar`, {method: "POST"})); refrescar(); toast("Clasificación confirmada."); }
  catch (e) { toast(e.message, true); }
}
async function reclasificar() {
  const f = VISTA[sel.r]; if (!f) return;
  try { Object.assign(f, await api(`/api/reportes/${f.id}/reclasificar`, {method: "POST"})); refrescar(); toast("Reclasificado con la red neuronal."); }
  catch (e) { toast(e.message, true); }
}
async function historial() {
  const f = VISTA[sel.r]; if (!f) return;
  const h = await api(`/api/reportes/${f.id}/historial`);
  $("hTit").textContent = `Historial del reporte ${f.id}`;
  $("hCuerpo").innerHTML = `<p class="sub">${esc(f.mensaje)}</p><div class="scroll"><table class="hist"><tr><th>Fecha</th><th>De</th><th>A</th><th>Evento</th><th>Por</th></tr>
    ${h.map(x => `<tr><td>${esc(fechaVer(x.fecha))}</td><td>${esc(x.origen || "—")}</td><td>${esc(x.destino)}</td><td>${esc(CFG.eventos[x.evento] || x.evento)}</td><td>${esc(x.usuario)}</td></tr>`).join("")}</table></div>`;
  $("dHist").showModal();
}
async function borrar() {
  const g = rango(), ids = VISTA.slice(g.r1, Math.min(g.r2, VISTA.length - 1) + 1).map(f => f.id);
  if (!ids.length) return;
  if (!(await confirmarDialogo(`¿Eliminar ${ids.length} ${ids.length === 1 ? "fila" : "filas"}? Esto no se puede deshacer.`))) return;
  try { for (const id of ids) await api(`/api/reportes/${id}`, {method: "DELETE"}); }
  catch (e) { toast(e.message, true); }
  ancla = null; await cargar(); R.focus();
}
function confirmarDialogo(msg, si = "Eliminar") {
  return new Promise(res => {
    const d = document.createElement("dialog");
    d.innerHTML = `<form method="dialog"><h2>Confirmar</h2><p>${esc(msg)}</p><div class="acciones"><button value="no">Cancelar</button><button class="prim" value="si">${esc(si)}</button></div></form>`;
    document.body.append(d); d.showModal();
    d.addEventListener("close", () => { res(d.returnValue === "si"); d.remove(); });
  });
}

// ================== pestañas: hojas y proyectos (como las hojas de un libro de Excel) ==================
const DIA_CORTO = {"Lunes": "Lun", "Martes": "Mar", "Miércoles": "Mié", "Jueves": "Jue", "Viernes": "Vie", "Sábado": "Sáb", "Domingo": "Dom"};
const corto = n => { const m = n.match(/^(\S+) (\d+ \S+) (\d{4})(.*)$/); if (!m || !DIA_CORTO[m[1]]) return n; return `${DIA_CORTO[m[1]]} ${m[2]}${m[3] == new Date().getFullYear() ? "" : " " + m[3]}${m[4]}`; };
const iniciales = n => String(n || "?").trim().split(/\s+/).slice(0, 2).map(x => x[0]).join("").toUpperCase();
const ICO_P = `<svg class="ico-t"><use href="#i-proyecto"/></svg>`, ICO_C = `<svg class="ico-t"><use href="#i-candado"/></svg>`;
function ordenTabs() {                     // el orden de las pestañas (también para Ctrl+Re Pág / Av Pág)
  const mias = TABLAS.filter(t => t.propia), entrada = TABLAS.filter(t => t.compartida), otras = TABLAS.filter(t => !t.propia && !t.compartida);
  return {mias, entrada, otras, lista: ["todas", ...PROYECTOS.map(x => "p" + x.id), ...mias.map(t => t.id), ...entrada.map(t => t.id), ...otras.map(t => t.id)]};
}
function pintarTabs() {
  const cuenta = id => FILAS.filter(f => f.tabla_id === id).length, o = ordenTabs();
  const tab = t => `<button role="tab" data-t="${t.id}" class="${t.id === TABLA ? "on" : ""}${t.compartida ? " compartida" : ""}${!t.editable ? " ajena" : ""}${t.compartida && t.fecha === hoyISO() ? " hoy" : ""}"
    title="${esc(t.nombre)} · ${t.compartida ? "Entrada del área (compartida)" : "de " + esc(t.dueno_nombre)}${t.editable ? "" : " · solo lectura"} · ${cuenta(t.id)} reportes">${!t.compartida && !t.propia ? `<span class="ini">${esc(iniciales(t.dueno_nombre))}</span>` : ""}${!t.editable ? ICO_C : ""}${esc(corto(t.nombre))}<em>${cuenta(t.id)}</em></button>`;
  const grupo = (titulo, xs) => xs.length ? `<span class="grupo-t">${titulo}</span>` + xs.map(tab).join("") : "";
  $("tabs").innerHTML = `<button role="tab" data-t="todas" class="${TABLA === "todas" ? "on" : ""}" title="Todos los reportes de todas las hojas">Todas<em>${FILAS.length}</em></button>`
    + (PROYECTOS.length ? `<span class="grupo-t">Proyectos</span>` + PROYECTOS.map(x => `<button role="tab" data-t="p${x.id}" class="proy${TABLA === "p" + x.id ? " on" : ""}"
      title="Proyecto «${esc(x.nombre)}»: junta ${x.hojas.length} hojas · ${FILAS.filter(f => x.hojas.includes(f.tabla_id)).length} reportes">${ICO_P}${esc(x.nombre)}<em>${FILAS.filter(f => x.hojas.includes(f.tabla_id)).length}</em></button>`).join("") : "")
    + grupo("Mis hojas", o.mias) + grupo("Entrada del área", o.entrada) + grupo("Del equipo", o.otras);
  $("tabs").querySelector(".on")?.scrollIntoView({block: "nearest", inline: "nearest"});
}
function irTabla(t) {
  TABLA = t === "todas" ? "todas" : String(t)[0] === "p" ? String(t) : +t; guardarLS("tabla", TABLA);
  NUEVA = {}; sel = {r: 0, c: sel.c}; ancla = null; filtros = {}; sincronizarRapidos();
  const u = new URL(location); u.searchParams.delete("tabla"); u.searchParams.delete("proyecto");
  if (esProyecto()) u.searchParams.set("proyecto", TABLA.slice(1)); else if (TABLA !== "todas") u.searchParams.set("tabla", TABLA);
  history.replaceState(null, "", u);
  refrescar(); R.focus();
}
function cambiarTabla(paso) {
  const l = ordenTabs().lista, i = l.indexOf(TABLA);
  irTabla(l[Math.max(0, Math.min(l.length - 1, i + paso))]);
}
$("tabs").addEventListener("click", e => {
  const b = e.target.closest("[data-t]"); if (!b || b.querySelector("input")) return;
  if (String(TABLA) === b.dataset.t) return;            // ya está abierta: no se redibuja (deja funcionar el doble clic)
  irTabla(b.dataset.t);
});
$("tabs").addEventListener("dblclick", e => {
  const b = e.target.closest("[data-t]"); if (!b || b.dataset.t === "todas") return;
  if (b.dataset.t[0] === "p") { const x = PROYECTOS.find(y => "p" + y.id === b.dataset.t); if (x?.editable) dialogoProyecto(x); return; }
  const t = hojaDe(+b.dataset.t);
  if (t.propia || CFG.yo.rol === "admin") renombrarEnLinea(b); else toast("Solo su dueño puede cambiarle el nombre.");
});
function abrirMenu(x, y, html, acciones) {
  const m = $("menu"); m.innerHTML = html; m.hidden = false;
  m.style.left = Math.min(x, innerWidth - m.offsetWidth - 8) + "px"; m.style.top = Math.min(y, innerHeight - m.offsetHeight - 8) + "px";
  m.onclick = ev => { const o = ev.target.closest("[data-m]"); if (!o || o.classList.contains("des")) return; m.hidden = true; m.onclick = null; acciones(o.dataset.m, o.dataset.v); };
}
$("tabs").addEventListener("contextmenu", e => {
  const b = e.target.closest("[data-t]"); if (!b || b.dataset.t === "todas") return;
  e.preventDefault();
  if (b.dataset.t[0] === "p") {
    const x = PROYECTOS.find(y => "p" + y.id === b.dataset.t);
    return abrirMenu(e.clientX, e.clientY, `<div class="sub-t">Proyecto de ${esc(x.dueno_nombre || "—")}</div>
      <div class="op${x.editable ? "" : " des"}" data-m="editar">Elegir hojas o cambiar nombre…</div><div class="op" data-m="exp">Descargar el proyecto en Excel</div><hr>
      <div class="op${x.editable ? "" : " des"}" data-m="del">Eliminar el proyecto (las hojas se quedan)</div>`, async m => {
      if (m === "editar") dialogoProyecto(x);
      if (m === "exp") descargar("xlsx", null, x.id);
      if (m === "del" && await confirmarDialogo(`¿Eliminar el proyecto «${x.nombre}»? Sus hojas y reportes no se borran.`)) {
        try { await api(`/api/proyectos/${x.id}`, {method: "DELETE"}); if (TABLA === "p" + x.id) TABLA = "todas"; await cargar(); toast("Proyecto eliminado."); } catch (err) { toast(err.message, true); }
      }
    });
  }
  const t = hojaDe(+b.dataset.t), propia = t.propia || CFG.yo.rol === "admin", vacia = !FILAS.some(f => f.tabla_id === t.id);
  const editablesP = PROYECTOS.filter(x => x.editable);
  abrirMenu(e.clientX, e.clientY, `<div class="sub-t">${t.compartida ? "Entrada del área (compartida)" : "Hoja de " + esc(t.dueno_nombre)}${t.editable ? "" : " · solo lectura"}</div>
    <div class="op${propia && !t.compartida || CFG.yo.rol === "admin" ? "" : " des"}" data-m="ren">Cambiar nombre</div><div class="op" data-m="exp">Descargar esta hoja en Excel</div><hr>
    <div class="sub-t">Juntar en un proyecto</div>${editablesP.map(x => `<div class="op${x.hojas.includes(t.id) ? " des" : ""}" data-m="agregar" data-v="${x.id}">Agregar a «${esc(x.nombre)}»${x.hojas.includes(t.id) ? " ✓" : ""}</div>`).join("")}
    <div class="op" data-m="nuevoP">Proyecto nuevo con esta hoja…</div><hr>
    <div class="op" data-m="nueva">Hoja nueva <kbd>Shift+F11</kbd></div>
    <div class="op${propia && vacia ? "" : " des"}" data-m="del">Eliminar hoja (solo si está vacía)</div>`, async (m, v) => {
    if (m === "ren") renombrarEnLinea(b);
    if (m === "exp") descargar("xlsx", t.id);
    if (m === "nueva") nuevaTabla();
    if (m === "nuevoP") dialogoProyecto(null, [t.id]);
    if (m === "agregar") { const x = PROYECTOS.find(y => y.id === +v); try { await api(`/api/proyectos/${x.id}`, {method: "PATCH", body: {hojas: [...x.hojas, t.id]}}); await cargar(); toast(`«${t.nombre}» se agregó al proyecto «${x.nombre}».`); } catch (err) { toast(err.message, true); } }
    if (m === "del") { try { await api(`/api/tablas/${t.id}`, {method: "DELETE"}); if (TABLA === t.id) TABLA = "todas"; await cargar(); toast("Hoja eliminada."); } catch (err) { toast(err.message, true); } }
  });
});
function renombrarEnLinea(b) {
  const t = hojaDe(+b.dataset.t);
  b.innerHTML = `<input class="tab-ed" value="${esc(t.nombre)}" aria-label="Nombre de la hoja">`;
  const i = b.querySelector("input"); i.focus(); i.select();
  const fin = async ok => {
    i.onblur = null;
    if (ok && i.value.trim() && i.value.trim() !== t.nombre) { try { await api(`/api/tablas/${t.id}`, {method: "PATCH", body: {nombre: i.value}}); toast("Nombre cambiado."); } catch (e) { toast(e.message, true); } }
    await cargar();
  };
  i.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") fin(true); if (e.key === "Escape") fin(false); };
  i.onblur = () => fin(true);
}
function nuevaTabla() {
  $("fTabla").reset(); $("tFecha").value = hoyISO();
  $("tCompartidaFila").hidden = CFG.yo.rol !== "admin";
  $("dTabla").showModal(); $("tNombre").focus();
}
$("fTabla").addEventListener("submit", async e => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  try {
    const t = await api("/api/tablas", {method: "POST", body: {fecha: $("tFecha").value, nombre: $("tNombre").value, compartida: $("tCompartida").checked}});
    $("dTabla").close(); await cargar(); irTabla(t.id);
    toast(t.compartida ? `Hoja compartida «${t.nombre}» creada.` : `Tu hoja «${t.nombre}» está lista. Lo que registres aquí queda a tu nombre.`);
  } catch (err) { toast(err.message, true); }
});
// --- proyectos: elegir qué hojas se juntan ---
let PROY_ED = null;
function dialogoProyecto(x, preseleccion = []) {
  PROY_ED = x;
  const marcadas = new Set(x ? x.hojas : preseleccion), o = ordenTabs();
  const lista = (titulo, xs) => xs.length ? `<fieldset><legend>${titulo}</legend>${xs.map(t => `<label class="chk-h"><input type="checkbox" value="${t.id}" ${marcadas.has(t.id) ? "checked" : ""}>
    <span>${esc(t.nombre)}${t.propia || t.compartida ? "" : ` <small>de ${esc(t.dueno_nombre)}</small>`}</span><em>${FILAS.filter(f => f.tabla_id === t.id).length}</em></label>`).join("")}</fieldset>` : "";
  $("pTit").textContent = x ? "Editar proyecto" : "Proyecto nuevo";
  $("pNombre").value = x ? x.nombre : "";
  $("pHojas").innerHTML = lista("Mis hojas", o.mias) + lista("Entrada del área", o.entrada) + lista("Del equipo", o.otras);
  $("pBorrar").hidden = !x;
  $("pOk").textContent = x ? "Guardar" : "Crear proyecto";
  $("dProyecto").showModal(); $("pNombre").focus();
}
$("fProyecto").addEventListener("submit", async e => {
  const v = e.submitter?.value; if (v !== "ok" && v !== "borrar") return;
  e.preventDefault();
  try {
    if (v === "borrar") {
      if (!(await confirmarDialogo(`¿Eliminar el proyecto «${PROY_ED.nombre}»? Sus hojas no se borran.`))) return;
      await api(`/api/proyectos/${PROY_ED.id}`, {method: "DELETE"}); $("dProyecto").close(); TABLA = "todas"; await cargar(); return toast("Proyecto eliminado.");
    }
    const hojas = [...$("pHojas").querySelectorAll("input:checked")].map(i => +i.value);
    const body = {nombre: $("pNombre").value, hojas};
    const x = PROY_ED ? await api(`/api/proyectos/${PROY_ED.id}`, {method: "PATCH", body}) : await api("/api/proyectos", {method: "POST", body});
    $("dProyecto").close(); await cargar(); irTabla("p" + x.id);
    toast(`Proyecto «${x.nombre}»: ${x.hojas.length} hojas juntas en una sola tabla.`);
  } catch (err) { toast(err.message, true); }
});
$("bNuevaTabla").onclick = e => {
  const r = e.currentTarget.getBoundingClientRect();
  abrirMenu(r.left, r.top - 110, `<div class="op" data-m="hoja">Hoja nueva (tuya) <kbd>Shift+F11</kbd></div><div class="op" data-m="proy">Proyecto nuevo: juntar hojas…</div>`,
    m => m === "hoja" ? nuevaTabla() : dialogoProyecto(null, typeof TABLA === "number" ? [TABLA] : []));
};
$("tabIzq").onclick = () => cambiarTabla(-1); $("tabDer").onclick = () => cambiarTabla(1);
$("bProyecto").onclick = () => dialogoProyecto(null, typeof TABLA === "number" ? [TABLA] : []);

// ================== buscar y reemplazar ==================
function abrirReemplazar() { $("fReemplazar").reset(); $("rCuenta").textContent = ""; $("dReemplazar").showModal(); $("rBuscar").value = busqueda; $("rBuscar").focus(); }
const patron = () => { const q = $("rBuscar").value; return q ? new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), $("rMay").checked ? "g" : "gi") : null; };
["rBuscar", "rCol", "rMay"].forEach(id => $(id).addEventListener("input", () => {
  const p = patron(); if (!p) return $("rCuenta").textContent = "";
  const n = VISTA.filter(f => p.test(String(f[$("rCol").value] || "")) && (p.lastIndex = 0, true)).length;
  $("rCuenta").textContent = n ? `Aparece en ${n} ${n === 1 ? "fila" : "filas"} visibles.` : "No aparece en las filas visibles.";
}));
$("fReemplazar").addEventListener("submit", async e => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  const p = patron(), k = $("rCol").value; if (!p) return;
  const cambios = VISTA.filter(f => { p.lastIndex = 0; return p.test(String(f[k] || "")); })
    .map(f => ({f, k, valor: String(f[k] || "").replace(p, $("rPor").value)}))
    .filter(x => k !== "mensaje" || x.valor.trim());
  if (!cambios.length) return toast("No hay nada que reemplazar.");
  $("dReemplazar").close();
  await guardarLote(cambios, [], {aviso: "Reemplazado en {n} filas. Ctrl+Z para deshacer."});
});

// ================== atajos (ayuda) ==================
const ATAJOS = [
  ["Moverse", [["Flechas", "Moverse una celda"], ["Tab / Shift+Tab", "Celda derecha / izquierda"], ["Enter / Shift+Enter", "Celda de abajo / arriba"],
    ["Ctrl+Flecha", "Ir al borde de la tabla"], ["Inicio", "Primera columna"], ["Ctrl+Inicio / Ctrl+Fin", "Primera / última celda"],
    ["Re Pág / Av Pág", "Subir / bajar una pantalla"], ["Ctrl+Re Pág / Ctrl+Av Pág", "Tabla anterior / siguiente"]]],
  ["Seleccionar", [["Shift+Flechas", "Ampliar la selección"], ["Shift+clic o arrastrar", "Elegir un rango"], ["Clic en la letra o el número", "Elegir toda la columna o la fila"],
    ["Ctrl+Espacio", "Toda la columna"], ["Shift+Espacio", "Toda la fila"], ["Ctrl+A", "Toda la tabla"]]],
  ["Escribir y editar", [["Escribir", "Reemplaza el contenido de la celda"], ["F2 o doble clic", "Editar lo que ya tiene"], ["Enter", "Guardar y bajar"], ["Esc", "Cancelar"],
    ["Alt+↓", "Abrir la lista de opciones"], ["Supr", "Borrar el contenido"], ["Retroceso", "Borrar y escribir de nuevo"], ["Ctrl+Enter", "Poner lo escrito en todas las celdas elegidas"],
    ["Ctrl+D", "Llenar hacia abajo (copia la primera fila)"], ["Ctrl+;", "Fecha de hoy (en Fecha/hora)"], ["Ctrl+Shift+;", "Hora actual"]]],
  ["Copiar y deshacer", [["Ctrl+C", "Copiar (se pega igual en Excel)"], ["Ctrl+X", "Cortar"], ["Ctrl+V", "Pegar. Si pegas varias filas de Excel al final, se crean reportes nuevos"],
    ["Ctrl+Z", "Deshacer"], ["Ctrl+Y o Ctrl+Shift+Z", "Rehacer"]]],
  ["Filas y tablas", [["Ctrl + +", "Ir a la fila nueva (al final, con *)"], ["Ctrl + −", "Eliminar las filas elegidas"], ["Shift+F11", "Tabla nueva para un día"],
    ["Doble clic en una pestaña", "Cambiar el nombre de la tabla"], ["Clic derecho en una pestaña", "Descargar, renombrar o eliminar la tabla"]]],
  ["Buscar y filtrar", [["Ctrl+F", "Buscar"], ["Ctrl+H", "Buscar y reemplazar"], ["Ctrl+Shift+L", "Mostrar u ocultar los filtros"], ["▾ en un encabezado", "Ordenar y filtrar esa columna"],
    ["Doble clic en el borde de una letra", "Ajustar el ancho de la columna"]]],
  ["Archivo", [["Ctrl+S", "No hace falta: todo se guarda solo"], ["Ctrl+O", "Abrir un Excel o CSV para continuar con esa tabla"], ["Arrastrar un archivo", "Lo mismo que Ctrl+O"],
    ["Ctrl+P", "Imprimir la tabla"], ["F1 o ?", "Ver esta ayuda"], ["Shift+F10", "Menú de la celda (como el clic derecho)"]]],
];
const teclas = t => t.split(/( \/ | o )/).map(p => p === " / " || p === " o " ? `<span class="o">${p.trim()}</span>` : p.split(/\+(?!$)/).map(x => `<kbd>${esc(x)}</kbd>`).join("+")).join(" ");
function pintarAtajos(q = "") {
  q = q.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const norm = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  $("aLista").innerHTML = ATAJOS.map(([g, xs]) => {
    const vis = xs.filter(([t, d]) => !q || norm(t + " " + d + " " + g).includes(q));
    return vis.length ? `<section><h3>${g}</h3><dl>${vis.map(([t, d]) => `<dt>${teclas(t)}</dt><dd>${esc(d)}</dd>`).join("")}</dl></section>` : "";
  }).join("") || `<p class="sub">No encontré un atajo con «${esc(q)}».</p>`;
}
function abrirAtajos() { $("aBuscar").value = ""; pintarAtajos(); $("aInicio").checked = leerLS("consejo", true); $("dAtajos").showModal(); $("aBuscar").focus(); }
$("aBuscar").addEventListener("input", e => pintarAtajos(e.target.value));
$("aBuscar").addEventListener("keydown", e => { if (e.key === "Escape") { e.preventDefault(); $("dAtajos").close(); } });
$("aInicio").onchange = e => guardarLS("consejo", e.target.checked);
$("dAtajos").addEventListener("close", () => R.focus());
["bAtajos", "bAyudaTop", "bAyudaPie"].forEach(id => $(id).onclick = abrirAtajos);

// ================== cinta ==================
function botonesEstado() {
  const f = VISTA[sel.r], b = $("bEstados");
  b.innerHTML = f ? Object.entries(CFG.transiciones[f.estado] || {}).map(([d, ev]) =>
    `<button data-est="${esc(d)}"><svg><use href="#i-flecha"/></svg>${esc(CFG.eventos[ev] || ev)}</button>`).join("") : "";
  const puede = f && editableFila(f);
  if (!puede) b.innerHTML = "";
  $("bConfirmar").disabled = !puede || !f.revisar;
  for (const id of ["bReclasificar", "bBorrar"]) $(id).disabled = !puede;
  $("bHistorial").disabled = !f;
  $("bDeshacer").disabled = !PILA_DESHACER.length; $("bRehacer").disabled = !PILA_REHACER.length;
}
$("bEstados").addEventListener("click", e => { const b = e.target.closest("[data-est]"); if (b) guardar(VISTA[sel.r], "estado", b.dataset.est); });
$("bConfirmar").onclick = confirmar; $("bReclasificar").onclick = reclasificar; $("bHistorial").onclick = historial;
$("bBorrar").onclick = borrar; $("bCopiar").onclick = copiarBoton; $("bPegar").onclick = pegarBoton; $("bCortar").onclick = cortarBoton;
$("bLlenar").onclick = llenarAbajo; $("bDeshacer").onclick = undo; $("bRehacer").onclick = redo; $("bFila").onclick = irFilaNueva;
$("bAZ").onclick = () => { orden = {k: COLS[sel.c].k, d: 1}; guardarLS("orden", orden); refrescar(); };
$("bZA").onclick = () => { orden = {k: COLS[sel.c].k, d: -1}; guardarLS("orden", orden); refrescar(); };
$("bFiltros").onclick = alternarFiltros; $("bReemplazar").onclick = abrirReemplazar;
$("bSinFiltro").onclick = () => { filtros = {}; busqueda = ""; $("buscar").value = ""; sincronizarRapidos(); refrescar(); };
$("bImprimir").onclick = () => window.print();
$("bTema").onclick = () => { const o = ["claro", "oscuro", "auto"], t = o[(o.indexOf(Tema.get()) + 1) % 3]; Tema.set(t); api("/api/yo", {method: "PATCH", body: {tema: t}}).catch(() => {}); toast("Tema: " + {claro: "claro", oscuro: "oscuro", auto: "automático"}[t]); };
document.querySelectorAll(".pestanas button").forEach(b => b.onclick = () => {
  document.querySelectorAll(".pestanas button").forEach(x => x.classList.toggle("on", x === b));
  document.querySelectorAll(".cinta").forEach(c => c.hidden = c.id !== "cinta-" + b.dataset.cinta);
});
function sincronizarRapidos() {
  const fb = filtros.bucket, fe = filtros.estado;
  $("fBucket").value = fb && fb.size === 1 ? [...fb][0] : "";
  $("fEstado").value = fe && fe.size === 1 ? [...fe][0] : "";
}
$("fBucket").onchange = e => { e.target.value ? filtros.bucket = new Set([e.target.value]) : delete filtros.bucket; refrescar(); };
$("fEstado").onchange = e => { e.target.value ? filtros.estado = new Set([e.target.value]) : delete filtros.estado; refrescar(); };

// ---------- descargar (el nombre del archivo lleva la fecha) ----------
function descargar(fmt, tablaId, proyectoId) {
  const q = new URLSearchParams();
  const per = $("expPeriodo").value;
  if (proyectoId) q.set("proyecto", proyectoId);
  else if (tablaId) q.set("tabla", tablaId);
  else if (per === "tabla" && esProyecto()) q.set("proyecto", TABLA.slice(1));
  else if (per === "tabla" && TABLA !== "todas") q.set("tabla", TABLA);
  else q.set("periodo", per === "tabla" ? "todo" : per);
  if (!tablaId && !proyectoId && $("soloVisibles").checked) q.set("ids", VISTA.map(f => f.id).join(","));
  const a = document.createElement("a"); a.href = `/api/exportar/${fmt}?${q}`; a.download = ""; document.body.append(a); a.click(); a.remove();
  toast("Descargando…");
}
document.querySelectorAll("[data-exp]").forEach(b => b.onclick = () => descargar(b.dataset.exp));

// ---------- abrir / arrastrar un archivo ----------
$("bAbrir").onclick = () => $("archivo").click();
$("archivo").onchange = e => { Importar.abrir(e.target.files[0]); e.target.value = ""; };
Importar.iniciar({
  tablaActual: () => hojaParaNuevos() ? {id: TABLA, nombre: nombreTabla(TABLA)} : null,
  alTerminar: async res => { await cargar(); irTabla(res.tabla_id); },
});

// ---------- entrada automática ----------
let simOn = false;
function pintarSim(s) {
  simOn = s.activo;
  $("vivo").classList.toggle("on", simOn);
  $("vivo").querySelector("span").textContent = simOn ? `Entrada automática: 1 mensaje cada ${s.intervalo} s` : "Entrada automática apagada";
  $("bSim").classList.toggle("activo", simOn);
  $("bSim").innerHTML = `<svg><use href="#i-${simOn ? "pausa" : "play"}"/></svg><span>${simOn ? "Apagar" : "Encender"}<br>entrada</span>`;
  $("simInt").value = String(s.intervalo);
}
$("bSim").onclick = async () => { try { pintarSim(await api("/api/simulador", {method: "POST", body: {activo: !simOn, intervalo: +$("simInt").value}})); } catch (e) { toast(e.message, true); } };
$("simInt").onchange = async () => { if (simOn) pintarSim(await api("/api/simulador", {method: "POST", body: {activo: true, intervalo: +$("simInt").value}})); };
$("bUno").onclick = async () => { try { const r = await api("/api/simulador/uno", {method: "POST"}); await cargar(); irA(r.id); } catch (e) { toast(e.message, true); } };

// ---------- red neuronal ----------
let entrenando = false;
function entrenandoUI(v) {
  if (entrenando && !v) { toast("Red neuronal reentrenada."); if (!$("hoja-modelo").hidden) dibujarHoja("modelo"); }
  entrenando = v;
  $("bEntrenar").disabled = v;
  $("eListo").textContent = v ? "Reentrenando la red neuronal…" : "Listo";
}
$("bEntrenar").onclick = async () => { try { await api("/api/modelo/reentrenar", {method: "POST"}); entrenandoUI(true); toast("Reentrenando (menos de un minuto)…"); } catch (e) { toast(e.message, true); } };
$("bVerModelo").onclick = () => irHoja("modelo");
$("zoom").onchange = e => { document.documentElement.style.setProperty("--z", +e.target.value / 100); guardarLS("zoom", e.target.value); };

// ---------- nuevo reporte (con ayuda de la IA) ----------
$("bNuevo").onclick = () => { $("fNuevo").reset(); $("nPrev").innerHTML = ""; $("dNuevo").showModal(); $("nTexto").focus(); };
$("nProbar").onclick = async () => {
  const t = $("nTexto").value.trim(); if (!t) return;
  const c = await api("/api/clasificar", {method: "POST", body: {texto: t}});
  $("nPrev").innerHTML = ["tipo", "area", "persona", "prioridad"].map(k =>
    `<div><span>${{tipo:"Tipo",area:"Área",persona:"Persona",prioridad:"Prioridad"}[k]} · ${Math.round(c.detalle[k].confianza * 100)}%</span>${esc(c[k])}</div>`).join("");
};
$("fNuevo").addEventListener("submit", async e => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  try {
    const r = await api("/api/ingresar", {method: "POST", body: {texto: $("nTexto").value, canal: $("nCanal").value, remitente: $("nRem").value, tabla_id: hojaParaNuevos()}});
    $("dNuevo").close(); await cargar(); irA(r.id);
    toast(`Registrado como «${r.tipo}» en ${BK[r.bucket]}.`);
  } catch (err) { toast(err.message, true); }
});
function irA(id) {
  irHoja("reportes");
  const f = FILAS.find(x => x.id === id);
  if (f && !enVista(f)) irTabla(f.tabla_id);
  let i = VISTA.findIndex(x => x.id === id);
  if (i < 0) { filtros = {}; busqueda = ""; $("buscar").value = ""; sincronizarRapidos(); refrescar(); i = VISTA.findIndex(x => x.id === id); }
  if (i >= 0) { ancla = null; sel = {r: i, c: 5}; pintarSel(); ver(); R.focus(); }
}

// ================== vistas: buckets, resumen, modelo ==================
function irHoja(h) {
  document.querySelectorAll("#vistas button").forEach(b => b.classList.toggle("activo", b.dataset.hoja === h));
  document.querySelectorAll(".hoja").forEach(x => x.hidden = x.id !== "hoja-" + h);
  if (h !== "reportes") dibujarHoja(h); else R.focus();
}
document.querySelectorAll("#vistas button").forEach(b => b.onclick = () => irHoja(b.dataset.hoja));
const PRI = {Alta: 0, Media: 1, Baja: 2};
function dibujarHoja(h) {
  const base = FILAS.filter(enVista);
  const alcance = TABLA === "todas" ? "todas las hojas" : esProyecto() ? `el proyecto «${proyectoActual()?.nombre}»` : `la hoja «${nombreTabla(TABLA)}»`;
  if (h === "buckets") {
    const abiertos = base.filter(f => !["Atendido", "Cancelado"].includes(f.estado));
    $("hoja-buckets").innerHTML = `<div class="pag"><h2>Buckets de trabajo</h2>
      <p class="sub">Reportes abiertos de ${esc(alcance)}, por bandeja. Haz clic en una tarjeta para verla en la tabla.</p>
      <div class="kan">${CFG.buckets.map(b => {
        const fs = abiertos.filter(f => f.bucket === b.id).sort((x, y) => PRI[x.prioridad] - PRI[y.prioridad] || y.id - x.id);
        return `<section class="col" style="--c:${COLOR_BK[b.id]}"><header><span>${fs.length}</span><b>${esc(b.nombre)}</b><p>${esc(b.descripcion)}</p></header>
          <div class="tarj">${fs.map(f => `<button class="tj" data-id="${f.id}"><small>#${f.id} · ${esc(f.canal)} · ${esc(f.area)} · <span class="${f.prioridad === "Alta" ? "alta" : ""}">${esc(f.prioridad)}</span></small>
            <span class="m">${esc(f.mensaje)}</span><small>${esc(f.tipo)} · ${esc(f.estado)}</small></button>`).join("") || '<small style="padding:8px;color:var(--mut)">Sin pendientes</small>'}</div></section>`;
      }).join("")}</div></div>`;
    $("hoja-buckets").querySelectorAll(".tj").forEach(t => t.onclick = () => irA(+t.dataset.id));
  }
  if (h === "resumen") {
    const n = base.length, cuenta = (k, v) => base.filter(f => f[k] === v).length;
    const pivote = (filasK, filasV, colK, colV, tit) => {
      const max = Math.max(1, ...filasV.flatMap(a => colV.map(b => base.filter(f => f[filasK] === a && f[colK] === b).length)));
      return `<div class="scroll"><table class="piv"><tr><th>${tit}</th>${colV.map(b => `<th>${esc(BK[b] || b)}</th>`).join("")}<th>Total</th></tr>
        ${filasV.map(a => { const cs = colV.map(b => base.filter(f => f[filasK] === a && f[colK] === b).length);
          return `<tr><td>${esc(BK[a] || a)}</td>${cs.map(x => `<td class="cal" style="--a:${(x / max * .45).toFixed(2)}">${x || ""}</td>`).join("")}<td>${cs.reduce((p, q) => p + q, 0)}</td></tr>`; }).join("")}
        <tr><td>Total</td>${colV.map(b => `<td>${cuenta(colK, b)}</td>`).join("")}<td>${n}</td></tr></table></div>`;
    };
    $("hoja-resumen").innerHTML = `<div class="pag"><h2>Resumen</h2><p class="sub">Tablas dinámicas de ${esc(alcance)}.</p>
      <div class="kpis"><div><b>${n}</b><span>reportes</span></div>
      <div><b>${base.filter(f => !["Atendido", "Cancelado"].includes(f.estado)).length}</b><span>abiertos</span></div>
      <div style="border-left-color:#e07b39"><b>${cuenta("estado", "Por revisar")}</b><span>por revisar</span></div>
      <div style="border-left-color:#c00000"><b>${base.filter(f => f.prioridad === "Alta" && !["Atendido", "Cancelado"].includes(f.estado)).length}</b><span>urgentes abiertos</span></div>
      <div><b>${n ? Math.round(base.reduce((a, f) => a + (f.confianza || 0), 0) / n * 100) : 0}%</b><span>confianza media de la IA</span></div></div>
      <div class="dosc"><div><h3>Tipo de reporte × Estado</h3>${pivote("tipo", CFG.tipos, "estado", CFG.estados, "Tipo")}</div>
      <div><h3>Área × Bucket</h3>${pivote("area", CFG.areas, "bucket", CFG.buckets.map(b => b.id), "Área")}</div>
      <div><h3>Persona × Prioridad</h3>${pivote("persona", CFG.personas, "prioridad", CFG.prioridades, "Persona")}</div>
      <div><h3>Canal × Estado</h3>${pivote("canal", CFG.canales.filter(c => cuenta("canal", c)), "estado", CFG.estados, "Canal")}</div></div></div>`;
  }
  if (h === "modelo") dibujarModelo();
}
async function dibujarModelo() {
  const m = await api("/api/modelo"), x = m.metricas || {}, ps = x.prueba_sintetica || {}, pe = x.prueba_externa || {};
  const NOM = {tipo: "Tipo", area: "Área", persona: "Persona", prioridad: "Prioridad"};
  const barras = o => Object.entries(NOM).filter(([k]) => k in o).map(([k, t]) =>
    `<div class="met"><span>${t}</span><div class="t"><i style="width:${o[k] * 100}%"></i></div><em>${Math.round(o[k] * 100)}%</em></div>`).join("");
  $("hoja-modelo").innerHTML = `<div class="pag"><h2>Red neuronal</h2>
    <p class="sub">Entrenada el ${esc(x.entrenado || "—")} con ${x.ejemplos_sinteticos || 0} mensajes sintéticos y ${x.correcciones_humanas || 0} correcciones del equipo, en ${x.segundos || "?"} s.</p>
    <div class="caja"><h3>Cómo está armada</h3><div class="arq">
      <span>Mensaje</span><svg><use href="#i-flecha"/></svg><span>Normalizar (minúsculas, sin acentos)</span><svg><use href="#i-flecha"/></svg>
      <span>TF-IDF de caracteres 2-5 + palabras 1-2</span><svg><use href="#i-flecha"/></svg><span>Perceptrón multicapa: 64 neuronas ReLU</span>
      <svg><use href="#i-flecha"/></svg><span>Softmax por campo: tipo, área, persona, prioridad</span><svg><use href="#i-flecha"/></svg>
      <span>Confianza &lt; ${Math.round(CFG.umbral * 100)}% → revisión manual</span></div></div>
    <div class="dosc">
      <div class="caja"><h3>Exactitud en datos sintéticos de prueba (15% apartado)</h3>${barras(ps)}</div>
      <div class="caja"><h3>Exactitud en ${pe.n || 0} mensajes escritos a mano (nunca vistos)</h3>${barras(pe)}
        ${(pe.fallos || []).length ? `<ul class="fallos">${pe.fallos.map(f => `<li><b>${esc(NOM[f.campo])}</b>: dijo «${esc(f.predicho)}», era «${esc(f.esperado)}» — <small>${esc(f.mensaje)}</small></li>`).join("")}</ul>` : ""}</div>
    </div>
    <div class="caja"><h3>Aprendizaje del equipo</h3>
      <p>${m.correcciones.total} correcciones guardadas, ${m.correcciones.nuevas} todavía no usadas. Cada corrección en la tabla queda como ejemplo; al reentrenar pesa como 8 ejemplos sintéticos.</p>
      <button class="btn" id="mEntrenar" ${m.entrenando ? "disabled" : ""}>${m.entrenando ? "Reentrenando…" : "Reentrenar ahora"}</button></div>
    <div class="caja"><h3>Probar la red</h3><div class="probar"><input id="mTxt" placeholder="Escribe un mensaje, p. ej.: andrea dice q no hay agua en la plaza norte" aria-label="Mensaje de prueba"><button id="mBtn">Clasificar</button></div><div id="mRes"></div></div>
  </div>`;
  $("mEntrenar").onclick = () => $("bEntrenar").click();
  const probar = async () => {
    const t = $("mTxt").value.trim(); if (!t) return;
    const c = await api("/api/clasificar", {method: "POST", body: {texto: t}});
    $("mRes").innerHTML = `<div class="dosc" style="margin-top:12px">${Object.entries(NOM).map(([k, n]) => `<div><b>${n}</b>${c.detalle[k].alternativas.map(([v, p]) =>
      `<div class="met"><span>${esc(v)}</span><div class="t"><i style="width:${p * 100}%"></i></div><em>${Math.round(p * 100)}%</em></div>`).join("")}</div>`).join("")}</div>
      <p>${c.revisar ? "Iría a <b>revisión manual</b>." : "Se registraría sin revisión."}</p>`;
  };
  $("mBtn").onclick = probar;
  $("mTxt").onkeydown = e => { if (e.key === "Enter") probar(); };
}

// ================== arranque ==================
(async () => {
  CFG = await api("/api/config");
  CFG.buckets.forEach(b => { BK[b.id] = b.nombre; BK_ID[b.nombre] = b.id; });
  $("fBucket").innerHTML += CFG.buckets.map(b => `<option>${esc(b.nombre)}</option>`).join("");
  $("fEstado").innerHTML += CFG.estados.map(e => `<option>${esc(e)}</option>`).join("");
  $("nCanal").innerHTML = CFG.canales.map(c => `<option${c === "WhatsApp" ? " selected" : ""}>${esc(c)}</option>`).join("");
  const z = leerLS("zoom", "100"); $("zoom").value = z; document.documentElement.style.setProperty("--z", +z / 100);
  [TABLAS, PROYECTOS] = await Promise.all([api("/api/tablas"), api("/api/proyectos")]);
  const q = new URLSearchParams(location.search), pedida = +q.get("tabla"), pedidoP = +q.get("proyecto");
  const guardada = leerLS("tabla", null);
  TABLA = PROYECTOS.some(x => x.id === pedidoP) ? "p" + pedidoP : TABLAS.some(t => t.id === pedida) ? pedida
    : TABLAS.some(t => t.id === guardada) || guardada === "todas" || PROYECTOS.some(x => "p" + x.id === guardada) ? guardada : tablaDeHoy();
  await cargar();
  R.focus();
  if (leerLS("consejo", true)) setTimeout(() => toast("Consejo: pulsa F1 para ver los atajos de teclado (como en Excel)."), 900);
  sondeo();
})().catch(e => toast("No se pudo conectar con el servidor: " + e.message, true));
}

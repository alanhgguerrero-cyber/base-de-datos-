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
const toast = (msg, err, accion) => {            // accion: {texto, hacer} pone un botón dentro del aviso
  const t = $("toast"); t.textContent = msg; t.className = "toast" + (err ? " err" : "");
  if (accion) { const b = document.createElement("button"); b.textContent = accion.texto; b.onclick = () => { t.hidden = true; accion.hacer(); }; t.append(b); }
  t.hidden = false; clearTimeout(tt); tt = setTimeout(() => t.hidden = true, err ? 6500 : accion ? 5500 : 2800); };
const guardarLS = (k, v) => { try { localStorage.setItem("rep." + k, JSON.stringify(v)); } catch {} };
const leerLS = (k, d) => { try { return JSON.parse(localStorage.getItem("rep." + k)) ?? d; } catch { return d; } };
const letra = i => { let s = ""; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = (i - m - 1) / 26; } return s; };
const p2 = n => String(n).padStart(2, "0");
const hoyISO = () => { const d = new Date(); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; };
const ahoraTxt = () => { const d = new Date(); return `${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()} ${p2(d.getHours())}:${p2(d.getMinutes())}`; };
const diaISO = n => { const d = new Date(); d.setDate(d.getDate() - n); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; };
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const fechaFacil = s => {                        // "Hoy 14:30", "Ayer 9:05", "12 dic 9:05"
  const m = String(s || "").match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/); if (!m) return String(s || "");
  const dia = `${m[1]}-${m[2]}-${m[3]}`, h = `${+m[4]}:${m[5]}`;
  return dia === hoyISO() ? `Hoy ${h}` : dia === diaISO(1) ? `Ayer ${h}` : `${+m[3]} ${MESES[m[2] - 1]}${m[1] == new Date().getFullYear() ? "" : " " + m[1]} ${h}`;
};
const comparar = new Intl.Collator("es", {numeric: true}).compare;
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
const fechaVer = s => { const m = String(s || "").match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/); return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : String(s || ""); };

// ================== estado ==================
let CFG = null, FILAS = [], TABLAS = [], PROYECTOS = [], VISTA = [], VERSION = "", BK = {}, BK_ID = {};
let EQUIPO = [], COMPARTIDOS = new Map();        // cuentas que atienden reportes · los que me compartieron
let TABLA = "todas";            // "todas" · "mios" = los que me tocan · número = una hoja · "p7" = proyecto 7 (varias hojas juntas)
const COLOR_BK = {urgente:"#c00000", revision:"#e07b39", logistica:"#2b6cb0", eventos:"#7b4bb7", instalaciones:"#2f855a", perdidos:"#8a6d1f"};
const anchos = leerLS("anchos", {});
let sel = {r: 0, c: 0}, ancla = null, editando = null, arrastrando = false;
let filtros = {}, verFiltros = leerLS("verFiltros", true), orden = leerLS("orden2", {k: "fecha", d: -1}), busqueda = "";
let PILA_DESHACER = [], PILA_REHACER = [];
let NUEVA = {};                                  // borrador de la fila nueva (la última, con *)
let nuevos = new Set(), idsPrevios = null;
let EXCEL = leerLS("modoExcel", false);          // false: lista sencilla · true: cuadrícula con letras, números y todas las columnas
let COLS_ELEGIDAS = leerLS("columnas", null);    // columnas de la lista sencilla (null = las recomendadas)
let MARCADOS = new Set();                        // reportes elegidos con la casilla
const TANDA = 120; let TOPE = TANDA;             // la lista se dibuja por partes: solo lo que ya se recorrió
let VISTA_ACT = "reportes";
let TOCADO = null;                               // último reporte cambiado: no se mueve ni se va de la vista mientras siga elegido
let REDIBUJAR = false;                           // llegó algo del servidor mientras se escribía en una celda
let ESPERA = null;                               // letras tecleadas mientras se crea la fila nueva

const nombreTabla = id => TABLAS.find(t => t.id === id)?.nombre || "";
const hojaDe = id => TABLAS.find(t => t.id === id);
const esProyecto = () => typeof TABLA === "string" && TABLA[0] === "p";
const proyectoActual = () => esProyecto() ? PROYECTOS.find(x => x.id === +TABLA.slice(1)) : null;
const hojasVista = () => TABLA === "todas" || TABLA === "mios" ? null : esProyecto() ? (proyectoActual()?.hojas || []) : [TABLA];
const enVista = f => { if (TABLA === "mios") return f.asignado_id === CFG.yo.id || COMPARTIDOS.has(f.id); const h = hojasVista(); return !h || h.includes(f.tabla_id); };
const editableHoja = id => hojaDe(id)?.editable ?? true;
const editableFila = f => !f || editableHoja(f.tabla_id) || f.asignado_id === CFG.yo.id || !!COMPARTIDOS.get(f.id)?.puede_editar;
const editableDato = (f, k) => editableFila(f) || k === "asignado_id";       // cualquiera puede pasarle un reporte a alguien
const NADIE = "Sin responsable", nombreDe = id => id == null || id === "" ? NADIE : EQUIPO.find(p => p.id === +id)?.nombre || "Otra cuenta";
const responsables = () => [...EQUIPO.filter(p => p.recibe).sort((a, b) => (a.estado === "ausente") - (b.estado === "ausente") || comparar(a.nombre, b.nombre)).map(p => p.nombre), NADIE];
const hojaParaNuevos = () => typeof TABLA === "number" && editableHoja(TABLA) ? TABLA : null;   // null → tu propia hoja
const avisoSoloLectura = f => toast(`Esta fila está en «${nombreTabla(f.tabla_id)}», de ${hojaDe(f.tabla_id)?.dueno_nombre || "otra persona"}. Para cambiarla, asígnatela o pide que te la compartan.`, true);
const nombreVista = () => TABLA === "todas" ? "Todos los reportes" : TABLA === "mios" ? "Me tocan a mí" : esProyecto() ? proyectoActual()?.nombre || "" : nombreTabla(TABLA);
const estadosPosibles = desde => {            // estados alcanzables por el autómata (para la lista)
  const vistos = new Set([desde]), cola = [desde];
  while (cola.length) for (const v of Object.keys(CFG.transiciones[cola.shift()] || {})) if (!vistos.has(v)) { vistos.add(v); cola.push(v); }
  return CFG.estados.filter(e => vistos.has(e));
};
const TODAS = [      // t: nombre completo (el de Excel) · s: nombre en la lista sencilla
  {k:"id", t:"ID", s:"Número", w:52, ws:90, tipo:"ro", num:true},
  {k:"fecha", t:"Fecha/hora", s:"Cuándo", w:128, ws:90, tipo:"texto", ver:v => fechaVer(v), clave:f => f.fecha, az:["Más antiguos primero", "Más recientes primero"]},
  {k:"canal", t:"Canal", s:"Cómo llegó", w:96, ws:130, tipo:"lista", op:() => CFG.canales},
  {k:"remitente", t:"Remitente", w:150, ws:170, tipo:"texto", vacio:true},
  {k:"mensaje", t:"Mensaje original", s:"Qué reportaron", w:360, ws:340, tipo:"texto"},
  {k:"tipo", t:"Tipo de reporte", s:"Tipo", w:130, ws:138, tipo:"lista", op:() => CFG.tipos},
  {k:"area", t:"Área", w:130, ws:112, tipo:"lista", op:() => CFG.areas},
  {k:"persona", t:"Persona", s:"Quién reportó", w:110, ws:118, tipo:"lista", op:() => CFG.personas},
  {k:"prioridad", t:"Prioridad", w:80, ws:94, tipo:"lista", op:() => CFG.prioridades, clave:f => CFG.prioridades.indexOf(f.prioridad), az:["Alta primero", "Baja primero"]},
  {k:"bucket", t:"Bandeja", w:130, ws:155, tipo:"lista", op:() => CFG.buckets.map(b => b.nombre), ver:v => BK[v] || v || ""},
  {k:"confianza", t:"Confianza IA", s:"Seguridad de la IA", w:96, ws:155, tipo:"ro", num:true, ver:v => v == null ? "" : Math.round(v * 100) + "%", az:["Menos segura primero", "Más segura primero"]},
  {k:"revisar", t:"Revisar", s:"¿Falta revisar?", w:70, ws:145, tipo:"lista", op:() => ["Sí", "No"], ver:v => v === true || v === 1 ? "Sí" : v === false || v === 0 ? "No" : String(v ?? "")},
  {k:"estado", t:"Estado", w:104, ws:128, tipo:"lista", op:f => f ? estadosPosibles(f.estado) : CFG.estados, clave:f => CFG.estados.indexOf(f.estado), az:["Por revisar primero", "Terminados primero"]},
  {k:"asignado_id", t:"Responsable", w:140, ws:152, tipo:"lista", vacio:true, op:responsables, ver:nombreDe},
  {k:"solucion", t:"Solución", s:"Cómo se resolvió", w:200, ws:200, tipo:"texto", vacio:true},
  {k:"tabla_id", t:"Hoja", w:150, ws:165, tipo:"lista", op:() => TABLAS.filter(t => t.editable).map(t => t.nombre), ver:v => nombreTabla(v)},
];
const COL = Object.fromEntries(TODAS.map(c => [c.k, c]));
const ORDEN_SIMPLE = ["estado", "mensaje", "tipo", "area", "persona", "asignado_id", "prioridad", "fecha", "solucion", "tabla_id", "canal", "remitente", "bucket", "revisar", "confianza", "id"];
const RECOMENDADAS = ["estado", "mensaje", "tipo", "area", "persona", "asignado_id", "fecha"], FIJAS = ["estado", "mensaje"];
let COLS = TODAS;                                // las columnas que se ven ahora
function armarColumnas() {
  const k = COLS[sel.c]?.k;
  COLS = EXCEL ? TODAS : ORDEN_SIMPLE.filter(x => FIJAS.includes(x) || (COLS_ELEGIDAS || RECOMENDADAS).includes(x)).map(x => COL[x]);
  sel.c = Math.max(0, iCol(k)); if (ancla) ancla.c = Math.min(ancla.c, COLS.length - 1);
  document.body.className = EXCEL ? "excel" : "simple";
  $("barraExcel").hidden = !EXCEL || VISTA_ACT !== "reportes";
}
const titulo = c => EXCEL ? c.t : c.s || c.t;
const ancho = c => anchos[(EXCEL ? "" : "s.") + c.k] || (EXCEL ? c.w : c.ws);
const iCol = k => COLS.findIndex(c => c.k === k);
const texto = (f, c) => c.ver ? c.ver(f[c.k]) : String(f[c.k] ?? "");
// valor que entiende el servidor a partir de lo que se ve o se escribe
const aServidor = (k, v) => k === "asignado_id" ? (v === NADIE ? "" : String(EQUIPO.find(p => p.nombre === v)?.id ?? v ?? "")) : k === "tabla_id" ? String(TABLAS.find(t => t.nombre === v || String(t.id) === String(v))?.id ?? v) : String(v ?? "");
// valor crudo guardado en la fila → lo que hay que mandar para restaurarlo (deshacer)
const crudoAServidor = (k, v) => k === "revisar" ? (v ? "Sí" : "No") : String(v ?? "");
const editable = c => c.tipo !== "ro";
const filaNueva = r => r === VISTA.length;
const conFilaNueva = () => TABLA !== "mios" && (typeof TABLA !== "number" || editableHoja(TABLA));
const totalFilas = () => VISTA.length + (conFilaNueva() ? 1 : 0);

// ================== datos ==================
async function cargar() {
  const [d, t, pr] = await Promise.all([api("/api/reportes"), api("/api/tablas"), api("/api/proyectos")]);
  PROYECTOS = pr;
  const antes = idsPrevios;
  idsPrevios = new Set(d.filas.map(f => f.id));
  nuevos = antes ? new Set(d.filas.filter(f => !antes.has(f.id)).map(f => f.id)) : new Set();
  EQUIPO = d.equipo; COMPARTIDOS = new Map(d.compartidos.map(c => [c.reporte_id, c]));
  FILAS = d.filas; TABLAS = t; VERSION = d.version; Object.assign(CFG, d.opciones);
  for (const id of MARCADOS) if (!idsPrevios.has(id)) MARCADOS.delete(id);
  if (typeof TABLA === "number" && !TABLAS.some(x => x.id === TABLA)) TABLA = "todas";
  if (esProyecto() && !proyectoActual()) TABLA = "todas";
  pintarSim(d.simulador);
  entrenandoUI(d.entrenando);
  refrescar();
}
async function sondeo() {
  try {
    const v = await api("/api/version"); Chat.version(v.chat);
    if (v.version !== VERSION && !editando && !enFicha()) await cargar();
    entrenandoUI(v.entrenando);
  } catch {}
  setTimeout(sondeo, 2000);
}

// ================== vista (tabla + filtros + orden) ==================
const pasa = (f, menos) => {
  if (!enVista(f)) return false;
  for (const [k, set] of Object.entries(filtros)) if (k !== menos && set && !set.has(texto(f, COL[k]))) return false;
  if (!busqueda) return true;
  const palabras = sinAcentos(busqueda).split(/\s+/), todo = f._b ??= sinAcentos(TODAS.map(c => texto(f, c)).join(" "));
  return palabras.every(p => todo.includes(p));
};
const sinAcentos = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
function calcularVista() {
  const fijo = VISTA[sel.r]?.id === TOCADO ? TOCADO : TOCADO = null, p = sel.r, vecinos = fijo ? [VISTA[p - 1]?.id, VISTA[p + 1]?.id] : [];
  VISTA = FILAS.filter(f => f.id === fijo || pasa(f));
  const c = COL[orden.k] || COL.fecha, clave = c.num ? f => f[c.k] || 0 : c.clave || (f => texto(f, c));
  const cl = new Map(VISTA.map(f => [f, clave(f)])), num = typeof cl.values().next().value === "number", d = orden.d;
  const comp = num ? (x, y) => x - y : c.k === "fecha" ? (x, y) => x < y ? -1 : x > y ? 1 : 0 : comparar;
  VISTA.sort((a, b) => comp(cl.get(a), cl.get(b)) * d || b.id - a.id);
  if (!fijo) return;                               // el que se acaba de cambiar se queda en su lugar, como en Excel
  const f = VISTA.find(x => x.id === fijo), resto = VISTA.filter(x => x !== f);
  const i = resto.findIndex(x => x.id === vecinos[0]), j = resto.findIndex(x => x.id === vecinos[1]);
  if (f && (i >= 0 || j >= 0)) { resto.splice(i >= 0 ? i + 1 : j, 0, f); VISTA = resto; }
}
function refrescar() {
  if (editando) { REDIBUJAR = true; return; }      // no se le quita la celda a quien está escribiendo
  REDIBUJAR = false;
  const idSel = VISTA[sel.r]?.id;
  armarColumnas(); calcularVista();
  if (idSel != null) { const i = VISTA.findIndex(f => f.id === idSel); if (i >= 0) sel.r = i; }
  sel.r = Math.max(0, Math.min(sel.r, totalFilas() - 1));
  dibujarTabla();
  pintarTabs(); pintarFiltros();
  if (VISTA_ACT !== "reportes") dibujarHoja(VISTA_ACT);
}

// ================== rejilla ==================
const ICO = n => `<svg><use href="#i-${n}"/></svg>`;
function filasHTML(desde, hasta) {
  let s = "";
  for (let r = desde; r < Math.min(hasta, VISTA.length); r++) {
    const f = VISTA[r];
    s += `<tr class="${f.estado === "Cancelado" ? "can" : ""}${nuevos.has(f.id) ? " nuevo" : ""}${MARCADOS.has(f.id) ? " marcado" : ""}"><th>${EXCEL ? r + 2
      : `<input type="checkbox" class="marca" data-id="${f.id}" aria-label="Elegir el reporte ${f.id}" ${MARCADOS.has(f.id) ? "checked" : ""}>`}</th>` + COLS.map((c, i) => celda(f, c, r, i)).join("") + "</tr>";
  }
  return s;
}
function filaNuevaHTML() {
  if (!conFilaNueva()) return "";
  const rn = VISTA.length, hayBorrador = Object.keys(NUEVA).length > 0;
  return `<tr class="nueva"><th title="Agregar un reporte${hojaParaNuevos() ? "" : ": irá a tu hoja"}">+</th>` + COLS.map((c, i) => {
    const v = NUEVA[c.k];
    const txt = v != null ? esc(c.k === "tabla_id" ? nombreTabla(+v) || v : v) : c.k === "mensaje" && !hayBorrador ? `<span class="ph">Escribe aquí otro reporte${hojaParaNuevos() ? "" : " (irá a tu hoja)"}…</span>` : "";
    return `<td class="${c.tipo === "lista" ? "lista" : ""}" data-r="${rn}" data-c="${i}">${txt}</td>`;
  }).join("") + "</tr>";
}
function dibujarTabla() {
  TOPE = Math.max(TOPE, sel.r + 30);
  const cols = COLS.map(c => `<col style="width:${!EXCEL && c.k === "mensaje" ? "auto" : ancho(c) + "px"}">`).join("");
  const redim = i => `<span class="redim" data-c="${i}" title="Arrastra para cambiar el ancho; doble clic para ajustar"></span>`;
  const letras = EXCEL ? `<tr class="letras"><th class="esq"></th>${COLS.map((c, i) => `<th data-c="${i}">${letra(i)}${redim(i)}</th>`).join("")}</tr>` : "";
  const cabs = COLS.map((c, i) => {
    const act = filtros[c.k] || orden.k === c.k, flecha = orden.k === c.k ? (orden.d > 0 ? "▲" : "▼") : "▾";
    const boton = !EXCEL ? (act ? `<span class="flt act">${filtros[c.k] && orden.k !== c.k ? "●" : flecha}</span>` : "") : verFiltros ? `<button class="flt${act ? " act" : ""}" data-f="${i}" aria-label="Filtrar ${esc(c.t)}">${flecha}</button>` : "";
    return `<th data-c="${i}" class="${act ? "act" : ""}" title="${EXCEL ? esc(c.t) + (editable(c) ? "" : " (lo calcula el sistema)") : "Ordenar o filtrar por «" + esc(titulo(c)) + "»"}">${esc(titulo(c))}${boton}${EXCEL || c.k === "mensaje" ? "" : redim(i)}</th>`;
  }).join("");
  const todos = VISTA.length && VISTA.every(f => MARCADOS.has(f.id));
  $("tabla").style.minWidth = EXCEL ? "" : 46 + COLS.reduce((a, c) => a + (c.k === "mensaje" ? (innerWidth < 700 ? 230 : 216) : ancho(c)), 0) + "px";
  $("tabla").innerHTML = `<colgroup><col style="width:46px">${cols}</colgroup><thead>${letras}<tr class="cabs"><th class="esq">${EXCEL ? "1" : `<input type="checkbox" id="marcaTodos" aria-label="Elegir todos" title="Elegir todos" ${todos ? "checked" : ""}>`}</th>${cabs}</tr></thead>
    <tbody>${filasHTML(0, TOPE)}${TOPE >= VISTA.length ? filaNuevaHTML() : ""}</tbody>`;
  nuevos.clear();
  vacioUI(); encabezadoUI(); pintarSel();
}
function dibujarMas(hasta) {                      // agrega las filas que siguen sin volver a dibujar las anteriores
  if (TOPE >= VISTA.length) return;
  const antes = TOPE; TOPE = hasta || TOPE + TANDA;
  $("tabla").tBodies[0].insertAdjacentHTML("beforeend", filasHTML(antes, TOPE) + (TOPE >= VISTA.length ? filaNuevaHTML() : ""));
}
function vacioUI() {
  const v = $("vacio"), filtrado = busqueda || Object.keys(filtros).length;
  v.hidden = VISTA.length > 0;
  if (v.hidden) return;
  v.innerHTML = filtrado ? `<b>Ningún reporte coincide</b><span>Prueba con otra palabra o quita los filtros.</span><button class="bt prim" data-v="quitar">Quitar filtros</button>`
    : conFilaNueva() ? `<b>Todavía no hay reportes aquí</b><span>Cuando registres uno, aparecerá en esta lista.</span><button class="bt prim" data-v="nuevo">${ICO("mas")}Nuevo reporte</button>`
    : `<b>Esta hoja está vacía</b><span>Es de ${esc(hojaDe(TABLA)?.dueno_nombre || "otra persona")}. Verás aquí lo que registre.</span>`;
}
$("vacio").onclick = e => { const b = e.target.closest("[data-v]"); if (b) b.dataset.v === "quitar" ? quitarFiltros() : $("bNuevo").click(); };
function encabezadoUI() {
  const total = FILAS.filter(enVista).length, n = VISTA.length - VISTA.filter(f => f.id === TOCADO && !pasa(f)).length, h = typeof TABLA === "number" ? hojaDe(TABLA) : null;
  $("eCuenta").textContent = n === total ? plural(total, "reporte", "reportes") : `${n} de ${total} reportes`;
  $("tituloLibro").textContent = nombreVista(); document.title = nombreVista() + " · Reportes";
  $("subLibro").innerHTML = TABLA === "todas" ? "De todas las hojas juntas" : TABLA === "mios" ? "Los que tienes asignados y los que te compartieron"
    : esProyecto() ? `Proyecto: junta ${plural(proyectoActual().hojas.length, "hoja", "hojas")}${proyectoActual().hojas.some(i => !editableHoja(i)) ? ". Lo que está en gris es de otras personas" : ""}`
    : h.compartida ? "Entrada del área: todo el equipo la puede cambiar"
    : h.propia ? "Tu hoja: todos la ven y solo tú la cambias"
    : `${h.editable ? "" : ICO("candado")}Hoja de ${esc(h.dueno_nombre)}${h.editable ? "" : ": puedes verla, pero no cambiarla"}`;
}
const CLASE_ESTADO = {"Por revisar": "e-rev", "Pendiente": "e-pen", "En proceso": "e-pro", "Atendido": "e-ate", "Cancelado": "e-can"};
const pildora = (txt, cls) => `<span class="pill ${cls}">${esc(txt)}</span>`;
function celda(f, c, r, i) {
  let cls = c.tipo === "lista" ? "lista" : "";
  if (c.num) cls += " num";
  if (!editableDato(f, c.k)) cls += " bloq";
  const v = texto(f, c);
  let html = esc(v);
  if (c.k === "confianza") {
    const p = Math.round((f.confianza || 0) * 100);
    html = `<span class="barra${f.confianza < CFG.umbral ? " baja" : ""}" style="width:${p}%"></span><span class="ntxt">${p}%</span>`;
  } else if (c.k === "bucket") html = `<span class="bk" style="background:${COLOR_BK[f.bucket] || "#999"}"></span>` + html;
  else if (c.k === "estado") html = pildora(v, CLASE_ESTADO[v]);
  else if (c.k === "prioridad" && v === "Alta") html = pildora(v, "e-alta");
  else if (c.k === "mensaje") html = `<span class="msj">${!EXCEL && f.prioridad === "Alta" && !["Atendido", "Cancelado"].includes(f.estado) && iCol("prioridad") < 0 ? `<b class="urge">Urgente</b> ` : ""}${html}</span>`;
  else if (c.k === "asignado_id") html = f.asignado_id == null ? (["Atendido", "Cancelado"].includes(f.estado) ? "" : `<span class="falta">${NADIE}</span>`) : EXCEL ? html : `<span class="quien${f.asignado_id === CFG.yo.id ? " yo" : ""}"><i>${esc(iniciales(v))}</i><span>${html}</span></span>`;
  else if (c.k === "fecha" && !EXCEL) html = esc(fechaFacil(f.fecha));
  else if (v === "Sin especificar") html = `<span class="falta"${EXCEL ? "" : ` title="Sin especificar"`}>${EXCEL ? "Sin especificar" : "—"}</span>`;
  return `<td class="${cls}" data-r="${r}" data-c="${i}">${html}</td>`;
}
const td = (r, c) => $("tabla").tBodies[0]?.rows[r]?.cells[c + 1];
const rango = () => { const a = ancla || sel;
  return {r1: Math.min(a.r, sel.r), r2: Math.max(a.r, sel.r), c1: Math.min(a.c, sel.c), c2: Math.max(a.c, sel.c)}; };

function pintarSel() {
  const T = $("tabla");
  T.querySelectorAll(".sel,.rango,.colsel,.filsel").forEach(e => e.classList.remove("sel", "rango", "colsel", "filsel"));
  if (sel.r >= TOPE) dibujarMas(sel.r + 40);
  const g = rango(), fin = Math.min(g.r2, TOPE);
  if (g.r1 !== g.r2 || g.c1 !== g.c2)
    for (let r = g.r1; r <= fin; r++) for (let c = g.c1; c <= g.c2; c++) td(r, c)?.classList.add("rango");
  td(sel.r, sel.c)?.classList.add("sel");
  for (let c = g.c1; c <= g.c2; c++) T.querySelectorAll(`thead th[data-c="${c}"]`).forEach(h => h.classList.add("colsel"));
  const filas = T.tBodies[0].rows;
  for (let r = g.r1; r <= fin; r++) filas[r]?.classList.add("filsel");
  const f = VISTA[sel.r], c = COLS[sel.c];
  $("nombreCelda").value = g.r1 !== g.r2 || g.c1 !== g.c2 ? `${letra(g.c1)}${g.r1 + 2}:${letra(g.c2)}${g.r2 + 2}` : `${letra(sel.c)}${sel.r + 2}`;
  $("fx").value = f ? texto(f, c) : (NUEVA[c.k] ?? "");
  $("fx").readOnly = c.tipo !== "texto";
  $("fx").placeholder = filaNueva(sel.r) ? "Fila nueva: escribe el mensaje para crear el reporte" : "";
  barraEstado(g);
  $("bDeshacer").disabled = !PILA_DESHACER.length; $("bRehacer").disabled = !PILA_REHACER.length;
  pintarFicha();
}
function barraEstado(g) {
  if (!EXCEL) { $("eSel").textContent = MARCADOS.size ? plural(MARCADOS.size, "elegido", "elegidos") : ""; return; }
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
  const arriba = rr.top + $("tabla").tHead.offsetHeight, izq = rr.left + 46;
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
const CON_ANTES = new Set(["mensaje", "tipo", "area", "persona", "prioridad", "remitente", "fecha", "solucion", "asignado_id"]);   // si alguien más lo cambió, se avisa en vez de pisarlo
async function guardarLote(cambios, nuevosL = [], {registrar = true, aviso = ""} = {}) {
  cambios = cambios.filter(x => String(x.f[x.k] ?? "") !== String(x.valor) && crudoAServidor(x.k, x.f[x.k]) !== String(x.valor));
  if (!cambios.length && !nuevosL.length) return {creados: []};
  const antes = cambios.map(x => ({id: x.f.id, k: x.k, antes: x.f[x.k]}));
  listoUI("Guardando…");
  let res;
  try {
    res = await api("/api/reportes/lote", {method: "POST", body: {
      cambios: cambios.map(x => ({id: x.f.id, campo: x.k, valor: x.valor, ...(CON_ANTES.has(x.k) ? {antes: String(x.f[x.k] ?? "")} : {})})), nuevos: nuevosL,
      tabla_id: hojaParaNuevos()}});
  } catch (e) { toast(e.message, true); listoUI(); ficha_ = ""; pintarFicha(); return {creados: []}; }
  for (const f of res.filas) { const x = FILAS.find(y => y.id === f.id); if (x) Object.assign(x, f, {_b: undefined}); }
  FILAS.push(...res.creados);
  idsPrevios?.add && res.creados.forEach(f => idsPrevios.add(f.id));
  if (cambios.some(x => x.f.id === VISTA[sel.r]?.id)) TOCADO = VISTA[sel.r].id;
  if (registrar) {
    const grupo = antes.map(a => ({...a, despues: FILAS.find(f => f.id === a.id)?.[a.k]})).filter(a => String(a.antes) !== String(a.despues));
    const creados = res.creados.map(f => f.id);
    if (grupo.length || creados.length) { PILA_DESHACER.push({cambios: grupo, creados}); PILA_REHACER = []; }
  }
  refrescar();
  const nCamb = res.filas.length, nCre = res.creados.length, nErr = res.errores.length;
  if (nErr) { cargar().catch(() => {}); toast(`${nErr === 1 ? "Un cambio no se pudo aplicar" : nErr + " cambios no se pudieron aplicar"}: ${res.errores[0].error}`, true); }
  else if (aviso) toast(aviso.replace("{n}", nCamb).replace("{c}", nCre), false, registrar && nCamb && DESHACER);
  else if (registrar) toast(cambios.some(x => ["tipo", "area", "persona", "prioridad"].includes(x.k)) ? "Guardado. La IA aprenderá de esta corrección." : "Guardado.", false, DESHACER);
  listoUI();
  return res;
}
const DESHACER = {texto: "Deshacer", hacer: () => undo()};
function listoUI(txt) { $("eListo").textContent = txt || "Todo guardado"; $("eListo").classList.toggle("ocupado", !!txt); }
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
  if (!nueva && !editableDato(f, c.k)) return avisoSoloLectura(f);
  if (c.tipo === "ro") { toast(c.k === "id" ? "El número lo pone el sistema y no se cambia." : "Este dato lo calcula la IA."); return; }
  if (c.tipo === "lista" || c.k === "remitente") return abrirLista(inicial);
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
    if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); if (nueva && c.k === "mensaje" && e.key === "Tab" && inp.value.trim()) return terminar(true, true); terminar(true); mover(e.key === "Tab" ? 0 : (e.shiftKey ? -1 : 1), e.key === "Tab" ? (e.shiftKey ? -1 : 1) : 0); }
    else if (e.key === "Escape") { e.preventDefault(); terminar(false); }
    e.stopPropagation();
  });
  inp.addEventListener("blur", () => terminar(true));
}
function insertarEnCursor(inp, t) { const a = inp.selectionStart, b = inp.selectionEnd; inp.value = inp.value.slice(0, a) + t + inp.value.slice(b); inp.setSelectionRange(a + t.length, a + t.length); }
function terminar(ok, seguir) {                    // seguir: Tab en el mensaje de la fila nueva → continúa con el tipo de ese reporte
  if (!editando) return;
  const {inp, f, c, nueva} = editando; editando = null;
  const v = inp.value; inp.remove();
  $("rejilla").focus();
  if (REDIBUJAR) refrescar();
  if (!ok) return;
  if (nueva) return valorFilaNueva(c.k, v, seguir);
  if (!v.trim() && !c.vacio) { toast(`«${titulo(c)}» no puede quedar vacío.`, true); return; }
  guardar(f, c.k, v);
}
async function valorFilaNueva(k, v, seguir) {
  if (v === "" || v == null) delete NUEVA[k]; else NUEVA[k] = k === "tabla_id" ? aServidor(k, v) : v;
  if (NUEVA.mensaje && String(NUEVA.mensaje).trim()) {
    const datos = {...NUEVA}; NUEVA = {}; if (seguir) ESPERA = "";
    const res = await guardarLote([], [datos], {aviso: "Reporte agregado. La IA llenó lo que faltaba."});
    const id = res.creados?.[0]?.id;
    const i = id ? VISTA.findIndex(x => x.id === id) : -1, letras = ESPERA; ESPERA = null;
    if (i >= 0 && !editando) {
      ancla = null; sel = seguir ? {r: i, c: Math.min(sel.c + 1, COLS.length - 1)} : {r: VISTA.length, c: sel.c}; pintarSel();
      if (seguir) { ver(); if (letras) editarTexto(letras); }
    }
  } else { dibujarTabla(); if (Object.keys(NUEVA).length) toast("Ahora escribe el mensaje para crear el reporte."); }
}

// ---------- celdas con opciones: se escribe el principio y Tab lo completa ----------
function remitentes() {                            // los más frecuentes primero
  const n = new Map(); for (const f of FILAS) if (f.remitente) n.set(f.remitente, (n.get(f.remitente) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1]).map(x => x[0]);
}
function abrirLista(inicial) {
  const c = COLS[sel.c], f = VISTA[sel.r], nueva = filaNueva(sel.r), cel = td(sel.r, sel.c);
  if (!cel || editando) return;
  if (!nueva && !editableDato(f, c.k)) return avisoSoloLectura(f);
  const valor = nueva ? (c.k === "tabla_id" ? nombreTabla(+NUEVA[c.k]) : NUEVA[c.k] ?? "") : texto(f, c), libre = c.k === "remitente", ops = libre ? remitentes() : null;
  const inp = document.createElement("input");
  inp.className = "ed"; inp.setAttribute("aria-label", titulo(c));
  cel.append(inp);
  Autollenar.poner(inp, {...(libre ? {ops: () => ops, libre} : {...campoAuto(c.k), ops: () => c.op(nueva ? null : f)}), valor, celda: true, fin: (v, tecla) => {
    if (editando?.inp !== inp) return;
    editando = null; inp.parentElement.remove();
    if (tecla !== "salir") R.focus();
    if (tecla === "Ctrl+Enter") v = v ?? valor;
    if (v != null) tecla === "Ctrl+Enter" && !nueva ? llenarSeleccion(v) : nueva ? valorFilaNueva(c.k, v) : guardar(f, c.k, v);
    if (REDIBUJAR) refrescar();
    if (tecla.endsWith("Tab")) mover(0, tecla === "Tab" ? 1 : -1);
    else if (tecla.endsWith("Enter") && !tecla.startsWith("Ctrl")) mover(tecla === "Enter" ? 1 : -1, 0);
  }});
  editando = {inp, f, c, nueva, r: sel.r};
  if (inicial != null) inp.value = inicial;
  inp.focus(); inicial == null ? inp.select() : inp.setSelectionRange(inicial.length, inicial.length);
  Autollenar.abrir(inp, inicial != null);
}

// ================== operaciones de varias celdas ==================
function celdasSeleccion(soloEditables = true) {
  const g = rango(), out = [];
  for (let r = g.r1; r <= Math.min(g.r2, VISTA.length - 1); r++)
    for (let c = g.c1; c <= g.c2; c++) if (!soloEditables || (editable(COLS[c]) && editableDato(VISTA[r], COLS[c].k))) out.push({f: VISTA[r], c: COLS[c], r, ci: c});
  return out;
}
function llenarSeleccion(valor) {                 // Ctrl+Enter: el mismo valor en todas las celdas elegidas
  if (editando) { editando.inp.remove(); editando = null; R.focus(); if (REDIBUJAR) refrescar(); }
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
      const col = COLS[c]; if (!editable(col) || col.k === "mensaje" || !editableDato(VISTA[r], col.k)) continue;
      cambios.push({f: VISTA[r], k: col.k, valor: crudoAServidor(col.k, VISTA[origen][col.k])});
    }
  if (!cambios.length) return toast("No hay celdas que llenar (el mensaje y el ID no se copian).");
  guardarLote(cambios, [], {aviso: "Llenado hacia abajo: {n} filas."});
}
function borrarContenido() {                      // Supr
  const cs = celdasSeleccion(), vaciables = cs.filter(x => x.c.vacio);
  if (!vaciables.length) return toast("Ese dato no puede quedar vacío. Para borrar el reporte completo usa «Eliminar».", true);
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
        if (!editable(col) || !editableDato(VISTA[r], col.k)) { omitidas++; return; }
        if (!v.trim() && !col.vacio) { omitidas++; return; }
        cambios.push({f: VISTA[r], k: col.k, valor: aServidor(col.k, v)});
      });
    } else {
      const n = {};
      fila.forEach((v, j) => { const col = COLS[g.c1 + j]; if (col && editable(col) && v.trim()) n[col.k] = col.k === "tabla_id" ? aServidor(col.k, v) : v; });
      if (n.mensaje) nuevosL.push(n); else if (Object.keys(n).length) omitidas++;
    }
  });
  if (!cambios.length && !nuevosL.length) return toast(omitidas ? "Esas celdas no se pueden cambiar (solo lectura, ID o confianza)." : "No había nada que pegar ahí. Para agregar reportes, pega incluyendo el mensaje.", true);
  await guardarLote(cambios, nuevosL, {aviso: `Pegado: {n} filas cambiadas${nuevosL.length ? ", {c} reportes nuevos" : ""}${omitidas ? ` (se omitieron ${omitidas} datos que no se pueden cambiar o estaban vacíos)` : ""}.`});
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
  const conLista = c.tipo === "lista" || EXCEL && c.k !== "id";      // en fechas y mensajes no sirve elegir uno por uno: para eso está el buscador
  const vals = conLista ? [...new Set(FILAS.filter(enVista).map(f => texto(f, c)))].sort(comparar).slice(0, 600) : [];
  const [az, za] = c.az || ["De la A a la Z", "De la Z a la A"], marca = d => orden.k === c.k && orden.d === d ? "<small>✓</small>" : "";
  const act = filtros[c.k];
  p.className = "pop filtro";
  p.innerHTML = `<div class="op" data-o="1">${az}${marca(1)}</div><div class="op" data-o="-1">${za}${marca(-1)}</div>${conLista ? `<hr>
    ${vals.length > 7 ? `<input type="search" placeholder="Buscar en la lista" aria-label="Buscar valores">` : ""}
    <div class="lst"><label><input type="checkbox" class="todos" ${!act ? "checked" : ""}> <b>Todos</b></label>
    ${vals.map(v => `<label><input type="checkbox" value="${esc(v)}" ${!act || act.has(v) ? "checked" : ""}> ${esc(v) || "(vacías)"}</label>`).join("")}</div>
    <div class="fila"><button class="cancel">Cancelar</button><button class="prim ok">Mostrar</button></div>` : ""}`;
  const r = boton.getBoundingClientRect();
  p.hidden = false;
  p.style.left = Math.max(8, Math.min(EXCEL ? r.right - 270 : r.left, innerWidth - 278)) + "px";
  p.style.top = r.bottom + 4 + "px";
  const cajas = () => [...p.querySelectorAll(".lst input:not(.todos)")];
  p.querySelectorAll("[data-o]").forEach(o => o.onclick = () => { orden = {k: c.k, d: +o.dataset.o}; guardarLS("orden2", orden); p.hidden = true; TOPE = TANDA; sel.r = 0; VISTA = []; refrescar(); R.scrollTop = 0; });
  if (!conLista) return;
  p.querySelector(".todos").onchange = e => cajas().forEach(x => x.checked = e.target.checked);
  if (p.querySelector("input[type=search]")) p.querySelector("input[type=search]").oninput = e => { const q = e.target.value.toLowerCase(); cajas().forEach(x => x.parentElement.hidden = !x.value.toLowerCase().includes(q)); };
  p.querySelector(".cancel").onclick = () => p.hidden = true;
  p.querySelector(".ok").onclick = () => {
    const marcados = cajas().filter(x => x.checked).map(x => x.value);
    if (marcados.length === vals.length) delete filtros[c.k]; else filtros[c.k] = new Set(marcados);
    p.hidden = true; nuevoFiltro();
  };
}
function alternarFiltros() {
  verFiltros = !verFiltros; guardarLS("verFiltros", verFiltros);
  if (!verFiltros) filtros = {};
  refrescar(); toast(verFiltros ? "Filtros a la vista (flecha ▾ en cada encabezado)." : "Filtros quitados.");
}

// ================== ratón ==================
const R = $("rejilla");
R.addEventListener("mousedown", e => {
  if (e.button !== 0) return;
  const f = e.target.closest(".flt");
  if (f) { e.preventDefault(); abrirFiltro(+f.dataset.f, f); return; }
  const rd = e.target.closest(".redim");
  if (rd) { e.preventDefault(); redimensionar(+rd.dataset.c, e.clientX); return; }
  if (e.target.closest("tbody th input, thead th input")) return;
  const h = e.target.closest("thead th[data-c]");
  if (h && !EXCEL) { e.preventDefault(); e.stopPropagation(); abrirFiltro(+h.dataset.c, h); return; }
  if (h) { seleccionar(0, +h.dataset.c, Math.max(0, VISTA.length - 1), +h.dataset.c); return; }
  const fh = e.target.closest("tbody th");
  if (fh) { const r = fh.parentElement.rowIndex - (EXCEL ? 2 : 1); if (!EXCEL) return; seleccionar(r, 0, r, COLS.length - 1); return; }
  const c = e.target.closest("td[data-r]"); if (!c) return;
  if (editando && c.contains(editando.inp)) return;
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
R.addEventListener("click", e => {
  const c = e.target.closest("td[data-r]");
  if (!c || editando || e.shiftKey) return;
  if (c.classList.contains("lista") && e.clientX > c.getBoundingClientRect().right - 30) return abrirLista();   // la flechita abre las opciones
  if (filaNueva(+c.dataset.r) && !EXCEL && COLS[+c.dataset.c].k === "mensaje") return editarTexto();
  if (angosta.matches && !filaNueva(+c.dataset.r)) verFicha(true);
});
R.addEventListener("change", e => {                // casillas para elegir varios reportes
  if (e.target.id === "marcaTodos") { MARCADOS = e.target.checked ? new Set(VISTA.map(f => f.id)) : new Set(); dibujarTabla(); }
  else if (e.target.classList.contains("marca")) {
    e.target.checked ? MARCADOS.add(+e.target.dataset.id) : MARCADOS.delete(+e.target.dataset.id);
    e.target.closest("tr").classList.toggle("marcado", e.target.checked); $("marcaTodos").checked = VISTA.every(f => MARCADOS.has(f.id)); pintarSel();
  } else return;
  if (MARCADOS.size && !angosta.matches) verFicha(true);
});
R.addEventListener("scroll", () => { if (TOPE < VISTA.length && R.scrollTop + R.clientHeight > R.scrollHeight - 900) { dibujarMas(); pintarSel(); } }, {passive: true});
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
  const k = (EXCEL ? "" : "s.") + COLS[i].k, w0 = ancho(COLS[i]), col = $("tabla").querySelectorAll("colgroup col")[i + 1];
  const mv = e => { anchos[k] = Math.max(40, w0 + e.clientX - x0); col.style.width = anchos[k] + "px"; };
  const up = () => { removeEventListener("mousemove", mv); removeEventListener("mouseup", up); guardarLS("anchos", anchos); };
  addEventListener("mousemove", mv); addEventListener("mouseup", up);
}
function autoAjustar(i) {                          // doble clic en el borde: ancho justo, como en Excel
  const c = COLS[i], cx = document.createElement("canvas").getContext("2d");
  cx.font = getComputedStyle(R).font;
  const textos = [titulo(c), ...VISTA.slice(0, 400).map(f => texto(f, c))];
  anchos[(EXCEL ? "" : "s.") + c.k] = Math.min(600, Math.max(50, ...textos.map(t => cx.measureText(t).width + (EXCEL ? 30 : 56))));
  guardarLS("anchos", anchos); dibujarTabla();
}

// ================== teclado (atajos de Excel) ==================
R.addEventListener("keydown", e => {
  if (editando) return;
  if (ESPERA != null) { if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) ESPERA += e.key; e.preventDefault(); return; }
  const ctrl = e.ctrlKey || e.metaKey, k = e.key, kl = k.toLowerCase(), pag = Math.max(1, Math.floor(R.clientHeight / (td(0, 0)?.offsetHeight || 24)) - 2);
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
  else if (ctrl && kl === "p") imprimir();
  else if (ctrl && kl === "o") $("archivo").click();
  else if (ctrl && (k === "-" || k === "Subtract")) borrar();
  else if (ctrl && (k === "+" || k === "=" || k === "Add")) irFilaNueva();
  else if (ctrl && (k === ";" || k === ":")) fechaHoraEnCelda(k === ":");
  else if (k === "Delete") borrarContenido();
  else if (k === "Backspace") { editable(COLS[sel.c]) ? editarTexto("") : borrarContenido(); }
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
  if (e.key === "Escape") { $("menu").hidden = true; $("pop").hidden = true; }
  if (!enRejilla() && !e.target.closest("input,textarea,select,dialog")) {      // atajos que sirven fuera de la tabla
    if (ctrl && e.key.toLowerCase() === "o") { e.preventDefault(); $("archivo").click(); }
    if (ctrl && e.key.toLowerCase() === "p") { e.preventDefault(); imprimir(); }
  }
});
addEventListener("mousedown", e => {
  if (!e.target.closest("#menu")) $("menu").hidden = true;
  if (!e.target.closest("#pop") && !e.target.closest("thead th") && !e.target.closest("td.sel")) $("pop").hidden = true;
});
function fechaHoraEnCelda(soloHora) {
  if (COLS[sel.c].k !== "fecha") return toast("Ctrl + ; escribe la fecha de hoy en la columna de la fecha.");
  const f = VISTA[sel.r];
  if (!f) return valorFilaNueva("fecha", ahoraTxt());
  const actual = fechaVer(f.fecha);
  guardar(f, "fecha", soloHora ? `${actual.slice(0, 10)} ${ahoraTxt().slice(11)}` : `${ahoraTxt().slice(0, 10)} ${actual.slice(11) || ahoraTxt().slice(11)}`);
}
function irFilaNueva() { ancla = null; sel = {r: VISTA.length, c: iCol("mensaje")}; pintarSel(); ver(); R.focus(); editarTexto(); toast("Escribe lo que pasó y pulsa Enter."); }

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
$("buscar").addEventListener("input", e => { clearTimeout(tb); tb = setTimeout(() => { busqueda = e.target.value.trim(); if (VISTA_ACT !== "reportes") irHoja("reportes", false); nuevoFiltro(); }, 150); });

// ================== menú contextual ==================
const PASO = {iniciar: "Empezar a atender", terminar: "Marcar como atendido", pausar: "Regresar a pendiente", cancelar: "Cancelar el reporte", reabrir: "Volver a abrir"};
const pasosDe = f => Object.entries(CFG.transiciones[f.estado] || {}).filter(([, ev]) => PASO[ev]);   // confirmar y corregir tienen su propio botón
const op = (a, txt, extra = "", atajo = "") => `<button class="op ${extra}" data-a="${a}">${txt}${atajo ? `<kbd>${atajo}</kbd>` : ""}</button>`;
function menuContextual(x, y) {
  const f = VISTA[sel.r], puede = f && editableFila(f), m = $("menu");
  const otras = TABLAS.filter(t => f && t.id !== f.tabla_id && t.editable).slice(0, 6);
  m.onclick = null;
  m.innerHTML = !f ? op("pegarBoton", "Pegar", "", "Ctrl+V") + op("irFilaNueva", "Escribir un reporte nuevo")
    : (EXCEL ? "" : op("detalle", "Ver detalle"))
    + (puede && f.revisar ? op("confirmar", "Los datos están bien") : "")
    + (puede ? pasosDe(f).map(([d, ev]) => `<button class="op" data-paso="${esc(d)}">${PASO[ev]}</button>`).join("") + "<hr>" : `<div class="sub-t">Hoja de ${esc(hojaDe(f.tabla_id)?.dueno_nombre || "otra persona")}: solo puedes verla</div>`)
    + (f.asignado_id === CFG.yo.id || ["Atendido", "Cancelado"].includes(f.estado) ? "" : op("tomar", "Yo lo atiendo")) + op("compartir", "Compartir…")
    + (EXCEL && puede ? op("cortarM", "Cortar", "", "Ctrl+X") : "") + op("copiarBoton", "Copiar", "", "Ctrl+C")
    + (EXCEL && puede ? op("pegarBoton", "Pegar", "", "Ctrl+V") + op("llenarAbajo", "Llenar hacia abajo", "", "Ctrl+D") + op("borrarContenido", "Borrar contenido", "", "Supr") : "")
    + op("historial", "Ver historial")
    + (puede ? op("reclasificar", "Clasificar otra vez con la IA") + (otras.length ? `<hr><div class="sub-t">Mover a otra hoja</div>${otras.map(t => `<button class="op" data-mover="${t.id}">${esc(corto(t.nombre))}</button>`).join("")}` : "") + "<hr>" + op("borrar", "Eliminar", "rojo") : "");
  ponerMenu(x, y);
}
function ponerMenu(x, y, arriba) {
  const m = $("menu"); m.hidden = false; m.scrollTop = 0;
  m.style.left = Math.max(8, Math.min(x, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, Math.min(arriba ? y - m.offsetHeight : y, innerHeight - m.offsetHeight - 8)) + "px";
}
$("menu").addEventListener("click", e => {
  const o = e.target.closest("[data-a],[data-mover],[data-paso]"); if (!o) return;
  $("menu").hidden = true; R.focus();
  if (o.dataset.paso) return guardar(VISTA[sel.r], "estado", o.dataset.paso);
  if (o.dataset.mover) { const ids = celdasSeleccion(false).map(x => x.f); return guardarLote([...new Set(ids)].map(f => ({f, k: "tabla_id", valor: o.dataset.mover})), [], {aviso: "Movido a «" + nombreTabla(+o.dataset.mover) + "»."}); }
  ({cortarM: cortarBoton, copiarBoton, pegarBoton, llenarAbajo, borrarContenido, confirmar, reclasificar, historial, borrar, irFilaNueva, tomar, compartir, detalle: () => verFicha(true)})[o.dataset.a]?.();
});
$("menu").addEventListener("keydown", e => {       // flechas dentro del menú
  if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
  e.preventDefault();
  const xs = [...$("menu").querySelectorAll("button.op:not(.des):not([hidden])")], i = xs.indexOf(document.activeElement);
  xs[(i + (e.key === "ArrowDown" ? 1 : -1) + xs.length) % xs.length]?.focus();
});
const aplicar = (f, nuevo) => { Object.assign(f, nuevo, {_b: undefined}); refrescar(); };
async function confirmar() {
  const f = VISTA[sel.r]; if (!f) return;
  try { aplicar(f, await api(`/api/reportes/${f.id}/confirmar`, {method: "POST"})); toast("Confirmado. Quedó pendiente de atender."); }
  catch (e) { toast(e.message, true); }
}
async function reclasificar() {
  const f = VISTA[sel.r]; if (!f) return;
  try { aplicar(f, await api(`/api/reportes/${f.id}/reclasificar`, {method: "POST"})); toast("La IA volvió a clasificar el reporte."); }
  catch (e) { toast(e.message, true); }
}
async function tomar() {
  const f = VISTA[sel.r]; if (!f) return;
  try { aplicar(f, await api(`/api/reportes/${f.id}/tomar`, {method: "POST"})); toast("Es tuyo. Quedó en proceso."); }
  catch (e) { toast(e.message, true); }
}
function compartir() { const f = VISTA[sel.r]; if (f) location.href = "index.html#reporte/" + f.id + "/compartir"; }
async function historial() {
  const f = VISTA[sel.r]; if (!f) return;
  const h = await api(`/api/reportes/${f.id}/historial`);
  $("hTit").textContent = `Historial del reporte ${f.id}`;
  $("hCuerpo").innerHTML = `<p class="sub">${esc(f.mensaje)}</p><div class="scroll"><table class="hist"><tr><th>Cuándo</th><th>Estaba</th><th>Pasó a</th><th>Qué se hizo</th><th>Quién</th></tr>
    ${h.map(x => `<tr><td>${esc(fechaVer(x.fecha))}</td><td>${esc(x.origen || "—")}</td><td>${esc(x.destino)}</td><td>${esc(CFG.eventos[x.evento] || x.evento)}${x.nota ? `<small>${esc(x.nota)}</small>` : ""}</td><td>${esc(x.usuario)}</td></tr>`).join("")}</table></div>`;
  $("dHist").showModal();
}
async function borrar() {
  const g = rango(), ids = MARCADOS.size ? [...MARCADOS] : VISTA.slice(g.r1, Math.min(g.r2, VISTA.length - 1) + 1).map(f => f.id);
  if (!ids.length) return;
  if (!(await confirmarDialogo(`¿Eliminar ${plural(ids.length, "reporte", "reportes")}? Esto no se puede deshacer.`))) return;
  try { for (const id of ids) await api(`/api/reportes/${id}`, {method: "DELETE"}); }
  catch (e) { toast(e.message, true); }
  ancla = null; MARCADOS.clear(); await cargar(); R.focus();
}
function confirmarDialogo(msg, si = "Eliminar") {
  return new Promise(res => {
    const d = document.createElement("dialog");
    d.innerHTML = `<form method="dialog"><h2>Confirmar</h2><p>${esc(msg)}</p><div class="acciones"><button value="no">Cancelar</button><button class="prim" value="si">${esc(si)}</button></div></form>`;
    document.body.append(d); d.showModal();
    d.addEventListener("close", () => { res(d.returnValue === "si"); d.remove(); });
  });
}

// ================== detalle del reporte (panel de la derecha) ==================
const angosta = matchMedia("(max-width:900px)");
let FICHA = leerLS("ficha", true), ficha_ = "";
const enFicha = () => $("ficha").contains(document.activeElement) && document.activeElement.matches("textarea,select,.au-in");
function verFicha(si, recordar) {
  $("app").classList.toggle("con-ficha", si && VISTA_ACT === "reportes");
  $("bFicha").setAttribute("aria-pressed", si);
  if (recordar) guardarLS("ficha", FICHA = si);
  if (si) { ficha_ = ""; pintarFicha(); }
}
// lo que necesita un campo que se completa solo: sus opciones y, si la lista se puede ampliar, cómo agregar una
const campoAuto = k => ({ops: () => COL[k].op(), lista: Autollenar.LISTAS[k], crear: Autollenar.LISTAS[k] && (v => agregarOpcion(k, v))});
async function agregarOpcion(k, v) {
  try {
    const n = await Autollenar.agregar(api, CFG, k, v);
    if (n) setTimeout(() => toast(`«${n}» ya está en la lista de ${Autollenar.LISTAS[k]}. La IA lo reconocerá en los mensajes.`), 900);
    return n;
  } catch (e) { toast(e.message, true); return null; }
}
function pintarFicha() {
  const F = $("ficha");
  if (!$("app").classList.contains("con-ficha")) return;
  const cerrar = `<button class="fc-x" data-f="cerrar" aria-label="Cerrar el detalle" title="Cerrar">${ICO("x")}</button>`;
  if (MARCADOS.size) {
    if (enFicha() && Autollenar.abierto()) return;
    ficha_ = "";
    const auto = (k, t) => `<label>${t}<input class="au-in" data-au="${k}" placeholder="Dejar como está"></label>`;
    const campo = (k, t, xs) => `<label>${t}<select data-varios="${k}"><option value="">Dejar como está</option>${xs.map(o => Array.isArray(o) ? `<option value="${o[0]}">${esc(o[1])}</option>` : `<option>${esc(o)}</option>`).join("")}</select></label>`;
    F.innerHTML = `<div class="fc-cab"><b>${plural(MARCADOS.size, "reporte elegido", "reportes elegidos")}</b>${cerrar}</div>
      <p class="fc-de">Lo que cambies aquí se aplica a todos los elegidos.</p>
      <div class="fc-campos">${campo("estado", "Estado", CFG.estados.filter(e => e !== "Por revisar"))}${campo("prioridad", "Prioridad", CFG.prioridades)}${auto("tipo", "Tipo")}${auto("area", "Área")}
      ${auto("persona", "Quién reportó")}${auto("asignado_id", "Responsable")}${campo("tabla_id", "Mover a la hoja", TABLAS.filter(t => t.editable).map(t => [t.id, corto(t.nombre)]))}</div>
      <div class="fc-mas"><button data-f="soltar">${ICO("x")}Ya no elegir ninguno</button><button data-f="borrar" class="rojo">${ICO("borrar")}Eliminar los elegidos</button></div>`;
    F.querySelectorAll(".au-in").forEach(i => Autollenar.poner(i, {...campoAuto(i.dataset.au), valor: "", fin: v => v && cambiarVarios(i.dataset.au, aServidor(i.dataset.au, v))}));
    return;
  }
  const f = VISTA[sel.r];
  if (!f) {
    ficha_ = "";
    F.innerHTML = `<div class="fc-cab"><b>Detalle</b>${cerrar}</div><div class="fc-vacia">${ICO("ficha")}<span>Elige un reporte de la lista para ver sus datos y cambiarlos aquí.</span></div>`;
    return;
  }
  const firma = JSON.stringify([f.id, f.estado, f.revisar, f.mensaje, f.tipo, f.area, f.persona, f.prioridad, f.tabla_id, f.remitente, f.fecha, f.asignado_id, f.solucion, EQUIPO.length]);
  if (firma === ficha_ || (enFicha() && ficha_.startsWith(`[${f.id},`) && document.activeElement.tagName === "TEXTAREA")) return;
  const foco = enFicha() ? document.activeElement.dataset.k || document.activeElement.dataset.au : null, llenando = Autollenar.estado(), mismo = ficha_.startsWith(`[${f.id},`), alto = F.scrollTop;
  ficha_ = firma;
  const puede = editableFila(f), no = puede ? "" : "disabled";
  const campo = (k, t, cls = "") => `<label class="${cls}">${t}<input class="au-in" data-au="${k}" ${editableDato(f, k) ? "" : "disabled"}></label>`;
  const cerrado = ["Atendido", "Cancelado"].includes(f.estado), mio = f.asignado_id === CFG.yo.id;
  const pasos = puede ? pasosDe(f) : [];
  F.innerHTML = `<div class="fc-cab"><b>Reporte ${f.id}</b>${pildora(f.estado, CLASE_ESTADO[f.estado])}${cerrar}</div>
    <p class="fc-de">${esc(fechaFacil(f.fecha))} · ${esc(f.canal)}${f.remitente ? " · " + esc(f.remitente) : ""}</p>
    ${puede ? "" : `<div class="fc-nota">${ICO("candado")}<span>Está en la hoja de <b>${esc(hojaDe(f.tabla_id)?.dueno_nombre || "otra persona")}</b>. Puedes verlo; para cambiarlo, tómalo o pide que te lo compartan.</span></div>`}
    ${cerrado ? "" : `<div class="fc-resp">${campo("asignado_id", mio ? "Responsable: te toca a ti" : "Responsable", "ancho")}${mio ? "" : `<button class="fc-bt" data-f="tomar">Yo lo atiendo</button>`}</div>`}
    ${puede && f.revisar ? `<div class="fc-duda"><b>¿La IA lo entendió bien?</b><p>Tuvo dudas. Corrige abajo lo que esté mal, o confirma si todo está bien.</p><button class="fc-bt prim" data-f="confirmar">${ICO("ok")}Los datos están bien</button></div>` : ""}
    <label>Qué reportaron<textarea data-k="mensaje" ${no}>${esc(f.mensaje)}</textarea></label>
    ${pasos.length && !f.revisar ? `<div class="fc-pasos"><h3>¿Qué sigue?</h3>${pasos.filter(([, ev]) => ev !== "cancelar").map(([d, ev]) => `<button class="fc-bt${ev === "iniciar" || ev === "terminar" ? " prim" : ""}" data-paso="${esc(d)}">${PASO[ev]}</button>`).join("")}</div>` : ""}
    ${f.estado === "Atendido" || f.estado === "En proceso" ? `<label>¿Cómo se resolvió?<textarea data-k="solucion" class="baja" placeholder="Opcional. Ej.: Se cambió la lámpara" ${no}>${esc(f.solucion || "")}</textarea></label>` : ""}
    <div class="fc-campos">${campo("tipo", "Tipo")}${campo("area", "Área")}${campo("persona", "Quién reportó")}${campo("prioridad", "Prioridad")}
      <label class="ancho">Guardado en la hoja<select data-k="tabla_id" ${no}>${TABLAS.filter(t => t.editable || t.id === f.tabla_id).map(t => `<option value="${t.id}" ${t.id === f.tabla_id ? "selected" : ""}>${esc(t.nombre)}</option>`).join("")}</select></label></div>
    <div class="fc-mas"><button data-f="compartir">${ICO("compartir")}Compartir…</button><button data-f="historial">${ICO("reloj")}Ver historial</button>${puede ? `<button data-f="reclasificar">${ICO("ia")}Clasificar otra vez con la IA</button>
      ${pasos.some(([, ev]) => ev === "cancelar") ? `<button data-paso="Cancelado">${ICO("x")}Cancelar el reporte</button>` : ""}<button data-f="borrar" class="rojo">${ICO("borrar")}Eliminar</button>` : ""}</div>`;
  F.querySelectorAll(".au-in").forEach(i => Autollenar.poner(i, {...campoAuto(i.dataset.au), valor: texto(f, COL[i.dataset.au]),
    fin: v => { const x = FILAS.find(y => y.id === f.id); if (v != null && x) guardar(x, i.dataset.au, v); }}));
  const otro = foco && F.querySelector(`[data-k="${foco}"],[data-au="${foco}"]`);
  if (otro) otro.classList.contains("au-in") ? Autollenar.retomar(otro, llenando) : otro.focus();
  F.scrollTop = mismo ? alto : 0;
}
$("ficha").addEventListener("click", e => {
  const b = e.target.closest("[data-f],[data-paso]"); if (!b) return;
  if (b.dataset.paso) return guardar(VISTA[sel.r], "estado", b.dataset.paso);
  ({cerrar: () => { verFicha(false, !angosta.matches); R.focus(); }, soltar: () => { MARCADOS.clear(); dibujarTabla(); if (angosta.matches || !FICHA) verFicha(false); }, confirmar, reclasificar, historial, borrar, tomar, compartir})[b.dataset.f]();
});
async function cambiarVarios(k, valor) {
  const elegidos = FILAS.filter(x => MARCADOS.has(x.id)), mios = elegidos.filter(f => editableDato(f, k)), ajenos = elegidos.length - mios.length;
  await guardarLote(mios.map(x => ({f: x, k, valor})), [], {aviso: `Listo: {n} de ${elegidos.length} reportes cambiaron.`});
  if (ajenos) toast(`${plural(ajenos, "reporte es", "reportes son")} de otra persona y no se ${ajenos === 1 ? "cambió" : "cambiaron"}.`, true);
}
$("ficha").addEventListener("change", e => {
  const s = e.target, f = VISTA[sel.r];
  if (s.classList.contains("au-in")) return;       // esos avisan por su cuenta
  if (s.dataset.varios) return s.value && cambiarVarios(s.dataset.varios, s.value);
  if (!f || !s.dataset.k) return;
  if (s.dataset.k === "mensaje" && !s.value.trim()) { s.value = f.mensaje; return toast("El mensaje no puede quedar vacío.", true); }
  guardar(f, s.dataset.k, s.value);
});
angosta.addEventListener("change", () => verFicha(!angosta.matches && FICHA));
$("bFicha").onclick = () => verFicha(!$("app").classList.contains("con-ficha"), true);

// ================== abajo: en qué hoja estoy ==================
const DIA_CORTO = {"Lunes": "Lun", "Martes": "Mar", "Miércoles": "Mié", "Jueves": "Jue", "Viernes": "Vie", "Sábado": "Sáb", "Domingo": "Dom"};
const corto = n => { const m = n.match(/^(\S+) (\d+ \S+) (\d{4})(.*)$/); if (!m || !DIA_CORTO[m[1]]) return n; return `${DIA_CORTO[m[1]]} ${m[2]}${m[3] == new Date().getFullYear() ? "" : " " + m[3]}${m[4]}`; };
const iniciales = n => (String(n || "").match(/[\p{L}\p{N}]+/gu) || ["?"]).slice(0, 2).map(x => x[0]).join("").toUpperCase();
function ordenTabs() {                     // el orden de las hojas (también para Ctrl+Re Pág / Av Pág)
  const mias = TABLAS.filter(t => t.propia), entrada = TABLAS.filter(t => t.compartida), otras = TABLAS.filter(t => !t.propia && !t.compartida);
  return {mias, entrada, otras, lista: ["todas", "mios", ...PROYECTOS.map(x => "p" + x.id), ...mias.map(t => t.id), ...entrada.map(t => t.id), ...otras.map(t => t.id)]};
}
let CUENTA = new Map();                    // reportes por hoja
const nReportes = id => CUENTA.get(id) || 0;
const nProyecto = x => x.hojas.reduce((a, h) => a + nReportes(h), 0);
const hojaDeHoy = () => TABLAS.filter(t => t.compartida && t.fecha === hoyISO()).sort((a, b) => b.id - a.id)[0];
function grupos() {                        // todo lo que hay además de las pestañas fijas
  const o = ordenTabs(), hoy = hojaDeHoy();
  const deHoja = t => ({v: t.id, n: corto(t.nombre), d: `${t.compartida || t.propia ? "" : t.dueno_nombre + " · "}${nReportes(t.id)}`, i: t.editable ? "lista" : "candado"});
  return [["Mis hojas", o.mias.map(deHoja)], ["Proyectos", PROYECTOS.map(x => ({v: "p" + x.id, n: x.nombre, d: `${plural(x.hojas.length, "hoja", "hojas")} · ${nProyecto(x)}`, i: "proyecto"}))],
    ["Días anteriores", o.entrada.filter(t => t !== hoy).map(deHoja)], ["Del equipo", o.otras.map(deHoja)]].filter(g => g[1].length);
}
/** Pocas pestañas y siempre las mismas; las demás hojas están en «Más hojas». Si abres una de esas, aparece como pestaña. */
function pintarTabs() {
  CUENTA = new Map(); for (const f of FILAS) CUENTA.set(f.tabla_id, (CUENTA.get(f.tabla_id) || 0) + 1);
  const o = ordenTabs(), hoy = hojaDeHoy(), mia = o.mias[0], abierto = f => !["Atendido", "Cancelado"].includes(f.estado);
  const xs = [["todas", "Todos", FILAS.length], hoy && [hoy.id, "Hoy", nReportes(hoy.id)],
    ["mios", "Me tocan", FILAS.filter(f => abierto(f) && (f.asignado_id === CFG.yo.id || COMPARTIDOS.has(f.id))).length], mia && [mia.id, "Mi hoja", nReportes(mia.id)]].filter(Boolean);
  if (!xs.some(x => String(x[0]) === String(TABLA))) xs.push([TABLA, esProyecto() ? proyectoActual()?.nombre : corto(nombreTabla(TABLA)), FILAS.filter(enVista).length]);
  const mas = grupos().reduce((a, g) => a + g[1].length, 0) > (mia ? 1 : 0);
  $("tabs").innerHTML = xs.map(([v, n, c]) => `<button data-t="${v}" class="tab" ${String(v) === String(TABLA) ? 'aria-current="true"' : ""} title="${esc(n)}: ${plural(c, "reporte", "reportes")}"><span>${esc(n)}</span><em>${c}</em></button>`).join("")
    + (mas ? `<button class="tab otras" id="bOtras" aria-haspopup="menu">Más hojas<svg class="sube"><use href="#i-subirmenu"/></svg></button>` : "")
    + `<button class="tab crear" id="bNuevaTabla" aria-haspopup="menu" aria-label="Crear una hoja o un proyecto" title="Crear una hoja o un proyecto">${ICO("mas")}</button>`;
}
function irTabla(t) {
  TABLA = t === "todas" || t === "mios" ? t : String(t)[0] === "p" ? String(t) : +t; guardarLS("tabla", TABLA);
  NUEVA = {}; ancla = null; filtros = {}; MARCADOS.clear();
  const u = new URL(location); u.searchParams.delete("tabla"); u.searchParams.delete("proyecto");
  if (esProyecto()) u.searchParams.set("proyecto", TABLA.slice(1)); else if (TABLA !== "todas") u.searchParams.set("tabla", TABLA);
  history.replaceState(null, "", u);
  nuevoFiltro(); R.focus();
}
function cambiarTabla(paso) {
  const l = ordenTabs().lista, i = l.indexOf(TABLA);
  irTabla(l[Math.max(0, Math.min(l.length - 1, i + paso))]);
}
$("tabs").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  const r = b.getBoundingClientRect();
  if (b.id === "bNuevaTabla") return menuCrear(r);
  if (b.dataset.t) return b.dataset.t === String(TABLA) ? R.focus() : irTabla(b.dataset.t);
  const gs = grupos(), total = gs.reduce((a, g) => a + g[1].length, 0);
  abrirMenu(r.left, r.top - 8, (total > 8 ? `<input class="m-busca" type="search" placeholder="Buscar una hoja, un día o una persona" aria-label="Buscar una hoja">` : "")
    + gs.map(([n, xs]) => `<section><div class="sub-t">${n}</div>${xs.map(x => `<button class="op${String(x.v) === String(TABLA) ? " on" : ""}" data-m="${x.v}"><span class="iz">${ICO(x.i)}<span>${esc(x.n)}</span></span><em>${esc(x.d)}</em></button>`).join("")}</section>`).join(""), irTabla, true);
  const q = $("menu").querySelector(".m-busca");
  if (q) q.oninput = () => $("menu").querySelectorAll("section").forEach(g => { let n = 0; g.querySelectorAll("[data-m]").forEach(o => n += !(o.hidden = !sinAcentos(o.textContent).includes(sinAcentos(q.value.trim())))); g.hidden = !n; });
});
const menuCrear = r => abrirMenu(r.left, r.top - 8, `<button class="op" data-m="hoja"><span class="iz">${ICO("lista")}<span>Una hoja nueva<small>Tuya, para separar reportes</small></span></span></button>
  <button class="op" data-m="proy"><span class="iz">${ICO("proyecto")}<span>Un proyecto<small>Junta varias hojas en una sola lista</small></span></span></button>`,
  m => m === "hoja" ? nuevaTabla() : dialogoProyecto(null, typeof TABLA === "number" ? [TABLA] : []), true);
function abrirMenu(x, y, html, acciones, arriba) {
  const m = $("menu"); m.innerHTML = html;
  m.onclick = ev => { const o = ev.target.closest("[data-m]"); if (!o || o.classList.contains("des")) return; m.hidden = true; m.onclick = null; acciones(o.dataset.m, o.dataset.v); };
  ponerMenu(x, y, arriba);
  (m.querySelector(".m-busca") || m.querySelector("button.op.on") || m.querySelector("button.op"))?.focus({preventScroll: false});
}
// --- opciones de la hoja abierta (botón con su nombre, arriba) ---
$("bHoja").onclick = () => {
  const r = $("bHoja").getBoundingClientRect(), x = proyectoActual(), t = typeof TABLA === "number" ? hojaDe(TABLA) : null;
  const o = (m, ic, txt, extra = "", v = "") => `<button class="op ${extra}" data-m="${m}" data-v="${v}"><span class="iz">${ICO(ic)}<span>${txt}</span></span></button>`;
  if (x) return abrirMenu(r.left, r.bottom + 4, (x.editable ? o("editar", "proyecto", "Elegir hojas o cambiar nombre…") : `<div class="sub-t">Proyecto de ${esc(x.dueno_nombre || "otra persona")}</div>`)
    + o("exp", "bajar", "Descargar en Excel") + (x.editable ? "<hr>" + o("del", "borrar", "Eliminar el proyecto", "rojo") : ""), async m => {
    if (m === "editar") dialogoProyecto(x);
    if (m === "exp") descargar("xlsx", null, x.id);
    if (m === "del" && await confirmarDialogo(`¿Eliminar el proyecto «${x.nombre}»? Sus hojas y reportes no se borran.`)) {
      try { await api(`/api/proyectos/${x.id}`, {method: "DELETE"}); TABLA = "todas"; await cargar(); toast("Proyecto eliminado. Las hojas siguen aquí."); } catch (err) { toast(err.message, true); }
    }
  });
  if (!t) return abrirMenu(r.left, r.bottom + 4, o("exp", "bajar", "Descargar todo en Excel") + o("nuevoP", "proyecto", "Juntar algunas hojas en un proyecto…"), m => m === "exp" ? descargar("xlsx", null, null, "todo") : dialogoProyecto(null));
  const admin = CFG.yo.rol === "admin", renombra = admin || t.propia && !t.compartida, vacia = !nReportes(t.id);
  const libres = PROYECTOS.filter(p => p.editable && !p.hojas.includes(t.id));
  abrirMenu(r.left, r.bottom + 4, (renombra ? o("ren", "ficha", "Cambiar nombre…") : "") + o("exp", "bajar", "Descargar en Excel") + "<hr>"
    + libres.map(p => o("agregar", "proyecto", `Agregar al proyecto «${esc(p.nombre)}»`, "", p.id)).join("") + o("nuevoP", "proyecto", "Juntar con otras hojas…")
    + ((t.propia || admin) && vacia ? "<hr>" + o("del", "borrar", "Eliminar esta hoja vacía", "rojo") : ""), async (m, v) => {
    try {
      if (m === "ren") { const n = await pedirTexto("Cambiar el nombre de la hoja", t.nombre); if (n && n !== t.nombre) { await api(`/api/tablas/${t.id}`, {method: "PATCH", body: {nombre: n}}); await cargar(); toast("Nombre cambiado."); } }
      if (m === "exp") descargar("xlsx", t.id);
      if (m === "nuevoP") dialogoProyecto(null, [t.id]);
      if (m === "agregar") { const p = PROYECTOS.find(y => y.id === +v); await api(`/api/proyectos/${p.id}`, {method: "PATCH", body: {hojas: [...p.hojas, t.id]}}); await cargar(); toast(`«${t.nombre}» ya es parte del proyecto «${p.nombre}».`); }
      if (m === "del") { await api(`/api/tablas/${t.id}`, {method: "DELETE"}); TABLA = "todas"; await cargar(); toast("Hoja eliminada."); }
    } catch (err) { toast(err.message, true); }
  });
};
function pedirTexto(tit, valor) {
  return new Promise(res => {
    const d = document.createElement("dialog");
    d.innerHTML = `<form method="dialog"><h2>${esc(tit)}</h2><input name="v" value="${esc(valor)}" aria-label="Nombre" maxlength="80" required><div class="acciones"><button value="no" formnovalidate>Cancelar</button><button class="prim" value="si">Guardar</button></div></form>`;
    document.body.append(d); d.showModal(); d.querySelector("input").select();
    d.addEventListener("close", () => { res(d.returnValue === "si" ? d.querySelector("input").value.trim() : ""); d.remove(); });
  });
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
    toast(`Proyecto «${x.nombre}»: ${plural(x.hojas.length, "hoja junta", "hojas juntas")} en una sola lista.`);
  } catch (err) { toast(err.message, true); }
});
// ================== buscar y reemplazar ==================
function abrirReemplazar() { $("fReemplazar").reset(); $("rCuenta").textContent = ""; $("dReemplazar").showModal(); $("rBuscar").value = busqueda; $("rBuscar").focus(); }
const patron = () => { const q = $("rBuscar").value; return q ? new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), $("rMay").checked ? "g" : "gi") : null; };
["rBuscar", "rCol", "rMay"].forEach(id => $(id).addEventListener("input", () => {
  const p = patron(); if (!p) return $("rCuenta").textContent = "";
  const n = VISTA.filter(f => p.test(String(f[$("rCol").value] || "")) && (p.lastIndex = 0, true)).length;
  $("rCuenta").textContent = n ? `Aparece en ${plural(n, "reporte", "reportes")}.` : "No aparece en los reportes que estás viendo.";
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
  await guardarLote(cambios, [], {aviso: "Reemplazado en {n} reportes."});
});

// ================== atajos (ayuda) ==================
const ATAJOS = [
  ["Moverse", [["Flechas", "Moverse una celda"], ["Tab / Shift+Tab", "Celda derecha / izquierda"], ["Enter / Shift+Enter", "Celda de abajo / arriba"],
    ["Ctrl+Flecha", "Ir al borde de la lista"], ["Inicio", "Primera columna"], ["Ctrl+Inicio / Ctrl+Fin", "Primera / última celda"],
    ["Re Pág / Av Pág", "Subir / bajar una pantalla"], ["Ctrl+Re Pág / Ctrl+Av Pág", "Hoja anterior / siguiente"]]],
  ["Seleccionar", [["Shift+Flechas", "Ampliar la selección"], ["Shift+clic o arrastrar", "Elegir un rango"], ["Clic en la letra o el número", "Toda la columna o la fila (modo Excel)"],
    ["Ctrl+Espacio", "Toda la columna"], ["Shift+Espacio", "Toda la fila"], ["Ctrl+A", "Toda la lista"]]],
  ["Escribir y editar", [["Escribir y Tab", "En tipo, área, persona…: completa la palabra y pasa a la siguiente"], ["Escribir", "Reemplaza el contenido de la celda"], ["F2 o doble clic", "Editar lo que ya tiene"], ["Enter", "Guardar y bajar"], ["Esc", "Cancelar"],
    ["Alt+↓", "Abrir la lista de opciones"], ["Supr", "Borrar el contenido"], ["Retroceso", "Borrar y escribir de nuevo"], ["Ctrl+Enter", "Poner lo escrito en todas las celdas elegidas"],
    ["Ctrl+D", "Llenar hacia abajo (copia la primera fila)"], ["Ctrl+;", "Fecha de hoy (en Fecha/hora)"], ["Ctrl+Shift+;", "Hora actual"]]],
  ["Copiar y deshacer", [["Ctrl+C", "Copiar (se pega igual en Excel)"], ["Ctrl+X", "Cortar"], ["Ctrl+V", "Pegar. Si pegas varias filas de Excel al final, se crean reportes nuevos"],
    ["Ctrl+Z", "Deshacer"], ["Ctrl+Y o Ctrl+Shift+Z", "Rehacer"]]],
  ["Reportes y hojas", [["Ctrl + +", "Escribir un reporte al final de la lista"], ["Ctrl + −", "Eliminar los reportes elegidos"], ["Shift+F11", "Crear una hoja"]]],
  ["Buscar y filtrar", [["Ctrl+F", "Buscar"], ["Ctrl+H", "Buscar y reemplazar"], ["Ctrl+Shift+L", "Mostrar u ocultar los filtros"], ["Clic en un título", "Ordenar o filtrar esa columna"],
    ["Doble clic en el borde de un título", "Ajustar el ancho de la columna"]]],
  ["Archivo", [["Ctrl+S", "No hace falta: todo se guarda solo"], ["Ctrl+O", "Traer un Excel o CSV"], ["Arrastrar un archivo", "Lo mismo que Ctrl+O"],
    ["Ctrl+P", "Imprimir la lista"], ["F1 o ?", "Ver esta ayuda"], ["Shift+F10", "Menú de la celda (como el clic derecho)"]]],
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
const TAREAS = [   // qué quiere hacer la persona → botón que se lo muestra en la pantalla
  ["Registrar algo que pasó", "Escribe el mensaje tal cual; la IA llena lo demás.", "#bNuevo"],
  ["Cambiar o corregir un dato", "Haz clic en el reporte y cámbialo en el detalle. Se guarda solo.", "#ficha"],
  ["Llenar rápido", "Elige una casilla, escribe las primeras letras y pulsa Tab: se completa y pasa a la siguiente.", "#tabla td.lista"],
  ["Agregar un lugar, un tipo o una persona", "Escríbelo donde va y elige «Agregar». También en Más → Tipos, áreas y personas.", "#bMas"],
  ["Avisar que ya se atendió", "En el detalle: «Empezar a atender» y después «Marcar como atendido».", "#ficha"],
  ["Pasarle un reporte a alguien", "Escribe su nombre en la columna «Responsable». También en Inicio → Asignación.", "#tabs"],
  ["Ver solo lo pendiente", "Los botones de colores muestran un estado a la vez.", "#chips"],
  ["Cambiar varios a la vez", "Marca las casillas de la izquierda y elige el cambio en el detalle.", "#marcaTodos"],
  ["Ver lo que me toca, otro día o un proyecto", "Se elige en las pestañas de abajo; las demás están en «Más hojas».", "#tabs"],
  ["Sacar un Excel o PDF", "Con la lista que estás viendo o con las fechas que elijas.", "#bDescargar"],
  ["Regresar un error", "Deshace el último cambio.", "#bDeshacer"]];
function abrirAtajos() {
  $("aBuscar").value = ""; pintarAtajos(); $("aTeclas").open = EXCEL;
  $("tareas").innerHTML = TAREAS.map(([q, c, d]) => `<div><b>${q}</b><p>${c}</p><button type="button" data-ver="${d}">Mostrar</button></div>`).join("");
  $("dAtajos").showModal(); $("dAtajos").scrollTop = 0; $("dAtajos").querySelector(".prim").focus({preventScroll: true});
}
$("tareas").addEventListener("click", e => {
  const b = e.target.closest("[data-ver]"); if (!b) return;
  $("dAtajos").close(); if (VISTA_ACT !== "reportes") irHoja("reportes");
  if (b.dataset.ver === "#ficha") verFicha(true);
  const el = document.querySelector(b.dataset.ver); if (!el) return;
  el.classList.add("pulso"); setTimeout(() => el.classList.remove("pulso"), 3400);
});
$("aBuscar").addEventListener("input", e => pintarAtajos(e.target.value));
$("aBuscar").addEventListener("keydown", e => { if (e.key === "Escape") { e.preventDefault(); $("dAtajos").close(); } });
$("dAtajos").addEventListener("close", () => R.focus());
$("bAyudaTop").onclick = abrirAtajos;

// ================== botones de arriba ==================
$("bCopiar").onclick = copiarBoton; $("bPegar").onclick = pegarBoton; $("bCortar").onclick = cortarBoton; $("bLlenar").onclick = llenarAbajo;
$("bDeshacer").onclick = undo; $("bRehacer").onclick = redo;
function cambiarTema() { const o = ["claro", "oscuro", "auto"], t = o[(o.indexOf(Tema.get()) + 1) % 3]; Tema.set(t); api("/api/yo", {method: "PATCH", body: {tema: t}}).catch(() => {}); toast("Colores: " + NOM_TEMA[t]); }
const NOM_TEMA = {claro: "claros", oscuro: "oscuros", auto: "según tu equipo"};
$("bMas").onclick = () => {
  const r = $("bMas").getBoundingClientRect();
  const o = (m, ic, txt, d = "", on = "") => `<button class="op ${on}" data-m="${m}"><span class="iz">${ICO(ic)}<span>${txt}${d ? `<small>${d}</small>` : ""}</span></span></button>`;
  abrirMenu(r.right - 320, r.bottom + 4, o("abrir", "abrir", "Traer un Excel…", "También puedes arrastrarlo a la pantalla") + o("reemplazar", "reemplazar", "Cambiar una palabra en todos…") + o("imprimir", "imprimir", "Imprimir la lista") + "<hr>"
    + (EXCEL ? "" : o("columnas", "lista", "Elegir columnas…")) + o("listas", "ficha", "Tipos, áreas y personas…", "Agregar o quitar opciones de las listas") + o("excel", "xls", EXCEL ? "Volver a la lista sencilla" : "Modo Excel", EXCEL ? "Solo los datos esenciales" : "Celdas con letras y números, y todas las columnas") + o("tema", "tema", "Cambiar colores", "Ahora: " + NOM_TEMA[Tema.get()])
    + `<div class="op letra"><span class="iz">${ICO("letra")}<span>Tamaño del texto</span></span><span class="ab"><button type="button" data-z="-1" aria-label="Más chico">A−</button><output>${leerLS("tamano", 100)}%</output><button type="button" data-z="1" aria-label="Más grande">A+</button></span></div><hr>`
    + o("ia", "ia", "Cómo clasifica la IA") + (CFG.yo.rol === "admin" ? o("pruebas", "mas", "Herramientas de prueba…") : ""),
    m => ({abrir: () => $("archivo").click(), reemplazar: abrirReemplazar, imprimir: imprimir, columnas: elegirColumnas, listas: abrirListas, excel: () => modoExcel(!EXCEL), tema: cambiarTema, ia: () => irHoja("modelo"), pruebas: () => $("dPruebas").showModal()})[m]());
  $("menu").querySelector(".letra").onclick = e => {
    const b = e.target.closest("[data-z]"); if (!b) return;
    const i = Math.max(0, Math.min(TAMANOS.length - 1, TAMANOS.indexOf(leerLS("tamano", 100)) + +b.dataset.z));
    cambiarTamano(TAMANOS[i]); $("menu").querySelector("output").textContent = TAMANOS[i] + "%";
  };
};
function modoExcel(si) {
  guardarLS("modoExcel", EXCEL = si); MARCADOS.clear(); ancla = null;
  if (VISTA_ACT !== "reportes") irHoja("reportes");
  refrescar(); ver(); verFicha(!si && FICHA && !angosta.matches);
  toast(si ? "Modo Excel: todas las columnas y las celdas con letras y números." : "Lista sencilla.", false, {texto: "Regresar", hacer: () => modoExcel(!si)});
}
function imprimir() { dibujarMas(VISTA.length); window.print(); }      // primero se dibuja completa
function elegirColumnas() {
  const pintar = () => $("colsL").innerHTML = ORDEN_SIMPLE.map(k => `<label><input type="checkbox" value="${k}" ${FIJAS.includes(k) ? "checked disabled" : (COLS_ELEGIDAS || RECOMENDADAS).includes(k) ? "checked" : ""}> ${esc(COL[k].s || COL[k].t)}</label>`).join("");
  pintar();
  $("colsL").onchange = () => { COLS_ELEGIDAS = [...$("colsL").querySelectorAll("input:checked")].map(x => x.value); guardarLS("columnas", COLS_ELEGIDAS); refrescar(); };
  $("colsBase").onclick = () => { COLS_ELEGIDAS = null; guardarLS("columnas", null); pintar(); refrescar(); };
  $("dColumnas").showModal();
}

// ---------- tipos, áreas y personas: qué opciones hay ----------
async function abrirListas() {
  const pintar = async () => {
    const propias = await api("/api/catalogo"), n = {};
    for (const f of FILAS) for (const k of ["tipo", "area", "persona"]) n[k + f[k]] = (n[k + f[k]] || 0) + 1;
    $("listasL").innerHTML = [["tipo", "Tipos de reporte"], ["area", "Áreas"], ["persona", "Personas"]].map(([k, t]) => `<section><h3>${t}</h3><ul>${COL[k].op().map(v => {
      const e = propias.find(x => x.campo === k && x.valor === v), u = n[k + v] || 0;
      const no = !e ? "" : !e.puede_quitar ? `La agregó ${e.creado_por}` : u ? `En uso: ${plural(u, "reporte", "reportes")}` : "";
      return `<li class="${e ? "propia" : ""}"><span>${esc(v)}</span><em title="Reportes">${u}</em>${e ? `<button type="button" data-quitar="${e.id}" ${no ? `disabled title="${esc(no)}"` : `title="Quitar «${esc(v)}»"`} aria-label="Quitar ${esc(v)}">${ICO("x")}</button>` : ""}</li>`;
    }).join("")}</ul><div class="lt-mas"><input data-nueva="${k}" maxlength="40" placeholder="Agregar…" aria-label="Agregar a ${t}"><button type="button" data-ok="${k}" aria-label="Agregar">${ICO("mas")}</button></div></section>`).join("");
  };
  const sumar = async k => {
    const i = $("listasL").querySelector(`[data-nueva="${k}"]`), v = i.value.trim(); if (!v) return i.focus();
    const n = await agregarOpcion(k, v); if (!n) return;
    await pintar(); refrescar(); $("listasL").querySelector(`[data-nueva="${k}"]`).focus();
  };
  $("listasL").onkeydown = e => { if (e.key === "Enter" && e.target.dataset.nueva) { e.preventDefault(); sumar(e.target.dataset.nueva); } };
  $("listasL").onclick = async e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.ok) return sumar(b.dataset.ok);
    try { Object.assign(CFG, (await api(`/api/catalogo/${b.dataset.quitar}`, {method: "DELETE"})).opciones); await pintar(); refrescar(); } catch (err) { toast(err.message, true); }
  };
  try { await pintar(); $("dListas").showModal(); } catch (e) { toast(e.message, true); }
}

// ================== qué reportes veo ==================
function nuevoFiltro() { TOCADO = null; TOPE = TANDA; sel.r = 0; ancla = null; VISTA = []; refrescar(); R.scrollTop = 0; }
function quitarFiltros() { filtros = {}; busqueda = ""; $("buscar").value = ""; nuevoFiltro(); }
$("bSinFiltro").onclick = quitarFiltros;
const CHIPS = {"Por revisar": "Por revisar", "Pendiente": "Pendientes", "En proceso": "En proceso", "Atendido": "Atendidos", "Cancelado": "Cancelados"};
const RAPIDOS = [["fTipo", "tipo", "Tipo", () => CFG.tipos], ["fArea", "area", "Área", () => CFG.areas], ["fResp", "asignado_id", "Responsable", responsables]];
function pintarFiltros() {
  const n = {}; let total = 0;
  for (const f of FILAS) if (pasa(f, "estado")) { n[f.estado] = (n[f.estado] || 0) + 1; total++; }
  const act = filtros.estado, chip = (v, txt, c, on, cls) => `<button class="chip ${cls}" data-e="${esc(v)}" aria-pressed="${on}">${cls ? "<i></i>" : ""}${txt} <em>${c}</em></button>`;
  $("chips").innerHTML = chip("", "Todos", total, !act, "") + CFG.estados.filter(e => e !== "Cancelado" || n[e] || act?.has(e)).map(e => chip(e, CHIPS[e], n[e] || 0, !!act?.has(e), CLASE_ESTADO[e])).join("");
  for (const [id, k, todos, ops] of RAPIDOS) {
    const s = filtros[k], v = s ? s.size === 1 ? [...s][0] : "*" : "";
    $(id).innerHTML = `<option value="">${todos}</option>${v === "*" ? `<option value="*">${s.size} elegidos</option>` : ""}${ops().map(o => `<option>${esc(o)}</option>`).join("")}`;
    $(id).value = v; $(id).classList.toggle("act", !!s);
  }
  $("bSinFiltro").hidden = !busqueda && !Object.keys(filtros).length;
}
$("chips").addEventListener("click", e => { const b = e.target.closest("[data-e]"); if (!b) return; const v = b.dataset.e; v && b.getAttribute("aria-pressed") !== "true" ? filtros.estado = new Set([v]) : delete filtros.estado; nuevoFiltro(); });
RAPIDOS.forEach(([id, k]) => $(id).onchange = e => { if (e.target.value === "*") return; e.target.value ? filtros[k] = new Set([e.target.value]) : delete filtros[k]; nuevoFiltro(); });

// ---------- descargar (el nombre del archivo lleva la fecha) ----------
function descargar(fmt, tablaId, proyectoId, periodo) {
  const q = new URLSearchParams();
  const per = periodo || $("expPeriodo").value;
  if (proyectoId) q.set("proyecto", proyectoId);
  else if (tablaId) q.set("tabla", tablaId);
  else if (per === "tabla" && esProyecto()) q.set("proyecto", TABLA.slice(1));
  else if (per === "tabla" && typeof TABLA === "number") q.set("tabla", TABLA);
  else q.set("periodo", per === "tabla" ? "todo" : per);
  if (!tablaId && !proyectoId && !periodo && per === "tabla" && ($("soloVisibles").checked || TABLA === "mios") && VISTA.length) q.set("ids", ($("soloVisibles").checked ? VISTA : FILAS.filter(enVista)).map(f => f.id).join(","));
  const a = document.createElement("a"); a.href = `/api/exportar/${fmt}?${q}`; a.download = ""; document.body.append(a); a.click(); a.remove();
  toast("Descargando…");
}
$("bDescargar").onclick = () => {
  const total = FILAS.filter(enVista).length;
  $("expPeriodo").value = "tabla"; $("expPeriodo").options[0].textContent = `Lo que estoy viendo: ${nombreVista()}`;
  $("soloVisibles").checked = VISTA.length < total; $("soloTxt").textContent = `Solo ${VISTA.length === 1 ? "el que coincide" : `los ${VISTA.length} que coinciden`} con el filtro (de ${total})`;
  $("soloFila").hidden = !VISTA.length || VISTA.length === total; $("dDescargar").showModal();
};
$("expPeriodo").onchange = () => $("soloFila").hidden = $("expPeriodo").value !== "tabla" || !VISTA.length || VISTA.length === FILAS.filter(enVista).length;
document.querySelectorAll("[data-exp]").forEach(b => b.onclick = () => { descargar(b.dataset.exp); $("dDescargar").close(); });

// ---------- abrir / arrastrar un archivo ----------
$("archivo").onchange = e => { Importar.abrir(e.target.files[0]); e.target.value = ""; };
Importar.iniciar({
  tablaActual: () => hojaParaNuevos() ? {id: TABLA, nombre: nombreTabla(TABLA)} : null,
  alTerminar: async res => { await cargar(); irTabla(res.tabla_id); },
});

// ---------- entrada automática ----------
let simOn = false;
function pintarSim(s) {
  simOn = s.activo;
  $("vivo").hidden = !simOn;
  $("vivo").querySelector("span").textContent = `Llegan mensajes de prueba cada ${s.intervalo} s`;
  $("bSim").textContent = simOn ? "Apagar" : "Encender";
  $("simInt").value = String(s.intervalo);
}
$("vivo").onclick = () => $("dPruebas").showModal();
$("bSim").onclick = async () => { try { pintarSim(await api("/api/simulador", {method: "POST", body: {activo: !simOn, intervalo: +$("simInt").value}})); } catch (e) { toast(e.message, true); } };
$("simInt").onchange = async () => { if (simOn) pintarSim(await api("/api/simulador", {method: "POST", body: {activo: true, intervalo: +$("simInt").value}})); };
$("bUno").onclick = async () => { try { const r = await api("/api/simulador/uno", {method: "POST"}); $("dPruebas").close(); await cargar(); irA(r.id); } catch (e) { toast(e.message, true); } };

// ---------- red neuronal ----------
let entrenando = false;
function entrenandoUI(v) {
  if (entrenando && !v) { toast("La IA terminó de entrenarse."); if (!$("hoja-modelo").hidden) dibujarHoja("modelo"); }
  if (entrenando !== v) listoUI(v ? "Entrenando la IA…" : "");
  entrenando = v;
  $("bEntrenar").disabled = v;
}
$("bEntrenar").onclick = async () => { try { await api("/api/modelo/reentrenar", {method: "POST"}); entrenandoUI(true); toast("Entrenando la IA. Tarda menos de un minuto."); } catch (e) { toast(e.message, true); } };
const TAMANOS = [85, 100, 115, 130, 150];
function ponerTamano(z) {
  const i = Math.max(0, TAMANOS.indexOf(z)); document.documentElement.style.setProperty("--z", TAMANOS[i] / 100);
}
function cambiarTamano(z) { guardarLS("tamano", z); ponerTamano(z); }

// ---------- nuevo reporte (con ayuda de la IA) ----------
let ELEGIDOS = {}, tn;                             // lo que la persona eligió: manda sobre la IA
const CAMPOS_N = [["tipo", "Tipo"], ["area", "Área"], ["persona", "Quién reportó"], ["prioridad", "Prioridad"]];
const marcaN = (k, cls, txt) => { const l = $("nPrev").querySelector(`[data-campo="${k}"]`); l.className = cls; l.querySelector("small").textContent = txt; };
$("bNuevo").onclick = () => {
  $("fNuevo").reset(); ELEGIDOS = {};
  $("nPrev").innerHTML = CAMPOS_N.map(([k, t]) => `<label data-campo="${k}"><span>${t} <small></small></span><input class="au-in" data-au="${k}" placeholder="Lo llena la IA"></label>`).join("");
  $("nPrev").querySelectorAll(".au-in").forEach(i => Autollenar.poner(i, {...campoAuto(i.dataset.au), valor: "", fin: v => {
    if (v != null) { ELEGIDOS[i.dataset.au] = v; marcaN(i.dataset.au, "tuyo", "elegido por ti"); }
  }}));
  $("dNuevo").showModal(); $("nTexto").focus();
};
$("nTexto").addEventListener("input", () => {     // mientras se escribe, la IA llena lo que la persona no haya elegido
  clearTimeout(tn); tn = setTimeout(async () => {
    const t = $("nTexto").value.trim(), c = t.length < 4 ? {} : await api("/api/clasificar", {method: "POST", body: {texto: t}}).catch(() => null);
    if (!c || t !== $("nTexto").value.trim()) return;
    for (const [k] of CAMPOS_N) if (!ELEGIDOS[k]) {
      Autollenar.valor($("nPrev").querySelector(`[data-au="${k}"]`), c[k] || "");
      const duda = c.detalle?.[k].confianza < CFG.umbral || c[k] === "Sin especificar";
      marcaN(k, c[k] ? (duda ? "duda" : "ia") : "", c[k] ? (duda ? "revísalo" : "según la IA") : "");
    }
  }, 350);
});
$("fNuevo").addEventListener("submit", async e => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  try {
    const r = await api("/api/ingresar", {method: "POST", body: {texto: $("nTexto").value, canal: $("nCanal").value, remitente: $("nRem").value, elegidos: ELEGIDOS, tabla_id: hojaParaNuevos()}});
    $("dNuevo").close(); await cargar(); irA(r.id);
    toast(`Reporte ${r.id} guardado como «${r.tipo}».`);
  } catch (err) { toast(err.message, true); }
});
function irA(id) {
  irHoja("reportes");
  const f = FILAS.find(x => x.id === id);
  if (f && !enVista(f)) irTabla(f.tabla_id);
  let i = VISTA.findIndex(x => x.id === id);
  if (i < 0) { quitarFiltros(); i = VISTA.findIndex(x => x.id === id); }
  if (i >= 0) { ancla = null; sel = {r: i, c: iCol("mensaje")}; pintarSel(); ver(); R.focus(); if (angosta.matches) verFicha(true); }
}

// ================== vistas: buckets, resumen, modelo ==================
function irHoja(h, foco = true) {
  VISTA_ACT = h;
  document.querySelectorAll("#vistas button").forEach(b => { b.classList.toggle("activo", b.dataset.hoja === h); b.setAttribute("aria-pressed", b.dataset.hoja === h); });
  document.querySelectorAll(".hoja").forEach(x => x.hidden = x.id !== "hoja-" + h);
  $("filtros").hidden = h !== "reportes"; $("barraExcel").hidden = !EXCEL || h !== "reportes";
  verFicha(FICHA && !EXCEL && !angosta.matches);
  if (h !== "reportes") dibujarHoja(h); else if (foco) R.focus();
}
document.querySelectorAll("#vistas button").forEach(b => b.onclick = () => irHoja(b.dataset.hoja));
const PRI = {Alta: 0, Media: 1, Baja: 2};
function dibujarHoja(h) {
  const base = FILAS.filter(enVista);
  const alcance = TABLA === "todas" ? "todas las hojas" : TABLA === "mios" ? "lo que te toca" : esProyecto() ? `el proyecto «${proyectoActual()?.nombre}»` : `la hoja «${nombreTabla(TABLA)}»`;
  if (h === "buckets") {
    const abiertos = base.filter(f => !["Atendido", "Cancelado"].includes(f.estado));
    $("hoja-buckets").innerHTML = `<div class="pag"><h2>Bandejas de trabajo</h2>
      <p class="sub">Lo que falta atender ${esc(("de " + alcance).replace("de el ", "del "))}, separado por quién lo resuelve. Haz clic en una tarjeta para abrirla.</p>
      <div class="kan">${CFG.buckets.map(b => {
        const fs = abiertos.filter(f => f.bucket === b.id).sort((x, y) => PRI[x.prioridad] - PRI[y.prioridad] || y.id - x.id);
        return `<section class="col" style="--c:${COLOR_BK[b.id]}"><header><span>${fs.length}</span><b>${esc(b.nombre)}</b><p>${esc(b.descripcion)}</p></header>
          <div class="tarj">${fs.map(f => `<button class="tj" data-id="${f.id}"><small>#${f.id} · ${esc(f.canal)} · ${esc(f.area)} · <span class="${f.prioridad === "Alta" ? "alta" : ""}">${esc(f.prioridad)}</span></small>
            <span class="m">${esc(f.mensaje)}</span><small>${esc(f.tipo)} · ${esc(f.estado)} · ${esc(nombreDe(f.asignado_id))}</small></button>`).join("") || '<small style="padding:8px;color:var(--mut)">Sin pendientes</small>'}</div></section>`;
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
    $("hoja-resumen").innerHTML = `<div class="pag"><h2>Resumen</h2><p class="sub">Cuántos reportes hay en ${esc(alcance)}. El color es más fuerte donde hay más.</p>
      <div class="kpis"><div><b>${n}</b><span>reportes</span></div>
      <div><b>${base.filter(f => !["Atendido", "Cancelado"].includes(f.estado)).length}</b><span>abiertos</span></div>
      <div><b>${cuenta("estado", "Por revisar")}</b><span>por revisar</span></div>
      <div><b>${base.filter(f => f.prioridad === "Alta" && !["Atendido", "Cancelado"].includes(f.estado)).length}</b><span>urgentes abiertos</span></div>
      <div><b>${n ? Math.round(base.reduce((a, f) => a + (f.confianza || 0), 0) / n * 100) : 0}%</b><span>seguridad promedio de la IA</span></div></div>
      <div class="dosc"><div><h3>¿De qué son y cómo van?</h3>${pivote("tipo", CFG.tipos, "estado", CFG.estados, "Tipo")}</div>
      <div><h3>¿Dónde pasan y a quién le tocan?</h3>${pivote("area", CFG.areas, "bucket", CFG.buckets.map(b => b.id), "Área")}</div>
      <div><h3>¿Quién reporta y qué tan urgente es?</h3>${pivote("persona", CFG.personas, "prioridad", CFG.prioridades, "Persona")}</div>
      <div><h3>¿Por dónde llegan?</h3>${pivote("canal", CFG.canales.filter(c => cuenta("canal", c)), "estado", CFG.estados, "Canal")}</div></div></div>`;
  }
  if (h === "modelo") dibujarModelo();
}
async function dibujarModelo() {
  const m = await api("/api/modelo"), x = m.metricas || {}, ps = x.prueba_sintetica || {}, pe = x.prueba_externa || {};
  const NOM = {tipo: "Tipo", area: "Área", persona: "Persona", prioridad: "Prioridad"};
  const barras = o => Object.entries(NOM).filter(([k]) => k in o).map(([k, t]) =>
    `<div class="met"><span>${t}</span><div class="t"><i style="width:${o[k] * 100}%"></i></div><em>${Math.round(o[k] * 100)}%</em></div>`).join("");
  $("hoja-modelo").innerHTML = `<div class="pag"><h2>Cómo clasifica la IA</h2>
    <p class="sub">La IA quita saludos, nombres y lugares, entiende de qué trata el mensaje y decide el tipo y la urgencia. El lugar y la persona los busca escritos. Se entrenó el ${esc(x.entrenado || "—")} con ${x.ejemplos_sinteticos || 0} mensajes sintéticos y ${x.correcciones_humanas || 0} correcciones del equipo, en ${x.segundos || "?"} s.</p>
    <details class="caja"><summary><b>Detalles técnicos</b></summary><div class="arq" style="margin-top:10px">
      <span>Mensaje</span><svg><use href="#i-flecha"/></svg><span>Esencia: sin saludos, nombres ni lugares</span><svg><use href="#i-flecha"/></svg>
      <span>Trozos de palabra, palabras y 40 conceptos (persona, romper, limpiar…)</span><svg><use href="#i-flecha"/></svg><span>Red neuronal de 64 neuronas + regresión logística, promediadas</span>
      <svg><use href="#i-flecha"/></svg><span>Reglas de emergencia y búsqueda del lugar</span><svg><use href="#i-flecha"/></svg>
      <span>Confianza &lt; ${Math.round(CFG.umbral * 100)}% → revisión manual</span></div></details>
    <div class="dosc">
      <div class="caja"><h3>Aciertos con frases que se le escondieron</h3>${barras(ps)}<p class="sub">El tipo y la prioridad se miden con frases enteras que no vio al aprender: es lo más parecido a un mensaje nuevo.</p></div>
      <div class="caja"><h3>Aciertos con ${pe.n || 0} mensajes escritos a mano</h3>${barras(pe)}
        ${(pe.fallos || []).length ? `<ul class="fallos">${pe.fallos.map(f => `<li><b>${esc(NOM[f.campo])}</b>: dijo «${esc(f.predicho)}», era «${esc(f.esperado)}» — <small>${esc(f.mensaje)}</small></li>`).join("")}</ul>` : ""}</div>
    </div>
    <div class="caja"><h3>Lo que aprende del equipo</h3>
      <p>${m.correcciones.total} correcciones guardadas, ${m.correcciones.nuevas} todavía no usadas. Cada corrección que hacen queda como ejemplo para el siguiente entrenamiento.</p>
      <button class="btn" id="mEntrenar" ${m.entrenando ? "disabled" : ""}>${m.entrenando ? "Entrenando…" : "Entrenar ahora"}</button></div>
    <div class="caja"><h3>Haz la prueba</h3><div class="probar"><input id="mTxt" placeholder="Escribe un mensaje, p. ej.: ana dice q no hay agua en la entrada" aria-label="Mensaje de prueba"><button id="mBtn">Clasificar</button></div><div id="mRes"></div></div>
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
  $("nCanal").innerHTML = CFG.canales.map(c => `<option${c === "WhatsApp" ? " selected" : ""}>${esc(c)}</option>`).join("");
  ponerTamano(leerLS("tamano", 100));
  [TABLAS, PROYECTOS] = await Promise.all([api("/api/tablas"), api("/api/proyectos")]);
  const q = new URLSearchParams(location.search), pedida = +q.get("tabla"), pedidoP = +q.get("proyecto");
  const guardada = leerLS("tabla", null);
  TABLA = PROYECTOS.some(x => x.id === pedidoP) ? "p" + pedidoP : TABLAS.some(t => t.id === pedida) ? pedida
    : TABLAS.some(t => t.id === guardada) || q.get("tabla") === "mios" || PROYECTOS.some(x => "p" + x.id === guardada) ? (q.get("tabla") === "mios" ? "mios" : guardada) : guardada === "mios" ? "mios" : "todas";
  armarColumnas(); sel.c = iCol("mensaje");
  $("app").classList.toggle("con-ficha", FICHA && !EXCEL && !angosta.matches); $("bFicha").setAttribute("aria-pressed", FICHA && !EXCEL);
  await cargar();
  R.focus();
  Chat.iniciar({avisar: (nombre, abrir) => toast(`${nombre} te mandó un mensaje.`, false, {texto: "Leer", hacer: abrir})});
  sondeo();
})().catch(e => toast("No se pudo conectar con el servidor: " + e.message, true));
}

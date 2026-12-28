"use strict";
/* Servidor simulado para la página de demostración: imita la API de app/main.py dentro del navegador.
   Los datos son inventados y viven solo en este navegador (localStorage). La clasificación usa reglas
   sencillas; la red neuronal, las cuentas y los respaldos están en el sistema completo. */
(function () {
  const C = window.DEMO_CONFIG, CLAVE = "rep.demo.v1", SE = "Sin especificar";
  const p2 = n => String(n).padStart(2, "0");
  const txt = d => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
  const ahora = () => txt(new Date()), hoy = () => ahora().slice(0, 10);
  const leer = s => { const [d, t] = s.split(" "), a = d.split("-").map(Number), b = (t || "0:0:0").split(":").map(Number); return new Date(a[0], a[1] - 1, a[2], b[0], b[1], b[2] || 0); };
  const norm = s => String(s ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
  const DIAS = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"], MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  const nombreDia = f => { const d = leer(f); return `${DIAS[d.getDay()]} ${d.getDate()} ${MES[d.getMonth()]} ${d.getFullYear()}`; };
  const CERR = ["Atendido", "Cancelado"], CAMPOS = {tipo: C.tipos, area: C.areas, persona: C.personas, prioridad: C.prioridades};
  const falla = (m, s = 400) => { const e = new Error(m); e.estado = s; throw e; };
  let S;

  // ---------- clasificación por reglas ----------
  const REGLAS = {
    tipo: [[/sospech|pele|autoriza|robar|desmay|emergencia/, "Seguridad"], [/garrafon|no hay agua|agua para tomar/, "Falta garrafón"], [/trasla|llevar|mover/, "Traslado"],
      [/evento|ceremonia|montaje|reunion|templete/, "Evento"], [/basura|derram|limpi|sucio|barrer|vidrio/, "Limpieza"], [/perdi|encontr|olvid/, "Objeto perdido"], [/rompi|fuga|lampara|no prende|no cierra|descompu|no funciona|tirando agua|rota/, "Mantenimiento"]],
    area: [[/plaza norte|la norte/, "Plaza Norte"], [/plaza sur|la sur/, "Plaza Sur"], [/acceso 1|a1\b/, "Acceso 1"], [/edificio a|el a\b/, "Edificio A"]],
    persona: C.personas.filter(x => x !== SE).map(x => [new RegExp("\\b" + norm(x) + "\\b"), x]),
    prioridad: [[/urge|urgente|\bya\b|ahorita|de inmediato|fuga|tirando agua|sospech|pele|desmay/, "Alta"], [/manana|viernes|lunes|proxima semana|cuando puedan|no es urgente/, "Baja"]],
  };
  // tipos, áreas y personas que agrega quien prueba la demostración
  const LISTA = {tipo: C.tipos, area: C.areas, persona: C.personas}, opcion = (k, v) => CAMPOS[k].find(x => norm(x) === norm(v));
  const sumar = e => LISTA[e.campo].splice(-1, 0, e.valor), opciones = () => ({tipos: C.tipos, areas: C.areas, personas: C.personas});
  function agregarOpcion({campo, valor, bandeja}) {
    if (!LISTA[campo]) falla("A esa lista no se le pueden agregar opciones.");
    valor = String(valor || "").trim().replace(/\s+/g, " "); let v = opcion(campo, valor);
    if (!v) {
      if (!/^[\p{L}\p{N}]/u.test(valor) || valor.length > 40) falla("Escribe un nombre de hasta 40 letras, que empiece con letra o número.");
      const e = {id: S.idE = (S.idE || 0) + 1, campo, valor: v = valor, bandeja: campo === "tipo" ? bandeja || "" : "", creado_por: S.yo.nombre, creador_id: 1, creado: ahora()}; S.extra.push(e); sumar(e);
    }
    return {valor: v, opciones: opciones()};
  }
  function quitarOpcion(id) {
    const e = S.extra.find(x => x.id === +id) || falla("Esa opción ya no existe."), n = S.filas.filter(f => f[e.campo] === e.valor).length;
    if (n) falla(`«${e.valor}» está en ${n} ${n === 1 ? "reporte" : "reportes"}. Cámbialos primero y después la quitas.`);
    S.extra = S.extra.filter(x => x !== e); LISTA[e.campo].splice(LISTA[e.campo].indexOf(e.valor), 1); return {opciones: opciones()};
  }
  function clasificar(texto) {
    const t = norm(texto).replace("ya no hay", "no hay"), out = {}, detalle = {};
    for (const k in CAMPOS) {
      const e = S.extra?.filter(x => x.campo === k && ` ${t} `.includes(` ${norm(x.valor)} `)).sort((a, b) => b.valor.length - a.valor.length)[0];
      const r = e ? [0, e.valor] : REGLAS[k].find(([re]) => re.test(t)), base = {tipo: "Otro", area: SE, persona: SE, prioridad: "Media"}[k];
      const v = r ? r[1] : base, conf = r ? .93 : k === "tipo" ? .45 : .88, otros = CAMPOS[k].filter(x => x !== v).slice(0, 2);
      out[k] = v; detalle[k] = {valor: v, confianza: conf, alternativas: [[v, conf], [otros[0], (1 - conf) * .7], [otros[1], (1 - conf) * .3]]};
    }
    out.confianza = Math.min(...Object.values(detalle).map(d => d.confianza));
    out.revisar = dudas(out, detalle, {}); out.detalle = detalle;
    return out;
  }
  const dudas = (v, det, eleg) => Object.keys(CAMPOS).some(k => !eleg[k] && (det[k].confianza < C.umbral || (k === "tipo" && v[k] === "Otro") || ((k === "area" || k === "persona") && v[k] === SE)));
  function bucket(tipo, pri, rev) {
    if (tipo === "Seguridad" || pri === "Alta") return "urgente";
    return rev || tipo === "Otro" ? "revision" : {"Falta garrafón": "logistica", "Traslado": "logistica", "Evento": "eventos", "Mantenimiento": "instalaciones", "Limpieza": "instalaciones", "Objeto perdido": "perdidos"}[tipo] || S.extra.find(e => e.campo === "tipo" && e.valor === tipo)?.bandeja || "revision";
  }
  function camino(a, b) {
    const cola = [[a, []]], visto = new Set([a]);
    while (cola.length) { const [u, p] = cola.shift(); if (u === b) return p; for (const [v, ev] of Object.entries(C.transiciones[u])) if (!visto.has(v)) { visto.add(v); cola.push([v, [...p, [ev, v]]]); } }
    return falla(`No hay forma de pasar de «${a}» a «${b}».`, 409);
  }

  // ---------- datos ----------
  const guardar = tocado => { S.rev++; if (tocado) S.tocado = true; try { localStorage.setItem(CLAVE, JSON.stringify(S)); } catch {} };
  const hist = (r, origen, destino, evento, usuario, fecha) => S.hist.push({reporte_id: r.id, fecha: fecha || ahora(), origen, destino, evento, usuario});
  const entrada = f => { const h = S.hojas.find(x => x.dueno_id == null && x.fecha === f.slice(0, 10)); return h ? h.id : nuevaHoja(nombreDia(f), f, null, "auto").id; };
  function nuevaHoja(nombre, fecha, dueno, origen = "manual") {
    let n = nombre, i = 2; while (S.hojas.some(h => h.nombre === n)) n = `${nombre} (${i++})`;
    const h = {id: ++S.idH, nombre: n, fecha: fecha.slice(0, 10), creada: ahora(), creada_por: "", origen, dueno_id: dueno}; S.hojas.push(h); return h;
  }
  function leerFecha(v) {
    const s = String(v || "").trim().replace("T", " ");
    let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})(?: (\d{1,2}):(\d{2}))?/), d = m && [m[1], m[2], m[3]];
    if (!m) { m = s.match(/^(\d{1,2})[\/-](\d{1,2})[\/-](\d{4})(?: (\d{1,2}):(\d{2}))?/); d = m && [m[3], m[2], m[1]]; }
    const f = m && new Date(+d[0], d[1] - 1, +d[2], +(m[4] || 0), +(m[5] || 0));
    if (!f || f.getDate() !== +d[2]) falla(`«${v}» no parece una fecha. Escríbela como 21/12/2026 14:30.`);
    return txt(f);
  }
  function ingresar(texto, canal, remitente, usuario, elegidos = {}, hoja, fecha) {
    texto = String(texto || "").trim(); if (!texto) falla("Escribe qué pasó.");
    const c = clasificar(texto), v = {}, el = {};
    for (const k in CAMPOS) { const o = elegidos[k] && opcion(k, elegidos[k]); if (o) el[k] = o; v[k] = el[k] || c[k]; }
    const revisar = dudas(v, c.detalle, el), f = fecha || ahora();
    const r = {id: ++S.idR, fecha: f, canal: C.canales.includes(canal) ? canal : "Formulario", remitente: remitente || "", mensaje: texto, ...v, bucket: bucket(v.tipo, v.prioridad, revisar),
      confianza: c.confianza, revisar, estado: revisar ? "Por revisar" : "Pendiente", actualizado: f, tabla_id: hoja || entrada(f)};
    S.filas.push(r); hist(r, "", r.estado, "ingreso", usuario, f); return r;
  }
  const rep = id => S.filas.find(r => r.id === +id) || falla("Ese reporte ya no existe.", 404);
  function editar(id, campo, valor, cuando) {
    const r = rep(id), quien = S.yo.nombre; valor = String(valor ?? "").trim();
    const mover = (ev, dst) => { hist(r, r.estado, dst, ev, quien, cuando); r.estado = dst; };
    if (campo === "estado") {
      if (!C.estados.includes(valor)) falla("Estado no válido.");
      const p = camino(r.estado, valor); if (p.length && r.estado === "Por revisar") { r.revisar = false; r.bucket = bucket(r.tipo, r.prioridad, false); } p.forEach(x => mover(...x));
    } else if (CAMPOS[campo]) {
      valor = opcion(campo, valor) || falla(`«${valor}» no está en la lista: ${CAMPOS[campo].join(", ")}`);
      r[campo] = valor; r.revisar = false; r.bucket = bucket(r.tipo, r.prioridad, false); S.corr++; if (r.estado === "Por revisar") mover("corregir", "Pendiente");
    } else if (campo === "fecha") r.fecha = leerFecha(valor);
    else if (campo === "canal") r.canal = C.canales.includes(valor) ? valor : falla("Canal no válido.");
    else if (campo === "remitente") r.remitente = valor;
    else if (campo === "mensaje") r.mensaje = valor || falla("El mensaje no puede quedar vacío.");
    else if (campo === "bucket") r.bucket = (C.buckets.find(b => b.id === valor || norm(b.nombre) === norm(valor)) || falla("Bandeja no válida.")).id;
    else if (campo === "tabla_id") r.tabla_id = (S.hojas.find(h => h.id === +valor) || falla("Esa hoja no existe.")).id;
    else if (campo === "revisar") { if (norm(valor) === "si") { r.revisar = true; r.bucket = bucket(r.tipo, r.prioridad, true); } else confirmar(r); }
    else falla("Esa columna no se puede editar.");
    r.actualizado = ahora(); return r;
  }
  function confirmar(r) { r.revisar = false; r.bucket = bucket(r.tipo, r.prioridad, false); S.corr++; if (r.estado === "Por revisar") { hist(r, r.estado, "Pendiente", "confirmar", S.yo.nombre); r.estado = "Pendiente"; } return r; }
  function agregar(n, hoja) {
    const eleg = {}; for (const k in CAMPOS) if (n[k]) eleg[k] = n[k];
    let f; try { f = n.fecha && leerFecha(n.fecha); } catch {}
    const r = ingresar(n.mensaje, n.canal, n.remitente, S.yo.nombre, eleg, hoja, f);
    if (C.estados.includes(n.estado) && n.estado !== r.estado) { hist(r, r.estado, n.estado, "importar", S.yo.nombre); r.estado = n.estado; if (n.estado !== "Por revisar") { r.revisar = false; r.bucket = bucket(r.tipo, r.prioridad, false); } }
    return r;
  }

  // ---------- datos de ejemplo ----------
  const EJ = [["WhatsApp", "+52 55 5555 0131", "Soy Andrea, en la plaza norte ya no hay agua, falta un garrafón"], ["Correo", "bruno@ejemplo.mx", "Asunto: Apoyo\nHola, soy Bruno. Necesitamos mover 40 sillas del edificio A a la plaza sur"],
    ["Radio", "Recepción", "Carla reporta que se derramó café en el edificio A"], ["WhatsApp", "+52 55 5555 0177", "Diego: hay una fuga de agua en acceso 1, urge"], ["Correo", "andrea@ejemplo.mx", "Mañana hay evento en la plaza sur, ocupamos templete y sonido. Andrea"],
    ["En persona", "Recepción", "Alguien encontró una mochila en la plaza norte, la tiene Carla"], ["WhatsApp", "+52 55 5555 0142", "ya no hay agua"], ["Radio", "Recepción", "Bruno dice que hay una persona sospechosa en acceso 1"],
    ["WhatsApp", "+52 55 5555 0131", "Andrea: se fundió la lámpara del edificio A, no prende"], ["Correo", "diego@ejemplo.mx", "Soy Diego, hay mucha basura en la plaza sur después del evento"], ["WhatsApp", "+52 55 5555 0190", "a qué hora cierran?"],
    ["Radio", "Recepción", "Carla pide llevar 2 garrafones al edificio A"], ["WhatsApp", "+52 55 5555 0177", "Diego dice que la puerta de acceso 1 no cierra"], ["En persona", "Recepción", "Bruno perdió unas llaves en la plaza norte"]];
  function sembrar() {
    S = {extra: [], rev: 1, idR: 0, idH: 0, idP: 0, idU: 3, corr: 4, tocado: false, dia: hoy(), filas: [], hist: [], hojas: [], proy: [], sim: {activo: false, intervalo: 6},
      yo: {id: 1, nombre: "Visitante Demo", usuario: "visitante", correo: "", rol: "admin", origen: "local", activo: true, tema: null, creado: ahora(), ultimo_acceso: ahora()}};
    S.usuarios = [S.yo, {...S.yo, id: 2, nombre: "Carla Ríos", usuario: "carla", rol: "equipo"}, {...S.yo, id: 3, nombre: "Bruno Vega", usuario: "bruno", rol: "equipo", ultimo_acceso: null}];
    const t0 = Date.now(), ini = leer(hoy()).getTime();
    const cuando = i => { const d = t0 - (i + 1) * 17 * 60000; return txt(new Date(Math.max(d, ini + (EJ.length - i) * 1000))); };
    EJ.slice(0, 9).forEach(([c, r, m], i) => ingresar(m, c, r, "IA", {}, null, txt(new Date(ini - 86400000 + (8 + i) * 3600000))));
    for (let i = EJ.length - 1; i >= 0; i--) ingresar(EJ[i][2], EJ[i][0], EJ[i][1], "IA", {}, null, cuando(i));
    S.filas.forEach((r, i) => { const base = leer(r.fecha).getTime(), ayer = r.fecha.slice(0, 10) !== hoy(), mas = m => txt(new Date(Math.min(t0, base + m * 60000)));
      if (r.estado === "Pendiente" && (ayer || i % 4 === 1)) { editar(r.id, "estado", "En proceso", mas(6)); editar(r.id, "estado", "Atendido", mas(14 + i)); } else if (r.estado === "Pendiente" && i % 4 === 2) editar(r.id, "estado", "En proceso", mas(5)); });
    const mia = nuevaHoja("Hoja de Visitante", ahora(), 1, "personal"), ca = nuevaHoja("Hoja de Carla", ahora(), 2, "personal"), ev = nuevaHoja("Evento fin de año", ahora(), 1);
    ingresar("Andrea: montaje del evento en la plaza norte, 80 sillas", "Formulario", "", S.yo.nombre, {}, ev.id); ingresar("Bruno pide trasladar el templete de la plaza sur a la plaza norte", "Radio", "Recepción", S.yo.nombre, {}, ev.id);
    ingresar("Carla: falta garrafón para el evento en la plaza norte", "WhatsApp", "", "Carla Ríos", {}, ca.id); ingresar("Diego dice que se rompió una silla en el edificio A", "Radio", "Recepción", S.yo.nombre, {}, mia.id);
    S.proy.push({id: ++S.idP, nombre: "Cierre de año", dueno_id: 1, creado: ahora(), hojas: [ev.id, ca.id]});
    S.eventos = [{fecha: ahora().slice(0, 16), tipo: "respaldo", texto: "Respaldo de la base de datos guardado."}, {fecha: ahora().slice(0, 16), tipo: "aprendizaje", texto: "La red aprendió de 15 correcciones nuevas del equipo."}];
    guardar(false);
  }
  // las dos semanas del entorno de prueba (simulacion/exportar_demo.py), recorridas para que terminen ayer
  async function cargarPrueba() {
    const d = await (await real("prueba.json")).json(), dias = Math.round((leer(hoy()) - leer(d.ultimo_dia)) / 86400000) - 1;
    const mover = f => { const x = leer(f); x.setDate(x.getDate() + dias); return txt(x); }, de = f => leer(f.length > 10 ? f : f + " 00:00:00");
    sembrar();
    const max = xs => Math.max(...xs.map(x => x.id));
    S.filas = d.filas.map(r => ({...r, fecha: mover(r.fecha), actualizado: mover(r.actualizado)}));
    S.hist = d.hist.map(([reporte_id, fecha, origen, destino, evento, usuario]) => ({reporte_id, fecha: mover(fecha), origen, destino, evento, usuario}));
    S.hojas = d.hojas.map(h => { const f = mover(txt(de(h.fecha))), dia = nombreDia(f);
      return {...h, fecha: f.slice(0, 10), creada: mover(h.creada), nombre: h.origen === "auto" ? dia : h.nombre.replace(/^\S+ \d+ \S+ \d{4}(?= \()/, dia)}; });
    S.usuarios = [S.yo, ...d.usuarios.slice(1).map(([id, nombre]) => ({...S.yo, id, nombre, usuario: "cuenta" + id, rol: "equipo"}))];
    S.extra = d.extra.map(([campo, valor], i) => ({id: i + 1, campo, valor, bandeja: "", creado_por: "Coordinación", creador_id: 1, creado: ahora()}));
    Object.assign(S, {idR: max(S.filas), idH: max(S.hojas), idU: max(S.usuarios), idE: S.extra.length, proy: [], prueba: true});
    const mia = nuevaHoja("Hoja de Visitante", ahora(), 1, "personal"); S.hojas = [mia, ...S.hojas.filter(h => h !== mia)];
    guardar(true); location.reload();
  }
  try { S = JSON.parse(localStorage.getItem(CLAVE)); } catch {}
  if (!S || (!S.tocado && S.dia !== hoy())) sembrar();
  S.sim.activo = false; S.extra ||= []; S.extra.forEach(sumar);

  // ---------- vistas ----------
  function enriquecer(r) {
    const h = S.hist.filter(x => x.reporte_id === r.id), t0 = leer(r.fecha), mins = s => (leer(s) - t0) / 60000, obj = C.objetivos[r.prioridad];
    const ini = h.find(x => x.destino === "En proceso")?.fecha || "", fin = r.estado === "Atendido" ? [...h].reverse().find(x => x.destino === "Atendido")?.fecha || "" : "";
    const abierto = !CERR.includes(r.estado), espera = abierto ? (Date.now() - t0) / 60000 : null, res = fin ? mins(fin) : null;
    return {...r, inicio_atencion: ini, atendido_en: fin, objetivo_min: obj, min_para_iniciar: ini ? mins(ini) : null, min_para_resolver: res, espera_min: espera, vencido: abierto && espera > obj,
      a_tiempo: res != null ? (res <= obj ? "Sí" : "No") : abierto ? (espera > obj ? "Vencido" : "En tiempo") : "", corregido: h.some(x => ["corregir", "confirmar"].includes(x.evento)) ? "Sí" : "No"};
  }
  const dueno = id => S.usuarios.find(u => u.id === id)?.nombre || "";
  const hojaP = h => ({...h, n: S.filas.filter(r => r.tabla_id === h.id).length, abiertos: S.filas.filter(r => r.tabla_id === h.id && !CERR.includes(r.estado)).length, dueno_nombre: dueno(h.dueno_id), compartida: h.dueno_id == null, propia: h.dueno_id === 1, editable: true});
  const hojas = () => { entrada(ahora()); return S.hojas.map(hojaP).sort((a, b) => b.fecha.localeCompare(a.fecha) || b.id - a.id); };
  const proys = () => S.proy.map(x => ({...x, dueno_nombre: dueno(x.dueno_id), editable: true})).reverse();
  const top = (fs, k) => Object.entries(fs.reduce((o, f) => (o[f[k]] = (o[f[k]] || 0) + 1, o), {})).sort((a, b) => b[1] - a[1]);
  function tablero() {
    const fs = S.filas.map(enriquecer), h = fs.filter(f => f.fecha.startsWith(hoy())), ab = h.filter(f => !CERR.includes(f.estado)), at = h.filter(f => f.estado === "Atendido"), tp = top(h, "tipo"), ar = top(h.filter(f => f.area !== SE), "area"), prox = new Date();
    if (prox.getHours() >= 20) prox.setDate(prox.getDate() + 1); prox.setHours(20, 0, 0);
    const res = h.length ? [`Se registraron ${h.length} reportes de hoy: ${at.length} ya se atendieron, ${ab.length} siguen abiertos.`] : ["No hay reportes de hoy."];
    if (tp.length) res.push(`Lo más reportado fue «${tp[0][0]}» (${tp[0][1]}).`); if (ar.length) res.push(`El área con más reportes fue ${ar[0][0]} (${ar[0][1]}).`);
    const urg = ab.filter(f => f.bucket === "urgente").length; res.push(urg ? `Hay ${urg} reportes urgentes sin terminar.` : "No quedan reportes urgentes sin terminar.");
    return {version: "d" + S.rev, opciones: opciones(), filas: fs, kpi: {total: fs.length, vencidos: fs.filter(f => f.vencido).length}, resumen_hoy: res, hoy: {total: h.length, por_tipo: Object.fromEntries(tp)},
      hojas: Object.fromEntries(hojas().map(x => [x.id, x])), proyectos: proys(), piloto: {activo: true, proximo_informe: txt(prox).slice(0, 16), informes: [], eventos: S.eventos, vencidos: 0, correcciones: {total: S.corr, nuevas: S.corr}}};
  }

  // ---------- importar y descargar (SheetJS, solo cuando hace falta) ----------
  let xl; const excel = () => xl || (xl = new Promise((ok, no) => { const s = document.createElement("script"); s.src = "xlsx.mini.min.js"; s.onload = () => ok(window.XLSX); s.onerror = () => no(new Error("No se pudo cargar el lector de Excel.")); document.head.append(s); }));
  const COLS = [["id", "ID"], ["fecha", "Fecha/hora"], ["canal", "Canal"], ["remitente", "Remitente"], ["mensaje", "Mensaje original"], ["tipo", "Tipo de reporte"], ["area", "Área"], ["persona", "Persona"], ["prioridad", "Prioridad"], ["bucket", "Bandeja"], ["estado", "Estado"], ["revisar", "Revisar"], ["a_tiempo", "A tiempo"], ["hoja", "Hoja"]];
  const SIN = {id: ["id", "folio"], fecha: ["fecha hora", "fecha", "recibido"], canal: ["canal", "medio"], remitente: ["remitente", "contacto"], mensaje: ["mensaje original", "mensaje", "reporte", "descripcion", "texto"], tipo: ["tipo de reporte", "tipo"], area: ["area", "lugar"], persona: ["persona", "reporto"], prioridad: ["prioridad", "urgencia"], estado: ["estado"]};
  async function leerArchivo(nombre, archivo) {
    const X = await excel(), wb = X.read(await archivo.arrayBuffer(), {type: "array", codepage: 65001}), orden = [...wb.SheetNames].sort((a, b) => (b === "Reportes") - (a === "Reportes"));
    for (const hoja of orden) {
      const m = X.utils.sheet_to_json(wb.Sheets[hoja], {header: 1, raw: false, dateNF: "yyyy-mm-dd hh:mm", defval: ""});
      for (let i = 0; i < Math.min(15, m.length); i++) {
        const col = {}; m[i].forEach((c, j) => { const k = Object.keys(SIN).find(x => SIN[x].includes(norm(c))); if (k && !(k in col)) col[k] = j; });
        if (!("mensaje" in col)) continue;
        const filas = m.slice(i + 1).map((f, j) => { const o = {_fila: i + j + 2}; for (const k in col) o[k] = String(f[col[k]] ?? "").trim(); for (const k of ["tipo", "area", "persona", "prioridad", "canal", "estado"]) if (o[k]) { const l = CAMPOS[k] || (k === "canal" ? C.canales : C.estados); o[k] = l.find(x => norm(x) === norm(o[k])) || ""; } return o; }).filter(f => f.mensaje);
        if (!filas.length) falla("El archivo no tiene filas con mensaje.");
        return {filas, info: {archivo: nombre, hoja, columnas: Object.keys(col).map(k => m[i][col[k]])}};
      }
    }
    falla("No encontré una columna de mensaje. La tabla necesita al menos una columna llamada «Mensaje».");
  }
  const existe = f => S.filas.find(r => r.id === +f.id && norm(r.mensaje) === norm(f.mensaje));
  async function importar(q, archivo) {
    const {filas, info} = await leerArchivo(q.get("nombre"), archivo), ya = filas.filter(existe), modo = q.get("modo");
    if (modo === "vista") { const h = ya.length && S.hojas.find(x => x.id === existe(ya[0]).tabla_id); return {...info, filas: filas.length, existentes: ya.length, nuevas: filas.length - ya.length, nombre_sugerido: nombreDia(ahora()), fuera_de_catalogo: [], tabla_existente: h ? {id: h.id, nombre: h.nombre} : null}; }
    const h = modo === "nueva" || !+q.get("tabla_id") ? nuevaHoja(q.get("nombre_tabla") || info.archivo, ahora(), 1, "importada") : S.hojas.find(x => x.id === +q.get("tabla_id")), res = {tabla_id: h.id, tabla: h, agregados: 0, actualizados: 0, sin_cambios: 0, errores: []};
    for (const f of filas) try {
      const r = modo === "continuar" && existe(f); if (!r) { agregar(f, h.id); res.agregados++; continue; }
      let c = false; for (const k of ["tipo", "area", "persona", "prioridad", "canal", "remitente", "estado"]) if (f[k] && f[k] !== r[k]) { editar(r.id, k, f[k]); c = true; } res[c ? "actualizados" : "sin_cambios"]++;
    } catch (e) { res.errores.push({fila: f._fila, error: e.message}); }
    return res;
  }
  async function descargar(url) {
    const fmt = url.pathname.split("/").pop(), q = url.searchParams, per = q.get("periodo") || "todo", dia = n => txt(new Date(Date.now() - n * 86400000)).slice(0, 10);
    if (!["xlsx", "csv", "json"].includes(fmt)) return alert("En esta demostración se descarga Excel, CSV y JSON. PDF y Word están en el sistema completo.");
    let fs = S.filas.map(enriquecer), nombre = `Reportes_total_al_${hoy()}`; const ids = q.get("ids"), entre = (a, b) => fs.filter(f => f.fecha.slice(0, 10) >= a && f.fecha.slice(0, 10) <= b), limpio = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "-");
    if (ids) { const s = new Set(ids.split(",").map(Number)); fs = fs.filter(f => s.has(f.id)); nombre = `Reportes_seleccion_${hoy()}`; }
    else if (q.get("proyecto")) { const x = S.proy.find(y => y.id === +q.get("proyecto")); fs = fs.filter(f => x.hojas.includes(f.tabla_id)); nombre = `Proyecto_${limpio(x.nombre)}_${hoy()}`; }
    else if (q.get("tabla")) { const h = S.hojas.find(y => y.id === +q.get("tabla")); fs = fs.filter(f => f.tabla_id === h.id); nombre = `Reportes_${h.fecha}${h.origen === "auto" ? "" : "_" + limpio(h.nombre)}`; }
    else if (q.get("desde") || q.get("hasta")) { const a = q.get("desde") || "0000", b = q.get("hasta") || hoy(); fs = entre(a, b); nombre = `Reportes_${q.get("desde") || "inicio"}_al_${b}`; }
    else if (per !== "todo") { const n = {hoy: [0, 0], ayer: [1, 1], semana: [6, 0], mes: [29, 0]}[per]; fs = entre(dia(n[0]), dia(n[1])); nombre = {hoy: `Reportes_${hoy()}`, ayer: `Reportes_${dia(1)}`, semana: `Reportes_semana_${dia(6)}_al_${hoy()}`, mes: `Reportes_30-dias_${dia(29)}_al_${hoy()}`}[per]; }
    const val = (f, k) => k === "bucket" ? C.buckets.find(b => b.id === f.bucket)?.nombre : k === "revisar" ? (f.revisar ? "Sí" : "No") : k === "hoja" ? S.hojas.find(h => h.id === f.tabla_id)?.nombre : f[k];
    const hoja = xs => [COLS.map(c => c[1]), ...xs.map(f => COLS.map(c => val(f, c[0])))]; let blob;
    if (fmt === "json") blob = new Blob([JSON.stringify(fs.map(f => Object.fromEntries(COLS.map(c => [c[1], val(f, c[0])]))), null, 2)], {type: "application/json"});
    else {
      const X = await excel(), wb = X.utils.book_new(), pon = (n, m, w) => { const s = X.utils.aoa_to_sheet(m); s["!cols"] = w.map(x => ({wch: x})); X.utils.book_append_sheet(wb, s, n); }, anchos = [6, 18, 12, 22, 60, 18, 14, 14, 10, 16, 12, 9, 11, 22];
      if (fmt === "csv") blob = new Blob(["\ufeff" + X.utils.sheet_to_csv(X.utils.aoa_to_sheet(hoja(fs)))], {type: "text/csv"});
      else { pon("Resumen", [["Informe de reportes (demostración)"], [], ["Reportes", fs.length], ["Abiertos", fs.filter(f => !CERR.includes(f.estado)).length], [], ["Tipo", "Total"], ...top(fs, "tipo"), [], ["Área", "Total"], ...top(fs, "area")], [34, 10]); pon("Reportes", hoja(fs), anchos); pon("Pendientes", hoja(fs.filter(f => !CERR.includes(f.estado))), anchos);
        blob = new Blob([X.write(wb, {type: "array", bookType: "xlsx"})]); }
    }
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `${nombre}.${fmt}`; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  document.addEventListener("click", e => { const a = e.target.closest?.('a[href^="/api/"]'); if (!a) return; e.preventDefault(); descargar(new URL(a.href)).catch(x => alert(x.message)); }, true);

  // ---------- rutas ----------
  const usuario = id => S.usuarios.find(u => u.id === +id) || falla("Esa persona no existe.", 404), temporal = () => "demo-ola-" + (100 + Math.floor(Math.random() * 900));
  const uno = () => { const e = EJ[Math.floor(Math.random() * EJ.length)]; return ingresar(e[2], e[0], e[1], "IA"); };
  const mia = id => id || S.hojas.find(h => h.origen === "personal" && h.dueno_id === 1).id;
  const ajustarHojas = b => { const hs = (b.hojas || []).filter(i => S.hojas.some(h => h.id === i)); if (!hs.length) falla("Elige al menos una hoja para el proyecto."); return hs; };
  const RUTAS = [
    ["GET", /^config$/, () => ({...C, yo: S.yo})], ["GET", /^version$/, () => ({version: "d" + S.rev, entrenando: false})], ["GET", /^tablero$/, tablero], ["GET", /^piloto$/, () => tablero().piloto],
    ["GET", /^reportes$/, () => ({version: "d" + S.rev, opciones: opciones(), filas: [...S.filas].reverse(), simulador: S.sim, entrenando: false})], ["GET", /^tablas$/, hojas], ["GET", /^proyectos$/, proys], ["GET", /^usuarios$/, () => S.usuarios],
    ["GET", /^reportes\/(\d+)\/historial$/, id => S.hist.filter(h => h.reporte_id === +id)],
    ["GET", /^reportes\/(\d+)$/, id => { const r = rep(id); return {...enriquecer(r), historial: S.hist.filter(h => h.reporte_id === r.id), ia: clasificar(r.mensaje).detalle, editable: true, hoja: hojaP(S.hojas.find(h => h.id === r.tabla_id))}; }],
    ["GET", /^modelo$/, () => ({entrenando: false, error: "", correcciones: {total: S.corr, nuevas: S.corr}, metricas: {entrenado: "sistema completo", ejemplos_sinteticos: 8000, correcciones_humanas: 0, segundos: 21, prueba_sintetica: {tipo: 1, area: .963, persona: .998, prioridad: .993}, prueba_externa: {tipo: .95, area: 1, persona: 1, n: 20, fallos: []}}})],
    ["GET", /^catalogo$/, () => S.extra.map(e => ({...e, puede_quitar: true}))], ["POST", /^catalogo$/, (_, b) => agregarOpcion(b), 1], ["DELETE", /^catalogo\/(\d+)$/, quitarOpcion, 1],
    ["POST", /^clasificar$/, (_, b) => clasificar(b.texto)], ["POST", /^ingresar$/, (_, b) => ingresar(b.texto, b.canal, b.remitente, S.yo.nombre, b.elegidos || {}, mia(b.tabla_id)), 1],
    ["POST", /^reportes\/lote$/, (_, b) => { const o = {filas: [], creados: [], errores: []};
      b.cambios.forEach((c, i) => { try { o.filas.push(editar(c.id, c.campo, c.valor)); } catch (e) { o.errores.push({i, id: c.id, campo: c.campo, error: e.message}); } });
      b.nuevos.forEach((n, i) => { try { o.creados.push(agregar(n, mia(+n.tabla_id || b.tabla_id))); } catch (e) { o.errores.push({i, nuevo: true, error: e.message}); } }); o.filas = [...new Set(o.filas)]; return o; }, 1],
    ["POST", /^reportes\/(\d+)\/confirmar$/, id => confirmar(rep(id)), 1], ["POST", /^reportes\/(\d+)\/reclasificar$/, id => { const r = rep(id), c = clasificar(r.mensaje); for (const k in CAMPOS) r[k] = c[k]; r.confianza = c.confianza; r.revisar = c.revisar; r.bucket = bucket(r.tipo, r.prioridad, r.revisar); return r; }, 1],
    ["PATCH", /^reportes\/(\d+)$/, (id, b) => editar(id, b.campo, b.valor), 1], ["DELETE", /^reportes\/(\d+)$/, id => { rep(id); S.filas = S.filas.filter(r => r.id !== +id); return {ok: true}; }, 1],
    ["POST", /^tablas$/, (_, b) => { const f = b.fecha || hoy(); return hojaP(nuevaHoja((b.nombre || "").trim() || nombreDia(f), f, b.compartida ? null : 1)); }, 1], ["PATCH", /^tablas\/(\d+)$/, (id, b) => { const h = S.hojas.find(x => x.id === +id); h.nombre = b.nombre.trim() || falla("El nombre no puede quedar vacío."); return hojaP(h); }, 1],
    ["DELETE", /^tablas\/(\d+)$/, id => { if (S.filas.some(r => r.tabla_id === +id)) falla("Solo se pueden eliminar hojas vacías."); S.hojas = S.hojas.filter(h => h.id !== +id); S.proy.forEach(x => x.hojas = x.hojas.filter(i => i !== +id)); return {ok: true}; }, 1],
    ["POST", /^proyectos$/, (_, b) => { if (!(b.nombre || "").trim()) falla("Ponle un nombre al proyecto."); const x = {id: ++S.idP, nombre: b.nombre.trim(), dueno_id: 1, creado: ahora(), hojas: ajustarHojas(b)}; S.proy.push(x); return x; }, 1],
    ["PATCH", /^proyectos\/(\d+)$/, (id, b) => { const x = S.proy.find(y => y.id === +id); if (b.hojas) x.hojas = ajustarHojas(b); if (b.nombre) x.nombre = b.nombre.trim(); return x; }, 1], ["DELETE", /^proyectos\/(\d+)$/, id => { S.proy = S.proy.filter(x => x.id !== +id); return {ok: true}; }, 1],
    ["POST", /^importar$/, (_, b, q) => importar(q, b), 1], ["POST", /^simulador\/uno$/, uno, 1],
    ["POST", /^simulador$/, (_, b) => { S.sim = {activo: b.activo, intervalo: b.intervalo || S.sim.intervalo}; clearInterval(window._sim); if (b.activo) window._sim = setInterval(() => { uno(); guardar(true); }, S.sim.intervalo * 1000); return S.sim; }],
    ["POST", /^modelo\/reentrenar$/, () => falla("La red neuronal está en el sistema completo; esta demostración usa reglas sencillas.")], ["DELETE", /^sesion$/, () => ({ok: true})],
    ["PATCH", /^yo$/, (_, b) => { Object.assign(S.yo, b); Object.assign(S.usuarios[0], b); return S.yo; }, 1], ["POST", /^yo\/clave$/, () => falla("En la demostración no hay contraseñas.")],
    ["POST", /^usuarios$/, (_, b) => { if (S.usuarios.some(u => u.usuario === b.usuario)) falla("Ya existe alguien con ese usuario."); const u = {...S.yo, ...b, id: ++S.idU, ultimo_acceso: null}; S.usuarios.push(u); return {usuario: u, clave_temporal: temporal()}; }, 1],
    ["POST", /^usuarios\/(\d+)\/clave$/, id => (usuario(id), {clave_temporal: temporal()})], ["PATCH", /^usuarios\/(\d+)$/, (id, b) => Object.assign(usuario(id), b), 1],
  ];
  const real = window.fetch.bind(window);
  window.fetch = async (url, opt = {}) => {
    const u = new URL(url, location.origin); if (!u.pathname.startsWith("/api/")) return real(url, opt);
    const ruta = u.pathname.slice(5), met = opt.method || "GET", r = RUTAS.find(x => x[0] === met && x[1].test(ruta));
    let d, estado = 200;
    try {
      if (!r) falla("Esto no está disponible en la demostración.", 404);
      const b = typeof opt.body === "string" ? JSON.parse(opt.body) : opt.body || {};
      d = await r[2](ruta.match(r[1])[1], b, u.searchParams);
      if (r[3] && !(ruta === "importar" && u.searchParams.get("modo") === "vista")) guardar(true);
    } catch (e) { d = {error: e.message}; estado = e.estado || 400; }
    return new Response(JSON.stringify(d), {status: estado, headers: {"Content-Type": "application/json"}});
  };

  // ---------- aviso de demostración ----------
  addEventListener("DOMContentLoaded", () => {
    const st = document.createElement("style");
    st.textContent = `.demo{display:flex;gap:6px 14px;align-items:center;justify-content:center;flex-wrap:wrap;padding:7px 14px;font:14px/1.4 system-ui,sans-serif;background:#0c1a1f;color:#e2eef0;text-align:center}
      .demo button{font:inherit;font-weight:600;color:#7ee6da;background:none;border:0;text-decoration:underline;cursor:pointer;min-height:28px}
      body:has(>#app){display:flex;flex-direction:column}body:has(>#app)>#app{flex:1;height:auto;min-height:0}@media(min-width:901px){.demo{position:sticky;top:0;z-index:40;height:42px;box-sizing:border-box;flex-wrap:nowrap}.app>.menu{top:42px;height:calc(100vh - 42px)}}@media print{.demo{display:none}}`;
    document.head.append(st);
    const b = document.createElement("div"); b.className = "demo";
    b.innerHTML = `<span><b>Demostración</b> con datos inventados: ${S.prueba ? `dos semanas de trabajo simuladas, ${S.filas.length} reportes` : "puedes tocar todo; se guarda solo en tu navegador"}.</span>${S.prueba ? "" : '<button type="button" data-prueba>Ver con dos semanas de trabajo</button>'}<button type="button" data-nuevo>Empezar de nuevo</button>`;
    b.querySelector("[data-prueba]")?.addEventListener("click", ev => { ev.target.disabled = true; ev.target.textContent = "Cargando…"; cargarPrueba().catch(() => { ev.target.disabled = false; ev.target.textContent = "No se pudo cargar. Reintentar"; }); });
    b.querySelector("[data-nuevo]").onclick = () => { localStorage.removeItem(CLAVE); location.reload(); };
    document.body.prepend(b);
  });
})();

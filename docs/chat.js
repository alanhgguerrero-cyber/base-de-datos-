"use strict";
/* Chat del equipo: solo mensajes de texto. Lo usan la pantalla sencilla y la lista completa.
   Cada página pone un botón con [data-chat] y llama a Chat.iniciar(); Chat.version() se alimenta del sondeo que ya existía. */
window.Chat = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const CAMINOS = {x: "M6 6l12 12M18 6L6 18", atras: "M15 5l-7 7 7 7", enviar: "M4 12l16-7-5 15-3.5-6z", borrar: "M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13", gente: "M9 11.2a3.2 3.2 0 100-6.4 3.2 3.2 0 000 6.4M3 20c.6-3.4 3-5.4 6-5.4s5.4 2 6 5.4M17 11.500a2.500 2.500 0 100-5 2.500 2.500 0 000 5M16.500 14.600c2.300.2 4 1.900 4.500 4.600"};
  const ico = n => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${CAMINOS[n]}"/></svg>`;
  const COLORES = ["#0b7a75", "#2563eb", "#b83280", "#c2410c", "#6d28d9", "#0e7490", "#9a5b00", "#15803d"];
  const cara = (n, con) => con === 0 ? `<span class="ch-cara ch-todos">${ico("gente")}</span>`
    : `<span class="ch-cara" style="--c:${COLORES[con % COLORES.length]}" aria-hidden="true">${esc(n.trim().split(/\s+/).map(p => p[0]).slice(0, 2).join("").toUpperCase())}</span>`;
  const p2 = n => String(n).padStart(2, "0"), dia = d => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
  const hora = f => { const [h, m] = f.slice(11, 16).split(":"); return `${+h % 12 || 12}:${m} ${+h < 12 ? "a.m." : "p.m."}`; };
  const cuando = f => { const x = f.slice(0, 10), ayer = new Date(); ayer.setDate(ayer.getDate() - 1); return x === dia(new Date()) ? "Hoy" : x === dia(ayer) ? "Ayer" : new Date(x + "T12:00").toLocaleDateString("es-MX", {day: "numeric", month: "long"}); };
  const REPORTE = document.getElementById("vista") ? "#reporte/" : "index.html#reporte/";
  // «#31» abre ese reporte. Las direcciones de otras páginas se quedan como texto: así nadie manda un enlace engañoso con un clic
  const texto = t => esc(t).replace(/(^|[\s(])#(\d{1,7})\b/g, (_, a, n) => `${a}<a href="${REPORTE}${n}">#${n}</a>`);

  let R = null, CON = null, MSJ = [], MAS = false, VER = null, LEIDO = {}, avisar = () => {}, caja = null, volver = null, cola = Promise.resolve();
  const BORR = {}, NUM = {};
  async function pedir(ruta, met = "GET", cuerpo) {
    let r; try { r = await fetch("/api/chat" + ruta, {method: met, headers: {"Content-Type": "application/json"}, body: cuerpo && JSON.stringify(cuerpo)}); }
    catch { throw new Error("Sin conexión. El mensaje no se envió."); }
    const d = await r.json().catch(() => ({}));
    if (r.status === 401) location.href = "index.html";
    if (!r.ok) throw new Error(d.error || "No se pudo. Intenta de nuevo.");
    return d;
  }
  const mirando = () => !document.hidden && document.hasFocus();       // en computadora la ventana puede verse sin que nadie la esté usando
  const abierto = () => !!caja && !caja.hidden, q = s => caja.querySelector(s);
  const conv = c => R?.conversaciones.find(x => x.con === c);

  function marcar() {
    const n = R?.sin_leer || 0;
    document.querySelectorAll("[data-chat]").forEach(b => {
      let e = b.querySelector(".ch-n"); if (!e) { e = document.createElement("span"); e.className = "ch-n"; b.append(e); }
      e.hidden = !n; e.textContent = n > 99 ? "99+" : n; e.setAttribute("aria-label", `${n} sin leer`); b.setAttribute("aria-expanded", abierto());
    });
  }
  function pintar() { if (!abierto()) return; if (CON == null) lista(); else conversacion(); }
  function lista() {
    if (caja.dataset.v !== "lista" + !!R) {
      caja.dataset.v = "lista" + !!R; caja.setAttribute("aria-label", "Mensajes del equipo");
      caja.innerHTML = `<header><h2>Mensajes</h2><button type="button" class="ch-b" data-x aria-label="Cerrar mensajes">${ico("x")}</button></header><div class="ch-lista"></div>
        <p class="ch-pie">${R?.nota ? `<b>${esc(R.nota)}</b> ` : ""}Aquí solo se conversa: no cambia reportes ni permisos. No mandes contraseñas. Los mensajes se borran a los ${R?.dias || 90} días.</p>`;
    }
    const foco = document.activeElement?.dataset?.con;
    q(".ch-lista").innerHTML = !R ? `<p class="ch-vacio">Cargando…</p>` : R.conversaciones.map(c => {
      const u = c.ultimo, t = !u ? (c.con === 0 ? "Escribe algo para todos" : "Mandar mensaje") : u.borrado ? "Mensaje borrado" : `${u.mio ? "Tú: " : c.con === 0 ? esc(u.de.split(" ")[0]) + ": " : ""}${esc(u.texto)}`;
      return `<button type="button" class="ch-fila${c.sin_leer ? " ch-nuevo" : ""}" data-con="${c.con}">${cara(c.nombre, c.con)}<span class="ch-t"><b>${esc(c.nombre)}</b><small>${t}</small></span>
        <span class="ch-d">${u ? `<small>${cuando(u.fecha) === "Hoy" ? hora(u.fecha) : cuando(u.fecha)}</small>` : ""}${c.sin_leer ? `<em aria-label="${c.sin_leer} sin leer">${c.sin_leer}</em>` : ""}</span></button>`; }).join("");
    if (foco) q(`[data-con="${foco}"]`)?.focus();
  }
  function conversacion() {
    const c = conv(CON) || {nombre: "", activo: true}, v = "c" + CON;
    if (caja.dataset.v !== v) {
      caja.dataset.v = v; caja.setAttribute("aria-label", "Mensajes con " + c.nombre);
      caja.innerHTML = `<header><button type="button" class="ch-b" data-atras aria-label="Volver a las conversaciones">${ico("atras")}</button>${cara(c.nombre, CON)}<h2>${esc(c.nombre)}</h2><button type="button" class="ch-b" data-x aria-label="Cerrar mensajes">${ico("x")}</button></header>
        <div class="ch-msjs" role="log" aria-live="polite" tabindex="0" aria-label="Conversación"></div><p class="ch-error" role="alert" hidden></p>
        ${c.activo ? `<form class="ch-form"><textarea rows="1" maxlength="1000" placeholder="Escribe un mensaje" aria-label="Escribe un mensaje" enterkeyhint="send"></textarea><button class="ch-enviar" aria-label="Enviar">${ico("enviar")}</button></form>` : `<p class="ch-pie">Esta cuenta ya no está activa.</p>`}`;
      const ta = q("textarea"); if (ta) { ta.value = BORR[CON] || ""; alto(ta); if (matchMedia("(pointer:fine)").matches) ta.focus(); }
    }
    const m = q(".ch-msjs"), abajo = m.scrollHeight - m.scrollTop - m.clientHeight < 60 || !m.childElementCount;
    let d = "", quien = null;
    const html = (MAS ? `<button type="button" class="ch-mas" data-mas>Ver anteriores</button>` : "") + (MSJ.length ? MSJ.map(x => {
      const f = cuando(x.fecha), sep = f !== d ? `<div class="ch-dia">${f}</div>` : "", nom = CON === 0 && !x.mio && (quien !== x.de || sep) ? `<b>${esc(x.nombre)}</b>` : ""; d = f; quien = x.de;
      return `${sep}<div class="ch-m${x.mio ? " ch-mio" : ""}${x.borrado ? " ch-borrado" : ""}">${nom}<p>${x.borrado ? "Mensaje borrado" : texto(x.texto)}</p><small>${hora(x.fecha)}${x.mio && !x.borrado ? `<button type="button" data-borrar="${x.id}" aria-label="Borrar este mensaje" title="Borrar">${ico("borrar")}</button>` : ""}</small></div>`; }).join("")
      : `<p class="ch-vacio">${CON === 0 ? "Lo que escribas aquí lo lee todo el equipo." : `Solo ${esc(c.nombre.split(" ")[0])} y tú leen esta conversación.`}<br>Escribe «#» y el número de un reporte para enlazarlo.</p>`);
    if (m._html !== html) m.innerHTML = m._html = html;        // si no cambió nada, no se pierde lo que alguien esté seleccionando
    if (abajo) m.scrollTop = m.scrollHeight;
  }
  const alto = t => { t.style.height = "auto"; t.style.height = Math.min(120, t.scrollHeight + 2) + "px"; };
  function error(t) { const e = caja && q(".ch-error"); if (e) { e.textContent = t || ""; e.hidden = !t; } }
  async function leer() {
    const u = MSJ.at(-1)?.id, c = CON;
    if (!u || c == null || !abierto() || !mirando() || (LEIDO[c] || 0) >= u) return;
    LEIDO[c] = u; const f = conv(c); if (f) { R.sin_leer -= f.sin_leer; f.sin_leer = 0; marcar(); }       // el contador baja al momento
    await pedir(`/${c}/leido`, "POST", {hasta: u}).catch(() => { LEIDO[c] = 0; });
  }
  async function traer() {                                    // lo último de la conversación abierta, sin perder lo anterior que ya se veía
    const c = CON; if (c == null) return;
    const d = await pedir("/" + c); if (c !== CON) return;
    const viejos = d.mas && MSJ.length ? MSJ.filter(x => x.id < d.mensajes[0].id) : [];
    MSJ = [...viejos, ...d.mensajes]; if (!viejos.length) MAS = d.mas;
    pintar(); await leer();
  }
  async function refrescar() {
    const antes = R; R = await pedir(""); VER = R.version;
    if (antes) for (const c of R.conversaciones) {             // aviso solo de los mensajes directos; los de todos se cuentan en el botón
      const a = antes.conversaciones.find(x => x.con === c.con);
      if (c.con && c.sin_leer > (a?.sin_leer || 0) && !(abierto() && CON === c.con && mirando())) avisar(c.nombre, () => abrir(c.con));
    }
    marcar(); if (abierto()) { if (CON != null) await traer(); else pintar(); }
  }
  const enFila = f => cola = cola.then(f, f).catch(() => {});

  function abrir(con = null) {
    if (!abierto()) volver = document.activeElement;
    caja.hidden = false; CON = con; MSJ = []; MAS = false; caja.dataset.v = ""; marcar(); pintar();
    if (con == null) q("[data-x]").focus(); else enFila(traer);
  }
  function cerrar() { if (!abierto()) return; caja.hidden = true; CON = null; marcar(); volver?.isConnected ? volver.focus() : document.querySelector("[data-chat]")?.focus(); }
  async function enviar() {
    const ta = q("textarea"), t = ta.value.trim(), c = CON; if (!t || ta.readOnly) return;
    NUM[c] ||= [...crypto.getRandomValues(new Uint8Array(9))].map(b => b.toString(16).padStart(2, "0")).join("");
    ta.readOnly = true; error("");
    try {
      const d = await pedir("/" + c, "POST", {texto: t, num: NUM[c]}); delete NUM[c]; delete BORR[c];
      if (CON === c && abierto()) { ta.value = ""; alto(ta); MSJ = [...(d.mas ? MSJ.filter(x => x.id < d.mensajes[0].id) : []), ...d.mensajes]; conversacion(); const m = q(".ch-msjs"); m.scrollTop = m.scrollHeight; }
    } catch (e) { if (CON === c && abierto()) error(e.message); }          // lo escrito se queda para reintentar
    ta.readOnly = false; if (CON === c && abierto()) ta.focus();
  }

  function iniciar(op = {}) {
    avisar = op.avisar || avisar;
    caja = document.createElement("section"); caja.className = "ch-caja"; caja.hidden = true; caja.setAttribute("role", "dialog"); document.body.append(caja);
    document.addEventListener("click", e => { const b = e.target.closest("[data-chat]"); if (b) abierto() ? cerrar() : abrir(); });
    caja.addEventListener("click", async e => {
      const b = e.target.closest("button,a"); if (!b) return;
      if (b.matches("a")) { if (innerWidth <= 700) { caja.hidden = true; CON = null; marcar(); } return; }
      if (b.hasAttribute("data-x")) cerrar();
      else if (b.hasAttribute("data-atras")) { const c = CON; CON = null; pintar(); q(`[data-con="${c}"]`)?.focus(); }
      else if (b.dataset.con) abrir(+b.dataset.con);
      else if (b.hasAttribute("data-mas")) { const m = q(".ch-msjs"), h = m.scrollHeight, c = CON; try { const d = await pedir(`/${c}?antes=${MSJ[0].id}`); if (c !== CON) return; MSJ = [...d.mensajes, ...MSJ]; MAS = d.mas; conversacion(); m.scrollTop = m.scrollHeight - h; } catch (x) { error(x.message); } }
      else if (b.dataset.borrar) {
        if (!b.classList.contains("ch-seguro")) { b.classList.add("ch-seguro"); b.textContent = "¿Borrar?"; b.setAttribute("aria-label", "Confirmar: borrar este mensaje"); return; }
        try { await pedir("/mensaje/" + b.dataset.borrar, "DELETE"); enFila(traer); } catch (x) { error(x.message); }
      }
    });
    caja.addEventListener("submit", e => { e.preventDefault(); enviar(); });
    caja.addEventListener("input", e => { if (e.target.matches("textarea")) { BORR[CON] = e.target.value; delete NUM[CON]; alto(e.target); error(""); } });
    caja.addEventListener("keydown", e => {
      e.stopPropagation();                                   // los atajos de la página no actúan mientras se escribe aquí
      if (e.key === "Escape") cerrar();
      else if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.target.matches("textarea")) { e.preventDefault(); enviar(); }
    });
    for (const t of ["paste", "copy", "cut"]) caja.addEventListener(t, e => e.stopPropagation());
    document.addEventListener("visibilitychange", () => enFila(leer)); window.addEventListener("focus", () => enFila(leer));
    marcar(); return enFila(refrescar);
  }
  let pendiente = false;
  function version(v) { if (!v || v === VER || !caja || pendiente) return; pendiente = true; enFila(async () => { try { await refrescar(); } finally { pendiente = false; } }); }
  return {iniciar, version, marcar, abrir, cerrar};
})();

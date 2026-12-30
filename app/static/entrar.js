"use strict";
{
const $ = id => document.getElementById(id);
const post = async (url, body) => {
  let r;
  try { r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); }
  catch { throw new Error("No hay conexión con el sistema. Revisa tu internet e intenta de nuevo."); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || d.detail || "No se pudo conectar con el servidor.");
  return d;
};
const LOGOS = {
  microsoft: '<svg viewBox="0 0 22 22" aria-hidden="true"><rect x="1" y="1" width="9.5" height="9.5" fill="#f25022"/><rect x="11.5" y="1" width="9.5" height="9.5" fill="#7fba00"/><rect x="1" y="11.5" width="9.5" height="9.5" fill="#00a4ef"/><rect x="11.5" y="11.5" width="9.5" height="9.5" fill="#ffb900"/></svg>',
  google: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#4285f4" d="M21.6 12.2c0-.7-.1-1.4-.2-2H12v3.8h5.4a4.6 4.6 0 01-2 3v2.5h3.2c1.9-1.7 3-4.3 3-7.3z"/><path fill="#34a853" d="M12 22c2.7 0 5-.9 6.6-2.4l-3.2-2.5c-.9.6-2 1-3.4 1-2.6 0-4.8-1.8-5.6-4.1H3.1v2.6A10 10 0 0012 22z"/><path fill="#fbbc05" d="M6.4 14c-.2-.6-.3-1.3-.3-2s.1-1.4.3-2V7.4H3.1a10 10 0 000 9.2z"/><path fill="#ea4335" d="M12 5.9c1.5 0 2.8.5 3.8 1.5l2.8-2.8A10 10 0 003.1 7.4L6.4 10c.8-2.3 3-4.1 5.6-4.1z"/></svg>',
};

// ---------- tema ----------
const ICONO = {claro: "sol", oscuro: "luna", auto: "auto"}, NOMBRE = {claro: "Tema claro", oscuro: "Tema oscuro", auto: "Automático"};
function pintarTema() { const t = Tema.get(); $("bTema").innerHTML = `<svg class="i"><use href="#i-${ICONO[t]}"/></svg>${NOMBRE[t]}`; }
$("bTema").onclick = () => { const orden = ["claro", "oscuro", "auto"]; Tema.set(orden[(orden.indexOf(Tema.get()) + 1) % 3]); pintarTema(); };
pintarTema();

// ---------- mostrar contraseña ----------
document.querySelectorAll("[data-ver]").forEach(b => b.onclick = () => {
  const i = $(b.dataset.ver), ver = i.type === "password";
  i.type = ver ? "text" : "password";
  b.setAttribute("aria-label", ver ? "Ocultar contraseña" : "Mostrar contraseña");
});

// ---------- efecto de onda al pulsar ----------
document.addEventListener("pointerdown", e => {
  const b = e.target.closest(".btn"); if (!b || b.disabled) return;
  const r = b.getBoundingClientRect(), s = Math.max(r.width, r.height), o = document.createElement("span");
  o.className = "onda-clic"; o.style.cssText = `width:${s}px;height:${s}px;left:${e.clientX - r.left - s / 2}px;top:${e.clientY - r.top - s / 2}px`;
  b.append(o); setTimeout(() => o.remove(), 650);
});

function error(id, msg) {
  const e = $(id); e.textContent = msg; e.hidden = false;
  e.closest("form").classList.remove("sacude"); void e.offsetWidth; e.closest("form").classList.add("sacude");
}
function ocupado(btn, si, texto) {
  btn.disabled = si;
  btn.innerHTML = si ? `<span class="gira"></span>${texto}` : texto;
}
const PANTALLAS = ["fEntrar", "fCodigo", "fInvita", "fDos", "fInicial"];
function ver(id, foco) { PANTALLAS.forEach(p => $(p).hidden = p !== id); if (foco) $(foco).focus({preventScroll: true}); }
// si venía de un enlace a un reporte («…#reporte/12»), al entrar se abre ese reporte
const DESTINO = /^#[a-z]+(\/[\w-]+)*$/.test(location.hash) ? location.hash : "";
function entrarAlSistema() {
  Ondas.repetir();
  document.documentElement.classList.add("con-ondas");
  const o = $("ondas"); o.classList.remove("fuera");
  $("ondasTexto").textContent = "Entrando…";
  setTimeout(() => location.replace("/" + DESTINO), matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 650);
}
/** Ya hay sesión: si la cuenta debe activar los dos pasos, primero eso. */
async function continuar(clave) {
  const info = await (await fetch("/api/inicial")).json();
  if (!info.falta_dos_pasos) return entrarAlSistema();
  ver("fDos");
  Seguro.activar($("dosCaja"), {pedir: post, clave, listo: entrarAlSistema});
}
$("bSalir").onclick = async () => { await fetch("/api/sesion", {method: "DELETE"}); location.replace("/entrar"); };

// ---------- iniciar sesión ----------
let RESPALDO = false;
async function entrar(form, boton, caja, codigo) {
  ocupado($(boton), true, "Entrando…");
  try {
    const clave = $("clave").value, d = await post("/api/sesion", {usuario: $("usuario").value.trim(), clave, recordar: $("recordar").checked, codigo});
    if (d.pide_codigo) { ocupado($(boton), false, "Entrar"); $("cod2").value = ""; return ver("fCodigo", "cod2"); }
    await continuar(clave);
  } catch (err) { ocupado($(boton), false, "Entrar"); error(caja, err.message); $(form === "fCodigo" ? "cod2" : "clave").select(); }
}
$("fEntrar").addEventListener("submit", e => {
  e.preventDefault(); $("eEntrar").hidden = true;
  const falta = ["usuario", "clave"].find(x => !$(x).value.trim());
  if (falta) { error("eEntrar", "Escribe tu usuario y tu contraseña."); return $(falta).focus(); }
  entrar("fEntrar", "bEntrar", "eEntrar", "");
});
$("fCodigo").addEventListener("submit", e => {
  e.preventDefault(); $("eCodigo").hidden = true;
  if (!$("cod2").value.trim()) return error("eCodigo", "Escribe el código.");
  entrar("fCodigo", "bCodigo", "eCodigo", $("cod2").value);
});
$("cod2").addEventListener("input", () => { if (!RESPALDO && /^\d{6}$/.test($("cod2").value.trim())) $("fCodigo").requestSubmit(); });
$("bRespaldo").onclick = () => {
  RESPALDO = !RESPALDO;
  $("fCodigo").querySelector("h2").textContent = RESPALDO ? "Usa un código de respaldo" : "Escribe tu código";
  $("fCodigo").querySelector("p").textContent = RESPALDO ? "Es uno de los 8 que guardaste al activar la verificación. Si no los tienes, pide ayuda a un administrador." : "Abre la aplicación de autenticación en tu teléfono y escribe los 6 dígitos que aparecen.";
  $("bRespaldo").textContent = RESPALDO ? "Usar mi teléfono" : "No tengo mi teléfono";
  $("cod2").inputMode = RESPALDO ? "text" : "numeric"; $("cod2").value = ""; $("cod2").focus();
};
$("bVolver").onclick = () => ver("fEntrar", "usuario");

// ---------- invitación: elegir contraseña ----------
async function invitacion(token) {
  history.replaceState(null, "", "/entrar");                 // el enlace no se queda en el historial del navegador
  ver("fInvita");
  try {
    const p = await post("/api/invitacion", {enlace: token});
    $("invHola").textContent = `Hola, ${p.nombre.split(/\s+/)[0]}`;
    $("invSub").innerHTML = "Elige tu contraseña. Tu usuario es <b></b>."; $("invSub").querySelector("b").textContent = p.usuario;
    $("invUsuario").value = p.usuario; $("invCampos").hidden = false;
    Seguro.medidor($("nClave"), $("nMide"), () => p.nombre + " " + p.usuario);
    $("nClave").focus({preventScroll: true});
    $("fInvita").onsubmit = async e => {
      e.preventDefault(); $("eInvita").hidden = true; ocupado($("bInvita"), true, "Guardando…");
      try {
        const clave = $("nClave").value, d = await post("/api/invitacion/aceptar", {enlace: token, clave});
        if (!d.entrar) return await continuar(clave);
        $("usuario").value = p.usuario; $("clave").value = clave; ver("fEntrar"); $("fEntrar").requestSubmit();     // falta su código del teléfono
      } catch (err) { ocupado($("bInvita"), false, "Guardar y entrar"); error("eInvita", err.message); $("nClave").select(); }
    };
  } catch (err) { $("invHola").textContent = "Este enlace no sirve"; $("invSub").textContent = err.message; $("invEntrar").hidden = false; }
}

// ---------- configuración inicial ----------
$("iNombre").addEventListener("input", () => {
  if ($("iUsuario").dataset.tocado) return;
  $("iUsuario").value = $("iNombre").value.trim().split(/\s+/)[0].toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9._-]/g, "");
});
$("iUsuario").addEventListener("input", () => $("iUsuario").dataset.tocado = "1");
$("codigo").addEventListener("input", e => e.target.value = e.target.value.replace(/\D/g, "").slice(0, 6));
$("fInicial").addEventListener("submit", async e => {
  e.preventDefault();
  $("eInicial").hidden = true;
  const d = {codigo: $("codigo").value, nombre: $("iNombre").value.trim(), usuario: $("iUsuario").value.trim(), clave: $("iClave").value};
  if (d.codigo.length !== 6) return error("eInicial", "El código tiene 6 dígitos.");
  if (!d.nombre || !d.usuario) return error("eInicial", "Escribe tu nombre y un usuario.");
  ocupado($("bInicial"), true, "Creando tu cuenta…");
  try { await post("/api/inicial", d); await continuar(d.clave); }
  catch (err) { ocupado($("bInicial"), false, "Crear cuenta y entrar"); error("eInicial", err.message); }
});

Seguro.medidor($("iClave"), $("iMide"), () => $("iNombre").value);

addEventListener("hashchange", () => { if (location.hash.startsWith("#invita=")) location.reload(); });

// ---------- arranque ----------
(async () => {
  const q = new URLSearchParams(location.search);
  let info = {configurar: false, proveedores: []};
  try { info = await (await fetch("/api/inicial")).json(); }
  catch { error("eEntrar", "No se pudo conectar con el servidor. Revisa que esté encendido."); }
  const enlace = location.hash.match(/^#invita=([\w-]+)$/);
  if (enlace) { await Ondas.ocultar(600); return invitacion(enlace[1]); }
  if (info.falta_dos_pasos) { await Ondas.ocultar(600); return continuar(null); }
  if (info.configurar) ver("fInicial");
  if (info.proveedores.length) {
    $("prov").innerHTML = info.proveedores.map(p =>
      `<a class="btn grande" href="/auth/${encodeURIComponent(p.id)}">${LOGOS[p.id] || ""}Entrar con tu cuenta de ${p.nombre}</a>`).join("");
    $("prov").hidden = $("separa").hidden = false;
  }
  if (q.get("error")) error("eEntrar", q.get("error"));
  await Ondas.ocultar(1500);
  (info.configurar ? $("codigo") : $("usuario")).focus({preventScroll: true});
})();
}

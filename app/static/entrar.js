"use strict";
{
const $ = id => document.getElementById(id);
const post = async (url, body) => {
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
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
function entrarAlSistema() {
  Ondas.repetir();
  document.documentElement.classList.add("con-ondas");
  const o = $("ondas"); o.classList.remove("fuera");
  $("ondasTexto").textContent = "Entrando…";
  setTimeout(() => location.replace("/"), matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 650);
}

// ---------- iniciar sesión ----------
$("fEntrar").addEventListener("submit", async e => {
  e.preventDefault();
  $("eEntrar").hidden = true;
  const usuario = $("usuario").value.trim(), clave = $("clave").value;
  if (!usuario || !clave) { error("eEntrar", "Escribe tu usuario y tu contraseña."); (usuario ? $("clave") : $("usuario")).focus(); return; }
  ocupado($("bEntrar"), true, "Entrando…");
  try { await post("/api/sesion", {usuario, clave, recordar: $("recordar").checked}); entrarAlSistema(); }
  catch (err) { ocupado($("bEntrar"), false, "Entrar"); error("eEntrar", err.message); $("clave").select(); }
});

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
  try { await post("/api/inicial", d); entrarAlSistema(); }
  catch (err) { ocupado($("bInicial"), false, "Crear cuenta y entrar"); error("eInicial", err.message); }
});

// ---------- arranque ----------
(async () => {
  const q = new URLSearchParams(location.search);
  let info = {configurar: false, proveedores: []};
  try { info = await (await fetch("/api/inicial")).json(); }
  catch { error("eEntrar", "No se pudo conectar con el servidor. Revisa que esté encendido."); }
  if (info.configurar) { $("fEntrar").hidden = true; $("fInicial").hidden = false; }
  if (info.proveedores.length) {
    $("prov").innerHTML = info.proveedores.map(p =>
      `<a class="btn grande" href="/auth/${encodeURIComponent(p.id)}">${LOGOS[p.id] || ""}Entrar con tu cuenta de ${p.nombre}</a>`).join("");
    $("prov").hidden = $("separa").hidden = false;
    $("subEntrar").textContent = "Usa la cuenta de tu organización o tu usuario del sistema.";
  }
  if (q.get("error")) error("eEntrar", q.get("error"));
  await Ondas.ocultar(1500);
  (info.configurar ? $("codigo") : $("usuario")).focus({preventScroll: true});
})();
}

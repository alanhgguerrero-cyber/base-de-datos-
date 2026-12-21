"use strict";
/* Arrastrar (o abrir) un Excel/CSV descargado para continuar con esa tabla.
   Uso:  Importar.iniciar({tablaActual: () => ({id, nombre}) | null, alTerminar: res => …})
         Importar.abrir(archivo)                                                        */
(function () {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const css = `
  .imp-zona{position:fixed;inset:10px;z-index:200;border:3px dashed var(--pri,var(--verde,#0b7a75));border-radius:22px;display:grid;place-items:center;
    background:color-mix(in srgb,var(--sup,#fff) 88%,transparent);color:var(--tinta,#111);font:600 22px/1.4 inherit;text-align:center;pointer-events:none;animation:impA .2s both}
  .imp-zona small{display:block;font-weight:400;font-size:15px;color:var(--mut,#666);margin-top:6px}
  .imp-zona i{display:block;font-style:normal;font-size:46px;line-height:1;margin-bottom:10px}
  @keyframes impA{from{opacity:0;transform:scale(.98)}}
  .imp-d{border:0;border-radius:18px;padding:0;width:min(560px,94vw);background:var(--sup,#fff);color:var(--tinta,#111);box-shadow:0 24px 60px rgba(0,0,0,.35)}
  .imp-d::backdrop{background:rgba(4,15,18,.5)}
  .imp-d .c{padding:22px 24px;display:grid;gap:14px;font-size:15px}
  .imp-d h2{margin:0;font-size:21px}
  .imp-d .mut{color:var(--mut,#666);margin:0}
  .imp-d .chips{display:flex;flex-wrap:wrap;gap:6px}
  .imp-d .chips span{font-size:12.5px;padding:2px 9px;border-radius:99px;background:color-mix(in srgb,var(--pri,var(--verde,#0b7a75)) 14%,transparent);color:var(--tinta,#111)}
  .imp-d .cifras{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
  .imp-d .cifras div{border:1px solid var(--linea,#ddd);border-radius:12px;padding:10px 12px}
  .imp-d .cifras b{display:block;font-size:26px;line-height:1.1}
  .imp-d .op{display:flex;gap:12px;align-items:flex-start;border:1.5px solid var(--linea,#ddd);border-radius:14px;padding:12px 14px;cursor:pointer}
  .imp-d .op:has(input:checked){border-color:var(--pri,var(--verde,#0b7a75));background:color-mix(in srgb,var(--pri,var(--verde,#0b7a75)) 8%,transparent)}
  .imp-d .op input[type=radio]{margin-top:3px;accent-color:var(--pri,var(--verde,#0b7a75));width:18px;height:18px}
  .imp-d .op b{display:block}
  .imp-d .op input[type=text]{margin-top:8px;width:100%;padding:8px 10px;border:1px solid var(--linea,#ccc);border-radius:8px;background:var(--sup,#fff);color:inherit;font:inherit}
  .imp-d .pie{display:flex;justify-content:flex-end;gap:10px;flex-wrap:wrap}
  .imp-d button{font:inherit;font-weight:600;min-height:42px;padding:0 18px;border-radius:10px;border:1px solid var(--linea,#ccc);background:var(--sup,#fff);color:inherit;cursor:pointer}
  .imp-d button.p{background:var(--pri,var(--verde,#0b7a75));border-color:transparent;color:var(--sobre-pri,var(--sobre,#fff))}
  .imp-d button:disabled{opacity:.55;cursor:wait}
  .imp-d .aviso{background:color-mix(in srgb,#f59e0b 15%,transparent);border-radius:10px;padding:10px 12px;font-size:14px}
  .imp-d .error{background:color-mix(in srgb,#e5484d 15%,transparent);border-radius:10px;padding:10px 12px}
  .imp-d details summary{cursor:pointer}
  .imp-d .gira{display:inline-block;width:16px;height:16px;border:2.5px solid currentColor;border-right-color:transparent;border-radius:50%;animation:impG .7s linear infinite;vertical-align:-3px;margin-right:8px}
  @keyframes impG{to{transform:rotate(360deg)}}`;
  document.head.insertAdjacentHTML("beforeend", `<style>${css}</style>`);

  let opciones = {tablaActual: () => null, alTerminar: () => {}};
  const d = document.createElement("dialog");
  d.className = "imp-d";
  document.body.append(d);

  async function subir(archivo, q) {
    const r = await fetch("/api/importar?" + new URLSearchParams(q), {method: "POST", body: archivo, headers: {"Content-Type": "application/octet-stream"}});
    if (r.status === 401) { location.href = "index.html"; throw new Error("Tu sesión terminó."); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || j.detail || "No se pudo leer el archivo.");
    return j;
  }

  async function abrir(archivo) {
    if (!archivo) return;
    if (!/\.(xlsx|xlsm|csv|tsv|txt)$/i.test(archivo.name)) { mostrarError(`«${archivo.name}» no es un Excel (.xlsx) ni un CSV.`); return; }
    if (archivo.size > 10 * 1024 * 1024) { mostrarError("El archivo pesa más de 10 MB."); return; }
    d.innerHTML = `<div class="c"><h2>Continuar con un archivo</h2><p class="mut"><span class="gira"></span>Leyendo «${esc(archivo.name)}»…</p></div>`;
    if (!d.open) d.showModal();
    let v;
    try { v = await subir(archivo, {nombre: archivo.name, modo: "vista"}); }
    catch (e) { mostrarError(e.message); return; }
    const actual = opciones.tablaActual();
    const ops = [];
    if (v.tabla_existente) ops.push(["continuar", v.tabla_existente.id, `Continuar con la tabla «${v.tabla_existente.nombre}»`, "Actualiza las filas que cambiaste en el archivo y agrega las nuevas a esa tabla."]);
    if (actual && (!v.tabla_existente || actual.id !== v.tabla_existente.id)) ops.push(["continuar", actual.id, `Agregar a la tabla abierta «${actual.nombre}»`, v.existentes ? "Las filas que ya existían se actualizan donde están; las nuevas van a esta tabla." : "Todas las filas entran como reportes nuevos en esta tabla."]);
    ops.push(["nueva", "", "Crear una tabla nueva", "Todas las filas entran como reportes nuevos, en una tabla aparte."]);
    d.innerHTML = `<form class="c" method="dialog">
      <h2>Continuar con un archivo</h2>
      <p class="mut">«${esc(v.archivo)}» · hoja «${esc(v.hoja)}»</p>
      <div class="chips" title="Columnas que reconocí">${v.columnas.map(c => `<span>${esc(c)}</span>`).join("")}</div>
      <div class="cifras"><div><b>${v.filas}</b>filas con mensaje</div><div><b>${v.existentes}</b>ya están en el sistema</div><div><b>${v.nuevas}</b>son nuevas</div></div>
      ${v.fuera_de_catalogo.length ? `<div class="aviso"><details><summary>${v.fuera_de_catalogo.length} valores no están en las listas; la IA los decidirá.</summary><ul>${v.fuera_de_catalogo.map(x => `<li>${esc(x)}</li>`).join("")}</ul></details></div>` : ""}
      ${ops.map(([modo, tid, t, ayuda], i) => `<label class="op"><input type="radio" name="op" value="${i}" ${i === 0 ? "checked" : ""}>
        <span><b>${esc(t)}</b><span class="mut">${esc(ayuda)}</span>${modo === "nueva" ? `<input type="text" id="impNombre" value="${esc(v.nombre_sugerido + " (importada)")}" aria-label="Nombre de la tabla nueva">` : ""}</span></label>`).join("")}
      <div class="pie"><button value="cancel" formnovalidate>Cancelar</button><button class="p" id="impOk" value="ok">Importar</button></div></form>`;
    d.querySelector("form").addEventListener("submit", async e => {
      if (e.submitter?.value !== "ok") return;
      e.preventDefault();
      const [modo, tid] = ops[+d.querySelector("input[name=op]:checked").value];
      const b = d.querySelector("#impOk"); b.disabled = true; b.innerHTML = `<span class="gira"></span>Importando…`;
      try {
        const res = await subir(archivo, {nombre: archivo.name, modo, ...(tid ? {tabla_id: tid} : {}), nombre_tabla: d.querySelector("#impNombre")?.value || ""});
        d.innerHTML = `<form class="c" method="dialog"><h2>Listo</h2>
          <p>En la tabla <b>«${esc(res.tabla.nombre)}»</b>: ${res.agregados} ${res.agregados === 1 ? "fila agregada" : "filas agregadas"}, ${res.actualizados} ${res.actualizados === 1 ? "actualizada" : "actualizadas"} y ${res.sin_cambios} sin cambios.</p>
          ${res.errores.length ? `<div class="aviso"><details open><summary>${res.errores.length} no se pudieron aplicar</summary><ul>${res.errores.slice(0, 15).map(x => `<li>Fila ${x.fila}: ${esc(x.error)}</li>`).join("")}</ul></details></div>` : ""}
          <div class="pie"><button class="p" value="ok">Ver la tabla</button></div></form>`;
        d.addEventListener("close", () => opciones.alTerminar(res), {once: true});
      } catch (err) { mostrarError(err.message); }
    });
  }

  function mostrarError(msg) {
    d.innerHTML = `<form class="c" method="dialog"><h2>No se pudo abrir el archivo</h2><div class="error">${esc(msg)}</div>
      <p class="mut">Sirven los Excel que descarga este sistema y cualquier tabla con una columna «Mensaje».</p><div class="pie"><button class="p">Entendido</button></div></form>`;
    if (!d.open) d.showModal();
  }

  // ---------- zona para soltar ----------
  let zona = null, profundidad = 0;
  const conArchivos = e => [...(e.dataTransfer?.types || [])].includes("Files");
  addEventListener("dragenter", e => {
    if (!conArchivos(e)) return;
    e.preventDefault(); profundidad++;
    if (!zona) {
      zona = document.createElement("div"); zona.className = "imp-zona";
      zona.innerHTML = `<div><i>⇪</i>Suelta tu Excel o CSV aquí<small>para continuar con esa tabla</small></div>`;
      document.body.append(zona);
    }
  });
  addEventListener("dragover", e => { if (conArchivos(e)) e.preventDefault(); });
  addEventListener("dragleave", e => { if (conArchivos(e) && --profundidad <= 0) { zona?.remove(); zona = null; profundidad = 0; } });
  addEventListener("drop", e => {
    if (!conArchivos(e)) return;
    e.preventDefault(); zona?.remove(); zona = null; profundidad = 0;
    abrir(e.dataTransfer.files[0]);
  });

  window.Importar = {iniciar: o => { opciones = {...opciones, ...o}; }, abrir};
})();

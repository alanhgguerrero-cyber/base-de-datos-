"use strict";
/* Contraseñas y verificación en dos pasos. Lo usan la pantalla de entrada y «Mi cuenta». */
window.Seguro = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const llano = t => String(t).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const MIN = 10;
  /** Estimación sencilla para guiar mientras se escribe; quien decide es el servidor. */
  function medir(clave, nombre = "") {
    const t = llano(clave), distintas = new Set(t).size, palabras = clave.trim().split(/[\s\-_.]+/).filter(p => p.length > 2).length;
    if (!clave) return [0, "Usa una frase corta que recuerdes, por ejemplo tres palabras."];
    if (clave.length < MIN) return [1, `Faltan ${MIN - clave.length} ${MIN - clave.length === 1 ? "carácter" : "caracteres"}.`];
    if (distintas < 5 || /^\d+$/.test(t)) return [1, "Es fácil de adivinar. Prueba con tres palabras."];
    if (llano(nombre).split(/\s+/).some(p => p.length > 3 && t.includes(p) && t.replace(p, "").length < 6)) return [1, "No uses tu nombre."];
    return clave.length >= 14 || palabras >= 3 ? [3, "Buena contraseña."] : [2, "Aceptable. Más larga es mejor."];
  }
  function medidor(campo, salida, nombre = () => "") {
    const pinta = () => { const [n, t] = medir(campo.value, nombre()); salida.className = "medidor n" + n; salida.innerHTML = `<span class="pista"><i></i><i></i><i></i></span><span>${esc(t)}</span>`; };
    campo.addEventListener("input", pinta); pinta();
  }
  async function copiar(t) { try { await navigator.clipboard.writeText(t); return true; } catch { return false; } }

  function codigos(caja, lista, listo) {
    caja.innerHTML = `<div class="dp"><h3>Guarda estos códigos</h3>
      <p class="mut">Si pierdes el teléfono, cada uno sirve una vez para entrar. Guárdalos fuera de este equipo: en papel o en tu gestor de contraseñas. No se vuelven a mostrar.</p>
      <div class="dp-codigos">${lista.map(c => `<code>${esc(c)}</code>`).join("")}</div>
      <div class="acciones"><button type="button" class="btn sec" data-copiar>Copiar</button><button type="button" class="btn sec" data-bajar>Guardar archivo</button><button type="button" class="btn pri" data-listo>Ya los guardé</button></div></div>`;
    const texto = "Códigos de respaldo de Reportes (cada uno sirve una vez)\n\n" + lista.join("\n") + "\n";
    caja.querySelector("[data-copiar]").onclick = async e => { const b = e.currentTarget; b.textContent = await copiar(texto) ? "Copiados" : "No se pudo copiar"; };
    caja.querySelector("[data-bajar]").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([texto], {type: "text/plain"})); a.download = "codigos-de-respaldo.txt"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
    caja.querySelector("[data-listo]").onclick = listo;
  }

  /** Activa los dos pasos dentro de `caja`. `pedir(url, cuerpo)` llama al servidor; `clave` evita volver a pedirla si se acaba de escribir. */
  function activar(caja, {pedir, listo, clave = null, sinClave = false, cancelar = null}) {
    const falla = m => { const e = caja.querySelector(".error"); e.textContent = m; e.hidden = false; };
    const otra = cancelar ? `<button type="button" class="btn texto" data-no>Cancelar</button>` : "";
    async function llave(c) {
      const d = await pedir("/api/yo/dos-pasos", {clave: c});
      caja.innerHTML = `<form class="dp" novalidate><h3>1. Agrega la cuenta a tu aplicación</h3>
        <p class="mut">En tu teléfono abre <b>Google Authenticator</b> o <b>Microsoft Authenticator</b> (son gratis), toca «+» y escanea este código.</p>
        <div class="dp-qr">${d.qr}<div><p class="mut">¿Estás en el teléfono?</p><a class="btn sec chico" href="${esc(d.uri)}">Abrir mi aplicación</a>
          <p class="mut">O escribe esta clave a mano:</p><code class="dp-llave">${esc(d.llave.match(/.{1,4}/g).join(" "))}</code></div></div>
        <h3>2. Escribe el código que aparece</h3><div class="error" role="alert" hidden></div>
        <input class="entrada codigo" inputmode="numeric" maxlength="7" autocomplete="one-time-code" aria-label="Código de 6 dígitos" placeholder="000000">
        <div class="acciones"><button class="btn pri">Activar</button>${otra}</div></form>`;
      const f = caja.querySelector("form"), i = f.querySelector("input");
      i.focus({preventScroll: true});
      f.onsubmit = async e => {
        e.preventDefault(); const b = f.querySelector(".btn.pri"); b.disabled = true;
        try { codigos(caja, (await pedir("/api/yo/dos-pasos/activar", {pendiente: d.pendiente, codigo: i.value})).codigos, listo); caja.scrollIntoView({block: "nearest"}); }
        catch (err) { falla(err.message); b.disabled = false; i.select(); }
      };
      f.querySelector("[data-no]")?.addEventListener("click", cancelar);
    }
    function preguntar(msg) {
      caja.innerHTML = `<form class="dp" novalidate><div class="error" role="alert" hidden></div><div class="campo"><label for="dpClave">Confirma tu contraseña</label><input class="entrada" id="dpClave" type="password" autocomplete="current-password"></div>
        <div class="acciones"><button class="btn pri">Continuar</button>${otra}</div></form>`;
      if (msg) falla(msg);
      const f = caja.querySelector("form"); f.querySelector("input").focus({preventScroll: true});
      f.onsubmit = async e => { e.preventDefault(); try { await llave(f.querySelector("input").value); } catch (err) { falla(err.message); } };
      f.querySelector("[data-no]")?.addEventListener("click", cancelar);
    }
    return clave || sinClave ? llave(clave || "").catch(e => preguntar(e.message)) : preguntar();
  }
  return {medir, medidor, activar, codigos, copiar};
})();

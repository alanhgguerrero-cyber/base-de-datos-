/* Tema (claro / oscuro / automático) y pantalla de ondas. Va en <head> para que no parpadee. */
(function () {
  var d = document.documentElement, t = "auto", m = window.matchMedia("(prefers-color-scheme: dark)");
  try { t = localStorage.getItem("rep.tema") || "auto"; } catch (e) {}
  function aplicar() {
    d.dataset.tema = (t === "oscuro" || (t === "auto" && m.matches)) ? "oscuro" : "claro";
    d.dataset.pref = t;
    var c = document.querySelector('meta[name="theme-color"]');
    if (c) c.content = d.dataset.tema === "oscuro" ? "#071316" : "#0b7a75";
  }
  aplicar();
  if (m.addEventListener) m.addEventListener("change", function () { if (t === "auto") aplicar(); });
  window.Tema = {
    get: function () { return t; },
    set: function (v) {
      t = v; try { localStorage.setItem("rep.tema", v); } catch (e) {}
      d.classList.add("cambiando-tema"); aplicar();
      setTimeout(function () { d.classList.remove("cambiando-tema"); }, 450);
    }
  };
  // La animación de ondas se muestra al entrar al servidor (una vez por sesión del navegador)
  var visto = "1";
  try { visto = sessionStorage.getItem("rep.ondas"); } catch (e) {}
  if (visto !== "visto") d.classList.add("con-ondas");
  window.Ondas = {
    ocultar: function (minimo) {
      var el = document.getElementById("ondas");
      if (!el || !d.classList.contains("con-ondas")) return Promise.resolve();
      var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      var espera = quieto ? 0 : Math.max(0, (minimo || 0) - performance.now());
      return new Promise(function (ok) {
        setTimeout(function () {
          el.classList.add("fuera");
          try { sessionStorage.setItem("rep.ondas", "visto"); } catch (e) {}
          setTimeout(function () { d.classList.remove("con-ondas"); ok(); }, quieto ? 0 : 700);
        }, espera);
      });
    },
    repetir: function () { try { sessionStorage.removeItem("rep.ondas"); } catch (e) {} }
  };
})();

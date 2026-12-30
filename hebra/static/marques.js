/* Marques sense botiga (v0.9). Un sol fitxer propi (la CSP no deixa scripts en línia):
   - Activar: el número de peça proposat segueix el model triat.
   - Gravar l'etiqueta buida amb Web NFC (Chrome a Android); si no n'hi ha, es mostra l'enllaç per copiar.
   - Pàgina de la peça: quins blocs mira la clienta (es compta quan un bloc es veu un segon o s'obre). */
(function () {
  "use strict";

  var model = document.getElementById("tria-model");
  var numero = document.getElementById("numero");
  if (model && numero) {
    model.addEventListener("change", function () {
      var opt = model.options[model.selectedIndex];
      if (opt && opt.getAttribute("data-seguent")) numero.value = opt.getAttribute("data-seguent");
    });
  }

  var grava = document.getElementById("grava");
  if (grava) {
    var url = grava.getAttribute("data-url");
    var boto = document.getElementById("boto-grava");
    var estat = document.getElementById("estat-grava");
    if ("NDEFReader" in window && boto) {
      boto.hidden = false;
      boto.addEventListener("click", function () {
        estat.textContent = "Acosta el mòbil a l'etiqueta…";
        var lector = new window.NDEFReader();
        lector.write({ records: [{ recordType: "url", data: url }] }).then(function () {
          estat.textContent = "Fet! L'etiqueta ja porta l'enllaç d'aquesta peça.";
          var sense = document.getElementById("sense-webnfc");
          if (sense) sense.hidden = true;
        }).catch(function (e) {
          estat.textContent = "No s'ha pogut gravar (" + (e && e.name ? e.name : "error") + "). Torna-ho a provar o fes servir l'enllaç de sota.";
        });
      });
    }
  }

  document.querySelectorAll("[data-copia]").forEach(function (b) {
    b.addEventListener("click", function () {
      var text = b.getAttribute("data-copia");
      if (navigator.clipboard) {
        navigator.clipboard.writeText(text).then(function () { b.textContent = "Copiat"; });
      }
    });
  });

  var pagina = document.getElementById("pagina");
  if (pagina && navigator.sendBeacon) {
    var token = pagina.getAttribute("data-token");
    var visita = pagina.getAttribute("data-v");
    var enviats = {};
    var envia = function (bloc) {
      if (!bloc || enviats[bloc]) return;
      enviats[bloc] = 1;
      var dades = new URLSearchParams();
      dades.set("v", visita);
      dades.set("bloc", bloc);
      navigator.sendBeacon("/t/" + encodeURIComponent(token) + "/bloc", dades);
    };
    var blocs = document.querySelectorAll("[data-bloc]");
    blocs.forEach(function (el) {
      if (el.tagName === "DETAILS") {
        el.addEventListener("toggle", function () { if (el.open) envia(el.getAttribute("data-bloc")); });
      }
    });
    if ("IntersectionObserver" in window) {
      var temps = {};
      var obs = new IntersectionObserver(function (entrades) {
        entrades.forEach(function (e) {
          var bloc = e.target.getAttribute("data-bloc");
          if (e.target.tagName === "DETAILS") return;
          if (e.isIntersecting) {
            temps[bloc] = setTimeout(function () { envia(bloc); obs.unobserve(e.target); }, 1000);
          } else if (temps[bloc]) {
            clearTimeout(temps[bloc]);
          }
        });
      }, { threshold: 0.6 });
      blocs.forEach(function (el) { obs.observe(el); });
    }
  }
})();

(function () {
    "use strict";

    var PREFIJO = "borrador=";
    var MAX = 2000;

    var area = document.getElementById("id_contenido");
    var panel = document.getElementById("borrador-panel");
    if (!area || !panel) {
        return;
    }
    var form = area.form;
    var vista = document.getElementById("borrador-vista");
    var estado = document.getElementById("borrador-estado");
    var error = document.getElementById("borrador-error");
    var aviso = document.getElementById("borrador-aviso");
    var btnReemplazar = document.getElementById("borrador-reemplazar");
    var contador = document.getElementById("borrador-contador");
    var btnEnlace = document.getElementById("borrador-enlace-boton");
    var btnDescartar = document.getElementById("borrador-descartar");
    var bloqueEnlace = document.getElementById("borrador-enlace-bloque");
    var campoEnlace = document.getElementById("borrador-enlace");

    var pendiente = null; // borrador del enlace a la espera de confirmacion

    // El navegador envia los saltos del textarea como CRLF y Python len()
    // cuenta code points; por eso el cliente normaliza a CRLF y cuenta code
    // points (Array.from), no unidades UTF-16 (.length), para coincidir con
    // la validacion max_length=2000 del servidor.
    function longitud(valor) {
        return Array.from(valor.replace(/\r\n|\r|\n/g, "\r\n")).length;
    }

    function mostrarError(texto) {
        error.textContent = texto;
        error.hidden = !texto;
    }

    function mensaje(texto) {
        estado.textContent = texto;
    }

    function quitarFragmento() {
        if (location.hash) {
            history.replaceState(null, "", location.pathname + location.search);
        }
    }

    function validar() {
        var valor = area.value;
        var n = longitud(valor);
        if (n > MAX) {
            return "El comentario tiene " + n + " caracteres y el máximo es " + MAX + ". No se ha recortado: edítalo antes de publicar.";
        }
        if (valor.trim() === "") {
            return "Escribe un comentario que no esté vacío ni contenga solo espacios.";
        }
        return "";
    }

    // CT-03: por defecto (valor ausente o distinto de "off") se pinta como
    // texto. Solo el perfil debil ("off") interpreta HTML.
    function pintar(valor) {
        if (document.body.dataset.ct03 === "off") {
            vista.innerHTML = valor;
        } else {
            vista.textContent = valor;
        }
    }

    function actualizar() {
        var valor = area.value;
        var n = longitud(valor);
        // Se valida el maximo ANTES de pintar: si excede, la vista queda vacia.
        pintar(n > MAX ? "" : valor);
        contador.textContent = n + " / " + MAX;
        var visible = valor !== "";
        vista.hidden = !visible || n > MAX;
        contador.hidden = !visible;
        btnEnlace.hidden = !visible;
        btnDescartar.hidden = !(visible || location.hash !== "" || pendiente !== null);
        var tipo = error.dataset.tipo;
        if (n > MAX) {
            mostrarError("El comentario supera el máximo de " + MAX + " caracteres (" + n + "). No se recorta; edítalo antes de publicar.");
            error.dataset.tipo = "limite";
        } else if (tipo === "limite" || tipo === "validacion") {
            mostrarError("");
            error.dataset.tipo = "";
        }
    }

    function cargar(texto) {
        area.value = texto;
        pendiente = null;
        aviso.hidden = true;
        actualizar();
        mensaje("Borrador cargado desde el enlace. Revísalo y publícalo con el botón del formulario.");
    }

    function leerFragmento() {
        var hash = location.hash;
        if (hash.charAt(0) === "#") {
            hash = hash.slice(1);
        }
        if (hash.indexOf(PREFIJO) !== 0) {
            return;
        }
        if (error.dataset.tipo === "enlace") {
            mostrarError("");
            error.dataset.tipo = "";
        }
        var crudo = hash.slice(PREFIJO.length);
        var texto;
        try {
            texto = decodeURIComponent(crudo);
        } catch (e) {
            mostrarError("El enlace del borrador está mal formado y no se ha cargado nada. Puedes descartarlo.");
            error.dataset.tipo = "enlace";
            btnDescartar.hidden = false;
            return;
        }
        if (area.value !== "") {
            pendiente = texto;
            aviso.hidden = false;
            btnDescartar.hidden = false;
            mensaje("El comentario ya tiene texto; no se ha sobrescrito.");
            actualizar();
            return;
        }
        cargar(texto);
    }

    area.addEventListener("input", actualizar);

    btnReemplazar.addEventListener("click", function () {
        if (pendiente !== null) {
            cargar(pendiente);
        }
    });

    btnDescartar.addEventListener("click", function () {
        area.value = "";
        pendiente = null;
        aviso.hidden = true;
        mostrarError("");
        error.dataset.tipo = "";
        bloqueEnlace.hidden = true;
        campoEnlace.value = "";
        quitarFragmento();
        actualizar();
        mensaje("Borrador descartado.");
    });

    btnEnlace.addEventListener("click", function () {
        var enlace = location.origin + location.pathname + "#" + PREFIJO + encodeURIComponent(area.value);
        campoEnlace.value = enlace;
        bloqueEnlace.hidden = false;
        mensaje("Enlace generado.");
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(enlace).then(function () {
                mensaje("Enlace generado y copiado al portapapeles.");
            }, function () {
                mensaje("Enlace generado. No se pudo copiar automáticamente; cópialo del campo.");
            });
        } else {
            mensaje("Enlace generado. Cópialo del campo.");
        }
    });

    form.addEventListener("submit", function (evento) {
        var problema = validar();
        if (problema) {
            evento.preventDefault();
            mostrarError(problema);
            error.dataset.tipo = "validacion";
            return;
        }
        quitarFragmento();
    });

    window.addEventListener("hashchange", function () {
        leerFragmento();
        actualizar();
    });

    leerFragmento();
    actualizar();
})();

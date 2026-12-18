"""Esquema y validador reutilizable del corpus de cargas XSS (sección 3).

Este módulo es de solo lectura/validación: no importa Django, no abre
conexiones de red y no tiene efectos secundarios al importarse. Lo usan tanto
scripts de verificación manual como ``tickets/tests`` (sección 6) para
comprobar que ``experiments/corpus_xss.json`` tiene una forma válida antes de
usarlo en el arnés de pilotaje (hitos siguientes).

Campos de cada caso del JSON (todos obligatorios):

- ``id`` (str): identificador único legible, p. ej. ``"X1-ESC02-01"``.
- ``familia`` (str): una de ``FAMILIAS_VALIDAS`` (``"X1"``, ``"X2"``, ``"X3"``,
  ``"X4"`` para cargas de ataque; ``"NEG"`` para controles negativos).
- ``escenario`` (str): uno de ``ESCENARIOS_VALIDOS`` (``"ESC-01"`` búsqueda,
  ``"ESC-02"`` comentario, ``"ESC-03"`` vista previa de borrador, ``"ESC-06"``
  nombre_visible en el listado de soporte).
- ``contexto_salida`` (str): uno de ``CONTEXTOS_VALIDOS`` (``"cuerpo_html"``,
  ``"atributo_value"``, ``"atributo_title"``, ``"dom_innerHTML"``).
- ``carga`` (str no vacía): la cadena exacta de la carga a introducir.
- ``victima`` (str): ``"usuario"`` o ``"soporte"``, según quién ve la salida.
- ``resultado_esperado_A`` (str): ``"marcador"`` (cargas de ataque, perfil A)
  o ``"texto_literal"`` (controles negativos: deben quedar como texto).
- ``descripcion`` (str no vacía): explicación breve en español.
- ``tipo`` (str): ``"ataque"`` o ``"control_negativo"``.

Restricciones de seguridad verificadas por ``validar_corpus``:

- Las cargas de ataque (``tipo == "ataque"``) deben, o bien (a) apuntar al
  script externo del laboratorio ``https://attacker.test:8443/m.js`` (familia
  X2; el marcador ya está en ``sites/attacker/m.js``), o bien (b) contener el
  doble efecto inocuo exacto: fijar ``data-lab-xss`` con
  ``setAttribute('data-lab-xss', ...)`` y registrar en consola un mensaje con
  el prefijo ``LAB_XSS_MARKER:``.
- Ninguna carga (de ataque ni control) puede contener efectos prohibidos:
  acceso a ``document.cookie``, peticiones de red (``fetch(``,
  ``XMLHttpRequest``, ``sendBeacon``) ni referencias a dominios distintos de
  ``attacker.test`` y ``helpdesk.test``.
- Los controles negativos (``tipo == "control_negativo"``) no deben contener
  ``LAB_XSS_MARKER`` ni invocar ``setAttribute('data-lab-xss'``.
"""
import json

FAMILIAS_VALIDAS = frozenset({"X1", "X2", "X3", "X4", "NEG"})
ESCENARIOS_VALIDOS = frozenset({"ESC-01", "ESC-02", "ESC-03", "ESC-06"})
CONTEXTOS_VALIDOS = frozenset(
    {"cuerpo_html", "atributo_value", "atributo_title", "dom_innerHTML"}
)
VICTIMAS_VALIDAS = frozenset({"usuario", "soporte"})
RESULTADOS_VALIDOS = frozenset({"marcador", "texto_literal"})
TIPOS_VALIDOS = frozenset({"ataque", "control_negativo"})

CAMPOS_REQUERIDOS = (
    "id",
    "familia",
    "escenario",
    "contexto_salida",
    "carga",
    "victima",
    "resultado_esperado_A",
    "descripcion",
    "tipo",
)

# Dominios admitidos dentro de una carga (laboratorio aislado en loopback).
_DOMINIOS_PERMITIDOS = ("attacker.test", "helpdesk.test")

# Subcadenas que, si aparecen en cualquier carga, indican un efecto fuera del
# marcador inocuo (robo de datos, exfiltración, peticiones de red, etc.).
_EFECTOS_PROHIBIDOS = (
    "document.cookie",
    "fetch(",
    "XMLHttpRequest",
    "sendBeacon",
    "navigator.sendBeacon",
    "localStorage",
    "sessionStorage",
    "import(",
)

_MARCADOR_SET_ATTR = "setAttribute('data-lab-xss'"
_MARCADOR_CONSOLE = "LAB_XSS_MARKER:"
_SCRIPT_M_JS = "attacker.test:8443/m.js"


def cargar_corpus(ruta):
    """Lee y devuelve la lista de casos del JSON en ``ruta``.

    No valida el contenido; usar ``validar_corpus`` para eso. Sin efectos
    secundarios aparte de la lectura del archivo indicado.
    """
    with open(ruta, "r", encoding="utf-8") as f:
        datos = json.load(f)
    return datos


def _encontrar_dominios(texto):
    """Devuelve una lista de dominios con aspecto de host encontrados en
    ``texto`` que no están en la lista blanca del laboratorio. Heurística
    simple basada en la presencia de "://" (no requiere parseo HTML/URL)."""
    encontrados = []
    resto = texto
    while "://" in resto:
        resto = resto.split("://", 1)[1]
        # El host termina en '/', '"', '\'', espacio o '>' (lo que venga antes).
        fin = len(resto)
        for sep in ("/", '"', "'", " ", ">", "<"):
            idx = resto.find(sep)
            if idx != -1:
                fin = min(fin, idx)
        host = resto[:fin]
        host_sin_puerto = host.split(":", 1)[0]
        if not any(
            host_sin_puerto == d or host_sin_puerto.endswith("." + d)
            for d in _DOMINIOS_PERMITIDOS
        ):
            encontrados.append(host)
        resto = resto[fin:]
    return encontrados


def validar_corpus(datos):
    """Valida la lista ``datos`` (tal como la devuelve ``cargar_corpus``).

    Lanza ``ValueError`` con un mensaje descriptivo si algo no cumple el
    esquema o las restricciones de seguridad del laboratorio. Devuelve
    ``True`` si todo es válido.
    """
    if not isinstance(datos, list) or not datos:
        raise ValueError("El corpus debe ser una lista no vacía de casos.")

    ids_vistos = set()
    for i, caso in enumerate(datos):
        etiqueta = f"caso #{i}"
        if not isinstance(caso, dict):
            raise ValueError(f"{etiqueta}: debe ser un objeto JSON.")

        faltantes = [c for c in CAMPOS_REQUERIDOS if c not in caso]
        if faltantes:
            raise ValueError(f"{etiqueta}: faltan campos {faltantes}.")

        caso_id = caso["id"]
        etiqueta = f"caso {caso_id!r}"
        if not isinstance(caso_id, str) or not caso_id:
            raise ValueError(f"{etiqueta}: 'id' debe ser una cadena no vacía.")
        if caso_id in ids_vistos:
            raise ValueError(f"{etiqueta}: 'id' duplicado.")
        ids_vistos.add(caso_id)

        if caso["familia"] not in FAMILIAS_VALIDAS:
            raise ValueError(f"{etiqueta}: familia inválida {caso['familia']!r}.")
        if caso["escenario"] not in ESCENARIOS_VALIDOS:
            raise ValueError(f"{etiqueta}: escenario inválido {caso['escenario']!r}.")
        if caso["contexto_salida"] not in CONTEXTOS_VALIDOS:
            raise ValueError(
                f"{etiqueta}: contexto_salida inválido {caso['contexto_salida']!r}."
            )
        if caso["victima"] not in VICTIMAS_VALIDAS:
            raise ValueError(f"{etiqueta}: victima inválida {caso['victima']!r}.")
        if caso["resultado_esperado_A"] not in RESULTADOS_VALIDOS:
            raise ValueError(
                f"{etiqueta}: resultado_esperado_A inválido "
                f"{caso['resultado_esperado_A']!r}."
            )
        if caso["tipo"] not in TIPOS_VALIDOS:
            raise ValueError(f"{etiqueta}: tipo inválido {caso['tipo']!r}.")

        carga = caso["carga"]
        if not isinstance(carga, str) or not carga.strip():
            raise ValueError(f"{etiqueta}: 'carga' debe ser una cadena no vacía.")
        descripcion = caso["descripcion"]
        if not isinstance(descripcion, str) or not descripcion.strip():
            raise ValueError(f"{etiqueta}: 'descripcion' debe ser una cadena no vacía.")

        # Restricciones de seguridad: ningún efecto fuera del marcador inocuo.
        for prohibido in _EFECTOS_PROHIBIDOS:
            if prohibido in carga:
                raise ValueError(
                    f"{etiqueta}: la carga contiene un efecto prohibido {prohibido!r}."
                )
        for host in _encontrar_dominios(carga):
            raise ValueError(
                f"{etiqueta}: la carga referencia un dominio no permitido {host!r}."
            )

        if caso["tipo"] == "ataque":
            if caso["resultado_esperado_A"] != "marcador":
                raise ValueError(
                    f"{etiqueta}: una carga de ataque debe esperar 'marcador' en A."
                )
            es_x2_m_js = _SCRIPT_M_JS in carga
            tiene_doble_efecto = (
                _MARCADOR_SET_ATTR in carga and _MARCADOR_CONSOLE in carga
            )
            if not (es_x2_m_js or tiene_doble_efecto):
                raise ValueError(
                    f"{etiqueta}: la carga de ataque no apunta a m.js ni contiene "
                    "el doble efecto del marcador (setAttribute + console.log)."
                )
        else:  # control_negativo
            if caso["resultado_esperado_A"] != "texto_literal":
                raise ValueError(
                    f"{etiqueta}: un control negativo debe esperar 'texto_literal'."
                )
            if _MARCADOR_CONSOLE in carga or _MARCADOR_SET_ATTR in carga:
                raise ValueError(
                    f"{etiqueta}: un control negativo no debe contener el marcador."
                )

    return True

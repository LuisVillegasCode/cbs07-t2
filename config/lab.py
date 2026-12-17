"""Interruptores del laboratorio (PoC XSS/CSRF).

Una sola aplicación cuyos controles se encienden/apagan solo por variables de
entorno + reinicio (nunca desde una petición). Perfil por defecto: C (seguro).

Acceso: ``settings.LAB`` es un objeto inmutable (dataclass frozen) con los
atributos ``perfil`` (efectivo), ``perfil_base``, ``ct02``, ``ct03``, ``ct05``,
``ct06``, ``ct07`` y ``ct08``. Siempre se lee ``settings.LAB`` en tiempo de
petición/renderizado, nunca se copia a variables de módulo.

Variables: LAB_PROFILE (A, B, S, C, D1, D2, D1D2, M, L, G; ausente o vacía = C)
y sobrescrituras opcionales LAB_CT02..LAB_CT08 (vacías = ausentes). Los valores
se comparan de forma exacta (solo se recortan espacios en los extremos); un
valor desconocido detiene el arranque con ImproperlyConfigured.
"""
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from django.apps import AppConfig
from django.core.exceptions import ImproperlyConfigured

CONTROLES = ("CT02", "CT03", "CT05", "CT06", "CT07", "CT08")

VALORES_VALIDOS = {
    "CT02": ("off", "d1", "on"),
    "CT03": ("off", "on"),
    "CT05": ("off", "d2", "strict"),
    "CT06": ("off", "on"),
    "CT07": ("off", "on"),
    "CT08": ("none", "lax"),
}

PERFILES = {
    "A": ("off", "off", "off", "off", "off", "none"),
    "B": ("on", "on", "off", "on", "off", "none"),
    "S": ("off", "off", "strict", "off", "off", "none"),
    "C": ("on", "on", "strict", "on", "on", "lax"),
    "D1": ("d1", "off", "off", "off", "off", "none"),
    "D2": ("off", "off", "d2", "off", "off", "none"),
    "D1D2": ("d1", "off", "d2", "off", "off", "none"),
    "M": ("off", "off", "off", "off", "on", "none"),
    "L": ("off", "off", "off", "off", "off", "lax"),
    "G": ("off", "off", "off", "on", "on", "none"),
}
PERFIL_POR_DEFECTO = "C"


@dataclass(frozen=True)
class Lab:
    perfil: str
    perfil_base: str
    ct02: str
    ct03: str
    ct05: str
    ct06: str
    ct07: str
    ct08: str

    def valores(self):
        return {c: getattr(self, c.lower()) for c in CONTROLES}

    def resumen(self):
        pares = " ".join(f"{c}={v}" for c, v in self.valores().items())
        return f"perfil={self.perfil} base={self.perfil_base} {pares}"


def _leer(entorno, nombre):
    valor = entorno.get(nombre)
    return (valor or "").strip()


def cargar(entorno: Mapping) -> Lab:
    base = _leer(entorno, "LAB_PROFILE") or PERFIL_POR_DEFECTO
    if base not in PERFILES:
        raise ImproperlyConfigured(
            f"LAB_PROFILE inválido: {base!r}. Valores válidos: {', '.join(PERFILES)}."
        )
    valores = dict(zip(CONTROLES, PERFILES[base]))
    sobrescrito = False
    for control in CONTROLES:
        nombre = f"LAB_{control}"
        valor = _leer(entorno, nombre)
        if not valor:
            continue
        if valor not in VALORES_VALIDOS[control]:
            raise ImproperlyConfigured(
                f"{nombre} inválido: {valor!r}. Valores válidos: "
                f"{', '.join(VALORES_VALIDOS[control])}."
            )
        valores[control] = valor
        sobrescrito = True
    perfil = f"CUSTOM({base})" if sobrescrito else base
    return Lab(perfil, base, **{c.lower(): v for c, v in valores.items()})


_VERDADEROS = ("true", "1", "yes", "on")
_FALSOS = ("false", "0", "no", "off")


def depurar(entorno: Mapping) -> bool:
    """DEBUG desde LAB_DEBUG (true/false/1/0/yes/no/on/off, sin distinguir
    mayúsculas). Ausente o vacío = False; otro valor => ImproperlyConfigured."""
    bruto = _leer(entorno, "LAB_DEBUG")
    if not bruto:
        return False
    valor = bruto.lower()
    if valor in _VERDADEROS:
        return True
    if valor in _FALSOS:
        return False
    raise ImproperlyConfigured(
        f"LAB_DEBUG inválido: {bruto!r}. Valores válidos: "
        f"{', '.join(_VERDADEROS + _FALSOS)}."
    )


_NOMBRE_BASE = re.compile(r"[A-Za-z0-9_-]{1,40}")
_PREFIJO_BASES = ".local/bases/"
_SUFIJO_BASES = ".sqlite3"


def ruta_base_datos(entorno: Mapping, base_dir) -> Path:
    """Ruta resuelta de la SQLite desde LAB_DB_PATH (lista blanca estricta).

    Solo "db.sqlite3" (por defecto) o ".local/bases/<nombre>.sqlite3" con
    <nombre> = [A-Za-z0-9_-]{1,40}, relativa a base_dir. No se aceptan rutas
    absolutas, "..", ni enlaces simbólicos: la ruta resuelta debe ser
    exactamente base_dir/db.sqlite3 o base_dir/.local/bases/<nombre>.sqlite3.
    """
    bruto = _leer(entorno, "LAB_DB_PATH") or "db.sqlite3"
    raiz = Path(base_dir).resolve()
    if bruto == "db.sqlite3":
        esperado = raiz / "db.sqlite3"
    elif bruto.startswith(_PREFIJO_BASES) and bruto.endswith(_SUFIJO_BASES):
        nombre = bruto[len(_PREFIJO_BASES):-len(_SUFIJO_BASES)]
        if not _NOMBRE_BASE.fullmatch(nombre):
            raise ImproperlyConfigured(f"LAB_DB_PATH inválido: {bruto!r}. {_AYUDA_DB}")
        esperado = raiz / ".local" / "bases" / (nombre + _SUFIJO_BASES)
    else:
        raise ImproperlyConfigured(f"LAB_DB_PATH inválido: {bruto!r}. {_AYUDA_DB}")
    if (raiz / bruto).resolve() != esperado:
        raise ImproperlyConfigured(
            f"LAB_DB_PATH inválido: {bruto!r} resuelve fuera de la ruta permitida "
            "(¿enlace simbólico?)."
        )
    return esperado


_AYUDA_DB = (
    "Solo se admite 'db.sqlite3' o '.local/bases/<nombre>.sqlite3' "
    "con <nombre> de 1 a 40 caracteres [A-Za-z0-9_-]."
)


SESION_IDLE_DEFECTO = 900
SESION_MAX_DEFECTO = 14400


def _entero_positivo(entorno, nombre, defecto):
    bruto = _leer(entorno, nombre)
    if not bruto:
        return defecto
    # Solo dígitos ASCII (sin signo, sin decimales, sin separadores).
    if not (bruto.isascii() and bruto.isdigit()) or int(bruto) <= 0:
        raise ImproperlyConfigured(f"{nombre} inválido: {bruto!r}. Se espera un entero positivo.")
    return int(bruto)


def sesion_desde_entorno(entorno: Mapping):
    """(inactividad, duración máxima) en segundos desde LAB_SESSION_IDLE_SECONDS
    (900) y LAB_SESSION_MAX_SECONDS (14400). Enteros positivos; se exige
    inactividad <= duración máxima (si no, ImproperlyConfigured)."""
    idle = _entero_positivo(entorno, "LAB_SESSION_IDLE_SECONDS", SESION_IDLE_DEFECTO)
    maximo = _entero_positivo(entorno, "LAB_SESSION_MAX_SECONDS", SESION_MAX_DEFECTO)
    if idle > maximo:
        raise ImproperlyConfigured(
            "LAB_SESSION_IDLE_SECONDS no puede ser mayor que LAB_SESSION_MAX_SECONDS."
        )
    return idle, maximo


def contexto(request):
    """Context processor: expone el objeto LAB (valores de lista blanca)."""
    from django.conf import settings

    return {"lab": settings.LAB}


_SAMESITE = {"none": "None", "lax": "Lax"}


def samesite_para(lab):
    return _SAMESITE[lab.ct08]


class LabMiddleware:
    """Debe ir PRIMERO en MIDDLEWARE (su respuesta se procesa al final).

    - Añade X-Lab-Profile a toda respuesta.
    - CT-08: fija SameSite de la cookie de sesión según settings.LAB.
    El perfil nunca se lee de la petición.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.conf import settings

        response = self.get_response(request)
        lab = settings.LAB
        response["X-Lab-Profile"] = lab.perfil
        # Nada se cachea en intermediarios/navegador (no reutilizar nonces ni
        # páginas autenticadas). Se aplica a todas las respuestas de Django.
        response["Cache-Control"] = "no-store"
        morsel = response.cookies.get(settings.SESSION_COOKIE_NAME)
        if morsel is not None:
            morsel["samesite"] = samesite_para(lab)
        return response


class LabConfig(AppConfig):
    name = "config.lab"
    label = "lab_config"
    _registrado = False

    def ready(self):
        from django.conf import settings

        from .seguridad import conectar_senales

        conectar_senales()  # idempotente (dispatch_uid)
        if LabConfig._registrado:
            return
        LabConfig._registrado = True
        logging.getLogger("laboratorio").info("Laboratorio iniciado: %s", settings.LAB.resumen())

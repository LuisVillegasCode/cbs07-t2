"""Registro de eventos de seguridad: UNA línea JSON por evento (logger "seguridad").

Nunca se registran cookies, tokens CSRF, claves de sesión, nonces, contraseñas
ni cuerpos de petición. Todo valor procedente de la petición se sanea (sin
caracteres de control) y se trunca a 300 caracteres. Un fallo al registrar nunca
rompe la petición.
"""
import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from django.conf import settings

logger = logging.getLogger("seguridad")

MAX = 300
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_CASO = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_RESERVADOS = frozenset({
    "ts", "evento", "perfil", "metodo", "ruta", "estado_http", "usuario", "rol",
    "origin", "referer_origen", "sec_fetch_site", "sec_fetch_mode",
    "sec_fetch_dest", "caso",
})


def limpiar(valor, maximo=MAX):
    """Quita caracteres de control y trunca; None se conserva."""
    if valor is None:
        return None
    return _CONTROL.sub("", str(valor))[:maximo]


def sanear(valor):
    """Sanea un dato extra: texto limpio y truncado; listas elemento a elemento."""
    if valor is None or isinstance(valor, (bool, int, float)):
        return valor
    if isinstance(valor, (list, tuple, set, frozenset)):
        return [sanear(v) for v in valor]
    return limpiar(valor)


def solo_origen(valor):
    """esquema://host[:puerto] de una URL, o None (nunca ruta ni query)."""
    if not valor:
        return None
    try:
        partes = urlsplit(valor.strip())
        if not partes.scheme or not partes.netloc:
            return None
        host = partes.hostname or ""
        puerto = partes.port
        netloc = host if puerto is None else f"{host}:{puerto}"
        if ":" in host:
            netloc = f"[{host}]" + ("" if puerto is None else f":{puerto}")
        return limpiar(f"{partes.scheme}://{netloc}")
    except ValueError:
        return None


def _usuario_y_rol(request):
    usuario = getattr(request, "user", None) if request is not None else None
    if usuario is None or not getattr(usuario, "is_authenticated", False):
        return "anonimo", "anonimo"
    rol = "usuario"
    try:
        if usuario.groups.filter(name="Soporte").exists():
            rol = "soporte"
    except Exception:
        pass
    return limpiar(usuario.get_username()), rol


def registrar_evento(request, evento, estado_http=None, **datos):
    """Emite un evento. ``request`` puede ser None (señales sin petición)."""
    try:
        cab = request.headers if request is not None else {}
        usuario, rol = _usuario_y_rol(request)
        caso = cab.get("X-Lab-Case")
        registro = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "evento": limpiar(evento),
            "perfil": settings.LAB.perfil,
            "metodo": limpiar(getattr(request, "method", None)),
            "ruta": limpiar(getattr(request, "path", None)),
            "estado_http": estado_http,
            "usuario": usuario,
            "rol": rol,
            "origin": solo_origen(cab.get("Origin")),
            "referer_origen": solo_origen(cab.get("Referer")),
            "sec_fetch_site": limpiar(cab.get("Sec-Fetch-Site")),
            "sec_fetch_mode": limpiar(cab.get("Sec-Fetch-Mode")),
            "sec_fetch_dest": limpiar(cab.get("Sec-Fetch-Dest")),
            "caso": caso if caso and _CASO.match(caso) else None,
        }
        for clave, valor in datos.items():
            if clave in _RESERVADOS:
                continue
            registro[limpiar(clave)] = sanear(valor)
        logger.info(json.dumps(registro, ensure_ascii=False))
    except Exception:
        pass


def registrar_csp_report(request, estado_http=204, **campos):
    """Helper para la sección 5 (receptor de informes CSP): evento csp_report.
    Pasar solo campos ya seleccionados (nunca el cuerpo completo)."""
    registrar_evento(request, "csp_report", estado_http, **campos)


# --- Receptores de señales de autenticación (conectados en LabConfig.ready) ---

def _al_iniciar_sesion(sender, request=None, user=None, **kwargs):
    registrar_evento(request, "login_ok", None)


def _al_fallar_login(sender, credentials=None, request=None, **kwargs):
    # La señal entrega credentials con los campos sensibles ya enmascarados;
    # aun así solo se toma el nombre de usuario, nunca el diccionario.
    try:
        from django.contrib.auth import get_user_model

        campo = get_user_model().USERNAME_FIELD
        intentado = (credentials or {}).get(campo)
    except Exception:
        intentado = None
    registrar_evento(request, "login_fallido", None, username_intentado=intentado)


def _al_cerrar_sesion(sender, request=None, user=None, **kwargs):
    # La expiración ya registra sesion_expirada: no duplicar como logout.
    if request is not None and getattr(request, "_sesion_expirada", False):
        return
    registrar_evento(request, "logout", None)


def conectar_senales():
    from django.contrib.auth.signals import (
        user_logged_in, user_logged_out, user_login_failed,
    )

    user_logged_in.connect(_al_iniciar_sesion, dispatch_uid="config.seguridad.login_ok")
    user_login_failed.connect(_al_fallar_login, dispatch_uid="config.seguridad.login_fallido")
    user_logged_out.connect(_al_cerrar_sesion, dispatch_uid="config.seguridad.logout")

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
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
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
    usuario = getattr(request, "user", None)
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
    try:
        cab = request.headers
        usuario, rol = _usuario_y_rol(request)
        caso = cab.get("X-Lab-Case")
        registro = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "evento": limpiar(evento),
            "perfil": settings.LAB.perfil,
            "metodo": limpiar(request.method),
            "ruta": limpiar(request.path),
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
            registro[clave] = limpiar(valor) if isinstance(valor, str) else valor
        logger.info(json.dumps(registro, ensure_ascii=False))
    except Exception:
        pass

"""Condiciones comunes de sesión: inactividad máxima y duración absoluta.

Se apoya en las sesiones de Django (almacén de base de datos, cookie firmada
por identificador opaco). Solo añade dos marcas de tiempo del SERVIDOR en la
sesión (nunca relojes ni campos del cliente):

- ``sesion_autenticacion``: instante de login (receptor de ``user_logged_in``;
  ``login()`` de Django ya rota la clave de sesión). No se modifica después.
- ``sesion_actividad``: instante de la última solicitud vigente.

Semántica (enteros en segundos de época; límites con ``>=``):
- expira si ahora - autenticación >= SESION_DURACION_MAXIMA (4 h), aunque haya
  actividad reciente; la actividad NO reinicia este máximo;
- expira si ahora - actividad >= SESION_INACTIVIDAD_MAXIMA (15 min);
- sesión autenticada sin marcas válidas (o con marcas en el futuro respecto a
  la autenticación) se trata como inválida y exige nueva autenticación.
"""
from django.apps import AppConfig
from django.contrib.auth.signals import user_logged_in
from django.conf import settings
from django.utils import timezone

CLAVE_AUTENTICACION = "sesion_autenticacion"
CLAVE_ACTIVIDAD = "sesion_actividad"


def _ahora():
    return int(timezone.now().timestamp())


def registrar_autenticacion(sender, request, user, **kwargs):
    ahora = _ahora()
    request.session[CLAVE_AUTENTICACION] = ahora
    request.session[CLAVE_ACTIVIDAD] = ahora


class SesionConfig(AppConfig):
    """Registrada en INSTALLED_APPS para conectar el receptor al arrancar
    (también antes de la primera petición, p. ej. Client.force_login)."""
    name = "config.sesion"
    label = "sesion_condiciones"

    def ready(self):
        user_logged_in.connect(
            registrar_autenticacion, dispatch_uid="config.sesion.registrar_autenticacion"
        )


def _entero(valor):
    return valor if type(valor) is int else None


class LimitesSesionMiddleware:
    """Aplica inactividad y duración máxima a usuarios autenticados.

    Debe ir justo después de AuthenticationMiddleware. Cuenta como actividad
    toda solicitud de un usuario autenticado y vigente que llegue a este
    middleware (vistas de la app, login/logout, /salud/, admin). Los estáticos
    servidos por runserver no pasan por aquí. Si la sesión no es vigente se
    hace logout() (flush) y se redirige al login para cualquier método, sin
    ejecutar la vista: no hay consultas ni modificaciones.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            ahora = _ahora()
            sesion = request.session
            inicio = _entero(sesion.get(CLAVE_AUTENTICACION))
            actividad = _entero(sesion.get(CLAVE_ACTIVIDAD))
            valida = (
                inicio is not None
                and actividad is not None
                and inicio <= ahora
                and inicio <= actividad <= ahora
                and ahora - inicio < settings.SESION_DURACION_MAXIMA
                and ahora - actividad < settings.SESION_INACTIVIDAD_MAXIMA
            )
            if not valida:
                from django.contrib.auth import logout

                from .seguridad import registrar_evento
                from django.contrib.auth.views import redirect_to_login

                if inicio is None or actividad is None or inicio > ahora or not inicio <= actividad <= ahora:
                    motivo = "sin_marcas"
                elif ahora - inicio >= settings.SESION_DURACION_MAXIMA:
                    motivo = "duracion_maxima"
                else:
                    motivo = "inactividad"
                registrar_evento(request, "sesion_expirada", 302, motivo=motivo)
                request._sesion_expirada = True  # evita registrar además "logout"
                logout(request)
                if request.path == "/csp-report/":
                    # El navegador puede adjuntar una cookie caducada al enviar
                    # informes CSP: la sesión se invalida igualmente, pero no se
                    # redirige (el endpoint es anónimo y devuelve 204/4xx).
                    return self.get_response(request)
                if request.method in ("GET", "HEAD"):
                    return redirect_to_login(request.get_full_path())
                # Métodos no seguros: sin next (la ruta del POST no admite GET).
                return redirect_to_login("", redirect_field_name=None)
            sesion[CLAVE_ACTIVIDAD] = ahora
        return self.get_response(request)

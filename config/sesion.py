"""Condiciones comunes de sesión: inactividad máxima y duración absoluta.

Se apoya en las sesiones de Django (almacén de base de datos, cookie firmada
por identificador opaco). Solo añade dos marcas de tiempo del SERVIDOR en la
sesión (nunca relojes ni campos del cliente):

- ``sesion_autenticacion``: instante de login (receptor de ``user_logged_in``;
  ``login()`` de Django ya rota la clave de sesión). No se modifica después.
- ``sesion_actividad``: instante de la última solicitud vigente.

Semántica (enteros en segundos de época; límites con ``>=``):
- expira si ahora - autenticación >= SESION_DURACION_MAXIMA (14400 s = 4 h por defecto), aunque haya
  actividad reciente; la actividad NO reinicia este máximo;
- expira si ahora - actividad >= SESION_INACTIVIDAD_MAXIMA (900 s por defecto);
  además Django caduca la sesión en servidor con SESSION_COOKIE_AGE = inactividad;
- motivos de ``sesion_expirada``: ``vida_maxima`` (marca de autenticación, sesión
  aún viva), ``inactividad`` (marca de actividad, sesión aún viva),
  ``inactividad_o_invalida`` (la sesión ya no existe en el almacén) y ``sin_marcas``;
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
    """Aplica inactividad y duración máxima. Va justo después de AuthenticationMiddleware.

    Reparto de decisiones:
    - Inactividad: la decide primero Django (SESSION_COOKIE_AGE = inactividad,
      expire_date renovada en cada petición). Al caducar, la petición llega como
      anónima con la cookie aún presente y la sesión cargada vacía: se registra
      ``sesion_expirada`` con motivo ``inactividad_o_invalida`` (no se distingue de
      una cookie inválida/forjada/de logout). SessionMiddleware borra la cookie en
      esa respuesta, así que no se repite. Si el método no es GET/HEAD se redirige
      al login SIN next; GET/HEAD siguen su flujo (login_required añade next).
    - Defensa en profundidad (sesión viva en servidor): si el middleware detecta
      ahora - actividad >= inactividad (motivo ``inactividad``), ahora - autenticación
      >= vida máxima (``vida_maxima``, la actividad no la reinicia) o marcas
      ausentes/incoherentes (``sin_marcas``), hace logout (flush) y redirige.
    - /csp-report/ nunca redirige (el navegador adjunta cookies caducadas); la
      sesión se invalida igualmente.
    Las vistas nunca se ejecutan con efectos para una sesión expirada. Los límites
    se leen de settings en cada petición.
    """

    RUTA_CSP = "/csp-report/"

    def __init__(self, get_response):
        self.get_response = get_response

    def _al_login(self, request):
        from django.contrib.auth.views import redirect_to_login

        if request.method in ("GET", "HEAD"):
            return redirect_to_login(request.get_full_path())
        # Métodos no seguros: sin next (la ruta del POST no admite GET).
        return redirect_to_login("", redirect_field_name=None)

    def __call__(self, request):
        from .seguridad import registrar_evento

        if request.user.is_authenticated:
            ahora = _ahora()
            sesion = request.session
            inicio = _entero(sesion.get(CLAVE_AUTENTICACION))
            actividad = _entero(sesion.get(CLAVE_ACTIVIDAD))
            if inicio is None or actividad is None or inicio > ahora or not inicio <= actividad <= ahora:
                motivo = "sin_marcas"
            elif ahora - inicio >= settings.SESION_DURACION_MAXIMA:
                motivo = "vida_maxima"
            elif ahora - actividad >= settings.SESION_INACTIVIDAD_MAXIMA:
                motivo = "inactividad"
            else:
                motivo = None
            if motivo is not None:
                from django.contrib.auth import logout

                registrar_evento(request, "sesion_expirada", 302, motivo=motivo)
                request._sesion_expirada = True  # evita registrar además "logout"
                logout(request)
                if request.path == self.RUTA_CSP:
                    return self.get_response(request)
                return self._al_login(request)
            sesion[CLAVE_ACTIVIDAD] = ahora
        elif request.COOKIES.get(settings.SESSION_COOKIE_NAME) and request.session.is_empty():
            # Cookie no vacía, anónimo y sesión inexistente en el almacén.
            redirigir = request.path != self.RUTA_CSP and request.method not in ("GET", "HEAD")
            registrar_evento(request, "sesion_expirada", 302 if redirigir else None,
                             motivo="inactividad_o_invalida")
            if redirigir:
                return self._al_login(request)
        return self.get_response(request)

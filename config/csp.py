"""CSP de laboratorio (CT-05) sobre django-csp 4.0.

Se subclasifica ``csp.middleware.CSPMiddleware`` y se sobrescribe
``process_request`` (fuerza el nonce en strict) y ``process_response``. No se
usa ``get_policy_parts``/``build_policy`` de django-csp porque este ordena las
directivas con un ``set`` (orden no determinista) y mueve ``report-uri`` al
final; aquí la cadena debe ser exacta. Se reutiliza su mecanismo de nonce
(``request.csp_nonce``, ``_make_nonce``): un nonce por petición, el mismo para
la cabecera y para todos los ``{{ request.csp_nonce }}`` de la plantilla.
La política se decide con settings.LAB.ct05 en cada petición. Siempre modo
bloqueo (nunca Report-Only). No se necesita CONTENT_SECURITY_POLICY en settings
(sin ella los checks de django-csp no fallan y su build_policy no se usa).
"""
from django.conf import settings

from csp.middleware import CheckableLazyObject, CSPMiddleware

HEADER = "Content-Security-Policy"

POLITICA_D2 = "default-src 'self'; script-src 'self' https:; report-uri /csp-report/"

_STRICT = (
    "default-src 'self'; script-src 'nonce-{nonce}' 'strict-dynamic'; "
    "object-src 'none'; base-uri 'none'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; form-action 'self'; report-uri /csp-report/; "
    "report-to csp-endpoint"
)


def politica_strict(nonce):
    return _STRICT.format(nonce=nonce)


class LabCSPMiddleware(CSPMiddleware):
    def process_request(self, request):
        super().process_request(request)
        if settings.LAB.ct05 == "strict":
            # Genera el nonce ya (str() evalúa el objeto perezoso) para que la
            # cabecera lo lleve aunque la página no tenga scripts.
            str(request.csp_nonce)

    def process_response(self, request, response):
        modo = settings.LAB.ct05
        if modo == "strict" and HEADER not in response:
            response[HEADER] = politica_strict(self._make_nonce(request))
            response["Reporting-Endpoints"] = (
                f'csp-endpoint="{request.build_absolute_uri("/csp-report/")}"'
            )
        elif modo == "d2" and HEADER not in response:
            response[HEADER] = POLITICA_D2
        # Tras escribir la cabecera, acceder al nonce falla (como en django-csp).
        if getattr(request, "_csp_nonce", None) is None:
            request.csp_nonce = CheckableLazyObject(self._csp_nonce_post_response)
        return response

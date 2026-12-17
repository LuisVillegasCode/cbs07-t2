"""Política CSRF de laboratorio (CT-06 y CT-07), reutilizable por vista.

Uso: ``@aplicar_politica`` sobre la vista interna (que conserva su propio
``login_required`` y permisos; la política no sustituye la autorización).
Solo se aplica a vistas concretas (FL-04 estado; FL-05 perfil la reutilizará).
El resto de POST conserva siempre CsrfViewMiddleware.

Orden de decisión (settings.LAB se lee en cada petición):
1. Solo POST (GET/HEAD/otros => 405, nunca cambian estado).
2. CT-07 on: Sec-Fetch-Site same-origin => sigue; cross-site/same-site => 403 y
   evento fetch_metadata_reject; ausente u otro valor (incl. "none") => no
   concluyente, se exige la comprobación CSRF completa aunque CT-06 esté off.
3. CT-06 on (o respaldo) => vista interna envuelta con csrf_protect (token de
   sesión + Origin/Referer). CsrfViewMiddleware.process_view omite la vista
   externa por csrf_exempt SIN marcar request.csrf_processing_done, así que
   csrf_protect de la interna sí comprueba.
4. CT-06 off sin respaldo => sin comprobación CSRF.
"""
from functools import wraps

from django.conf import settings
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_POST

from .seguridad import registrar_evento


def fallo_csrf(request, reason=""):
    """CSRF_FAILURE_VIEW: registra csrf_reject con el motivo de Django."""
    registrar_evento(request, "csrf_reject", 403, motivo=reason)
    return render(request, "tickets/rechazo_csrf.html", status=403)


def aplicar_politica(vista_interna):
    protegida = csrf_protect(vista_interna)

    @csrf_exempt
    @require_POST
    @wraps(vista_interna)
    def externa(request, *args, **kwargs):
        lab = settings.LAB
        exigir_csrf = lab.ct06 == "on"
        if lab.ct07 == "on":
            sitio = request.headers.get("Sec-Fetch-Site")
            if sitio in ("cross-site", "same-site"):
                registrar_evento(request, "fetch_metadata_reject", 403)
                return HttpResponseForbidden("Solicitud rechazada.")
            if sitio != "same-origin":
                exigir_csrf = True
        if exigir_csrf:
            return protegida(request, *args, **kwargs)
        return vista_interna(request, *args, **kwargs)

    return externa

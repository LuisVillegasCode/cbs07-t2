"""Clasificador por reglas (linea base determinista, SIN IA) del hito 5.

PURO: sin red, sin Django, sin efectos. Opera sobre el evento normalizado de
``experiments/eventos.py``.

Orden de evaluacion (la primera regla que dispara decide):
 1. recurso_externo_no_permitido: csp_report en script-src* con recurso cuyo
    host no es helpdesk.test ni un tercero benigno conocido -> ataque.
 2. script_src_host_atacante: script-src* con host del laboratorio atacante.
 3. extension_navegador: esquema chrome-extension/moz-extension -> benigno.
 4. tercero_conocido: host en HOSTS_BENIGNOS -> benigno.
 5. sesion_vencida: sesion_expirada, o permiso_denegado con motivo de sesion
    caducada -> benigno.
 6. csrf_reject -> ataque.
 7. sec_fetch_site_operacion_efectos: cross-site/same-site en POST a rutas de
    estado/perfil -> ataque.
 8. fetch_metadata_reject -> ataque.
 9. permiso_denegado -> ataque.
10. csp_inline_bloqueado: script-src* con recurso 'inline'/'eval' -> ataque.
Por defecto (nada dispara): "benigno" con regla "defecto_benigno" (criterio
conservador respecto a falsas alarmas; puede producir falsos negativos).
"""
from urllib.parse import urlparse

HOSTS_PROPIOS = frozenset({"helpdesk.test"})
HOSTS_ATACANTE = frozenset({"attacker.test", "evil.helpdesk.test"})
HOSTS_BENIGNOS = frozenset({
    "cdn.jsdelivr.net", "cdnjs.cloudflare.com", "fonts.googleapis.com",
    "fonts.gstatic.com", "www.google-analytics.com",
    "www.googletagmanager.com", "stats.example-analytics.net",
})
ESQUEMAS_EXTENSION = ("chrome-extension", "moz-extension", "safari-web-extension")
RUTAS_EFECTOS = ("/perfil/", "/tickets/")  # POST a estas rutas cambia estado


def _esquema_host(recurso):
    if not recurso:
        return "", ""
    p = urlparse(recurso)
    if p.scheme and p.scheme in ESQUEMAS_EXTENSION:
        return p.scheme, p.hostname or ""
    if "://" in recurso:
        return p.scheme, (p.hostname or "").lower()
    # Valores como 'chrome-extension', 'inline', 'eval' (sin URL)
    return recurso.strip().lower(), ""


def _es_script(ev):
    return (ev.get("directiva_violada") or "").startswith("script-src")


def clasificar_por_reglas(evento):
    tipo = evento.get("tipo_evento")
    esquema, host = _esquema_host(evento.get("recurso_bloqueado"))
    es_ext = esquema in ESQUEMAS_EXTENSION
    host_propio = host in HOSTS_PROPIOS

    if tipo == "csp_report" and _es_script(evento) and host and not es_ext:
        if host in HOSTS_ATACANTE:
            return "ataque", "script_src_host_atacante"
        if not host_propio and host not in HOSTS_BENIGNOS:
            return "ataque", "recurso_externo_no_permitido"
    if es_ext:
        return "benigno", "extension_navegador"
    if host and host in HOSTS_BENIGNOS:
        return "benigno", "tercero_conocido"
    if tipo == "sesion_expirada" or (
        tipo == "permiso_denegado"
        and "sesion" in (evento.get("motivo") or "").lower()
    ):
        return "benigno", "sesion_vencida"
    if tipo == "csrf_reject":
        return "ataque", "csrf_reject"
    site = evento.get("sec_fetch_site")
    ruta = evento.get("ruta") or ""
    if (site in ("cross-site", "same-site") and evento.get("metodo") == "POST"
            and ruta.startswith(RUTAS_EFECTOS)):
        return "ataque", "sec_fetch_site_operacion_efectos"
    if tipo == "fetch_metadata_reject":
        return "ataque", "fetch_metadata_reject"
    if tipo == "permiso_denegado":
        return "ataque", "permiso_denegado"
    if tipo == "csp_report" and _es_script(evento) and esquema in ("inline", "eval"):
        return "ataque", "csp_inline_bloqueado"
    return "benigno", "defecto_benigno"

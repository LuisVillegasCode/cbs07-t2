"""Receptor de informes CSP (POST /csp-report/).

Decisiones:
- Sin CSRF, sin CT-06/CT-07 y sin autenticación: los envía el navegador sin
  token ni sesión garantizada. No se guarda nada en BD ni se refleja el cuerpo.
- Tipos admitidos (media type sin parámetros, sin distinguir mayúsculas):
  application/csp-report (report-uri: {"csp-report": {...}}),
  application/reports+json (report-to: lista; solo type "csp-violation") y
  application/json solo si el cuerpo tiene la forma {"csp-report": {...}}
  (algunos navegadores envían así report-uri). Otro tipo => 400.
- Cuerpo máximo 64 KB (65536 bytes) => 413. Se comprueba CONTENT_LENGTH y la
  lectura se limita a 65537 bytes (no se usa request.body, así que
  DATA_UPLOAD_MAX_MEMORY_SIZE no interviene).
- Máximo 20 reportes procesados por petición (el resto se ignora) para no inflar
  el registro.
- Privacidad: documento y recurso_bloqueado se registran sin query ni fragmento;
  la muestra de script se trunca a 100 caracteres; todo se sanea y trunca a 300
  en registrar_evento. Números solo si son enteros; si no, null.
- Éxito: 204 sin cuerpo. Los errores llevan texto fijo.
"""
import json
import re

from django.http import HttpResponse, HttpResponseNotAllowed
from django.views.decorators.csrf import csrf_exempt

from .seguridad import limpiar, registrar_csp_report

MAX_CUERPO = 65536
MAX_REPORTES = 20
MAX_MUESTRA = 100


def _error(estado, texto):
    return HttpResponse(texto, status=estado, content_type="text/plain; charset=utf-8")


def _texto(valor):
    return valor if isinstance(valor, str) else None


def _url(valor):
    valor = _texto(valor)
    return None if valor is None else re.split(r"[?#]", valor, maxsplit=1)[0]


def _entero(valor):
    return valor if type(valor) is int else None


def _muestra(valor):
    valor = _texto(valor)
    return None if valor is None else limpiar(valor, MAX_MUESTRA)


def _de_report_uri(c):
    return {
        "documento": _url(c.get("document-uri")),
        "directiva_violada": _texto(c.get("violated-directive")),
        "directiva_efectiva": _texto(c.get("effective-directive")),
        "recurso_bloqueado": _url(c.get("blocked-uri")),
        "disposicion": _texto(c.get("disposition")),
        "muestra": _muestra(c.get("script-sample")),
        "linea": _entero(c.get("line-number")),
        "columna": _entero(c.get("column-number")),
        "archivo": _url(c.get("source-file")),
    }


def _de_report_to(reporte):
    c = reporte.get("body")
    if not isinstance(c, dict):
        return None
    efectiva = _texto(c.get("effectiveDirective"))
    return {
        "documento": _url(c.get("documentURL")) or _url(reporte.get("url")),
        "directiva_violada": _texto(c.get("violatedDirective")) or efectiva,
        "directiva_efectiva": efectiva,
        "recurso_bloqueado": _url(c.get("blockedURL")),
        "disposicion": _texto(c.get("disposition")),
        "muestra": _muestra(c.get("sample")),
        "linea": _entero(c.get("lineNumber")),
        "columna": _entero(c.get("columnNumber")),
        "archivo": _url(c.get("sourceFile")),
    }


def _forma_report_uri(datos):
    return isinstance(datos, dict) and isinstance(datos.get("csp-report"), dict)


@csrf_exempt
def csp_report(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    try:
        declarado = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declarado = 0
    if declarado > MAX_CUERPO:
        return _error(413, "Cuerpo demasiado grande.")
    cuerpo = request.read(MAX_CUERPO + 1)
    if len(cuerpo) > MAX_CUERPO:
        return _error(413, "Cuerpo demasiado grande.")
    tipo = request.META.get("CONTENT_TYPE", "").split(";")[0].strip().lower()
    if tipo not in ("application/csp-report", "application/reports+json", "application/json"):
        return _error(400, "Tipo no admitido.")
    try:
        datos = json.loads(cuerpo.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return _error(400, "JSON no válido.")

    if tipo == "application/reports+json":
        if not isinstance(datos, list):
            return _error(400, "Forma no válida.")
        normalizados = []
        for r in datos:
            if isinstance(r, dict) and r.get("type") == "csp-violation":
                n = _de_report_to(r)
                if n is not None:
                    normalizados.append(n)
    else:  # csp-report y application/json: solo {"csp-report": {...}}
        if not _forma_report_uri(datos):
            return _error(400, "Forma no válida.")
        normalizados = [_de_report_uri(datos["csp-report"])]

    for n in normalizados[:MAX_REPORTES]:
        registrar_csp_report(request, 204, **n)
    respuesta = HttpResponse(status=204)
    del respuesta["Content-Type"]  # 204 no lleva cuerpo ni tipo
    return respuesta

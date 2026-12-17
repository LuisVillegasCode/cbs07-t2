from django import template
from django.conf import settings
from django.utils.html import conditional_escape
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def lab_out(valor):
    """CT-02: salida según settings.LAB.ct02 (leído en cada llamada).

    on: escape completo; d1: escapa solo & < > (no comillas), débil por diseño;
    off: sin transformación (débil por diseño). Desconocido: escape completo.
    """
    if valor is None:
        return ""
    modo = settings.LAB.ct02
    if modo == "off":
        return mark_safe(str(valor))
    if modo == "d1":
        texto = str(valor).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return mark_safe(texto)
    return conditional_escape(valor)

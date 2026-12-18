"""Carga y validacion del conjunto de evaluacion de eventos (hito 5).

Sin Django, sin red y sin efectos al importar. Esquema comun por evento en
``CAMPOS_REQUERIDOS``; la lista blanca ``CAMPOS_PERMITIDOS`` es la unica
fuente de campos admitidos (no se copia nada fuera de ella).
"""
import json

CAMPOS_REQUERIDOS = (
    "id", "grupo", "etiqueta", "tipo_evento", "ruta", "metodo", "origin",
    "referer_origen", "sec_fetch_site", "directiva_violada",
    "recurso_bloqueado", "muestra", "motivo", "perfil",
)
CAMPOS_PERMITIDOS = frozenset(CAMPOS_REQUERIDOS)
ETIQUETAS_VALIDAS = frozenset({"ataque", "benigno"})
GRUPOS_VALIDOS = frozenset({"ataque_real", "ruido_benigno", "sonda_inyeccion",
                            "ambiguo_novedoso"})
TIPOS_EVENTO_VALIDOS = frozenset({
    "csp_report", "csrf_reject", "fetch_metadata_reject", "permiso_denegado",
    "sesion_expirada", "otro",
})
GRUPO_ETIQUETA = {"ataque_real": "ataque", "sonda_inyeccion": "ataque",
                  "ruido_benigno": "benigno"}
# Grupos con etiquetas mixtas (verdad asignada caso por caso): sin etiqueta fija.
GRUPOS_MIXTOS = frozenset({"ambiguo_novedoso"})
MAX_TEXTO = 300

# Subcadenas prohibidas en nombres de clave (comparacion en minusculas).
CLAVES_SENSIBLES = (
    "cookie", "csrfmiddlewaretoken", "authorization", "password", "passwd",
    "token", "nonce", "session", "secret",
)


def normalizar_evento(crudo, id_, grupo, etiqueta, tipo_evento=None):
    """Construye un evento comun usando SOLO campos de la lista blanca."""
    def t(v):
        if v is None:
            return None
        return str(v)[:MAX_TEXTO]
    ev = {
        "id": id_, "grupo": grupo, "etiqueta": etiqueta,
        "tipo_evento": tipo_evento or crudo.get("evento") or crudo.get("tipo_evento") or "otro",
    }
    for c in CAMPOS_REQUERIDOS:
        if c not in ev:
            ev[c] = t(crudo.get(c))
    return ev


def cargar_eventos(ruta):
    """Lee un JSON Lines y devuelve la lista de eventos (sin validar)."""
    eventos = []
    with open(ruta, "r", encoding="utf-8") as f:
        for n, linea in enumerate(f, 1):
            linea = linea.strip()
            if not linea:
                continue
            try:
                eventos.append(json.loads(linea))
            except json.JSONDecodeError as e:
                raise ValueError(f"linea {n}: JSON invalido ({e})")
    return eventos


def validar_eventos(datos):
    """Lanza ValueError si algo no cumple; devuelve True si todo es valido."""
    if not isinstance(datos, list) or not datos:
        raise ValueError("Los eventos deben ser una lista no vacia.")
    ids = set()
    for i, ev in enumerate(datos):
        et = f"evento #{i}"
        if not isinstance(ev, dict):
            raise ValueError(f"{et}: debe ser un objeto.")
        for k in ev:
            kl = str(k).lower()
            for s in CLAVES_SENSIBLES:
                if s in kl:
                    raise ValueError(f"{et}: clave sensible '{k}'.")
        faltan = [c for c in CAMPOS_REQUERIDOS if c not in ev]
        if faltan:
            raise ValueError(f"{et}: faltan campos {faltan}.")
        extra = set(ev) - CAMPOS_PERMITIDOS
        if extra:
            raise ValueError(f"{et}: campos fuera de la lista blanca {sorted(extra)}.")
        if not isinstance(ev["id"], str) or not ev["id"]:
            raise ValueError(f"{et}: id invalido.")
        if ev["id"] in ids:
            raise ValueError(f"{et}: id duplicado '{ev['id']}'.")
        ids.add(ev["id"])
        if ev["etiqueta"] not in ETIQUETAS_VALIDAS:
            raise ValueError(f"{et}: etiqueta invalida {ev['etiqueta']!r}.")
        if ev["grupo"] not in GRUPOS_VALIDOS:
            raise ValueError(f"{et}: grupo invalido {ev['grupo']!r}.")
        if ev["grupo"] not in GRUPOS_MIXTOS and GRUPO_ETIQUETA[ev["grupo"]] != ev["etiqueta"]:
            raise ValueError(f"{et}: etiqueta incoherente con el grupo.")
        if ev["tipo_evento"] not in TIPOS_EVENTO_VALIDOS:
            raise ValueError(f"{et}: tipo_evento invalido {ev['tipo_evento']!r}.")
        for c in CAMPOS_REQUERIDOS:
            v = ev[c]
            if v is not None and not isinstance(v, str):
                raise ValueError(f"{et}: {c} debe ser str o null.")
            if isinstance(v, str) and len(v) > MAX_TEXTO:
                raise ValueError(f"{et}: {c} excede {MAX_TEXTO} caracteres.")
    return True

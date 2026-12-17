"""Definiciones iniciales del laboratorio y lógica compartida.

Lo usan ``preparar_laboratorio`` (provisión idempotente que conserva datos)
y ``restaurar_laboratorio`` (retorno deliberado al estado inicial).
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import CommandError
from django.db import connection

GRUPO_SOPORTE = "Soporte"
USUARIO_SOPORTE = "soporte"
USUARIOS = ("usuario_a", "usuario_b", USUARIO_SOPORTE)

# (pk, propietario, titulo, descripcion)
TICKETS_INICIALES = (
    (
        1,
        "usuario_a",
        "Problema de acceso al correo",
        "Ticket ficticio del usuario A para el laboratorio.",
    ),
    (
        2,
        "usuario_b",
        "Consulta sobre una solicitud",
        "Ticket ficticio del usuario B para el laboratorio.",
    ),
)

# usuario -> (nombre_visible, firma); valores benignos del estado inicial
PERFILES_INICIALES = {
    "usuario_a": ("Usuario A", ""),
    "usuario_b": ("Usuario B", ""),
    USUARIO_SOPORTE: ("Soporte", ""),
}

NOMBRE_CREDENCIALES = "credenciales_laboratorio.json"


def ruta_credenciales():
    return Path(
        getattr(
            settings,
            "LABORATORIO_CREDENCIALES",
            settings.BASE_DIR / ".local" / NOMBRE_CREDENCIALES,
        )
    )


def ruta_respaldos():
    return Path(
        getattr(
            settings,
            "LABORATORIO_RESPALDOS",
            settings.BASE_DIR / ".local" / "respaldos",
        )
    )


def base_autorizada():
    return getattr(
        settings, "LABORATORIO_SQLITE", settings.BASE_DIR / "db.sqlite3"
    )


def _normalizar(valor):
    texto = str(valor)
    if texto.startswith("file:") or ":memory:" in texto:
        return texto
    return str(Path(texto).resolve())


def verificar_destino():
    """Exige que la conexion apunte a la SQLite autorizada del laboratorio."""
    if connection.vendor != "sqlite":
        raise CommandError(
            f"Destino no autorizado: el motor es {connection.vendor}, "
            "no sqlite. No se modificó nada."
        )
    actual = _normalizar(connection.settings_dict["NAME"])
    esperado = _normalizar(base_autorizada())
    if actual != esperado:
        raise CommandError(
            "Destino no autorizado: la base en uso no es la base del "
            f"laboratorio.\n  En uso:      {actual}\n  Autorizada:  "
            f"{esperado}\nNo se modificó nada."
        )


def verificar_credenciales():
    """Comprueba (sin modificar) que hay credenciales de las tres cuentas."""
    ruta = ruta_credenciales()
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CommandError(
            f"No hay credenciales locales legibles en {ruta}. "
            "No se modificó nada."
        )
    faltan = [
        n for n in USUARIOS if not isinstance(datos, dict) or not datos.get(n)
    ]
    if faltan:
        raise CommandError(
            "Faltan credenciales locales para: "
            + ", ".join(faltan)
            + ". No se modificó nada."
        )


def verificar_ambito():
    """Falla si la base contiene algo ajeno al laboratorio."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    from tickets.models import Comentario, Ticket

    User = get_user_model()
    problemas = []
    otros = User.objects.exclude(username__in=USUARIOS).count()
    if otros:
        problemas.append(f"{otros} usuario(s) ajeno(s) al laboratorio")
    privilegiados = User.objects.filter(is_staff=True).count() + (
        User.objects.filter(is_superuser=True).count()
    )
    if privilegiados:
        problemas.append("hay usuarios con is_staff o is_superuser")
    existentes = set(
        User.objects.filter(username__in=USUARIOS).values_list(
            "username", flat=True
        )
    )
    ausentes = [n for n in USUARIOS if n not in existentes]
    if ausentes:
        problemas.append("faltan cuentas: " + ", ".join(ausentes))
    ajenos_t = Ticket.objects.exclude(propietario__username__in=USUARIOS)
    if ajenos_t.exists():
        problemas.append(
            f"{ajenos_t.count()} ticket(s) de propietario ajeno"
        )
    ajenos_c = Comentario.objects.exclude(autor__username__in=USUARIOS)
    if ajenos_c.exists():
        problemas.append(
            f"{ajenos_c.count()} comentario(s) de autor ajeno"
        )
    if not Group.objects.filter(name=GRUPO_SOPORTE).exists():
        problemas.append(f"no existe el grupo {GRUPO_SOPORTE}")
    if problemas:
        raise CommandError(
            "El ámbito no es compatible con el laboratorio ("
            + "; ".join(problemas)
            + "). No se modificó nada."
        )


# --- Respaldo ---------------------------------------------------------

def _volcar_respaldo(destino_sqlite):
    connection.ensure_connection()
    connection.connection.backup(destino_sqlite)


def _tablas_y_conteos(conexion):
    nombres = [
        f[0]
        for f in conexion.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return {
        n: conexion.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
        for n in nombres
    }


def crear_respaldo():
    """Respaldo consistente con la API de backup de SQLite. Devuelve ruta."""
    carpeta = ruta_respaldos()
    ruta = None
    try:
        carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
        carpeta.chmod(0o700)
        marca = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        indice = 0
        while True:
            sufijo = f"-{indice}" if indice else ""
            ruta = carpeta / f"restaurar-{marca}{sufijo}.sqlite3"
            try:
                fd = os.open(
                    ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                )
                break
            except FileExistsError:
                indice += 1
        os.close(fd)
        destino = sqlite3.connect(ruta)
        try:
            _volcar_respaldo(destino)
            if destino.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("integrity_check falló")
            respaldado = _tablas_y_conteos(destino)
        finally:
            destino.close()
        origen = _tablas_y_conteos(connection.connection)
        if respaldado != origen:
            raise sqlite3.DatabaseError("conteos distintos al origen")
        ruta.chmod(0o600)
        return ruta
    except (OSError, sqlite3.Error) as error:
        if ruta is not None:
            try:
                ruta.unlink()
            except OSError:
                pass
        raise CommandError(
            f"No se pudo crear un respaldo verificado ({error}). "
            "No se modificó nada."
        )


# --- Pasos de restauración (dentro de transaction.atomic) -------------

def restablecer_cuentas():
    """Devuelve las cuentas a su estado inicial. Retorna las cuentas corregidas.

    Contraseñas intactas. Un usuario inactivo se reactiva y un usuario
    normal en Soporte (o soporte fuera de el) se corrige: ambos forman parte
    del estado inicial.
    """
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    User = get_user_model()
    grupo = Group.objects.get(name=GRUPO_SOPORTE)
    corregidas = 0
    for nombre in USUARIOS:
        usuario = User.objects.get(username=nombre)
        cambio = False
        if not usuario.is_active:
            usuario.is_active = True
            usuario.save(update_fields=["is_active"])
            cambio = True
        en_grupo = usuario.groups.filter(pk=grupo.pk).exists()
        if nombre == USUARIO_SOPORTE and not en_grupo:
            usuario.groups.add(grupo)
            cambio = True
        elif nombre != USUARIO_SOPORTE and en_grupo:
            usuario.groups.remove(grupo)
            cambio = True
        corregidas += cambio
    return corregidas


def restablecer_tickets():
    """Deja solo T-01 y T-02 iniciales y cero comentarios.

    Retorna (tickets_eliminados, comentarios_eliminados).
    """
    from django.contrib.auth import get_user_model

    from tickets.models import Comentario, Ticket

    User = get_user_model()
    comentarios = Comentario.objects.count()
    Comentario.objects.all().delete()
    pks = [t[0] for t in TICKETS_INICIALES]
    eliminados, _ = Ticket.objects.exclude(pk__in=pks).delete()
    for pk, nombre, titulo, descripcion in TICKETS_INICIALES:
        Ticket.objects.update_or_create(
            pk=pk,
            defaults={
                "propietario": User.objects.get(username=nombre),
                "titulo": titulo,
                "descripcion": descripcion,
                "estado": Ticket.Estado.ABIERTO,
            },
        )
    return eliminados, comentarios


def restablecer_perfiles():
    """Deja los tres perfiles del laboratorio en sus valores iniciales.

    Crea los que falten. Retorna cuántos perfiles se crearon o modificaron.
    """
    from django.contrib.auth import get_user_model

    from tickets.models import Perfil

    User = get_user_model()
    cambiados = 0
    for nombre, (visible, firma) in PERFILES_INICIALES.items():
        perfil, creado = Perfil.objects.get_or_create(
            usuario=User.objects.get(username=nombre),
            defaults={"nombre_visible": visible, "firma": firma},
        )
        if not creado and (
            perfil.nombre_visible != visible or perfil.firma != firma
        ):
            perfil.nombre_visible = visible
            perfil.firma = firma
            perfil.save(update_fields=["nombre_visible", "firma"])
            creado = True
        cambiados += creado
    return cambiados


def invalidar_sesiones():
    """Borra django_session (la base es exclusiva del laboratorio)."""
    from django.contrib.sessions.models import Session

    total = Session.objects.count()
    Session.objects.all().delete()
    return total


def verificar_estado_final():
    from django.contrib.auth import get_user_model

    from tickets.models import Comentario, Ticket

    User = get_user_model()
    for nombre in USUARIOS:
        u = User.objects.get(username=nombre)
        en_soporte = u.groups.filter(name=GRUPO_SOPORTE).exists()
        if (
            not u.is_active
            or u.is_staff
            or u.is_superuser
            or en_soporte != (nombre == USUARIO_SOPORTE)
        ):
            raise CommandError(f"Estado final incorrecto en {nombre}.")
    esperado = [(p, n, t, d) for p, n, t, d in TICKETS_INICIALES]
    real = [
        (t.pk, t.propietario.username, t.titulo, t.descripcion)
        for t in Ticket.objects.select_related("propietario")
        if t.estado == Ticket.Estado.ABIERTO
    ]
    if real != esperado or Ticket.objects.count() != len(esperado):
        raise CommandError("Estado final incorrecto en los tickets.")
    from tickets.models import Perfil

    for nombre, (visible, firma) in PERFILES_INICIALES.items():
        if not Perfil.objects.filter(
            usuario__username=nombre, nombre_visible=visible, firma=firma
        ).exists():
            raise CommandError(f"Estado final incorrecto en el perfil de {nombre}.")
    if Perfil.objects.count() != len(PERFILES_INICIALES):
        raise CommandError("Hay perfiles ajenos al laboratorio tras la restauración.")
    if Comentario.objects.exists():
        raise CommandError("Quedaron comentarios tras la restauración.")

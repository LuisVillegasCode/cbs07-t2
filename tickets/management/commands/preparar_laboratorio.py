import json
import os
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tickets import laboratorio
from tickets.models import Perfil, Ticket


class Command(BaseCommand):
    help = "Prepara las cuentas y los tickets iniciales del laboratorio."

    def handle(self, *args, **options):
        User = get_user_model()
        ruta = laboratorio.ruta_credenciales()
        ruta.parent.mkdir(parents=True, exist_ok=True)

        credenciales = (
            json.loads(ruta.read_text(encoding="utf-8"))
            if ruta.exists()
            else {}
        )

        with transaction.atomic():
            grupo, _ = Group.objects.get_or_create(
                name=laboratorio.GRUPO_SOPORTE
            )
            usuarios = {}
            recien_creados = set()

            for nombre in laboratorio.USUARIOS:
                usuario, creado = User.objects.get_or_create(
                    username=nombre,
                    defaults={
                        "is_active": True,
                        "is_staff": False,
                        "is_superuser": False,
                    },
                )

                if creado:
                    recien_creados.add(nombre)
                    clave = credenciales.setdefault(
                        nombre, secrets.token_urlsafe(18)
                    )
                    usuario.set_password(clave)
                    usuario.save(update_fields=["password"])
                elif nombre not in credenciales:
                    raise CommandError(
                        f"La cuenta {nombre} ya existe, pero no hay "
                        "credenciales locales. No se modificó su contraseña."
                    )

                if (
                    not usuario.is_active
                    or usuario.is_staff
                    or usuario.is_superuser
                ):
                    raise CommandError(
                        f"La cuenta {nombre} tiene atributos inesperados."
                    )

                if nombre == laboratorio.USUARIO_SOPORTE:
                    usuario.groups.add(grupo)
                elif usuario.groups.filter(pk=grupo.pk).exists():
                    raise CommandError(
                        f"{nombre} no debe pertenecer al grupo Soporte."
                    )

                usuarios[nombre] = usuario

            for nombre, (visible, firma) in laboratorio.PERFILES_INICIALES.items():
                perfil, nuevo = Perfil.objects.get_or_create(
                    usuario=usuarios[nombre],
                    defaults={"nombre_visible": visible, "firma": firma},
                )
                # El perfil que la señal acaba de crear con la cuenta nueva
                # recibe los valores iniciales; uno previo no se sobrescribe.
                if not nuevo and nombre in recien_creados:
                    perfil.nombre_visible = visible
                    perfil.firma = firma
                    perfil.save(update_fields=["nombre_visible", "firma"])

            datos = laboratorio.TICKETS_INICIALES

            for identificador, nombre, titulo, descripcion in datos:
                ticket, _ = Ticket.objects.get_or_create(
                    pk=identificador,
                    defaults={
                        "propietario": usuarios[nombre],
                        "titulo": titulo,
                        "descripcion": descripcion,
                        "estado": Ticket.Estado.ABIERTO,
                    },
                )
                if ticket.propietario_id != usuarios[nombre].pk:
                    raise CommandError(
                        f"T-{identificador:02d} tiene otro propietario."
                    )

            descriptor = os.open(
                ruta,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                0o600,
            )
            with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
                json.dump(credenciales, archivo, indent=4)
                archivo.write("\n")
            ruta.chmod(0o600)

        self.stdout.write(
            self.style.SUCCESS(
                "Laboratorio preparado: usuario_a, usuario_b, soporte, "
                "T-01 y T-02."
            )
        )
        self.stdout.write(
            "Credenciales locales: .local/credenciales_laboratorio.json"
        )

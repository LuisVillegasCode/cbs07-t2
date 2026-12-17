from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tickets import laboratorio


class Command(BaseCommand):
    """Retorno deliberado al estado inicial del laboratorio.

    La base es de un solo operador: no se contemplan escritores concurrentes.
    El respaldo refleja el estado inmediatamente anterior a la restauración.
    Dentro de la transacción se vuelven a comprobar destino y ámbito.
    """

    help = (
        "Devuelve el laboratorio a su estado inicial: borra tickets extra y "
        "comentarios, restablece cuentas, T-01 y T-02, e invalida todas las "
        "sesiones (borra django_session; la base es exclusiva del "
        "laboratorio). Hace un respaldo previo en .local/respaldos/. No "
        "cambia contraseñas ni credenciales. Requiere --confirmar."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirmar",
            action="store_true",
            help="Confirma la restauración (evita ejecuciones accidentales).",
        )

    def handle(self, *args, **options):
        if not options["confirmar"]:
            raise CommandError(
                "Este comando devuelve la base al estado inicial: elimina "
                "todos los tickets distintos de T-01/T-02 y todos los "
                "comentarios, restablece las cuentas del laboratorio e "
                "invalida todas las sesiones. Se hace un respaldo previo. "
                "Repita con --confirmar. No se modificó nada."
            )

        laboratorio.verificar_destino()
        laboratorio.verificar_credenciales()
        laboratorio.verificar_ambito()
        respaldo = laboratorio.crear_respaldo()

        with transaction.atomic():
            laboratorio.verificar_destino()
            laboratorio.verificar_ambito()
            corregidas = laboratorio.restablecer_cuentas()
            perfiles = laboratorio.restablecer_perfiles()
            tickets, comentarios = laboratorio.restablecer_tickets()
            sesiones = laboratorio.invalidar_sesiones()
            laboratorio.verificar_estado_final()

        self.stdout.write(
            self.style.SUCCESS("Laboratorio restaurado al estado inicial.")
        )
        self.stdout.write(f"Tickets eliminados: {tickets}")
        self.stdout.write(f"Comentarios eliminados: {comentarios}")
        self.stdout.write(f"Sesiones invalidadas: {sesiones}")
        self.stdout.write(f"Cuentas corregidas: {corregidas}")
        self.stdout.write(f"Perfiles restablecidos: {perfiles}")
        self.stdout.write(f"Respaldo: {respaldo}")
        self.stdout.write(
            "Todas las sesiones se invalidaron: hay que iniciar sesión "
            "de nuevo."
        )

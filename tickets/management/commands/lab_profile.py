from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Muestra el perfil efectivo del laboratorio y sus seis interruptores."

    def handle(self, *args, **options):
        lab = settings.LAB
        self.stdout.write(f"perfil: {lab.perfil}")
        self.stdout.write(f"perfil_base: {lab.perfil_base}")
        for control, valor in lab.valores().items():
            self.stdout.write(f"{control}: {valor}")

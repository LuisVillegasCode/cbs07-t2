from django.conf import settings
from django.db import migrations


def crear_perfiles(apps, schema_editor):
    """Crea el perfil de cada usuario existente que aún no tenga (sin duplicados)."""
    app_label, model_name = settings.AUTH_USER_MODEL.split(".")
    Usuario = apps.get_model(app_label, model_name)
    Perfil = apps.get_model("tickets", "Perfil")
    con_perfil = set(Perfil.objects.values_list("usuario_id", flat=True))
    nuevos = [
        Perfil(usuario_id=pk, nombre_visible=username[:60], firma="")
        for pk, username in Usuario.objects.values_list("pk", "username")
        if pk not in con_perfil
    ]
    Perfil.objects.bulk_create(nuevos)


class Migration(migrations.Migration):

    dependencies = [
        ("tickets", "0002_perfil"),
    ]

    operations = [
        migrations.RunPython(crear_perfiles, migrations.RunPython.noop),
    ]

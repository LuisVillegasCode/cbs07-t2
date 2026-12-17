"""Señales de la aplicación."""


def crear_perfil(sender, instance, created, raw=False, **kwargs):
    """Crea el Perfil de un usuario nuevo (sin duplicados)."""
    if not created or raw:
        return
    from .models import Perfil

    Perfil.objects.get_or_create(
        usuario=instance,
        defaults={"nombre_visible": instance.get_username()[:60]},
    )

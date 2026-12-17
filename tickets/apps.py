from django.apps import AppConfig


class TicketsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'tickets'

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save

        from .senales import crear_perfil

        post_save.connect(
            crear_perfil,
            sender=get_user_model(),
            dispatch_uid="tickets.crear_perfil",
        )

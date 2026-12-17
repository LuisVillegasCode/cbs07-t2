from django.conf import settings
from django.db import models


class Ticket(models.Model):
    class Estado(models.TextChoices):
        ABIERTO = "abierto", "Abierto"
        CERRADO = "cerrado", "Cerrado"

    propietario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tickets",
    )
    titulo = models.CharField(max_length=120)
    descripcion = models.TextField(max_length=4000)
    estado = models.CharField(
        max_length=7,
        choices=Estado.choices,
        default=Estado.ABIERTO,
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(estado__in=["abierto", "cerrado"]),
                name="ticket_estado_valido",
            )
        ]

    def __str__(self):
        return self.titulo


class Comentario(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="comentarios",
    )
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="comentarios",
    )
    contenido = models.TextField(max_length=2000)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado_en", "pk"]

    def __str__(self):
        return f"Comentario {self.pk} del ticket {self.ticket_id}"


class Perfil(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="perfil",
    )
    nombre_visible = models.CharField(max_length=60)
    firma = models.CharField(max_length=300, blank=True, default="")

    def __str__(self):
        return f"Perfil de {self.usuario_id}"

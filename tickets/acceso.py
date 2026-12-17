from django.shortcuts import get_object_or_404

from .models import Ticket


def usuario_activo(usuario):
    return usuario.is_authenticated and usuario.is_active


def es_soporte(usuario):
    return (
        usuario_activo(usuario)
        and usuario.groups.filter(name="Soporte").exists()
    )


def tickets_visibles(usuario):
    consulta = Ticket.objects.select_related("propietario", "propietario__perfil")

    if not usuario_activo(usuario):
        return consulta.none()

    if es_soporte(usuario):
        return consulta

    return consulta.filter(propietario=usuario)


def obtener_ticket(usuario, identificador):
    return get_object_or_404(
        tickets_visibles(usuario),
        pk=identificador,
    )


def puede_cambiar_estado(usuario, ticket, nuevo_estado):
    if not usuario_activo(usuario):
        return False

    if nuevo_estado not in Ticket.Estado.values:
        return False

    if es_soporte(usuario):
        return True

    return (
        ticket.propietario_id == usuario.pk
        and nuevo_estado == Ticket.Estado.CERRADO
    )

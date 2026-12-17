from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.http import HttpResponseNotAllowed
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from config.politica import aplicar_politica
from config.seguridad import registrar_evento

from .acceso import es_soporte, obtener_ticket, puede_cambiar_estado, tickets_visibles
from .forms import BusquedaForm, ComentarioForm, EstadoForm, PerfilForm, TicketForm
from .models import Perfil, Ticket


def _ticket_o_404(request, pk):
    """obtener_ticket + registro: si el ticket existe pero no es visible para el
    usuario autenticado, la respuesta sigue siendo 404 (no revela existencia) y se
    registra permiso_denegado. Ids inexistentes: 404 sin registro (decisión: la
    respuesta no distingue y el registro solo cubre accesos a recursos reales)."""
    try:
        return obtener_ticket(request.user, pk)
    except Http404:
        if request.user.is_authenticated and Ticket.objects.filter(pk=pk).exists():
            registrar_evento(request, "permiso_denegado", 404, ticket=pk,
                             motivo="ticket_no_visible")
        raise


def contexto_detalle(request, ticket, comentario_form=None, estado_form=None):
    return {
        "ticket": ticket,
        "comentarios": ticket.comentarios.select_related("autor", "autor__perfil"),
        "comentario_form": comentario_form if comentario_form is not None else ComentarioForm(),
        "estado_form": estado_form if estado_form is not None else EstadoForm(),
        "puede_cerrar": (
            ticket.estado != Ticket.Estado.CERRADO
            and puede_cambiar_estado(request.user, ticket, Ticket.Estado.CERRADO)
        ),
        "puede_reabrir": (
            ticket.estado != Ticket.Estado.ABIERTO
            and puede_cambiar_estado(request.user, ticket, Ticket.Estado.ABIERTO)
        ),
    }


@login_required
@require_safe
def lista(request):
    formulario = BusquedaForm(request.GET)
    consulta = ""
    tickets = tickets_visibles(request.user)
    estado_http = 200
    if formulario.is_valid():
        consulta = formulario.cleaned_data["q"]
        if consulta:
            tickets = tickets.filter(
                Q(titulo__icontains=consulta) | Q(descripcion__icontains=consulta)
            )
    else:
        tickets = tickets.none()
        estado_http = 400
    return render(request, "tickets/lista.html", {
        "formulario": formulario, "consulta": consulta, "tickets": tickets,
        "ver_nombre_visible": es_soporte(request.user),
    }, status=estado_http)


@login_required
@require_safe
def detalle(request, pk):
    ticket = _ticket_o_404(request, pk)
    return render(request, "tickets/detalle.html", contexto_detalle(request, ticket))


@login_required
@require_http_methods(["GET", "POST"])
def crear(request):
    formulario = TicketForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and formulario.is_valid():
        ticket = formulario.save(commit=False)
        ticket.propietario = request.user
        ticket.estado = Ticket.Estado.ABIERTO
        ticket.save()
        return redirect("tickets:detalle", pk=ticket.pk)
    return render(request, "tickets/crear.html", {"formulario": formulario},
                  status=400 if request.method == "POST" else 200)


@login_required
@require_POST
def comentar(request, pk):
    ticket = _ticket_o_404(request, pk)
    formulario = ComentarioForm(request.POST)
    if formulario.is_valid():
        comentario = formulario.save(commit=False)
        comentario.ticket = ticket
        comentario.autor = request.user
        comentario.save()
        return redirect("tickets:detalle", pk=ticket.pk)
    return render(request, "tickets/detalle.html",
                  contexto_detalle(request, ticket, comentario_form=formulario), status=400)


@aplicar_politica
@login_required
def cambiar_estado(request, pk):
    ticket = _ticket_o_404(request, pk)
    formulario = EstadoForm(request.POST)
    if not formulario.is_valid():
        return render(request, "tickets/detalle.html",
                      contexto_detalle(request, ticket, estado_form=formulario), status=400)
    nuevo_estado = formulario.cleaned_data["estado"]
    if not puede_cambiar_estado(request.user, ticket, nuevo_estado):
        registrar_evento(request, "permiso_denegado", 403, ticket=ticket.pk,
                         estado_anterior=ticket.estado, estado_nuevo=nuevo_estado)
        raise PermissionDenied("No tienes permiso para realizar este cambio de estado.")
    if ticket.estado != nuevo_estado:
        anterior = ticket.estado
        ticket.estado = nuevo_estado
        ticket.save(update_fields=["estado"])
        registrar_evento(request, "cambio_estado", 302, ticket=ticket.pk,
                         estado_anterior=anterior, estado_nuevo=nuevo_estado)
    return redirect("tickets:detalle", pk=ticket.pk)


def _perfil_de(usuario):
    perfil, _ = Perfil.objects.get_or_create(
        usuario=usuario, defaults={"nombre_visible": usuario.get_username()[:60]}
    )
    return perfil


@login_required
def _perfil_get(request):
    formulario = PerfilForm(instance=_perfil_de(request.user))
    return render(request, "tickets/perfil.html", {"formulario": formulario})


@aplicar_politica
@login_required
def _perfil_post(request):
    # Solo se edita el perfil de request.user; cualquier campo de usuario enviado se ignora.
    perfil = _perfil_de(request.user)
    formulario = PerfilForm(request.POST, instance=perfil)
    if not formulario.is_valid():
        return render(request, "tickets/perfil.html", {"formulario": formulario}, status=400)
    campos = list(formulario.changed_data)
    formulario.save()
    registrar_evento(request, "perfil_actualizado", 302, campos=campos)
    return redirect("perfil")


@csrf_exempt
def perfil(request):
    """GET/HEAD muestran el formulario; POST pasa por la política CT-06/CT-07."""
    if request.method in ("GET", "HEAD"):
        return _perfil_get(request)
    if request.method == "POST":
        return _perfil_post(request)
    return HttpResponseNotAllowed(["GET", "HEAD", "POST"])

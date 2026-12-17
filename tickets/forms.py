from django import forms
from django.core.exceptions import ValidationError

from .models import Comentario, Ticket


def texto_no_vacio(valor):
    if not valor.strip():
        raise ValidationError("Escribe un texto que no contenga solo espacios.")


class BusquedaForm(forms.Form):
    q = forms.CharField(label="Buscar", required=False, max_length=200)


class TicketForm(forms.ModelForm):
    titulo = forms.CharField(
        label="Título", max_length=120, strip=False, validators=[texto_no_vacio]
    )
    descripcion = forms.CharField(
        label="Descripción", max_length=4000, strip=False,
        validators=[texto_no_vacio], widget=forms.Textarea(attrs={"rows": 6}),
    )

    class Meta:
        model = Ticket
        fields = ["titulo", "descripcion"]


class ComentarioForm(forms.ModelForm):
    contenido = forms.CharField(
        label="Comentario", max_length=2000, strip=False,
        validators=[texto_no_vacio], widget=forms.Textarea(attrs={"rows": 5}),
    )

    class Meta:
        model = Comentario
        fields = ["contenido"]


class EstadoForm(forms.Form):
    estado = forms.ChoiceField(choices=Ticket.Estado.choices)

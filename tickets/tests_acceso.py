from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.http import Http404
from django.test import TestCase

from .acceso import (
    obtener_ticket,
    puede_cambiar_estado,
    tickets_visibles,
)
from .models import Ticket


class AccesoTicketsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.usuario_a = User.objects.create_user(username="prueba_a")
        cls.usuario_b = User.objects.create_user(username="prueba_b")
        cls.soporte = User.objects.create_user(username="prueba_soporte")

        grupo = Group.objects.create(name="Soporte")
        cls.soporte.groups.add(grupo)

        cls.ticket_a = Ticket.objects.create(
            propietario=cls.usuario_a,
            titulo="Ticket A",
            descripcion="Datos ficticios A",
        )
        cls.ticket_b = Ticket.objects.create(
            propietario=cls.usuario_b,
            titulo="Ticket B",
            descripcion="Datos ficticios B",
        )

    def test_usuarios_solo_consultan_sus_tickets(self):
        for usuario, ticket in [
            (self.usuario_a, self.ticket_a),
            (self.usuario_b, self.ticket_b),
        ]:
            with self.subTest(usuario=usuario.username):
                self.assertEqual(
                    set(tickets_visibles(usuario).values_list("pk", flat=True)),
                    {ticket.pk},
                )

    def test_acceso_directo_a_ticket_ajeno_se_rechaza(self):
        for usuario, ticket in [
            (self.usuario_a, self.ticket_b),
            (self.usuario_b, self.ticket_a),
        ]:
            with self.subTest(usuario=usuario.username):
                with self.assertRaises(Http404):
                    obtener_ticket(usuario, ticket.pk)

    def test_soporte_consulta_los_tickets_del_laboratorio(self):
        self.assertEqual(
            set(tickets_visibles(self.soporte).values_list("pk", flat=True)),
            {self.ticket_a.pk, self.ticket_b.pk},
        )
        self.assertEqual(
            obtener_ticket(self.soporte, self.ticket_a.pk),
            self.ticket_a,
        )

    def test_cambios_de_estado_segun_rol_y_propiedad(self):
        casos = [
            (self.usuario_a, self.ticket_a, "cerrado", True),
            (self.usuario_a, self.ticket_a, "abierto", False),
            (self.usuario_b, self.ticket_b, "cerrado", True),
            (self.usuario_b, self.ticket_b, "abierto", False),
            (self.usuario_a, self.ticket_b, "cerrado", False),
            (self.usuario_b, self.ticket_a, "cerrado", False),
            (self.soporte, self.ticket_a, "cerrado", True),
            (self.soporte, self.ticket_a, "abierto", True),
            (self.soporte, self.ticket_b, "cerrado", True),
            (self.soporte, self.ticket_b, "abierto", True),
            (self.soporte, self.ticket_a, "invalido", False),
        ]

        for usuario, ticket, estado, esperado in casos:
            with self.subTest(
                usuario=usuario.username,
                ticket=ticket.pk,
                estado=estado,
            ):
                self.assertEqual(
                    puede_cambiar_estado(usuario, ticket, estado),
                    esperado,
                )

    def test_anonimo_e_inactivo_no_tienen_acceso(self):
        self.soporte.is_active = False

        for usuario in [AnonymousUser(), self.soporte]:
            with self.subTest(usuario=str(usuario)):
                self.assertFalse(tickets_visibles(usuario).exists())
                self.assertFalse(
                    puede_cambiar_estado(usuario, self.ticket_a, "cerrado")
                )

    def test_staff_no_concede_el_rol_soporte(self):
        self.usuario_b.is_staff = True

        self.assertFalse(
            puede_cambiar_estado(
                self.usuario_b,
                self.ticket_a,
                "cerrado",
            )
        )

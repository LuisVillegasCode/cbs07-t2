from html import escape
from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from .models import Comentario, Ticket


class TokenHTML(HTMLParser):
    token = None

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)
        if tag == "input" and atributos.get("name") == "csrfmiddlewaretoken":
            self.token = atributos.get("value")


class FuncionesTicketsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.a = Usuario.objects.create_user(username="funcional_a")
        cls.b = Usuario.objects.create_user(username="funcional_b")
        cls.soporte = Usuario.objects.create_user(username="funcional_soporte")
        grupo, _ = Group.objects.get_or_create(name="Soporte")
        cls.soporte.groups.add(grupo)
        cls.t1 = Ticket.objects.create(propietario=cls.a, titulo="Ticket A", descripcion="Descripción A")
        cls.t2 = Ticket.objects.create(propietario=cls.b, titulo="Ticket B", descripcion="Descripción B")

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def obtener(self, url):
        return self.client.get(url, secure=True, HTTP_HOST="helpdesk.test:8443")

    def enviar(self, usuario, url, datos):
        self.client.force_login(usuario)
        respuesta = self.obtener(reverse("tickets:crear"))
        self.assertEqual(respuesta.status_code, 200)
        parser = TokenHTML()
        parser.feed(respuesta.content.decode())
        self.assertTrue(parser.token)
        return self.client.post(
            url, {**datos, "csrfmiddlewaretoken": parser.token}, secure=True,
            HTTP_HOST="helpdesk.test:8443", HTTP_ORIGIN="https://helpdesk.test:8443",
        )

    def test_creacion_fija_propietario_y_estado_en_servidor(self):
        r = self.enviar(self.a, reverse("tickets:crear"), {
            "titulo": "Solicitud nueva", "descripcion": "Descripción de prueba",
            "propietario": self.b.pk, "estado": "cerrado", "id": 999,
        })
        self.assertEqual(r.status_code, 302)
        nuevo = Ticket.objects.exclude(pk__in=[self.t1.pk, self.t2.pk]).get()
        self.assertEqual(nuevo.propietario_id, self.a.pk)
        self.assertEqual(nuevo.estado, "abierto")
        self.assertNotEqual(nuevo.pk, 999)

    def test_creacion_rechaza_blancos_y_limites_excedidos(self):
        casos = [("", "válida"), ("   ", "válida"), ("a" * 121, "válida"),
                 ("válido", ""), ("válido", " \n "), ("válido", "a" * 4001)]
        for titulo, descripcion in casos:
            with self.subTest(titulo=len(titulo), descripcion=len(descripcion)):
                r = self.enviar(self.a, reverse("tickets:crear"), {"titulo": titulo, "descripcion": descripcion})
                self.assertEqual(r.status_code, 400)
                self.assertEqual(Ticket.objects.count(), 2)

    def test_creacion_acepta_limites_exactos(self):
        r = self.enviar(self.a, reverse("tickets:crear"), {"titulo": "á" * 120, "descripcion": "é" * 4000})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Ticket.objects.count(), 3)

    def test_comentario_conserva_texto_y_fija_autor_y_ticket(self):
        texto = '  Texto <b>literal</b> & "comillas" y apóstrofo \'  '
        r = self.enviar(self.a, reverse("tickets:comentar", args=[self.t1.pk]), {
            "contenido": texto, "autor": self.b.pk, "ticket": self.t2.pk,
        })
        self.assertEqual(r.status_code, 302)
        comentario = Comentario.objects.get()
        self.assertEqual(comentario.contenido, texto)
        self.assertEqual(comentario.autor_id, self.a.pk)
        self.assertEqual(comentario.ticket_id, self.t1.pk)
        self.client.force_login(self.soporte)
        r = self.obtener(reverse("tickets:detalle", args=[self.t1.pk]))
        self.assertContains(r, escape(texto, quote=True))
        self.assertNotContains(r, "<b>literal</b>")

    def test_comentarios_rechazan_vacios_y_exceso(self):
        for texto in ("", " \n\t ", "a" * 2001):
            with self.subTest(longitud=len(texto)):
                r = self.enviar(self.a, reverse("tickets:comentar", args=[self.t1.pk]), {"contenido": texto})
                self.assertEqual(r.status_code, 400)
                self.assertEqual(Comentario.objects.count(), 0)

    def test_comentario_acepta_limite_exacto(self):
        r = self.enviar(self.a, reverse("tickets:comentar", args=[self.t1.pk]), {"contenido": "á" * 2000})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(Comentario.objects.get().contenido), 2000)

    def test_usuario_no_comenta_ticket_ajeno(self):
        r = self.enviar(self.a, reverse("tickets:comentar", args=[self.t2.pk]), {"contenido": "Intento"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(Comentario.objects.count(), 0)

    def test_soporte_comenta_en_ambos_tickets(self):
        for ticket in (self.t1, self.t2):
            r = self.enviar(self.soporte, reverse("tickets:comentar", args=[ticket.pk]), {"contenido": "Respuesta de soporte"})
            self.assertEqual(r.status_code, 302)
        self.assertEqual(Comentario.objects.filter(autor=self.soporte).count(), 2)

    def test_usuario_cierra_propio_pero_no_lo_reabre(self):
        url = reverse("tickets:estado", args=[self.t1.pk])
        self.assertEqual(self.enviar(self.a, url, {"estado": "cerrado"}).status_code, 302)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.estado, "cerrado")
        r = self.obtener(reverse("tickets:detalle", args=[self.t1.pk]))
        self.assertNotContains(r, "Reabrir ticket")
        self.assertEqual(self.enviar(self.a, url, {"estado": "abierto"}).status_code, 403)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.estado, "cerrado")

    def test_soporte_cierra_y_reabre_ambos_tickets(self):
        for ticket in (self.t1, self.t2):
            for estado in ("cerrado", "abierto"):
                with self.subTest(ticket=ticket.pk, estado=estado):
                    r = self.enviar(self.soporte, reverse("tickets:estado", args=[ticket.pk]), {"estado": estado})
                    self.assertEqual(r.status_code, 302)
                    ticket.refresh_from_db()
                    self.assertEqual(ticket.estado, estado)

    def test_usuario_no_cambia_estado_ajeno(self):
        r = self.enviar(self.a, reverse("tickets:estado", args=[self.t2.pk]), {"estado": "cerrado"})
        self.assertEqual(r.status_code, 404)
        self.t2.refresh_from_db()
        self.assertEqual(self.t2.estado, "abierto")

    def test_estado_invalido_no_persiste(self):
        r = self.enviar(self.soporte, reverse("tickets:estado", args=[self.t1.pk]), {"estado": "inventado"})
        self.assertEqual(r.status_code, 400)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.estado, "abierto")

    def test_get_no_comenta_ni_cambia_estado(self):
        self.client.force_login(self.a)
        for nombre in ("tickets:comentar", "tickets:estado"):
            r = self.obtener(reverse(nombre, args=[self.t1.pk]))
            self.assertEqual(r.status_code, 405)
        self.assertFalse(Comentario.objects.exists())
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.estado, "abierto")

    def test_post_sin_token_csrf_se_rechaza(self):
        self.client.force_login(self.a)
        casos = [
            (reverse("tickets:crear"), {"titulo": "nuevo", "descripcion": "texto"}),
            (reverse("tickets:comentar", args=[self.t1.pk]), {"contenido": "texto"}),
            (reverse("tickets:estado", args=[self.t1.pk]), {"estado": "cerrado"}),
        ]
        for url, datos in casos:
            with self.subTest(url=url):
                r = self.client.post(url, datos, secure=True, HTTP_HOST="helpdesk.test:8443", HTTP_ORIGIN="https://helpdesk.test:8443")
                self.assertEqual(r.status_code, 403)
        self.assertEqual(Ticket.objects.count(), 2)
        self.assertEqual(Comentario.objects.count(), 0)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.estado, "abierto")

    def test_anonimo_no_puede_abrir_creacion_o_detalle(self):
        for url in (reverse("tickets:crear"), reverse("tickets:detalle", args=[self.t1.pk])):
            self.assertEqual(self.obtener(url).status_code, 302)

    def test_busqueda_conserva_filtro_por_propietario(self):
        self.client.force_login(self.a)
        r = self.obtener(reverse("tickets:lista") + "?q=Ticket")
        self.assertEqual(r.status_code, 200)
        self.assertEqual({t.pk for t in r.context["tickets"]}, {self.t1.pk})

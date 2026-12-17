import json
import sqlite3
import stat
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TransactionTestCase, override_settings

from tickets import laboratorio
from tickets.models import Comentario, Perfil, Ticket

User = get_user_model()


class RestauracionBase(TransactionTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.respaldos = base / "respaldos"
        self.credenciales = base / "credenciales.json"
        ov = override_settings(
            LABORATORIO_SQLITE=connection.settings_dict["NAME"],
            LABORATORIO_RESPALDOS=self.respaldos,
            LABORATORIO_CREDENCIALES=self.credenciales,
        )
        ov.enable()
        self.addCleanup(ov.disable)
        call_command("preparar_laboratorio", stdout=StringIO())

    def restaurar(self, *extra, confirmar=True):
        salida = StringIO()
        args = ["--confirmar"] if confirmar else []
        call_command("restaurar_laboratorio", *args, *extra, stdout=salida)
        return salida.getvalue()

    def ensuciar(self):
        a = User.objects.get(username="usuario_a")
        b = User.objects.get(username="usuario_b")
        t1 = Ticket.objects.get(pk=1)
        t1.estado = Ticket.Estado.CERRADO
        t1.save()
        t2 = Ticket.objects.get(pk=2)
        t2.titulo = "Cambiado"
        t2.save()
        extra = Ticket.objects.create(
            propietario=a, titulo="Extra", descripcion="x"
        )
        Comentario.objects.create(ticket=extra, autor=a, contenido="c")
        Comentario.objects.create(ticket=t1, autor=b, contenido="d")
        Perfil.objects.filter(usuario=a).update(nombre_visible="<b>x</b>", firma="f")
        Perfil.objects.filter(usuario=b).update(nombre_visible="Otro")
        a.groups.add(Group.objects.get(name="Soporte"))
        b.is_active = False
        b.save()
        self.client.force_login(a)

    def estado(self):
        return {
            "usuarios": sorted(
                (
                    u.username,
                    u.is_active,
                    u.is_staff,
                    u.is_superuser,
                    u.password,
                    tuple(u.groups.values_list("name", flat=True)),
                )
                for u in User.objects.all()
            ),
            "tickets": [
                (t.pk, t.propietario_id, t.titulo, t.descripcion, t.estado)
                for t in Ticket.objects.all()
            ],
            "comentarios": Comentario.objects.count(),
            "sesiones": Session.objects.count(),
        }

    def assertEstadoInicial(self):
        for n in ("usuario_a", "usuario_b"):
            u = User.objects.get(username=n)
            self.assertTrue(u.is_active)
            self.assertFalse(u.is_staff or u.is_superuser)
            self.assertFalse(u.groups.filter(name="Soporte").exists())
        s = User.objects.get(username="soporte")
        self.assertTrue(s.is_active)
        self.assertFalse(s.is_staff or s.is_superuser)
        self.assertTrue(s.groups.filter(name="Soporte").exists())
        t = list(Ticket.objects.select_related("propietario"))
        self.assertEqual([x.pk for x in t], [1, 2])
        self.assertEqual(t[0].propietario.username, "usuario_a")
        self.assertEqual(t[1].propietario.username, "usuario_b")
        self.assertEqual(t[0].titulo, "Problema de acceso al correo")
        self.assertEqual(t[1].titulo, "Consulta sobre una solicitud")
        self.assertTrue(all(x.estado == "abierto" for x in t))
        self.assertEqual(Comentario.objects.count(), 0)
        self.assertEqual(Perfil.objects.count(), 3)
        for n, (visible, firma) in laboratorio.PERFILES_INICIALES.items():
            p = Perfil.objects.get(usuario__username=n)
            self.assertEqual((p.nombre_visible, p.firma), (visible, firma))


class RestauracionTests(RestauracionBase):
    def test_restaura_estado_inicial(self):
        creds = json.loads(self.credenciales.read_text())
        hashes = {u.username: u.password for u in User.objects.all()}
        contenido = self.credenciales.read_text()
        self.ensuciar()
        self.assertEqual(Session.objects.count(), 1)
        salida = self.restaurar()
        self.assertEstadoInicial()
        self.assertEqual(Session.objects.count(), 0)
        for u in User.objects.all():
            self.assertEqual(u.password, hashes[u.username])
            self.assertTrue(u.check_password(creds[u.username]))
        self.assertEqual(self.credenciales.read_text(), contenido)
        self.assertIn("Tickets eliminados: 1", salida)
        self.assertIn("Comentarios eliminados: 2", salida)
        self.assertIn("Sesiones invalidadas: 1", salida)
        self.assertIn("Cuentas corregidas: 2", salida)
        self.assertIn("Perfiles restablecidos: 2", salida)
        self.assertIn("iniciar sesión de nuevo", salida)
        for valor in creds.values():
            self.assertNotIn(valor, salida)

    def test_recrea_tickets_faltantes(self):
        Ticket.objects.filter(pk=2).delete()
        self.restaurar()
        self.assertEstadoInicial()

    def test_idempotente(self):
        self.ensuciar()
        self.restaurar()
        primero = self.estado()
        self.restaurar()
        self.assertEqual(self.estado(), primero)
        self.assertEstadoInicial()

    def test_respaldo(self):
        self.ensuciar()
        salida = self.restaurar()
        archivos = list(self.respaldos.glob("restaurar-*.sqlite3"))
        self.assertEqual(len(archivos), 1)
        self.assertEqual(stat.S_IMODE(archivos[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.respaldos.stat().st_mode), 0o700)
        self.assertIn(str(archivos[0]), salida)
        con = sqlite3.connect(archivos[0])
        try:
            self.assertEqual(
                con.execute("PRAGMA integrity_check").fetchone()[0], "ok"
            )
            tablas = {
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertIn("tickets_ticket", tablas)
            self.assertIn("auth_user", tablas)
            # El respaldo contiene el estado previo (ensuciado).
            self.assertEqual(
                con.execute("SELECT COUNT(*) FROM tickets_ticket").fetchone()[
                    0
                ],
                3,
            )
        finally:
            con.close()

    def test_rollback_ante_error(self):
        self.ensuciar()
        antes = self.estado()
        with mock.patch(
            "tickets.laboratorio.invalidar_sesiones",
            side_effect=RuntimeError("fallo simulado"),
        ):
            with self.assertRaises(RuntimeError):
                self.restaurar()
        self.assertEqual(self.estado(), antes)

    def test_destino_no_autorizado(self):
        self.ensuciar()
        antes = self.estado()
        with override_settings(
            LABORATORIO_SQLITE=str(Path(self.tmp.name) / "otra.sqlite3")
        ):
            with self.assertRaisesMessage(CommandError, "Destino no autorizado"):
                self.restaurar()
        self.assertEqual(self.estado(), antes)
        self.assertFalse(self.respaldos.exists())

    def test_requiere_confirmar(self):
        self.ensuciar()
        antes = self.estado()
        with self.assertRaisesMessage(CommandError, "--confirmar"):
            self.restaurar(confirmar=False)
        self.assertEqual(self.estado(), antes)
        self.assertFalse(self.respaldos.exists())

    def test_rechaza_usuario_ajeno(self):
        User.objects.create_user("intruso", password="x" * 20)
        antes = self.estado()
        with self.assertRaisesMessage(CommandError, "ajeno"):
            self.restaurar()
        self.assertEqual(self.estado(), antes)
        self.assertFalse(self.respaldos.exists())

    def test_rechaza_superusuario(self):
        u = User.objects.get(username="usuario_a")
        u.is_superuser = True
        u.save()
        antes = self.estado()
        with self.assertRaisesMessage(CommandError, "is_staff"):
            self.restaurar()
        self.assertEqual(self.estado(), antes)

    def test_falla_sin_credenciales(self):
        self.ensuciar()
        self.credenciales.unlink()
        antes = self.estado()
        with self.assertRaisesMessage(CommandError, "credenciales"):
            self.restaurar()
        self.assertEqual(self.estado(), antes)
        self.assertFalse(self.credenciales.exists())

    def test_fallo_de_respaldo(self):
        self.ensuciar()
        antes = self.estado()
        with mock.patch(
            "tickets.laboratorio._volcar_respaldo",
            side_effect=sqlite3.OperationalError("simulado"),
        ):
            with self.assertRaisesMessage(CommandError, "respaldo"):
                self.restaurar()
        self.assertEqual(self.estado(), antes)
        self.assertEqual(list(self.respaldos.glob("*.sqlite3")), [])


class PrepararIdempotenteTests(RestauracionBase):
    def test_preparar_repetido_conserva_datos(self):
        contenido = self.credenciales.read_text()
        t2 = Ticket.objects.get(pk=2)
        t2.titulo = "Cambiado"
        t2.save()
        antes = self.estado()
        call_command("preparar_laboratorio", stdout=StringIO())
        with self.assertRaisesMessage(CommandError, "no debe pertenecer"):
            User.objects.get(username="usuario_a").groups.add(
                Group.objects.get(name="Soporte")
            )
            call_command("preparar_laboratorio", stdout=StringIO())
        self.assertEqual(self.credenciales.read_text(), contenido)
        self.assertEqual(
            stat.S_IMODE(self.credenciales.stat().st_mode), 0o600
        )
        self.assertEqual(Ticket.objects.get(pk=2).titulo, "Cambiado")
        self.assertEqual(self.estado()["tickets"], antes["tickets"])


class PerfilesLaboratorioTests(RestauracionBase):
    def test_preparar_crea_perfiles_iniciales(self):
        self.assertEstadoInicial()

    def test_preparar_no_sobrescribe_perfil_existente(self):
        Perfil.objects.filter(usuario__username="usuario_a").update(
            nombre_visible="Mío", firma="mi firma"
        )
        call_command("preparar_laboratorio", stdout=StringIO())
        p = Perfil.objects.get(usuario__username="usuario_a")
        self.assertEqual((p.nombre_visible, p.firma), ("Mío", "mi firma"))
        self.assertEqual(Perfil.objects.count(), 3)

    def test_preparar_crea_perfil_faltante(self):
        Perfil.objects.filter(usuario__username="usuario_b").delete()
        call_command("preparar_laboratorio", stdout=StringIO())
        self.assertEqual(
            Perfil.objects.get(usuario__username="usuario_b").nombre_visible,
            "Usuario B",
        )

    def test_restaurar_crea_perfil_faltante_y_no_imprime_valores(self):
        Perfil.objects.all().delete()
        Perfil.objects.create(usuario=User.objects.get(username="usuario_a"), nombre_visible="SECRETO-X")
        salida = self.restaurar()
        self.assertEstadoInicial()
        self.assertIn("Perfiles restablecidos: 3", salida)
        self.assertNotIn("SECRETO-X", salida)
        self.assertNotIn("Usuario A", salida)

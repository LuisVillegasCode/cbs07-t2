"""Endpoint POST /csp-report/ (informes CSP). Ver config/reportes.py."""
import json

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from config.lab import cargar
from config.sesion import CLAVE_ACTIVIDAD, CLAVE_AUTENTICACION

HOST = "helpdesk.test:8443"
URI = "application/csp-report"
TO = "application/reports+json"


def uri(**extra):
    c = {
        "document-uri": "https://helpdesk.test:8443/tickets/1/?q=secreto#frag",
        "violated-directive": "script-src",
        "effective-directive": "script-src-elem",
        "blocked-uri": "https://evil.test/x.js?token=abc",
        "disposition": "enforce",
        "script-sample": "alert(1)",
        "line-number": 7,
        "column-number": 3,
        "source-file": "https://helpdesk.test:8443/a.js",
    }
    c.update(extra)
    return {"csp-report": c}


def to(tipo="csp-violation", **cuerpo):
    b = {
        "documentURL": "https://helpdesk.test:8443/p/?a=b",
        "effectiveDirective": "script-src-elem",
        "blockedURL": "inline",
        "disposition": "enforce",
        "sample": "x",
        "lineNumber": 2,
        "columnNumber": 5,
        "sourceFile": None,
    }
    b.update(cuerpo)
    return {"type": tipo, "url": "https://helpdesk.test:8443/p/", "body": b}


@override_settings(LAB=cargar({}))
class Base(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.url = reverse("csp_report")

    def enviar(self, cuerpo, tipo=URI, cliente=None, **extra):
        if not isinstance(cuerpo, (bytes, str)):
            cuerpo = json.dumps(cuerpo)
        extra.setdefault("HTTP_HOST", HOST)
        return (cliente or self.client).post(self.url, cuerpo, content_type=tipo,
                                             secure=True, **extra)

    def eventos(self, cm):
        return [json.loads(r.getMessage()) for r in cm.records]


class AceptacionTests(Base):
    def test_url_exacta(self):
        self.assertEqual(self.url, "/csp-report/")

    def test_report_uri_normalizado(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.enviar(uri())
        self.assertEqual((r.status_code, r.content), (204, b""))
        (e,) = self.eventos(cm)
        self.assertEqual(e["evento"], "csp_report")
        self.assertEqual(e["estado_http"], 204)
        self.assertEqual(e["documento"], "https://helpdesk.test:8443/tickets/1/")
        self.assertEqual(e["recurso_bloqueado"], "https://evil.test/x.js")
        self.assertEqual(e["directiva_violada"], "script-src")
        self.assertEqual(e["directiva_efectiva"], "script-src-elem")
        self.assertEqual(e["disposicion"], "enforce")
        self.assertEqual((e["muestra"], e["linea"], e["columna"]), ("alert(1)", 7, 3))
        self.assertEqual(e["archivo"], "https://helpdesk.test:8443/a.js")
        self.assertNotIn("secreto", json.dumps(e))
        self.assertEqual(r["X-Lab-Profile"], "C")

    def test_tipo_con_parametros_y_mayusculas(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.enviar(uri(), tipo="Application/CSP-Report; charset=utf-8")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(len(cm.records), 1)

    def test_application_json_solo_con_forma_report_uri(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            self.assertEqual(self.enviar(uri(), tipo="application/json").status_code, 204)
        self.assertEqual(len(cm.records), 1)
        with self.assertNoLogs("seguridad", "INFO"):
            self.assertEqual(self.enviar([to()], tipo="application/json").status_code, 400)

    def test_report_to_solo_csp_violation(self):
        lista = [to(), to("deprecation"), to(blockedURL="eval", effectiveDirective="script-src")]
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.enviar(lista, tipo=TO)
        self.assertEqual(r.status_code, 204)
        ev = self.eventos(cm)
        self.assertEqual(len(ev), 2)
        self.assertEqual(ev[0]["documento"], "https://helpdesk.test:8443/p/")
        self.assertEqual(ev[0]["directiva_violada"], "script-src-elem")  # = effectiveDirective
        self.assertEqual(ev[0]["recurso_bloqueado"], "inline")
        self.assertEqual((ev[0]["linea"], ev[0]["columna"], ev[0]["archivo"]), (2, 5, None))
        self.assertEqual(ev[1]["recurso_bloqueado"], "eval")

    def test_report_to_documento_desde_url_del_reporte(self):
        r = to()
        del r["body"]["documentURL"]
        with self.assertLogs("seguridad", "INFO") as cm:
            self.enviar([r], tipo=TO)
        self.assertEqual(self.eventos(cm)[0]["documento"], "https://helpdesk.test:8443/p/")

    def test_maximo_de_reportes(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.enviar([to() for _ in range(35)], tipo=TO)
        self.assertEqual(r.status_code, 204)
        self.assertEqual(len(cm.records), 20)

    def test_numeros_no_enteros_son_null(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            self.enviar(uri(**{"line-number": "7", "column-number": True}))
        e = self.eventos(cm)[0]
        self.assertIsNone(e["linea"])
        self.assertIsNone(e["columna"])


class ErroresTests(Base):
    def test_metodos(self):
        for m in ("get", "put", "delete"):
            with self.subTest(m=m):
                r = getattr(self.client, m)(self.url, secure=True, HTTP_HOST=HOST)
                self.assertEqual(r.status_code, 405)

    def test_400(self):
        casos = [
            ("{no json", URI), (b"\xff\xfe", URI), (json.dumps(uri()), "text/plain"),
            ([1], URI), ({"csp-report": []}, URI), ({"otra": {}}, URI),
            ({"a": 1}, TO), ("[1", TO), (json.dumps(uri()), ""),
        ]
        for cuerpo, tipo in casos:
            with self.subTest(cuerpo=cuerpo, tipo=tipo), self.assertNoLogs("seguridad", "INFO"):
                self.assertEqual(self.enviar(cuerpo, tipo=tipo).status_code, 400)

    def test_413_y_limite_exacto(self):
        with self.assertNoLogs("seguridad", "INFO"):
            self.assertEqual(self.enviar(b"x" * 65537).status_code, 413)
            # Content-Length declarado enorme (aunque el cuerpo real sea pequeño).
            r = self.client.post(self.url, b"{}", content_type=URI, secure=True,
                                 HTTP_HOST=HOST, CONTENT_LENGTH="10000000")
            self.assertEqual(r.status_code, 413)
        base = json.dumps(uri(**{"script-sample": "", "x": ""}))
        exacto = json.dumps(uri(**{"script-sample": "", "x": "a" * (65536 - len(base))}))
        self.assertEqual(len(exacto.encode()), 65536)
        with self.assertLogs("seguridad", "INFO"):
            self.assertEqual(self.enviar(exacto).status_code, 204)


class SinPoliticaTests(Base):
    def test_sin_csrf_ni_ct07_en_perfiles_c_y_m(self):
        for perfil in ("C", "M"):
            for sfs in (None, "cross-site", "same-site", "same-origin"):
                extra = {"HTTP_SEC_FETCH_SITE": sfs} if sfs else {}
                with self.subTest(perfil=perfil, sfs=sfs), \
                        override_settings(LAB=cargar({"LAB_PROFILE": perfil})), \
                        self.assertLogs("seguridad", "INFO") as cm:
                    r = self.enviar(uri(), HTTP_ORIGIN="https://attacker.test", **extra)
                    self.assertEqual(r.status_code, 204)
                self.assertEqual([e["evento"] for e in self.eventos(cm)], ["csp_report"])

    def test_autenticado(self):
        u = get_user_model().objects.create_user(username="csp_u")
        self.client.force_login(u)
        with self.assertLogs("seguridad", "INFO") as cm:
            self.assertEqual(self.enviar(uri()).status_code, 204)
        self.assertEqual(self.eventos(cm)[0]["usuario"], "csp_u")

    def test_sesion_expirada_no_redirige(self):
        u = get_user_model().objects.create_user(username="csp_exp")
        self.client.force_login(u)
        s = self.client.session
        s[CLAVE_AUTENTICACION] = 1
        s[CLAVE_ACTIVIDAD] = 1
        s.save()
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.enviar(uri())
        self.assertEqual(r.status_code, 204)
        self.assertEqual([e["evento"] for e in self.eventos(cm)],
                         ["sesion_expirada", "csp_report"])
        self.assertEqual(self.eventos(cm)[1]["usuario"], "anonimo")  # sesión invalidada
        # y la sesión quedó invalidada: una página protegida exige login
        r = self.client.get(reverse("tickets:lista"), secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 302)


class SaneadoTests(Base):
    def test_valores_largos_y_control(self):
        largo = "A" * 5000
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.enviar(uri(**{
                "script-sample": largo,
                "violated-directive": "scr\nipt\x00-src" + "b" * 400,
                "blocked-uri": "evil\r\n.test/" + "c" * 400,
            }), HTTP_REFERER="https://x.test/\n")
        self.assertEqual(r.content, b"")
        linea = cm.records[0].getMessage()
        self.assertNotIn("\n", linea)
        e = json.loads(linea)
        self.assertEqual(len(e["muestra"]), 100)
        self.assertEqual(len(e["directiva_violada"]), 300)
        self.assertTrue(e["directiva_violada"].startswith("script-src"))
        self.assertLessEqual(len(e["recurso_bloqueado"]), 300)
        self.assertNotIn("\r", e["recurso_bloqueado"])

    def test_respuesta_no_refleja_el_cuerpo(self):
        marca = "MARCA-UNICA-ZZZ"
        for cuerpo, tipo in ((uri(**{"script-sample": marca}), URI), ("{" + marca, URI),
                             (marca, "text/plain"), ([to(sample=marca)], TO)):
            r = self.enviar(cuerpo, tipo=tipo)
            self.assertNotIn(marca.encode(), r.content)
            self.assertNotIn("text/html", r.get("Content-Type", ""))


class SinEscrituraTests(Base):
    def test_no_crea_filas(self):
        def filas():
            return {m._meta.label: m.objects.count() for m in apps.get_models()}
        antes = filas()
        self.enviar(uri())
        self.enviar([to()], tipo=TO)
        self.enviar("{mal")
        self.assertEqual(filas(), antes)

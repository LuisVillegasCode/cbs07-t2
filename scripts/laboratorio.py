"""Arranque local de Django: sin Docker CLI, sin migraciones ni cambios de datos."""
from datetime import datetime
import fcntl
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


class Fallo(RuntimeError):
    pass


class Interrupcion(Exception):
    def __init__(self, senal):
        self.senal = senal


class Salida:
    def __init__(self, terminal, archivo):
        self.terminal, self.archivo = terminal, archivo

    def write(self, texto):
        self.terminal.write(texto)
        self.archivo.write(texto)
        self.flush()
        return len(texto)

    def flush(self):
        self.terminal.flush()
        self.archivo.flush()


def exigir(condicion, mensaje):
    if not condicion:
        raise Fallo(mensaje)


def detener(proceso):
    """Solo el grupo del hijo propio, creado con start_new_session=True."""
    if proceso is None or proceso.poll() is not None:
        return
    try:
        os.killpg(proceso.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proceso.wait(timeout=4)
    except subprocess.TimeoutExpired:
        os.killpg(proceso.pid, signal.SIGKILL)
        proceso.wait(timeout=2)


def diagnostico(error, nombre=None):
    """Clasifica un error de red/TLS: devuelve 'causa. Acción: acción'."""
    while isinstance(error, urllib.error.URLError) and isinstance(error.reason, BaseException):
        error = error.reason
    sitio = f" ({nombre})" if nombre else ""
    if isinstance(error, PermissionError):
        return (f"el certificado .local/caddy-root.crt no es legible por el usuario node{sitio}: {error}. "
                "Acción: dentro de Personal ejecuta sudo chmod 0644 .local/caddy-root.crt "
                "(solo ese archivo; es el certificado público de la CA, no una clave privada; "
                "no uses chmod recursivo; las claves privadas permanecen en el volumen de Caddy)")
    if isinstance(error, ssl.SSLCertVerificationError):
        return (f"la CA exportada no coincide con la que usa Caddy (¿volumen recreado?){sitio}: {error}. "
                "Acción: reexporta el certificado público de la CA desde el volumen de Caddy en WSL "
                "hacia .local/caddy-root.crt")
    if isinstance(error, ssl.SSLError):
        return (f"el contenido de .local/caddy-root.crt no es un PEM válido{sitio}: {error}. "
                "Acción: reexporta el certificado público de la CA (root.crt) desde el volumen de Caddy "
                "en WSL hacia .local/caddy-root.crt")
    if isinstance(error, socket.gaierror):
        return (f"fallo de DNS al resolver {nombre or 'el nombre'}: {error}. "
                "Acción: comprueba que Caddy está en marcha y con alias en cbs07-t2-net; "
                "en WSL ejecuta docker compose --env-file /dev/null ps -a")
    if isinstance(error, (ConnectionRefusedError, TimeoutError, socket.timeout)):
        return (f"no hay conexión con Caddy{sitio}: {error or type(error).__name__}. "
                "Acción: Caddy está detenido o el puerto 8443 no está publicado; "
                "en WSL ejecuta docker compose --env-file /dev/null ps -a y revisa logs caddy")
    return f"{error}. Acción: revisa DNS, Caddy y el certificado del laboratorio"


def http(url, contexto=None, headers=None):
    manejadores = [urllib.request.ProxyHandler({})]
    if contexto is not None:
        manejadores.append(urllib.request.HTTPSHandler(context=contexto))
    solicitud = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.build_opener(*manejadores).open(solicitud, timeout=4) as respuesta:
            cuerpo = respuesta.read(131072)
            exigir(respuesta.status == 200, f"{url}: HTTP {respuesta.status}.")
            return cuerpo
    except urllib.error.HTTPError as error:
        accion = "Revisa la red y el proxy Caddy → cbs07-app:8000." if error.code == 502 else "Revisa rutas, plantillas y django.log."
        raise Fallo(f"{url}: HTTP {error.code}. {accion}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise Fallo(f"{url}: {diagnostico(error, urllib.parse.urlsplit(url).hostname)}") from error


ACCION_CADDY = ("En WSL: recrea Caddy con el compose actualizado: "
                "docker compose --env-file /dev/null up -d caddy")
TOTAL_ETAPAS = 9


def http_estatico(url, contexto):
    """GET del estático vía Caddy. Devuelve (estado, cabeceras, cuerpo) sin lanzar por HTTP != 200."""
    manejadores = [urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=contexto)]
    try:
        with urllib.request.build_opener(*manejadores).open(urllib.request.Request(url), timeout=4) as r:
            return r.status, r.headers, r.read(1048576)
    except urllib.error.HTTPError as error:
        return error.code, error.headers, b""
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise Fallo(f"{url}: {diagnostico(error, urllib.parse.urlsplit(url).hostname)}") from error


def comprobar_estatico_caddy(contexto):
    url = "https://helpdesk.test:8443/static/tickets/borrador.js"
    estado, cabeceras, _ = http_estatico(url, contexto)
    tipo = (cabeceras.get("Content-Type") or "").split(";")[0].strip().lower()
    por_django = cabeceras.get("X-Lab-Profile") is not None
    exigir(estado == 200 and not por_django and tipo in ("application/javascript", "text/javascript"),
           f"{url}: HTTP {estado}, Content-Type {tipo or 'ausente'}"
           f"{', respuesta de Django' if por_django else ''}; se esperaba 200 con JavaScript servido por Caddy. "
           f"Acción: {ACCION_CADDY}")
    print(f"OK estáticos vía Caddy: HTTP 200, Content-Type {tipo}")


def sha256(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def salud(cuerpo):
    try:
        datos = json.loads(cuerpo)
    except (ValueError, TypeError) as error:
        raise Fallo("La respuesta de /salud/ no es JSON válido.") from error
    exigir(
        datos.get("servicio") == "helpdesk"
        and datos.get("https") is True
        and datos.get("host") == "helpdesk.test:8443",
        "La salud no confirma helpdesk y el proxy HTTPS. Revisa SECURE_PROXY_SSL_HEADER.",
    )


def ejecutar(log_dir):
    proceso = None
    salida_django = None
    etapa_actual = 0

    def etapa(texto):
        nonlocal etapa_actual
        etapa_actual += 1
        print(f"\n[{etapa_actual}/{TOTAL_ETAPAS}] {texto}")

    try:
        etapa("Contenedor Personal y configuración del proyecto")
        exigir(Path("/.dockerenv").exists() and RAIZ == Path("/workspaces/cbs07-t2"), "Ejecuta este lanzador dentro del Dev Container Personal.")
        exigir(os.geteuid() == 1000, "Se esperaba el usuario node con UID 1000; no ejecutes con sudo.")
        exigir(not (RAIZ / ".env").exists(), "El secreto debe estar en .local/django.env, sin .env en la raíz.")
        exigir((RAIZ / ".local/django.env").is_file(), "Falta .local/django.env; revisa la adaptación.")
        print(f"Contenedor: {socket.gethostname()}; usuario efectivo: {os.geteuid()}")
        manifiesto = RAIZ / ".local/infraestructura.json"
        exigir(manifiesto.is_file(), "Falta la comprobación de WSL. Reabre el contenedor con la configuración Compose adaptada.")
        infraestructura = json.loads(manifiesto.read_text(encoding="utf-8"))
        print(f"Última comprobación del host: {infraestructura['verificado_utc']}")
        print(f"Contexto registrado: {infraestructura['contexto']}; imagen Caddy: {infraestructura['imagen_caddy']}")
        print("El registro anterior es una comprobación de apertura; la disponibilidad se comprueba ahora.")

        etapa("Python y dependencias de la aplicación")
        exigir(sys.version_info[:3] == (3, 13, 18), "Se esperaba Python 3.13.18 para conservar la .venv existente.")
        exigir(Path(sys.prefix).resolve() == (RAIZ / ".venv").resolve(), "Python no pertenece a la .venv del proyecto.")
        import django
        import sqlite3
        import csp
        import dotenv
        exigir(django.VERSION[:2] == (5, 2), "Se esperaba Django 5.2.")
        exigir(importlib.metadata.version("django-csp") == "4.0", "Se esperaba django-csp 4.0.")
        resultado = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
        print(resultado.stdout.strip())
        exigir(resultado.returncode == 0, "pip check falló: " + resultado.stderr.strip())
        print(f"Python {sys.version.split()[0]}; Django {django.get_version()}; SQLite {sqlite3.sqlite_version}")

        etapa("Django, SQLite y migraciones")
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        django.setup()
        from django.core.management import call_command
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        exigir(connection.vendor == "sqlite", "Se esperaba SQLite.")
        from django.conf import settings
        base = Path(connection.settings_dict["NAME"]).resolve()
        exigir(base == Path(settings.LABORATORIO_SQLITE) and base.is_file(),
               f"No existe la SQLite configurada ({base.relative_to(RAIZ)}); no se creará otra base automáticamente. "
               "Acción: revisa LAB_DB_PATH o prepárala con migrate y preparar_laboratorio.")
        print(f"Perfil efectivo: {settings.LAB.perfil}; DEBUG activo: {settings.DEBUG}")
        print(f"LAB_DB_PATH efectivo: {base.relative_to(RAIZ)}")
        try:
            call_command("check")
            ejecutor = MigrationExecutor(connection)
            ejecutor.loader.check_consistent_history(connection)
            exigir(not ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes()), "Migraciones pendientes. Revisa y ejecuta .venv/bin/python manage.py migrate dentro del contenedor.")
        finally:
            connection.close()
        print("Esquema verificado; no se aplicaron migraciones ni se cargaron datos.")

        etapa("Estáticos de Django (collectstatic)")
        resultado = subprocess.run([sys.executable, "manage.py", "collectstatic", "--noinput"],
                                   cwd=RAIZ, capture_output=True, text=True)
        exigir(resultado.returncode == 0,
               "collectstatic falló: " + (resultado.stderr.strip().splitlines() or ["sin detalle"])[-1]
               + ". Acción: ejecuta .venv/bin/python manage.py collectstatic --noinput y revisa permisos de staticfiles/.")
        print(resultado.stdout.strip().splitlines()[-1] if resultado.stdout.strip() else "collectstatic ejecutado")
        origen = RAIZ / "tickets/static/tickets/borrador.js"
        copia = RAIZ / "staticfiles/tickets/borrador.js"
        exigir(copia.is_file(), "Falta staticfiles/tickets/borrador.js tras collectstatic. "
                                "Acción: revisa STATIC_ROOT y que tickets/static/tickets/borrador.js exista.")
        exigir(sha256(origen) == sha256(copia), "staticfiles/tickets/borrador.js no coincide (sha256) con tickets/static/tickets/borrador.js. "
                                                "Acción: ejecuta collectstatic de nuevo y revisa que nada modifique staticfiles/.")
        print("staticfiles/tickets/borrador.js coincide con el original (sha256).")

        etapa("DNS, Caddy y sitios HTTPS estáticos")
        certificado = RAIZ / ".local/caddy-root.crt"
        exigir(certificado.is_file(), "Falta el certificado público .local/caddy-root.crt.")
        try:
            with certificado.open("rb"):
                pass
            contexto = ssl.create_default_context(cafile=str(certificado))
        except (OSError, ssl.SSLError) as error:
            raise Fallo(diagnostico(error)) from error
        for nombre in ("helpdesk.test", "attacker.test", "evil.helpdesk.test"):
            try:
                ips = sorted({r[4][0] for r in socket.getaddrinfo(nombre, 8443, type=socket.SOCK_STREAM)})
            except OSError as error:
                raise Fallo(diagnostico(error, nombre)) from error
            print(f"{nombre}: {', '.join(ips)}")
        for nombre in ("attacker.test", "evil.helpdesk.test"):
            cuerpo = http(f"https://{nombre}:8443/", contexto)
            exigir(f"<h1>{nombre}</h1>".encode() in cuerpo, f"Contenido inesperado en {nombre}. Revisa el montaje de sites/.")
            (log_dir / f"{nombre}.html").write_bytes(cuerpo)
            print(f"OK HTTPS: {nombre}:8443 (CA verificada)")

        etapa("Puerto de Django disponible")
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", 8000))
            except OSError as error:
                raise Fallo("Puerto 8000 ocupado. Detén el Django manual o el lanzador anterior con Ctrl+C.") from error

        etapa("Inicio de Django y comprobación interna")
        salida_django = (log_dir / "django.log").open("w", encoding="utf-8")
        proceso = subprocess.Popen(
            [sys.executable, "manage.py", "runserver", "0.0.0.0:8000", "--noreload"],
            cwd=RAIZ, stdout=salida_django, stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONUNBUFFERED": "1"}, start_new_session=True,
        )
        limite = time.monotonic() + 25
        ultimo_error = ""
        while True:
            exigir(proceso.poll() is None, "Django terminó durante el arranque. Revisa django.log.")
            try:
                salud(http("http://127.0.0.1:8000/salud/", headers={"Host": "helpdesk.test:8443", "X-Forwarded-Proto": "https"}))
                break
            except Fallo as error:
                ultimo_error = str(error)
            exigir(time.monotonic() < limite, f"Django no respondió a tiempo: {ultimo_error}")
            time.sleep(0.5)
        print("Django responde en el puerto interno 8000.")

        etapa("Proxy HTTPS y formulario de acceso")
        cuerpo = http("https://helpdesk.test:8443/salud/", contexto)
        salud(cuerpo)
        (log_dir / "salud.json").write_bytes(cuerpo)
        cuerpo = http("https://helpdesk.test:8443/login/", contexto)
        exigir(b'name="username"' in cuerpo, "No se recibió el formulario de acceso esperado.")
        (log_dir / "login.html").write_bytes(cuerpo)
        print("Helpdesk confirma HTTPS y responde con el formulario de acceso.")
        comprobar_estatico_caddy(contexto)

        etapa("Laboratorio activo y supervisión")
        print("\nLABORATORIO ACTIVO")
        for url in ("https://helpdesk.test:8443/login/", "https://attacker.test:8443/", "https://evil.helpdesk.test:8443/"):
            print("  " + url)
        print(f"Registros: {log_dir}")
        print("Ctrl+C detiene solo este Django. Cierra la ventana Personal para detener app y Caddy.")
        print("HTTPS se comprobó desde el contenedor; confirma el acceso en Windows.")
        print("Durante la sesión se vigilan Django y el puerto Caddy, sin generar peticiones HTTP de prueba periódicas.")
        while True:
            exigir(proceso.poll() is None, "Django se detuvo. Consulta django.log.")
            try:
                with socket.create_connection(("helpdesk.test", 8443), timeout=3):
                    pass
            except OSError as error:
                raise Fallo("Caddy dejó de ser accesible. En WSL revisa docker compose --env-file /dev/null ps -a y logs caddy.") from error
            time.sleep(2)
    except Fallo as error:
        print(f"\nERROR en etapa {etapa_actual}: {error}")
        return 1
    finally:
        anteriores = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        try:
            for s in anteriores:
                signal.signal(s, signal.SIG_IGN)
            detener(proceso)
            if salida_django is not None:
                salida_django.close()
            if proceso is not None:
                print("Django iniciado por este lanzador: detenido.")
        finally:
            for s, manejador in anteriores.items():
                signal.signal(s, manejador)


def main():
    os.chdir(RAIZ)
    (RAIZ / ".local/arranques").mkdir(parents=True, exist_ok=True)
    with (RAIZ / ".local/personal.lock").open("a") as bloqueo:
        try:
            fcntl.flock(bloqueo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Ya hay un lanzador Personal activo. Usa su terminal.")
            return 1
        log_dir = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-personal-"), dir=RAIZ / ".local/arranques"))
        original = sys.stdout
        with (log_dir / "lanzador.log").open("w", encoding="utf-8") as archivo:
            sys.stdout = Salida(original, archivo)
            try:
                def interrumpir(senal, _):
                    raise Interrupcion(senal)
                for senal in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                    signal.signal(senal, interrumpir)
                print(f"CBS07 T2 · arranque desde Personal\nRegistros: {log_dir}")
                return ejecutar(log_dir)
            except Interrupcion as error:
                print("\nArranque/sesión interrumpidos por el usuario.")
                return 128 + error.senal
            except Exception:
                traceback.print_exc(file=archivo)
                print(f"\nERROR inesperado: consulta {log_dir / 'lanzador.log'}")
                return 1
            finally:
                print(f"Registros conservados: {log_dir}")
                sys.stdout = original


if __name__ == "__main__":
    raise SystemExit(main())

"""Ejecutor de pruebas que aísla el registro de seguridad.

Al preparar el entorno de pruebas se retiran del logger "seguridad" sus handlers
de archivo (logs/security.jsonl) y de stdout, y se deja un NullHandler. Así la
suite no escribe en el archivo real ni imprime JSON. ``assertLogs("seguridad")``
sigue funcionando (instala su propio handler temporal). Al terminar se restauran.
Se activa con TEST_RUNNER en settings.
"""
import logging

from django.test.runner import DiscoverRunner


class EjecutorAislado(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        log = logging.getLogger("seguridad")
        self._handlers_seguridad = list(log.handlers)
        for h in self._handlers_seguridad:
            log.removeHandler(h)
        self._nulo = logging.NullHandler()
        log.addHandler(self._nulo)

    def teardown_test_environment(self, **kwargs):
        log = logging.getLogger("seguridad")
        log.removeHandler(self._nulo)
        for h in self._handlers_seguridad:
            log.addHandler(h)
        super().teardown_test_environment(**kwargs)

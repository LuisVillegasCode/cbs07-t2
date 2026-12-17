"""Handler de archivo para el registro de seguridad (logs/security.jsonl)."""
import logging.handlers
import os


def _abrir_0600(ruta, banderas):
    return os.open(ruta, banderas, 0o600)


class ArchivoSeguro(logging.handlers.WatchedFileHandler):
    """Archivo en modo append (utf-8), creado con permisos 0600 (sujetos a umask).

    Se abre de forma diferida: no se crea ningún archivo hasta el primer evento.
    Un error de escritura lo captura el logging estándar (handleError) y no se
    propaga a la petición.
    """

    def __init__(self, filename, encoding="utf-8", delay=True):
        super().__init__(filename, mode="a", encoding=encoding, delay=delay)

    def _open(self):
        return open(self.baseFilename, self.mode, encoding=self.encoding,
                    errors=self.errors, opener=_abrir_0600)

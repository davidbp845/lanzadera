"""Preferencias del panel en `preferencias.toml`, que solo escribe la página Configuración."""

import tomllib
from pathlib import Path

CABECERA = "# Preferencias del panel. Las escribe la página Configuración.\n"


def ayuda(ruta: Path) -> bool:
    """Si se pinta la ayuda en pantalla; sin fichero o sin la clave, sí."""
    if not ruta.exists():
        return True
    return tomllib.loads(ruta.read_text(encoding="utf-8")).get("ayuda") is not False


def guardar_ayuda(ruta: Path, activa: bool) -> None:
    ruta.write_text(f"{CABECERA}ayuda = {'true' if activa else 'false'}\n", encoding="utf-8")

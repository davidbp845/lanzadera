"""Textos visibles del panel en español, català e inglés: un catálogo por idioma en `textos/`.

Las claves son `seccion.clave` (o la palabra sola); los huecos `{nombre}` se rellenan con
`str.format`. El idioma se pasa en cada llamada: un valor global de módulo lo compartirían las
sesiones abiertas a la vez.
"""

import logging
import tomllib
from functools import cache
from pathlib import Path

CARPETA = Path(__file__).resolve().parent / "textos"
POR_DEFECTO = "es"


@cache
def catalogo(idioma: str) -> dict[str, str]:
    with (CARPETA / f"{idioma}.toml").open("rb") as f:
        contenido = tomllib.load(f)
    textos = {}
    for seccion, valor in contenido.items():
        if isinstance(valor, str):
            textos[seccion] = valor
        else:
            textos.update({f"{seccion}.{clave}": texto for clave, texto in valor.items()})
    return textos


def texto(idioma: str, clave: str, **huecos) -> str:
    plantilla = catalogo(idioma).get(clave)
    if plantilla is None:
        logging.getLogger(__name__).warning("Falta el texto %r en %r", clave, idioma)
        plantilla = catalogo(POR_DEFECTO)[clave]
    return plantilla.format(**huecos) if huecos else plantilla

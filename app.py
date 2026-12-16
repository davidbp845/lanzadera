import html
import json
import os
import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

import actividad
import adrs
import demo
import github
import graficos
import idioma
import negocios as negocios_hf
import ram
import vps
from config import paths, preferencias, prioridades
from config.proyectos import cargar as cargar_registro
from config.proyectos import url_enlace
from config.vps import cargar as cargar_servidores

# Demo pública de solo lectura (ADR-0010): nada de lo que consulta el sistema se ejecuta;
# cada función que lo haría devuelve los datos de demo.py.
DEMO = paths.demo()
REPO_PUBLICO = "https://github.com/davidbp845/lanzadera"


def _idioma() -> str:
    # El selector del lateral guarda el idioma en session_state; antes de pintarlo, el de por defecto.
    return st.session_state.get("idioma") or paths.idioma()


def t(clave: str, **huecos) -> str:
    return idioma.texto(_idioma(), clave, **huecos)


# En la demo, la elección de la ayuda dura la sesión y no se escribe.
AYUDA_DEMO = "ayuda_demo"


def con_ayuda() -> bool:
    return st.session_state.get(AYUDA_DEMO, True) if DEMO else preferencias.ayuda(paths.preferencias())


def ayuda(texto: str) -> None:
    """Explicación en pantalla; los avisos, errores y recuentos no pasan por aquí."""
    if con_ayuda():
        st.caption(texto)


def pista(texto: str | None) -> str | None:
    """Texto de un `help=`."""
    return texto if con_ayuda() else None


def _md(texto: str) -> str:
    # Los nombres salen del registro: sin escapar, un `_`, `*` o `:` les cambiaría el formato.
    return re.sub(r"([\\`*_\[\]~$:<>#|])", r"\\\1", texto)


def _numero(texto: str) -> str:
    # Coma decimal en español y catalán; punto en inglés.
    return texto.replace(",", ".") if _idioma() == "en" else texto


# En la demo, DEMO en la pestaña para no confundirla con el panel de verdad abierto al lado.
TITULO_APP = f"{t('app.nombre')} DEMO" if DEMO else t("app.nombre")
# Todas las páginas en ancho: tablas, rejilla del VPS, gráficos y los enlaces completos.
st.set_page_config(page_title=TITULO_APP, page_icon=":material/rocket_launch:", layout="wide")
# Streamlit pinta las leyendas semitransparentes; sin opción de tema para la opacidad.
st.html('<style>.stMarkdown [data-testid="stCaptionContainer"] { opacity: 1; }</style>')

# El registro de proyectos y los enlaces son datos del contenedor (../datos), no
# código (ADR-0001); aquí solo se cargan.
REGISTRO = cargar_registro()
PROYECTOS = REGISTRO["proyectos"]
# Los que tienen app (puerto o proceso): los únicos que cuentan en Local (puertos y RAM).
PROYECTOS_CON_APP = [p for p in PROYECTOS if p["puerto"] is not None or p["proceso"]]
WINDOWS = os.name == "nt"
HERUKA_FLOW = REGISTRO["heruka_flow"]
INTENTOS_ESPERA_NEGOCIOS = REGISTRO["intentos_negocios"]
HERUKA_LIFE_SINGLE = REGISTRO["heruka_life_single"]
# Sin `[negocios]` en el registro no hay filas de negocios ni nada de heruka-flow en el panel.
CON_NEGOCIOS = HERUKA_FLOW is not None
# Carpetas de las que se leen GitHub y la actividad: la de cada proyecto (`ruta_github` o `ruta`)
# y, si lo hay, heruka-flow (las de los negocios se suman en cada consulta: dependen de
# `dev_up.sh --listar`).
RUTAS_REPOS = [p["path_github"] for p in PROYECTOS if p["path_github"]] + ([HERUKA_FLOW] if CON_NEGOCIOS else [])
ENLACES_CSV = paths.enlaces()
# Slug de la fila de todos los negocios (la de heruka-flow): su GitHub en la demo y su prioridad.
SLUG_NEGOCIOS = "negocios"
# En la demo, el GitHub de cada proyecto se busca por su slug en demo/estado.toml.
SLUG_POR_RUTA = {str(p["path_github"]): p["slug"] for p in PROYECTOS if p["path_github"]} | (
    {str(HERUKA_FLOW): SLUG_NEGOCIOS} if CON_NEGOCIOS else {}
)


def _puerto_activo(puerto: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    if DEMO:
        return demo.puerto_activo(puerto)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, puerto)) == 0


def _pids_de_proceso(proyecto: dict) -> set[int]:
    return ram.raices_de_proceso(proyecto["proceso"], ram.leer_procesos())


def esta_activo(proyecto: dict) -> bool | None:
    """`None` si el proyecto no tiene puerto ni proceso: sin app, no tiene estado (ADR-0014, ADR-0017)."""
    if proyecto["puerto"] is not None:
        return _puerto_activo(proyecto["puerto"])
    if proyecto["proceso"]:
        # La demo no mira los procesos del sistema (ADR-0010).
        return False if DEMO else bool(_pids_de_proceso(proyecto))
    return None


def _esperar_activo(proyecto: dict, activo_esperado: bool, intentos: int = 20, espera: float = 0.5) -> None:
    """Como `_esperar_puerto`, por el puerto principal o, sin él, por `proceso`."""
    if proyecto["puerto"] is not None:
        _esperar_puerto(proyecto["puerto"], activo_esperado, intentos, espera)
        return
    for _ in range(intentos):
        if esta_activo(proyecto) == activo_esperado:
            return
        time.sleep(espera)


def _esperar_puerto(puerto: int, activo_esperado: bool, intentos: int = 20, espera: float = 0.5) -> None:
    # Da tiempo a que streamlit termine de arrancar/parar antes de que el
    # siguiente rerun pinte el semáforo; si no, el rerun ve el estado viejo.
    for _ in range(intentos):
        if _puerto_activo(puerto) == activo_esperado:
            return
        time.sleep(espera)


def iniciar(proyecto: dict) -> None:
    # Los interruptores ya salen deshabilitados en la demo; esto es por si un fallo de la UI llegara aquí.
    if DEMO:
        return
    # "env" es un override puntual (p. ej. un CONFIG_PATH propio) sobre el
    # entorno heredado, no un reemplazo — igual que dotenv, que nunca pisa
    # una variable ya presente en el proceso.
    env = {**os.environ, **proyecto.get("env", {})}
    # Desligado del launcher para que sobreviva a un reinicio del panel: en Linux, sesión
    # propia; en Windows, grupo de procesos propio (ADR-0017).
    separado = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
    subprocess.Popen(
        proyecto["cmd"],
        cwd=proyecto["path"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
        **separado,
    )
    # Por defecto _esperar_puerto espera como mucho 10s (intentos=20 x
    # espera=0.5s) — de sobra para la mayoría, pero Heruka Consola tarda
    # ~14s en que el backend LangGraph termine de importar el grafo (ver
    # comentario en su entrada de PROYECTOS). Sin este override, el toggle
    # vuelve a "parado" antes de que el puerto responda de verdad.
    intentos = proyecto.get("intentos_espera_inicio", 20)
    _esperar_activo(proyecto, activo_esperado=True, intentos=intentos)
    # Proyectos multi-servicio (p. ej. Heruka Life) listan cada puerto en
    # "enlaces" para mostrar varios enlaces en la UI — pero eso no
    # garantiza que "puerto" sea el último en estar listo: el panel de
    # Heruka Life abre su puerto casi al instante mientras frontend/backend
    # tardan bastante más (visto en logs/{frontend,backend}.log: ~12s y
    # ~36s respectivamente, el backend por el import pesado de
    # sentence-transformers para los embeddings del RAG). Sin esto, el
    # toggle se pone verde y los enlaces aparecen antes de que frontend/
    # backend respondan de verdad.
    # Un puerto puede repetirse en varios enlaces (la app y su admin en otro host): se espera una vez.
    puertos_enlaces = dict.fromkeys(puerto for _etiqueta, puerto, *_ in proyecto.get("enlaces", []))
    for puerto_enlace in puertos_enlaces:
        if puerto_enlace != proyecto["puerto"]:
            _esperar_puerto(puerto_enlace, activo_esperado=True, intentos=intentos)


def detener(proyecto: dict) -> None:
    if DEMO:
        return
    cmd_detener = proyecto.get("cmd_detener")
    if cmd_detener is not None:
        # Proyectos con su propio script de parada (p. ej. dev_down.sh de
        # Heruka Life, pensado para el caso de varios procesos arrancados
        # en background): se le delega la parada en vez de matar por puerto.
        subprocess.run(
            cmd_detener,
            check=False,
            cwd=proyecto["path"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _esperar_activo(proyecto, activo_esperado=False)
        return

    if proyecto["puerto"] is not None:
        pid = ram.pid_en_puerto(proyecto["puerto"])
        pids = set() if pid is None else {pid}
    else:
        pids = _pids_de_proceso(proyecto)
    if not pids:
        return
    for pid in pids:
        ram.terminar(pid, windows=WINDOWS)
    _esperar_activo(proyecto, activo_esperado=False)


def cargar_enlaces() -> pd.DataFrame:
    if not ENLACES_CSV.exists():
        return pd.DataFrame(columns=["descripcion", "enlace", "etiquetas"])
    df = pd.read_csv(ENLACES_CSV).fillna("")
    if "etiquetas" not in df.columns:
        df["etiquetas"] = ""
    return df


# Proyecto · prioridad · puerto · estado · enlaces · GitHub · interruptor (cabecera y filas).
# GitHub, la más ancha: repositorio · tablero y cinco pastillas tienen que caber en una línea.
# Prioridad, lo justo para «↑ 5 ↓» cuando la tabla se ordena por ella.
COLUMNAS_LANZADERA = [2.4, 1, 0.8, 1.2, 1.6, 4, 0.6]

# Anchos de la tabla (no de la ventana) a partir de los que se ve el ancho intermedio y el de
# escritorio; por debajo, el móvil (#24).
ANCHO_INTERMEDIO = 640
ANCHO_ESCRITORIO = 880
_PESOS_ESCRITORIO = "\n".join(
    f'  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child({i}) '
    f"{{ display: flex; flex: {peso} 1 0; }}"
    for i, peso in enumerate(COLUMNAS_LANZADERA, start=1)
)
# Streamlit no tiene tablas con widgets dentro: cada fila es un contenedor con key, y
# su clase st-key-<key> permite el fondo de cabecera y el efecto cebra.
ESTILO_TABLA_LANZADERA = f"""<style>
.st-key-cabecera_lanzadera, [class*="st-key-fila_par_"], [class*="st-key-fila_impar_"] {{
  padding: 0.55rem 0.6rem;
  border-radius: 0.4rem;
  gap: 0;
}}
/* Streamlit compensa el margen del párrafo con un margin-bottom negativo; en la celda de
   GitHub (HTML, sin párrafo) eso descuadra el centrado y la saca del fondo de la fila. */
.st-key-cabecera_lanzadera [data-testid="stMarkdownContainer"],
[class*="st-key-fila_"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0; }}
.st-key-cabecera_lanzadera [data-testid="stMarkdownContainer"] p,
[class*="st-key-fila_"] [data-testid="stMarkdownContainer"] p {{ margin: 0; }}
/* Sin hueco entre filas: si no, las blancas parecen más altas que las de la cebra. */
.st-key-tabla_lanzadera {{ gap: 0; }}
/* Prioridad, puerto, estado e interruptor no se parten ("850" / "1"). */
[class*="st-key-fila_"] [data-testid="stColumn"]:nth-child(2),
[class*="st-key-fila_"] [data-testid="stColumn"]:nth-child(3),
[class*="st-key-fila_"] [data-testid="stColumn"]:nth-child(4),
[class*="st-key-fila_"] [data-testid="stColumn"]:nth-child(7),
.st-key-cabecera_lanzadera [data-testid="stColumn"] {{ white-space: nowrap; }}
/* Una línea por proyecto a cualquier ancho: Streamlit deja saltar las columnas y, por debajo
   de 640 px de ventana, las apila. Los cortes van por el ancho de la tabla, no de la ventana
   (el menú lateral ocupa 300 px), y en cada uno se fija el ancho de cada columna.
   Móvil: nombre · punto de estado y «abrir» · interruptor. */
.st-key-tabla_lanzadera {{ container-type: inline-size; }}
:is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]) {{
  flex-wrap: nowrap;
  gap: 0.5rem;
}}
:is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"] {{ min-width: 0; width: auto; }}
:is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(1) {{ flex: 1 1 0; }}
:is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(4) {{ flex: 0 0 4.5rem; }}
:is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(7) {{ flex: 0 0 3.5rem; }}
:is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:is(:nth-child(2), :nth-child(3), :nth-child(5), :nth-child(6)) {{ display: none; }}
.st-key-cabecera_lanzadera [data-testid="stColumn"]:nth-child(4) > * {{ visibility: hidden; }}
.st-key-tabla_lanzadera .estado-texto {{ display: none; }}
/* GitHub: enlaces y pastillas, cada grupo sin partir; si no caben, las pastillas bajan enteras
   en vez de pisar el interruptor. Display y nowrap van aquí y no en línea para que cada ancho
   pueda cambiarlos. */
.st-key-tabla_lanzadera .pastilla {{ display: inline-block; }}
.st-key-tabla_lanzadera :is(.gh-enlaces, .gh-pastillas) {{ white-space: nowrap; }}
/* Intermedio: vuelven la prioridad, el texto del estado, los enlaces y GitHub, este sin
   «repositorio · tablero» ni pastillas a cero. */
@container (min-width: {ANCHO_INTERMEDIO}px) {{
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]) {{ gap: 0.75rem; }}
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(1) {{ flex: 1.2 1 0; }}
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(2) {{ display: flex; flex: 0 0 5.5rem; }}
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(4) {{ flex: 0 0 6.5rem; }}
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(5) {{ display: flex; flex: 1.2 1 0; }}
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(6) {{ display: flex; flex: 1.8 1 0; }}
  .st-key-cabecera_lanzadera [data-testid="stColumn"]:nth-child(4) > * {{ visibility: visible; }}
  .st-key-tabla_lanzadera .estado-texto {{ display: inline; }}
  .st-key-tabla_lanzadera .abrir-movil,
  .st-key-tabla_lanzadera .gh-enlaces,
  .st-key-tabla_lanzadera .pastilla-cero {{ display: none; }}
  .st-key-tabla_lanzadera .gh-pastillas {{ white-space: normal; }}
}}
/* Escritorio: todas las columnas, con los pesos de COLUMNAS_LANZADERA. */
@container (min-width: {ANCHO_ESCRITORIO}px) {{
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]) {{ gap: 1rem; }}
{_PESOS_ESCRITORIO}
  .st-key-tabla_lanzadera .gh-enlaces {{ display: inline; }}
  .st-key-tabla_lanzadera .pastilla-cero {{ display: inline-block; }}
  .st-key-tabla_lanzadera .gh-pastillas {{ white-space: nowrap; }}
  /* «esta app» no se parte y la columna, la más estrecha, se quedaría corta. */
  :is(.st-key-cabecera_lanzadera, [class*="st-key-fila_"]) [data-testid="stColumn"]:nth-child(7) {{ min-width: 3rem; }}
}}
.st-key-cabecera_lanzadera {{ background: rgba(246, 51, 102, 0.12); }}
/* Las cabeceras ordenables son botones terciarios: en negrita y sin relleno, como GitHub. */
.st-key-cabecera_lanzadera button {{ padding: 0; min-height: 0; }}
.st-key-cabecera_lanzadera button p {{ font-weight: 600; }}
[class*="st-key-fila_impar_"] {{ background: light-dark(rgba(49, 51, 63, 0.05), rgba(250, 250, 250, 0.05)); }}
</style>"""


@st.cache_data(ttl=3600)
def _github(path: str) -> tuple[str | None, tuple[str, int] | None]:
    # Leer git y CLAUDE.md de cada proyecto en cada rerun (cada interruptor) sobra: cambian muy poco.
    if DEMO:
        # Las carpetas de los negocios no están en el registro: su slug es su id, el nombre de la carpeta.
        return demo.repositorio_y_tablero(SLUG_POR_RUTA.get(path, Path(path).name))
    return github.repositorio(Path(path)), github.tablero_id(Path(path), paths.raiz_data())


@st.cache_data(ttl=600, show_spinner=False)
def _recuentos_en_cache(tableros: tuple[tuple[str, int], ...]) -> dict[tuple[str, int], dict | None]:
    # Una consulta por tablero, todas a la vez (~0,6 s cada una); el buscador no las repite.
    consultar = demo.recuento if DEMO else github.recuento
    with ThreadPoolExecutor() as hilos:
        return dict(zip(tableros, hilos.map(lambda tablero: consultar(*tablero), tableros), strict=True))


def _recuentos(tableros: tuple[tuple[str, int], ...]) -> dict[tuple[str, int], dict | None]:
    recuentos = _recuentos_en_cache(tableros)
    # Un fallo de `gh` (sin red al arrancar) no se guarda: el siguiente rerun vuelve a consultar.
    if None in recuentos.values():
        _recuentos_en_cache.clear(tableros)
    return recuentos


def _actualizar_tableros() -> None:
    # También _github: un tablero recién añadido a un CLAUDE.md no saldría hasta que caducara su hora.
    _github.clear()
    _recuentos_en_cache.clear()


def _tableros() -> tuple[tuple[str, int], ...]:
    rutas = RUTAS_REPOS + [ruta for _nombre, ruta in _carpetas_negocios()]
    return tuple(sorted({t for ruta in rutas if (t := _github(str(ruta))[1])}))


# Color de cada estado del tablero, en el orden de github.ESTADOS, el mismo que el del
# gráfico de issues; un cero va en gris.
COLORES_ESTADO = graficos.COLORES_ESTADO
GRIS_ESTADO = "#8a8a8a"
# La píldora de orden por issues abiertos: el color del texto, porque no es un estado.
COLOR_ABIERTOS = graficos.TEXTO
# Valor interno de esa píldora; las de estado guardan "↓ <estado>".
ORDEN_ABIERTOS = "abiertos"


# La pastilla In progress parpadea mientras una sesión de Claude Code trabaja en uno de sus
# issues, con un borde oscuro para que destaque entre las demás; sin animación si el sistema
# pide menos movimiento. El borde va por dentro (outline) para no cambiar el ancho de la fila.
ESTILO_LATIDO = """<style>
@keyframes latido { from { opacity: 1; } to { opacity: 0.35; } }
.latido { outline: 2px solid light-dark(#31333F, #FAFAFA); outline-offset: -2px; animation: latido 0.9s ease-in-out infinite alternate; }
@media (prefers-reduced-motion: reduce) {
  .latido { animation: none; }
}
</style>"""


def _pastillas(cuenta: dict) -> str:
    # HTML propio: las pastillas de markdown (:color-badge[]) no dejan cambiar tamaño ni ancho.
    # Texto del tema sobre el color aclarado: amarillo y aqua no llegan a 3:1 como color de texto.
    en_curso = cuenta.get("en_curso", [])
    pastillas = []
    for estado, color in zip(github.ESTADOS, COLORES_ESTADO, strict=True):
        texto, fondo = (
            (graficos.TEXTO, graficos.fondo_suave(color, 30)) if cuenta[estado] else (GRIS_ESTADO, "#8a8a8a1a")
        )
        titulo, clases = estado, ["pastilla"] if cuenta[estado] else ["pastilla", "pastilla-cero"]
        if estado == "In progress" and en_curso:
            titulo = f"{estado} · {t('en_curso')}: {', '.join(en_curso)}"
            clases.append("latido")
        pastillas.append(
            f'<span class="{" ".join(clases)}" title="{html.escape(titulo)}" style="min-width:2.1em;'
            f"margin-left:0.3em;padding:0.1em 0.45em;border-radius:0.6em;text-align:center;font-weight:600;"
            f'font-variant-numeric:tabular-nums;color:{texto};background:{fondo}">{cuenta[estado]}</span>'
        )
    return "".join(pastillas)


def _buscar(key: str, placeholder: str) -> str:
    return st.text_input(
        t("buscar.etiqueta"),
        type="search",
        live=True,
        placeholder=placeholder,
        label_visibility="collapsed",
        key=key,
        width=320,
    )


ESTADOS = ["activo", "parado"]
# Tipo de las filas de negocios, multi-tenant o single: no se escribe en el registro (ADR-0015).
TIPO_NEGOCIOS = "heruka-flow"
# El panel de cada negocio multi-tenant: sus enlaces están en código, y su tipo también (ADR-0022).
TIPO_PANEL_NEGOCIO = "Streamlit"


def _sin_enlace(texto: str, explicacion: str) -> str:
    # En la demo, los enlaces a localhost o a tableros ficticios no llevarían a ningún sitio.
    return (
        f'<span title="{html.escape(explicacion)}" style="color:#9a9ca8;border-bottom:1px dotted #9a9ca8">'
        f"{html.escape(texto)}</span>"
    )


def _tablero_de(path: Path | None) -> tuple[str, int] | None:
    return _github(str(path))[1] if path else None


def _pintar_github(columna, path: Path | None) -> None:
    # Sin carpeta (`ruta_github = false`), la fila no tiene GitHub: el guion, como sin repositorio.
    repo, tablero = _github(str(path)) if path else (None, None)
    if DEMO:
        partes = [_sin_enlace(t("repositorio"), t("demo.github")) if repo else None]
        if tablero:
            partes.append(_sin_enlace(t("tablero"), t("demo.github")))
    else:
        partes = [f'<a href="{html.escape(repo)}" target="_blank">{t("repositorio")}</a>' if repo else None]
        if tablero:
            url = f"https://github.com/users/{tablero[0]}/projects/{tablero[1]}"
            partes.append(f'<a href="{url}" target="_blank">{t("tablero")}</a>')
    if not any(partes):
        columna.markdown(":gray[—]")
        return
    # Enlaces y pastillas en grupos aparte: el CSS de la tabla decide en cada ancho cuáles se ven
    # y si las pastillas pueden partirse (ESTILO_TABLA_LANZADERA).
    texto = f'<span class="gh-enlaces">{" · ".join(p for p in partes if p)}</span>'
    if tablero and (cuenta := _recuentos(_tableros()).get(tablero)):
        texto += f'<span class="gh-pastillas">{_pastillas(cuenta)}</span>'
    columna.markdown(f"<div>{texto}</div>", unsafe_allow_html=True)


def _oscurecer_para_blanco(color: str) -> str:
    # Oscurece lo justo para que el texto blanco llegue a 4,5:1 (WCAG AA): el amarillo necesita
    # bajar mucho más que el azul, así que un porcentaje fijo dejaría uno ilegible u otro negro.
    rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]

    def luminancia(c: list[float]) -> float:
        lineal = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]

    factor = 1.0
    while 1.05 / (luminancia([x * factor for x in rgb]) + 0.05) < 4.5:
        factor -= 0.05
    return "#" + "".join(f"{round(x * factor * 255):02x}" for x in rgb)


def _colorear_pastillas(categorias: list[str]) -> None:
    # st.pills no admite un color por opción: CSS por posición sobre los botones del grupo.
    # Las de carpeta y tipo van con la paleta de Enlaces; las de estado, sin tocar.
    reglas = []
    for i, color in enumerate(PALETA_CATEGORIAS[: len(categorias)], start=1):
        boton = f".st-key-filtros_lanzadera button:nth-child({i})"
        reglas.append(
            f"{boton} {{ color: {graficos.texto_de(color)}; border-color: {color}; "
            f"background: {graficos.fondo_suave(color, 8)}; }}"
        )
        # aria-pressed en las de selección múltiple, aria-checked en las de una sola.
        reglas.append(
            f'{boton}[aria-pressed="true"], {boton}[aria-checked="true"] {{ color: #fff; background: {color}; }}'
        )
    # Las de orden: la de abiertos, en el color del texto, porque no es un estado; las demás, con
    # el color de su estado en las pastillas del recuento y, como ellas, el texto del tema:
    # amarillo y aqua no se leen como color de texto.
    for i, color in enumerate([COLOR_ABIERTOS, *COLORES_ESTADO], start=1):
        boton = f".st-key-orden_lanzadera button:nth-child({i})"
        reglas.append(
            f"{boton} {{ color: {graficos.TEXTO}; border-color: {color}; background: {graficos.fondo_suave(color, 12)}; }}"
        )
        # aria-pressed en las de selección múltiple, aria-checked en las de una sola. Streamlit
        # da su propio color al texto de la activa, también en el <p> de dentro: se fuerza el
        # blanco sobre el color oscurecido. La de abiertos invierte los colores del tema.
        activo = f'{boton}[aria-pressed="true"], {boton}[aria-checked="true"]'
        fondo, texto = (
            (COLOR_ABIERTOS, "light-dark(#fff, #0E1117)")
            if color == COLOR_ABIERTOS
            else (_oscurecer_para_blanco(color), "#fff")
        )
        reglas.append(f"{activo} {{ background: {fondo}; border-color: {fondo}; font-weight: 600; }}")
        reglas.append(f"{activo}, {activo.replace(', ', ' *, ')} * {{ color: {texto} !important; }}")
    st.html("<style>\n" + "\n".join(reglas) + "\n</style>")


def _carpeta_raiz(proyecto: dict) -> str:
    return proyecto["ruta"].split("/", 1)[0]


def _pintar_enlaces(columna, enlaces: list[tuple[str, str]]) -> None:
    if DEMO:
        columna.markdown(" · ".join(_sin_enlace(e, t("demo.enlace")) for e, _url in enlaces), unsafe_allow_html=True)
    else:
        columna.markdown(" · ".join(f"[{_md(etiqueta)}]({url})" for etiqueta, url in enlaces))


def _pintar_estado(columna, texto: str, abrir: str | None = None) -> None:
    # El punto y el texto van en piezas aparte para que el CSS de la tabla quite el texto en el
    # móvil (queda el punto, con el texto de tooltip), y allí también aparece «abrir» (#24).
    punto, nombre = texto.split(" ", 1)
    piezas = (
        f'<span title="{html.escape(nombre)}">{punto}</span><span class="estado-texto"> {html.escape(nombre)}</span>'
    )
    if abrir:
        enlace = (
            _sin_enlace(t("enlace.abrir"), t("demo.enlace"))
            if DEMO
            else f'<a href="{html.escape(abrir)}" target="_blank">{t("enlace.abrir")}</a>'
        )
        piezas += f'<span class="abrir-movil"> {enlace}</span>'
    columna.markdown(piezas, unsafe_allow_html=True)


def _interruptor(key: str, on_change, explicacion: str | None = None, deshabilitado: bool = False, **valor) -> None:
    st.toggle(
        t("interruptor.activo"),
        key=key,
        on_change=on_change,
        label_visibility="collapsed",
        disabled=DEMO or deshabilitado,
        help=t("demo.deshabilitado") if DEMO else pista(explicacion),
        **valor,
    )


def _con_interruptor(proyecto: dict) -> dict | None:
    """El proyecto, si su fila lleva interruptor (ni esta app ni un proyecto sin app); si no, None."""
    if proyecto["cmd"] is None or (proyecto["puerto"] is None and not proyecto["proceso"]):
        return None
    return proyecto


def _interruptor_todos(visibles: list[dict]) -> None:
    """Arranca o para de golpe las filas visibles con interruptor: proyectos y negocios."""
    proyectos = [f for f in visibles if f.get("proyecto")]
    negocios_visibles = {n["id"]: n for f in visibles for n in f.get("negocios", [])}
    # Todas las filas de negocios comparten la lista y los activos de la misma consulta.
    con_negocios = next((f for f in visibles if f.get("negocios")), None)
    ids_activos = {n["id"] for n in con_negocios["negocios_activos"]} if con_negocios else set()
    key = "switch_todos"
    st.session_state[key] = bool(proyectos or negocios_visibles) and (
        all(f["activo"] for f in proyectos) and set(negocios_visibles) <= ids_activos
    )

    def _on_change():
        encender = st.session_state[key]
        cambian = [f["proyecto"] for f in proyectos if bool(f["activo"]) != encender]
        # iniciar() y detener() esperan a su puerto: en serie, varios proyectos serían minutos.
        with ThreadPoolExecutor(max_workers=max(len(cambian), 1)) as hilos:
            esperas = [hilos.submit(iniciar if encender else detener, proyecto) for proyecto in cambian]
            if con_negocios:
                todos = con_negocios["negocios_todos"]
                ids = ids_activos | set(negocios_visibles) if encender else ids_activos - set(negocios_visibles)
                if ids != ids_activos:
                    # Un solo backend para todos: una sola relanzada con la selección final (ADR-0005).
                    # En este hilo, que iniciar_negocios vacía una caché de Streamlit.
                    iniciar_negocios([n for n in todos if n["id"] in ids], todos)
            for espera in esperas:
                espera.result()

    _interruptor(
        key, _on_change, explicacion=t("interruptor_todos"), deshabilitado=not (proyectos or negocios_visibles)
    )


def _enlaces_proyecto(proyecto: dict, activo: bool | None) -> list[tuple]:
    if not (activo and proyecto["cmd"] is not None and proyecto["puerto"] is not None):
        return []
    return proyecto.get("enlaces", [(t("enlace.abrir"), proyecto["puerto"], "", "localhost", None)])


def _tipos_fila(tipo: str | None, enlaces: list[tuple]) -> set[str]:
    """El tipo de la fila más los de sus enlaces: con cualquiera de ellos sale en el filtro (ADR-0022)."""
    return {tipo, *(e[4] for e in enlaces)} - {None}


def _enlaces_del_tipo(enlaces: list[tuple], tipo_fila: str | None, tipos: list[str]) -> list[tuple]:
    """Con un filtro de tipo, solo los enlaces de los tipos activos; un enlace sin tipo lleva el de su fila."""
    return [e for e in enlaces if not tipos or (e[4] or tipo_fila) in tipos]


def _orden_proyecto(proyecto: dict, activo: bool | None) -> dict:
    """Claves de las cabeceras ordenables; `None` es la celda "—", que va siempre al final."""
    sin_app = proyecto["puerto"] is None and not proyecto["proceso"]
    return {
        "proyecto": proyecto["nombre"],
        "prioridad": _prioridades().get(proyecto["slug"]),
        "puerto": proyecto["puerto"],
        # Esta app sale siempre como activa, aunque su puerto no responda (p. ej. en los tests).
        "estado": None if sin_app else proyecto["cmd"] is None or bool(activo),
        "enlaces": " · ".join(e[0] for e in _enlaces_proyecto(proyecto, activo)) or None,
    }


# En la demo, las flechas cambian la prioridad solo en la sesión (ADR-0010, ADR-0023).
PRIORIDADES_DEMO = "prioridades_demo"


def _prioridades() -> dict[str, int]:
    # Se relee en cada rerun, como el registro: un cambio hecho a mano se ve al refrescar.
    if DEMO:
        return st.session_state.setdefault(PRIORIDADES_DEMO, prioridades.cargar(paths.prioridades()))
    return prioridades.cargar(paths.prioridades())


def _cambiar_prioridad(slug: str, paso: int) -> None:
    nuevas = prioridades.cambiar(_prioridades(), slug, paso)
    if DEMO:
        st.session_state[PRIORIDADES_DEMO] = nuevas
    else:
        prioridades.guardar(paths.prioridades(), nuevas)


def _pintar_prioridad(columna, slug: str, prefijo_clave: str = "") -> None:
    valor = _prioridades().get(slug)
    orden = st.session_state.get(ORDEN_COLUMNA)
    if not (orden and orden[0] == "prioridad"):
        columna.markdown(":gray[—]" if valor is None else str(valor))
        return
    # `prefijo_clave` separa las claves de los widgets de un negocio y de un proyecto con el mismo
    # nombre; la prioridad guardada sigue indexada por el slug o id a secas.
    # Flechas solo con la tabla ordenada por prioridad: así se ve dónde cae la fila al moverla.
    with columna, st.container(horizontal=True, vertical_alignment="center", gap="xsmall"):
        st.button(
            "",
            icon=":material/arrow_upward:",
            key=f"prioridad_subir_{prefijo_clave}{slug}",
            help=pista(t("prioridad.subir")),
            type="tertiary",
            disabled=valor == prioridades.MAXIMA,
            on_click=_cambiar_prioridad,
            args=(slug, 1),
        )
        st.markdown(":gray[—]" if valor is None else str(valor), width="content")
        st.button(
            "",
            icon=":material/arrow_downward:",
            key=f"prioridad_bajar_{prefijo_clave}{slug}",
            help=pista(t("prioridad.bajar")),
            type="tertiary",
            disabled=valor is None or valor == prioridades.MINIMA,
            on_click=_cambiar_prioridad,
            args=(slug, -1),
        )


def _render_proyecto(proyecto: dict, activo: bool | None, tipo_fila: str | None = None, tipos=()) -> None:
    nombre, prioridad, puerto, estado, enlaces, enlaces_github, interruptor = st.columns(
        COLUMNAS_LANZADERA, vertical_alignment="center"
    )
    nombre.markdown(f"**{_md(proyecto['nombre'])}**")
    _pintar_prioridad(prioridad, proyecto["slug"])
    if proyecto["puerto"] is None and not proyecto["proceso"]:
        for columna in (puerto, estado, enlaces, interruptor):
            columna.markdown(":gray[—]")
        _pintar_github(enlaces_github, proyecto["path_github"])
        return
    # Sin puerto pero con proceso (ADR-0017): estado e interruptor, sin puerto ni enlace que abrir.
    puerto.markdown(":gray[—]" if proyecto["puerto"] is None else str(proyecto["puerto"]))

    lista = [
        (enlace[0], url_enlace(enlace))
        for enlace in _enlaces_del_tipo(_enlaces_proyecto(proyecto, activo), tipo_fila, tipos)
    ]
    abrir = lista[0][1] if lista and activo else None
    if proyecto["cmd"] is None:
        _pintar_estado(estado, t("estado.activa"))
    else:
        _pintar_estado(estado, t("estado.activo") if activo else t("estado.parado"), abrir)

    if lista:
        _pintar_enlaces(enlaces, lista)

    _pintar_github(enlaces_github, proyecto["path_github"])

    with interruptor:
        if proyecto["cmd"] is None:
            st.caption(t("esta_app"))
        else:
            key = f"switch_{proyecto['slug']}"
            # Con key, `value` solo vale la primera vez: sin esto el interruptor conserva su valor
            # viejo cuando el proyecto cambia por otra vía (el de la cabecera, un arranque externo).
            st.session_state[key] = bool(activo)

            def _on_change(proyecto=proyecto, key=key):
                if st.session_state[key]:
                    iniciar(proyecto)
                else:
                    detener(proyecto)

            _interruptor(key, _on_change)


# El buscador de la Lanzadera relanza la página tras cada pausa al escribir y --listar
# puede tardar segundos; se invalida al arrancar o parar negocios (ADR-0009).
@st.cache_data(ttl=60, show_spinner=False)
def listar_negocios() -> list[dict]:
    if DEMO:
        return demo.listar_negocios()
    return negocios_hf.listar(HERUKA_FLOW)


def _carpeta_negocio(negocio: dict) -> Path:
    # Cada negocio vive junto a heruka-flow, en la carpeta con su id: su config, su vault y su
    # propio repositorio (y tablero, si lo tiene). El código es el de heruka-flow.
    return HERUKA_FLOW.parent / negocio["id"]


def _carpetas_negocios() -> list[tuple[str, Path]]:
    """`(nombre, carpeta)` de cada negocio, para GitHub, la actividad y los ADR.

    Con multi-tenant, la de cada negocio; sin él, la de la fila `[negocios.single]`.
    """
    if not CON_NEGOCIOS:
        return []
    if negocios := listar_negocios():
        return [(t("negocio", id=n["id"]), _carpeta_negocio(n)) for n in negocios]
    single = HERUKA_LIFE_SINGLE["path_github"]
    return [(HERUKA_LIFE_SINGLE["nombre"], single)] if single else []


def _puertos_negocio(negocio: dict) -> list[int]:
    return [negocio["front"], negocio["panel"], negocio["api"]]


def negocio_activo(negocio: dict) -> bool:
    return any(_puerto_activo(p) for p in _puertos_negocio(negocio))


def detener_negocios(negocios: list[dict]) -> None:
    if DEMO:
        return
    # Un solo backend (:8000) sirve a todos los negocios arrancados: parar
    # uno implica parar el stack entero y volver a levantar los demás.
    subprocess.run(
        ["./scripts/dev_down.sh"],
        cwd=HERUKA_FLOW,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for negocio in negocios:
        for puerto in _puertos_negocio(negocio):
            _esperar_puerto(puerto, activo_esperado=False)


def iniciar_negocios(seleccion: list[dict], todos: list[dict]) -> None:
    if DEMO:
        return
    listar_negocios.clear()
    detener_negocios(todos)
    if not seleccion:
        return
    subprocess.Popen(
        ["./scripts/dev_up.sh", "--skip-checks", "--negocios", ",".join(n["id"] for n in seleccion)],
        cwd=HERUKA_FLOW,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for negocio in seleccion:
        for puerto in _puertos_negocio(negocio):
            _esperar_puerto(puerto, activo_esperado=True, intentos=INTENTOS_ESPERA_NEGOCIOS)


def _render_negocios_todos(negocios: list[dict], activos: list[dict]) -> None:
    nombre, prioridad, _puerto, estado, enlaces, enlaces_github, interruptor = st.columns(
        COLUMNAS_LANZADERA, vertical_alignment="center"
    )
    nombre.markdown(f"**{t('todos_negocios')}**")
    _pintar_prioridad(prioridad, SLUG_NEGOCIOS)
    _pintar_estado(estado, t("estado.activo") if activos else t("estado.parado"))
    enlaces.markdown(", ".join(_md(n["id"]) for n in activos))
    _pintar_github(enlaces_github, HERUKA_FLOW)
    with interruptor:
        key = "switch_negocios_todos"
        st.session_state[key] = len(activos) == len(negocios)

        def _on_change():
            iniciar_negocios(negocios if st.session_state[key] else [], negocios)

        _interruptor(key, _on_change)


def _enlaces_negocio(negocio: dict) -> list[tuple]:
    return [
        ("Frontend", negocio["front"], "", "localhost", None),
        ("Panel", negocio["panel"], "", "localhost", TIPO_PANEL_NEGOCIO),
        ("API", negocio["api"], "/health", "localhost", None),
    ]


def _render_negocio(negocio: dict, negocios: list[dict], activos: list[dict], tipos=()) -> None:
    activo = negocio in activos
    nombre, prioridad, puerto, estado, enlaces, enlaces_github, interruptor = st.columns(
        COLUMNAS_LANZADERA, vertical_alignment="center"
    )
    nombre.markdown(f"**{_md(t('negocio', id=negocio['id']))}**")
    _pintar_prioridad(prioridad, negocio["id"], "negocio_")
    puerto.markdown(str(negocio["panel"]))
    lista = [(e[0], url_enlace(e)) for e in _enlaces_del_tipo(_enlaces_negocio(negocio), TIPO_NEGOCIOS, tipos)]
    _pintar_estado(
        estado, t("estado.activo") if activo else t("estado.parado"), lista[0][1] if activo and lista else None
    )
    if activo:
        _pintar_enlaces(enlaces, lista)
    _pintar_github(enlaces_github, _carpeta_negocio(negocio))
    with interruptor:
        key = f"switch_negocio_{negocio['id']}"
        st.session_state[key] = activo

        # Un solo backend para todos: cambiar uno relanza el stack con la nueva selección (ADR-0005).
        def _on_change():
            if st.session_state[key]:
                iniciar_negocios(activos + [negocio], negocios)
            else:
                iniciar_negocios([n for n in activos if n["id"] != negocio["id"]], negocios)

        _interruptor(key, _on_change)


def _filas_lanzadera() -> list[dict]:
    """Proyectos y negocios con lo que necesitan el filtro (texto, carpeta, tipo, estado) y la tabla."""
    filas = []
    for proyecto in PROYECTOS:
        activo = esta_activo(proyecto)
        filas.append(
            {
                "texto": f"{proyecto['nombre']} {proyecto['ruta']} {proyecto['puerto'] or ''}",
                "carpeta": _carpeta_raiz(proyecto),
                "activo": activo,
                "tipos": _tipos_fila(proyecto["tipo"], proyecto.get("enlaces", [])),
                "tablero": _tablero_de(proyecto["path_github"]),
                "proyecto": _con_interruptor(proyecto),
                "orden": _orden_proyecto(proyecto, activo),
                "pintar": lambda tipos, proyecto=proyecto, activo=activo: _render_proyecto(
                    proyecto, activo, proyecto["tipo"], tipos
                ),
            }
        )
    if not CON_NEGOCIOS:
        return filas

    carpeta = _carpeta_raiz(HERUKA_LIFE_SINGLE)
    negocios = listar_negocios()
    if not negocios:
        # heruka-flow sin NEGOCIOS_MULTITENANT: su repositorio y tablero siguen a la vista en una
        # fila solo de enlaces, sin app que arrancar (ADR-0014), y el único negocio se arranca
        # como un proyecto.
        heruka_flow = {
            "nombre": t("todos_negocios"),
            "slug": SLUG_NEGOCIOS,
            "path_github": HERUKA_FLOW,
            "puerto": None,
            "proceso": None,
            "cmd": None,
        }
        filas.append(
            {
                "texto": f"{heruka_flow['nombre']} {HERUKA_LIFE_SINGLE['ruta']}",
                "carpeta": carpeta,
                "activo": None,
                "tipos": {TIPO_NEGOCIOS},
                "tablero": _github(str(HERUKA_FLOW))[1],
                "orden": _orden_proyecto(heruka_flow, None),
                "pintar": lambda _tipos: _render_proyecto(heruka_flow, None),
            }
        )
        activo = esta_activo(HERUKA_LIFE_SINGLE)
        filas.append(
            {
                "texto": f"{HERUKA_LIFE_SINGLE['nombre']} {HERUKA_LIFE_SINGLE['ruta']} {HERUKA_LIFE_SINGLE['puerto']}",
                "carpeta": carpeta,
                "activo": activo,
                "tipos": _tipos_fila(TIPO_NEGOCIOS, HERUKA_LIFE_SINGLE.get("enlaces", [])),
                "tablero": _tablero_de(HERUKA_LIFE_SINGLE["path_github"]),
                "proyecto": _con_interruptor(HERUKA_LIFE_SINGLE),
                "orden": _orden_proyecto(HERUKA_LIFE_SINGLE, activo),
                "pintar": lambda tipos: _render_proyecto(HERUKA_LIFE_SINGLE, activo, TIPO_NEGOCIOS, tipos),
            }
        )
        return filas

    activos = [n for n in negocios if negocio_activo(n)]
    # Para el interruptor de la cabecera: qué negocios cubre cada fila y la selección de partida.
    de_negocios = {"negocios_todos": negocios, "negocios_activos": activos}
    filas.append(
        {
            "texto": f"{t('todos_negocios')} " + " ".join(n["id"] for n in negocios),
            "carpeta": carpeta,
            "activo": bool(activos),
            "tipos": {TIPO_NEGOCIOS},
            "tablero": _github(str(HERUKA_FLOW))[1],
            "negocios": negocios,
            **de_negocios,
            "orden": {
                "proyecto": t("todos_negocios"),
                "prioridad": _prioridades().get(SLUG_NEGOCIOS),
                "puerto": None,
                "estado": bool(activos),
                "enlaces": ", ".join(n["id"] for n in activos) or None,
            },
            "pintar": lambda _tipos: _render_negocios_todos(negocios, activos),
        }
    )
    for negocio in negocios:
        filas.append(
            {
                "texto": f"{t('negocio', id=negocio['id'])} {HERUKA_LIFE_SINGLE['ruta']} {negocio['panel']}",
                "carpeta": carpeta,
                "activo": negocio in activos,
                "tipos": _tipos_fila(TIPO_NEGOCIOS, _enlaces_negocio(negocio)),
                "tablero": _github(str(_carpeta_negocio(negocio)))[1],
                "negocios": [negocio],
                **de_negocios,
                "orden": {
                    "proyecto": t("negocio", id=negocio["id"]),
                    "prioridad": _prioridades().get(negocio["id"]),
                    "puerto": negocio["panel"],
                    "estado": negocio in activos,
                    "enlaces": "Frontend · Panel · API" if negocio in activos else None,
                },
                "pintar": lambda tipos, negocio=negocio: _render_negocio(negocio, negocios, activos, tipos),
            }
        )
    return filas


def _titulo_tarjeta(texto: str) -> None:
    # HTML y no "**negrita**": la tabla de proyectos reconoce sus nombres por la negrita.
    st.markdown(f'<span style="font-size:1.05rem;font-weight:600">{html.escape(texto)}</span>', unsafe_allow_html=True)


SEMANAS_ACTIVIDAD = 26


@st.cache_data(ttl=3600, show_spinner=False)
def _actividad(hasta: date) -> tuple[dict[date, int], int]:
    """Commits por día de las últimas semanas, de lunes a `hasta`, y cuántos repositorios suman."""
    desde = hasta - timedelta(days=hasta.weekday() + 7 * (SEMANAS_ACTIVIDAD - 1))
    if DEMO:
        return demo.actividad(desde, hasta), len(PROYECTOS)
    repos = actividad.repositorios(RUTAS_REPOS + [ruta for _nombre, ruta in _carpetas_negocios()])
    return actividad.commits_por_dia(repos, desde, hasta), len(repos)


def _issues_por_proyecto() -> list[tuple[list[str], dict[str, int]]]:
    """`(nombres, cuenta)` por tablero: cada tablero cuenta una vez, con todos los proyectos que lo comparten."""
    recuentos = _recuentos(_tableros())
    por_tablero: dict[tuple[str, int], list[str]] = {}
    nombres_y_rutas = [(p["nombre"], p["path_github"]) for p in PROYECTOS if p["path_github"]] + _carpetas_negocios()
    if CON_NEGOCIOS:
        nombres_y_rutas.append((t("todos_negocios"), HERUKA_FLOW))
    for nombre, ruta in nombres_y_rutas:
        tablero = _github(str(ruta))[1]
        if tablero and recuentos.get(tablero):
            por_tablero.setdefault(tablero, []).append(nombre)
    return [(nombres, recuentos[tablero]) for tablero, nombres in por_tablero.items()]


def _grafico_issues(issues: list[tuple[list[str], dict[str, int]]], ejes: dict[str, str]) -> None:
    st.html(graficos.leyenda(github.ESTADOS[:4], graficos.COLORES_ESTADO[:4]))
    st.altair_chart(graficos.issues_por_estado(issues, ejes), width="stretch")


def _alternar(clave: str) -> None:
    st.session_state[clave] = not st.session_state[clave]


def _tarjetas_plegables(clave: str, tarjetas: list[tuple]) -> None:
    """Tarjetas en columnas, cada una `(id, título, subtítulo, resumen, pintar)`, con un botón de
    plegar en cada una; todas se pliegan y despliegan a la vez y, plegadas, enseñan su resumen."""
    # Clave propia, no de un widget: Streamlit borra el estado de los widgets de las páginas que
    # no se pintan, y lo plegado tiene que seguir así al volver de otra página.
    visibles = st.session_state.setdefault(clave, True)
    for columna, (id_tarjeta, titulo, subtitulo, resumen, pintar) in zip(
        st.columns(len(tarjetas)), tarjetas, strict=True
    ):
        with columna, st.container(border=True, height="stretch"):
            with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
                _titulo_tarjeta(titulo)
                st.button(
                    "",
                    icon=":material/expand_less:" if visibles else ":material/expand_more:",
                    help=pista(t("tarjetas.plegar") if visibles else t("tarjetas.desplegar")),
                    key=f"plegar_{id_tarjeta}",
                    type="tertiary",
                    on_click=_alternar,
                    args=(clave,),
                )
            if not visibles:
                st.caption(resumen)
                continue
            if subtitulo:
                st.caption(subtitulo)
            if pintar:
                pintar()


def _graficos_lanzadera() -> None:
    issues = _issues_por_proyecto()
    abiertos = sum(cuenta[e] for _nombre, cuenta in issues for e in github.ESTADOS[:4])
    commits, repos = _actividad(date.today())
    total_commits = sum(commits.values())
    ejes = {
        "proyecto": t("eje.proyecto"),
        "estado": t("eje.estado"),
        "issues": t("eje.issues"),
        "dia": t("actividad.dia"),
        "commits": t("actividad.commits"),
    }
    _tarjetas_plegables(
        "graficos_lanzadera",
        [
            (
                "issues",
                t("issues.titulo"),
                pista(t("issues.sub")) if issues else t("issues.vacio"),
                t("issues.resumen", n=abiertos, tableros=len(issues)),
                (lambda: _grafico_issues(issues, ejes)) if issues else None,
            ),
            (
                "actividad",
                t("actividad.titulo"),
                t("actividad.sub", n=total_commits, repos=repos, semanas=SEMANAS_ACTIVIDAD),
                t("actividad.resumen", n=total_commits, semanas=SEMANAS_ACTIVIDAD),
                lambda: st.altair_chart(graficos.actividad(commits, _idioma(), ejes), width="stretch"),
            ),
        ],
    )


# Cabeceras ordenables de la Lanzadera: clave en fila["orden"] -> texto de la cabecera.
COLUMNAS_ORDENABLES = {
    "proyecto": "col.proyecto_app",
    "prioridad": "col.prioridad",
    "puerto": "col.puerto",
    "estado": "col.estado",
    "enlaces": "col.enlaces",
}
FLECHA = {"asc": "▲", "desc": "▼"}
# Clave propia y no la de un widget: el orden se cambia desde el callback de cada cabecera.
ORDEN_COLUMNA = "orden_columna_lanzadera"


# La prioridad se mira de más a menos: su primer clic es el descendente.
PRIMER_SENTIDO = {"prioridad": "desc"}


def _cambiar_orden_columna(clave: str) -> None:
    """Primer sentido, el contrario y vuelta al orden del registro, como la tabla de ADR."""
    actual = st.session_state.get(ORDEN_COLUMNA)
    primero = PRIMER_SENTIDO.get(clave, "asc")
    if not actual or actual[0] != clave:
        st.session_state[ORDEN_COLUMNA] = (clave, primero)
    elif actual[1] == primero:
        st.session_state[ORDEN_COLUMNA] = (clave, "asc" if primero == "desc" else "desc")
    else:
        st.session_state.pop(ORDEN_COLUMNA)
    # Excluyente con las píldoras de orden por issues: dos órdenes a la vez no se explican.
    st.session_state["orden_lanzadera"] = None


def _texto_orden(orden: str) -> str:
    return t("orden.abiertos") if orden == ORDEN_ABIERTOS else orden


def _ordenar_por_columna(filas: list[dict], clave: str, sentido: str) -> list[dict]:
    """Las celdas "—" van al final en los dos sentidos; a igualdad, el orden del registro (sort estable)."""
    con_valor = [f for f in filas if f["orden"][clave] is not None]
    sin_valor = [f for f in filas if f["orden"][clave] is None]

    def valor(fila):
        v = fila["orden"][clave]
        if clave == "estado":
            return not v  # activo antes que parado
        return v.lower() if isinstance(v, str) else v

    return sorted(con_valor, key=valor, reverse=sentido == "desc") + sin_valor


def render_proyectos() -> None:
    st.title(t("pagina.Lanzadera"), anchor=False)

    filas = _filas_lanzadera()
    if _tableros():
        with st.spinner(t("consultando_tableros")):
            _recuentos(_tableros())
    _graficos_lanzadera()

    carpetas_filas = sorted({f["carpeta"] for f in filas})
    tipos_filas = sorted(set().union(*(f["tipos"] for f in filas)), key=str.lower)
    _colorear_pastillas([*carpetas_filas, *tipos_filas])
    st.html(ESTILO_LATIDO)
    barra = st.container(horizontal=True, vertical_alignment="center", key="barra_lanzadera")
    with barra:
        texto = _buscar("buscar_proyecto", t("buscar.proyecto"))
        # Un solo grupo de píldoras, para que queden todas a la misma distancia; el filtro
        # separa carpetas, tipos y estados: OR dentro de cada grupo, AND entre grupos y con el buscador.
        seleccion = st.pills(
            t("filtros"),
            [*carpetas_filas, *tipos_filas, *ESTADOS],
            selection_mode="multi",
            format_func=lambda o: t(f"filtro.{o}") if o in ESTADOS else o,
            label_visibility="collapsed",
            key="filtros_lanzadera",
            bind="query-params",
            width="content",
        )
    estados = [o for o in seleccion if o in ESTADOS]
    carpetas = [o for o in seleccion if o in carpetas_filas]
    tipos = [o for o in seleccion if o in tipos_filas]

    buscado = texto.strip().casefold()
    visibles = [
        f
        for f in filas
        if (not buscado or buscado in f["texto"].casefold())
        and (not carpetas or f["carpeta"] in carpetas)
        and (not tipos or f["tipos"] & set(tipos))
        # Una fila sin estado (proyecto sin app) no es ni activa ni parada.
        and (not estados or (f["activo"] is not None and ("activo" if f["activo"] else "parado") in estados))
    ]
    with barra:
        if _tableros():
            # on_click y no "if st.button": el callback vacía la caché antes del rerun; si no,
            # los gráficos, que se pintan antes que este botón, saldrían con los recuentos viejos.
            st.button(
                t("actualizar_tableros"),
                icon=":material/refresh:",
                key="actualizar_tableros",
                on_click=_actualizar_tableros,
            )
    # Contador y orden en su propia línea, que separa la barra de filtros de la tabla.
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        contador = st.empty()
        orden = None
        if _tableros():
            orden = st.pills(
                t("orden.etiqueta"),
                [ORDEN_ABIERTOS, *(f"↓ {estado}" for estado in github.ESTADOS)],
                selection_mode="single",
                format_func=_texto_orden,
                label_visibility="collapsed",
                key="orden_lanzadera",
                width="content",
                on_change=lambda: st.session_state.pop(ORDEN_COLUMNA, None),
            )
    columna_orden = st.session_state.get(ORDEN_COLUMNA)
    if columna_orden:
        visibles = _ordenar_por_columna(visibles, *columna_orden)
    if orden:
        # Las filas sin tablero van al final, en el orden del registro, y no se quitan: el
        # interruptor de todas actúa sobre las visibles y se saltaría las demos y las apps sin tablero.
        # Abiertos: el total sin Done, el mismo que ordena el gráfico «Issues abiertos por estado».
        estados = github.ESTADOS[:4] if orden == ORDEN_ABIERTOS else [orden.removeprefix("↓ ")]
        recuentos = _recuentos(_tableros())
        con_tablero = [f for f in visibles if recuentos.get(f["tablero"])]
        sin_tablero = [f for f in visibles if not recuentos.get(f["tablero"])]
        visibles = (
            sorted(con_tablero, key=lambda f: sum(recuentos[f["tablero"]][e] for e in estados), reverse=True)
            + sin_tablero
        )
    # Junto al recuento, lo que lo explica: búsqueda, píldoras de filtro y orden activos.
    activos = [
        f'"{texto.strip()}"' if buscado else "",
        ", ".join(t(f"filtro.{o}") if o in ESTADOS else o for o in seleccion),
        _texto_orden(orden) if orden else "",
        f"{t(COLUMNAS_ORDENABLES[columna_orden[0]])} {FLECHA[columna_orden[1]]}" if columna_orden else "",
    ]
    contador.caption(" · ".join([t("contador", n=len(visibles), total=len(filas)), *filter(None, activos)]))

    st.html(ESTILO_TABLA_LANZADERA)
    with st.container(key="tabla_lanzadera"):
        with st.container(key="cabecera_lanzadera"):
            *columnas, github_col, interruptor = st.columns(COLUMNAS_LANZADERA, vertical_alignment="center")
            for columna, (clave, texto) in zip(columnas, COLUMNAS_ORDENABLES.items(), strict=True):
                flecha = f" {FLECHA[columna_orden[1]]}" if columna_orden and columna_orden[0] == clave else ""
                columna.button(
                    t(texto) + flecha,
                    key=f"orden_{clave}",
                    type="tertiary",
                    on_click=_cambiar_orden_columna,
                    args=(clave,),
                )
            github_col.markdown(f"**{t('col.github')}**")
            with interruptor:
                _interruptor_todos(visibles)
        for i, fila in enumerate(visibles):
            with st.container(key=f"fila_{'impar' if i % 2 else 'par'}_{i}"):
                fila["pintar"](tipos)


# Paleta categórica validada (orden fijo, ver skill dataviz / references/palette.md).
PALETA_CATEGORIAS = [
    "#2a78d6",  # blue
    "#eb6834",  # orange
    "#1baf7a",  # aqua
    "#eda100",  # yellow
    "#e87ba4",  # magenta
    "#008300",  # green
    "#4a3aa7",  # violet
    "#e34948",  # red
]


def _parse_etiquetas(categoria: str) -> list[str]:
    # Varias etiquetas se separan con ";" en la misma celda del CSV; se
    # recortan espacios para no duplicar etiquetas por errores de tecleo
    # (p. ej. "Canal" y " Canal" deben contar como la misma etiqueta).
    return [e.strip() for e in categoria.split(";") if e.strip()]


def render_enlaces() -> None:
    st.title(t("pagina.Enlaces"), anchor=False)

    df = cargar_enlaces()
    if df.empty:
        st.info(t("enlaces.vacio", fichero=ENLACES_CSV.name))
        return

    etiquetas_por_fila = [_parse_etiquetas(c) for c in df["etiquetas"]]
    etiquetas = sorted({e for fila in etiquetas_por_fila for e in fila})
    color_etiqueta = {e: PALETA_CATEGORIAS[i % len(PALETA_CATEGORIAS)] for i, e in enumerate(etiquetas)}

    botones_etiqueta_html = "".join(
        f'<button class="filtro-categoria" data-categoria="{html.escape(e)}" '
        f'style="--color:{color_etiqueta[e]}">{html.escape(e)}</button>'
        for e in etiquetas
    )

    def fila_html(descripcion: str, enlace: str, etiquetas_fila: list[str]) -> str:
        descripcion_e = html.escape(descripcion)
        enlace_e = html.escape(enlace, quote=True)
        badges = "".join(
            f'<span class="badge" style="background:{color_etiqueta[e]}">{html.escape(e)}</span>'
            for e in etiquetas_fila
        )
        data_categorias = html.escape("|".join(etiquetas_fila))
        return (
            f'<tr data-categorias="{data_categorias}">'
            f'<td class="col-descripcion" title="{descripcion_e}">{descripcion_e}</td>'
            f'<td class="col-enlace">🔗 <a href="{enlace_e}" target="_blank" rel="noopener noreferrer" title="{enlace_e}">{enlace_e}</a></td>'
            f'<td class="col-categoria">{badges}</td>'
            "</tr>"
        )

    filas_html = "".join(
        fila_html(fila["descripcion"], fila["enlace"], etiquetas_fila)
        for (_, fila), etiquetas_fila in zip(df.iterrows(), etiquetas_por_fila)
    )

    pagina = f"""
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; }}
  #filtro {{
    width: 100%; max-width: 20rem; display: block; padding: 10px; margin-bottom: 12px; font-size: 15px;
    box-sizing: border-box; border: 1px solid light-dark(#ccc, #4a4c57); border-radius: 6px;
  }}
  table {{ border-collapse: collapse; width: 100%; font-size: 14px; table-layout: fixed; }}
  th, td {{
    border: 1px solid light-dark(#ddd, #33353f); padding: 6px 10px; text-align: left;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  th {{ background: light-dark(#f3f4f6, #1A1C24); position: sticky; top: 0; cursor: default; }}
  td a {{ text-decoration: none; }}
  .col-descripcion {{ width: 30%; }}
  .col-enlace {{ width: 52%; }}
  .col-categoria {{ width: 18%; }}
  tr:nth-child(even) {{ background: light-dark(#fafafa, #14171f); }}
  tr:hover {{ background: light-dark(#eef2ff, #1e2433); }}
  .badge {{ color: white; padding: 2px 8px; border-radius: 10px; font-size: 12px; display: inline-block; margin: 1px 4px 1px 0; }}
  #contador {{ font-size: 13px; color: light-dark(#666, #a3a8b8); margin-bottom: 6px; }}
  .filtros-fila {{ margin-bottom: 8px; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }}
  .filtros-fila .etiqueta {{ font-size: 12px; color: light-dark(#888, #9a9ca8); margin-right: 2px; }}
  .filtro-categoria {{
    --color: #6b7280;
    border: 1.5px solid var(--color); background: transparent;
    color: light-dark(var(--color), color-mix(in srgb, var(--color), white 45%));
    padding: 4px 10px; border-radius: 12px; font-size: 13px; cursor: pointer;
    font-weight: 500; transition: all 0.1s ease-in-out;
  }}
  .filtro-categoria.activo {{ background: var(--color); color: white; }}
</style>

<input type="text" id="filtro" placeholder="{html.escape(t("enlaces.buscar"))}">
<div class="filtros-fila"><span class="etiqueta">{html.escape(t("enlaces.etiquetas"))}</span>{botones_etiqueta_html}</div>
<div id="contador"></div>
<div style="overflow:auto; max-height: 70vh;">
<table id="tabla">
  <thead><tr><th class="col-descripcion">{html.escape(t("enlaces.descripcion"))}</th><th class="col-enlace">{html.escape(t("enlaces.enlace"))}</th><th class="col-categoria">{html.escape(t("enlaces.etiquetas").rstrip(":"))}</th></tr></thead>
  <tbody>{filas_html}</tbody>
</table>
</div>

<script>
(function() {{
  // st.html con unsafe_allow_javascript inserta este bloque de código en el
  // documento principal de la app (no en un iframe aislado), y ese documento
  // persiste al navegar entre páginas del launcher. Sin esta IIFE, al volver
  // a "Enlaces" el bloque se reinyecta y trata de redeclarar
  // categoriasActivas en el mismo ámbito global, lo que lanza un SyntaxError
  // y aborta toda la ejecución (incluido el addEventListener de los botones
  // de categoría) hasta recargar la página entera.
  const categoriasActivas = new Set();

  function actualizarBotones() {{
    document.querySelectorAll('.filtro-categoria').forEach(btn => {{
      btn.classList.toggle('activo', categoriasActivas.has(btn.dataset.categoria));
    }});
  }}

  document.querySelectorAll('.filtro-categoria').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const valor = btn.dataset.categoria;
      if (categoriasActivas.has(valor)) {{
        categoriasActivas.delete(valor);
      }} else {{
        categoriasActivas.add(valor);
      }}
      actualizarBotones();
      filtrar();
    }});
  }});
  document.getElementById('filtro').addEventListener('input', filtrar);

  function filtrar() {{
    const texto = document.getElementById('filtro').value.toLowerCase();
    const filas = document.querySelectorAll('#tabla tbody tr');
    let visibles = 0;
    filas.forEach(fila => {{
      const etiquetasFila = fila.dataset.categorias ? fila.dataset.categorias.split('|') : [];
      const coincideTexto = fila.textContent.toLowerCase().includes(texto);
      const coincideCategoria = categoriasActivas.size === 0 || etiquetasFila.some(e => categoriasActivas.has(e));
      const visible = coincideTexto && coincideCategoria;
      fila.style.display = visible ? '' : 'none';
      if (visible) visibles++;
    }});
    document.getElementById('contador').textContent = {json.dumps(t("enlaces.contador"))}
      .replace('{{n}}', visibles).replace('{{total}}', filas.length);
  }}
  actualizarBotones();
  filtrar();
}})();
</script>
"""

    st.html(pagina, unsafe_allow_javascript=True)


def _segundos(duracion: float) -> str:
    return _numero(f"{duracion:.1f} s".replace(".", ","))


def _bytes(valor: float) -> str:
    for unidad, factor in [("TiB", 2**40), ("GiB", 2**30), ("MiB", 2**20)]:
        if valor >= factor:
            return _numero(f"{valor / factor:.1f} {unidad}".replace(".", ","))
    return f"{valor:.0f} B"


def _porcentaje(pct: float) -> str:
    return f"{pct:.0f}%" if _idioma() == "en" else f"{pct:.0f} %"


def _medidores_vps(secciones: list[tuple[str, str]]) -> None:
    """Indicadores de memoria, disco, carga y fallos, leídos de las mismas secciones de debajo."""
    medidas = vps.medidores(secciones)
    tarjetas = []
    if medidas["memoria"]:
        usado, total, disponible = medidas["memoria"]
        pct = usado / total * 100
        detalle = t("vps.memoria_detalle", usado=_bytes(usado), disponible=_bytes(disponible or 0))
        tarjetas.append(graficos.tarjeta(t("vps.memoria"), _porcentaje(pct), detalle, pct, t("vps.alto")))
    if medidas["disco"]:
        pct, usado, total = medidas["disco"]
        detalle = t("vps.disco_detalle", usado=usado, total=total)
        tarjetas.append(graficos.tarjeta(t("vps.disco"), _porcentaje(pct), detalle, pct, t("vps.alto")))
    if medidas["carga"]:
        carga, cpus = medidas["carga"]
        pct = carga / cpus * 100
        detalle = t("vps.carga_detalle", pct=f"{pct:.0f}", cpus=cpus)
        tarjetas.append(graficos.tarjeta(t("vps.carga"), _numero(f"{carga:.2f}"), detalle, pct, t("vps.alto")))
    if medidas["fallos"] is not None:
        fallos = medidas["fallos"]
        detalle = t("vps.fallos_ninguno") if fallos == 0 else t("vps.fallos_alguno")
        tarjetas.append(graficos.tarjeta(t("vps.fallos"), str(fallos), detalle))
    for columna, tarjeta in zip(st.columns(len(tarjetas)) if tarjetas else [], tarjetas, strict=True):
        with columna:
            st.html(tarjeta)


def render_vps() -> None:
    st.title(t("pagina.VPS"), anchor=False)

    servidores = cargar_servidores()
    if not servidores:
        st.info(t("vps.sin_servidores", fichero=paths.vps().name))
        st.code('[[vps]]\nnombre = "VPS"\nhost = "vps"', language="toml")
        return
    if len(servidores) == 1:
        servidor = servidores[0]
    else:
        servidor = st.selectbox(
            t("vps.servidor"), servidores, format_func=lambda s: s["nombre"], key="servidor", bind="query-params"
        )
    host = servidor["host"]

    # Se guarda por servidor para que los reruns de Streamlit no repitan la
    # llamada SSH: solo se consulta al entrar por primera vez y al refrescar.
    # "buena" conserva la última consulta sin error para enseñarla si la nueva falla.
    consultas = st.session_state.setdefault("vps", {})

    col_estado, col_boton = st.columns([4, 1], vertical_alignment="center")
    # Pegado al borde derecho, alineado con las tarjetas de debajo.
    with col_boton, st.container(horizontal=True, horizontal_alignment="right"):
        refrescar = st.button(t("refrescar"), icon=":material/refresh:", key=f"refrescar_{host}")
    if refrescar or host not in consultas:
        with col_estado, st.spinner(t("vps.consultando", host=host)):
            resultado = demo.consultar_vps(host) if DEMO else vps.consultar(host)
        anterior = consultas.get(host, {}).get("buena")
        consultas[host] = {"ultima": resultado, "buena": anterior if resultado["error"] else resultado}

    ultima, buena = consultas[host]["ultima"], consultas[host]["buena"]
    with col_estado:
        momento = f"{ultima['hora']:%H:%M:%S} ({_segundos(ultima['duracion'])})"
        if ultima["error"]:
            st.markdown(t("vps.sin_conexion", host=host, momento=momento))
        else:
            st.markdown(t("vps.conectado", host=host, momento=momento))

    if ultima["error"]:
        st.error(f"{t('vps.error')}\n\n```\n{ultima['error']}\n```")
        if buena is None:
            return
        st.warning(t("vps.antiguos", hora=f"{buena['hora']:%H:%M:%S}"), icon=":material/schedule:")
    if not buena["secciones"]:
        st.warning(t("vps.vacio"))
    _medidores_vps(buena["secciones"])
    for fila in vps.repartir(buena["secciones"]):
        for columna, seccion in zip(st.columns(len(fila)), fila):
            if seccion is None:
                continue
            titulo, texto = seccion
            with columna:
                # Negrita en vez de st.subheader: cada línea cuenta para que quepa sin scroll.
                clave = f"seccion.{titulo}"
                st.markdown(f"**{t(clave) if clave in idioma.catalogo('es') else titulo}**")
                # Partir líneas en vez de scroll horizontal: lo que no cabe en la columna se ve igual.
                st.code(texto or t("vps.sin_salida"), language=None, wrap_lines=True)


def _ram(kb: int) -> str:
    return _numero(ram.formatear(kb))


def _puertos_registro() -> list[tuple[int, str, bool]]:
    """`(puerto, nombre, escucha)` de cada puerto del registro: el principal y los de sus enlaces."""
    puertos = {}
    for p in PROYECTOS_CON_APP:
        if p["puerto"] is not None:
            puertos[p["puerto"]] = p["nombre"]
        for etiqueta, puerto, *_ in p.get("enlaces", []):
            puertos.setdefault(puerto, f"{p['nombre']} · {etiqueta}")
    if CON_NEGOCIOS:
        if negocios := listar_negocios():
            for n in negocios:
                for parte in ("front", "panel", "api"):
                    puertos.setdefault(n[parte], t("negocio", id=n["id"]))
        else:
            puertos.setdefault(HERUKA_LIFE_SINGLE["puerto"], HERUKA_LIFE_SINGLE["nombre"])
    return [(puerto, nombre, _puerto_activo(puerto)) for puerto, nombre in puertos.items()]


def _alto_tabla(filas: int) -> int:
    # Las filas más la cabecera, hasta unas 20.
    return min(35 * (filas + 1) + 3, 35 * 21 + 3)


def render_local() -> None:
    st.title(t("pagina.Local"), anchor=False)

    # Igual que VPS: se mide al entrar por primera vez y al recalcular, no en cada rerun.
    col_estado, col_boton = st.columns([4, 1], vertical_alignment="center")
    with col_boton, st.container(horizontal=True, horizontal_alignment="right"):
        recalcular = st.button(t("recalcular"), icon=":material/refresh:", key="recalcular_ram")
    medibles = PROYECTOS_CON_APP
    if CON_NEGOCIOS:
        fila = ram.fila_heruka_flow(
            listar_negocios(),
            HERUKA_FLOW,
            HERUKA_LIFE_SINGLE,
            nombre=t("todos_negocios"),
            negocio=t("negocio", id="{id}"),
            backend=t("backend_comun"),
        )
        medibles = [*medibles, fila]
    if recalcular or "ram" not in st.session_state:
        with col_estado, st.spinner(t("local.midiendo")):
            st.session_state["ram"] = demo.ram(medibles) if DEMO else ram.consultar(medibles)
    consulta = st.session_state["ram"]
    with col_estado:
        st.markdown(t("local.cabecera", hora=f"{consulta['hora']:%H:%M:%S}"))

    if consulta["error"]:
        st.error(f"{t('local.error')}\n\n```\n{consulta['error']}\n```")
        return
    medicion = consulta["medicion"]
    if not medicion["proyectos"]:
        st.info(t("local.ninguno"))
        return
    for a, b in medicion["compartidos"]:
        st.warning(t("local.compartidos", a=_md(a), b=_md(b)))
    ocultos = [m["nombre"] for m in medicion["proyectos"] if m["kb"] is None]
    if ocultos:
        st.info(t("local.ocultos", nombres=_md(", ".join(ocultos))))

    visibles = [m for m in medicion["proyectos"] if m["kb"] is not None]
    total = sum(m["kb"] for m in visibles)
    maquina = demo.memoria_total_kb() if DEMO else ram.memoria_total_kb()
    tarjetas = [
        graficos.tarjeta(
            t("local.total"),
            _ram(total),
            t("local.total_detalle", total=_ram(maquina)) if maquina else "",
            total / maquina * 100 if maquina else None,
        ),
    ]
    # Sin GPU NVIDIA no hay VRAM: ni indicador ni columna. No entra en la barra apilada
    # ni en el total de RAM porque es otra memoria.
    gpu_kb = medicion["vram_total_kb"]
    total_vram = sum(m["vram_kb"] or 0 for m in visibles) if gpu_kb else 0
    if gpu_kb:
        tarjetas.append(
            graficos.tarjeta(
                t("local.vram"),
                _ram(total_vram),
                t("local.vram_detalle", total=_ram(gpu_kb)),
                total_vram / gpu_kb * 100,
            )
        )
    tarjetas += [
        graficos.tarjeta(
            t("local.activos"),
            t("local.activos_valor", n=len(medicion["proyectos"]), total=len(medibles)),
            t("local.activos_detalle"),
        ),
    ]
    if visibles:
        mayor = visibles[0]
        pct = f"{mayor['kb'] / total * 100:.0f}" if total else "0"
        tarjetas.append(
            graficos.tarjeta(
                t("local.mayor"), mayor["nombre"], t("local.mayor_detalle", ram=_ram(mayor["kb"]), pct=pct)
            )
        )
    for columna, tarjeta in zip(st.columns(len(tarjetas)), tarjetas, strict=True):
        with columna:
            st.html(tarjeta)

    col_grafico, col_puertos = st.columns([2, 1])
    with col_grafico, st.container(border=True, height="stretch"):
        _titulo_tarjeta(t("local.grafico"))
        ayuda(t("local.grafico_sub"))
        if visibles:
            ejes = {"proyecto": t("eje.proyecto"), "servicio": t("col.servicio"), "ram": t("col.ram")}
            st.altair_chart(graficos.ram_por_proyecto(visibles, ejes, _ram), width="stretch")
    with col_puertos, st.container(border=True, height="stretch"):
        _titulo_tarjeta(t("local.puertos"))
        ayuda(t("local.puertos_sub"))
        st.html(graficos.puertos(_puertos_registro()))

    with st.expander(t("local.tabla")):
        filas = [
            {
                t("col.proyecto"): m["nombre"],
                t("col.puerto"): "" if m["puerto"] is None else str(m["puerto"]),
                t("col.ram"): t("local.no_visible") if m["kb"] is None else _ram(m["kb"]),
                **({t("col.vram"): _ram(m["vram_kb"]) if m["vram_kb"] else ""} if gpu_kb else {}),
            }
            for m in medicion["proyectos"]
        ]
        filas.append(
            {
                t("col.proyecto"): t("local.total_fila"),
                t("col.puerto"): "",
                t("col.ram"): _ram(total),
                **({t("col.vram"): _ram(total_vram)} if gpu_kb else {}),
            }
        )
        st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch", height=_alto_tabla(len(filas)))

        for m in medicion["proyectos"]:
            if m["desglose"]:
                _titulo_tarjeta(t("local.por_servicio", nombre=m["nombre"]))
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                t("col.servicio"): t("script_arranque")
                                if etiqueta == ram.SCRIPT_ARRANQUE
                                else etiqueta,
                                t("col.puerto"): "" if puerto is None else str(puerto),
                                t("col.ram"): _ram(kb),
                            }
                            for etiqueta, puerto, kb in m["desglose"]
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                    height=_alto_tabla(len(m["desglose"])),
                )


@st.cache_data(ttl=3600, show_spinner=False)
def _adrs_por_carpeta(idioma_nombres: str) -> list[tuple[list[str], dict]]:
    """`(nombres, proyecto)` por carpeta de ADR: las filas que comparten carpeta cuentan una vez."""
    nombres_y_rutas = [(p["nombre"], p["path_github"]) for p in PROYECTOS if p["path_github"]] + _carpetas_negocios()
    if CON_NEGOCIOS:
        nombres_y_rutas.append((t("todos_negocios"), HERUKA_FLOW))
    por_carpeta: dict[str, tuple[list[str], dict]] = {}
    for nombre, ruta in nombres_y_rutas:
        proyecto = demo.adrs(SLUG_POR_RUTA.get(str(ruta), "")) if DEMO else adrs.del_proyecto(Path(ruta))
        if proyecto:
            por_carpeta.setdefault(proyecto["carpeta"], ([], proyecto))[0].append(nombre)
    return sorted(por_carpeta.values(), key=lambda grupo: -len(grupo[1]["adrs"]))


@st.cache_data(ttl=600, show_spinner=False)
def _issues_abiertos_en_cache(repos: tuple[str, ...]) -> dict[str, dict[int, bool] | None]:
    # Una consulta por repo, todas a la vez, como los recuentos de los tableros.
    consultar = demo.issues_abiertos if DEMO else github.issues_abiertos
    with ThreadPoolExecutor() as hilos:
        return dict(zip(repos, hilos.map(consultar, repos), strict=True))


def _issues_abiertos(repos: tuple[str, ...]) -> dict[str, dict[int, bool] | None]:
    estados = _issues_abiertos_en_cache(repos)
    # Un fallo de `gh` no se guarda: el siguiente rerun vuelve a consultar.
    if None in estados.values():
        _issues_abiertos_en_cache.clear(repos)
    return estados


def _actualizar_adrs() -> None:
    _adrs_por_carpeta.clear()
    _issues_abiertos_en_cache.clear()


def _filas_adr(proyecto: dict, estados: dict[str, dict[int, bool] | None]) -> list[dict]:
    """Las ADR del proyecto con el estado de cada issue (None si no se sabe) y su implementación."""
    filas = []
    for adr in proyecto["adrs"]:
        issues = [
            {
                "ref": f"#{n}" if repo == proyecto["repo"] else f"{repo}#{n}",
                "url": f"https://github.com/{repo}/issues/{n}",
                "abierto": (estados.get(repo) or {}).get(n),
            }
            for repo, n in adr["issues"]
        ]
        abiertos = [i["abierto"] for i in issues]
        filas.append(
            {
                **adr,
                "issues": issues,
                "implementacion": adrs.implementacion(adr["estado"], abiertos),
                "revisar": adrs.para_revisar(adr["estado"], abiertos),
            }
        )
    return filas


def _nombre_estado(estado: str | None) -> str:
    return t(f"adr.estado.{estado}" if estado else "adr.estado.sin")


def _proyecto_adr_a_url() -> None:
    if st.session_state["adr_proyecto"] is None:
        st.query_params.pop("proyecto", None)
    else:
        st.query_params["proyecto"] = st.session_state["adr_proyecto"]


def render_adr() -> None:
    st.title(t("pagina.ADR"), anchor=False)
    grupos = _adrs_por_carpeta(_idioma())
    if not grupos:
        st.info(t("adr.vacio"))
        return

    repos = tuple(sorted({repo for _n, p in grupos for a in p["adrs"] for repo, _numero in a["issues"]}))
    estados = _issues_abiertos(repos)
    filas = {p["carpeta"]: _filas_adr(p, estados) for _n, p in grupos}
    total = sum(len(f) for f in filas.values())

    col_resumen, col_boton = st.columns([4, 1], vertical_alignment="center")
    with col_resumen:
        st.caption(t("adr.resumen", n=total, proyectos=len(grupos)))
    with col_boton, st.container(horizontal=True, horizontal_alignment="right"):
        st.button(t("adr.actualizar"), icon=":material/refresh:", key="actualizar_adr", on_click=_actualizar_adrs)

    claves = adrs.ESTADOS + ([None] if any(f["estado"] is None for fs in filas.values() for f in fs) else [])
    nombres = [_nombre_estado(e) for e in claves]
    colores = graficos.COLORES_ADR[: len(adrs.ESTADOS)] + [graficos.GRIS] * (len(claves) - len(adrs.ESTADOS))
    recuentos = [
        (
            nombres_grupo,
            {_nombre_estado(e): sum(f["estado"] == e for f in filas[p["carpeta"]]) for e in claves},
        )
        for nombres_grupo, p in grupos
    ]
    revisar = [
        (graficos.etiqueta_tablero(nombres_grupo), f["numero"], f["titulo"], t("adr.aviso_propuesta"))
        for nombres_grupo, p in grupos
        for f in filas[p["carpeta"]]
        if f["revisar"]
    ]
    todas = [f for fs in filas.values() for f in fs]
    propuestas = sum(f["estado"] == "Propuesta" for f in todas)
    en_curso = sum(f["estado"] == "Aceptada" and f["implementacion"] == "en_curso" for f in todas)

    ejes = {"proyecto": t("eje.proyecto"), "estado": t("eje.estado")}
    por_estado = [(n, sum(c[n] for _g, c in recuentos)) for n in nombres]

    def _grafico_adr() -> None:
        st.html(graficos.leyenda(nombres, colores))
        st.altair_chart(graficos.por_estado(recuentos, nombres, colores, ejes, t("eje.adr")), width="stretch")

    def _revisar_adr() -> None:
        if revisar:
            st.html(graficos.revisar_adr(revisar))
        else:
            st.markdown(t("adr.revisar_nada"))
        st.caption(t("adr.cuentas", propuestas=propuestas, en_curso=en_curso))

    _tarjetas_plegables(
        "tarjetas_adr",
        [
            (
                "adr_grafico",
                t("adr.grafico"),
                pista(t("adr.grafico_sub")),
                " · ".join(f"{nombre}: {n}" for nombre, n in por_estado if n),
                _grafico_adr,
            ),
            (
                "adr_revisar",
                t("adr.revisar"),
                pista(t("adr.revisar_sub")),
                t("adr.revisar_resumen", n=len(revisar), propuestas=propuestas, en_curso=en_curso),
                _revisar_adr,
            ),
        ],
    )

    opciones = {p["carpeta"]: (nombres_grupo, p) for nombres_grupo, p in grupos}
    # Sin bind: la URL guardaría la etiqueta, que lleva el número de ADR y cambia con él. La
    # carpeta va en la URL a mano y solo inicializa el widget la primera vez.
    if "adr_proyecto" not in st.session_state:
        st.session_state["adr_proyecto"] = (
            st.query_params.get("proyecto") if st.query_params.get("proyecto") in opciones else None
        )
    with st.container(horizontal=True, vertical_alignment="center"):
        texto = _buscar("buscar_adr", t("buscar.adr"))
        elegido = st.selectbox(
            t("adr.proyecto"),
            list(opciones),
            placeholder=t("adr.todos"),
            format_func=lambda c: f"{' · '.join(opciones[c][0])} ({len(opciones[c][1]['adrs'])})",
            key="adr_proyecto",
            on_change=_proyecto_adr_a_url,
            label_visibility="collapsed",
            width=420,
        )
        # Los estados que hay y, aparte, las aceptadas que aún tienen issues abiertos.
        # OR entre las pastillas elegidas; ninguna, todas.
        seleccion = st.pills(
            t("adr.filtros"),
            [*claves, "en_curso"],
            selection_mode="multi",
            format_func=lambda o: t("adr.filtro.en_curso") if o == "en_curso" else _nombre_estado(o),
            label_visibility="collapsed",
            key="adr_filtros",
            bind="query-params",
            width="content",
        )

    buscado = texto.strip().casefold()

    def _pasa(nombres_grupo: list[str], f: dict) -> bool:
        if buscado and buscado not in " ".join([*nombres_grupo, f["numero"], f["titulo"]]).casefold():
            return False
        if not seleccion:
            return True
        en_curso = f["estado"] == "Aceptada" and f["implementacion"] == "en_curso"
        return f["estado"] in seleccion or ("en_curso" in seleccion and en_curso)

    visibles = [
        (nombres_grupo, p, f)
        for nombres_grupo, p in grupos
        if elegido is None or p["carpeta"] == elegido
        for f in filas[p["carpeta"]]
        if _pasa(nombres_grupo, f)
    ]
    # Descendente por issues abiertos y, a igualdad, por issues en total; sorted es estable,
    # así que el empate conserva el orden de proyectos y de número.
    visibles.sort(key=lambda v: (sum(bool(i["abierto"]) for i in v[2]["issues"]), len(v[2]["issues"])), reverse=True)
    textos_tabla = {
        "proyecto": t("adr.col.proyecto"),
        "adr": t("adr.col.adr"),
        "decision": t("adr.col.decision"),
        "estado": t("adr.col.estado"),
        "implementacion": t("adr.col.implementacion"),
        "issues": t("adr.col.issues"),
        "abierto": t("adr.issue.abierto"),
        "cerrado": t("adr.issue.cerrado"),
    }
    st.caption(t("adr.mostradas", n=len(visibles), total=total))
    st.html(
        graficos.tabla_adr(
            [
                {
                    "proyecto": graficos.etiqueta_tablero(nombres_grupo),
                    "numero": f["numero"],
                    "url": f"{p['url_carpeta']}/{f['fichero']}" if p["url_carpeta"] else None,
                    "titulo": f["titulo"],
                    "estado": _nombre_estado(f["estado"]),
                    "color": graficos.COLORES_ADR[adrs.ESTADOS.index(f["estado"])] if f["estado"] else graficos.GRIS,
                    "implementacion": t(f"adr.impl.{f['implementacion']}") if f["implementacion"] else "—",
                    # Lo que no tiene estado o implementación conocidos va al final al ordenar.
                    "orden_estado": adrs.ESTADOS.index(f["estado"]) if f["estado"] else len(adrs.ESTADOS),
                    "orden_implementacion": (
                        adrs.IMPLEMENTACIONES.index(f["implementacion"])
                        if f["implementacion"]
                        else len(adrs.IMPLEMENTACIONES)
                    ),
                    "aviso": t("adr.aviso_propuesta") if f["revisar"] else "",
                    "issues": f["issues"],
                }
                for nombres_grupo, p, f in visibles
            ],
            textos_tabla,
            con_proyecto=elegido is None,
        ),
        unsafe_allow_javascript=True,
    )
    ayuda(t("adr.leyenda_issues"))


def _guardar_ayuda() -> None:
    activa = st.session_state["ayuda_pantalla"]
    if DEMO:
        st.session_state[AYUDA_DEMO] = activa
    else:
        preferencias.guardar_ayuda(paths.preferencias(), activa)
    st.toast(t("ayuda.guardada"), icon=":material/check:")


def render_configuracion() -> None:
    st.title(t("pagina.Configuracion"), anchor=False)
    st.session_state["ayuda_pantalla"] = con_ayuda()
    st.toggle(t("ayuda.interruptor"), key="ayuda_pantalla", on_change=_guardar_ayuda)
    # Explica el propio interruptor: se ve también con la ayuda apagada.
    st.caption(t("ayuda.explicacion"))


# Una página de función por apartado, con url_path fijo (la de por defecto va en /): al recargar
# o abrir un enlace se vuelve al mismo apartado. El menú se pinta a mano para que vayan antes el título y la frase.
PAGINAS = [
    st.Page(render_proyectos, title=t("pagina.Lanzadera"), icon=":material/apps:", default=True),
    st.Page(render_adr, title=t("pagina.ADR"), icon=":material/gavel:", url_path="adr"),
    st.Page(render_enlaces, title=t("pagina.Enlaces"), icon=":material/link:", url_path="enlaces"),
    st.Page(render_vps, title=t("pagina.VPS"), icon=":material/dns:", url_path="vps"),
    st.Page(render_local, title=t("pagina.Local"), icon=":material/memory:", url_path="local"),
    st.Page(
        render_configuracion, title=t("pagina.Configuracion"), icon=":material/settings:", url_path="configuracion"
    ),
]
pagina = st.navigation(PAGINAS, position="hidden")
# La página principal se llama como la app: solo el nombre, sin repetirlo.
st.set_page_config(page_title=TITULO_APP if pagina is PAGINAS[0] else f"{pagina.title} · {TITULO_APP}")

with st.sidebar:
    st.title(t("app.nombre"), anchor=False)
    st.caption(t("app.frase"))
    if DEMO:
        st.info(t("demo.aviso"), icon=":material/science:")
    for p in PAGINAS:
        st.page_link(p)
    st.segmented_control(
        t("idioma"),
        list(paths.IDIOMAS),
        default=paths.idioma(),
        required=True,
        format_func=str.upper,
        key="idioma",
    )
    if DEMO:
        st.caption(t("demo.repo", url=REPO_PUBLICO))

pagina.run()

import re
import socket
import subprocess
from datetime import date
from pathlib import Path

import psutil
import pytest
import streamlit as st
from conftest import ir_a
from streamlit.testing.v1 import AppTest

import actividad
import demo
import graficos
import idioma as textos
import vps
from config import paths, preferencias

APP = str(Path(__file__).parent.parent / "app.py")
PAGINAS = ["Lanzadera", "ADR", "Enlaces", "VPS", "Local", "Configuracion"]


@pytest.fixture
def modo_demo(monkeypatch):
    """La app en modo demo; cualquier proceso o socket que se abra hace fallar el test."""

    def prohibido(*_args, **_kwargs):
        raise AssertionError("en la demo no se ejecuta nada del sistema")

    monkeypatch.setenv("HOME_LAUNCHER_DEMO", "1")
    monkeypatch.delenv("HOME_LAUNCHER_DATOS", raising=False)
    monkeypatch.delenv("HOME_LAUNCHER_IDIOMA", raising=False)
    for nombre in ["run", "Popen", "check_output", "check_call", "call"]:
        monkeypatch.setattr(subprocess, nombre, prohibido)
    socket_real = socket.socket

    def socket_prohibido(family=socket.AF_INET, *args, **kwargs):
        # AppTest abre un par de sockets locales para su bucle de eventos; los de red no.
        if family == socket.AF_UNIX:
            return socket_real(family, *args, **kwargs)
        return prohibido()

    monkeypatch.setattr(socket, "socket", socket_prohibido)
    for nombre in ["process_iter", "net_connections", "Process", "virtual_memory"]:
        monkeypatch.setattr(psutil, nombre, prohibido)
    st.cache_data.clear()


def _abrir(pagina="Lanzadera"):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    if pagina != "Lanzadera":
        ir_a(at, pagina.lower())
    return at


def _tabla(at):
    # La última tabla pintada; la regla de las leyendas también es un st.html y va al final.
    return [h.proto.body for h in at.get("html") if "stCaptionContainer" not in h.proto.body][-1]


@pytest.mark.parametrize("idioma", paths.IDIOMAS)
@pytest.mark.parametrize("pagina", PAGINAS)
def test_las_paginas_de_la_demo_no_ejecutan_nada(modo_demo, monkeypatch, pagina, idioma):
    # Por entorno y no por session_state: AppTest aplica el format_func del menú fuera de la
    # ejecución del script, donde solo ve el idioma por defecto.
    monkeypatch.setenv("HOME_LAUNCHER_IDIOMA", idioma)
    at = _abrir(pagina)
    assert not at.exception
    assert at.sidebar.info[0].value == textos.texto(idioma, "demo.aviso")


def test_la_demo_empieza_en_ingles_con_los_interruptores_deshabilitados(modo_demo):
    at = _abrir()
    assert at.title[0].value == "Launchpad"
    assert [enlace.value for enlace in at.sidebar.get("page_link")] == [
        "Launchpad",
        "ADRs",
        "Links",
        "VPS",
        "Local",
        "Settings",
    ]
    assert at.toggle and all(toggle.disabled for toggle in at.toggle)


def test_los_graficos_siguen_plegados_al_volver_de_otra_pagina(modo_demo):
    at = _abrir()
    assert len(at.get("vega_lite_chart")) == 2
    # Un botón en cada tarjeta: cualquiera de los dos pliega las dos.
    at.button(key="plegar_actividad").click().run()
    assert not at.get("vega_lite_chart")
    ir_a(at, "vps")
    ir_a(at, "")
    assert not at.get("vega_lite_chart")
    at.button(key="plegar_issues").click().run()
    assert len(at.get("vega_lite_chart")) == 2


def test_el_proyecto_de_adr_se_guarda_en_la_url_y_sale_de_ella(modo_demo):
    at = _abrir("ADR")
    at.selectbox(key="adr_proyecto").select_index(1).run()
    assert at.query_params["proyecto"] == "budget"
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["proyecto"] = "budget"
    ir_a(at.run(), "adr")
    assert at.selectbox(key="adr_proyecto").value == "budget"


def test_la_tabla_de_adr_muestra_todas_y_filtra_por_estado(modo_demo):
    at = _abrir("ADR")
    assert at.selectbox(key="adr_proyecto").value is None
    tabla = _tabla(at)
    assert '>Project<span class="flecha"' in tabla
    # De más a menos issues abiertos: las de un issue abierto van antes que las sin issues.
    assert tabla.index("Rules valid per year") < tabla.index("CSV files as storage")
    at.pills(key="adr_filtros").set_value(["en_curso"]).run()
    tabla = _tabla(at)
    assert "Rules valid per year" in tabla
    assert "Batch export to the phone" not in tabla
    assert "Archive what's resolved" not in tabla
    at.pills(key="adr_filtros").set_value([]).run()
    at.session_state["buscar_adr"] = "telegram"
    at.run()
    tabla = _tabla(at)
    assert "Telegram bot" in tabla
    assert "Rules valid per year" not in tabla


def test_las_tarjetas_de_adr_se_pliegan_juntas_con_su_resumen(modo_demo):
    at = _abrir("ADR")
    at.button(key="plegar_adr_revisar").click().run()
    assert not at.get("vega_lite_chart")
    assert any("to review ·" in c.value for c in at.caption)
    at.button(key="plegar_adr_grafico").click().run()
    assert len(at.get("vega_lite_chart")) == 1


@pytest.mark.parametrize("otro", ["ca", "en"])
def test_los_catalogos_tienen_las_mismas_claves(otro):
    assert textos.catalogo(otro).keys() == textos.catalogo("es").keys()


@pytest.mark.parametrize(
    ("entorno", "demo_activa", "idioma"),
    [
        ({}, False, "es"),
        ({"HOME_LAUNCHER_DEMO": "1"}, True, "en"),
        ({"HOME_LAUNCHER_DEMO": "1", "HOME_LAUNCHER_IDIOMA": "es"}, True, "es"),
        ({"HOME_LAUNCHER_IDIOMA": "en"}, False, "en"),
        ({"HOME_LAUNCHER_IDIOMA": "fr"}, False, "es"),
    ],
)
def test_modo_demo_e_idioma_por_entorno(monkeypatch, entorno, demo_activa, idioma):
    monkeypatch.delenv("HOME_LAUNCHER_DEMO", raising=False)
    monkeypatch.delenv("HOME_LAUNCHER_IDIOMA", raising=False)
    monkeypatch.delenv("HOME_LAUNCHER_DATOS", raising=False)
    for clave, valor in entorno.items():
        monkeypatch.setenv(clave, valor)
    assert paths.demo() is demo_activa
    assert paths.idioma() == idioma
    assert (paths.datos() == paths.DEMO) is demo_activa


def test_la_ram_de_la_demo_solo_cuenta_los_activos():
    proyectos = [{"nombre": "A", "slug": "notes", "puerto": 8510}, {"nombre": "B", "slug": "contacts", "puerto": 8530}]
    medicion = demo.ram(proyectos)["medicion"]
    assert [(m["nombre"], m["kb"], len(m["desglose"]), m["vram_kb"]) for m in medicion["proyectos"]] == [
        ("A", 310 * 1024, 2, 362 * 1024)
    ]
    assert medicion["vram_total_kb"] == 8 * 1024 * 1024


# Salida real de estado_vps.sh y la de la demo, que usa "load" en vez de "carga".
SISTEMA = "host     vps\n{carga}    0.18  0.22  0.19   (2 CPU)"
MEMORIA = (
    "       total    used    free  available\nMem:   3.8Gi   1.6Gi   412Mi      2.2Gi\nSwap:  1.0Gi    96Mi   928Mi"
)
DISCO = "Filesystem  Size  Used Avail Use% Mounted on\n/dev/sda1    38G   21G   16G  58% /\n/dev/sda15  124M   12M  113M  10% /boot/efi"


@pytest.mark.parametrize("carga", ["carga", "load"])
def test_medidores_del_vps(carga):
    secciones = [
        ("Sistema", SISTEMA.format(carga=carga)),
        ("Memoria", MEMORIA),
        ("Disco", DISCO),
        ("Servicios con fallo", "0 servicios con fallo"),
    ]
    medidas = vps.medidores(secciones)
    usado, total, disponible = medidas["memoria"]
    assert round(usado / total * 100) == 42 and disponible == 2.2 * 2**30
    assert medidas["disco"] == (58, "21G", "38G")
    assert medidas["carga"] == (0.18, 2)
    assert medidas["fallos"] == 0


@pytest.mark.parametrize(
    ("fallos", "esperado"),
    [("0 servicios con fallo", 0), ("a.service loaded failed failed A\nb.service loaded failed failed B", 2)],
)
def test_medidores_cuentan_los_servicios_con_fallo(fallos, esperado):
    assert vps.medidores([("Servicios con fallo", fallos)])["fallos"] == esperado


def test_medidores_sin_secciones_no_fallan():
    assert vps.medidores([("Sistema", "host vps")]) == {"memoria": None, "disco": None, "carga": None, "fallos": None}


def test_commits_por_dia_suma_los_repositorios_y_rellena_con_ceros(monkeypatch):
    salidas = {"a": "2026-10-20\n2026-10-20\n2026-10-22\n", "b": "2026-10-22\n"}
    monkeypatch.setattr(actividad, "_git", lambda *args: salidas[Path(args[1]).name])
    commits = actividad.commits_por_dia({Path("a"), Path("b")}, date(2026, 10, 19), date(2026, 10, 22))
    assert list(commits.values()) == [0, 2, 0, 2]


@pytest.mark.parametrize(
    ("valores", "esperado"),
    [
        ([], [1, 2, 3, 4, 5]),
        ([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10], [1, 3, 5, 7, 9]),
        ([0, 20, 20, 20], [1, 20, 21, 22, 23]),
    ],
)
def test_cortes_del_mapa_de_actividad_segun_los_datos(valores, esperado):
    assert graficos.cortes(valores) == esperado


@pytest.mark.parametrize(("oscuro", "fondo", "vacio"), [(False, "white", "#ebedf0"), (True, "#0E1117", "#1f232b")])
def test_el_mapa_de_actividad_sigue_al_tema(monkeypatch, oscuro, fondo, vacio):
    # Vega no lee el CSS de la página: el hueco entre celdas y el gris del cero salen del tema.
    monkeypatch.setattr(graficos, "_oscuro", lambda: oscuro)
    spec = graficos.actividad({date(2026, 11, 2): 0, date(2026, 11, 3): 4}, "es", {"dia": "Día", "commits": "N"})
    spec = spec.to_dict()
    assert spec["mark"]["stroke"] == fondo
    rampa = spec["encoding"]["color"]["scale"]["range"]
    assert rampa[0] == vacio
    # En oscuro, poca actividad es el azul más apagado, como en GitHub.
    assert rampa[1] == (graficos.AZUL[-1] if oscuro else graficos.AZUL[1])


@pytest.mark.parametrize(
    ("nombres", "maximo", "esperado"),
    [
        (["Home"], 36, "Home"),
        (["Acme Studio (acme)", "Notes vault", "Budget tracker"], 36, "acme · Notes vault · Budget tracker"),
        (["Acme Studio (acme)", "Notes vault", "Budget tracker"], 24, "acme · Notes vault +1"),
        (["Acme Studio (acme)", "Notes vault", "Budget tracker"], 8, "acme +2"),
        (["Un nombre muy largo sin alias"], 12, "Un nombre m…"),
        (["Un nombre muy largo sin alias", "Otro"], 12, "Un nombr… +1"),
    ],
)
def test_etiqueta_de_un_tablero_compartido_se_resume_si_no_cabe(nombres, maximo, esperado):
    assert graficos.etiqueta_tablero(nombres, maximo) == esperado


def test_tabla_de_adr_ordenable_por_proyecto_adr_decision_estado_e_implementacion():
    fila = {
        "proyecto": "Acme",
        "numero": "0007",
        "url": None,
        "titulo": "Usar <SQLite>",
        "estado": "Aceptada",
        "color": "#000",
        "implementacion": "En curso",
        "orden_estado": 1,
        "orden_implementacion": 1,
        "aviso": "",
        "issues": [],
    }
    textos_tabla = {c: c for c in ("proyecto", "adr", "decision", "estado", "implementacion", "issues")}
    tabla = graficos.tabla_adr([fila, {**fila, "numero": "0002"}], textos_tabla, con_proyecto=True)

    assert tabla.count("data-tipo=") == 5
    assert '<th scope="col" style' in tabla  # issues no se ordena
    assert 'data-orden="Acme"' in tabla
    assert 'data-i="0"' in tabla and 'data-i="1"' in tabla  # el orden inicial, para volver a él
    assert 'data-orden="7"' in tabla and 'data-orden="2"' in tabla
    assert 'data-orden="Usar &lt;SQLite&gt;"' in tabla
    assert "<script>" in tabla


def test_actualizar_tableros_refresca_tambien_el_grafico(modo_demo, monkeypatch):
    llamadas = []

    def recuento(owner, numero):
        llamadas.append(numero)
        # Un issue más en Backlog en cada consulta: se ve si el gráfico usa la nueva.
        return {"Backlog": len(llamadas), "Ready": 0, "In progress": 0, "In review": 0, "Done": 0}

    monkeypatch.setattr(demo, "recuento", recuento)
    at = _abrir()
    at.button(key="plegar_issues").click().run()
    antes = next(c.value for c in at.caption if "open issues" in c.value)
    at.button(key="actualizar_tableros").click().run()
    despues = next(c.value for c in at.caption if "open issues" in c.value)
    assert antes != despues


def test_un_fallo_de_gh_no_se_queda_en_cache(modo_demo, monkeypatch):
    red = {"hay": False}

    def recuento(owner, numero):
        return {"Backlog": 1, "Ready": 0, "In progress": 0, "In review": 0, "Done": 0} if red["hay"] else None

    monkeypatch.setattr(demo, "recuento", recuento)
    vacio = textos.catalogo("en")["issues.vacio"]
    at = _abrir()
    assert any(vacio in c.value for c in at.caption)
    red["hay"] = True
    at.run()
    assert not any(vacio in c.value for c in at.caption)


def test_parpadea_solo_la_pastilla_in_progress_del_tablero_con_una_sesion_trabajando(modo_demo):
    at = _abrir()
    latidos = [m.value for m in at.markdown if re.search(r'class="[^"]*\blatido\b', m.value)]
    assert len(latidos) == 1
    assert 'title="In progress · Claude Code working now on: #3 ' in latidos[0]


def test_la_pagina_adr_de_la_demo_marca_la_propuesta_con_los_issues_cerrados(modo_demo):
    at = _abrir("ADR")
    assert len(at.get("vega_lite_chart")) == 1
    revisar = " ".join(h.proto.body for h in at.get("html"))
    assert "Full-text search with SQLite FTS5" in revisar
    at.selectbox(key="adr_proyecto").select("notes").run()
    assert not at.exception
    assert "Proposed with all its issues closed" in _tabla(at)


@pytest.mark.parametrize(
    ("orden", "esperado"),
    [
        # Backlog + Ready + In progress + In review, como el gráfico; a igualdad, el registro.
        ("abiertos", ["Budget tracker", "All businesses", "Launchpad", "Notes vault", "Mail triage", "Contacts sync"]),
        (
            "↓ Backlog",
            ["Budget tracker", "All businesses", "Notes vault", "Job hunt", "Contacts sync", "Business acme"],
        ),
    ],
)
def test_las_pildoras_de_orden_ordenan_y_dejan_al_final_las_filas_sin_tablero(modo_demo, orden, esperado):
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["orden_lanzadera"] = orden
    at.run()
    assert not at.exception
    nombres = [m.value for m in at.markdown if m.value.startswith("**") and m.value != "**GitHub**"]
    assert len(nombres) == 11
    assert nombres[:6] == [f"**{n}**" for n in esperado]
    # Sin tablero, al final y en el orden del registro, para que el interruptor de todas las alcance.
    assert nombres[-2:] == ["**AI agents course**", "**Business bloom**"]


def test_en_la_demo_las_flechas_de_prioridad_no_escriben(modo_demo):
    fichero = paths.DEMO / "prioridades.toml"
    antes = fichero.read_text(encoding="utf-8")
    at = _abrir()
    at.button(key="orden_prioridad").click().run()
    at.button(key="prioridad_bajar_mail").click().run()
    assert not at.exception
    assert at.session_state["prioridades_demo"]["mail"] == 4
    assert fichero.read_text(encoding="utf-8") == antes


@pytest.mark.parametrize("demo_activa", [False, True])
def test_configuracion_guarda_la_ayuda_y_en_demo_no_escribe(monkeypatch, tmp_path, demo_activa):
    # El registro de la demo, copiado a la carpeta temporal: así la escritura se ve sin tocar demo/.
    for fichero in paths.DEMO.iterdir():
        (tmp_path / fichero.name).write_bytes(fichero.read_bytes())
    monkeypatch.setenv("HOME_LAUNCHER_RAIZ", str(tmp_path))
    if demo_activa:
        monkeypatch.setenv("HOME_LAUNCHER_DEMO", "1")
    else:
        monkeypatch.delenv("HOME_LAUNCHER_DEMO", raising=False)
    st.cache_data.clear()
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    ir_a(at, "configuracion")
    at.toggle(key="ayuda_pantalla").set_value(False).run()
    assert not at.exception
    assert at.toggle(key="ayuda_pantalla").value is False
    fichero = tmp_path / "preferencias.toml"
    assert fichero.exists() is not demo_activa
    assert demo_activa or preferencias.ayuda(fichero) is False


@pytest.mark.parametrize("activa", [True, False])
def test_la_ayuda_apagada_quita_explicaciones_y_help(modo_demo, activa):
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ayuda_demo"] = activa
    at.run()
    assert not at.exception
    assert any(c.value == textos.texto("en", "issues.sub") for c in at.caption) is activa
    assert bool(at.button(key="plegar_issues").help) is activa
    # El motivo de un interruptor deshabilitado en la demo se sigue viendo.
    assert all(toggle.help == textos.texto("en", "demo.deshabilitado") for toggle in at.toggle)

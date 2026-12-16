import re
import socket
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest
import streamlit as st
from conftest import ir_a
from streamlit.testing.v1 import AppTest

import ram
from config import prioridades

FIXTURES = Path(__file__).parent / "fixtures"
APP = str(Path(__file__).parent.parent / "app.py")
LISTAR = "a\t4321\t8520\t8001\nb\t4322\t8521\t8002\n"


@pytest.fixture
def lanzadera(monkeypatch):
    """La app con el registro de fixtures y `dev_up.sh` simulado: nada arranca de verdad."""
    llamadas = []
    run_real, popen_real = subprocess.run, subprocess.Popen

    def run(cmd, *args, **kwargs):
        if cmd[:2] == ["./scripts/dev_up.sh", "--listar"]:
            return subprocess.CompletedProcess(cmd, 0, lanzadera.listar, "")
        if cmd in (["./scripts/dev_down.sh"], ["./down.sh"]):
            llamadas.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return run_real(cmd, *args, **kwargs)

    def popen(cmd, *args, **kwargs):
        if cmd[0] in {"./scripts/dev_up.sh", "./up.sh", "./start.sh"}:
            llamadas.append(cmd)
            return None
        return popen_real(cmd, *args, **kwargs)

    lanzadera.listar = LISTAR
    lanzadera.llamadas = llamadas
    monkeypatch.setenv("HOME_LAUNCHER_DATOS", str(FIXTURES))
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", popen)
    # Todos los puertos cerrados: los de los fixtures pueden coincidir con algo que escucha en la máquina.
    monkeypatch.setattr(socket.socket, "connect_ex", lambda _sock, _direccion: 1)
    st.cache_data.clear()
    return lanzadera


def _abrir(buscar=""):
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["buscar_proyecto"] = buscar
    return at.run()


def _contador(at):
    # "N de M" al principio, seguido de los filtros activos: los textos de las tarjetas de
    # gráficos también pueden llevar " de ".
    return next(m[0] for c in at.caption if (m := re.match(r"\d+ de \d+(?= · |$)", c.value)))


def _nombres(at):
    return [m.value for m in at.markdown if m.value.startswith("**") and m.value != "**GitHub**"]


@pytest.mark.parametrize(
    ("buscar", "contador"),
    [("", "7 de 7"), ("multi", "1 de 7"), ("9502", "1 de 7"), ("negocio b", "1 de 7"), ("zzz", "0 de 7")],
)
def test_filtra_por_texto(lanzadera, buscar, contador):
    at = _abrir(buscar)
    assert not at.exception
    assert _contador(at) == contador


def test_negocios_multitenant_como_filas(lanzadera):
    at = _abrir()
    at.button_group(key="filtros_lanzadera").set_value(["heruka-flow"]).run()
    assert _contador(at) == "3 de 7"
    assert [n for n in _nombres(at) if "egocio" in n or "Heruka" in n] == [
        "**Heruka Flow**",
        "**Negocio a**",
        "**Negocio b**",
    ]


def test_sin_multitenant_la_fila_single(lanzadera):
    lanzadera.listar = ""
    at = _abrir()
    at.button_group(key="filtros_lanzadera").set_value(["heruka-flow"]).run()
    assert _contador(at) == "2 de 6"
    # Heruka Flow sigue enlazando a su repositorio y tablero, sin interruptor.
    assert [n for n in _nombres(at) if n in {"**Heruka Flow**", "**Único**"}] == ["**Heruka Flow**", "**Único**"]
    assert "switch_negocios_todos" not in at.session_state


def test_pildoras_de_carpeta_tipo_y_estado(lanzadera):
    opciones = _abrir().button_group(key="filtros_lanzadera").options
    assert opciones == ["Apps", "Otros", "heruka-flow", "Streamlit", "Wagtail", "activo", "parado"]


@pytest.mark.parametrize(
    ("filtro", "contador"),
    [
        # Los negocios salen por su Panel, que es Streamlit.
        (["Streamlit"], "4 de 7"),
        # OR entre tipos; las filas sin tipo (Docs) quedan fuera.
        (["Streamlit", "Wagtail"], "5 de 7"),
        # AND con la carpeta.
        (["Wagtail", "Apps"], "0 de 7"),
    ],
)
def test_filtra_por_tipo(lanzadera, filtro, contador):
    at = _abrir()
    at.button_group(key="filtros_lanzadera").set_value(filtro).run()
    assert not at.exception
    assert _contador(at) == contador


@pytest.mark.parametrize(("filtro", "enlaces"), [([], "Panel · Frontend"), (["Streamlit"], "Panel")])
def test_con_un_filtro_de_tipo_solo_los_enlaces_de_ese_tipo(lanzadera, monkeypatch, filtro, enlaces):
    lanzadera.listar = ""
    monkeypatch.setattr(socket.socket, "connect_ex", lambda _sock, direccion: 0 if direccion[1] == 9505 else 1)
    at = _abrir()
    at.button_group(key="filtros_lanzadera").set_value(filtro).run()
    assert not at.exception
    assert "**Único**" in _nombres(at)
    pintados = [m.value for m in at.markdown if m.value.startswith("[Panel]")]
    assert [" · ".join(re.findall(r"\[([^\]]+)\]", v)) for v in pintados] == [enlaces]


@pytest.mark.parametrize(
    ("filtro", "con_docs"), [([], True), (["Otros"], True), (["activo"], False), (["parado"], False)]
)
def test_un_proyecto_sin_puerto_no_tiene_estado(lanzadera, filtro, con_docs):
    at = _abrir()
    at.button_group(key="filtros_lanzadera").set_value(filtro).run()
    assert not at.exception
    assert ("**Docs**" in _nombres(at)) == con_docs
    assert "switch_docs" not in [t.key for t in at.toggle]


def test_el_interruptor_de_un_negocio_relanza_el_stack(lanzadera, monkeypatch):
    at = _abrir()
    # Los puertos de los fixtures nunca se abren: sin esto, iniciar_negocios esperaría el máximo.
    # Solo aquí: AppTest también duerme mientras espera al script.
    monkeypatch.setattr(time, "sleep", lambda _segundos: None)
    at.toggle(key="switch_negocio_b").set_value(True).run()
    assert not at.exception
    assert lanzadera.llamadas == [
        ["./scripts/dev_down.sh"],
        ["./scripts/dev_up.sh", "--skip-checks", "--negocios", "b"],
    ]


def test_iniciar_espera_una_vez_cada_puerto_de_los_enlaces(lanzadera, monkeypatch):
    # Multi tiene la UI y su admin (otro host) en el mismo puerto 9504.
    at = _abrir()
    comprobados = []

    def connect_ex(_sock, direccion):
        comprobados.append(direccion)
        return 0

    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    at.toggle(key="switch_multi").set_value(True).run()
    assert not at.exception
    assert lanzadera.llamadas == [["./up.sh"]]
    assert comprobados.count(("127.0.0.1", 9504)) == 1


@pytest.mark.parametrize(
    ("buscar", "llamadas"),
    [
        (
            "",
            [
                ["./scripts/dev_down.sh"],
                ["./scripts/dev_up.sh", "--skip-checks", "--negocios", "a,b"],
                ["./start.sh"],
                ["./up.sh"],
            ],
        ),
        ("multi", [["./up.sh"]]),
        ("negocio b", [["./scripts/dev_down.sh"], ["./scripts/dev_up.sh", "--skip-checks", "--negocios", "b"]]),
    ],
)
def test_el_interruptor_de_la_cabecera_arranca_las_filas_visibles(lanzadera, monkeypatch, buscar, llamadas):
    at = _abrir(buscar)
    monkeypatch.setattr(time, "sleep", lambda _segundos: None)
    assert at.toggle(key="switch_todos").value is False
    at.toggle(key="switch_todos").set_value(True).run()
    assert not at.exception
    # Los proyectos arrancan en paralelo: el orden entre ellos no está fijado; los negocios, una sola vez.
    assert sorted(lanzadera.llamadas) == sorted(llamadas)


@pytest.mark.parametrize("encender", [True, False])
def test_el_interruptor_de_la_cabecera_actualiza_los_de_cada_fila(lanzadera, monkeypatch, encender):
    # Arrancados o parados por la cabecera, el interruptor de cada fila refleja el estado nuevo.
    monkeypatch.setattr(socket.socket, "connect_ex", lambda _sock, _direccion: 0 if not encender else 1)
    monkeypatch.setattr(ram, "pid_en_puerto", lambda _puerto: None)
    at = _abrir("multi")
    monkeypatch.setattr(time, "sleep", lambda _segundos: None)
    assert at.toggle(key="switch_multi").value is not encender
    monkeypatch.setattr(socket.socket, "connect_ex", lambda _sock, _direccion: 0 if encender else 1)
    at.toggle(key="switch_todos").set_value(encender).run()
    assert not at.exception
    assert at.toggle(key="switch_multi").value is encender


def test_el_interruptor_de_la_cabecera_sin_filas_arrancables_esta_deshabilitado(lanzadera):
    assert _abrir("docs").toggle(key="switch_todos").disabled


def test_menu_sin_negocios(lanzadera):
    assert [enlace.value for enlace in _abrir().sidebar.get("page_link")] == [
        "Lanzadera",
        "ADR",
        "Enlaces",
        "VPS",
        "Local",
        "Configuración",
    ]


@pytest.fixture
def sin_negocios(lanzadera, monkeypatch, tmp_path):
    """El registro de fixtures sin `[negocios]`: un launcher sin heruka-flow."""
    registro = (FIXTURES / "proyectos.toml").read_text(encoding="utf-8")
    (tmp_path / "proyectos.toml").write_text(registro[: registro.index("[negocios]")], encoding="utf-8")
    monkeypatch.setenv("HOME_LAUNCHER_DATOS", str(tmp_path))
    return lanzadera


def test_sin_negocios_en_el_registro_no_hay_filas_ni_pildora(sin_negocios):
    at = _abrir()
    assert not at.exception
    assert _contador(at) == "4 de 4"
    assert "heruka-flow" not in at.button_group(key="filtros_lanzadera").options


def test_sin_negocios_local_mide_solo_los_proyectos(sin_negocios, monkeypatch):
    medidos = []

    def consultar(proyectos):
        medidos.extend(p["slug"] for p in proyectos)
        return {"medicion": {"proyectos": [], "compartidos": []}, "hora": datetime.now(), "error": None}

    monkeypatch.setattr(ram, "consultar", consultar)
    at = _abrir()
    ir_a(at, "local")
    assert not at.exception
    assert medidos == ["esta", "simple", "multi"]


@pytest.mark.parametrize(
    ("listar", "fila", "puertos"),
    [
        (LISTAR, "negocios", [4321, 8520, 4322, 8521, 8001]),
        ("", "unico", [9505, 9506]),
    ],
)
def test_local_mide_los_negocios_o_el_single(lanzadera, monkeypatch, listar, fila, puertos):
    # Single y multi-tenant se excluyen: una sola fila de heruka-flow, nunca las dos.
    lanzadera.listar = listar
    medidos = []

    def consultar(proyectos):
        medidos.extend(proyectos)
        return {"medicion": {"proyectos": [], "compartidos": []}, "hora": datetime.now(), "error": None}

    monkeypatch.setattr(ram, "consultar", consultar)
    at = _abrir()
    ir_a(at, "local")
    assert not at.exception
    assert [p["slug"] for p in medidos] == ["esta", "simple", "multi", fila]
    assert [puerto for _etiqueta, puerto, *_ in medidos[-1].get("enlaces", [])] == puertos


ATAJOS = """
# Sin puerto pero con proceso (ADR-0017): estado por la línea de comando de sus procesos.
[[proyecto]]
nombre = "Atajos"
slug = "atajos"
ruta = "Windows/atajos"
cmd = ["./arrancar.sh"]
proceso = "atajos.ahk"
"""


@pytest.fixture
def con_proceso(lanzadera, monkeypatch, tmp_path):
    """El registro de fixtures con un proyecto sin puerto que se reconoce por su proceso."""
    registro = (FIXTURES / "proyectos.toml").read_text(encoding="utf-8")
    corte = registro.index("[negocios]")
    (tmp_path / "proyectos.toml").write_text(registro[:corte] + ATAJOS + "\n" + registro[corte:], encoding="utf-8")
    monkeypatch.setenv("HOME_LAUNCHER_DATOS", str(tmp_path))
    con_proceso.filas = {}
    con_proceso.terminados = []
    monkeypatch.setattr(ram, "leer_procesos", lambda: con_proceso.filas)
    monkeypatch.setattr(ram, "terminar", lambda pid, windows: con_proceso.terminados.append(pid))
    return con_proceso


@pytest.mark.parametrize(
    ("filas", "estado"), [({}, "parado"), ({700: (1, 0, "AutoHotkey64.exe atajos.ahk")}, "activo")]
)
def test_un_proyecto_sin_puerto_con_proceso_tiene_estado_e_interruptor(con_proceso, filas, estado):
    con_proceso.filas = filas
    at = _abrir()
    assert not at.exception
    assert at.toggle(key="switch_atajos").value == (estado == "activo")
    at.button_group(key="filtros_lanzadera").set_value([estado]).run()
    assert "**Atajos**" in _nombres(at)


def test_parar_un_proyecto_sin_puerto_termina_sus_procesos(con_proceso, monkeypatch):
    con_proceso.filas = {700: (1, 0, "cmd.exe /c arrancar.cmd"), 701: (700, 0, "AutoHotkey64.exe atajos.ahk")}
    at = _abrir()
    monkeypatch.setattr(time, "sleep", lambda _segundos: None)
    at.toggle(key="switch_atajos").set_value(False).run()
    assert not at.exception
    assert con_proceso.terminados == [701]


def test_adr_sin_proyectos_con_adr_lo_explica(lanzadera, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME_LAUNCHER_RAIZ", str(tmp_path))
    at = _abrir()
    ir_a(at, "adr")
    assert not at.exception
    assert at.info[0].value == "Ningún proyecto del registro tiene ADR en `doc/A2-ADR/`."


def test_el_interruptor_de_la_cabecera_para_las_activas_visibles(con_proceso, monkeypatch):
    con_proceso.filas = {700: (1, 0, "AutoHotkey64.exe atajos.ahk")}
    at = _abrir()
    at.button_group(key="filtros_lanzadera").set_value(["activo"]).run()
    assert at.toggle(key="switch_todos").value is True
    monkeypatch.setattr(time, "sleep", lambda _segundos: None)
    at.toggle(key="switch_todos").set_value(False).run()
    assert not at.exception
    assert con_proceso.terminados == [700]


@pytest.mark.parametrize(
    ("clics", "esperado"),
    [
        # Las filas sin valor ("—") van al final en los dos sentidos.
        (["orden_puerto"], ["Negocio a", "Negocio b", "Esta app", "Simple", "Multi", "Docs", "Heruka Flow"]),
        (["orden_puerto"] * 2, ["Multi", "Simple", "Esta app", "Negocio b", "Negocio a", "Docs", "Heruka Flow"]),
        # El tercer clic vuelve al orden del registro.
        (["orden_puerto"] * 3, ["Esta app", "Simple", "Multi", "Docs", "Heruka Flow", "Negocio a", "Negocio b"]),
        (["orden_proyecto"], ["Docs", "Esta app", "Heruka Flow", "Multi", "Negocio a", "Negocio b", "Simple"]),
        # Esta app sale activa; el resto, parado; Docs no tiene estado.
        (["orden_estado"], ["Esta app", "Simple", "Multi", "Heruka Flow", "Negocio a", "Negocio b", "Docs"]),
        # Todo parado: nadie tiene enlaces y queda el orden del registro.
        (["orden_enlaces"], ["Esta app", "Simple", "Multi", "Docs", "Heruka Flow", "Negocio a", "Negocio b"]),
    ],
)
def test_las_cabeceras_ordenan_la_tabla(lanzadera, clics, esperado):
    at = _abrir()
    for clic in clics:
        at.button(key=clic).click().run()
    assert not at.exception
    assert _nombres(at) == [f"**{n}**" for n in esperado]


def test_ordenar_por_cabecera_quita_el_orden_por_issues(lanzadera):
    at = _abrir()
    at.session_state["orden_lanzadera"] = "↓ Ready"
    at.button(key="orden_puerto").click().run()
    assert at.session_state["orden_lanzadera"] is None


@pytest.fixture
def con_prioridades(lanzadera, monkeypatch, tmp_path):
    """La carpeta de fixtures copiada a una temporal, con prioridades: las flechas escriben ahí."""
    for fichero in FIXTURES.iterdir():
        (tmp_path / fichero.name).write_bytes(fichero.read_bytes())
    (tmp_path / "prioridades.toml").write_text("simple = 2\nmulti = 5\na = 2\n", encoding="utf-8")
    monkeypatch.setenv("HOME_LAUNCHER_DATOS", str(tmp_path))
    return tmp_path / "prioridades.toml"


@pytest.mark.parametrize(
    ("clics", "esperado"),
    [
        # El primer clic, de más a menos; sin prioridad, al final; a igualdad, el orden del registro.
        (1, ["Multi", "Simple", "Negocio a", "Esta app", "Docs", "Heruka Flow", "Negocio b"]),
        (2, ["Simple", "Negocio a", "Multi", "Esta app", "Docs", "Heruka Flow", "Negocio b"]),
        (3, ["Esta app", "Simple", "Multi", "Docs", "Heruka Flow", "Negocio a", "Negocio b"]),
    ],
)
def test_la_cabecera_prioridad_empieza_de_mas_a_menos(con_prioridades, clics, esperado):
    at = _abrir()
    for _ in range(clics):
        at.button(key="orden_prioridad").click().run()
    assert not at.exception
    assert _nombres(at) == [f"**{n}**" for n in esperado]


def test_las_flechas_solo_salen_ordenando_por_prioridad(con_prioridades):
    at = _abrir()
    assert not any(b.key == "prioridad_subir_multi" for b in at.button)
    at.button(key="orden_prioridad").click().run()
    assert at.button(key="prioridad_subir_multi").disabled  # ya está en 5
    assert at.button(key="prioridad_bajar_docs").disabled  # sin prioridad
    assert not at.button(key="prioridad_subir_docs").disabled


def test_las_flechas_cambian_la_prioridad_y_la_guardan(con_prioridades):
    at = _abrir()
    at.button(key="orden_prioridad").click().run()
    at.button(key="prioridad_subir_simple").click().run()
    at.button(key="prioridad_subir_docs").click().run()
    at.button(key="prioridad_bajar_negocio_a").click().run()
    assert not at.exception
    assert prioridades.cargar(con_prioridades) == {"simple": 3, "multi": 5, "a": 1, "docs": 1}
    assert _nombres(at)[:4] == ["**Multi**", "**Simple**", "**Docs**", "**Negocio a**"]


def test_un_negocio_con_el_slug_de_un_proyecto_no_repite_las_claves_de_las_flechas(lanzadera, con_prioridades):
    # `dev_up.sh --listar` decide los ids de los negocios; uno puede coincidir con un slug del registro.
    lanzadera.listar = "simple\t4321\t8520\t8001\n"
    at = _abrir()
    at.button(key="orden_prioridad").click().run()
    assert not at.exception
    assert at.button(key="prioridad_subir_simple")
    assert at.button(key="prioridad_subir_negocio_simple")

# 11. Arquitectura actual

Cómo funciona hoy la Lanzadera. Es lo que se lee para saberlo: las ADR de [A2](../A2-ADR/README.md) guardan el porqué de cada punto y no se reescriben, y una decisión nueva actualiza este documento. El detalle de las claves está en [3 — Modelo de datos](3-modelo-de-datos.md) y el de cada página, en [5 — Panel](5-panel-streamlit.md).

## Repos y datos

- **Dos repos** ([0024](../A2-ADR/0024-contenedor-local-y-repo-publico-lanzadera.md)): un contenedor con git solo local, sin remoto y con un hook `pre-push` que bloquea, que versiona `datos/`, `doc-local/` y el puntero al submódulo; y el submódulo `lanzadera/`, público en GitHub, con el código, `doc/`, los tests y la demo. Clonado solo, el submódulo es un proyecto completo sin datos.
- **Carpeta de datos**: `config/paths.py:datos()`, que es `HOME_LAUNCHER_DATOS` si está definida o `../datos` respecto al submódulo. Cada instalación que comparte el contenedor con otra tiene su propia carpeta (`datos-windows/`...) y la apunta con esa variable. Las rutas a datos pasan siempre por `config/paths.py` ([0007](../A2-ADR/0007-estructura-plana-sin-hexagonal.md)).
- **El registro es un dato** ([0004](../A2-ADR/0004-registro-de-proyectos-como-dato.md)): `proyectos.toml`, con un `[[proyecto]]` por fila y `[negocios]`/`[negocios.single]`. Las rutas son relativas a `Data` (`HOME_LAUNCHER_RAIZ`), se relee en cada rerun y dar de alta un proyecto es añadir una fila. Una clave nueva es código y lleva ADR.
- **Otros ficheros de datos**: `enlaces.csv` (página Enlaces), `vps.toml` (página VPS, con alias de `~/.ssh/config` y nunca credenciales; [0008](../A2-ADR/0008-pagina-vps-estado-por-ssh-bajo-demanda.md)) y `prioridades.toml` (prioridad de 1 a 5 de cada fila, que solo escribe el panel; [0023](../A2-ADR/0023-prioridad-de-cada-fila.md)).

## Código

- **Estructura plana** ([0007](../A2-ADR/0007-estructura-plana-sin-hexagonal.md)): `app.py` con las páginas Streamlit y el control de procesos; `config/` con rutas y cargadores (`paths`, `proyectos`, `prioridades`, `vps`); y un módulo por integración: `ram.py` (procesos, puertos y RAM con `psutil`), `negocios.py`, `github.py`, `actividad.py`, `adrs.py`, `vps.py`, más `graficos.py`, `idioma.py` (con los catálogos de `textos/`) y `demo.py`.
- **Tests** con `tests/fixtures/` y `demo/`: ninguno arranca procesos, abre SSH ni necesita `datos/`. Las páginas se comprueban con `streamlit.testing.v1.AppTest`.

## Estado, arranque y parada

- **Cada proyecto sabe arrancarse** ([0002](../A2-ADR/0002-arranque-y-parada-delegados-en-cada-proyecto.md)): `cmd` y `cmd_detener` llaman al script o servicio del propio proyecto, nunca a un comando reconstruido en la Lanzadera. Todo arranque es no interactivo.
- **Estado** ([0025](../A2-ADR/0025-estado-arranque-y-parada-en-linux-y-windows.md)): una fila con `puerto` está activa si el puerto principal acepta conexiones en `127.0.0.1`; una con `proceso` y sin `puerto`, si algún proceso del usuario lleva ese texto en su línea de comandos; una sin ninguno de los dos es de solo enlaces, sin estado ni interruptor. El panel no guarda PID: ve también lo arrancado fuera de él.
- **Arrancar** espera a todos los puertos de la fila (`intentos_espera_inicio × 0,5 s`); **parar** sin `cmd_detener` manda `SIGTERM` al grupo de procesos en Linux y termina el proceso y sus hijos en Windows. La medición de puertos, procesos y RAM es la misma en los dos sistemas, con `psutil`.
- **El launcher** corre como `home-streamlit.service` (servicio de usuario de systemd) en Linux y con `start.cmd` desde la carpeta Inicio en Windows. Reiniciar el servicio para los proyectos arrancados desde el panel.

## Negocios y filas

- **Negocios de heruka-flow** ([0026](../A2-ADR/0026-negocios-tipos-y-github-de-cada-fila.md)): la lista y los puertos los da `dev_up.sh --listar`, cacheada 60 s. Son filas de la tabla de la Lanzadera: Heruka Flow y una por negocio, o `[negocios.single]` sin multi-tenant. Arrancar o parar uno relanza el stack entero, porque el backend es compartido.
- **Tipo**: clave libre `tipo` en la fila y en cada enlace; las píldoras de tipo salen de los valores presentes, y con un filtro activo cada fila enseña solo los enlaces de ese tipo.
- **Enlaces de servicio**: `{etiqueta, puerto, ruta_url?, host?, tipo?}`; `host` solo cambia la URL que abre el navegador, el estado sigue saliendo de `127.0.0.1` ([0013](../A2-ADR/0013-host-opcional-en-los-enlaces.md)).
- **GitHub de cada fila**: el `origin` y el tablero del `CLAUDE.md` con `## Método` más cercano a su carpeta, que es `ruta_github` (o `ruta`) en un proyecto y la carpeta hermana con su id en un negocio. Con `ruta_github = false`, la fila no tiene GitHub.

## Lectura de otros sistemas

- **GitHub** con `gh`: recuento de cada tablero por estado, con el latido del issue en curso que hace parpadear la pastilla In progress ([0016](../A2-ADR/0016-latido-del-issue-en-curso.md)), e issues de las ADR. Todo cacheado; **Actualizar tableros** lo refresca.
- **ADR de cada proyecto** ([0020](../A2-ADR/0020-pagina-adr-estado-de-las-decisiones.md)): se leen de `doc/A2-ADR/NNNN-*.md` (o del primer submódulo), con el contrato de la primera línea y la primera palabra de `## Estado`. La implementación se deduce de sus issues.
- **VPS** ([0008](../A2-ADR/0008-pagina-vps-estado-por-ssh-bajo-demanda.md)): una llamada SSH bajo demanda con un script fijo y de solo lectura, `scripts/estado_vps.sh`; sin refresco automático.
- **Actividad**: `git log` de las carpetas de GitHub de todas las filas.

## Despliegues

- **Uso**: `127.0.0.1:8501`, sin autenticación.
- **Demo pública** ([0027](../A2-ADR/0027-demo-publica-e-interfaz-en-tres-idiomas.md)): el mismo código con `HOME_LAUNCHER_DEMO=1` en Streamlit Community Cloud, que se despliega con cada push a `main`. Es solo lectura de verdad: cada función que consulta el sistema lee `demo/` en vez de ejecutar nada. Los textos visibles salen de `textos/` en español, catalán o inglés (`HOME_LAUNCHER_IDIOMA`).
- **Licencia** MIT para el repo ([0011](../A2-ADR/0011-licencia-mit.md)).

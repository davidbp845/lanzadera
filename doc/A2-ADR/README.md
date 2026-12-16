# A2 — Decisiones de arquitectura (ADR)

Nivel A2 de la [metodología](../A0-Metodologia/metodologia-de-diseno-y-desarrollo.md). Un fichero por decisión: Contexto · Decisión · Alternativas descartadas · Consecuencias · Estado.

Salvo la 0001 y la 0004 (tomadas al aplicar la metodología), recogen decisiones que ya estaban en el código y en su historial. Las ADR guardan el porqué; cómo funciona hoy la Lanzadera se lee en la [arquitectura actual](../A1-Vision/11-arquitectura-actual.md). Una ADR se supera entera, nunca en parte: la que cambia un punto de otra repite lo que sigue vigente de ella.

## Decisiones

| ADR | Decisión | Estado |
|---|---|---|
| [0001](0001-contenedor-local-con-los-datos.md) | Contenedor local con los datos; código y documentación, submódulo | Superada por 0024 |
| [0002](0002-arranque-y-parada-delegados-en-cada-proyecto.md) | Arranque y parada delegados en el script o servicio de cada proyecto | Aceptada |
| [0003](0003-el-puerto-como-fuente-de-verdad.md) | El puerto como fuente de verdad del estado | Superada por 0025 |
| [0004](0004-registro-de-proyectos-como-dato.md) | Registro de proyectos como dato (`datos/proyectos.toml`) | Aceptada |
| [0005](0005-negocios-los-puertos-los-decide-heruka-flow.md) | Negocios: los puertos los decide heruka-flow | Superada por 0026 |
| [0006](0006-el-launcher-como-servicio-de-systemd.md) | El launcher como servicio de usuario de systemd | Superada por 0025 |
| [0007](0007-estructura-plana-sin-hexagonal.md) | Estructura plana (`app.py` + `config/`), sin hexagonal | Aceptada |
| [0008](0008-pagina-vps-estado-por-ssh-bajo-demanda.md) | Página VPS: estado por SSH bajo demanda, servidores en `datos/vps.toml` | Aceptada |
| [0009](0009-negocios-como-filas-de-la-lanzadera.md) | Negocios como filas de la Lanzadera, sin página propia | Superada por 0026 |
| [0010](0010-demo-publica-de-solo-lectura.md) | Demo pública de solo lectura con datos de ejemplo (`HOME_LAUNCHER_DEMO`) | Superada por 0027 |
| [0011](0011-licencia-mit.md) | Licencia MIT para el repo | Aceptada |
| [0012](0012-lanzadera-sustituye-a-home.md) | El repo público `lanzadera` sustituye a `home`, que se archiva | Superada por 0024 |
| [0013](0013-host-opcional-en-los-enlaces.md) | Host opcional en los enlaces de un proyecto (`admin.localhost`) | Aceptada |
| [0014](0014-proyectos-sin-app-solo-enlaces.md) | Proyectos sin app: `puerto` opcional y fila de solo enlaces | Superada por 0025 |
| [0015](0015-tipo-de-aplicacion-en-el-registro.md) | Clave `tipo` en el registro y píldoras por tipo de aplicación (`heruka-flow` sustituye a Negocios) | Superada por 0026 |
| [0016](0016-latido-del-issue-en-curso.md) | Latido del issue en curso en el campo `Latido` del tablero: la pastilla In progress parpadea | Aceptada |
| [0017](0017-lanzadera-en-windows-y-proyectos-sin-puerto.md) | Lanzadera en Windows: clave `proceso` para proyectos sin puerto, `psutil` en los dos sistemas, `start.cmd` desde Inicio | Superada por 0025 |
| [0018](0018-lanzadera-en-macos.md) | Lanzadera en macOS: puertos sin root proceso a proceso, LaunchAgent, `stop.sh` con `psutil`, contenedor propio de cada persona y máquina | Propuesta |
| [0019](0019-perfil-de-usuario-final.md) | Perfil de usuario final (`HOME_LAUNCHER_PERFIL=usuario`): misma aplicación, sin gráficos, GitHub, VPS ni Local | Propuesta |
| [0020](0020-pagina-adr-estado-de-las-decisiones.md) | Página ADR: estado de las decisiones leído de `doc/A2-ADR/` de cada proyecto; la implementación, de sus issues | Aceptada |
| [0021](0021-github-de-la-carpeta-del-repositorio.md) | GitHub de cada fila desde la carpeta de su repositorio: cada negocio, la suya; clave `ruta_github` para los proyectos que arrancan desde otra carpeta | Superada por 0026 |
| [0022](0022-tipo-en-cada-enlace.md) | Clave `tipo` opcional en cada enlace: la fila sale con el tipo de cualquiera de sus enlaces y, con un filtro de tipo, solo muestra los enlaces de ese tipo | Superada por 0026 |
| [0023](0023-prioridad-de-cada-fila.md) | Prioridad de 1 a 5 de cada fila en `datos/prioridades.toml`, escrita desde el panel con flechas ↑/↓ | Aceptada |
| [0024](0024-contenedor-local-y-repo-publico-lanzadera.md) | Contenedor solo local con los datos; el código y la documentación, en el repo público `lanzadera` como submódulo (sustituye a 0001 y 0012) | Aceptada |
| [0025](0025-estado-arranque-y-parada-en-linux-y-windows.md) | Estado por puerto o por proceso, arranque del launcher y parada en Linux y Windows (sustituye a 0003, 0006, 0014 y 0017) | Aceptada |
| [0026](0026-negocios-tipos-y-github-de-cada-fila.md) | Negocios como filas, tipo de aplicación y GitHub de cada fila (sustituye a 0005, 0009, 0015, 0021 y 0022) | Aceptada |
| [0027](0027-demo-publica-e-interfaz-en-tres-idiomas.md) | Demo pública de solo lectura e interfaz en español, català e inglés (sustituye a 0010) | Aceptada |

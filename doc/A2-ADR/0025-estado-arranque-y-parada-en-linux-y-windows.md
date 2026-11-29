# 0025 — Estado por puerto o por proceso, arranque del launcher y parada en Linux y Windows

## Contexto

Cómo sabe la Lanzadera si un proyecto está activo, cómo lo para y cómo arranca ella misma estaba repartido en cuatro ADR que se ampliaban unas a otras: [0003](0003-el-puerto-como-fuente-de-verdad.md) (el puerto como fuente de verdad), [0006](0006-el-launcher-como-servicio-de-systemd.md) (servicio de systemd), [0014](0014-proyectos-sin-app-solo-enlaces.md) (filas sin puerto, de solo enlaces) y [0017](0017-lanzadera-en-windows-y-proyectos-sin-puerto.md) (Windows, `psutil` y la clave `proceso`). Para saber qué rige había que leer las cuatro. Esta ADR las junta sin cambiar nada de lo decidido.

Un proyecto puede arrancarse desde el panel, desde una terminal o como servicio, así que el panel no puede fiarse de lo que lanzó él. La Lanzadera corre en Linux y en Windows con el mismo código, y en Windows hay proyectos que no escuchan en ningún puerto (un script residente). El arranque y la parada de cada proyecto los aporta el propio proyecto ([0002](0002-arranque-y-parada-delegados-en-cada-proyecto.md)).

## Decisión

- **Tres clases de fila**, según `[[proyecto]]` del registro ([0004](0004-registro-de-proyectos-como-dato.md)):
  - **con `puerto`**: está activa si el puerto principal acepta conexiones TCP en `127.0.0.1` (`connect_ex`, 0,3 s);
  - **con `proceso` y sin `puerto`**: está activa si algún proceso del usuario lleva ese texto en su línea de comandos. Tiene `cmd`, interruptor y semáforo, pero no `enlaces`;
  - **sin `puerto` ni `proceso`**: fila de solo enlaces. No lleva `cmd`, `cmd_detener`, `enlaces`, `env` ni `intentos_espera_inicio`; muestra nombre y GitHub, con «—» en puerto, estado y enlaces, y sin interruptor. Cuenta en los filtros de carpeta y tipo, en el buscador, en el orden por issues, en el gráfico de issues y en la actividad; los filtros de estado la dejan fuera y no entra en Local.
- **Arrancar** lanza `cmd` sin interacción (`Popen`, salida a `/dev/null`) en una sesión aparte: `start_new_session=True` en Linux, `CREATE_NEW_PROCESS_GROUP` en Windows. Termina cuando responden el puerto principal y todos los de `enlaces`, con un margen de `intentos_espera_inicio × 0,5 s` (20 por defecto). Tras arrancar o parar, se espera al cambio de estado antes del rerun.
- **Parar sin `cmd_detener`**: en Linux, `SIGTERM` al grupo de procesos del PID encontrado, por puerto o por `proceso`. En Windows, `terminate` del proceso y de sus hijos con `psutil`, y `kill` a los que sigan vivos tras la espera.
- **Medición con `psutil` en los dos sistemas**: conexiones en escucha, PID de cada puerto, RAM, carpeta y línea de comandos de cada proceso, y memoria total. Un puerto de otro usuario sale activo, sin RAM.
- **El launcher se arranca solo**:
  - en Linux, `home-streamlit.service` (copia en `deploy/`), servicio de usuario con `enable`, `Restart=on-failure` y `RequiresMountsFor` del disco `Data`. Los proyectos con servicio propio se arrancan y paran con `systemctl --user start|stop` en su `cmd`/`cmd_detener`;
  - en Windows, `start.cmd` lanza Streamlit con `venv-windows/` (fuera de git, porque `venv/` es el de Linux y la carpeta puede estar compartida) desde un acceso directo en la carpeta Inicio.

  `start.sh`/`stop.sh` son solo para desarrollo.
- **Un registro por sistema**: cada instalación apunta `HOME_LAUNCHER_DATOS` a su carpeta de datos con su `proyectos.toml`. Las rutas siguen siendo relativas a `Data` (`HOME_LAUNCHER_RAIZ`).

## Alternativas descartadas

- **Ficheros de PID**: no ven lo arrancado fuera del panel ni sobreviven a un reinicio del launcher.
- **Comprobar todos los puertos en cada carga**: más lento, y una vez arrancado basta el principal.
- **Un puerto inventado para un proyecto sin app**: saldría como parado, con un interruptor que no hace nada.
- **Una clave `tipo = "enlaces"`**: dice lo mismo que la falta de `puerto` y obliga a validar combinaciones incoherentes.
- **`ss`/`ps`/`/proc` en Linux y `psutil` solo en Windows**: dos caminos que mantener y probar para lo mismo.
- **Terminar el árbol de procesos también en Linux**: puede dejar vivo un proceso que se desligó de su padre y sigue en el grupo, que `killpg` sí alcanza.
- **Exigir `cmd_detener` en Windows**: cada proyecto traería un script de parada aunque baste con terminar su proceso.
- **Arranque del launcher a mano, en `.bashrc` o con una tarea programada de Windows**: depende de abrir una terminal, o es más configuración y menos visible que un acceso directo.

## Consecuencias

- Si otro proceso ocupa el puerto, o un `proceso` es demasiado genérico (`python`), el proyecto parece activo ([9 — Riesgos](../A1-Vision/9-riesgos.md)). Un proyecto con un servicio caído pero el principal vivo sale verde.
- Lo que lee `puerto` contempla `None` y distingue si hay `proceso`: estado, fila, buscador, filtros, Local y RAM.
- Olvidar el `puerto` de un proyecto con app no es un error de carga: sale como fila de solo enlaces, y el fallo se ve en el panel.
- Los proyectos que el panel arranca con `Popen` quedan en el grupo de control del servicio: **reiniciar `home-streamlit` los para**. Los que tienen servicio propio no se ven afectados.
- Cambiar la ruta del código obliga a actualizar el servicio instalado y hacer `daemon-reload`.
- La parada en Windows y el arranque con `start.cmd` solo se verifican en Windows; en Linux se prueban con `psutil` simulado.

## Estado

Aceptada (2026-11-29) — issue #25. Sustituye a [0003](0003-el-puerto-como-fuente-de-verdad.md), [0006](0006-el-launcher-como-servicio-de-systemd.md), [0014](0014-proyectos-sin-app-solo-enlaces.md) y [0017](0017-lanzadera-en-windows-y-proyectos-sin-puerto.md).

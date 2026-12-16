# 3. Modelo de datos

Cuatro ficheros en `datos/` del contenedor, leídos vía `config/paths.py` (`HOME_LAUNCHER_DATOS` o `../datos`; en la demo, `demo/` del repo, con el mismo formato).

## Registro de proyectos — `datos/proyectos.toml`

Cargado por `config/proyectos.py:cargar()`. Las rutas son relativas a la carpeta `Data` (`HOME_LAUNCHER_RAIZ` o tres niveles por encima del repo; en la demo son ficticias y no se leen).

### `[[proyecto]]` — una fila de la página "Lanzadera", en orden

| Clave | Tipo | Obligatoria | Significado |
|---|---|---|---|
| `nombre` | texto | sí | Lo que se muestra |
| `slug` | texto | sí | Identificador estable (clave del interruptor en `st.session_state`) |
| `puerto` | entero | no | Puerto principal: el que decide el semáforo. Sin él ni `proceso`, el proyecto no tiene app: su fila es solo de enlaces de GitHub, sin estado ni interruptor, y no entra en Local ([ADR-0025](../A2-ADR/0025-estado-arranque-y-parada-en-linux-y-windows.md)) |
| `proceso` | texto | no | Para un proyecto sin `puerto` que corre igualmente (un script residente): texto de la línea de comando de su proceso, p. ej. el nombre del script. Está activo si algún proceso lo contiene; tiene interruptor y entra en Local, sin enlaces ([ADR-0025](../A2-ADR/0025-estado-arranque-y-parada-en-linux-y-windows.md)). Tiene que ser específico: uno genérico (`python`) lo daría por activo con cualquier proceso |
| `ruta` | texto | sí | Carpeta del proyecto, relativa a `Data`; `cwd` de `cmd` y `cmd_detener` |
| `ruta_github` | texto | no | Carpeta del repositorio, relativa a `Data`, cuando no es `ruta` (un proyecto que se arranca desde el código de otro). De ella salen el repositorio, el tablero, la actividad y los ADR de la fila; sin ella, de `ruta`. Con `false`, la fila no tiene GitHub: un proyecto que es parte de otro, cuyo GitHub ya sale en la fila de ese otro ([ADR-0026](../A2-ADR/0026-negocios-tipos-y-github-de-cada-fila.md)) |
| `tipo` | texto | no | Framework principal de la app (`Streamlit`, `Astro`, `Wagtail`…), el del servicio del puerto principal. Cada valor distinto es una píldora de tipo en la Lanzadera; se muestra tal cual, así que `streamlit` y `Streamlit` serían dos ([ADR-0026](../A2-ADR/0026-negocios-tipos-y-github-de-cada-fila.md)) |
| `cmd` | lista | no | Comando de arranque. Sin él, la fila es esta misma app (no se para desde sí misma) |
| `cmd_detener` | lista | no | Comando de parada. Sin él, se para a quien escucha `puerto` o a los procesos de `proceso`: `SIGTERM` a su grupo en Linux, su árbol de procesos en Windows |
| `intentos_espera_inicio` | entero | no | Intentos de 0,5 s esperando a que los puertos respondan (por defecto 20 = 10 s) |
| `env` | tabla | no | Variables añadidas al entorno heredado (no lo sustituyen) |
| `enlaces` | lista de `{etiqueta, puerto, ruta_url?, host?, tipo?}` | no | Varios servicios: un enlace por servicio, a `http://<host>:<puerto><ruta_url>` (`host` por defecto `localhost`; [ADR-0013](../A2-ADR/0013-host-opcional-en-los-enlaces.md)). `iniciar()` espera una vez a cada puerto, aunque se repita en varios enlaces. `tipo`, el framework de ese servicio, si no es el de la fila (p. ej. el panel Streamlit de un proyecto Astro): la fila sale también con esa píldora, y con ella solo muestra ese enlace; sin `tipo`, el enlace lleva el de su fila ([ADR-0026](../A2-ADR/0026-negocios-tipos-y-github-de-cada-fila.md)) |

Cada entrada no trivial lleva encima un comentario con el porqué de sus claves (p. ej. por qué necesita `cmd_detener`). Esos comentarios son parte del dato.

### `[negocios]` y `[negocios.single]`

Opcionales: solo tienen sentido con heruka-flow. Sin `[negocios]`, la Lanzadera no tiene filas de negocios ni píldora `heruka-flow`, y Local, la actividad y el gráfico de issues se quedan con los `[[proyecto]]`.

- `negocios.ruta`: carpeta de heruka-flow, donde se ejecutan `dev_up.sh`/`dev_down.sh`.
- `negocios.intentos_espera_inicio`: margen de arranque de cada negocio.
- `negocios.single`: un `[[proyecto]]` más (con `ruta_github` si su repositorio no es heruka-flow), que sale como fila de negocio en la Lanzadera solo si heruka-flow no tiene negocios multi-tenant.

Las filas de negocios, multi-tenant o single, son tipo `heruka-flow` sin escribirlo en el registro. El Panel de cada negocio multi-tenant es `Streamlit`, también en código; el de `negocios.single`, si lo es, lo dice el `tipo` de su enlace.

En memoria, `cargar()` devuelve los proyectos como dicts con `path` (ruta absoluta), `path_github` (la de `ruta_github` o, sin ella, `path`), `puerto`, `cmd` y `tipo` (`None` si faltan) y `enlaces` como tuplas `(etiqueta, puerto, ruta_url, host, tipo)`, con `ruta_url` vacía, `host` `localhost` y `tipo` `None` si faltan. La URL la construye `url_enlace()`.

## Enlaces — `datos/enlaces.csv`

| Columna | Significado |
|---|---|
| `descripcion` | Texto de la fila |
| `enlace` | URL (`http://` o `https://`) |
| `etiquetas` | Cero o más etiquetas separadas por `;` (`Heruka;Calendar`) |

Las etiquetas son libres. El color de cada una sale de una paleta fija por orden alfabético, así que puede cambiar al añadir una etiqueta nueva.

## Prioridades — `datos/prioridades.toml`

Cargado por `config/prioridades.py:cargar()`; lo escribe solo el panel, con las flechas de la columna Prioridad de la Lanzadera ([ADR-0023](../A2-ADR/0023-prioridad-de-cada-fila.md)). Una línea `"<slug>" = <prioridad>` por fila, ordenadas por slug, con la prioridad de 1 a 5 (5 lo más prioritario). El slug es el de cada `[[proyecto]]` y `[negocios.single]`, `negocios` para la fila de todos los negocios y el id de cada negocio multi-tenant. Sin fichero o sin línea, la fila no tiene prioridad; un valor que no es un entero de 1 a 5 se ignora. Cada clic deja el fichero modificado en el contenedor, sin commit.

En la demo, `demo/prioridades.toml` da los valores de partida y las flechas solo los cambian en la sesión.

## Preferencias — `datos/preferencias.toml`

Cargado por `config/preferencias.py:ayuda()`; lo escribe solo la página Configuración del panel. Una clave, `ayuda` (`true`/`false`): si se pinta la ayuda en pantalla. Sin fichero o sin la clave, `true`. En la demo no se lee ni se escribe: la elección dura la sesión.

## Servidores — `datos/vps.toml`

Cargado por `config/vps.py:cargar()` para la página VPS ([ADR-0008](../A2-ADR/0008-pagina-vps-estado-por-ssh-bajo-demanda.md)). Si no existe, la página explica cómo crearlo.

### `[[vps]]` — un servidor; con más de uno, la página muestra un selector

| Clave | Tipo | Obligatoria | Significado |
|---|---|---|---|
| `nombre` | texto | sí | Lo que se muestra en el selector |
| `host` | texto | sí | Alias de `~/.ssh/config`. Usuario, puerto y clave viven allí: ninguna credencial entra en `datos/` |

## Estado de la demo — `demo/estado.toml` y `demo/vps.txt`

Solo en el modo demo ([ADR-0027](../A2-ADR/0027-demo-publica-e-interfaz-en-tres-idiomas.md)), leídos por `demo.py`. Sustituyen a lo que fuera de la demo se consulta al sistema:

| Clave | Sustituye a |
|---|---|
| `activos` | Puertos en escucha |
| `memoria_total_gb` | RAM total de la máquina (`psutil`) |
| `memoria_gpu_gb` | Memoria de la GPU (`nvidia-smi`) |
| `negocios` (`id`, `front`, `panel`, `api`) | `dev_up.sh --listar` |
| `[github.<slug>]` (`repo`, `cuenta` por estado); `negocios`, el de heruka-flow, y cada negocio por su id | Remoto git, tablero del `CLAUDE.md` y recuento con `gh` |
| `[adr.<slug>]` (`adrs`: `numero`, `fichero`, `titulo`, `estado`, `issues` con `n` y `abierto`) | `doc/A2-ADR/` de cada proyecto y el estado de sus issues con `gh` |
| `[ram]`, por slug: `{etiqueta, puerto?, mb}` por servicio | Procesos y puertos de `psutil` |
| `[vram]`, por slug: MB de los proyectos activos que usan la GPU | VRAM por proceso de `nvidia-smi` |

`demo/vps.txt` es una salida de `scripts/estado_vps.sh`, con sus líneas `### <Sección>`.

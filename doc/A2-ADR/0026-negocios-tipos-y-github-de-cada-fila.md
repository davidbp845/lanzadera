# 0026 — Negocios como filas, tipo de aplicación y GitHub de cada fila

## Contexto

Las filas de negocios de heruka-flow, las píldoras por tipo y de qué carpeta sale el GitHub de cada fila se decidieron en cinco ADR que se superaban en parte unas a otras: [0005](0005-negocios-los-puertos-los-decide-heruka-flow.md) (los puertos los decide heruka-flow), [0009](0009-negocios-como-filas-de-la-lanzadera.md) (negocios como filas), [0015](0015-tipo-de-aplicacion-en-el-registro.md) (clave `tipo`), [0021](0021-github-de-la-carpeta-del-repositorio.md) (GitHub de la carpeta del repositorio) y [0022](0022-tipo-en-cada-enlace.md) (tipo en cada enlace). Para saber qué rige había que leer las cinco. Esta ADR las junta sin cambiar nada de lo decidido.

heruka-flow es multi-tenant: varios negocios, cada uno con frontend, panel y API, sobre un único backend (`:8000`). La lista de negocios y sus puertos cambia en heruka-flow, no en la Lanzadera. Las apps se piensan por framework al mantenerlas, y un mismo proyecto puede servir varios (un panel Streamlit y un frontend Astro). Una clave nueva del registro es código y lleva ADR ([0004](0004-registro-de-proyectos-como-dato.md)).

## Decisión

- **Los negocios los da heruka-flow**: la lista y los puertos salen de `scripts/dev_up.sh --listar` (cuatro columnas separadas por tabulador), cacheada con `st.cache_data` 60 s e invalidada al arrancar o parar negocios. La Lanzadera no repite puertos de negocios. Franjas reservadas: frontends 4321-4329, paneles 8520-8529, APIs 8001-8009.
- **Negocios como filas de la tabla de la Lanzadera**, sin página propia:
  - con multi-tenant, una fila agregada **Heruka Flow** y una por negocio, con su puerto de panel y, si está activo, enlaces a Frontend, Panel y API;
  - sin multi-tenant (`--listar` vacío), la fila `[negocios.single]`, igual que un proyecto con `enlaces`.

  Cada interruptor llama a `iniciar_negocios()` con la nueva selección: arrancar o parar uno para el stack con `dev_down.sh` y lo vuelve a levantar con `dev_up.sh --negocios` y los elegidos, porque el backend es compartido. El de Heruka Flow arranca o para todos. Las filas cuentan como carpeta `HerukaLife`, entran en el buscador por nombre e id, y su estado sale de sus puertos.
- **Clave `tipo` opcional** en `[[proyecto]]`, en `[negocios.single]` y en cada enlace de `enlaces`: texto libre con el framework (`"Streamlit"`, `"Astro"`, `"Wagtail"`). El de la fila es el del servicio del puerto principal; un enlace sin `tipo` hereda el de su fila. Las filas de negocios son tipo `heruka-flow`, fijado en código, y el Panel de cada negocio, `Streamlit`.
- **Píldoras de tipo**: una por valor presente en filas y enlaces, en orden alfabético, detrás de las de carpeta, con la paleta de Enlaces por posición y el valor tal cual. La píldora `heruka-flow` sale solo si el registro tiene `[negocios]`. Los tipos se combinan entre sí con OR; tipos, carpetas, estados y buscador, con AND. Una fila sale si su tipo o el de alguno de sus enlaces está activo, y entonces muestra solo los enlaces de los tipos activos (todos si coincide por su propio tipo y el enlace lo hereda).
- **GitHub de cada fila** (columna GitHub, pastillas, orden por issues, gráfico de issues, actividad y página ADR): el `origin` de git y el tablero del `CLAUDE.md` con `## Método` más cercano a su carpeta.
  - Un `[[proyecto]]` o `[negocios.single]` usa `ruta_github` si la tiene (relativa a `Data`) o, si no, `ruta`. Con `ruta_github = false`, la fila no tiene GitHub. `ruta` sigue siendo el `cwd` de `cmd` y `cmd_detener` y la carpeta raíz de las píldoras.
  - Cada negocio multi-tenant usa la carpeta hermana de heruka-flow con su id (`<padre de [negocios] ruta>/<id>`), con lo que tenga. La fila Heruka Flow usa la de heruka-flow.

## Alternativas descartadas

- **Un `[[proyecto]]` por negocio**: duplicaría en el registro la configuración de heruka-flow y no reflejaría el backend compartido.
- **Página propia de negocios**: no hay una vista única de lo que corre en la máquina, y el filtro de la Lanzadera no los alcanza.
- **`--listar` en cada rerun**: con el buscador en vivo, cada pausa al escribir podría costar segundos.
- **Detectar el tipo leyendo la carpeta** (`requirements.txt`, `package.json`): falla con el código en un subdirectorio o con varios servicios.
- **Lista cerrada de tipos en el código**: un framework nuevo obligaría a tocar código.
- **`tipos = [...]` en la fila**: no dice cuál de sus enlaces es la app de ese tipo.
- **Que `--listar` devuelva la carpeta de cada negocio**: cambia el contrato de otro repo por un dato que la convención de carpetas hermanas ya da.
- **Una segunda fila sin app para el repositorio**: el mismo proyecto saldría dos veces y la fila que se arranca seguiría con el GitHub equivocado.

## Consecuencias

- Parar un negocio reinicia los demás (unos 36 s de arranque del backend). Un negocio nuevo puede tardar hasta 60 s en salir; el semáforo no se retrasa, porque sale del puerto ([0025](0025-estado-arranque-y-parada-en-linux-y-windows.md)).
- Depende del formato de salida de `--listar`.
- Cada fila enlaza al repositorio y al tablero de lo que representa. Un negocio cuya carpeta no se llame como su id sale sin GitHub.
- Un `tipo` mal escrito (`"streamlit"` frente a `"Streamlit"`) crea una píldora aparte: el valor no se normaliza. Con muchos valores distintos, la paleta recicla colores.
- Con un filtro de tipo, el orden por la columna Enlaces sigue usando todos los enlaces de la fila.

## Estado

Aceptada (2026-11-29) — issue #25. Sustituye a [0005](0005-negocios-los-puertos-los-decide-heruka-flow.md), [0009](0009-negocios-como-filas-de-la-lanzadera.md), [0015](0015-tipo-de-aplicacion-en-el-registro.md), [0021](0021-github-de-la-carpeta-del-repositorio.md) y [0022](0022-tipo-en-cada-enlace.md).

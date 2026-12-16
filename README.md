# Launchpad

A local launcher for the Streamlit apps (and anything else that listens on a port) you keep on your machine. One page to see what is running, start and stop each project with its own script, open its services, and get a glance at its GitHub board, your git activity and how much RAM everything uses.

![Launchpad demo: the launchpad with its charts, the charts collapsed, links, VPS, local RAM and the Spanish interface](doc/capturas/demo.gif)

*The read-only demo, with sample data. Open it at [lanzadera.streamlit.app](https://lanzadera.streamlit.app) or run it yourself in two commands: [Try the demo](#try-the-demo).*

## What it does (and what it doesn't)

| Does | Doesn't |
|---|---|
| Start and stop each project with its own script or systemd service | Rebuild other projects' start commands |
| Tell whether something is running by its port, whoever started it | Supervise or restart what crashes |
| Wait until every service of a project answers before turning green | Store or show logs |
| Show each project's GitHub repo and board, with issues per status | Edit projects or links from the panel |
| Chart open issues per status, git activity (26-week heatmap) and RAM per project and service | Keep any history |
| Searchable links table with colored tags | |
| Read-only status of a VPS over SSH (memory, disk, load, failed services, containers) | Watch the VPS or act on it |
| English and Spanish interface | Give remote access to the real launcher |

## Pages

- **Launchpad**: two collapsible charts (open issues per status, commit activity), then one row per project with its priority, port, status, links, GitHub repo and board counts, and an on/off switch. Search by name, path or port; filter by folder, app type and status; sort by any column header or by issues in a board column. Sorted by priority, each row gets ↑/↓ arrows to raise or lower it.
- **ADRs**: the architecture decisions of every project, read from its `doc/A2-ADR/`: a chart per project and status, the proposals whose issues are all closed, and per project a table with each decision, its status and its linked issues, open or closed.
- **Links**: your bookmarks as a searchable table with tag filters.
- **VPS**: memory, disk, load and failed-services meters over the raw output of a fixed, read-only script sent over SSH.
- **Local**: total RAM (and GPU memory, with an NVIDIA GPU), running projects, the heaviest one, RAM per project split by service, and which registry ports are listening.

![Launchpad](doc/capturas/launchpad.png)

| Local | VPS |
|---|---|
| ![Local page](doc/capturas/local.png) | ![VPS page](doc/capturas/vps.png) |

## Try the demo

Live at [lanzadera.streamlit.app](https://lanzadera.streamlit.app). To run it locally:

```bash
python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
HOME_LAUNCHER_DEMO=1 ./venv/bin/streamlit run app.py
```

With `HOME_LAUNCHER_DEMO=1` the app reads the sample data in [`demo/`](demo) and runs nothing on your system: no ports, processes, `gh`, `git` or SSH. Switches are disabled and links to `localhost` are plain text.

## Use it with your own projects

The launcher keeps no data in the repo. It reads three files from a data folder: `../datos` next to the repo by default, or `HOME_LAUNCHER_DATOS`.

**`proyectos.toml`**, the project registry ([full format, in Spanish](doc/A1-Vision/3-modelo-de-datos.md)). Each project knows how to start itself; the launcher only calls its script:

```toml
[[proyecto]]
nombre = "Notes vault"       # shown name
slug = "notes"               # stable id
puerto = 8510                # main port: decides running / stopped
ruta = "Apps/notes-vault"    # folder, relative to HOME_LAUNCHER_RAIZ
tipo = "Streamlit"           # optional: app type, one filter pill per value
cmd = ["./start.sh"]         # start command, run from that folder
# cmd_detener = ["./stop.sh"]  optional; otherwise the launcher stops whoever listens on the port
enlaces = [                  # optional: one link per service, and the switch waits for all of them
  { etiqueta = "panel", puerto = 8510 },
  { etiqueta = "telegram bot", puerto = 8511, ruta_url = "/health" },
]
```

A link can carry its own `tipo` when its service uses another framework (a Streamlit panel inside an Astro project): the row also shows under that pill, and with that pill active it shows only the links of that type. A project without `cmd` is the launcher itself. A project without `puerto` but with `proceso` (text from its process's command line, such as its script name) is running while some process carries that text: useful for resident scripts with no port. A project with neither has no app: its row only shows its GitHub repo and board, with no state or switch. The GitHub links, board and activity come from `ruta`, or from the optional `ruta_github` when the repo lives elsewhere (a project started from another project's code); `ruta_github = false` hides them for a project that is part of another one. The `[negocios]` section (a group of multi-tenant "business" rows driven by another project's `dev_up.sh`) is specific to the author's setup and optional: Its rows have type `heruka-flow`; without it there are no business rows and no `heruka-flow` filter. [`demo/proyectos.toml`](demo/proyectos.toml) has a minimal one.

**`enlaces.csv`**: `descripcion,enlace,etiquetas`, with several tags separated by `;`. Other apps add a row with `python3 scripts/anadir_enlace.py "description" "url" "tag1;tag2"`: it rejects URLs without `http(s)://` and duplicates (exit code `1`) and never commits.

**`prioridades.toml`**: `"slug" = 1..5` per row (5 is the highest), written only by the panel's arrows; it never commits. Rows without an entry have no priority.

**`preferencias.toml`**: `ayuda = true|false`, the on-screen help switch, written only by the Settings page.

**`vps.toml`**: `[[vps]]` entries with `nombre` and `host`, an alias from `~/.ssh/config`. Credentials never go in the file. What runs on the server is always [`scripts/estado_vps.sh`](scripts/estado_vps.sh), read-only.

**GitHub boards** are optional. A project gets its repo link from its git `origin` (or its first submodule's) and its board from a line like ``- Tablero: project "Home" (owner `me`, número `9`)`` in the nearest `CLAUDE.md` with a `## Método` section. Board counts need `gh` logged in.

| Variable | Meaning |
|---|---|
| `HOME_LAUNCHER_DATOS` | Data folder (default `../datos`; `demo/` in demo mode) |
| `HOME_LAUNCHER_RAIZ` | Folder the registry paths are relative to (default: three levels above the repo) |
| `HOME_LAUNCHER_DEMO` | `1` for the read-only demo |
| `HOME_LAUNCHER_IDIOMA` | Initial language, `es`, `ca` or `en` (default `es`; `en` in demo mode); switch it in the sidebar |

Run it with `./start.sh` (port 8501, localhost only, set in `.streamlit/config.toml`). It has no authentication: never expose it to a network. For daily use there is a systemd user service in [`deploy/`](deploy). `./reiniciar.sh` restarts that service and waits for the panel to answer; since systemd also stops the projects started from the panel, it lists them and asks first (`--si` skips the question). On Windows, run `start.cmd` instead: it creates its own `venv-windows/` the first time; a shortcut to it in the Startup folder starts it at logon. Processes, ports and RAM are read with `psutil` on both systems; GPU memory per process, with `nvidia-smi` when there is one.

## Development

```bash
./venv/bin/pip install -r requirements.txt -r requirements-dev.txt
./venv/bin/pytest
./venv/bin/ruff check . && ./venv/bin/ruff format --check .
```

Tests use only `tests/fixtures/` and `demo/`. None of them starts processes, opens SSH connections or needs real data, and the demo tests fail if anything calls `subprocess`, opens a socket or reads processes with `psutil`.

```
app.py              # Streamlit pages and process control
textos/             # visible texts in Spanish, Catalan and English (read by idioma.py)
graficos.py         # Altair charts and stat tiles
actividad.py        # commits per day across the registry's repos (git log)
demo.py             # sample data used instead of querying the system in demo mode
demo/               # sample registry, links, VPS and state for the demo
config/             # paths, demo mode, language, and the registry / VPS loaders
vps.py              # SSH query to the VPS, sections and meters
ram.py              # real RAM (RSS) and GPU memory of each running project
negocios.py         # heruka-flow businesses and their ports (dev_up.sh --listar)
github.py           # each project's repo and board, and board counts with gh
scripts/            # estado_vps.sh, the read-only script sent to the VPS; anadir_enlace.py, to add a link
start.cmd           # starts the launcher on Windows, with venv-windows/
tests/              # pytest and AppTest, with fictitious fixtures
deploy/             # systemd user service
doc/                # design docs (in Spanish): vision, ADRs, mockups
```

Code identifiers and the design docs in [`doc/`](doc) are in Spanish. How it works today is in [`doc/A1-Vision/11-arquitectura-actual.md`](doc/A1-Vision/11-arquitectura-actual.md), and the decisions behind it in [`doc/A2-ADR/`](doc/A2-ADR/README.md); the read-only demo is [ADR-0027](doc/A2-ADR/0027-demo-publica-e-interfaz-en-tres-idiomas.md).

## License

[MIT](LICENSE), see [ADR-0011](doc/A2-ADR/0011-licencia-mit.md). "Lanzadera" is the author's name for this launcher; customization, installation, training and support are offered by the author.

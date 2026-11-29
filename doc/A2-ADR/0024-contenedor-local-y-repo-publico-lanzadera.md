# 0024 — Contenedor solo local con los datos; el código y la documentación, en el repo público `lanzadera` como submódulo

## Contexto

La forma del repo la decidieron dos ADR, y la segunda cambió parte de la primera: [0001](0001-contenedor-local-con-los-datos.md) separó un contenedor local con los datos de un submódulo con el código, y [0012](0012-lanzadera-sustituye-a-home.md) cambió ese submódulo del repo privado `home` al público `lanzadera`. Para saber qué rige había que leer las dos. Esta ADR las junta sin cambiar nada de lo decidido.

Los datos de la Lanzadera no son sensibles, pero sí personales (qué enlaces se usan, qué proyectos hay y dónde), y cambian por uso, no por desarrollo. El código y la documentación se comparten: hay una demo pública ([0010](0010-demo-publica-de-solo-lectura.md)) y licencia MIT ([0011](0011-licencia-mit.md)).

## Decisión

```
home/                      ← CONTENEDOR: git solo local, sin remoto, hook pre-push que bloquea
├── README.md, CLAUDE.md, .claude/
├── datos/                 # proyectos.toml, enlaces.csv, vps.toml y prioridades.toml, versionados solo aquí
├── datos-<sistema>/       # registro propio de otra instalación que comparte el contenedor (HOME_LAUNCHER_DATOS)
├── doc-local/             # mapa de puertos y fichas B1 de los proyectos hermanos
└── lanzadera/             ← SUBMÓDULO: github.com/davidbp845/lanzadera, público (código, doc/, README)
    └── venv/              # fuera de git
```

- **El submódulo `davidbp845/lanzadera` contiene todo lo publicable.** Clonado solo, es un proyecto completo sin datos: los tests usan `tests/fixtures/` y la demo, `demo/`. Su `.gitignore` ignora `/datos/`, `/enlaces.csv` y `/proyectos.toml` por si acaso.
- **El contenedor versiona `datos/`, `doc-local/` y el puntero al submódulo.** No tiene remoto, y `.git/hooks/pre-push` rechaza cualquier push.
- **`config/paths.py:datos()` resuelve la carpeta de datos**: `HOME_LAUNCHER_DATOS` si existe; si no, `../datos` respecto a la raíz del submódulo.
- **`davidbp845/home` queda archivado** en GitHub, privado y de solo lectura, como histórico: sus commits, sus issues y la documentación privada anterior a `lanzadera`.

## Alternativas descartadas

- **Un solo repo con `doc/` y `datos/`**: más simple, pero mezcla commits de uso con commits de desarrollo y obligaría a sanear los datos para publicar el código.
- **Datos como submódulo**: un submódulo necesita remoto, y los datos no deben tener ninguno.
- **`home` como repo principal y `lanzadera` como espejo**: cada cambio se copiaría y sanearía a mano, y las dos copias se desincronizan sin avisar.
- **Hacer público `home`**: su historial tiene rutas, nombres de negocios y datos de los proyectos hermanos.
- **Mover la documentación privada de `home` al contenedor**: seguiría editable, pero solo en este disco; archivada en `home` tiene copia en GitHub.

## Consecuencias

- El código y la documentación se commitean y se suben desde `lanzadera/`, y cada push a `main` vuelve a desplegar la demo. El contenedor registra datos y el commit del submódulo en uso.
- Los issues y commits de `lanzadera` son públicos: nada de `datos/`, `datos-<sistema>/` ni `doc-local/` se escribe en ellos.
- La copia de seguridad incluye el contenedor y excluye el submódulo, que está en GitHub.
- El historial anterior a `lanzadera` solo está en `home` archivado.

## Estado

Aceptada (2026-11-29) — issue #25. Sustituye a [0001](0001-contenedor-local-con-los-datos.md) y [0012](0012-lanzadera-sustituye-a-home.md).

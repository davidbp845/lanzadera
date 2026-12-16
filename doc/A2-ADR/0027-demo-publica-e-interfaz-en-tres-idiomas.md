# 0027 — Demo pública de solo lectura e interfaz en español, català e inglés

## Contexto

La [ADR-0010](0010-demo-publica-de-solo-lectura.md) publica una demo de solo lectura para la comunidad Streamlit y deja la interfaz en dos idiomas. La guía de apps Streamlit del Método pide que toda app esté en español, català e inglés, así que la parte de idiomas cambia; lo demás sigue vigente y se repite aquí.

El panel arranca y para procesos, escucha solo en `127.0.0.1` y no tiene autenticación ([9 — Riesgos](../A1-Vision/9-riesgos.md)). Todo lo que muestra sale de la máquina: `datos/`, puertos y procesos locales, `gh` y SSH al VPS.

## Decisión

- **Dos despliegues del mismo código**: el de uso, un servicio en `127.0.0.1:8501` sin autenticación; y la demo en Streamlit Community Cloud, la única accesible desde fuera.
- **Modo demo por variable de entorno** (`HOME_LAUNCHER_DEMO=1`), leído en `config/paths.py`. No añade claves a `datos/proyectos.toml`.
- **Solo lectura de verdad**: en modo demo no se ejecuta nada del sistema. Los interruptores salen deshabilitados, y puertos, RAM, GitHub, actividad de git, ADR y VPS salen de datos de ejemplo. El corte va en cada función que consulta el sistema, no solo en los botones. Lo que se cambia en la demo (prioridades, ayuda en pantalla) dura la sesión y no se escribe.
- **Datos de ejemplo versionados** en `demo/`, ficticios, en inglés y con el formato de `datos/`. Nada de `datos/` entra en la demo.
- **Interfaz en tres idiomas**, español, català e inglés: un catálogo TOML por idioma en `textos/`, leído por `idioma.py`. El idioma inicial es el de `HOME_LAUNCHER_IDIOMA`; sin ella, inglés en la demo y español fuera. El selector queda a la vista en el lateral, porque la demo la abre gente que habla otros idiomas. Sin gettext ni babel: es una sola app.
- **Código, comentarios y `doc/` en español**; el `README.md`, en inglés.

## Alternativas descartadas

- **Solo GIF y capturas en el README**: en la galería y en el foro se valora poder abrir la app.
- **Exponer el launcher real con autenticación**: daría acceso desde fuera a arrancar y parar procesos y a datos personales.
- **Una app de demo aparte**: duplicaría el código y se desfasaría con cada cambio del panel.
- **Modo demo solo deshabilitando los botones**: las consultas de puertos, procesos, `gh` y SSH correrían en el servidor de Community Cloud.
- **Pasar toda la interfaz a inglés**: el uso diario es en español.
- **Demo en español**: la comunidad Streamlit lee en inglés.
- **Seguir con dos idiomas**: el panel quedaría distinto del resto de las apps.
- **Un diccionario por idioma en un módulo de Python**: con tres idiomas, los catálogos separados se comparan y se traducen mejor, y es el formato de la guía.

## Consecuencias

- Cada función que consulta el sistema necesita su variante de ejemplo, y cada página o consulta nueva contempla el modo demo. Los tests comprueban con `AppTest` las páginas en modo demo y que en ese modo no se llama a `subprocess` ni a `socket`.
- Cada texto nuevo del panel se añade en los tres catálogos; un test comprueba que tienen las mismas claves.
- `.streamlit/config.toml` mantiene `address = "127.0.0.1"` para el uso local.

## Estado

Aceptada (2026-12-16). Implementación: [#27](https://github.com/davidbp845/lanzadera/issues/27) y, la demo, [davidbp845/home#11](https://github.com/davidbp845/home/issues/11).

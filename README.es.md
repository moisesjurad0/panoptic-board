<div align="center">

<img src="docs/logo.svg" width="96" alt="Logo de panoptic-board: un faro dentro de un anillo de celdas">

# panoptic-board

**Una sola página para quien dirige muchos agentes de IA.**
Qué te espera *a ti*, qué espera a otro y qué se está ejecutando mientras no miras.

[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Cero dependencias](https://img.shields.io/badge/dependencias-0-brightgreen.svg)](pyproject.toml)
[![Tests](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml/badge.svg)](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml)

[English](README.md) | Español

<img src="docs/screenshot-board.png" alt="Vista del tablero con los datos de ejemplo: cuatro contadores, un aviso «no cuadra» y un kanban de tarjetas" width="100%">

</div>

---

## Por qué

Cuando diriges varios agentes en paralelo, el chat se vuelve el lugar donde se pierde el trabajo. Una
pregunta se va hacia arriba. Un «sí» ambiguo se interpreta como una orden más amplia de lo que era. Un
agente termina y nadie anota el resultado. Al día siguiente el estado real vive solo en tu cabeza.

**panoptic-board separa las dos cosas.** El chat sirve para conversar. Lo que necesita una respuesta,
una acción o un seguimiento vive en una fila, con dueño, contexto, una recomendación y un estado, en un
archivo JSON que se puede leer, versionar y auditar. La página se genera desde ese archivo, así que
nunca se aparta de él.

> El nombre: un panóptico es un edificio redondo con una torre al centro desde la que se ven todas las
> celdas. Aquí la torre es un faro y las celdas son tus filas. Mira el trabajo, no a las personas.

## El ciclo

```mermaid
flowchart LR
    A[Un agente encuentra algo<br/>que necesita a una persona] --> B[Fila con<br/>recomendación]
    B --> C{Respondes}
    C -- «go» --> D[En ejecución<br/>sale de tu lista,<br/>sigue visible]
    C -- una pregunta --> B
    D --> E[Cerrada<br/>solo con evidencia:<br/>commit, PR, corrida, enlace]
```

Tres reglas lo hacen funcionar:

1. **Una pregunta no es una orden.** Una fila pregunta una sola cosa; la respuesta cubre solo lo que la
   fila nombra.
2. **«go» no es «hecho».** Una decisión aprobada sale de *tu* lista, pero sigue en el tablero, con su
   edad, hasta que alguien la cierre.
3. **Nada se cierra sin evidencia.** Cerrar una decisión exige un commit, un pull request, una corrida o
   un enlace. Si no, la herramienta se niega.

## Inicio rápido (1 minuto)

```bash
pipx install git+https://github.com/moisesjurad0/panoptic-board   # o: pip install .
panoptic-board init --sample      # un equipo ficticio, para ver todos los estados
panoptic-board build              # escribe board.html junto a board.json
open board.html                   # macOS; en Linux, xdg-open
```

Para empezar el tuyo: `panoptic-board init --title "Mi equipo"`.

## Comandos

| Comando | Qué hace |
|---|---|
| `add --kind decision --id API-INDEX --group API --question "…" --recommendation "…"` | Una pregunta para ti, con la recomendación del agente |
| `add --kind action --id STORE-KEY --group MOBILE --question "…"` | Algo que solo tú puedes hacer |
| `go API-INDEX` | Dijiste «go»: la decisión está en ejecución, no cerrada |
| `note API-INDEX --text "…" [--evidence run:1187]` | Agrega un avance a una fila |
| `close API-INDEX --text "…" --evidence pr:42` | Cierra con evidencia (`commit:`, `pr:`, `run:`, `issue:` o un enlace) |
| `card set API --status wip [--title "…"] [--note "…"]` | Las tarjetas agrupan filas por tema: `todo`, `wip`, `waiting`, `blocked`, `deferred`, `done`, `dropped` |
| `inbox read ID` · `docs read ID` | Marca un mensaje o un documento como leído |
| `line` | Imprime la línea del tablero: `1 decisions open, 2 running, 2 actions for you, 2 unread` |
| `build [--out site/index.html]` | Genera la página |

Opciones globales: `--board RUTA` (por defecto `./board.json`) y `--git`, que hace commit del archivo
del tablero **y solo de él** después de cada escritura. Git viene apagado por defecto.

### Un solo camino de escritura

Cada escritura toma un candado, aplica un cambio, sube la versión, **comprueba que ninguna otra fila se
movió** y reemplaza el archivo de forma atómica. Si una regla falla, el archivo queda intacto byte por
byte y el comando sale con código `2` y un mensaje que explica por qué. Haz que tus agentes usen el CLI
en lugar de editar el JSON, y el tablero seguirá siendo confiable.

Agrega `board.json.lock` a tu `.gitignore`.

## La página

- **Un solo archivo HTML autocontenido.** Sin servidor, sin red, sin compilación. Ábrelo, envíalo por
  correo o súbelo a cualquier hosting estático.
- **Sigue el tema del sistema**, claro u oscuro. No tiene botón a propósito.
- **Funciona en el ancho de un celular.**
- Interfaz en **inglés y español**; las filas se quedan en el idioma en que se escribieron.
- **«No cuadra»:** una tarjeta en curso sin filas, una tarjeta con todas sus filas cerradas o una
  decisión en ejecución por más de un día aparecen marcadas arriba.
- El título va en colores. Haz clic en él para cambiar el estilo (arco, tiras, liso).

<p align="center">
  <img src="docs/screenshot-pending-dark.png" alt="La vista de pendientes en modo oscuro" width="70%">
  <img src="docs/screenshot-phone.png" alt="La vista de pendientes en el ancho de un celular" width="26%">
</p>

## Cómo usarlo con agentes

Indícales a tus agentes, en sus instrucciones:

```text
Cuando necesites una decisión humana, no preguntes en el chat. Ejecuta:
  panoptic-board add --kind decision --id <ID> --group <TARJETA> --question "<una pregunta>" --recommendation "<qué harías y por qué>"
Cuando la persona responda «<ID>, go», ejecuta `panoptic-board go <ID>`, haz el trabajo
y ciérralo con `panoptic-board close <ID> --text "<qué pasó>" --evidence <commit:…|pr:…|run:…>`.
Termina cada turno con la salida de `panoptic-board line`.
```

La línea del tablero se mide del archivo, nunca se recuerda. Ese único hábito es el que mantiene
honesto al tablero.

## Formato de datos

`board.json` es JSON plano con cinco listas: `decisions`, `actions`, `inbox`, `docs` y `cards`, además
de `title`, `version` y `stamp`. Mira el ejemplo incluido:
[`src/panoptic_board/sample-board.json`](src/panoptic_board/sample-board.json).

## Alcance de la v0.1

Incluye: la plantilla de la página, el generador, el CLI y un ejemplo ficticio. Todavía no: hooks para
entornos de agentes concretos, una vista de historial de chats ni vistas de salud de los agentes. Ver
el [registro de cambios](CHANGELOG.md).

## Contribuir

Los issues y pull requests son bienvenidos. Lee primero [CONTRIBUTING.md](CONTRIBUTING.md).

## Autor

Hecho por **Moisés Jurado** ([@moisesjurad0](https://github.com/moisesjurad0)), que lo necesitaba para
seguir a muchos agentes a la vez. Del mismo autor: [design&ship](https://github.com/moisesjurad0/design-and-ship).

## Licencia

[MIT](LICENSE). Conserva el aviso de copyright; todo lo demás es tuyo para usarlo.

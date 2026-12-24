<div align="center">

<img src="docs/logo.svg" width="96" alt="Logo de panoptic-board: un faro dentro de un anillo de celdas">

# panoptic-board

**Una sola página para quien dirige muchos agentes de IA.**
Qué te espera *a ti*, qué espera a otro y qué se está ejecutando mientras no miras.

[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Tests](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml/badge.svg)](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml)

[English](README.md) | Español

<a href="docs/screenshot-board.png"><img src="docs/screenshot-board.png" alt="El kanban con los datos de ejemplo: cuatro contadores, un aviso «no cuadra» y cuatro columnas de tarjetas, con bloqueos tipados y filtros por icono" width="100%"></a>

<sub>Todas las capturas son del ejemplo incluido: una app del clima inventada. Haz clic en una para verla a tamaño completo.</sub>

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

Requiere Python 3.11 o superior.

```bash
pip install git+https://github.com/moisesjurad0/panoptic-board   # o: pipx install git+https://github.com/moisesjurad0/panoptic-board
panoptic-board init --sample      # un equipo ficticio, para ver todos los estados
panoptic-board build              # escribe board.html junto a board.json
panoptic-board line               # 2 decisions open, 5 running, 3 actions for you, 4 unread
```

Abre `board.html` en un navegador (doble clic, o `open board.html` en macOS y `xdg-open board.html` en Linux). Para empezar el tuyo: `panoptic-board init --title "Mi equipo"`.

## ¿Por qué no simplemente...?

| En lugar de | Sirve para | Qué agrega panoptic-board |
|---|---|---|
| El propio chat | Conversar | Una pregunta deja de perderse hacia arriba: queda como una fila con dueño, recomendación y edad |
| Un `TODO.md` o una nota | Una persona con pocos ítems | Una escritura comprobada (cambia una fila, sube la versión) y una regla: una decisión no se cierra sin evidencia |
| Un gestor de issues o un tablero de proyecto | El trabajo que un equipo planifica y revisa | Una sola pregunta para *ti*, con la recomendación del agente, que respondes en el lugar y se devuelve al agente. Si tus agentes ya trabajan con issues y pull requests, esto no los reemplaza |

## Preguntas frecuentes

**¿Ejecuta mis agentes o aprueba algo por ellos?**
No. La página y el servidor local solo registran lo que respondiste. La única escritura del servidor es una línea en la bandeja de respuestas; un agente la lee y decide qué significa.

**¿Obliga a mis agentes a seguir las reglas?**
Por sí solo, no. Las reglas (una decisión se cierra solo con evidencia, una escritura cambia una fila) las aplica el CLI. Un agente que edita `board.json` a mano se salta la comprobación «nada más se movió», aunque al cargar el archivo se rechaza un tablero inválido. Haz que tus agentes usen el CLI ([Cómo usarlo con agentes](#cómo-usarlo-con-agentes)).

**¿De verdad es cero dependencias?**
El tablero en sí sí: `init`, `add`, `go`, `close`, `build`, `line` y el `serve` simple funcionaron solo con la biblioteca estándar en una prueba en limpio. Pero `pip install` también instala `fastapi`, `uvicorn`, `sqlalchemy` y `mcp`, que necesitan el servidor en vivo, el modelo de lectura SQLite y las herramientas MCP ([ADR 0006](docs/adr/0006-standard-library-core-dependencies-for-live-features.md), en inglés).

**¿Envía mis datos a algún lado?**
La página generada no carga nada de la red y guarda sus contadores de uso en tu navegador. El servidor escucha en `127.0.0.1`; `--remote` agrega un único listener en tu dirección de Tailscale.

**¿Es multiusuario?**
No. No hay cuentas: el acceso es una ruta secreta en un listener local. Está hecho para una persona que dirige muchos agentes.

**¿Cuándo no usarlo?**
Si corres un solo agente y unas pocas tareas, basta un archivo común. Tampoco ofrece nada para agentes que no controlas, ni hooks para un entorno de agentes concreto.

## Documentación

- [docs/design.md](docs/design.md): objetivos, requisitos, arquitectura, modelo de datos, modos de falla, pruebas (en inglés)
- [docs/adr/](docs/adr/): por qué está construido así (0001 a 0008, en inglés)
- [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md) · [CHANGELOG](CHANGELOG.md)

## Un recorrido por la página

Nueve vistas, un archivo. Todas salen del mismo `board.json`.

### Kanban: qué espera de verdad cada tarjeta

<a href="docs/screenshot-board-dark.png"><img src="docs/screenshot-board-dark.png" alt="El kanban en modo oscuro: las tarjetas en curso separadas en «a la espera tuya» y «en marcha», y las detenidas teñidas según lo que las detiene" width="100%"></a>

- **Cuatro columnas:** To-do, WIP, Stopped, Done. Una tarjeta se pliega a dos líneas; con la flecha (o
  con el título de la columna) se despliega y muestra sus filas.
- **WIP se parte en dos:** 🙋 *a la espera tuya* (tiene una decisión o una acción abierta) y ▶️ *en
  marcha*. Una tarjeta que te espera **a ti** nunca se esconde en «Stopped».
- **Una tarjeta detenida dice qué la detiene:** 👤 un tercero, 🧰 una herramienta o cuota, 🛠️
  desarrollo pendiente, 🔗 otra tarjeta, ❓ nadie lo dijo, 🔴 postergada. Cada tipo tiene su color y su
  filtro por icono sobre la columna.
- **Arrastra una tarjeta** a otra columna, o muévela desde su panel. El movimiento se vuelve una línea
  (`ORBIT-API, status blocked`) en la barra de respuestas; nada se escribe hasta que un agente lo
  ejecuta.
- ★ es el puntaje de la tarjeta: lo que te espera a ti pesa más. Ordena por él o por el último cambio.

### Pendientes: se responde en la fila y se envía desde la fila

<a href="docs/screenshot-pending.png"><img src="docs/screenshot-pending.png" alt="La vista de pendientes: dos decisiones con su recomendación y tres acciones, cada una con sus botones de respuesta, y la lista de filas en curso" width="100%"></a>

- Cada fila trae su respuesta: **Tu reco / Otra / Omitir** en una decisión, **Hecho / Comentario /
  Omitir** en una acción, más un texto libre. Una pregunta escrita ahí es una pregunta, no un «go».
- **En curso** muestra solo lo que de verdad se mueve: un agente vivo en la fila o actividad en las
  últimas dos horas. El resto se pliega bajo lo que es: *esperando a terceros*, *sin empezar*,
  *quietas*.
- La **barra de respuestas** junta cada respuesta como líneas `ID, respuesta`: se copian al chat o se
  envían (abajo).

### Enviar sin salir de la página

```bash
panoptic-board serve          # imprime http://127.0.0.1:<puerto>/<secreto>/
```

Abierta con `serve`, cada fila tiene su botón **Enviar** y la barra tiene **Enviar todo**. Una fila
enviada muestra *Enviando… → Enviada → Recibida* y luego se desliza a «En curso». La página además se
redibuja sola cuando cambia el archivo del tablero, en el sitio: sin recarga, sin parpadeo y nunca
mientras escribes.

El servidor es aburrido a propósito. Escucha solo en `127.0.0.1`, bajo una ruta secreta guardada en un
archivo que solo lee su dueño. **No ejecuta nada y no aprueba nada:** su única escritura es una línea en
`board.answers.jsonl`, la bandeja. Tu agente (o un hook) lee la bandeja y decide qué significa cada
línea:

```bash
panoptic-board tray list                         # msg_id <TAB> ID, respuesta
panoptic-board tray deliver --all --by builder   # las marca leídas: la página muestra «Recibida»
```

Sin `serve` la página es el mismo archivo estático y los botones copian la línea.

### Buzón, salida y marcadores

<a href="docs/screenshot-inbox.png"><img src="docs/screenshot-inbox.png" alt="El buzón: mensajes sin leer con el marcador «Importante» y el botón «Ir al mensaje», y la salida con un correo en borrador para copiar" width="100%"></a>

- **Entrada:** lo que los agentes te dejan dicho. ⭐ marca los que importan; «Ir al mensaje» abre el
  chat justo en ese mensaje.
- **Salida:** mensajes que solo tú puedes mandar (un correo a un proveedor, un aviso a un canal). El
  agente lo redacta, tú lo copias y dices *Lo envié*, *Lo cambié* o *Descartar*.

### Agentes: solo los que están vivos

<a href="docs/screenshot-agents.png"><img src="docs/screenshot-agents.png" alt="La vista de agentes: tres contadores (trabajando, esperando, ocioso) y los agentes agrupados por la fila en la que trabajan, cada uno con un anillo que muestra su paso" width="100%"></a>

Trabajando, esperando algo que lanzaron u ociosos con su contexto. Los cerrados y los que fallaron se
pliegan. Cada agente dice **en qué paso va de los que le dieron** (`2/5`), nunca un porcentaje, y
aparece bajo la fila en la que trabaja. Una línea de tiempo muestra el día.

### Avance, fichas, chats, biblioteca, salud

<p align="center">
  <a href="docs/screenshot-progress.png"><img src="docs/screenshot-progress.png" alt="Avance por frente: etapas numeradas y quién tiene cada una" width="49%"></a>
  <a href="docs/screenshot-briefs.png"><img src="docs/screenshot-briefs.png" alt="Fichas abiertas: urgencia, problema, recomendación y opciones" width="49%"></a>
  <a href="docs/screenshot-chats.png"><img src="docs/screenshot-chats.png" alt="Chats por día, con marcadores" width="49%"></a>
  <a href="docs/screenshot-health.png"><img src="docs/screenshot-health.png" alt="Salud: hallazgos por severidad, cada uno con el comando que lo muestra" width="49%"></a>
</p>

- **Avance:** un frente es un trabajo contado en etapas numeradas; cada etapa está hecha, por hacer,
  🙋 es tuya o 👤 es de un tercero.
- **Fichas:** la forma larga de una decisión. Una ficha sin problema o sin recomendación se rechaza.
- **Chats:** lo que se dijo, por día, con marcadores: el «go» de ayer queda a un clic.
- **Biblioteca:** lo que los agentes escribieron para que leas, agrupado por tarjeta.
- **Salud:** lo que ya encontraron tus chequeos (lo nuevo primero, lo conocido plegado), el comando
  que muestra cada hallazgo y un inventario de los hooks y tareas programadas alrededor del tablero.
  La página no corre ningún chequeo.

### Uso: qué partes del tablero usas de verdad

<a href="docs/screenshot-usage.png"><img src="docs/screenshot-usage.png" alt="El panel de uso: tiempo por pestaña, un mapa de calor de día por hora, los controles más usados y un mapa de clics sobre la página" width="100%"></a>

El botón **Uso** cuenta clics por control, tiempo por pestaña, un mapa de calor de día × hora y en qué
parte de la página haces clic. Guarda **nombres de controles, segundos y posiciones, nunca un texto**,
y vive en el `localStorage` de tu navegador: nada se envía a ningún lado. Agrega `?demo` a la dirección
para verlo con números sintéticos.

### Y los detalles

- **Un solo archivo HTML autocontenido.** Sin red, sin compilación. Ábrelo, envíalo por correo o súbelo
  a cualquier hosting estático. `serve` es opcional.
- **Sigue el tema del sistema**, claro u oscuro. No tiene botón a propósito.
- **Funciona en el ancho de un celular**; en pantallas anchas, las pestañas que no entran pasan a
  «Más».
- Interfaz en **inglés y español**; las filas se quedan en el idioma en que se escribieron.
- **Buscar** filtra tarjetas, filas, mensajes y documentos en todas las vistas.
- **Sin parpadeo al cargar:** la barra de pestañas y el estilo del título quedan resueltos antes del
  primer pintado.
- **«No cuadra»:** una tarjeta en curso sin filas, una tarjeta con todas sus filas cerradas o una
  decisión en ejecución por más de un día aparecen marcadas arriba.
- El título va en colores. Haz clic en él para cambiar el estilo (arco, tiras, liso).

<p align="center">
  <a href="docs/screenshot-pending-dark.png"><img src="docs/screenshot-pending-dark.png" alt="La vista de pendientes en modo oscuro" width="70%"></a>
  <a href="docs/screenshot-phone.png"><img src="docs/screenshot-phone.png" alt="El kanban en el ancho de un celular" width="26%"></a>
</p>

## Comandos

| Comando | Qué hace |
|---|---|
| `add --kind decision --id API-INDEX --group API --question "…" --recommendation "…"` | Una pregunta para ti, con la recomendación del agente |
| `add --kind action --id STORE-KEY --group MOBILE --question "…"` | Algo que solo tú puedes hacer |
| `go API-INDEX` | Dijiste «go»: la decisión está en ejecución, no cerrada |
| `note API-INDEX --text "…" [--evidence run:1187]` | Agrega un avance a una fila |
| `close API-INDEX --text "…" --evidence pr:42` | Cierra con evidencia (`commit:`, `pr:`, `run:`, `issue:` o un enlace) |
| `card set API --status wip [--title "…"] [--note "…"] [--icon 🛰️] [--priority high]` | Las tarjetas agrupan filas por tema: `todo`, `wip`, `waiting`, `blocked`, `deferred`, `done`, `dropped` |
| `card set API --status blocked --blocked-by person --blocker "el proveedor"` | Dice qué detiene a una tarjeta: `person`, `tool`, `dev` o `card` |
| `inbox read ID` · `inbox star ID` · `docs read ID` | Marca como leído, o pone un marcador a un mensaje |
| `outbox add ID --to "…" --text "…"` · `outbox set ID --status sent` | Un mensaje que solo tú puedes mandar: `draft`, `scheduled`, `sent`, `dropped` |
| `progress add ID --title "…"` · `progress stage ID --text "…" --status todo` · `progress stage ID --n 2 --status done` | Frentes y sus etapas: `todo`, `done`, `yours`, `third` |
| `brief add ID --title "…" --urgency high --problem "…" --recommendation "…" [--option "…"]` · `brief close ID --text "…"` | La forma larga de una decisión |
| `agent set ID --title "…" --state working --row API-INDEX --steps-done 2 --steps-total 5 --last-step "…"` · `agent drop ID` | Lo que un agente dice de sí mismo |
| `health set ID --severity high --title "…" [--command "…"] [--known]` · `health clear ID` | Un hallazgo de uno de tus chequeos |
| `chat add --who you --text "…"` · `chat star C-3` | Guarda lo que se dijo |
| `tray list` · `tray deliver --all` | Las respuestas que envió la página |
| `line` | Imprime la línea del tablero: `2 decisions open, 5 running, 3 actions for you, 4 unread` (el ejemplo incluido) |
| `build [--out site/index.html]` | Genera la página |
| `serve [--port N]` | Sirve la página en 127.0.0.1 para que funcionen sus botones «Enviar» |

Opciones globales: `--board RUTA` (por defecto `./board.json`) y `--git`, que hace commit del archivo
del tablero **y solo de él** después de cada escritura. Git viene apagado por defecto.

### Un solo camino de escritura

Cada escritura toma un candado, aplica un cambio, sube la versión, **comprueba que nada más se movió**
y reemplaza el archivo de forma atómica. Si una regla falla, el archivo queda intacto byte por byte y
el comando sale con código `2` y un mensaje que explica por qué. Haz que tus agentes usen el CLI en
lugar de editar el JSON, y el tablero seguirá siendo confiable.

Agrega `board.json.lock`, `board.answers.jsonl` y `board.server.json` a tu `.gitignore`.

### Modelo de lectura y servidor en vivo

`index` proyecta una carpeta de archivos `feed-N.md` (conversaciones) a un archivo SQLite que vive **fuera** de tu repositorio y siempre se puede reconstruir con `index --rebuild`. `mcp` sirve ocho herramientas de solo lectura sobre él (`search_messages`, `get_message`, `get_thread`, `get_day`, `list_pending`, `get_row`, `list_cards`, `chat_status`). `serve --profile NOMBRE` sirve la página y una API bajo una ruta secreta, con un listener opcional en Tailscale (`--remote`). El detalle de cada opción está en la [versión en inglés](README.md#the-read-model-and-the-mcp-tools) y las decisiones de seguridad en [ADR 0008](docs/adr/0008-guarded-local-server.md).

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

`board.json` es JSON plano: `title`, `version`, `stamp` y una lista por sección. El ciclo vive en
`decisions`, `actions` y `cards`; a su alrededor, `inbox`, `outbox`, `docs`, `progress`, `briefs`,
`agents`, `health`, `inventory` y `chats`. Todas las listas son opcionales: un tablero de la v0.1 se
abre tal cual. Mira el ejemplo incluido:
[`src/panoptic_board/sample-board.json`](src/panoptic_board/sample-board.json).

## Alcance

Incluye: la página con sus nueve vistas, el generador, el CLI, el servidor local de envío y un ejemplo
ficticio. No incluye: hooks para un entorno de agentes concreto. El tablero solo guarda lo que tus
agentes y chequeos escriben con el CLI; cómo lo llaman (un hook, una tarea programada, una línea en sus
instrucciones) lo conectas tú. Ver el [registro de cambios](CHANGELOG.md).

## Contribuir

Los issues y pull requests son bienvenidos. Lee primero [CONTRIBUTING.md](CONTRIBUTING.md).

## Autor

Hecho por **Moisés Jurado** ([@moisesjurad0](https://github.com/moisesjurad0)), que lo necesitaba para
seguir a muchos agentes a la vez. Del mismo autor: [design&ship](https://github.com/moisesjurad0/design-and-ship).

## Licencia

[MIT](LICENSE). Conserva el aviso de copyright; todo lo demás es tuyo para usarlo.

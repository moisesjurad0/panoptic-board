# Referencia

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

`index` proyecta una carpeta de archivos `feed-N.md` (conversaciones) a un archivo SQLite que vive **fuera** de tu repositorio y siempre se puede reconstruir con `index --rebuild`. `mcp` sirve ocho herramientas de solo lectura sobre él (`search_messages`, `get_message`, `get_thread`, `get_day`, `list_pending`, `get_row`, `list_cards`, `chat_status`). `serve --profile NOMBRE` sirve la página y una API bajo una ruta secreta, con un listener opcional en Tailscale (`--remote`). El detalle de cada opción está en la [versión en inglés](reference.md#the-read-model-and-the-mcp-tools) y las decisiones de seguridad en [ADR 0008](adr/0008-guarded-local-server.md).

## Formato de datos

`board.json` es JSON plano: `title`, `version`, `stamp` y una lista por sección. El ciclo vive en
`decisions`, `actions` y `cards`; a su alrededor, `inbox`, `outbox`, `docs`, `progress`, `briefs`,
`agents`, `health`, `inventory` y `chats`. Todas las listas son opcionales: un tablero de la v0.1 se
abre tal cual. Mira el ejemplo incluido:
[`src/panoptic_board/sample-board.json`](../src/panoptic_board/sample-board.json).

## Alcance

Incluye: la página con sus nueve vistas, el generador, el CLI, el servidor local de envío y un ejemplo
ficticio. No incluye: hooks para un entorno de agentes concreto. El tablero solo guarda lo que tus
agentes y chequeos escriben con el CLI; cómo lo llaman (un hook, una tarea programada, una línea en sus
instrucciones) lo conectas tú. Ver el [registro de cambios](../CHANGELOG.md).

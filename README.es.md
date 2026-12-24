<div align="center">

<img src="docs/logo.svg" width="96" alt="Logo de panoptic-board: un faro dentro de un anillo de celdas">

# panoptic-board

**Una sola página para quien dirige muchos agentes de IA.**
Qué te espera *a ti*, qué espera a otro y qué se está ejecutando mientras no miras.

[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Tests](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml/badge.svg)](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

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

- [docs/design/overview.md](docs/design/overview.md): objetivos, requisitos, arquitectura, modelo de datos, modos de falla, pruebas (en inglés)
- [docs/adr/](docs/adr/): por qué está construido así (0001 a 0008, en inglés)
- [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md) · [CHANGELOG](CHANGELOG.md)
- [docs/tour.es.md](docs/tour.es.md): un recorrido por las nueve vistas, con capturas
- [docs/reference.es.md](docs/reference.es.md): comandos, un solo camino de escritura, modelo de lectura y servidor en vivo, formato de datos, alcance

## Contribuir

Los issues y pull requests son bienvenidos. Lee primero [CONTRIBUTING.md](CONTRIBUTING.md).

## Sobre el autor

**Moises Jurado** ([@moisesjurad0](https://github.com/moisesjurad0)) lo hizo para seguir a muchos agentes a la vez.

[![LinkedIn](https://img.shields.io/badge/LinkedIn-moisesjurad0-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/moisesjurad0/)
[![Credly](https://img.shields.io/badge/Credly-certifications-FF6B00?logo=credly&logoColor=white)](https://www.credly.com/users/moisesjurad0)
[![GitHub](https://img.shields.io/badge/GitHub-moisesjurad0-181717?logo=github&logoColor=white)](https://github.com/moisesjurad0)

**Del mismo autor:** [design-and-ship](https://github.com/moisesjurad0/design-and-ship) · [cv](https://github.com/moisesjurad0/cv) · [portfolio](https://github.com/moisesjurad0/moisesjurad0.github.io)

## Licencia

[MIT](LICENSE) © Moises Jurado. Conserva el aviso de copyright; todo lo demás es tuyo para usarlo.

# Un recorrido por la página

Nueve vistas, un archivo. Todas salen del mismo `board.json`.

## Kanban: qué espera de verdad cada tarjeta

<a href="screenshot-board-dark.png"><img src="screenshot-board-dark.png" alt="El kanban en modo oscuro: las tarjetas en curso separadas en «a la espera tuya» y «en marcha», y las detenidas teñidas según lo que las detiene" width="100%"></a>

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

## Pendientes: se responde en la fila y se envía desde la fila

<a href="screenshot-pending.png"><img src="screenshot-pending.png" alt="La vista de pendientes: dos decisiones con su recomendación y tres acciones, cada una con sus botones de respuesta, y la lista de filas en curso" width="100%"></a>

- Cada fila trae su respuesta: **Tu reco / Otra / Omitir** en una decisión, **Hecho / Comentario /
  Omitir** en una acción, más un texto libre. Una pregunta escrita ahí es una pregunta, no un «go».
- **En curso** muestra solo lo que de verdad se mueve: un agente vivo en la fila o actividad en las
  últimas dos horas. El resto se pliega bajo lo que es: *esperando a terceros*, *sin empezar*,
  *quietas*.
- La **barra de respuestas** junta cada respuesta como líneas `ID, respuesta`: se copian al chat o se
  envían (abajo).

## Enviar sin salir de la página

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

## Buzón, salida y marcadores

<a href="screenshot-inbox.png"><img src="screenshot-inbox.png" alt="El buzón: mensajes sin leer con el marcador «Importante» y el botón «Ir al mensaje», y la salida con un correo en borrador para copiar" width="100%"></a>

- **Entrada:** lo que los agentes te dejan dicho. ⭐ marca los que importan; «Ir al mensaje» abre el
  chat justo en ese mensaje.
- **Salida:** mensajes que solo tú puedes mandar (un correo a un proveedor, un aviso a un canal). El
  agente lo redacta, tú lo copias y dices *Lo envié*, *Lo cambié* o *Descartar*.

## Agentes: solo los que están vivos

<a href="screenshot-agents.png"><img src="screenshot-agents.png" alt="La vista de agentes: tres contadores (trabajando, esperando, ocioso) y los agentes agrupados por la fila en la que trabajan, cada uno con un anillo que muestra su paso" width="100%"></a>

Trabajando, esperando algo que lanzaron u ociosos con su contexto. Los cerrados y los que fallaron se
pliegan. Cada agente dice **en qué paso va de los que le dieron** (`2/5`), nunca un porcentaje, y
aparece bajo la fila en la que trabaja. Una línea de tiempo muestra el día.

## Avance, fichas, chats, biblioteca, salud

<p align="center">
  <a href="screenshot-progress.png"><img src="screenshot-progress.png" alt="Avance por frente: etapas numeradas y quién tiene cada una" width="49%"></a>
  <a href="screenshot-briefs.png"><img src="screenshot-briefs.png" alt="Fichas abiertas: urgencia, problema, recomendación y opciones" width="49%"></a>
  <a href="screenshot-chats.png"><img src="screenshot-chats.png" alt="Chats por día, con marcadores" width="49%"></a>
  <a href="screenshot-health.png"><img src="screenshot-health.png" alt="Salud: hallazgos por severidad, cada uno con el comando que lo muestra" width="49%"></a>
</p>

- **Avance:** un frente es un trabajo contado en etapas numeradas; cada etapa está hecha, por hacer,
  🙋 es tuya o 👤 es de un tercero.
- **Fichas:** la forma larga de una decisión. Una ficha sin problema o sin recomendación se rechaza.
- **Chats:** lo que se dijo, por día, con marcadores: el «go» de ayer queda a un clic.
- **Biblioteca:** lo que los agentes escribieron para que leas, agrupado por tarjeta.
- **Salud:** lo que ya encontraron tus chequeos (lo nuevo primero, lo conocido plegado), el comando
  que muestra cada hallazgo y un inventario de los hooks y tareas programadas alrededor del tablero.
  La página no corre ningún chequeo.

## Uso: qué partes del tablero usas de verdad

<a href="screenshot-usage.png"><img src="screenshot-usage.png" alt="El panel de uso: tiempo por pestaña, un mapa de calor de día por hora, los controles más usados y un mapa de clics sobre la página" width="100%"></a>

El botón **Uso** cuenta clics por control, tiempo por pestaña, un mapa de calor de día × hora y en qué
parte de la página haces clic. Guarda **nombres de controles, segundos y posiciones, nunca un texto**,
y vive en el `localStorage` de tu navegador: nada se envía a ningún lado. Agrega `?demo` a la dirección
para verlo con números sintéticos.

## Y los detalles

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
  <a href="screenshot-pending-dark.png"><img src="screenshot-pending-dark.png" alt="La vista de pendientes en modo oscuro" width="70%"></a>
  <a href="screenshot-phone.png"><img src="screenshot-phone.png" alt="El kanban en el ancho de un celular" width="26%"></a>
</p>

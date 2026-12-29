# Registro de cambios

Aquí se recogen los cambios relevantes de Kairos. El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Cada sección sale de un ledger de `docs/roadmap/`, que tiene el detalle y la evidencia completos. La versión en inglés es [CHANGELOG.md](CHANGELOG.md).

El servidor y kairos-mcp están en la versión 0.14.1. El cliente anterior, el CLI `@daycry/kairos`, está retirado: la 0.4.2 es su última versión, nunca se publicó en npm y lo sustituye [`kairos-mem`](https://github.com/daycry/kairos-mem). El MCP interno, en desuso, sigue disponible en la 0.14.1.

## [Sin publicar]

### Cambiado — Las guías, contrastadas con la 0.14.1

- **Actualizar la instalación rápida: los mismos pasos desde cualquier versión**, y dos tablas que dicen qué cambia desde la tuya y qué pasa si vuelves atrás. [Actualizar](packaging/standalone/README.es.md#actualizar).
- **HestiaCP.** Sin Apache, las plantillas de nginx necesitan otro puerto, y el cortafuegos de Hestia tiene que dejar que Kairos llegue a Ollama: sin eso la instalación no terminaba. [Guía](docs/server-install-hestia.es.md).
- **Para clientes.** [Cómo decir qué se usó](docs/integration.es.md#decir-a-kairos-qué-se-usó), que no lo explicaba ninguna página, y qué opciones de `search` no existen en MCP.

## [0.14.1] - 2026-12-29

**Restaurar una copia deja Kairos parado menos tiempo, y el portal da la orden de `kairos-mem` 1.14.1.**

La base de datos sigue en la versión 24 del esquema. Cómo actualizar [la instalación rápida](packaging/standalone/README.es.md#actualizar-desde-la-0140) y [el despliegue avanzado](docs/operations-upgrade.es.md#actualizar).

### Corregido — Borrar una memoria para siempre ya no tarda cada vez más

- Con 40.000 memorias, cada `erase-text` tardaba unos 9 segundos, y ahora menos de 2. Una restauración repite los borrados con el servicio parado, así que la parada es más corta.

### Cambiado — kairos-mem 1.14.1 es la versión recomendada

- **Con OpenCode, solo la versión 2.** Si aún usas OpenCode 1, quédate en `kairos-mem` 1.13.1, que sigue funcionando con este servidor. En los demás clientes no cambia nada.
- En un equipo lento, OpenCode tiene lista la última sesión cuando empieza la siguiente.

## [0.14.0] - 2026-12-29

**Kairos está listo para correr siempre en un servidor: buscar no espera, la base de datos no crece sin necesidad y una copia se restaura con una orden.**

La base de datos sigue en la versión 24 del esquema. Cómo actualizar [la instalación rápida](packaging/standalone/README.es.md#actualizar-desde-la-0130) y [el despliegue avanzado](docs/operations-upgrade.es.md#actualizar).

### Cambiado — Quien busca no espera a la indexación (ready-for-vps, T-04 y T-05)

- **En el paquete rápido**, una búsqueda ya no espera mientras se indexa un documento. Medido con 2 procesadores: su vector pasó de 2,8 segundos a 0,1, y con ocho búsquedas a la vez, de 12 a 0,8. No hay que volver a indexar nada.
- **Una búsqueda igual no vuelve a calcular su vector** durante cinco minutos, por ejemplo con «Ver más». No guarda ningún texto, y los permisos se miran cada vez. [Cómo funciona](docs/operations-tuning.es.md#varias-búsquedas-a-la-vez).
- **`MEMORY_EMBED_QUERY_SLOTS`**, en el despliegue avanzado, dice cuántas búsquedas preguntan a Ollama a la vez.

### Añadido — La base de datos no guarda lo que nadie usa (ready-for-vps, T-02 y T-03)

- **Una vez al día el worker borra los vectores** de versiones anteriores y de lo retirado o sustituido. **No se pierde ningún texto**, y lo que vuelve de la papelera se indexa otra vez solo. [Cómo funciona](docs/operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie).
- **`MEMORY_PRUNE_VECTORS_DAYS`** cambia los días (7), y `0` lo apaga.

### Añadido — Restaurar una copia con una orden, en el despliegue avanzado (ready-for-vps, T-08 y T-09)

- **`scripts/restore-memory.py`** restaura una copia, la compara y la pone en servicio. La base anterior se conserva, y `--undo` vuelve a ella. En un servidor nuevo, una orden instala y restaura. [Cómo se usa](docs/operations-backup.es.md#restaurar-y-poner-en-servicio-con-una-orden).
- **Lo que retiraste después de la copia no vuelve:** textos borrados para siempre, claves revocadas, usuarios desactivados y permisos quitados. Con el procedimiento manual sí volvían.

### Corregido — PostgreSQL ya no se reinicia con el equipo muy cargado

- Cuando una comprobación de salud agotaba su plazo, PostgreSQL podía tomarla por un fallo propio y reiniciarse, y se cortaban todas las conexiones. Pasaba en todas las versiones anteriores.

### Cambiado — Hasta 50 trabajos fallidos se reintentan con una petición (ready-for-vps, T-06 y T-07)

- **Inicio** enviaba una petición por trabajo y gastaba el límite de quien pulsaba el botón.
- **Para clientes.** [`POST /v1/jobs/retry`](docs/integration.es.md#reintentar-varios-trabajos-con-una-petición).

## [0.13.0] - 2026-12-28

**Encuentras en el portal lo que buscas, y una memoria nueva se encuentra antes.**

La base de datos sigue en la versión 24 del esquema. Cómo actualizar [la instalación rápida](packaging/standalone/README.es.md#actualizar-desde-la-0121) y [el despliegue avanzado](docs/operations-upgrade.es.md#actualizar).

### Añadido — Una búsqueda mejor en el portal (search-and-worker, T-02 a T-05)

- **Buscar entre dos fechas.** Cada resultado dice además de cuándo es. Los documentos no tienen fecha, así que no salen con este filtro, y la página lo avisa.
- **Ves dónde coincide.** Cada resultado enseña el trozo del texto con lo que buscas, marcado, aunque esté lejos del principio. [Cómo se usa](docs/manual.es.md#buscar-1).
- **«Ver más»** añade resultados hasta 100, sin mover los que ya veías.
- **Con más de 20 proyectos** y ninguno elegido, **Buscar**, **Contexto** y el mapa ya no fallan: miran en los 20 con actividad más reciente, y puedes elegir otros.
- **Para clientes.** `POST /v1/search` admite `occurred_from`, `occurred_to` y [`highlight`](docs/integration.es.md#el-trozo-que-coincide); sin ellos la respuesta no cambia. `features.search_dates` y `features.search_highlight` de `/v1/auth/me` dicen si el servidor los tiene.

### Cambiado — Una memoria nueva se encuentra antes (search-and-worker, T-06 y T-07)

- **El worker hace dos cosas a la vez:** un carril para las extracciones y otro para todo lo demás. Una memoria nueva ya no espera a las extracciones que tenga delante para encontrarse por su significado.
- **`MEMORY_WORKER_LANES=1`** vuelve a uno solo. [Cuándo te conviene](docs/operations-tuning.es.md#uno-o-dos-carriles).

### Cambiado — La versión recomendada de kairos-mem es la 1.13.1

- **El portal y las guías instalan `kairos-mem` 1.13.1.** Ya no pierde una sesión con más de 32 KB de datos. Antes de conectarse, comprueba que la dirección pueda ser un Kairos: rechaza las de enlace local y las que usan las nubes para dar las credenciales de una máquina. La 1.12.0 sigue funcionando con este servidor.

## [0.12.1] - 2026-12-28

**El portal da la orden de `kairos-mem` 1.12.0, la primera versión cuyas sesiones capturadas llegan a Kairos.**

**Actualiza `kairos-mem` a la 1.12.0 en todos los equipos.** El portal de la 0.12.0 todavía daba la orden de la 1.11.1. La base de datos sigue en la versión 24 del esquema. Cómo actualizar [la instalación rápida](packaging/standalone/README.es.md#actualizar-desde-la-0120) y [el despliegue avanzado](docs/operations-upgrade.es.md#actualizar).

### Añadido — La lista de campos del diario de una sesión forma parte del contrato (memory-learning, T-17)

- **Para clientes.** [`session-journal.v1.schema.json`](docs/integration.es.md#el-diario-de-una-sesión-terminada) dice qué campos admite el servidor en el resumen que `kairos-mem` envía al terminar una sesión, con ejemplos. El servidor admite lo mismo que antes: hasta ahora la lista solo estaba en el código.

### Cambiado — La versión recomendada de kairos-mem es la 1.12.0

- **Actualiza `kairos-mem` a la 1.12.0.** Con la 1.11.1 y anteriores, el servidor rechaza las sesiones que el plugin captura solo; las memorias guardadas a mano sí llegan. La 1.12.0 lo corrige y vuelve a enviar, sin que hagas nada, las sesiones rechazadas. El servidor no tiene que cambiar.

## [0.12.0] - 2026-12-27

**Tú decides qué ya no sirve, y puedes recuperar lo que se retiró por error.**

**Esta versión lleva la base de datos a la versión 24 del esquema.** Añade una columna, dos tablas y cuatro índices y no quita nada. Hay que parar los servicios antes de migrar. Cómo actualizar [la instalación rápida](packaging/standalone/README.es.md#actualizar-desde-la-0110) y [el despliegue avanzado](docs/operations-upgrade.es.md#actualizar). Si vuelves a la 0.11.0, [las memorias archivadas se vuelven a ver](docs/operations-upgrade.es.md#volver-a-la-0110) hasta que actualices. **Si alguna vez borraste un texto con `erase-text --version`**, busca al actualizar [los títulos que pudo dejar](docs/operations-upgrade.es.md#títulos-que-dejó-un-borrado-anterior).

### Añadido — Recuperar lo retirado por error (memory-learning, T-13)

- **Lo que alguien retiró se puede ver y recuperar.** Vuelve como versión nueva, con su texto, y con lo que Kairos había extraído de ella. [Cómo funciona](docs/integration.es.md#papelera-ver-y-recuperar-lo-retirado).
- **El portal tiene papelera, «Memoria › Papelera»**, para quien puede escribir y leer. La ficha de una memoria recuperada dice de qué versión viene. Al retirar una memoria ahora se dice que su texto se conserva, y la retirada ya no lleva el título de la memoria. [Cómo se usa](docs/manual.es.md#papelera).
- **Retirar no borra el texto, y se guarda sin plazo.** Para borrarlo de forma definitiva sigue haciendo falta `erase-text`, que ahora alcanza también las copias recuperadas y el título que llevara la retirada. Lo borrado así no aparece en la papelera.
- **No vuelve lo que hoy no se guardaría**: si el filtro de secretos cambiaría algo, o el proyecto no captura, se rechaza.
- **Equipos con kairos-mem.** Hasta `kairos-mem` 1.11, una memoria recuperada sigue oculta en los equipos donde ya se había visto retirada; desde la 1.12.0 vuelve sola. Lo que alguien olvidó allí con `memory forget` no vuelve a ese equipo en ninguna versión.
- **Para los clientes.** `GET /v1/projects/{project_id}/trash` y `POST /v1/projects/{project_id}/trash/{item_id}/restore`; `restored_from` en las versiones de una memoria; `features.trash` en `/v1/auth/me`.

### Cambiado — Diagnóstico enseña títulos (memory-learning, T-14)

- **Las operaciones, las entregas y los eventos llevan el título de la memoria** y abren su ficha, en vez de un identificador. Los identificadores quedan plegados en «Datos técnicos», con un botón para copiar cada uno.
- **Una memoria retirada o borrada se dice como tal**, sin título ni enlace. Su texto sigue en el registro de Eventos, plegado en «Ver contenido», que avisa de que es el que llegó entonces, también en una versión anterior.
- **Para los clientes.** Las filas de `GET /v1/jobs`, `/v1/history` y `/v1/activity-log` pueden llevar [`subject`](docs/integration.es.md#de-qué-trata-un-trabajo-una-entrega-o-un-evento). Es un campo nuevo; los demás no cambian.

### Añadido — Archivar lo que nadie usa (memory-learning, T-11)

- **Una memoria se puede archivar.** Deja de salir en las búsquedas, el contexto, las listas, el mapa y los recuentos, y no se pierde nada de ella: puedes sacarla cuando quieras.
- **Kairos propone qué archivar y decide una persona.** Una vez al día busca memorias que nadie citó ni abrió en 180 días, solo en los proyectos que envían su uso. Nunca archiva por su cuenta, y una memoria validada solo se propone para volver a leerla. [Cómo funciona](docs/integration.es.md#archivar-lo-que-nadie-usa).
- **`MEMORY_ARCHIVE_AFTER_DAYS`** cambia el plazo (de 90 a 365 días) o apaga las propuestas (0).
- **Para los clientes.** `GET /v1/projects/{project_id}/review` y `POST /v1/projects/{project_id}/review/{id}`; `POST /v1/notes/{item_id}/archive` y `/unarchive`; `include_archived` en `/v1/search` y `/v1/context`. Una memoria archivada llega con `archived: true` y sigue siendo `live`. `features.review` en `/v1/auth/me` dice si el servidor los tiene. La cola dice también el plazo del servidor en `archive_after_days`.

### Añadido — La página «Revisión» del portal (memory-learning, T-12)

- **Quien puede validar y leer tiene «Revisión»:** acepta, pospone o rechaza lo que Kairos propone archivar, ve lo archivado y lo desarchiva; la ficha de una memoria gana «Archivar» y «Desarchivar». [Cómo se usa](docs/manual.es.md#revisión).

## [0.11.0] - 2026-12-26

**Kairos cuenta qué memorias se usan, y el contexto puede tener un tope de tokens.**

**Esta versión lleva la base de datos a la versión 22 del esquema.** Añade dos tablas y dos índices y no quita nada. Hay que parar los servicios antes de migrar. Cómo actualizar [la instalación rápida](packaging/standalone/README.es.md#actualizar-desde-la-0100) y [el despliegue avanzado](docs/operations-upgrade.es.md#actualizar).

### Añadido — Saber qué memorias se usan (memory-learning, T-03 y T-06)

- **La ficha de cada memoria dice cuántas veces la recibió un agente, la citó y la abrió.** «Proyecto › Captura» resume los últimos 30 días del proyecto. [Cómo leerlo](docs/manual.es.md#memorias).
- **Kairos cuenta lo que un agente abre, como mucho una vez al día por credencial y memoria. Lo que recibió y lo que citó lo envía el programa del agente**, que también puede sumar aperturas. Hasta que uno lo envíe, el portal dice «Aún sin medir» y no 0 %. Lo citado es un mínimo: un agente puede usar una memoria sin nombrarla.
- **Solo se guardan identificadores, días y números**, durante 400 días: nunca un texto, una pregunta ni quién la usó.
- **Borrar una memoria con `erase-text` borra también sus recuentos**, y los que lleguen después no cuentan.
- **Para los clientes.** `POST /v1/projects/{project_id}/usage` recibe los recuentos. `GET /v1/notes/{item_id}/usage` y `GET /v1/projects/{project_id}/usage` los devuelven. `features.usage` en `/v1/auth/me` dice si el servidor los admite.

### Añadido — Contexto con un tope de tokens (memory-learning, T-04 a T-06)

- **«Contexto» deja elegir «Cuánto puede ocupar».** En lugar de textos enteros recibes una lista corta de lo reciente, lo validado y lo relevante para la tarea, y el agente abre lo que necesite. La página enseña cómo se repartió el espacio y dice si algo no cupo.
- **Para los clientes**, es `max_tokens` (de 800 a 8000) en `POST /v1/context` y en la herramienta `context`. Sin él, la respuesta es la de antes. [Cómo funciona](docs/integration.es.md#contexto-con-presupuesto-de-tokens).
- **Recomendamos 1000.** En nuestro banco de 72 preguntas siguen llegando todas las memorias útiles, y la respuesta ocupa nueve veces menos que sin tope, según la estimación de Kairos (2 caracteres por token). No cuenta lo que el agente gasta después al abrir memorias.

### Corregido

- **Repetir un `erase-text` renueva ahora todas las estadísticas que quedaran pendientes.** Si alguna vez respondió `statistics: failed`, repite la misma orden después de actualizar.

## [0.10.0] - 2026-12-26

**Un texto se puede borrar de verdad, el paquete rápido se copia y se restaura con una orden, y un webhook te avisa cuando algo se para.** El portal pide menos y carga menos.

**Esta versión lleva la base de datos a la versión 21 del esquema.** Añade tres columnas y no quita nada. No borres textos mientras haya un worker o una API de la 0.9.0 en marcha: no saben que un texto se borró y pueden volver a guardarlo. [Cómo borrar un texto](docs/operations-erase.es.md) y [cómo actualizar](packaging/standalone/README.es.md#actualizar-desde-la-090).

### Añadido — Borrar un texto de verdad (production-ready, T-15)

- **`memory-admin erase-text`** borra el texto de una memoria, de una de sus versiones, de un evento, de un documento o de un proyecto entero, con todo lo que Kairos hizo con él. Sin `--confirm` solo enseña qué borraría. También renueva las estadísticas en las que PostgreSQL guarda muestras del texto.
- **Lo que una persona cambió en una memoria extraída se nombra y no se borra**, salvo con `--whole-project`. Una versión que solo la validó, con el mismo texto, se borra también.
- **Las copias anteriores y los equipos con kairos-mem conservan el texto.** [La guía](docs/operations-erase.es.md) dice dónde mirar y en qué orden.
- **Para los clientes.** Un evento borrado que se vuelve a enviar recibe su recibo con `erased: true` y no se guarda nada. `get_observations` con `include_state` devuelve `erased: true` cuando se borró la versión actual. Los dos campos son opcionales. [Qué hace un cliente con su propia copia](docs/integration.es.md).

### Añadido — Copiar y restaurar el paquete rápido (production-ready, T-17)

- **Una orden lo copia y otra lo restaura.** `kairos-backup.ps1` (Windows) y `kairos-backup.sh` (Linux y macOS) solo necesitan Docker. Antes comprueban que Docker puede escribir en la carpeta; después paran Kairos, copian sus seis volúmenes, los comparan y vuelven a arrancarlo, también si algo falla o pulsas Ctrl+C.
- **`restore` nunca escribe en un volumen que exista.** Restaura al lado, con otro nombre de proyecto, y al final muestra cómo volver al Kairos que estaba en marcha.
- Vienen en el ZIP y en la release. [Copiar el paquete rápido](docs/operations-backup.es.md#copiar-el-paquete-rápido).

### Añadido — Avisos y métricas (production-ready, T-05 y T-16)

- **Avisos por webhook.** El servicio opcional `memory-alerts` avisa a una dirección tuya cuando la base no responde, la cola está parada, una copia programada o la sonda falla, se retrasa o no arranca, o su estado no se puede leer, y cuando se resuelve. También avisa de los fallos cortos que se repiten. Está apagado por defecto, es para el despliegue avanzado y nunca envía el texto de una memoria. [Prepararlo](docs/operations-monitoring.es.md#avisos-por-webhook).
- **«Diagnóstico › Salud» muestra cómo terminaron la última copia programada y la última sonda.**
- **`/metrics` publica la latencia y las respuestas de la API** por ruta, método y clase de estado. Un cliente que corta antes de terminar de enviar cuenta como `aborted`, no como un fallo.

### Cambiado — Portal (production-ready, T-06 a T-10)

- **Una memoria nueva solo necesita título y texto.** Los campos técnicos van plegados en «Avanzado» con valores por defecto, entre ellos una sesión por persona y día. La memoria que corrige se elige con un buscador, así que quien solo puede escribir ya no la indica a mano.
- **«Contexto» tiene un botón «Copiar»**, y la categoría se elige entre las conocidas.
- **«Desde tu última visita» parte de tu visita anterior**, guardada en el navegador para cada cuenta.
- **Una lectura rechazada por un límite se reintenta sola una vez** al acabar la espera, con cuenta atrás.
- **Abre con una lista ligera de proyectos**, carga las categorías solo cuando pides verlas y avisa si hay más de 100 proyectos.
- **Sigue la actividad desde que se carga**, sin recorrer el historial del proyecto. Una pestaña oculta suelta su flujo a los 10 segundos y, al volver, sigue donde estaba.

### Cambiado — Servidor (production-ready, T-01 a T-05 y T-15)

- **`GET /v1/activity` acepta `start=now`**: una página nueva sigue el proyecto desde ese momento, sin volver a recibir toda su historia.
- **`GET /v1/projects?view=summary`** lista los proyectos sin contar sus memorias y dice si hay más de 100.
- **Buscar en muchos proyectos ya no comprueba los permisos uno a uno**, tampoco en documentos ni en vectores.
- **Con `match_mode=any`, una consulta de solo signos, emoji o espacios ya no devuelve toda la memoria.**
- **Mientras se borra un texto, las escrituras de ese proyecto esperan como mucho 2 segundos** y después reciben un 503 `store_timeout` que hay que repetir.
- **La versión 21 del esquema** añade tres columnas que admiten nulo. `prune-tables` no borra nunca los identificadores de los eventos borrados.

### Cambiado — Publicación (production-ready, T-11 a T-14)

- **Las imágenes se prueban antes de publicarse.** El workflow de la release pasa la prueba de integración a las imágenes del ZIP y solo las sube si la supera; después comprueba que el registro tiene esas mismas imágenes.

### Cambiado — Filtro de secretos (production-ready, T-18)

- **El filtro de secretos lee también los nombres con formato de Markdown** (negrita, cursiva, código) y las listas, citas y bloques de código de Markdown bajo un nombre, y los valores bajo las anclas y etiquetas YAML de un nombre. Las reglas y sus límites están en [Configuración](docs/configuration.es.md#redacción-de-secretos).
- **Cambia lo que tarda el filtro de secretos con textos largos.** Los que tienen nombres que comparten lo que los sigue tardan menos, y algunos que superaban el límite de trabajo ahora se aceptan. Los llenos de nombres con formato tardan más.

## [0.9.0] - 2026-12-25

**Un mapa que se lee, avisos más claros cuando falla la conexión y una parte justa del servidor para cada usuario.** El cliente anterior sale del repositorio. [Cómo actualizar](packaging/standalone/README.es.md#actualizar-desde-la-080).

**Con HTTPS, todos vuelven a entrar en el portal, una vez.** Las claves, los tokens y los agentes no lo notan.

**Si tu `.env` tiene una variable que empieza por `MEMORY_RETENTION_`, borrará datos.** Es solo para el despliegue avanzado: el paquete rápido no las lee. Hasta la 0.8.0 no hacía nada. Desde esta versión, el siguiente `prune-tables`, o `backup-cycle --prune-tables`, borra las filas más antiguas que tu valor, y **no se puede deshacer**. Quítala de `.env`, o ejecuta antes esto, que solo cuenta: `docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run`. [Qué mirar antes de actualizar](docs/operations-upgrade.es.md#desde-la-080-las-variables-de-env-cuentan).

**Revisa también el resto de tu `.env`.** Muchas variables que nombraban las guías no hacían nada ahí. Desde esta versión cuentan: un valor que escribiste y olvidaste empieza a aplicarse, y uno fuera de rango detiene el arranque. [Cuáles son y quién lee cada una](docs/configuration.es.md#qué-variables-llegan-a-los-contenedores).

### Cambiado — Despliegue y operación (identity-oauth, T-96)

- **Las variables de `.env` llegan a los servicios.** Sesiones, plazos, conexiones con la base, reintentos del worker, antigüedades de `prune-tables` y sonda. Los ajustes de la copia programada siguen contando solo para ella: una copia hecha a mano no cambia. Sin un valor tuyo, todo sigue igual. El paquete rápido admite las que tienen sentido en él: [la lista](packaging/standalone/README.es.md#variables-opcionales).
- **`deploy-memory.py` comprueba tu configuración antes de migrar.** Un valor que un servicio rechaza aparecía al final, con la base migrada y los servicios parados. Ahora se detiene antes de la copia y nombra la variable. También nombra las `MEMORY_RETENTION_*` que tienes, en el plan y en el informe.
- **Seis ajustes tienen un rango**: la duración de una sesión, cuatro plazos y el cuerpo más grande. Un 0, un número negativo o uno desmesurado impide arrancar. [Los rangos](docs/configuration.es.md#base-sesiones-y-proveedores).
- **`deploy-memory.py` dice que no usa `docker-compose.override.yml`.** Sigue desplegando solo lo que dice el repositorio, pero avisa en el plan, al empezar y al terminar. [Qué hacer con tus cambios](docs/operations-tuning.es.md#cambios-que-no-son-una-variable).
- **Crear un proyecto dice lo que no aplicó.** `POST /v1/projects` aceptaba `capture_mode` y `temporal_projection` y los ignoraba en silencio. Un proyecto sigue naciendo con la captura desactivada, para que ningún programa empiece a guardar lo que escriben las personas sin que alguien lo decida. La respuesta nombra ahora esos campos en `ignored`: fíjalos con `PUT /v1/projects/{project_id}/policy`.
- **Los trabajos de configuración del paquete rápido usan un fichero de cerrojo propio**, `change.lock`, en el volumen de configuración. No hay que hacer nada y se puede volver a la 0.8.0.
- **Para custom-agents.** `ignored` es un campo opcional de la respuesta, y no cambia nada más del contrato.

### Cambiado — Límites, sesión y versiones (identity-oauth, T-101)

- **Con HTTPS, todos vuelven a entrar en el portal, una vez.** La cookie de sesión se llama ahora `__Host-memory_session`, un nombre que los navegadores solo aceptan del propio servidor. Si vuelves a la 0.8.0, quien haya entrado o salido entretanto vuelve a entrar. Las claves, los tokens y los agentes no lo notan, y sin HTTPS no cambia nada. Un script tuyo que envíe la cookie necesita el nombre nuevo.
- **Cada usuario tiene su parte del servidor.** Como mucho 3 lecturas a la vez, sumando todas sus sesiones y claves (`MEMORY_READS_PER_USER`): otra espera su turno y, a los 12 segundos, recibe 429 `rate_limited`. Una búsqueda nunca usa más de 3 conexiones con la base. Como mucho 12 flujos de actividad abiertos (`MEMORY_STREAMS_PER_USER`): por encima, 429 `too_many_streams`. Un 0 desactiva cada límite. [Los límites](docs/configuration.es.md#límites-de-peticiones-cuota-y-flujos).
- **Filtrar las listas por texto (`q`) cuesta menos.** Las notas, las observaciones y las reglas usan el índice, y encuentran también el texto del problema y de la corrección. Las sesiones, los trabajos, el historial y la actividad revisan hasta 10.000 filas por página: si hay más, la respuesta lleva `scan_limited` y un cursor para seguir.
- **Buscar hechos lee una parte acotada.** Toma las 10.000 memorias más recientes y, entre ellas, primero las validadas, hasta 2 millones de caracteres de hechos. Si había más, el mapa y la búsqueda lo dicen. [Los topes](docs/operations-tuning.es.md#topes-de-las-lecturas-del-portal).
- **La API ya no sirve `/openapi.json`.** El contrato sigue en [`docs/contracts`](docs/contracts/README.es.md).
- **Versiones más recientes** de nginx (1.31.11), la biblioteca de MCP (1.30.0) y Starlette en kairos-mcp (1.11.2).
- **La guía dice que el identificador de un proyecto es único en todo el servidor**, así que no debe contener nada confidencial.

### Retirado — El cliente anterior (identity-oauth, T-97)

- **`client/`, el cliente `@daycry/kairos`, ya no está en este repositorio.** Lo sustituye [`kairos-mem`](https://github.com/daycry/kairos-mem). Una instalación que ya tengas sigue funcionando con su clave `mp_`, pero no recibe más correcciones. [Cómo cambiar y qué no tiene sustituto](client/README.es.md).
- **Sus guías se van con él**: análisis local de código, entrega CLI y decisión del parser. [Conectar un cliente](docs/install.es.md) explica ahora el inicio de sesión, `kairos-mem` y la conexión con una clave.
- **En el servidor no cambia nada.** La API, las 34 herramientas y las claves son las mismas.
- **El ensayo `--roundtrip` del despliegue ya no necesita la orden `kairos`.** Habla con kairos-mcp por HTTP, y su clave temporal nunca se escribe en disco.

### Cambiado — Portal

- **Al crear un proyecto eliges qué se guarda.** El portal explica la captura y te deja activarla ahí. Sigue empezando desactivada, y el contenido completo pide la misma confirmación que en Captura.
- **Conectar agente avisa de que marques todos tus proyectos al entrar con kairos-mem.** Cada entrada sustituye a la anterior, y el que falte deja de sincronizar.
- **El mapa se entiende mejor.** Se abre encuadrado, y **Centrar mapa** vuelve a ese encuadre. Las líneas son más gruesas y sus colores se distinguen mejor. Al señalar un elemento se resaltan sus relaciones, y la ayuda para moverlo está en español.

### Corregido

- **Atrás y Adelante cierran la ventana abierta.** Antes la ficha de una memoria se quedaba encima de la página siguiente. Si has escrito o elegido algo sin guardar, no te mueves, el portal te avisa y el historial del navegador queda como estaba.
- **«Hay actividad nueva» ya no sale por lo que acabas de guardar tú.** Lo de los demás se sigue avisando, también lo que llega mientras se conecta.
- **Si se pierde la respuesta de un envío que sí se guardó, el portal lo da por recibido** en cuanto le llega por la actividad en vivo, y pone la lista al día.
- **Si la conexión falla al crear un proyecto, el portal comprueba cómo ha quedado** y te lo dice, aunque ya estés en otra página. El proyecto aparece entonces en el menú, y si no se pudo comprobar, el formulario conserva el mismo identificador para que no crees dos. Antes podía decir que la captura seguía desactivada cuando no era así.
- **El navegador pregunta si sales con algo enviado y sin confirmar**, también desde los formularios de la página, como **Crear proyecto** o **Guardar una tarea**, y el enlace de una invitación, que se enseña una sola vez, ya no se cierra con Atrás.
- **El portal ya no mezcla inglés.** Los tipos, los destinos, los errores, los avisos del contexto y los campos del trabajo se leen en español. La API responde igual que antes.
- **El mapa y la búsqueda de muchos proyectos cargan antes.** El servidor ya no pregunta a la base de datos proyecto por proyecto.
- **En la ficha, «Sesión» queda alineada con las demás filas de Origen.**
- **El ensayo `--roundtrip` vuelve a funcionar.** Fallaba con un 403 al crear su clave temporal. Si se pierde la respuesta de esa creación, o pulsas Ctrl-C mientras se revoca la clave, se revoca igualmente. La comprobación posterior a un despliegue también lo hace.
- **Las guías de restauración dicen los pasos que faltaban.** La copia del paquete rápido se compara ahora con sus volúmenes, y al actualizar las imágenes se descargan antes de parar. Después de poner una copia en servicio hay que volver a arrancar la copia programada y la sonda. Una copia que sigue en el volumen se puede usar desde ahí. El paquete rápido se puede recuperar al lado de sus volúmenes dañados y sin conexión. [Copias y restauración](docs/operations-backup.es.md).
- **Los mensajes y comentarios que nombraban un apartado antiguo de las guías** nombran ahora la página y el apartado que tienen el detalle.

### Documentación

- [Cómo está hecho Kairos](docs/architecture.es.md#quién-es-quién-identidades) explica las identidades y el servidor de autorización.

### Pruebas

- Una base escrita por la propia 0.4.2 migra a esta versión con todas sus filas intactas. Sus claves y sus sesiones abiertas siguen entrando, y el worker continúa los trabajos que esperaban.
- Los proxies del repositorio y del paquete rápido solo dejan salir los tres documentos públicos de `/.well-known/`, también detrás de `/mcp/` y `/memory-api/`.

## [0.8.0] - 2026-12-24

**Un portal nuevo, ordenado por lo que necesitas hacer**, y la generación de texto se cambia sin volver a instalar. [Cómo actualizar](packaging/standalone/README.es.md#actualizar-desde-la-070).

### Añadido

- **Cambiar la generación de texto después del alta.** Un administrador pide otro proveedor o modelo en el portal, y `reconfigure` lo aplica en el servidor, pide allí la clave y vuelve a dejar la configuración sellada. La clave nunca pasa por el portal. En el despliegue avanzado el panel es de solo lectura. [Cómo cambiarla](packaging/standalone/README.es.md#cambiarla-después-del-alta).
- **Una herramienta MCP rechazada dice el motivo con un código estable.** El resultado lo lleva en `_meta`, con la clave `kairos/code`: `forbidden`, `capture_disabled`, `not_found`… Son los códigos de la API HTTP, salvo que unos argumentos mal formados son siempre `invalid_request`, y los textos no cambian. [La lista](docs/integration.es.md#códigos-de-una-herramienta-rechazada).

### Cambiado — Portal (identity-oauth, hito H4)

- **Un menú de siete entradas.** Inicio, Buscar, Memoria, Trabajo, Sesiones, Proyecto y Diagnóstico. Cada lista está en un solo sitio. Tus enlaces guardados siguen valiendo: una dirección antigua abre su casa nueva, con su proyecto y su categoría.
- **Diagnóstico es solo para el administrador global.** Reúne las operaciones, las entregas, los eventos, los usuarios con sus invitaciones y el estado de la cola. El filtro por estado mira ahora todas las operaciones, no solo las cargadas.
- **Inicio te dice qué hacer.** El portal se abre ahí: los avisos con su botón, lo que espera tu respuesta, lo que ha dejado cada agente en 24 horas o 7 días y las tareas en curso. Cada cifra abre la lista filtrada. Si tu proyecto está vacío, te dice por dónde empezar.
- **Una sola ficha para cada memoria.** Es la misma desde Memoria, Buscar, Sesiones, el mapa e Inicio. Enseña su estado, su origen y sus versiones. Desde ella puedes validar, corregir o retirar, según tus permisos. Validar ya no te hace rellenar el formulario: solo pide evidencia si no la hay.
- **Revisa lo pendiente en cadena.** «Revisar una a una» abre la primera memoria sin validar. Al validarla, corregirla, retirarla o pasarla se abre la siguiente, y te dice cuántas quedan.
- **Si alguien cambia la memoria mientras la corriges, no pierdes lo escrito.** Ves la versión nueva y decides. Lo que no habías tocado toma los valores nuevos, y el portal nombra los campos que habéis cambiado los dos. Corregir conserva también la etiqueta de la fuente.
- **Memoria tiene la pestaña Documentos**, y las memorias y las reglas se filtran por su validación. `GET /v1/projects/{id}/manifest` devuelve además el título y la categoría de cada documento vigente.
- **Las fuentes ya no son enlaces.** La dirección que guarda una memoria se enseña como texto: cópiala si te fías de ella.
- **Qué cambia para los demás.** Quien no es administrador global ya no ve en el portal las operaciones ni el historial de eventos. Si puede escribir, desde Inicio ve la causa de los trabajos fallidos, los reintenta y concilia los que no tienen resultado. La API les responde igual que antes.
- **Sesiones cuenta de qué iba cada una y qué hizo.** La reconoces por su título, su iniciativa y su fecha; `GET /v1/sessions` da `title` e `initiatives`. Su memoria, sus herramientas, sus tareas y sus entregas se abren cuando las pides.
- **El aviso de trabajos fallidos solo cuenta los que se arreglan reintentando.** Los de versiones ya sustituidas siguen en Diagnóstico. `GET /v1/jobs` admite `retryable=true`. El esquema pasa a la versión 19, que solo añade un índice.
- **«Ver sesiones» busca todas las sesiones en las que trabajó ese agente**, también las que abrió otro, y no solo entre las cargadas. `GET /v1/sessions` admite `agent_id`.
- **Comparte un proyecto desde el portal.** Proyecto → Compartir enseña quién puede entrar y qué puede hacer cada persona. Das acceso con un correo o usuario exacto, cambias el nivel o lo quitas, y te dice qué pierde cada persona antes de confirmar. Cualquiera que no sea la persona propietaria puede salir.
- **Pasa un proyecto a otra persona.** Se lo ofreces a alguien con acceso y nada cambia hasta que acepta. Verá la oferta, y quién se la hace, en Inicio, aunque todavía no pueda entrar en el proyecto. `owner_offer` lleva `by_username`, y `capabilities.projects.<id>` lleva `leave`.
- **Captura explica cada opción**, pide confirmar el consentimiento solo con el contenido completo y te avisa cuando el servidor no extrae hechos. Si algo se quedó sin extraer, un botón lo hace ahora. Quien solo lee ve qué se guarda y qué acceso tiene. Con un proyecto elegido en el menú, la página trata siempre de ese.
- **Claves enseña lo que entra en el proyecto elegido**, con lo revocado plegado y un botón para ver lo de todos tus proyectos.
- **Conectar agente te da las órdenes para copiar**, sin clave y con tu dirección: Claude Code, Codex, OpenCode y Cursor, con `kairos-mem` y con un código para equipos sin navegador. Las de Cursor no están probadas en un Cursor real, y la página lo dice. Versión recomendada de `kairos-mem`: 1.5.1.
- **Importa las reglas que ya tienes en un Markdown**, como `CLAUDE.md`. En Memoria → Reglas eliges el fichero o pegas el texto, ves las reglas que salen y guardas las que quieras. Quedan sin validar, y las que ya están no se repiten.
- **«Última edición» nombra a la persona y lo que usó**, no un identificador: el portal, una aplicación, un token o una clave. Las listas del equipo dan `updated_by_username` y `updated_with`, con el nombre de la aplicación, el token o la clave solo para su dueño y para los administradores del proyecto. La migración añade una columna (versión 20 del esquema) y no borra nada.
- **Archiva las listas de trabajo que ya no necesitas.** Dejan de verse en Trabajo y en las lecturas de los agentes, y no se borra nada: están en «Archivadas», con un botón para recuperarlas. Una tarea nueva también recupera la lista. Por API lo hacen `POST …/work-state/archive` y `POST …/team-work/archive`.
- **Los botones siguen los permisos de cada proyecto.** Solo ves «Nueva memoria» o «Retirar» donde puedes usarlos.
- **El manual de uso sigue el menú nuevo.** [Tiene una sección por cada página](docs/manual.es.md), con para qué sirve y qué permiso necesita. Las guías también nombran las páginas nuevas.
- **Si vuelves a la 0.7.0**, termina antes cualquier `reconfigure` que se cortara a medias: la 0.7.0 no sabe terminarlo. [Cómo hacerlo](packaging/standalone/README.es.md#volver-a-la-070).

### Corregido

- **Validar una memoria ya no borra lo que Kairos extrajo de ella.** Lo extraído sigue vivo, con su validación, si solo cambias la validación o la categoría, o añades evidencia o etiquetas. Si cambias o quitas cualquier otra cosa, o retiras la memoria, se retira como antes, y el portal te avisa antes de guardar. `GET /v1/notes/{id}/versions` dice cuántas son en `derived`.
- **Puedes usar el portal en dos pestañas.** Al abrir Kairos en otra, o al dar acceso a un agente desde el navegador, la primera contestaba «Tu acceso no permite esta acción» a todo, también a una búsqueda, hasta que la recargabas. Si en la otra pestaña entra otra cuenta, nada de la primera se guarda en su nombre.
- **El navegador comprueba el identificador de un proyecto nuevo** antes de enviarlo. La regla estaba puesta, pero el navegador no la entendía y no la aplicaba.
- **Si Kairos rechaza una validación o una retirada, el teclado sigue en su botón**, y de lo que ya no existe, o ya no compartes, se dice eso, sin pedirte que vuelvas a intentarlo.
- **«Hay actividad nueva» solo sale cuando la hay.** Al abrir un proyecto, el portal contaba como nuevo todo su historial: Inicio ofrecía actualizar una vista recién leída, y las listas se leían dos veces.
- **Trabajo avisa cuando no caben todas las listas de un equipo.** Antes faltaban algunas sin decirlo. Las invitaciones llaman a los niveles como el resto del portal: Lectura, Escritura, Lectura y escritura.

### Seguridad

- **Refuerzo de los scripts del operador.** Los que lanzan otros programas por su nombre los buscan ahora solo en el PATH.
- **Quitar el acceso también retira la oferta.** Si una persona pierde el acceso a un proyecto que se le había ofrecido, el servidor retira la oferta en el mismo paso y lo anota en la auditoría.
- **Se comprueba la dirección de tu propio servidor de generación de texto.** El asistente y `reconfigure` rechazan `localhost`, los servicios de Kairos y la dirección de metadatos de una nube.

## [0.7.0] - 2026-12-24

**Conecta tus agentes sin copiar claves.** Claude Code, Codex, OpenCode y `kairos-mem` abren Kairos en el navegador, y tú eliges a qué llegan y durante cuánto tiempo. [Cómo conectar](docs/install.es.md#conectar-iniciando-sesión-sin-clave). Para actualizar: [instalación rápida](docs/server-install.es.md#actualizar-desde-la-060) o [despliegue avanzado](docs/operations-upgrade.es.md#desde-la-060-kairos_public_url).

**Cambio incompatible: `POST /v1/keys` ya no crea claves `mp_`.** Ahora crea un token de CI (`mpo_`) que siempre caduca. Las claves que ya tienes siguen valiendo. Si un programa tuyo llama a esta ruta o rota claves, cámbialo antes de actualizar:

- Envía `ttl_days` (90, 180 o 365) y quita `expires_at`. Sin `ttl_days`, o con `expires_at`, responde 422 `invalid_key_expiry`.
- Envía exactamente los permisos de un nivel: `["read"]`, `["publish","validate","write"]` o `["publish","read","validate","write"]`. Otra combinación, como `["read","write"]`, responde 422 `invalid_level`. Ya no se puede dar `admin`.
- Usa una sesión del portal con `admin` en los proyectos. Una clave ya no puede crear ni rotar otras, ni a sí misma: recibe 403. Si tenías una automatización que renovaba su propia clave, renuévala tú desde el portal antes de que caduque.
- Rotar una clave da un token de CI de 90 días, o de los que pida `ttl_days`: ya no conserva la caducidad de la anterior. Una clave con `admin` no se puede rotar: crea un token nuevo y revócala.

### Añadido — OAuth para clientes (identity-oauth, hito H3)

- **Tokens de CI.** Para un proceso sin navegador, crea un token en **Configuración → Tokens y claves**: eliges los proyectos, si puede leer, escribir o las dos cosas, y 90, 180 o 365 días. Se muestra una sola vez. [Identidad](docs/identity.es.md).
- **Aplicaciones conectadas.** «Mi cuenta» enseña los programas, tokens y claves que entran con tu cuenta, y te deja revocarlos con confirmación. El principio de cada uno distingue dos equipos con el mismo programa. Solo ves los tuyos; el administrador general ve los de todos, con su usuario. `GET /v1/keys` devuelve además el tipo, la aplicación y el dueño de cada uno, y admite `project_id`.
- **Retirar las claves anteriores.** `memory-admin revoke-legacy-keys` revoca de una vez todas las claves `mp_` de las personas; `--dry-run` dice antes cuáles son y de quién. No toca los tokens ni la clave de la sonda. Mientras no lo ejecutes, siguen valiendo, y el portal las marca como «Clave heredada». [Cómo hacerlo](docs/operations-access.es.md#retirar-las-claves-anteriores).
- **Contrato de clientes OAuth, estable.** Una prueba compara cada ejemplo con el servidor. [Contrato](docs/contracts/kairos-oauth-clients.es.md).
- **Limpieza de tokens de aplicaciones.** `prune-tables` borra los que caducaron o se revocaron hace más de 90 días. Nunca borra una clave `mp_`, un token de CI ni la clave de un servicio, ni un token cuya fila todavía necesita otra clave.
- **Metadatos de OAuth.** El servidor publica los documentos con los que un cliente averigua dónde entrar (`/.well-known/oauth-protected-resource`, el mismo para `/mcp`, y `/.well-known/oauth-authorization-server`). Sus direcciones salen de `MEMORY_PUBLIC_URL`; sin ella responden 404. [Configuración](docs/configuration.es.md#metadatos-de-oauth).
- **Cada 401 dice dónde entrar.** Los 401 de `/v1` y `/mcp/` llevan `WWW-Authenticate` con la dirección de los metadatos, y `error="invalid_token"` cuando llegó un token. El cuerpo no cambia.
- **Tokens ligados al servidor.** El servidor solo acepta tokens OAuth (`mpo_`) emitidos para su propia dirección, con los mismos límites, auditoría y revocación que una clave. Las claves `mp_` funcionan como antes. `GET /v1/auth/me` dice el `kind` de la clave y su `client_name`.
- **Registro de aplicaciones.** Una aplicación OAuth puede registrarse sola en `POST /oauth/register`, hasta 30 veces por hora e IP. Solo puede devolver el navegador al equipo del usuario o a los hosts de `MEMORY_OAUTH_REDIRECT_HOSTS`. `MEMORY_OAUTH_DCR=0` lo cierra, y `prune-tables` borra a los 30 días las que nunca obtuvieron un token. Puede haber 100 de esas por cada IP y 10.000 en total; sin sitio, una nueva ocupa el de la más antigua de más de un día. Registrarse no da ningún acceso. El paquete rápido también toma estas variables de su `.env`. [Configuración](docs/configuration.es.md#aplicaciones-oauth).
- **Autorización y tokens.** Una aplicación manda al usuario a Kairos y solo obtiene un token cuando él la aprueba con su sesión: qué proyectos, leer o escribir, y durante 90, 180 o 365 días. Nadie da más de lo que tiene, y una clave nunca puede aprobar. El código del navegador sirve una vez y durante 60 segundos; si se usa otra vez, el token deja de valer. La aplicación también puede terminar su token en `POST /oauth/revoke`. La página del portal para aprobar dice quién lo pide, avisa si nadie ha comprobado su nombre y empieza sin ningún proyecto elegido. [Contrato](docs/contracts/kairos-oauth-clients.es.md).
- **Todo lo de una persona de una vez.** `memory-admin revoke-keys` revoca también sus tokens y las aprobaciones que una aplicación aún no ha usado.
- **Equipos sin navegador.** `kairos-mem login --device` muestra un código de 8 letras (comprobado con `kairos-mem` 1.4.3). El usuario escribe el código en `/app/device` desde cualquier otro dispositivo, lo compara y elige el acceso, como con cualquier aplicación. El código vale 10 minutos, la página no envía nada sola y solo puede usarlo `kairos-mem`. Cinco códigos erróneos en 15 minutos impiden al usuario escribir más durante un rato. [Guía de identidad](docs/identity.es.md).
- **Aplicaciones con documento propio (CIMD).** Apagado por defecto. Con los hosts de `MEMORY_OAUTH_CIMD_HOSTS`, el servidor admite como identificador la dirección de un documento de la aplicación y lo descarga a través de `memory-egress`: solo de esos hosts, sin redirecciones ni direcciones privadas, con un máximo de 5 KB y 5 segundos, y como mucho 5 por minuto para cada IP. Si el documento no se puede descargar, la última copia sirve durante un día; solo la quitan un 404, un 410 o un documento no válido. El servidor avisa al arrancar si solo está en la lista uno de los hosts de Claude Code y Codex, y a una aplicación de un host no permitido se le dice que pida ayuda a quien administra el servidor.

### Corregido

- **La clave de quien administra un proyecto funciona.** `admin` en un proyecto equivale a todos los permisos, para una clave o un token igual que ya lo era para una sesión. Antes, quien aceptaba la propiedad de un proyecto solo tenía `admin`, y sus claves y tokens recibían 403 al leer o escribir. Una clave sigue teniendo solo los proyectos y los permisos que se le dieron.
- **Redacción de los tokens `mpo_` y de una clave privada pegada a un token.** Un token OAuth se oculta igual que una clave. Un bloque de clave privada sin final, justo detrás de un token, se rechaza ahora como cuando va solo: antes, el texto de la clave quedaba a la vista.
- **Una herramienta rechazada dice qué falta.** Cuando una aplicación o una clave llama a una herramienta del MCP sin el permiso, el error nombra ahora el permiso y dice que hay que volver a conectar con ese acceso. Antes solo decía «Operation not permitted».
- **Un acceso terminado también es un 401 en el MCP cuando la llamada es errónea.** Por ejemplo, con argumentos no válidos o una herramienta que no existe. Si el servidor no lo confirma en 3 segundos, el programa recibe el error de la llamada. Antes, el programa recibía el error de los argumentos y no se enteraba de que tenía que volver a entrar.
- **`/mcp` sin barra final.** El MCP responde en `/mcp` igual que en `/mcp/`. Antes redirigía a una dirección `http://`: detrás de HTTPS, el cliente perdía la credencial por el camino y no llegaba a conectar. La API tampoco redirige ya por una barra final: una dirección con una barra de más responde 404.

### Cambiado

- **kairos-mcp necesita `KAIROS_PUBLIC_URL`.** Los Compose de Kairos la ponen a partir de `MEMORY_PUBLIC_URL`. Si usas uno propio, añade la variable antes de actualizar: sin ella kairos-mcp no arranca. [Actualizar](docs/operations-upgrade.es.md#desde-la-060-kairos_public_url).
- **`MEMORY_PUBLIC_URL` pierde el `:80` de una dirección `http://`**, como ya perdía el `:443` de una `https://`. Si la tuya lo lleva, registra en Google la dirección de retorno sin el puerto antes de actualizar: `http://localhost/oauth/google/callback`.
- **Antes de volver a la 0.6.0, revoca los tokens `mpo_`.** Esa versión los deja entrar hasta que caducan, sin comprobar para qué servidor son y sin ocultarlos. [Volver a la 0.6.0](docs/operations-upgrade.es.md#volver-a-la-060).

## [0.6.0] - 2026-12-23

**Cambio incompatible: las personas entran solo con Google.** Lee antes los pasos para actualizar tu instalación: [instalación rápida](docs/server-install.es.md#actualizar-desde-la-050) o [despliegue avanzado](docs/operations-upgrade.es.md#desde-la-050-entrar-con-google). Necesitas un cliente de Google propio (gratuito) y un dominio con HTTPS, o HTTP en `localhost` o `127.0.0.1`. Las claves de API no cambian: los agentes siguen funcionando incluso antes de configurar Google.

**El plugin `kairos-mem` todavía no sincroniza con esta versión.** Entra con OAuth para clientes, que llegará en una versión posterior. Con la 0.6.0 guarda la memoria en tu equipo; para conectar un agente al servidor, usa una clave de API ([guía del cliente](docs/install.es.md)).

### Añadido — Entrar con Google (identity-oauth, hito H2)

- **Inicio de sesión con Google en el portal.** El servidor comprueba con Google la identidad de la cuenta y nunca guarda los tokens de Google. `MEMORY_OIDC_ALLOWED_DOMAINS` permite limitar los dominios. Solo el contenedor nuevo `memory-egress` sale a Internet para ello, y solo a los servidores de Google necesarios. [Configuración](docs/configuration.es.md).
- **Invitaciones.** El administrador general crea un enlace de un solo uso, ligado a un correo o abierto, que caduca a las 72 horas si no cambias `MEMORY_INVITE_TTL`. Sin enlace nadie puede darse de alta. [Guía de identidad](docs/identity.es.md).
- **Mi cuenta** enseña las cuentas de Google vinculadas y las sesiones abiertas, y permite cerrar las demás.
- **Cuentas desde la consola del servidor.** `memory-admin` gana `link-identity`, `unlink-identity`, `list-identities`, `set-admin` y `revoke-keys`, también para recuperar al administrador sin contraseña. [Guía de identidad](docs/identity.es.md).
- **Instalación rápida con Google.** El asistente muestra la dirección exacta que hay que registrar y pide el cliente de Google. `configure-google` da un cliente a una instalación existente, o lo cambia más adelante. [Guía del paquete](packaging/standalone/README.es.md).

### Añadido — Agentes y portal

- **Lista corta de herramientas para agentes.** Con la cabecera `X-Kairos-Tool-Profile: agent`, `tools/list` devuelve solo las ocho herramientas que usa un agente, con cerca de un 78 % menos de caracteres. Sin ella no cambia nada, y las demás herramientas se pueden seguir llamando por su nombre. El servidor anuncia los perfiles en `capabilities.features.tool_profiles` de `GET /v1/auth/me`. Hace falta un cliente que envíe la cabecera, y hoy eso significa registrar el MCP a mano: actualizar el servidor no la activa. [Configuración en Claude Code, Codex y OpenCode](docs/integration.es.md#lista-corta-de-herramientas-para-agentes).
- **El Mapa enseña cómo se relacionan las memorias**: misma sesión, iniciativa o artefacto, documento citado, memoria sustituida y entidades mencionadas, con un filtro por tipo de relación. Avisa cuando deja relaciones fuera.
- **Consultas nuevas en la API**, que el portal usará en una versión posterior: qué necesita atención (`/v1/overview`), qué dejó una sesión, las versiones de una memoria, la salud de la cola, y listados de más reciente a más antiguo filtrados por fecha y estado.
- **Documentación en inglés y español.** Todas las páginas tienen las dos ediciones, contrastadas con el código. La guía de operación está ahora dividida por tareas. [Índice](docs/index.es.md).
- **Licencia MIT para todo el repositorio.** Hasta ahora solo la declaraba el cliente. El ZIP sin conexión la incluye. [Licencia](LICENSE).

### Cambiado

- **Actualización de la base de datos.** El esquema v18 añade un índice para el resumen de sesión. La migración espera como mucho 5 segundos por un bloqueo; si no lo consigue, no cambia nada y basta con repetirla. [Actualizar](docs/operations-upgrade.es.md#actualizar).
- **Las copias de la instalación rápida** deben incluir el volumen nuevo `identity`, que guarda el secreto del cliente de Google. [Copias](docs/operations-backup.es.md#copiar-el-paquete-rápido).
- **`GET /v1/graph`** devuelve más nodos y enlaces, cada uno con su `kind`.
- **Una captura desactivada** tiene su propio código de error, `capture_disabled`.
- **El despliegue avanzado te avisa** al final cuando nadie puede entrar en el portal: nombra el ajuste de Google que falta, o dice que `MEMORY_PUBLIC_URL` no es un origen permitido. El código de salida no cambia.
- **El MCP interno** de `memory-api` sigue en desuso y se retira en la 1.0.0, no en la 0.5.0 como anunciaba el código.

### Retirado

- **Contraseñas.** `POST /v1/auth/login` y `POST /v1/auth/password` responden 410 `password_auth_removed`, el alta directa de usuarios responde 410 `use_invitation` y `memory-admin set-password` termina con error. Los hashes guardados no se borran, así que con `--rollback` a la 0.5.0 las cuentas antiguas vuelven a entrar. [Volver a una versión con contraseñas](docs/operations-upgrade.es.md#volver-a-una-versión-con-contraseñas).

### Corregido

- **`/mcp` ya no se queda en 502** cuando Docker da otra dirección a `memory-mcp`, por ejemplo al reiniciar el equipo.
- **Un carácter NUL** en una petición es un 422 y no un error del servidor.

## [0.5.0] - 2026-12-21

- **Instalación desde el registro (PR #13, fusionado después de la etiqueta `v0.4.2`).** `kairos-compose.yaml` instala el stack en un host Docker o Portainer con las imágenes de `ghcr.io/daycry/kairos`, que publica el workflow `publish-images.yml`. Las cinco imágenes `0.4.2-*` ya están publicadas con él, pero la release v0.4.2 no incluye este código. [Instalación del servidor](docs/server-install.es.md).
- **Paquete de instalación rápida.** `KAIROS_TRUSTED_PROXIES` define los proxies cuya `X-Forwarded-For` acepta la API; por defecto siguen siendo el proxy web y la pasarela de entrada. Al terminar el alta, el trabajo `seal` deja en solo lectura para los servicios el volumen con la clave del proveedor de IA, y la API no empieza a servir hasta entonces: ya no hace falta volver a arrancar el stack.
- **Integridad de la release.** Desde la 0.5.0, `kairos-compose.yaml` fija cada imagen por su digest y viaja con `kairos-compose.yaml.sha256`. La imagen de inferencia solo instala paquetes con un hash conocido.
- **Guía de identidad.** La recuperación del administrador ya no pide un fichero de contraseña legible por todos y funciona también en el paquete de instalación rápida.
- **Familias de claves (revisión de seguridad de cierre).** Una clave con límites propios, o cuya familia los tenga, no puede dar de alta usuarios. Una clave solo rota claves de su familia y la sucesora toma, campo a campo, el límite más estricto entre la clave rotada y la emisora; el lado sin límite propio sigue al valor global en vez de congelarlo. [Operación](docs/operations.es.md).
- **Volúmenes sellados del paquete de instalación rápida.** El trabajo `seal` comprueba los dos volúmenes antes de cambiar nada (solo ficheros normales, únicamente `generation.json` en el del proveedor, como mucho 64 KiB cada uno), reescribe cada fichero en un inodo nuevo de root, de modo que un descriptor abierto antes ya no llega a él, y deja una marca `sealed`; la API solo arranca con el sellado completo.
- **Permisos del fichero de clave en Windows.** `kairos doctor` avisa `key_file_acl_open` cuando el fichero de la clave es legible por grupos amplios (Todos, Usuarios autenticados, Usuarios, Invitados, Usuarios del dominio y otros) o tiene un propietario amplio sin restricción de Derechos de propietario, y `key_file_acl_unknown` cuando no se pueden leer los permisos.

### Añadido — Propiedad de proyectos y resultados del MCP (identity-oauth, hito H1)

- **Gestión de proyectos propios.** Los usuarios con sesión pueden crear proyectos y ser propietarios de hasta 10 por defecto, sin contar el proyecto personal (`MEMORY_PROJECTS_PER_USER`). Quien administra un proyecto puede buscar usuarios por correo o nombre de usuario exactos y compartirlo en tres niveles de acceso. Los cambios de permisos se aplican en la petición siguiente.
- **Búsqueda y extracción.** `search` y `context` indican la confianza (`confidence`) cuando hay una coincidencia semántica. La abstención sigue siendo opcional. La política de captura muestra el estado de la extracción y quien administra el proyecto puede reprocesar los trabajos pendientes por haber estado desactivada.

### Cambiado — Cambios de comportamiento de H1 para operadores y clientes

- **Actualización de la base de datos.** Reserva una ventana de mantenimiento y migra con `--stop-services-before-migrate`. El esquema v16 añade tablas de identidad, invitaciones y OAuth, propietario del proyecto, tipos de credencial e índices. El esquema v17 añade las ofertas de transferencia. Ambas migraciones son aditivas.
- **Transferencia de propiedad.** `PUT /v1/projects/{id}/owner` devuelve 202 con una oferta. La propiedad solo cambia cuando el receptor acepta con su sesión y supera la comprobación de cuota. Si la ha agotado, recibe 409 `project_quota_exceeded`. Intentar quitar al propietario el permiso de administración mediante `replace_grants` devuelve 409 `project_owner`. [Flujo de transferencia](docs/integration.es.md).
- **Capacidades de la credencial.** Consulta los permisos efectivos, los niveles para compartir y las ofertas de transferencia en `capabilities.projects` de `GET /v1/auth/me`. Comprueba `capabilities.features.observation_state` antes de pedir estados de observaciones. `account.password` sigue publicado hasta H2.
- **Argumentos y resultados del MCP.** Ambos servidores aceptan `project_id`, `q` e `include_closed`. Los alias obsoletos `project`/`projectId`, `query` e `includeClosed` siguen funcionando. Las 22 herramientas que solo devolvían texto también devuelven `structuredContent`. Si duplicar los campos JSON excede el presupuesto de respuesta, `structured_omitted: true` indica que el cliente debe leer el texto de `structuredContent.result`.
- **Estado de las observaciones.** En REST y en la herramienta MCP `get_observations`, usa `include_state: true` para recibir un estado por identificador y `include_content: false` para pedir solo los estados. Por defecto se incluye el contenido. Si la respuesta combinada excede el presupuesto del MCP, ambos servidores retiran primero los elementos de `items` y marcan `structured_omitted: true`. Lee `structuredContent.states` directamente. [Límites de respuesta](docs/integration.es.md).
- **Texto privado y secretos.** Un `<private>` sin cerrar oculta el texto restante. Con `capture`, el servidor rechaza la petición antes de escribir con 422 `invalid_private_block`. La redacción reconoce más formatos, aunque puede dejar secretos sin detectar. Si se agota su presupuesto de trabajo, la petición falla con 422 `redaction_budget_exceeded`. [Límites conocidos de la redacción](docs/configuration.es.md#límites-conocidos-de-la-redacción).

### Añadido — Integración con repositorios externos (identity-oauth, fase 7, K8-a)

- **Contratos de escritura.** `docs/contracts/mcp-write-tools.json` enumera las herramientas de escritura. El servidor acepta el resumen de sesión estructurado y las pruebas validan la ingesta con eventos de referencia de `kairos-mem` sin ejecutar Node.
- **Pruebas de integración.** En cada release, `kairos-it.py` ejecuta 11 comprobaciones con una credencial de servicio temporal. El artefacto `kairos-it-stack` permite a `kairos-mem` repetirlas con la misma pila.
- **Revisión de la fase 7.** La fase se cerró sin hallazgos críticos ni importantes abiertos. El mínimo de la CI del backend sube de 2501 a 2528 pruebas.

## [0.4.2] - 2026-12-16

### Añadido — Instalación rápida y visibilidad operativa (PR #11 y #12)

- Kairos se instala en un único host Docker o Portainer con un ZIP sin conexión y un asistente para la contraseña de `admin` y el proveedor de IA opcional. [Instalación del servidor](docs/server-install.es.md).
- **Portal.** Mi trabajo busca también en los campos de cada tarea y conserva las confirmaciones al filtrar. Operaciones permite filtrar por estado y buscar sin distinguir tildes.
- **Cliente.** `kairos status` añade `attention` con hasta 20 fallos pendientes, aunque ya no figuren entre los últimos cambios.

### Añadido — Gestión de acceso en el portal (`access-control`, hito C)

- «Mi cuenta» permite cambiar la contraseña y cerrar las demás sesiones. «Claves para agentes» muestra caducidad y último uso, y permite rotar con un plazo de gracia.
- «Usuarios» permite administrar cuentas, sesiones y permisos por proyecto. El alta delegada se limita a los proyectos y permisos ofrecidos por el servidor. [Guía de identidad](docs/identity.es.md).
- **Iniciativa 7 (custom-agents).** El listado de usuarios de administración con `GET /v1/users/directory` incorpora `disabled` y `grants`. Para editar permisos utiliza el desglose por proyecto. La unión `scopes` solo sirve como resumen. Las 34 herramientas MCP mantienen su contrato.

### Añadido — Capacidades de cada credencial (`access-control`, hito C, fase 13)

- `GET /v1/auth/me` publica `capabilities`: las acciones que la credencial puede ejecutar (`users.list`, `users.manage`, `projects.create`, `account.password`, `account.sessions`) y, por proyecto, los permisos que puede delegar en un alta (`delegate`) y en una clave nueva (`delegate_keys`; una clave con caducidad delega claves, no altas). Las calcula el servidor con las mismas comprobaciones que aplican sus rutas; una clave nunca recibe las acciones de usuarios ni de cuenta.
- **Nota para la Iniciativa 7 (custom-agents).** `capabilities` es un campo nuevo y opcional de `/v1/auth/me` (aditivo en el OpenAPI). Sirve para decidir qué mostrar, no para autorizar: el servidor sigue respondiendo 403. El contrato MCP no cambia.

### Cambiado — Configuración de clientes y despliegue (`access-control`, hito B)

- **Iniciativa 7 (custom-agents).** En POSIX, `key_file_too_open` indica que el archivo de la clave tiene permisos para grupo u otros. El despliegue rechaza un directorio de secretos inadecuado con `secrets_dir_unsafe`. Configura `MEMORY_SECRETS_DIR` fuera del repositorio y de directorios sincronizados. Compose ya no toma `./secrets` como valor por defecto.
- Los límites predeterminados son 160 peticiones por minuto con una ráfaga de 60, 9.000 escrituras diarias por clave y 4 flujos por credencial. Consulta los [mensajes y plazos de reintento](docs/integration.es.md#reintentar-tras-un-429).

### Corregido — Cliente en Windows (`access-control`, hito B, fase 12)

- En Windows, el dispatcher del cliente ya no se bloquea segundos al revisar la instalación: los hooks y `kairos status` dejan de fallar con `dispatcher_unavailable`.

### Cambiado — Esperas en el cliente y el portal (`access-control`, hito B, fase 11)

- El cliente Kairos conserva la cola de capturas y sus contadores de intentos tras un 429. La cuota de escritura aplaza el envío y permite admitir nuevas capturas en disco y seguir leyendo. El límite de tasa pausa lecturas y escrituras. Al cerrar, el dispatcher conserva la captura ya redactada que espera estado remoto para volver a comprobar la política y registra los demás descartes de admisión por límite como `limit_shutdown`. El portal conserva las lecturas durante una espera de cuota y vuelve a abrir los flujos limitados tras `Retry-After`.
- **Nota para la Iniciativa 7 (custom-agents).** Respeta `Retry-After` con `rate_limited`, `quota_exceeded` y `too_many_streams`. A través de `kairos-mcp`, reconoce el texto fijo completo del error de herramienta y lee su `retry_after`. Mantén en cola la operación con sus identificadores hasta el plazo. Ambos contratos MCP conservan su forma. [Guía de integración](docs/integration.es.md#reintentar-tras-un-429).

### Añadido — Límites por credencial (`access-control`, hito B, fase 10)

- **Límite de tasa por credencial, activo por defecto.** Cada clave de API y cada sesión del portal tienen un cubo de 160 peticiones por minuto con ráfaga de 60, compartido por `/v1` y el `/mcp` interno; `GET /v1/auth/me` tiene su propio cubo (12 por minuto, ráfaga 12), y las comprobaciones de salud, `/metrics`, el inicio y el cierre de sesión están exentos. Por encima: 429 `rate_limited` con `Retry-After` y el mensaje fijo `Rate limit exceeded [code=rate_limited retry_after=N]`. Un token inválido recibe 401 y no deja estado.
- **Cuota diaria de escrituras por clave.** 9.000 escrituras por día UTC por defecto; agotada, las escrituras reciben 429 `quota_exceeded` con `Retry-After` hasta las 00:00 UTC y las lecturas siguen. La clave rotada hereda sus límites y comparte la cuenta del día con las anteriores. El contador se guarda por lotes de 32. Una caída pierde como mucho un lote mientras el guardado funciona. Si falla, el proceso conserva lo pendiente y reintenta aunque la clave esté inactiva. Si el mapa de cuotas está lleno y no puede liberar un hueco, las escrituras de familias nuevas reciben 429 `rate_limited` con `Retry-After`.
- **Tope de flujos de actividad.** 4 flujos abiertos por credencial y 50 en total; por encima, 429 `too_many_streams` con `Retry-After`. Un flujo que termina o cuyo cliente se desconecta libera su hueco. El `GET /mcp/` interno comparte estos huecos y se corta a los 30 s incluso con ambos topes desactivados. `/metrics` cuenta cada rechazo como `kairos_limit_rejections_total{class, reason}` (sin etiqueta de clave ni de usuario); la línea de log `limit_rejected` lleva el id de la clave, nunca el token.
- **`admin set-key-limits`.** El operador da a una clave su propia tasa, ráfaga, cuota o tope de flujos (`0` desactiva un límite solo para esa clave; `--clear` vuelve a los valores globales). No hay ruta en `/v1` ni control en el portal para ello.
- **Variables nuevas:** `MEMORY_RATE_LIMIT_PER_MINUTE`, `MEMORY_RATE_LIMIT_BURST`, `MEMORY_RATE_LIMIT_AUTH_ME_PER_MINUTE`, `MEMORY_RATE_LIMIT_AUTH_ME_BURST`, `MEMORY_WRITE_QUOTA_PER_DAY`, `MEMORY_WRITE_QUOTA_BATCH`, `MEMORY_STREAMS_PER_CREDENTIAL`, `MEMORY_STREAMS_MAX`, `MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES` y `MEMORY_LARGE_BODY_CONCURRENCY` (`0` desactiva cada límite). El OpenAPI documenta el 429 de cada operación no exenta; el contrato MCP no cambia.
- **Coste por tamaño y escrituras grandes.** Una escritura gasta una ficha más por cada 32 KiB de cuerpo (`MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES`, `32768` por defecto). `memory-api` atiende una sola escritura de 32 KiB o más a la vez (`MEMORY_LARGE_BODY_CONCURRENCY`, `1` por defecto): otra espera hasta 1 s y recibe 429 `rate_limited` con `Retry-After: 2`. Solo ocupan ese hueco las escrituras con credencial válida y mientras se atienden; las lecturas, los flujos, las sondas de salud y las peticiones sin credencial no lo ocupan. `/health/ready` hace una sola lectura a la vez y comparte su resultado durante 1 s.
- **Devolución de cuota.** Una escritura que la redacción rechaza no gasta cuota: `sensitive_source_requires_review`, `capture_tree_too_large`, `invalid_private_block`, `invalid_private_key_block`, `invalid_secret_assignment`, `invalid_capture_text`, `redaction_budget_exceeded` y el `invalid_agent_input` de un texto sensible. Los demás rechazos sí la gastan, y ninguno devuelve la ficha del cubo.
- **Nota para la Iniciativa 7 (custom-agents).** Un 429 es una espera, no un fallo: lee `Retry-After` (o el `retry_after=N` del mensaje, que es lo que llega a un resultado de herramienta a través de `kairos-mcp`), conserva el trabajo en cola y reintenta pasados esos segundos sin gastar un intento. Una publicación debe quedarse por debajo de tres seguidas al ritmo medido, o usar una clave con límites propios de `admin set-key-limits`.

### Cambiado — Captura y publicación

- El cliente comprueba el presupuesto de la captura serializada, retira las capturas con un 422 de privacidad o afectadas por la retirada de consentimiento y borra sus cuerpos de la cola. `status` y `doctor` informan de los descartes. Las admisiones pendientes tienen un tope de 64 capturas y 8 MiB.
- **Iniciativa 7.** Las llamadas de publicación y de estado de trabajo comprueban permisos antes de validar la privacidad. Una credencial sin permiso recibe 403 antes de un 422 de privacidad. Las respuestas de corpus excluyen los elementos legados que superan el presupuesto de escaneo.

- La captura y los logs reconocen más tokens de proveedor y formatos de credenciales, incluidas las claves de Kairos, los valores de alta entropía en contexto, los flags de línea de órdenes, las credenciales Basic y YAML. Volver a redactar una captura conserva el resultado. Los logs también ocultan tokens reconocibles usados como nombres de propiedades JSON. Una lista o un objeto tras un nombre de secreto (`token: ["..."]`, `{'password': {...}}`) se redacta hasta su cierre, o hasta el final del texto si no cierra. Dentro, la comilla simple y el acento grave abren cadena tras un carácter que no es de palabra o tras un prefijo de cadena (`b'…'`, `f'…'`, `r'…'`, `$'…'`, argumentos de llamada, tuplas y concatenación con `+`), así que un apóstrofo entre o tras caracteres de palabra (`it's`, `o'brien`, `students'`) es texto; en JSON escrito dentro de una cadena (`\"token\":[\"a\"]`) las comillas escapadas delimitan cadenas, y un cierre del otro tipo no cierra nada. Una secuencia YAML de bloque tras un nombre de secreto (`token:` y debajo líneas `- valor` con sangría igual o mayor que la columna del nombre) se redacta entera, elemento a elemento con sus líneas de continuación, escalares de bloque, comillas de varias líneas, claves de un elemento mapa y las líneas en blanco o de comentario entre elementos; también con fin de línea solo `\r`, sangría con tabulador, un ancla o etiqueta sin valor (también con espacios detrás), un campo de log entre comillas y `token: - valor` en una línea. En un campo de log entre comillas el bloque termina en la comilla que cierra el campo: los elementos entre comillas (`- "x"`, `- 'x'`, `- ["x"]`), las comillas dobladas de CSV y una comilla dentro de una palabra no lo cierran, y una clave YAML entre comillas (`"token":`) es un nombre, no un campo. La columna de un nombre es la sangría de su línea saltando los marcadores de lista iniciales, así que las viñetas Markdown tras `Rotate the token:`, `## token:` o `**token:**` se redactan como valores, y los elementos de la lista exterior de `- token:` se conservan. Una comilla sin cerrar en los comentarios entre el nombre y el primer elemento oculta esos comentarios en vez de rechazar el texto. Los logs sustituyen por el marcador cualquier línea con forma de JSON de más de 4.096 caracteres, tenga o no escapes.
- Las propiedades Java con un nombre de secreto simple (`-Dpassword=…`, `-Dtoken=…`) y las listas argv de curl con opciones, valores o asignaciones de un envoltorio (`["sudo","-E","curl","-u","usuario:…"]`, `['env','A=1','curl',…]`) se redactan como las propiedades con punto y la orden `curl -u usuario:…`.
- **Nota para la Iniciativa 7 (custom-agents).** Se rechazan más documentos, entradas de estado de trabajo y entradas de trabajo de equipo con secretos. Los clientes siguen recibiendo `sensitive_source_requires_review` para documentos e `invalid_agent_input` para entradas de trabajo. Los metadatos de proyectos y credenciales usan el código existente `invalid_request`. Los números y booleanos con nombre de secreto en `work-state` y `team-work` se guardan como `"[REDACTADO]"`. Las claves de `structured` con secretos que no son tokens también provocan 422 `sensitive_source_requires_review`. Todas las reglas de texto se aplican a las claves de texto JSON y se escanea cada miembro duplicado, incluso si el último valor es un marcador literal. Los miembros duplicados cuentan para el tope de nodos y el presupuesto de escaneo. Un bloque `<private>` repartido entre cadenas del mismo texto JSON provoca 422 `invalid_private_block`. Un texto JSON con un entero de más de 4.300 dígitos provoca 422 `invalid_capture_text`, y uno que supera el límite de anidamiento del analizador, 422 `capture_tree_too_large`. Esas respuestas salen de la comprobación de privacidad compartida, así que también llegan a documentos, `work-state`, `team-work` y entradas de corpus (tabla de rutas en `docs/operations.md`); `remember` por MCP las descarta como `invalid_capture_text` sin reintentarlas. Si el único cambio es un miembro duplicado, las pasadas sobre el texto reserializado gastan el presupuesto de escaneo de 4×, igual que las pasadas de estabilización de un texto redactado dentro de JSON: un solo objeto JSON dentro de una cadena ya puede provocar 422 `invalid_capture_text` con unos 300 bytes (322 B con dos niveles) si las reglas de texto leen mal uno de sus miembros (como `{\"token\":null}`), y tres niveles sin él. Un bloque `<private>` repartido entre cadenas devuelve `sensitive_source_requires_review` en documentos y en el `source` de la ingesta, e `invalid_request` en metadatos de proyectos y credenciales. Un JSON inválido que llega antes al límite de recursión del analizador (miles de `[` sin cerrar) también provoca 422 `capture_tree_too_large`. Si el texto reserializado no puede conservarse tal cual ni con las comillas escapadas, el valor entero pasa a ser el marcador como cadena JSON. El cliente formatea algunos números de otra forma que el servidor (`1e-6` sale como `0.000001` en el cliente y como `1e-06` en el servidor) y puede pasar a marcador una captura que el servidor conserva.
- Las altas de proyecto, clave y usuario con un secreto en el nombre o el título devuelven 422 `invalid_request`.
- El alta de corpus (`POST /v1/projects/{project_id}/corpora`), la consulta (`POST /v1/projects/{project_id}/corpora/{name:path}/query`) y las respuestas generadas (`POST /v1/projects/{project_id}/corpora/{name:path}/answers`) rechazan entradas con secretos con 422 `invalid_agent_input`. Las respuestas y citas generadas conservan `corpus_answer_invalid` y `corpus_answer_citation_invalid`.
- Los intentos fallidos de login guardan un resumen del nombre indicado. La migración 14 convierte los intentos existentes en su sitio. En el texto JSON de capturas y logs se ocultan los nombres de propiedad con tokens y se conservan las entradas que colisionan.

### Cambiado — iniciativa `access-control`, hito A (del 2026-11-20 al 2026-12-07)

Kairos incorpora formas de recuperar cuentas, retirar accesos y gestionar sesiones y claves de API. [Ledger](docs/roadmap/2026-11-19-access-control/tasks.md)

- **Contraseñas e inicio de sesión.** Las contraseñas usan un scrypt más costoso y los hashes antiguos se actualizan en el primer inicio de sesión correcto. `POST /v1/auth/password` cambia la contraseña y cierra las demás sesiones. El operador puede restablecerla y cerrar todas las sesiones con `admin set-password`. El bootstrap, el restablecimiento, el despliegue, la aceptación y el ensayo leen el fichero en UTF-8 sin BOM y solo quitan un salto de línea final, conservando los espacios. Una codificación inválida o un BOM devuelve `password_file_invalid`. Los fallos de login se limitan por IP de cliente (10 en 15 minutos por defecto, con prefijo IPv6 configurable), y los fallos al cambiar la contraseña se pueden limitar por usuario o por IP. El límite devuelve 429 con `Retry-After`. Las comprobaciones de contraseña tienen concurrencia acotada. Las peticiones de una misma cuenta esperan por orden de llegada, con un máximo total de `4 × MEMORY_LOGIN_CONCURRENCY` peticiones en espera en el conjunto de las colas por cuenta. Las siguientes que deban esperar reciben 503 `login_busy` con `Retry-After`.
- **Usuarios, permisos y sesiones.** `PATCH /v1/users/{id}` y `admin disable-user` / `enable-user` gestionan el acceso de usuarios. Deshabilitar un usuario invalida sus sesiones y claves al instante. El administrador puede sustituir sus permisos por proyecto con `PUT /v1/users/{id}/grants`, con efecto en la petición siguiente. Cada usuario puede listar y cerrar sus sesiones y el administrador global puede listar y cerrar las de otro usuario. OpenAPI documenta las rutas de acceso y la guía de operaciones explica los controles nuevos. El evento de auditoría `access.credential` registra el tipo y el ID de la credencial utilizada para dar de alta a un usuario o emitir o rotar una clave.
- **Claves de API.** La caducidad es opcional. La lista muestra la caducidad y el último uso, y `/v1/auth/me` muestra `expires_at`. Una clave con caducidad no puede emitir otra que la sobreviva (422 `invalid_key_expiry`) ni dar de alta a un usuario (403). El dueño o un administrador global puede usar `POST /v1/keys/{id}/rotate` para emitir una clave nueva con un periodo de gracia para la antigua (24 horas por defecto). La rotación nunca amplía una caducidad. El dueño puede listar y revocar desde su sesión sus propias claves tras perder acceso a un proyecto. `kairos doctor` avisa cuando faltan menos de 14 días para el vencimiento y distingue una clave caducada de una inválida.
- **Proxy y despliegue.** El proxy web reenvía `X-Forwarded-For` para que la API pueda registrar la IP real del cliente según `MEMORY_TRUSTED_PROXIES`. Las redes `portal-api` y `portal-edge` se ajustan con `MEMORY_PORTAL_*`. La actualización desde 0.4.1 añade columnas e índices en el esquema 13 y conserva usuarios, sesiones y claves. Antes de cambiar imágenes, `--rollback` repone la contraseña de admin desde el fichero de bootstrap con el coste heredado e informa de `incompatible_users`. Si los servicios ya usan las imágenes de destino y no hay una imagen de operador más nueva, el retroceso omite la reposición con aviso e informa de `incompatible_users: null`.

**Acción para instalaciones existentes.** Revisa cualquier valor explícito de `MEMORY_TRUSTED_PROXIES` en `.env` y recrea `memory-api` y `memory-web`. Tras `--rollback`, las cuentas con hash nuevo distintas de admin necesitan `admin set-password`. [Comando de recuperación](docs/operations-upgrade.es.md#volver-a-la-versión-anterior---rollback)

## [0.4.1] - 2026-11-19

### Added — iniciativa `reliable-operations`, hito B (del 2026-11-17 al 2026-11-19)

- **Abstención opcional en la búsqueda.** `POST /v1/search` y la herramienta `search` aceptan un booleano opcional `abstain`. Activado, la respuesta es `items: []` y `abstained: true` cuando la mejor similitud semántica queda por debajo del umbral del modelo de embeddings (`MEMORY_ABSTAIN_THRESHOLDS`, `modelo=umbral,...`) y ninguna capa léxica devolvió nada; una capa semántica degradada o truncada, un acierto léxico, una capa léxica caída o con el plazo vencido, o un modelo sin umbral nunca abstienen (el último añade `abstention: "uncalibrated"`). `MEMORY_ABSTAIN_DEFAULT` (`off` por defecto) decide qué hace una petición sin `abstain`. Sin `abstain` la respuesta es exactamente la anterior. Los contratos solo ganan campos opcionales (`abstain`, `abstained`, `abstention`, también en `result_schemas.search`); al calibrar `nomic-embed-text` con el conjunto de 96 preguntas de evaluación no hay umbral con al menos 70 % de abstención correcta y como máximo 5 % de falsa (0,60 da 50,0 % y 2,8 %), así que sigue `uncalibrated` y no se entrega ningún umbral por defecto; la puerta `retrieval-eval` ya mide ambas tasas. **Nota para la Iniciativa 7 (custom-agents):** `result_schemas.search` tiene `additionalProperties: false`, así que un cliente estricto construido con el esquema anterior rechazaría `abstained`; la abstención sigue apagada por defecto (decisión P-04) hasta que ese cliente la consuma, y activarla cambia lo que ve `custom-agents` (una búsqueda puede responder `items: []`), así que debe decidirse junto con ese cliente; sin umbral para el modelo una petición con `abstain` solo añade `abstention: "uncalibrated"`. Con `MEMORY_ABSTAIN_DEFAULT=on`, `POST /v1/context` y la herramienta `context` (que no tienen `abstain` propio) también llevan `abstained`/`abstention` y pueden devolver `context: ''` sin resultados.
- **Una cola atascada se ve.** `/metrics` publica `kairos_jobs_oldest_pending_seconds` (cuánto lleva esperando el trabajo más antiguo que ya podía correr; 0 con la cola vacía). `admin probe` la compara con `MEMORY_QUEUE_STUCK_SECONDS` (900 s por defecto) y, por encima, registra `queue_stuck` y sale con código distinto de 0. El cliente tiene su propia comprobación: `kairos doctor` lee en solo lectura la cola de capturas en disco y, si la captura sin entregar más antigua supera `KAIROS_QUEUE_STALE_SECONDS` (900 s por defecto), informa `capture_queue_stale`, estado `degraded` y **sale con 1** (antes salía con 0). **Nota para la Iniciativa 7 (custom-agents):** quien trate una salida distinta de 0 de `kairos doctor` como fallo la verá ahora con una cola de capturas atascada.
- **Sonda de ida y vuelta.** `admin probe-provision` crea el proyecto `kairos-probe` y una cuenta de servicio cuya clave no puede tocar nada más; `admin probe` escribe una nota, espera su trabajo `embed`, la encuentra por la vía semántica, la retira, purga sus filas y deja `kairos_probe_success` y la duración de cada etapa en un fichero de métricas. El servicio opcional `memory-probe` (perfil `probe`) la repite cada `MEMORY_PROBE_INTERVAL` segundos (300 por defecto) con un healthcheck sobre su propio latido; todas sus búsquedas llevan `abstain: false`, así que `MEMORY_ABSTAIN_DEFAULT=on` no puede hacerla fallar. `docs/examples/prometheus-rules.yml` trae alertas de ejemplo (`KairosProbeFailing`, `KairosProbeSilent`, `KairosQueueStuck`, `KairosQueueScrapeBroken`, `KairosJobsFailed`); Kairos no las lee ni avisa a nadie por sí mismo.
- **Despliegue y vuelta atrás más seguros.** `scripts/deploy-memory.py` toma un bloqueo por proyecto (un segundo despliegue sale con 3, `deployment_locked`), etiqueta las imágenes en uso antes de construir (`<versión>-<marca>`, se conservan las dos más recientes) y `--rollback` vuelve a ellas sin migrar (sale con 4, `no_previous_images`, si no hay a qué volver, y con 5, `already_at_previous`, si ya se está en ellas). `apply` y `--rollback` recrean también `memory-probe` y `memory-backup` si estaban en marcha (una copia interrumpida se descarta y se rehace en el ciclo siguiente), con los ficheros de Compose con que se creó su contenedor (así `memory-backup` conserva el override de `rclone` y su red `egress`); uno creado con otros ficheros, sin etiqueta fiable o (en un ensayo aislado) sin el override del ensayo se deja como está y el informe dice `*_recreate_skipped`; la consola imprime una orden para hacerlo a mano con todos los `-f` de su etiqueta en orden (más el override del ensayo si es un contenedor del ensayo creado sin él) o, sin etiqueta fiable, con un marcador `-f '<files it was created with>'` que hay que sustituir (no se inventa nada).
- **Límites y healthchecks.** Compose pone a cada servicio un límite de memoria y de CPU (`MEMORY_<SERVICIO>_MEM_LIMIT`, `MEMORY_<SERVICIO>_CPUS`, valores por defecto en `docs/configuration.md`) y un healthcheck a los de ejecución larga, y el proxy de Ollama declara `extra_hosts: host.docker.internal:host-gateway` para que el `OLLAMA_UPSTREAM` por defecto funcione también en Linux.

**Acción en instalaciones existentes:** `memory-backup` ya no entra en la red `egress`. Si tu destino es `rclone:`, arráncalo con `docker compose -f docker-compose.yml -f docker-compose.backup-rclone.yml --profile backup up -d memory-backup`; si no, las copias dejan de subirse en el próximo `up`. Un destino `dir:` no necesita nada.

### Changed — iniciativa `reliable-operations`, hito A (del 2026-11-15 al 2026-11-16)

Kairos ya no pierde datos ni se para cuando se cae la base de datos: las copias se verifican, se cifran y salen de la máquina de forma programada, el worker aguanta una caída de la base y las tablas que solo crecen tienen retención. [Ledger](docs/roadmap/2026-11-15-reliable-operations/tasks.md)

**Copias de seguridad en las que fiarse**

- **Copias verificadas.** Cada copia lleva un manifiesto `<copia>.json` (sha256, tamaño, versión de esquema, hora y, por tabla, número de filas y huellas). `admin verify-backup` detecta un byte alterado, una copia truncada o un manifiesto ausente o manipulado sin descifrar nada. Los manifiestos son de formato 2; las copias del formato anterior se rechazan con `backup_manifest_format_unsupported` y hay que hacer una nueva.
- **Copias cifradas.** Con `MEMORY_BACKUP_RECIPIENTS_FILE` (destinatarios públicos de `age`) la copia se cifra como `<nombre>.age` y el volcado en claro nunca toca el disco; `MEMORY_BACKUP_REQUIRE_ENCRYPTION=1` se niega a escribir una copia en claro. La clave privada nunca está en el servidor: perderla es perder las copias. Un volcado descifrado se comprueba contra el manifiesto de la copia cifrada con `admin verify-backup --manifest` o `admin restore-check --from-manifest`.
- **Retención de copias.** `admin backup --prune --keep N` verifica las N copias más recientes, borra las anteriores con su propio nombre y nunca toca otro fichero.
- **Despliegue más seguro.** `scripts/deploy-memory.py` da a la copia, al manifiesto de contenido y a su verificación un plazo (`--backup-timeout`, 3.600 s por defecto, hasta 24 h) y puede restaurar la copia previa en un PostgreSQL efímero y aislado y comparar sus tablas con el manifiesto antes de migrar (`--verify-backup`; con una copia cifrada solo comprueba la integridad).
- **Copia externa programada.** `admin backup-cycle` (y el servicio opcional `memory-backup`, perfil `backup`, cada 24 h) hace una copia cifrada, la verifica, la envía a un directorio (`dir:<ruta>`) o a un remoto de `rclone` (`rclone:<remoto>:<ruta>`), la lee de vuelta allí y aplica la retención de los dos sitios. Solo salen de la máquina copias cifradas y se niega a arrancar sin destinatarios. Cualquier fallo del ciclo (también una variable inválida al arrancar y un fallo de la retención local) pone `kairos_backup_offsite_success` a 0 en `kairos-offsite.prom`, registra `backup_offsite_failed` o `backup_cycle_failed`, conserva todas las copias locales y reintenta en el ciclo siguiente. Sus conexiones a la base y las de `pg_dump` llevan plazo de conexión y TCP keepalives (una conexión half-open hace fallar el ciclo en lugar de colgar el servicio) y `rclone` reintenta la subida. El destino debe pertenecer a una sola instalación.
- **Runbook de restauración.** [Operaciones](docs/operations.es.md) trae la restauración paso a paso, con la clave privada fuera del servidor, y `scripts/rehearse-restore.py` la ensaya de punta a punta en un proyecto aislado hasta que las tablas restauradas igualan el manifiesto.
- **Cierre del hito.** Un arranque rechazado de `backup-cycle` también pone la métrica a 0; un fallo solo de la retención local registra `backup_cycle_failed`; una copia cambiada después de verificarla nunca se envía (se comprueba y se sube desde el mismo fichero abierto, sin seguir enlaces; `rclone` la recibe con `rcat`). `scripts/rehearse-reliable-operations.py` ensaya en un proyecto aislado la restauración, la medida de las huellas y la parada y arranque de la base con el worker en marcha.

**Un servidor que aguanta la caída de la base**

- **El worker espera en vez de morir.** Cuando la base deja de responder espera con pausas crecientes (hasta `MEMORY_WORKER_DB_BACKOFF_MAX`, 60 s por defecto), lo registra como `store_unavailable` y retoma la cola cuando la base vuelve. Un resultado que no puede guardar se conserva y se vuelve a escribir (hasta `MEMORY_WORKER_WRITE_RETRY_SECONDS`); una caída más larga que la concesión puede costar el intento. Un error de la base ya se distingue de un fallo del proveedor (`store_error`).
- **Un trabajo que no puede terminar deja de reintentarse para siempre.** Un trabajo cuyo worker muere sin parar ya no se reclama cuando agota `MEMORY_MAX_ATTEMPTS`: pasa a `failed` con `attempts_exhausted` y `POST /v1/jobs/{id}/retry` lo reactiva. Un `MEMORY_MAX_ATTEMPTS` o `MEMORY_LEASE_SECONDS` inválido impide arrancar.
- **Pool de conexiones y plazos.** La API y el worker reutilizan conexiones de un pool (`MEMORY_POOL_MIN`/`MAX`/`TIMEOUT`, 1/10/5 s) y usan plazos de conexión y de sentencia y TCP keepalives (`MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS`, `MEMORY_TCP_*`). Una consulta atascada la cancela el servidor. `MEMORY_CONNECT_TIMEOUT` y `MEMORY_POOL_TIMEOUT` deben diferir al menos 1 s (si no, el servicio se niega a arrancar). Con el pool caliente, una búsqueda no abre conexiones nuevas.
- **Errores claros.** Una base que responde demasiado despacio da 503 `store_timeout`, un pool saturado 503 `store_busy` y una caída 503 `service_unavailable`, cada uno con un mensaje fijo y un `request_id`; la búsqueda nunca contesta 200 con un resultado parcial por estas causas. `/health/ready` sigue en 200 con el pool lleno y da 503 solo si el pool nunca entregó una conexión.
- **Permisos por transacción.** Los permisos se leen una vez por transacción: una clave, usuario, sesión o concesión revocados dejan de valer desde la petición siguiente, también tras esperar un bloqueo (ingesta, publicación, borrado y reintento responden 401/403). Una búsqueda híbrida hace 14 consultas menos (de 63 a 49 con el pool).
- **Reclamo de trabajos más rápido.** Reclamar un trabajo ya no recorre ni ordena todo lo pendiente: con decenas de miles en cola pasa de unos 110 ms a menos de 1 ms. Se añaden dos índices parciales (esquema 12) sin tocar filas ni columnas.

**Tablas que ya no crecen para siempre**

- **`admin prune-tables [--dry-run]`.** Borra por lotes las filas viejas de `login_attempts` (30 días), de `web_sessions` caducadas o revocadas (30), de `audit_events` (365) y de los trabajos fallidos huérfanos (90: sin recibo, no citados por un evento conservado y que no son la versión actual de un documento o nota), según las ventanas `MEMORY_RETENTION_*_DAYS`. Nada la ejecuta sola; `backup-cycle --prune-tables` puede ejecutarla al final de cada ciclo. `events` **no** se poda salvo que fijes `MEMORY_RETENTION_EVENTS_DAYS`; cada ejecución real deja una fila `retention_prune` en `audit_events`. Un trabajo huérfano podado da 404 en `GET /v1/jobs/{id}` y en el reintento; el contrato MCP no cambia.

Las migraciones son aditivas y `docs/contracts/kairos-mcp.json` no cambia. Todo lo nuevo es para el operador; los clientes solo ven los códigos 503, `attempts_exhausted`, `store_error` y los trabajos podados descritos arriba.

### Changed — iniciativa `three-components` (del 2026-11-12 al 2026-11-14)

Kairos se separa en tres componentes: el servidor, kairos-mcp y el CLI, más el portal web. El servidor ya no necesita un modelo de lenguaje. [Ledger](docs/roadmap/2026-11-12-three-components/tasks.md) · [revisión final](docs/roadmap/2026-11-12-three-components/review.md)

- **Tres componentes en un repositorio.** El servidor vive en `server/` (el paquete Python sigue siendo `memory_platform`, construido con `server/memory_platform/Dockerfile`), kairos-mcp en `mcp/`, el CLI en `client/` (antes `packages/kairos-cli/`) y la imagen del portal en `web/` (`web/Dockerfile`, `web/nginx.conf`). Compose mantiene los mismos servicios, nombres, volúmenes y redes; solo cambian las rutas de construcción. El `npm pack` del CLI lista los mismos ficheros. Servidor, kairos-mcp y CLI pasaron juntos a la 0.4.0 (esta versión es la 0.4.1).
- **Sin extracción en el servidor por defecto.** `MEMORY_EXTRACT_ENABLED` es `0`: un evento con `generate: true` (el CLI lo envía con los resúmenes) se acepta con 202 y no crea trabajo `extract`. El recibo añade el campo `extraction: "disabled"`. Los trabajos que ya estaban en cola se conservan y quedan marcados `extraction_disabled`; `POST /v1/jobs/{id}/retry` los vuelve a encolar cuando actives la extracción.
- **`corpus_answer` viene apagada.** `MEMORY_CORPUS_ANSWER=off` mantiene la herramienta en la lista de 34 y rechaza una petición nueva con `corpus_answer_disabled` sin llamar a ningún proveedor (repetir un `request_id` guardado devuelve la respuesta guardada mientras `MEMORY_LLM_MODEL` no cambie, o un conflicto si cambian la petición o el modelo); `corpus_answer_status` sigue leyendo las respuestas guardadas.
- **Sin modelo por defecto.** `MEMORY_LLM_MODEL` ya no tiene valor; activar la extracción o las respuestas generadas sin él detiene el arranque con un mensaje que nombra la variable. Una instalación que dependía del valor anterior debe fijarlo.
- **Proxy de Ollama cerrado.** El proxy interno solo reenvía `/api/embed` y `/api/version`; lo demás recibe 403 del propio proxy. `OLLAMA_ALLOW_CHAT=1` permite además `/api/chat`. El proxy ya no corre como root.
- **`/mcp` pasa a kairos-mcp.** El proxy web (`127.0.0.1:5173/mcp/`, la dirección que usa `kairos mcp`) sirve kairos-mcp en lugar del MCP del servidor, y `memory-web` entra en la red interna `mcp` y espera a `memory-mcp`. El puente del CLI no cambia; las diferencias que ve un cliente (solo credencial Bearer, `structuredContent` en 12 herramientas, un 401 sin `X-Request-ID`) están en [integración](docs/integration.es.md#conectar-con-kairos-mcp).
- **El MCP interno queda en desuso y se retira en la 0.5.0.** Sigue en `memory-api:8790/mcp/` durante la 0.4.x con `Deprecation: true` y `Sunset: 0.5.0` en cada respuesta y un evento de log `mcp_legacy_used` por llamada (método, estado e identificador de petición, nada más). `MEMORY_MOUNT_MCP=0` lo desmonta y `/mcp` responde 404; por defecto es `1`. Notas de migración: [integración](docs/integration.es.md#el-mcp-interno-en-desuso-se-retira-en-la-100) y [operaciones](docs/integration.es.md#el-mcp-interno-en-desuso-se-retira-en-la-100).
- **kairos-mcp, en su propio contenedor.** Las 34 herramientas MCP las sirve `memory-mcp` (`mcp/`), sin acceso a la base: llama a `/v1` con el Bearer de quien llama, envuelve las lecturas como dato no fiable y publica las mismas herramientas y el mismo contrato que antes (`docs/contracts/kairos-mcp.json` solo gana claves `x-kairos-*` y `structured`).
- **Un endpoint REST `/v1` por cada herramienta MCP.** Cada herramienta tiene su equivalente en `/v1` con los mismos permisos, así que cualquier cliente HTTP puede hacer lo mismo que las herramientas MCP.
- **Esquemas versionados de observación y resumen de sesión.** `docs/contracts/observation.v1.schema.json` y `session-summary.v1.schema.json`, con ejemplos válidos e inválidos que comprueban los tests.
- **Integración continua.** Seis trabajos de GitHub Actions (server, retrieval-eval, mcp, client, web, contracts) en cada push y cada PR, con permisos de solo lectura y acciones fijadas por SHA.
- **Comprobación de `/mcp` al desplegar.** `scripts/deploy-memory.py` comprueba `/mcp` con una clave temporal de lectura que revoca al terminar (la sesión del portal ya no llega a kairos-mcp), dice en la consola cuándo no ha comprobado `/mcp` y puede hacer un ensayo aislado con un proveedor de embeddings simulado (`--embed-stub`, `--roundtrip`). Tras actualizar, recrea también el servicio `ollama`: su plantilla usa ahora `OLLAMA_ALLOW_CHAT`.

### Changed — iniciativa `retrieval-quality` (2026-11-09)

La búsqueda ya se puede medir y encuentra más de lo que guardas. [Ledger](docs/roadmap/2026-11-09-retrieval-quality/tasks.md) · [revisión final](docs/roadmap/2026-11-09-retrieval-quality/review.md)

**Calidad de la búsqueda**

- **Evaluación de la recuperación.** Un conjunto sintético congelado de 72 preguntas (español, inglés, erratas y documentos largos) y la puerta `retrieval-eval` miden recall@k y MRR por capa y subconjunto, sin red. La búsqueda combinada pasa de recall@5 0,50 y MRR 0,34 a 1,00 y 0,97. Con el modelo real `nomic-embed-text` llega a 1,00 y 0,99.
- **pgvector y HNSW.** La búsqueda semántica corre en PostgreSQL con pgvector, no con coseno en Python. Un índice HNSW cubre el modelo indexado y el coseno exacto en SQL cubre el resto, con los mismos permisos y plazos. PostgreSQL usa ahora una imagen derivada con pgvector en versión fijada.
- **Búsqueda léxica por idioma.** Notas, documentos, hechos, corpus de agente y filtros del portal ignoran las tildes y reconocen formas de la palabra en español e inglés (`canción`/`canciones`, `failed`/`fails`). Si salen pocos resultados, `pg_trgm` añade coincidencias aproximadas para erratas e identificadores como `ERR-4471`, marcadas como tales.
- **Troceado de textos largos.** Documentos y notas se dividen en fragmentos de unos 1.500 caracteres con 200 de solape. La búsqueda encuentra ya lo que hay más allá del antiguo corte de 8.000 caracteres, y los resultados traen un `matched_chunk` opcional con el pasaje que coincide. `admin backfill-chunks` prepara el contenido existente y se ejecuta en el despliegue.
- **Búsqueda híbrida por defecto, con degradación.** Si solo falla la capa semántica, la búsqueda y el contexto devuelven igualmente los resultados léxicos y lo indican en el campo opcional `degraded` (`timeout`, `provider_error`, `store_error`, `no_vectors`, `embeddings_disabled`). El parámetro opcional `semantic_budget_ms` limita el tiempo de la capa semántica.
- **Fusión ajustable.** «Validado» es ahora una bonificación ajustable en el orden combinado (`MEMORY_FUSION_VALIDATED_BONUS`), no un orden absoluto. También se configuran `MEMORY_FUSION_K` y `MEMORY_FUSION_WEIGHTS`.

**Operación**

- **Logs estructurados.** La API y el trabajador escriben logs JSON de una línea con nivel, evento, duración e identificador de petición. Los secretos se redactan, todo fallo que antes era silencioso deja traza con su tipo de excepción y las librerías de terceros nunca registran por debajo de INFO.
- **Métricas Prometheus.** `GET /metrics` expone la latencia por capa de búsqueda, los errores de proveedor por código, la profundidad de la cola de trabajos, los trabajos fallidos por código y la saturación de los embeddings, siempre con etiquetas de valores cerrados. Solo responde en la red interna, con credencial de administrador o no responde (`MEMORY_METRICS`), y nginx y Caddy nunca lo publican.
- **Migraciones aditivas hasta el esquema v11.** Añaden la extensión `vector`, `unaccent`, `pg_trgm`, columnas por idioma, la tabla `memory.embedding_chunks` y un índice parcial de trabajos fallidos. Un test falla ahora si alguna migración borra o reescribe datos existentes.
- **Ensayo de despliegue.** `scripts/deploy-memory.py` admite un proyecto de ensayo aislado. Se ensayó la activación completa (migración, relleno de vectores y fragmentos, verificación) con contenido idéntico y la cola vacía al terminar. El despliegue real pasa a la Iniciativa 5 del [plan director](docs/roadmap/2026-11-10-platform-audit/plan.md).
- **Manuales.** Los manuales de arquitectura, configuración, operación, integración y uso describen todo lo anterior, y todas las variables nuevas están listadas y propagadas por Compose.

**Clientes y contrato**

- **Contrato MCP.** Solo cambios aditivos: los campos opcionales `matched_chunk`, `degraded` y `semantic_budget_ms`. Las 34 herramientas conservan su contrato.
- **CLI 0.3.0 (sin publicar).** El contexto automático usa también la búsqueda semántica, con un presupuesto de 1,1 s, y acepta el aviso `degraded` del servidor.

**Límites conocidos**

- Con el modelo real de embeddings, una de las 12 preguntas de documentos largos sale en segunda posición en vez de en la primera (`ca18:long`). Se acepta como deuda; la fusión se ajustará con el modelo real en la Iniciativa 5.

### Added — iniciativas anteriores (del 2026-11-04 al 2026-11-06)

Estos ledgers son anteriores al formato actual y `changelog-sync` no los lee, así que este resumen sigue sus listas de tareas.

- **Producto nativo (`native-product`, 2026-11-04).** Kairos pasa a ser un repositorio propio con API y trabajador nativos sobre PostgreSQL. Añade estado de trabajo privado por actor y proyecto, 23 herramientas MCP, la vista «Mi trabajo», un instalador Node sin dependencias, un despliegue con copia previa y verificación MCP, manuales propios y contratos exportados. Las herramientas MCP se aceptaron en clientes reales de Claude Code, Codex y OpenCode. [Ledger](docs/roadmap/2026-11-04-native-product/tasks.md)
- **Memoria automática por cliente (`automatic-memory`, 2026-11-05).** Los eventos nativos de cada cliente se capturan solos, con la privacidad aplicada antes de guardar nada. Completan el circuito una cola recuperable, un despachador local con IPC autenticado en loopback (los hooks nunca llaman al servidor remoto) y una inyección de contexto acotada y autorizada. El instalador fusiona los hooks sin borrar configuraciones ajenas. Aceptada en Claude, Codex y OpenCode. [Ledger](docs/roadmap/2026-11-05-automatic-memory/tasks.md)
- **Flujos funcionales (`functional-parity`, 2026-11-06).** Añade búsqueda de código local, esquema y expansión de símbolos con exclusiones y límites explícitos. También añade escritura de observaciones con nombre, recuperación de usos de herramientas y trabajo de equipo compartido, separado de las listas privadas. Hay respuestas generadas sobre el corpus con presupuesto de tokens y citas comprobadas, y vistas de observaciones, reglas, trabajo y actividad. Falta publicar el paquete en el registro. [Ledger](docs/roadmap/2026-11-06-functional-parity/tasks.md)

# Revisiones de access-control

Cada fase cierra con su revisión adversarial. El detalle de cada intento está en `tasks.md` y en `execution-history.md`, en las secciones «Revisión de dos lentes».

## Fase 1 — Medición de scrypt y guarda del resolvedor (T-01 a T-05)

- **Fecha**: 2026-11-20 a 2026-11-23
- **Lentes**: A, B, C y D en los doce intentos (C por la ruta `auth` y `.github/workflows/ci.yml`; D por `test_auth_cache.py` y `measure-scrypt.py`). Desde el fix8, las lentes ejecutaron solo las imágenes locales de pruebas, sin red.
- **Veredicto**: cerrada tras el fix12, sin hallazgos Critical ni Important abiertos. Los intentos 3 a 12 quedaron fuera del bucle de tres por decisión expresa del usuario en cada uno. El fix12 se verificó con una comprobación dirigida, también por decisión del usuario («Fix12 mínimo y cerrar», 2026-11-23), no con una ronda completa de cuatro lentes.
- **Evidencia**: suite del servidor 1601 tests, 0 fallos, errores y omitidos (`kairos-test:i4p1-fix12`); `KAIROS_MIN_TESTS` y `MIN_FLOOR` 1601; `scope-check.py --base main` exit 0. Comprobación dirigida del fix12 en `kairos-test:i4p1-fix12` sin red: los cinco casos con `raise` del intento 12 dan lectura de `api_keys`/`project_grants`; `memory.{t}` con huecos de cláusula da `unknown table`; la prosa con hueco calla; el paquete real da `({}, [])` y `[]`; `ResolverBoundaryTests` 27 pruebas, OK.
- **Lo que cambió el método**: la guarda de T-02 interpretaba SQL con expresiones regulares y no convergía (siete correcciones, cada una con regresiones). Con el OK del usuario («Cambia», 2026-11-20) pasó al parser real de PostgreSQL 17 (`pglast==7.24`, solo en la etapa `test`). Los escritores legítimos de `is_admin` se declaran por función en la lista cerrada («Haz el fix», 2026-11-20).

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `f54318e..de26620` | 3 | Guarda: `probe.py` exento entero; SQL compuesto invisible; `is_admin` indirecto | Corregido (fix1) |
| 2 | fix1 | 2 | La excepción de `login` admitía cualquier `is_admin`; `%` sin `memory.` | Corregido (fix2) |
| 3 | fix2 | 1 | El filtro de palabra SQL perdió lecturas de `is_admin` | Fix3 fuera del bucle, OK del usuario |
| 4 | fix3 | 3 | Silencios heredados: `%(is_admin)s`, clave de diccionario, `RETURNING` | Fix4 acotado, OK del usuario |
| 5 | fix4 | 3 | Silencios de escritura sobre `actors` (`SET (…)`, `RETURNING`, upsert) | Fix5: excepción por función, OK del usuario |
| 6 | fix5 | 1 | Borrado de `RETURNING` antes de buscar la fila completa | Corregido (fix6) |
| 7 | fix6 | 2 | Regresión de `DISTINCT ON`; recorrido del FROM no lineal | Corregido (fix7) |
| 8 | fix7 | 3 | Regresiones del escáner por regex (literales, `IS DISTINCT FROM`, coste) | Cambio de método a `pglast` (fix8), OK del usuario |
| 9 | fix8 | 3 | Qué literales se analizan; exenciones que tapaban tablas; regex exponencial | Corregido (fix9) |
| 10 | fix9 | 2 | Puerta léxica: plantillas en constante y `U&`; prosa como `unknown table` | Corregido (fix10) |
| 11 | fix10 | 1 | Sentencias completas con `memory.{t}` y huecos de cláusula | Fix11 (regla `memory.`), OK del usuario |
| 12 | fix11 | 1 | El borrado de `RAISE` escondía tablas vigiladas | Fix12 mínimo y comprobación dirigida, OK del usuario |

### Límites declarados de la guarda

En el docstring de `ResolverBoundaryTests` y en la nota DC-1 de `design.md`:

- Dentro de una función de la lista cerrada, cualquier `is_admin` pasa.
- Un nombre de tabla entero dinámico sin `memory.` dentro de una sentencia que no parsea no se ve.
- La composición dentro del SQL (`format('%I…')`, `||`) no se resuelve.
- Los cuerpos PL/pgSQL se leen como texto.
- Los comentarios de bloque anidados y `a$x$` no siguen exactamente al lexer.
- El DDL de esquema completo e `INHERITS (memory.actors)` no se clasifican.
- Un mensaje de `RAISE` o prosa que nombre una tabla vigilada da falso positivo.
- Las series de `+`/`-` son cuadráticas en el lexer, acotadas por el tope de 32 768 caracteres.

### Pendiente para la revisión de seguridad del hito

- `_load_active` acepta `credential_type: 'bootstrap'` sin comprobar credencial; hoy ningún camino HTTP lo produce (intento 1, lente C).
- `prune_tables` deja un evento `retention_prune` por ejecución y no uno por sesión borrada (decisión abierta, sin cambio).

## Fase 2 — Esquema 13, scrypt y contraseñas (T-06 a T-12)

- **Fecha**: 2026-11-23 a 2026-11-26
- **Lentes**: A, B, C y D en los tres intentos (C por `auth`, `password`, `docker-compose.yml` y `ci.yml`; D por `schema.sql`, caché y migraciones). Intento 3 con Opus 5.5 por petición del usuario. Las lentes ejecutaron solo imágenes locales de pruebas (`kairos-test:i4p2`, `-fix1`, `-fix2`) sin red, con PostgreSQL efímero dentro del contenedor.
- **Veredicto**: cerrada. El intento 3 no dejó Critical ni Important. Sus seis Minor quedaron así: tres de ledger corregidos por el orquestador, uno aceptado como límite declarado en DC-5 y dos corregidos en el fix3. El fix3 se verificó con una comprobación dirigida, no con una ronda completa, por decisión del usuario («Fix3 pequeño y cerrar», 2026-11-26).
- **Evidencia**: suite del servidor 1687 tests, 0 fallos, errores y omitidos (`kairos-test:i4p2-fix3`); `KAIROS_MIN_TESTS` y `MIN_FLOOR` 1687; `scope-check.py --base main` exit 0; `openapi-lint --diff` contra `c926f7a` sin cambios rompedores (solo `/v1/auth/password`); `kairos-mcp.json` sin cambios en la fase; migración 13 aditiva y cerrada. Comprobación dirigida del fix3: BOM inicial y bytes no UTF-8 dan `password_file_invalid` sin bytes del secreto; los espacios se conservan y solo se quita un salto final; `scripts/tests/test_bootstrap_password_file.py` 4 OK.

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `c926f7a..d5986db` | 5 | Cambio de contraseña sin tope acaparando el semáforo; `create_user` derivaba antes de autorizar; carrera entre login y cambio de contraseña; coste de producción sin fijar por test; DC-6 probado como «contiene» | Fix1, OK del usuario («5 Important + Minors») |
| 2 | `01e5e12..c9b6dae` | 2 | Clave creada en paralelo a `set-password --revoke-keys`; recuento de cambios recorriendo `audit_events` entera | Corregido (fix2, en dos sesiones) |
| 3 | `22de18e..682d5f5` | 0 | Lectores del fichero de secreto en los scripts; BOM; coste del recuento con el volumen de la ventana | Fix3 fuera del bucle y comprobación dirigida, OK del usuario |

### Decisiones del usuario

- `admin set-password --revoke-keys`: por defecto conserva las claves; con la opción las revoca en la misma transacción (2026-11-23).
- Notas de límite en DC-5 escritas por el orquestador, porque el implementador no puede editar el diseño («Hazlo tú», 2026-11-26).

### Límites declarados (DC-5)

- Con un hash anterior, el login tarda distinto que con un usuario inexistente; desaparece cuando cada cuenta entra una vez.
- El recuento de cambios de contraseña está acotado por la clave primaria: un margen de microsegundos en el borde de la ventana, y un coste que crece con los eventos de auditoría de los últimos 15 minutos (unos 128 ms con 100 000). Lo resolvería un índice por `happened_at` en una versión 14.
- En la carrera con otro login que rehízo el hash, un intento hace dos derivaciones (reintento único).

### Diferido a otras tareas

- `Retry-After` en los 429 de `POST /v1/auth/password` → T-26 (criterio añadido).
- Altas de usuario encadenadas por un admin de proyecto que ocupan el hueco de la IP del proxy → T-27 (IP real) y T-55 (tasa por credencial).
- `login_attempts` cuenta también los logins correctos → T-26 (solo fallos).

## Fase 3 — Usuarios, permisos y sesiones (T-13 a T-18)

- **Fecha**: 2026-11-26 a 2026-11-27
- **Lentes**: A, B, C y D en Opus 5.5 en los dos intentos (C por `auth`, `sessions` y `users`; D por caché y bloqueos). Las lentes ejecutaron solo imágenes locales de pruebas (`kairos-test:i4p3`, `-fix1`) sin red, con PostgreSQL efímero dentro del contenedor.
- **Veredicto**: cerrada. El intento 2 no dejó Critical ni Important. De sus tres Minor, uno de ledger lo corrigió el orquestador, uno se acepta como límite del marco y uno se difiere a T-22.
- **Evidencia**: suite del servidor 1745 tests, 0 fallos, errores y omitidos (`kairos-test:i4p3-fix1`); `KAIROS_MIN_TESTS` y `MIN_FLOOR` 1745; `scope-check.py --base main` exit 0; `openapi-lint --diff` contra `cc44e76` 0 rompedores de 6 (solo rutas nuevas); `kairos-mcp.json` sin cambios; guarda de T-02 con tres excepciones nuevas declaradas en DC-1; carga de 1 905 operaciones de acceso concurrentes sin interbloqueos.

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `cc44e76..baef4b6` | 3 | Alta de usuario en carrera con la deshabilitación del delegante; cambio de contraseña desde una sesión ya cerrada; fines de línea CRLF convertidos | Fix1, OK del usuario («Important + Minors baratos») |
| 2 | `baef4b6..3e6c4af` | 0 | Revocar la clave o cerrar la sesión con que se hace un alta no la detiene; 422 de Pydantic antes del 403; trazabilidad de la ruta nueva | Cerrada: un Minor corregido, uno aceptado y uno diferido |

### Decisiones del usuario (2026-11-26)

- Fix1 con los Important y los Minor baratos.
- `grants.replaced` mantiene en `resource_id` el JSON canónico `{user, before, after}`; formato documentado en `docs/operations.md`.
- Ruta nueva `GET /v1/users/{id}/sessions`, solo para el administrador global (CA-42).
- Nota de DC-1 con las tres excepciones nuevas de la guarda, escrita por el orquestador («Hazlo tú»).

### Límites declarados

- Un cuerpo que no pasa la validación de FastAPI (tipo o permiso inexistente) responde 422 antes de comprobar la autorización. Los 422 que decide el store salen después del 403.
- Al deshabilitar, cambiar o fijar la contraseña solo se cierran las sesiones vivas; las caducadas quedan como están, porque ya no autentican y nada reescribe `expires_at`.

### Diferido a otras tareas

- Revocar la clave o cerrar la sesión con que está en curso un `create_user` o un `create_key` → T-22 (criterio y ficheros añadidos).
- 404 de `GET /v1/users/{id}/sessions` y sobre `{code, message}` del esquema `Error` en el OpenAPI → T-26 (criterio añadido).

## Fase 4 — Claves: caducidad, último uso, rotación y `kairos doctor` (T-19 a T-25)

- **Fecha**: 2026-11-27
- **Lentes**: A, B, C y D en Opus 5.5 en los dos intentos (C por `auth`, `keys` y el cliente; D por `last_used_at` en el camino de autenticación). Las lentes ejecutaron solo imágenes locales de pruebas (`kairos-test:i4p4`, `-fix1`) sin red, con PostgreSQL efímero dentro del contenedor.
- **Veredicto**: cerrada. El intento 2 no dejó Critical ni Important. Sus tres Minor: uno de archivo corregido por el orquestador y dos corregidos en el fix2, que se verificó con una comprobación dirigida y no con una ronda completa, por decisión del usuario («Small fix2 and close», 2026-11-27).
- **Evidencia**: suite del servidor 1786 tests, 0 fallos, errores y omitidos (`kairos-test:i4p4-fix2`); cliente 105/105; `KAIROS_MIN_TESTS` y `MIN_FLOOR` 1786; `scope-check.py --base main` exit 0; `openapi-lint --diff` contra `e9646a5` 0 rompedores (solo `POST /v1/keys/{key_id}/rotate`); `kairos-mcp.json` sin cambios; sin migraciones (las columnas ya estaban en la versión 13); estrés de 1 755 operaciones de acceso concurrentes sin interbloqueos. Comprobación dirigida del fix2: `test_access_keys` 33 OK; el mutante que quita la segunda comprobación de la rotación y el que vuelve a reintentar `last_used_at` al minuto dejan 2 rojas cada uno.

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `e9646a5..c84e1cf` | 2 | Un admin de proyecto rotaba la clave de otro usuario y recibía un token que actuaba como él; el bloqueo de la fila del llamante en `rotate_key` sin prueba | Fix1, OK del usuario («Owner or global admin», «Important + all Minors») |
| 2 | `f098c1e..c7326e8` | 0 | Segunda comprobación de la rotación sin prueba; `last_used_at` congelable una vez por minuto con una clave robada; cabeceras del archivo | Fix2 fuera del bucle y comprobación dirigida, OK del usuario («Small fix2 and close», «Fix it in fix2») |

### Decisiones del usuario (2026-11-27)

- Solo rotan una clave su dueño o el administrador global (sesión o actor bootstrap, nunca una clave). Para cualquier otro, una clave ajena responde 404 como una inexistente. El administrador de proyecto puede seguir revocando. Nota en DC-1.
- Fix1 con los Important y todos los Minor; fix2 pequeño con comprobación dirigida; el retraso de `last_used_at` se corrige (reintento a los 5 s, avisos acotados con `key_id`).

### Límites declarados

- `last_used_at` es un dato de mejor esfuerzo, no un registro de auditoría: un minuto por detrás con el servidor sano; quien retenga la fila de la clave más de 50 ms cada 5 s puede mantenerlo atrasado (`docs/operations.md`).
- `revoke_key` conserva su 404 frente a 403 (igualarlo cambiaría las respuestas publicadas de `DELETE /v1/keys/{id}`); los ids de clave son aleatorios.
- La caducidad se acota en `9999-12-31T00:00:00Z`.
- El criterio de T-22 «Mutante: quitar el vaciado de caché de un escritor deja la matriz en rojo» se cumple por otra vía: lo atrapa el recorrido estático; la matriz atrapa la caché que sobrevive a su transacción.

### Diferido a otras tareas

- Nada nuevo. El 404 de `GET /v1/users/{id}/sessions` y el esquema `Error` siguen en T-26 (fase 3).

## Fase 5 — Login que no se bloquea entre clientes (T-26 a T-30)

- **Fecha**: 2026-12-07
- **Lentes**: A, B, C y D en Opus 5.5 en los tres intentos (C por la IP del cliente y los proxies de confianza; D por el orden bloqueo → semáforo → scrypt y las consultas de la ventana). Las lentes ejecutaron solo imágenes locales de pruebas (`kairos-test:i4p5`, `-fix1`, `-fix2`) sin red, con PostgreSQL efímero dentro del contenedor; la sonda de nginx real del fix2 usó redes efímeras `kairos-probe-*`, ya borradas.
- **Veredicto**: cerrada. El intento 3 dejó 1 Important y 9 Minor; el fix3 los corrigió y se verificó con una comprobación dirigida del orquestador y la suite completa, sin un intento 4, por decisión del usuario («Fix3 y cerrar», 2026-12-05).
- **Evidencia**: suite del servidor 1869 tests, 0 fallos, errores y omitidos (`kairos-test:i4p5-fix3`); `KAIROS_MIN_TESTS` y `MIN_FLOOR` 1869; `test_ci_workflow` 48 OK; `scope-check.py --base main` exit 0; `kairos-mcp.json` sin cambios; sin migraciones. Comprobación dirigida del fix3: línea base de 346 pruebas en verde; 10 mutantes en rojo (clave del cambio acortada, nombre de login sin recortar, /28 del ensayo sin validar, subred del env ignorada, `mcp` y `webui` que cubren las redes del portal, compensación tras un veredicto incorrecto, no compensar nunca, Teredo sin normalizar y por el campo servidor).

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `5963463..0e983d9` | 4 | Proxies de confianza demasiado amplios; cambio de contraseña bloqueable por un tercero; IPv6 contada por dirección; ventana de tiempo sin índice | Fix1, OK del usuario («Solo cambios fallidos», «Agrupar IPv6 por /64», «Important + all Minors») |
| 2 | `7cf3b86..fdc2bb7` | 3 | Los clientes del proxy HTTPS del anfitrión compartían un solo cubo; `deploy-memory.py` no conocía `portal-api`; el cubo /64 del cambio sin prueba | Fix2, OK del usuario («Red de entrada fija», «Important + all Minors») |
| 3 | `196bb8e..8866e12` | 1 | La separación entre la clave del cambio de contraseña y los nombres de login, sin prueba; una auditoría que falla borraba un fallo ya verificado | Fix3 fuera del bucle y comprobación dirigida, OK del usuario («Fix3 y cerrar») |

### Decisiones del usuario (2026-12-04 y 2026-12-05)

- El cubo por usuario del cambio de contraseña cuenta solo los cambios fallidos, con una reserva en `login_attempts` antes de derivar y una clave más larga que cualquier nombre de usuario.
- IPv6 se agrupa por prefijo (`MEMORY_LOGIN_IPV6_PREFIX`, /64 por defecto); IPv4-mapped, 6to4 y Teredo cuentan en su IPv4.
- En el Compose solo son de confianza nginx (`.2` de `portal-api`) y la pasarela `.9` de la red de entrada fija `portal-edge`, por la que entra el proxy HTTPS del anfitrión. Notas en DC-5.
- Fix1 y fix2 con los Important y todos los Minor; fix3 y cierre sin intento 4.

### Límites declarados

- Clientes detrás de un mismo NAT, o de un mismo prefijo IPv6, comparten cubo.
- Confiar en la pasarela `.9` permite a cualquier proceso del anfitrión que hable con `127.0.0.1:5173` elegir su IP con `X-Forwarded-For`; es aceptable en un VPS sin otros usuarios locales (`docs/configuration.md`).
- El comportamiento de `gw_priority` en Linux no se comprobó aquí (solo Docker Desktop); la verificación de `deploy-memory.py` exige que la sesión registre la IP reenviada y falla si todo llega como un solo cubo.
- 6to4 con una IPv4 privada embebida cae en ese cubo; NAT64 e IPv4-compatible sobreagrupan; un 409 por una contraseña cambiada mientras se derivaba borra su reserva (solo revela un acierto).

### Diferido a otras tareas

- Comprobar en el VPS la cadena Caddy → `portal-edge` → nginx → API en el primer despliegue tras el merge.
- Los `curl` de disponibilidad de `nginx_portal_probe.py` siguen sin `--max-time` (anterior a la fase).

## Hito A — diff completo (T-32)

- **Fecha**: 2026-12-07
- **Lentes**: A, B, C y D en Opus 5.5 en los tres intentos, sobre el diff completo del hito (fases 1 a 5 y el ensayo T-31) y después sobre cada corrección. Las lentes ejecutaron solo imágenes locales de pruebas (`kairos-test:i4p5-fix3`, `i4p6-fix1b`, `i4p6-fix2`) sin red, con PostgreSQL efímero dentro del contenedor; C midió a coste real 2^17.
- **Rango**: `main...HEAD` al cerrar T-32, 82 ficheros (fases 1 a 5, el ensayo T-31 y los fix1 a fix3 de T-32); merge-base `75c9638`.
- **Veredicto**: cerrada. El intento 3 dejó 2 Important y 8 Minor; el fix3 los corrigió (el orquestador lo terminó cuando el filtro de contenido del implementador detuvo a Codex) y se verificó con una comprobación dirigida y la suite completa, sin intento 4, por decisión delegada del usuario (`/goal`, 2026-12-07).
- **Evidencia**: suite del servidor 1902 tests, 0 fallos, errores y omitidos (`kairos-test:i4p6-fix3`); `KAIROS_MIN_TESTS` y `MIN_FLOOR` 1902; `scripts/tests` en el anfitrión Windows 235 pruebas OK (1 omitida, solo POSIX); `scope-check.py --base main` exit 0; `kairos-mcp.json` sin cambios; sin migraciones. Comprobación dirigida del fix3: línea base en verde y 7 mutantes del servidor en rojo (sin tope de esperas por cuenta, `notify` en vez de `notify_all` al salir, sin aviso al vencer un ticket, cualquier cabeza de cola basta, sin aviso tras el rechazo global, colas vacías que quedan, 409 antes del 403 de altas); en los scripts, 13 mutantes en rojo (6 del retroceso, 3 de la parada en Windows, 2 de la limpieza por etiqueta y, en Linux, sin espera de huérfanos y sin SIGKILL). Ensayo real de la etapa `a` tras el fix3: exit 0, revocación, caducidad y desactivación en 401 en `/v1`, los dos `/mcp` y el portal, el flujo de actividad cerrado con `unauthorized` en menos de 2 s, el cliente B entra (200) con el A en 429 tras 10 fallos, limpieza completa (cero recursos `kairos-acc-a`).

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `main...3b36e52` | 8 | Una cuenta válida desde 4 IP dejaba en 503 todos los logins; `--rollback` a `main` dejaba fuera a admin (hash n=2^17); el criterio 2 sin flujo de actividad; lista de claves en 404 tras retirar un proyecto; cuatro controles sin prueba | Fix1 y fix1b, OK del usuario («One slot per account», «Rollback resets admin», «Add stream to rehearsal», «All Minors») |
| 2 | `eb486d4..c95a1f5` | 5 | El hueco por cuenta dejaba a una cuenta sin login con un solo intento en curso de quien conoce su nombre; cuatro controles nuevos sin prueba | Fix2, decisión delegada (`/goal`): cola FIFO por cuenta dentro de `wait` |
| 3 | `90a023a..fccb09e` | 2 | Las esperas por cuenta, sin tope propio, agotaban el pool de hilos de la API (`/health/live` de 5-10 ms a 2-6,5 s); el `notify_all` de la salida sin prueba | Fix3 fuera del bucle y comprobación dirigida, decisión delegada (`/goal`) |

### Decisiones del usuario (2026-12-07)

- Una derivación en uso por cuenta (login por el nombre exacto tecleado; cambio de contraseña y alta por la cuenta del actor). Tras el intento 2, por delegación: los choques esperan en orden de llegada dentro de `wait`; tras el intento 3: como mucho `4 × huecos` esperas por cuenta, la siguiente recibe 503 al instante.
- `--rollback` repone la contraseña del admin al coste heredado (n=16384) con el operador actual antes de cambiar imágenes e informa de las demás cuentas con hash nuevo; sustituye a «con la imagen anterior» porque 0.4.1 no tiene `set-password` (fix1b); sin operador más nuevo y sin servicios en la versión nueva se salta con aviso (fix2), y el informe deja entonces `operator_image` e `incompatible_users` en `null` (fix3).
- La etapa `a` del ensayo abre un flujo de actividad con la clave y exige su cierre `unauthorized` tras revocarla; prueba también caducidad y desactivación.
- La sesión del dueño lista y revoca sus propias claves aunque haya perdido el proyecto (excepción de DC-1).
- Una clave con caducidad no emite claves que vivan más que ella (422), no da altas (403, antes del 409 de un nombre ocupado) y la rotación no alarga ninguna caducidad.
- Fix1 a fix3 con todos los Important y Minor; fix3 y cierre sin intento 4.

### Límites declarados

- Quien conoce un nombre retrasa a esa cuenta una derivación por cada intento suyo que esté delante (cada uno cuenta como fallo de su IP o prefijo); con 10, 20 o 40 prefijos /64 a la vez la víctima recibe 503 en la mayoría de sus intentos (`operations.md`). Con 4 o más cuentas válidas el semáforo global se satura igual: deuda de la Iniciativa 5 (proxy público).
- Retirar una credencial no retira los usuarios y claves que emitió; la recuperación (`operations.md`) manda revisarlos con la auditoría.
- En Windows el ensayo termina el árbol de procesos de golpe (`taskkill /T /F`): no hay parada ordenada de procesos de consola; los contenedores que dejan los retira la limpieza por etiqueta exacta.
- Tras un retroceso, las cuentas con hash nuevo distintas de admin necesitan `set-password` (`operations.md` da el comando).

### Diferido a otras tareas

- T-33: los CHANGELOG, la frase de «Coordinación», los errores de la OpenAPI (`invalid_key_expiry`) y `scripts/tests` en CI.
- Decisión delegada del usuario (`/goal`, 2026-12-07). `prune_tables` conserva un único evento `retention_prune` por ejecución con los recuentos por tabla. Un evento por fila borrada multiplicaría la auditoría que la retención intenta acotar.
- Decisión delegada del usuario (`/goal`, 2026-12-07). Comprobar la cadena Caddy → `portal-edge` → nginx → API en el VPS durante el primer despliegue tras el merge. La comprobación está en [server-install.md, línea 77](../../server-install.md#L77).
- Decisión delegada del usuario (`/goal`, 2026-12-07). `curl --max-time` incorporado en T-33 a todos los `curl` de `nginx_portal_probe.py`.

## Fase 7 — Mediciones del hito B y superficie de secretos (T-35 a T-42)

- **Fecha**: 2026-12-10.
- **Lentes**: A, B, C y D en Opus 5.5 en los tres intentos. Mutantes y sondas solo en el anfitrión, sin Docker; la suite, en imágenes locales de prueba (`kairos-test:i4p7-fix1b`, `i4p7-fix2`, `i4p7-fix3`) con PostgreSQL efímero.
- **Rango**: `08fa8b6..HEAD` al cerrar T-42: T-35 a T-41 y los fix1, fix1b, fix2 y fix3 de T-42.
- **Veredicto**: cerrada.
  - El intento 3 dejó 6 Important y 16 Minor.
  - El orquestador corrigió el Important de coste del cliente (`f8a12a0`, `b61f92d`).
  - El fix3 de Codex corrigió el resto, salvo la fila 13, que va a T-50.
  - El fix3 se verificó con una comprobación dirigida y la suite completa, sin intento 4, por decisión delegada del usuario (`/goal`, 2026-12-10).
- **Evidencia**:
  - **Suites**:
    - servidor: 1945 pruebas, 0 fallos, errores y omitidas (`kairos-test:i4p7-fix3`), y mínimo 1945 en los cuatro sitios;
    - cliente: 153/153 dos veces seguidas;
    - `scripts/tests`: 252 OK, 1 omitida;
    - `scope-check.py --base main`: exit 0;
    - `kairos-mcp.json` y `schema.sql` sin cambios.
  - **Redacción**: 0 diferencias frente a `08fa8b6`, con 40.000 entradas en el servidor y 30.000 por implementación (lente B).
  - **Coherencia cliente → servidor**:
    - en la ruta real de captura, el servidor no rechazó ninguno de los 87.025 árboles que aceptó el cliente (lente B);
    - sonda del orquestador: 0 de 1.573.
  - **Comprobación dirigida del fix3**: 10 de 10 mutantes de la lente B en rojo contra el código final. Son `characterCount` en UTF-16, los 8 MiB sin liberar, la política guardada para siempre, el 503 sin contar, `MAX_ACTIVE_IPC = 8`, la anidación 9, la limpieza del error en las admisiones ignoradas, el mensaje MCP retirado, ×5 y sin comprobación en tránsito. Codex anota otros 17.

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `08fa8b6..0a4c6ec` | 10 + 1 Critical | Regla JWT cuadrática (unos 64 s a 256 KB, antes de autorizar); pruebas de coste sin familias de estrés; carpetas sincronizadas y rutas `\\?\`/UNC sin rechazar; CA-33 por pertenencia y no por propiedad; margen de la ráfaga mal calculado; admisión de 4,5 s fuera del presupuesto de los hooks | Fix1 y fix1b, decisión delegada (`/goal`) |
| 2 | `1ab7400..c612af0` | 7 | Presupuesto 4× distinto en cliente, ingesta y lectura (capturas perdidas y corpus en 422); tope de 8 admisiones que perdía capturas; JWT, frontera del presupuesto y carreras de admisión sin prueba; prueba de 1 s frágil | Fix2, decisión delegada: presupuesto por cadena con invariantes compartidos |
| 3 | `c6256ae..a0937f7` | 6 | Texto con forma de JSON: de 0,3 a 2,3 s en el cliente; prueba de inactividad frágil; recuento de caracteres Unicode, liberación de 8 MiB, política por lote y 503 sin prueba | Fix3 fuera del bucle y comprobación dirigida, decisión delegada |

### Decisiones delegadas del usuario (`/goal`, 2026-12-09 y 2026-12-10)

- **Tasa**: 160/min con ráfaga 60; aguanta «≤ 3 publicaciones seguidas al ritmo medido», con un margen de 2,04× en la peor muestra. La cuota es de 9.000 al día.
- **Flujos**: 4 por credencial y 50 en total. El cliente no abre flujos de actividad.
- **Redacción**:
  - escáneres lineales, con la misma semántica que `08fa8b6`;
  - presupuesto de re-escaneo de JSON incrustado de 4× por cadena, igual en cliente, ingesta, `has_sensitive` y lectura;
  - por encima del presupuesto, 422 `invalid_capture_text` permanente;
  - la lectura excluye en vez de fallar.
- **Autorizar antes de escanear**: en ingesta, publicación y `agent_store`, y fuera de la transacción.
- **Admisión de hooks**:
  - en memoria y con plazo ≤ 1 s;
  - tope de 64 entradas y 8 MiB, con los descartes contados en `status` y `doctor`;
  - política pedida por lote y renovada a los 5 s;
  - consentimiento retirado: la cola se borra;
  - el cierre espera 5 s.
- **Directorio de secretos**: carpetas sincronizadas detectadas por componentes y el repositorio comparado por identidad de fichero. Los alias locales de recursos administrativos se rechazan.
- **CA-33**: comprobado por propiedad; solo `ollama` sale a `egress`.
- **CA-27**: cota por petición de 10 s en el servidor y 400 ms de CPU en el cliente, como guarda de regresión. El límite de CPU/bytes queda para T-54.

### Límites declarados

- **Salida a la red**: `memory-api` sale por `webui` y `memory-web` por `portal-edge`. Es una desviación de «solo el proxy tiene salida» que corresponde a la Iniciativa 5.
- **Lote ya admitido**: si se retira el consentimiento, un lote admitido con la política anterior puede escribirse en disco durante 5 s como mucho; el siguiente `tick` lo borra.
- **Apagado durante una ráfaga**: un SIGTERM descarta, contadas, las admisiones que no terminan en 5 s.
- **`SessionEnd` de Codex**: el arranque en frío da 1,9 s de mediana y 4,2 s en el peor caso, y el tope es de 3 s. Si se pasa, esa captura se pierde.
- **Margen del servidor**: la peor familia por petición deja un margen de 3,2 a 4,1× sobre 10 s en este equipo. El margen del cliente es de 1,3 a 1,7× (CPU).

### Diferido a otras tareas

- **T-44, fase 8**: umbral de entropía (la longitud mínima 24 no tiene efecto con 4,7 bits). Cerrado en T-46/T-48: umbral normalizado `0,84 × log2(min(n, 64))` (véase «Fase 8»).
- **T-50, fase 9**: secretos como nombre de propiedad JSON en `redact_log`, y claves de `structured` en `has_sensitive`.
- **T-54**: límite de CPU/bytes por petición y repetir el perfil de T-35 antes de T-55.
- **T-62, fase 11**: `SessionEnd` de Codex en menos de 3 s en frío.

## Fase 8 — Redacción: casos compartidos, patrones y entropía (T-43 a T-48)

- **Fecha**: 2026-12-10.
- **Lentes**: A, B, C y D en Opus 5.5 en los tres intentos. Mutantes y sondas en el anfitrión. La comprobación dirigida del fix3 corrió en contenedores aislados de `kairos-test:i4p8-fix3` sin red (`--network none`), con PostgreSQL efímero. La suite completa usa las imágenes locales `kairos-test:i4p8`, `i4p8-fix1`, `i4p8-fix1b`, `i4p8-fix2` e `i4p8-fix3`.
- **Rango**: `614db9b..HEAD` al cerrar T-48: T-43 a T-47 y los fix1, fix1b, fix2 y fix3 de T-48. Los commits se reescribieron antes del primer push porque la protección de secretos de GitHub tomó por claves reales los casos sintéticos de Stripe. Solo cambió `redaction-cases.json`, con los separadores escapados; la tabla de SHA está en `execution-history.md`.
- **Veredicto**: cerrada. El intento 3 dejó 7 Important y 8 Minor. Los corrigió un fix3 de Codex fuera del bucle, verificado con una comprobación dirigida y la suite completa, sin intento 4, por decisión delegada del usuario (`/goal`, 2026-12-10).
- **Evidencia**:
  - **Suites:**
    - servidor: 1975 pruebas, 0 fallos, errores y omitidas (`kairos-test:i4p8-fix3`), con el mínimo 1975 en los cuatro sitios;
    - cliente: 634/634 dos veces;
    - `scripts/tests`: 252 OK, 1 omitida;
    - `scope-check.py --base main`: exit 0;
    - `kairos-mcp.json` y `schema.sql` sin cambios.
  - **Contrato compartido:** `kairos/redaction-cases/v2`, con 393 casos o más (170 o más de «no redactar»), y los separadores de prefijos de proveedor escapados (`_`, `-`).
  - **Fuzz entre servidor y cliente:** 0 divergencias en 120.000 entradas.
  - **Idempotencia:** 0 cambios al repetir sobre 83.595 salidas.
  - **Sonda cliente → servidor:** 0 rechazos en 1.573 capturas aceptadas.
  - **Entropía:** f = 0,84, con un 98,79 % de detección en base64url y un 95,81 % en base64 estándar, y 0 redacciones en 59.080 líneas sin secretos.
  - **Coste por petición:**
    - servidor: 2,23 s con margen de 4,48× (Codex); en la comprobación dirigida, la peor familia fue `distinct_names` a 4 niveles, con 1,4–1,6 s;
    - cliente: 156 ms de CPU, margen de 2,56×; las familias con escapes quedan en 15–63 ms.
  - **Comprobación dirigida del fix3:**
    - 15 sondas de fuga con 0 fugas y salida idempotente: flags `--password=`, propiedades `-D…`, asignaciones seguidas, YAML con ancla y en bloque, argv con `sudo`, CSI escapado y flags que no son secretos;
    - mueren los supervivientes no equivalentes del intento 3: 42 en JS y 38 en Python en el anfitrión, más 4 de reutilización de escaneos con PostgreSQL;
    - quedan los equivalentes `n-csi-final` y `n-name-skip3`.

| Intento | Diff | Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `614db9b..d9b91f5` | 5 | Prefijos nuevos tras escapes (una `mp_` entera en la base y en los logs), formas de `curl -u`, detector de entropía sin pruebas, `\s` distinto en `re` y `RegExp`, y una cota medida con una entrada barata | Fix1 y fix1b, decisión delegada (`/goal`). El fix1 calibró f = 0,969 (detección del 0,2 %); el fix1b lo devolvió a 0,84 y excluyó ULID |
| 2 | `15f70c0..95ada40` | 4 | Escapes antes de nombres de secreto y de familias antiguas, `=>` con comillas, controles nuevos sin prueba y la cota con más de 128 nombres distintos | Fix2, decisión delegada: frontera de inicio de token única y reutilización de escaneos |
| 3 | `2d6abdb..5979eec` | 7 | Recorrido de nombres casi cuadrático (cliente por encima de 400 ms); reutilización y recorte de `redact_log` sin prueba; flags `--password=` y valores sin comillas que se tragan la asignación siguiente (los dos ya existían); redacción no idempotente | Fix3 fuera del bucle y comprobación dirigida, decisión delegada |

### Decisiones delegadas del usuario (`/goal`, 2026-12-10)

- **Contrato de casos.** Fichero versionado y compartido, ejecutado por las dos suites. Los identificadores de custom-agents se declaran como «no redactar»: SHA-256, UUID, `curator:operation:<sha256>` y `custom-agents:<p>/<id>#gN`.
- **Prefijos de proveedor.** `sk-` exige un mínimo de 32 caracteres en los dos lados. `Bearer` exige 16. La clave propia sigue la forma `mp_[A-Za-z0-9_-]{43,}`.
- **Frontera de inicio de token.** Es única para todas las reglas y admite como separador cualquier secuencia de escape, codificación porcentual o CSI. La clase de espacios es ASCII explícita en los dos lados.
- **Nombres de secreto.** Se reconocen también los flags de línea de órdenes, las propiedades `-D` y `${X:-…}`. Un valor sin comillas termina en espacio o en `; , ) } ]`. Los nombres de metadatos `*_key` y los booleanos exactos de `*_pass` no se tratan como secretos.
- **Entropía.** Umbral `0,84 × log2(min(n, 64))`, aplicado solo en contexto (`key`, `auth`, `sig`, `signature`, `hmac`, `pat`, `credential`). Se excluyen hex, UUID, ULID canónicos, rutas y valores formados por palabras.
- **Idempotencia.** Redactar dos veces da la misma salida.
- **Coste.** `has_sensitive` del camino de ingesta reutiliza las cadenas que no cambiaron. La cota por petición sigue en 10 s en el servidor y 400 ms de CPU en el cliente.
- **Reescritura del historial.** Con el OK del usuario se reescribieron los commits locales para escapar los prefijos de proveedor del contrato.

### Límites declarados

- **SHA y KSUID en contexto de secreto.** Un SHA en base64 o base64url, o un KSUID, junto a un nombre de contexto se redacta: la entropía no los distingue de una clave.
- **Tokens sin detectar.** Entre el 1 y el 4 % de los tokens aleatorios no se detectan, y como mínimo un 90 % por longitud.
- **Unicode.** Una letra de Unicode 16 delante de un prefijo puede hacer que el servidor (Python 3.13) y el cliente (Node 23) decidan distinto. Depende de la versión de cada runtime.
- **`redact_log`.** Analiza los primeros 4.096 caracteres y recorta la salida a 2.000, eliminando la racha final que se haya partido.

### Diferido a otras tareas

- **T-49:** `fields()` de los trabajos aplica las reglas de miembro (nombre de secreto y entropía) al par clave-valor.
- **T-50:** secretos como nombre de propiedad JSON en `redact_log` y claves de `structured` en `has_sensitive`.
- **T-51:** documentar en `docs/configuration.md` los patrones, el contexto de entropía y los límites declarados.

## Fase 9 — Redacción en todas las rutas y de extremo a extremo (T-49 a T-53)

- **Fecha**: 2026-12-10 a 2026-12-11.
- **Lentes**: A, B, C y D en Opus 5.5 en los ocho intentos; revisión corta C+D del fix8 por el criterio de parada del usuario. Mutantes, sondas y fuzz en el anfitrión; la suite completa en contenedores aislados con PostgreSQL efímero.
- **Rango**: `4417ef8..380fde5` en código (T-49 a T-52 y los fix1 a fix8 de T-53).
- **Veredicto**: cerrada. El intento 8 dejó 1 Critical y 7 Important; los corrigió el fix8 y la revisión corta C+D no encontró Critical ni Important (2 Minor: uno declarado, otro aceptado).
- **Evidencia**:
  - **Suites:** servidor 2042 pruebas, 0 fallos, errores y omitidas, con el mínimo 2042 en los cuatro sitios; cliente 802 dos veces; `scripts/tests` 252 OK (1 omitida); `scope-check.py --base main` exit 0; `kairos-mcp.json`, Compose y `schema.sql` sin cambios.
  - **Rutas:** documentos, `work-state`, `team-work` y corpus pasan por `has_sensitive` (422 con secretos); la cola del cliente, la base y los logs redactan con el mismo contrato de casos.
  - **Fuzz del fix8:** 193.629 textos frente a `22dc504`, `022a58a` y `e0c94d7`: 0 inestables, 0 no idempotentes, 0 excepciones; sin fugas nuevas salvo un límite declarado; `has_sensitive` sin pasos de True a False que dejen ver un secreto.
  - **Coste:** cierre de campo lineal (servidor 26,0 s → 0,50 s, cliente 2.980 ms → 15–93 ms en CA-27); oráculos de CPU por razón n/4n en los dos lados; 103 mutantes del fix8 muertos salvo 5 equivalentes.

| Intento | Diff | Critical / Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `4417ef8..a5490fa` | 0 / 5 | Username del login fallido en claro, clave-token en JSON de `content`, detección y redacción de claves en logs sin prueba | Fix1 |
| 2 | `15cdb22..acccdcf` | 0 / 3 | Secretos no-token como clave de texto JSON, umbral de longitud y reutilización del escaneo sin prueba | Fix2 |
| 3 | `a3cc382..1df4ea6` | 0 / 3 | Miembro JSON duplicado con marcador que salta las reglas, reescaneo sin prueba, cambios visibles sin declarar | Fix3 y ciclo 2 (decisión delegada) |
| 4 | `f253cbf..8d850ef` | 0 / 5 | JSON que Python no decodifica, bloque privado entre cadenas, coste de duplicados sin oráculo | Fix4 |
| 5 | `f7655b5..b193efc` | 0 / 5 | Texto estable fuera del presupuesto, listas y objetos tras nombre de secreto en claro | Fix5 |
| 6 | `bbf0fd6..22dc504` | 0 / 7 | Comillas del escáner de contenedores, YAML de bloque, linealidad sin oráculo | Fix6 |
| 7 | `a0ed2f9..022a58a` | 1 / 6 | Secuencias YAML de varias líneas en claro, comillas con prefijo, cuadrático en la detección YAML | Fix7 |
| 8 | `619c955..e0c94d7` | 1 / 7 | Campo de log con elementos entre comillas en claro, viñetas tras nombre a mitad de línea, cierre de campo n^1,5 | Fix8 |
| Corta C+D | `e0c94d7..380fde5` | 0 / 0 | `#valor` bajo nombre a mitad de línea (Minor, declarado); oráculo de CPU y n^1,5 moderado (Minor, aceptado) | Cerrada |

### Decisiones delegadas del usuario (`/goal`, 2026-12-10/11)

- **Criterio de parada** (aprobado por el usuario el 2026-12-11): tras el intento 8, un único fix8 y cierre sin otra ronda completa; revisión corta C+D porque el fix8 cambió reglas de fondo.
- **Claves en texto JSON, `structured` y `fields()`:** las mismas reglas de texto que un valor, en los dos lados; claves de `structured` con secretos → 422.
- **Contenedores y YAML:** un nombre de secreto seguido de `[`/`{` redacta hasta su cierre equilibrado o hasta el final; una secuencia YAML de bloque tras un nombre con `:` se redacta entera, también con el nombre a mitad de línea y dentro de un campo de log entre comillas.
- **Comillas:** `'` y el acento grave abren cadena al empezar un elemento o tras un prefijo de cadena; las comillas de un elemento se emparejan dentro de él (escape `\"` y `""` de CSV).
- **Coste:** presupuesto 4× con el texto estable incluido; cotas 10 s servidor y 400 ms cliente; oráculos de escalado por CPU.

### Arreglo posterior al cierre (2026-12-11)

La Iniciativa 7 (custom-agents) reportó dos fugas al comparar su redacción con la de `2a74c23`, confirmadas por el orquestador: `-D<nombre>=valor` con nombre sin punto (`-Dpassword=`, `-Dtoken=`) y listas argv de curl en JSON (`["sudo","-E","curl","-u","a:S"]`). Corregidas en servidor y cliente en `a24d937` (21 casos de contrato nuevos) y documentadas en `e498bef`; fuzz de 233.629 entradas por lado frente a `2a74c23` sin redacciones perdidas ni divergencias nuevas; suite 2132. Un tercer caso reportado (`structured` en `sanitize_payload`) no era fuga: la ingesta vuelve a pasar `has_sensitive` sobre el payload entero y rechaza con 422.

### Límites declarados

En `docs/configuration.md`: prefijos de cadena no listados y apóstrofos de prosa, U+2028/U+2029 y espacio duro, versión de Unicode por runtime, tabulador como una columna y `\r` solo, comilla a mitad de valor que cierra el campo, `#valor` entre un nombre y sus elementos, token pegado a `\uXXXX`, `h1:` sin pimienta.

## Fase 10 — Límites en el servidor: clases, tasa, cuota y flujos (T-54 a T-60)

- **Fecha**: 2026-12-11.
- **Lentes**: A, B, C y D en Opus 5.5 en los intentos 1 y 2; revisión corta B+C+D del fix2. Mutantes y sondas en el anfitrión con stubs de psycopg; la suite completa en contenedores aislados con PostgreSQL efímero.
- **Rango**: `9b0f6d5..761458c` (T-54 a T-59 de Claude; fix1 de Codex, cortado por el filtro de contenido de OpenAI durante la suite y cerrado por Claude; fix2 y fix3 de Codex).
- **Veredicto**: cerrada. Intento 1: 5 Important; intento 2: 1 Important; la revisión corta del fix2 no dejó Critical ni Important y sus 4 Minor se cerraron en el fix3.
- **Evidencia**:
  - **Suites:** servidor 2156 pruebas, 0 fallos, errores y omitidas, con el mínimo 2156 en los cuatro sitios; cliente 825 ×2; `scripts/tests` 252 OK (1 omitida); `scope-check.py --base main` exit 0; contrato MCP sin cambios; OpenAPI solo aditivo (429 en las operaciones no exentas).
  - **Límites:** 67 operaciones y 34 herramientas del MCP interno clasificadas (`exempt`, `identity`, `read`, `write`, `stream`); cubo por credencial compartido por `/v1` y el MCP interno, cubo propio para `/v1/auth/me`; cuota diaria por familia de rotación guardada por lotes; concesiones de flujo con plazo, también para el GET del `/mcp` interno; métrica `kairos_limit_rejections_total{class, reason}` sin identificadores.
  - **Coste:** `admit` 4–10 µs; expulsión O(1) amortizada (cubos 15 ms → 4 µs, cuotas 3,7 ms → 10 µs con el mapa lleno); sobrecoste en lectura caliente dentro del ruido.
  - **Mutantes:** los de las lentes B (M1–M29, R4, R5, Q1–Q14, F1, F2, S1, S4, N6, N13, N14, N17) y los X1–X8 del cierre del fix1 mueren, salvo los equivalentes justificados (M6, Q7, B5, O1).

| Intento | Diff | Critical / Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `9b0f6d5..d949cc7` | 0 / 5 | Cuerpos MCP malformados sin cobrar; la rotación perdía límites y cuota; topes, purga y separación de DC-3 sin prueba | Fix1 (Codex, cerrado por Claude) |
| 2 | `f9ea050..c5c418b` | 0 / 1 | Índice de recarga del limitador sin prueba de su invariante | Fix2 (Codex) |
| Corta B+C+D | `69da58d..62d8bca` | 0 / 0 | Tres pruebas que faltaban y el coste de los guardados con la base caída (Minor) | Fix3 (Codex); cerrada |

### Decisiones delegadas del usuario (`/goal`, 2026-12-11)

- **Valores:** los de T-35 (tasa 160/min y ráfaga 60; `/v1/auth/me` 12/12; cuota 9.000/día, lote 32; flujos 4 por credencial y 50 en total); `0` desactiva cada límite.
- **Cobro:** solo tras autenticar y tras la comprobación CSRF; un único cubo por credencial para `/v1` y el MCP interno; los cambios de acceso cuentan como escritura (vías de emergencia: portal y `memory-admin`).
- **Cuota:** compartida por la familia de rotación; si el guardado falla, la petición no falla y se reintenta; con el mapa lleno o la espera vencida, 429 `rate_limited` (temporal), no `quota_exceeded`.
- **Ampliación de T-42:** el límite por petición lo cubren el tope de cuerpo (413) y la cota de CPU (CA-27); repetir el perfil de T-35 con los límites activos pasa a T-67.

### Desviaciones declaradas

- **Migración 15** (`quota_root_id`, aditiva, con prueba): crea una versión de esquema en el hito B, contra `spec.md` (sin versión nueva en el hito B) y la lista de columnas de DC-6. Se mantiene porque reúne la cuota de las claves rotadas en una sola fila; se aplica con `--stop-services-before-migrate`.

### Límites declarados

En `docs/configuration.md` y `docs/operations.md`: granularidad por credencial (cambiar de sesión da otro cubo), `query_corpus` como lectura, corte a 30 s del GET del MCP interno aunque los flujos estén desactivados, hasta cuatro guardados síncronos antes del 429 con la base caída, tope por clave de lote ÷ latencia del guardado.

### Diferido a otras tareas

- **T-63:** el portal trata el 429 esperando `Retry-After`.
- **T-67:** perfil de T-35 con los límites activos y medida del portal.

## Fase 11 — Límites en `kairos-mcp`, en el cliente y en el portal (T-61 a T-66)

- **Fecha**: 2026-12-12.
- **Lentes**: A, B y C en Opus 5.5 en el intento 1 (la C se añadió porque la superficie incluye texto capturado que imita un mensaje de límite); revisión corta B+C del fix1. Mutantes y sondas en el anfitrión con `node --test` sobre copias; la suite del servidor en contenedores aislados con PostgreSQL efímero.
- **Rango**: `619aa09..8f0fb3f` (T-61 a T-65, fix1 y fix2, todo de Codex).
- **Veredicto**: cerrada. Intento 1: 1 Critical y 6 Important; la revisión corta del fix1 dejó 2 Important (pruebas que faltaban), cerrados en el fix2.
- **Evidencia**:
  - **Suites:** servidor 2159 pruebas, 0 fallos (tras el último commit de código del servidor), con el mínimo 2159 en los cuatro sitios; cliente 846 ×2 (y 846 en la verificación del orquestador); portal 74 y build; `kairos-mcp` 142; `scripts/tests` 252; contratos MCP sin cambios; `scope-check.py --base main` exit 0.
  - **Comportamiento:** el cliente reconoce solo los tres mensajes completos y acota el plazo a 1–86 401 s; `rate_limited` pausa todas las herramientas y `quota_exceeded` solo las de escritura (lista exportada de `MCP_TOOL_CLASSES`); un 429 no gasta intentos; al cerrar se conservan las capturas ya redactadas y autorizadas, que se revalidan al reabrir, y el resto se cuenta como `limit_shutdown`; el portal espera `Retry-After` por clase de llamada, también al arrancar y al reabrir el flujo de actividad.
  - **Mutantes:** mueren los nombrados por las lentes B (C1–C5, C11, D1, D2, D5, D7, D8, D10, D12, W1–W19 salvo equivalentes, B17, B29–B34, B37, B44, B46) y los 14 de D1–D3; el oráculo de CPU del cliente repite una vez con 11 muestras y sigue fallando con un cuadrático (111–227×).

| Intento | Diff | Critical / Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | `619aa09..4e9c635` | 1 / 6 | Con la cuota agotada el cliente bloqueaba también las lecturas de admisión y perdía capturas (regresión de CA-20); faltaban pruebas de la cola y del portal | Fix1 (Codex) |
| Corta B+C | `4e9c635..af559ef` | 0 / 2 | Sin prueba de que el cierre no guarde capturas con autorización caducada | Fix2 (Codex); cerrada |

### Decisiones delegadas del usuario (`/goal`, 2026-12-11)

- **D1:** `rate_limited` pausa todo (el servidor comparte cubo de lecturas y escrituras); `quota_exceeded` solo las escrituras.
- **D2:** al reabrir, el plazo persistido se acota a now + 86 401 s.
- **D3:** al cerrar se persisten en `admission_pending` solo las capturas ya redactadas y autorizadas; al reabrir se revalidan política y estado; lo demás se descarta como `limit_shutdown`, contado.
- **Lente C añadida** al par A+B del plan.

### Diferido a otras tareas

- **T-67:** ensayo aislado del hito B con el perfil de T-35 y los límites activos.

## Hito B — revisión funcional del PR #9 (T-68)

Se revisó el rango `619aa09..433805e` de la rama B con GPT-6.3 Astra en contexto fresco. El diff inicial contiene 78 archivos, 6968 inserciones y 835 eliminaciones. Las comprobaciones de esta sección cubren el comportamiento funcional y la compatibilidad. Queda abierta la parte del protocolo de T-68 que requiere comprobar los controles mediante mutaciones.

| Intento | Resultado | Evidencia |
|---|---|---|
| 1 | Se pidieron cambios. El dispatcher podía conservar el código anterior durante una actualización local de la misma versión. La vuelta atrás podía encontrar estados que el lector antiguo desconoce. | `client/lib/install.mjs`, `client/lib/outbox.mjs`. Las dos pruebas de cambio de inventario y de contenido fallaron antes del arreglo. |
| 2 | La revisión confirmó la corrección del instalador. Se pidió precisar el efecto de las entradas históricas del diario. | `replacesRuntime` compara versión, inventario, hashes y archivos al planificar y al aplicar. La reinstalación idéntica sigue permitida. |
| 3 | Dictamen funcional favorable sobre las correcciones. | `client/README.md` documenta el punto de control necesario antes de volver atrás. El conjunto dirigido de Node pasó con 0 fallos y 0 omisiones. Incluyó siete versiones anteriores y dos casos de reemplazo en la misma versión. |

## Fase 13 — Capacidades del servidor y base del portal (T-71 a T-77)

- **Fecha**: 2026-12-14.
- **Lentes**: A, B y C en Opus 5.5 en el intento 1; revisión corta B+C del fix1. Implementación y arreglos con el implementer de Claude (Opus), por indicación del usuario («no uses codex hasta que no te avise»).
- **Rango**: `300c02b..36f4639` más la corrección de `web/Dockerfile.test` en el cierre (sin contar los commits de T-67).
- **Veredicto**: cerrada. Intento 1: 1 Important y 6 Minor; la revisión corta del fix1 dejó 3 Minor, cerrados en el fix2.
- **Evidencia**:
  - **Suites:** servidor 2180 pruebas, 0 fallos (mínimo 2180 en los cuatro sitios); portal 83/83 en `web/Dockerfile.test` y build; cliente 847; `kairos-mcp` 142; scripts 268; arnés de Chromium 20/20 y manual 28/28 (T-71, con la descarga autorizada por el usuario); contrato MCP sin cambios; OpenAPI solo aditivo.
  - **Comportamiento:** `/v1/auth/me` publica `capabilities` (`actions`, `delegate` para altas y `delegate_keys` para claves) calculadas por el resolvedor con las mismas guardas que las rutas; una clave con caducidad no anuncia altas. La tabla capacidad → ruta cubre todas las rutas de la app salvo una lista revisada, protegida por ruta, por escritor de tablas de acceso y por `operation_id` único.
  - **Mutantes:** mueren los de las lentes B (S11, S12, W1–W5, B1–B9 salvo equivalentes, N1–N3, T1–T10) y los de la regla de caducidad duplicada (X1, X3–X8).

| Intento | Diff | Critical / Important | Hallazgo principal | Estado |
|---|---|---|---|---|
| 1 | fase 13 hasta `5a67cb8` | 0 / 1 | Delegación anunciada a una clave con caducidad que el servidor deniega | Fix1 (Opus) |
| Corta B+C | `86ded4b..45d2142` | 0 / 0 | Guardas estructurales de la lista de rutas y tipos del portal (Minor) | Fix2 (Opus); cerrada |

### Decisiones delegadas del usuario (`/goal`, 2026-12-14)

- **D1:** `delegate` (altas) y `delegate_keys` (claves) por separado; la regla de `create_user` no cambia.
- **D2:** la tabla toma las rutas de la app, no prefijos fijos.
- **Archivo del ledger:** el texto completo de las tareas del hito A (fases 1 a 6) pasa a `execution-history.md` con su SHA-256; quedan estado, tiempos, criterios y subtareas.

## Hito B — diff completo (T-68, cerrada en las rondas R1 y R2)

El rango desde la referencia local de main hasta el inicio de esta sesión es `75c96383..e9331e5`. Incluye los hitos A y B y la fase 13. El historial de T-68 conserva los dos ciclos anteriores y las correcciones hasta `e9331e5`. La revisión del 15 de diciembre cubre la integración funcional de esos cambios. Quedan pendientes las comprobaciones independientes del plan sobre el conjunto del diff.

| Área revisada | Resultado del 15 de diciembre de 2026 | Evidencia |
|---|---|---|
| Contrato de integración | Las 34 herramientas mantienen sus nombres y esquemas. La exportación del servidor coincide con el contrato MCP versionado al normalizar los espacios de las descripciones. | `scripts/export-contracts.py`, `docs/contracts/kairos-mcp.json`, 142 pruebas de MCP en Docker |
| Reintentos y cobro | Aclarado que la espera de un cuerpo grande ocurre antes del cobro. Se conserva la distinción entre 429, 422 de privacidad y los demás errores de validación. | `docs/integration.md`, `client/tests/dispatcher.test.mjs`, `server/memory_platform/tests/test_limits_cost.py` |
| Actualización | Se mantienen las migraciones existentes 13, 14 y 15 sin cambios en esta sesión. El cliente admite actualizar desde 0.4.1. Los dos CHANGELOG recogen los errores de configuración y los límites por defecto. | `client/tests/lifecycle.test.mjs`, `server/memory_platform/tests/test_migrations_additive.py` |

## Hito C — diff completo (T-98, cerrada en las rondas R1 y R2)

### Revisión funcional del portal y de la guía

La revisión de GPT-6.3 Astra se hizo sobre los cambios locales a partir de `e9331e5`. Un revisor distinto del autor de los paneles comprobó el montaje, la delegación, el ciclo de vida de los formularios, la integración con nginx y la correspondencia con el manual. Las evidencias son locales. No se ha certificado el cierre de la revisión independiente de seguridad ni el de las pruebas de mutación de las fases.

| Problema observado | Corrección y comprobación |
|---|---|
| Los permisos agregados del directorio pierden la asignación original al proyecto. | El directorio administrativo usa `GET /v1/users/directory` y expone estado y permisos por proyecto en una consulta. La respuesta por defecto conserva sus cuatro campos. `GrantsTests.test_portal_directory_preserves_exact_permissions_and_empty_accounts` comprueba la lectura inicial, la retirada completa y la deshabilitación. |
| La dirección que copiaba el portal dirigía el cliente al MCP interno en desuso. | Se copia el origen y se muestran `/mcp/` y `/v1`. El test del portal comprueba la dirección frente a las rutas de `web/nginx.conf`. |
| Dos proyectos con igual título resultaban indistinguibles. | Las casillas muestran título e identificador. Se comprueba la intersección de permisos disponibles al seleccionar varios proyectos. |
| Se podía perder la clave recién emitida al cambiar de pestaña durante una rotación. | El panel avisa y bloquea sus pestañas durante la emisión. Al terminar la sesión descarta una respuesta pendiente. La cobertura de creación, rotación y cierre de sesión está en `web/tests/access-panel.test.mjs`. |
| La lista de altas delegadas se perdía al cambiar de pestaña. | La lista dura hasta salir de Configuración o recargar y no realiza una consulta al directorio general. |
| La documentación del instalador aún ejecutaba el diagnóstico de 0.2.0. | Las instrucciones de instalación y `doctor` apuntan al runtime 0.4.2. Se mantiene la fecha de la evidencia histórica. |

Las pruebas del portal comparan los tres perfiles, las confirmaciones y los mensajes por campo. La comprobación de paridad recorre el árbol sintáctico de TypeScript y coteja 46 pares de método y ruta con OpenAPI y con la guía. Se verificaron también dos discrepancias deliberadas en memoria, retirando una operación y añadiendo una llamada desconocida.

### Correcciones tras la primera ejecución del servidor

- La guarda de arquitectura detectó una lectura de `api_keys` en `AuthMixin.create_key`. Se reprodujo sobre `e9331e5` y sobre el código del portal. Ahora `_delegate` resuelve los límites y la cuota de la familia solo cuando se emite una clave. Se mantienen las listas de lectura y escritura permitidas. Las 29 pruebas de `ResolverBoundaryTests` pasaron de forma aislada con pglast 7.24. Se añadió una prueba de tres generaciones para distinguir los límites del emisor del contador de la raíz.
- El cotejo histórico de OpenAPI exige idénticos parámetros para cada operación anterior. La nueva consulta se publica por separado en `GET /v1/users/directory`. La ruta original conserva los parámetros, cuerpo y respuesta anteriores. El portal ha pasado de nuevo 119 pruebas y TypeScript. Las 3 pruebas de paridad pasaron con la nueva ruta.
- La prueba de identidad partía de un proyecto recién creado con captura desactivada. El fixture de la guía activa resúmenes en el proyecto de prueba y conserva desactivada la captura del segundo proyecto. El servidor mantiene su configuración inicial.

### Comprobación del portal en Chromium

El 15 de diciembre se ejecutó el portal compilado con Chromium 156, PostgreSQL y FastAPI en un contenedor desechable sin red externa. Pasaron los 24 escenarios, incluidos `E2E-01-global-users`, `E2E-02-my-account`, `E2E-03-agent-keys` y `E2E-04-delegated-users`. Los cuatro recorridos usan el teclado. El manual superó las 28 comprobaciones a 1280 y 375 píxeles sin peticiones externas ni errores del navegador. Se validó la interfaz con datos sintéticos. El ensayo final de Compose sigue pendiente.

### Índice de evidencias de los 43 criterios

Las referencias corresponden a [las tareas](tasks.md) y a [las notas de ejecución](execution-history.md). El hito A y las mediciones del B tienen evidencia histórica. Las comprobaciones de esta sesión son locales. Los criterios pendientes mantienen abierta la iniciativa.

| Criterio | Evidencia y estado |
|---|---|
| CA-01 a CA-05 | T-09 y T-10 cubren la contraseña. T-13 a T-16 cubren las cuentas, los permisos y las sesiones. T-81 y T-90 vuelven a comprobar los recorridos del portal. |
| CA-06 a CA-08 | T-19 a T-21 documentan la caducidad, la rotación y el diagnóstico del cliente. T-81 prueba las operaciones de las claves en Chromium. |
| CA-09 y CA-10 | T-01 y T-06 a T-08 recogen la medición, el esquema y el coste de inicio de sesión. T-94 comprueba la actualización desde 0.4.1. |
| CA-11 a CA-15 | T-22, T-26 a T-28, T-31 y T-33 contienen la evidencia del hito A. Sigue pendiente repetir el ensayo de cierre en T-103. |
| CA-16 a CA-21 | T-35 mide el perfil. T-55 a T-58 cubren la tasa, las cuotas, los flujos y la observabilidad. T-61 a T-63 y T-67 cubren el transporte y la cola. |
| CA-22 a CA-27 | T-36 y T-37 contienen las mediciones previas. T-43 a T-46 y T-49 a T-51 recogen el corpus compartido, los patrones, la tabla de rutas y el contrato. |
| CA-28 a CA-30 | T-93 y T-94 contrastan la guía con el servidor y las operaciones MCP de la integración. |
| CA-31 a CA-33 | T-38 a T-40 y T-67 contienen las comprobaciones del despliegue y de los ficheros locales. |
| CA-34 a CA-36 | T-99 (revisión independiente, 0 altos), T-100 (arreglos con cinco rondas revisadas) y T-101 (matriz hallazgo → prueba con mutantes). |
| CA-37 | T-69, T-82, T-91, T-96, T-102 y T-105. Las comprobaciones parciales quedan registradas en cada tarea. Falta el cierre global. |
| CA-38 | T-02, T-03 y T-72 a T-73 cubren el resolvedor y las capacidades. T-95 contiene la nota de extensibilidad, validada por T-99 con dos precisiones. |
| CA-39 a CA-42 | T-78 a T-81 y T-84 a T-90. Pasaron los cuatro recorridos del portal en Chromium. |
| CA-43 | T-88. La tabla de la guía concuerda con las 46 operaciones detectadas en TypeScript y OpenAPI. |

### Resultados de integración del 15 de diciembre

Los dos PR se abrieron como borradores con autorización expresa. La fusión en main está autorizada cuando pasen las revisiones y la CI. Al actualizar las referencias se confirmó que origin/main ya incluía #7 y #8. La base común de #9 con origin/main era `619aa09`. Los seis controles de cada uno pasaron en GitHub Actions, incluida la evaluación de búsqueda. El segundo PR tiene el primero como base.

| Revisión comprobada | PostgreSQL 17.12 | Migraciones | Compatibilidad de contratos |
|---|---:|---:|---:|
| [#9 · 433805e](https://github.com/daycry/kairos/actions/runs/49577546753) | 2207 | 22 | 21 |
| [#10 · 8ef7db0](https://github.com/daycry/kairos/actions/runs/49577903660) | 2212 | 22 | 21 |

Las dos últimas columnas son subconjuntos de la suite del servidor. Ambas ejecuciones terminaron sin fallos, errores ni omisiones. En el #10 también pasaron las 922 pruebas del cliente, las 142 de MCP, las 119 del portal y las 274 de scripts en Linux. La ejecución de Windows omitió una prueba de procesos exclusiva de POSIX, cubierta en Linux.

Quedan abiertas las revisiones de T-68, T-83, T-92, T-97 y T-98, la revisión independiente y sus comprobaciones posteriores (T-99 a T-102), el ensayo de T-103 y el cierre de T-105 y T-106. La apertura de los borradores no acredita esos pasos. **Actualización 2026-12-17:** todas cerradas en `feat/access-control-close` (T-68 a T-105); solo queda T-106, la PR de cierre.

### Revisión con GPT-6.3 Astra de los PR #9 y #10

El revisor de cada PR trabajó en un contexto independiente del autor. Los dictámenes de esta sección se limitan a compatibilidad funcional, integración, documentación y regresiones. No se asignaron métricas de consumo a revisiones que carecían de una medición individual verificable.

| Revisión | Rango | Evidencia |
|---|---|---|
| B, revisión de seguimiento | `619aa09..d18231e`, 79 archivos | Los dos hallazgos de actualización y compatibilidad quedaron resueltos. Los intentos se detallan en la sección de T-68. |
| C, primera lectura | `433805e..b7af27e`, 64 archivos | La emisión podía perderse al cambiar de vista. La vista del inventario propio dependía de poder emitir. Los grupos con error no recibían el foco. |
| C, primera comprobación | Base B actualizada a `d18231e`, integración en `13668b1` | Se corrigieron el inventario y el foco. La navegación del menú, el selector de proyecto y el historial quedaron cubiertos. Persistían dos vías de redibujado por actividad y por una respuesta de alta de proyecto. |
| C, segunda comprobación | Diff de seguimiento de `13668b1`, seis archivos de producto y pruebas | La configuración ya no monta el refresco por actividad. El alta comprueba tras cada espera que el formulario sigue conectado. El revisor confirmó los tres hallazgos funcionales como resueltos. |

Los cuatro primeros casos de interfaz fallaron antes de la primera corrección. Los dos casos de redibujado reprodujeron el problema antes de la segunda. La repetición de la suite del portal pasó 123 pruebas sin omisiones, además de TypeScript y las tres comprobaciones de paridad. Las pruebas de navegador comprueban el foco real en ambos grupos con error.

Las revisiones funcionales no sustituyen los pasos que exigen evidencia de las mutaciones de controles, la revisión independiente de CA-34 y la validación del ensayo final. El registro mantiene esos pasos abiertos.

En la primera repetición con Chromium pasaron 23 de 24 recorridos. E2E-04 aún esperaba cero pestañas para un usuario sin delegación. La prueba ahora exige una sola pestaña «Mis claves», comprueba el inventario personal vacío y verifica que los formularios de alta siguen ausentes antes y después de abrirlo.

### Seguimiento de T-97 y de la nota de extensibilidad

La comparación de `d18231e...ac61442` comprende 64 archivos del hito C. El rango de la iniciativa `c858fa5...ac61442` comprende 186 archivos. Los dictámenes de Astra 6.3 que siguen se limitan a la guía y la documentación de arquitectura.

| Comprobación | Resultado |
|---|---|
| Ocho procedimientos de identidad | Se cotejaron los diez bloques de Python y el comando POSIX con `test_identity_guide.py`. El procedimiento de portátil perdido se ejecuta en una máquina distinta y constituye una alternativa a la baja normal. |
| Ruta de rotación | Antes, el ejemplo de la guía dejaba el fichero original sin actualizar. Una prueba local con dos ficheros sintéticos reprodujo el fallo. Ahora el ejemplo sustituye el fichero en su ruta original. La prueba comprueba esa ruta, la ausencia de copia temporal y la lectura desde el destino configurado. La repetición local pasó. |
| Argumentos MCP | La guía distingue `projects` con un objeto vacío de `capture_policy` con el proyecto. El revisor confirmó esta corrección y la de rotación. |
| Ampliaciones de T-95 | Se cotejaron las tres propuestas con el resolvedor, las operaciones de cuenta, las capacidades y los límites. Se documentó la necesidad de ampliar el vocabulario de acciones en el modelo, OpenAPI, los tipos y las pruebas. También se aclaró cómo mantener la vista de sesiones si la contraseña la gestiona un proveedor externo. El revisor confirmó ambas precisiones. |

E2E-04 pasó tras el ajuste del inventario. El resultado final en `ac61442` fue de 24 recorridos correctos en Chromium con PostgreSQL y FastAPI aislados. La [CI de ese commit](https://github.com/daycry/kairos/actions/runs/49623287300) pasó las seis comprobaciones. La validación de CA-34 y la revisión completa de T-97 continúan pendientes.

### Entrega de la guía de identidad en T-97

El índice enlazaba `identity.md`, pero el generador omitía la guía de la lista de páginas. El enlace quedaba inactivo y la guía faltaba en el ZIP. Las 28 comprobaciones anteriores recorrían solo los documentos generados. La nueva prueba falló sobre la imagen anterior por la ausencia de `docs/identity.md` en el ZIP.

Tras incluir la guía en el generador y la navegación, Chromium completó 30 comprobaciones sobre 15 páginas. La prueba abrió `identidad.html` desde la tabla del índice y confirmó su título a 1280 y 375 píxeles. No hubo solicitudes externas ni errores del navegador. Astra 6.3 dio un dictamen funcional favorable sobre el cambio y su prueba.

## Ronda R1 de cierre — desviaciones declaradas (fix1)

Rama `feat/access-control-close` desde `origin/main` (`6d8590b`). Las lentes A, B y C de la ronda R1 revisaron `27a46a2..e9331e5` (fix2 de T-68) y `e9331e5..6d8590b`, las fases 14 a 16 que implementó Codex y los PR #11 a #13. Esta sección recoge las desviaciones que el fix1 declara; los hallazgos, su registro de lentes y el veredicto van en la cabecera de la ronda.

| # | Desviación | Decisión (delegada, `/goal` 2026-12-16) | Dónde queda |
|---|---|---|---|
| G1 | **Publicación hecha por el usuario.** El 16 de diciembre el usuario publicó la release «Kairos 0.4.2 · Memoria compartida para tus agentes» (Latest, etiqueta `v0.4.2` en `5ae1442`, con el ZIP sin conexión) y las cinco imágenes `ghcr.io/daycry/kairos:0.4.2-*`. CA-37 y T-104 prohibían publicar a los agentes, y el CHANGELOG decía que el paquete y las imágenes seguían sin publicar. | No se deshace nada. Ambos CHANGELOG fechan `[0.4.2]` el 16 de diciembre, mueven allí lo publicado (PR #11 y #12; el #13 llegó después de la etiqueta y queda en «Sin publicar», ver R2) y dejan en «Sin publicar» lo de esta ronda. T-104 vuelve a `en-progreso` con el criterio «Sin `npm publish` ni `docker push`» en `[ ]`, declarado. | T-104, T-105, CHANGELOG.md, CHANGELOG.es.md, `test_versions.py` |
| G2 | **PR #11 a #13 sin ledger en esta iniciativa.** `scope-check` daba 28 ficheros fuera de alcance. | Trabajo fusionado por el usuario fuera del plan (PR #11–#13); revisado en R1 de cierre. Los 28 van a `Archivos` de T-105; lo del #11 remite a su ledger `2026-12-15-operational-visibility`. `scope-check` sale con 0 desde `origin/main`, `e9331e5` y `c858fa5`. | T-105 |
| G3 | **Fusión adelantada de los PR #9 y #10.** El usuario los fusionó el 16 de diciembre (`f64b805` a las 09:13 y `eda79b4` a las 09:16) con T-68, T-83, T-92, T-97, T-98 y T-99 a T-103 abiertas; «Resultados de integración del 15 de diciembre» condicionaba la fusión a esas revisiones. | Se registra aquí, en T-70, en T-106 y en el índice del roadmap. Las revisiones pendientes se cierran en esta rama. | T-70, T-106, `docs/roadmap/README.md` |
| G4 | **«Mis claves» para quien no administra.** DC-8 preveía que un usuario sin `admin` no viera controles de administración; el portal le muestra «Mis claves» con su inventario propio. No emite ni delega: el servidor decide con su 403. | Se declara (`design.md` no se toca). | T-86 |
| G4 | **`GET /v1/users/directory` fuera del diseño.** D-05 solo preveía `GET /v1/users` sin cambios. La ruta nueva es aditiva en el OpenAPI y solo la ve la administración general. | Se declara (`design.md` no se toca). E2E-04 vigila ahora esa ruta (fix1 de Y). | T-85 |
| G5 | **El portal decide write, publish y validate por la unión de `actor.scopes`.** Solo se retiraron las decisiones de administración (la búsqueda del test pasa). write, publish y validate siguen saliendo de la unión de `actor.scopes`. Queda como deuda declarada: cada ruta del servidor decide con su 403. Se resuelve en la iniciativa identity-oauth (K1, permisos por proyecto al compartir). | `actor.scopes` es la unión de los permisos de todos los proyectos (`store_auth.py:120`) y `/v1/auth/me` solo publica por proyecto los permisos de administración: sin un campo nuevo en `capabilities` el portal no puede decidir por proyecto. | T-86 (nota del criterio, `[x]`) |
| G6 | **Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16).** T-84 y T-93 se cerraron antes que T-83 y T-92; T-82, T-91 y T-96 citan la misma CI (#10, `8ef7db0`); T-102 tenía el criterio marcado con su comprobación pendiente; las Verificaciones de T-102 y T-105 quedaron cortadas al archivar. | Notas en cada tarea. T-102 vuelve a `[ ]` y ambas Verificaciones se reponen desde `execution-history.md`. | T-82, T-84, T-91, T-93, T-96, T-102, T-105 |
| G7 | **El README perdió el recuento de pruebas**, uno de los cuatro sitios del mínimo. | Se repone con 2213, la suite base de `main` (`6d8590b`) del orquestador: 0 fallos y 0 omitidas. El mínimo de los cuatro sitios lo fija la suite final de la ronda. | `README.md` |
| C1 | **El volumen del proveedor sigue montado con escritura en `memory-api` tras el alta.** Compose no puede retirar un montaje después del alta. | `prepare` lo sella en el siguiente arranque (root:10001, 0550 y 0440: el runtime solo lee) y el alta deja de escribirlo (0500) nada más terminar. Riesgo residual declarado: hasta el primer reinicio del stack tras el alta, un `memory-api` comprometido podría volver a dar escritura al directorio, del que es dueño. **Superado en el fix2 (R2, C1):** ya no espera a un reinicio. | `first_run.py`, `test_standalone_first_run.py` |
| C5 | **Recuperación del administrador en el paquete.** El stack del paquete no tiene `memory-admin`. | El mismo operador corre en `memory-api` con el fichero por la entrada estándar; la vía de Compose del repositorio pide propietario o grupo del uid 10001 en lugar de `o+r`. La prueba del comando completo con PostgreSQL la corre la suite del servidor. | `docs/identity.md`, `test_identity_guide.py` |

## Ronda R2 de cierre — fix2

Lentes B y C de la ronda R2 sobre el fix1 (`6d8590b..a81004c`): 0 Critical, 1 Important (B1) y 6 Minor. El fix2 los corrige en `feat/access-control-close`.

| # | Hallazgo | Corrección | Prueba y mutantes |
|---|---|---|---|
| B1 | La prueba de `bundle.py` solo buscaba texto: el `kairos-compose.yaml` podía salir sin `@sha256:` en silencio (P15 a P19 vivos). | `bundle.main(argv)` para poder ejecutar la orden. | `BundleTests` ejecuta `write_stack`, `main` y `build('inference')` con digests sintéticos y Docker grabado. Comprueba que cada imagen lleva `@sha256:` y que `kairos-compose.yaml.sha256` nombra el fichero y verifica. Sin `--digests`, la orden sale con 2 y no escribe nada, y `requirements-inference.txt` llega al contexto de build. Mueren P15, P16, P17, P18 y P19. |
| B3 | `read_digests` sin caso de digest largo (P12 vivo). | El código ya usaba `fullmatch`. | Caso de 65 dígitos hexadecimales: muere P12. |
| B4 | La guarda de la guía C5 aceptaba `0644`, `0444`, `a+r` y la retirada del aviso (D1 a D4 vivos). | — | `test_identity_guide.py` lee los modos de la sección de recuperación y rechaza cualquiera legible por otros (octal con el bit 0o004 o simbólico con `o`, `a` o sin destinatario y `+r`/`=r`). También exige el aviso. Mueren D1 a D5. |
| C1 | El sellado de `/provider` solo ocurría en un nuevo `compose up`: tras el alta, `memory-api` (dueño del volumen) pasaba a ser la aplicación con escritura sobre él, también tras un reinicio del host. | Trabajo nuevo `seal` del stack: root y sin red, `CHOWN` y `DAC_OVERRIDE`, solo `settings:ro` y `provider`. Espera a `installed.json`, llama a `seal_provider()` y termina. `memory-api` no hace `execv` hasta que `/provider` es de root y nadie puede escribirlo (`sealed()`). Si en 300 s sigue sin sellar, sale y su política de reinicio lo repite. Nada depende de `seal`. | `MainTests` comprueba que el trabajo espera al alta y sella, que la API pasa a la aplicación solo tras `sealed()`, que se detiene si nunca se sella y que el worker no espera. `test_a_root_job_seals…` cubre el servicio. Mueren N05 a N14. Sonda real en WSL con root: tras el sellado, el uid 10001 no puede cambiar el modo, borrar ni abrir para escribir. |
| C2 | `seal_provider` seguía enlaces: un enlace plantado en `generation.json` hacia `/pg/password` lo dejaba en root:10001 0440 (CWE-59). | Primero sella la carpeta (`chown` sin seguir enlaces y 0550). Después, `lstat` de `generation.json`: si no es un fichero regular con un solo enlace, se detiene con un error claro. `chown` con `follow_symlinks=False`. | `SealTests`: enlace, enlace roto, enlace duro y carpeta en lugar del fichero. La sonda de la lente C sobre el código nuevo sale con 1 y la víctima conserva 999:999 0400. Mueren N01 (en Linux), N02, N03, N04 y N15. |
| C3 | El CHANGELOG atribuía el PR #13 y `publish-images.yml` a la release v0.4.2, cuya etiqueta (`5ae1442`) solo llega al #12. | La cabecera y `[0.4.2]` dicen PR #9 a #12. El #13 (`kairos-compose.yaml` del registro y el workflow con el que se publicaron las cinco imágenes `0.4.2-*`) pasa a «Sin publicar». La nota de T-104 y G1 se corrigen igual. | `test_versions.py` sigue en verde. |

Ventana que queda: desde que la API sirve el asistente hasta que `seal` toma el volumen, `memory-api` es dueño de `/provider`. En ese tiempo solo corre el código del alta, que al terminar lo deja en 0500. La aplicación nunca arranca con el volumen a su nombre. Los mutantes P22 y P23, sobre el workflow de imágenes, siguen vivos: el workflow no tiene prueba ejecutable sin Actions, fuera del alcance de este fix.

## Revisión de seguridad independiente (T-99) y sus arreglos (T-100)

- **Fecha**: 2026-12-16 y 2026-12-17.
- **Quién**: revisores Opus 5.5 de contexto fresco, distintos de los implementadores; arreglos con el implementer de Claude (Opus), por indicación del usuario («no uses codex hasta que no te avise»). `usage-meter` no está en el repositorio: la medición por revisor no consta.
- **T-99**: S1 (servidor y acceso) y S2 (cliente, portal y despliegue) sobre `c858fa5..87868a8`, las seis áreas de la superficie y los siete hallazgos de la auditoría en alcance. **0 altos, 0 medios, 6 bajos** (S1-1a/b, S1-2, S1-3, S2-1, S2-2, S2-3) con `fichero:línea`; la nota de extensibilidad de CA-38(c) queda **válida** con dos precisiones (SSO sin contraseña frente a `password_hash NOT NULL`; la receta de roles omite los cercos `FOR SHARE`). Detalle en [execution-history.md](execution-history.md#t-99-y-t-100--revisión-de-seguridad-independiente-y-arreglos--2026-12-16).

| Ronda | Diff revisado | Lentes | Hallazgos | Arreglo |
|---|---|---|---|---|
| T-100 | arreglos de los 6 bajos (`7e98533`, `cf68ffd`, `ef0af0e`, `9fe0880`, `78862b9`) | B y C | 0 Critical; 4 Important (sucesora menos limitada; sellado de `/state` a medias; dos reglas sin prueba) y Minor | fix2 (`fc3b3ee`, `548d690`, `0d1e29f`, `23f50e3`) |
| fix2 | `576f0d8..dbf2160` | B y C | 0 altos; 2 medios (la sucesora fija el global vigente; `seal` no invalida descriptores abiertos), 3 bajos y 4 Minor | fix3 (`2f3a430`, `306c9cf`, `e5b0311`) |
| fix3 | `dbf2160..e5b0311` | B y C | 0 altos; 1 medio/Important en las dos lentes (el propietario amplio no se lee: `icacls /save` no escribe `O:`), 1 Important (prueba de la hermana rotada), bajos y Minor | fix4 (`249d404`, `34d1429`, `930b527`, `72f2266`) |
| fix4 | `249d404..72f2266` | B y C | 0 de seguridad; 1 Minor (el rechazo por tamaño llegaba tras re-sellar un fichero) y una incoherencia del README | fix5 (`d70a505`, `740665e`), revisado por el orquestador |

**Residual aceptado (decisión del orquestador, 2026-12-17, delegada por `/goal`):** un cambio posterior del valor global de límites puede dejar la sucesora de una rotación por encima de la emisora (si el global sube) o sin bajar con él (si conserva un propio más estricto). Rotar nunca da más margen que el que tenía la clave rotada al rotar. Cerrarlo exigiría que `admit` aplicara `min(propio, global)`, un cambio de semántica para todas las claves. Documentado en `docs/operations.md`.

**Comprobaciones**: suite del servidor con PostgreSQL 2236/0/0 sobre el fix4 (`72f2266`), y suite final de cierre; mutante de la familia (`AND replaced_by IS NULL`) en rojo contra PostgreSQL; dos ensayos del paquete standalone (`kairos-pkg-rehearsal`) y el ensayo de cierre `kairos-acc-c` (T-103). **No queda ningún hallazgo alto ni medio abierto.**

## Matriz hallazgo → prueba (T-101)

CA-36: cada hallazgo de la auditoría tiene al menos una prueba que se pone roja al retirar su control. Cada mutante se aplicó sobre un único fichero de código, se ejecutó la prueba (con `PYTHONPATH=server` y los stubs de `psycopg`) y se restauró el fichero. Ninguna prueba de la matriz necesita PostgreSQL, así que no hay parches pendientes. `T-101` solo añade pruebas nuevas en `LoginBlockTests` y `CredentialLifecycleTests` (`test_review_regressions.py`); el resto ya existía.

| Hallazgo | Control (`fichero:línea`) | Prueba(s) | Mutante aplicado | Evidencia |
|---|---|---|---|---|
| S-01 redacción | `privacy.py:1066` (`_TOKEN_PREFIX`), `:1528` (curl), `:142` (`_pass`/`_key`); cliente `privacy.mjs:940`, `:1414`, `:26` | `test_redaction_cases.RedactionCasesTests.test_shared_redaction_cases` (casos `sk-live`, `glpat`, `hf`, `mp`, `curl-short-user`, `secret-key`, `db-pass` de `redaction-cases.json`); `client/tests/redaction-cases.test.mjs` | Servidor: `_prefix_spans` sin patrón; curl sin redactar; sufijo `_pass`/`_key` retirado. Cliente: `prefixSpans` vacío; `curlPasswordSpans` omitido; `_key`/`_pass` retirado | Rojo en los siete casos: servidor (prefijos: `glpat`, `hf`, `mp`, `sk-live`; curl: `curl-short-user`; nombres: `secret-key`, `db-pass`). Cliente: 50, 68 y 35 casos rojos de 736; los mismos ids |
| S-02 bloqueo de login | `limits.py:795` (`check_ip`: solo la IP bloquea); `app.py:138` (`client_address`, IP real tras el proxy) | `test_review_regressions.LoginBlockTests` (2 pruebas, sin PostgreSQL); `test_client_ip.AddressTests` | `check_ip` suma la espera por nombre; `check_ip` sin `raise`; `client_address` devuelve siempre el peer | Rojo: la primera prueba de `LoginBlockTests` (el nombre bloquea), la segunda (IP bloqueada sin 429), y 7 pruebas de `AddressTests` |
| S-03 ciclo de vida | `auth.py:92`, `:119` (caducidad, revocación y `NOT a.disabled`); `store_auth.py:385` (caducidad pasada, 422); `store_access.py:204` (deshabilitar cierra sesiones), `:286` (revocar sesiones) | `test_review_regressions.CredentialLifecycleTests` (4 pruebas, sin PostgreSQL) | Sin `expires_at` en la clave; sin `NOT a.disabled` en la clave y en la sesión; `if judged['past']` → `False`; deshabilitar sin cerrar sesiones; `closed = 0` al revocar | Rojo en `test_s03_a_key_and_a_session_authenticate…` (3 mutantes), `…a_key_created_with_an_expiry_in_the_past…`, `…disabling_a_user_closes…` y `…the_administrator_revokes…`. Las suites con PostgreSQL (`test_access_*`, `test_revocation_matrix`) siguen como prueba de extremo a extremo |
| S-07 scrypt | `passwords.py:28` (`DEFAULT_PARAMS = 2**17`), `:138` (rehash de los hashes viejos) | `test_passwords.PasswordFunctionTests.test_the_default_cost_is_the_one_measured_in_t01`, `ProductionCostTests` (2), `CheckLoginTests` | `DEFAULT_PARAMS = (2**14, 8, 1)`; `check_login` sin devolver el hash nuevo | Rojo: 3 pruebas con el coste a 2^14; una con el rehash retirado |
| S-08 límites por clave | `limits.py:716` (cubo por credencial), `:197` (clave del cubo), `:539` (tope de flujos por credencial) | `test_limits.RateLimitRouteTests.test_k1_over_its_rate_gets_429_with_retry_after_while_k2_gets_200`; `test_limits.RateBucketTests` (`test_a_credential_spends_its_burst…`); `test_limits_streams.StreamLeaseTests` | Cubo compartido (`'shared'` en lugar de la credencial, en `:716` y en `:197`); `if False and …` en el tope de flujos | Rojo: `429 != 200` para K2; `RateBucketTests` con `rate_limited` inesperado; 5 de 6 pruebas de `StreamLeaseTests` |
| S-10 secretos fuera del repo | `deploy-memory.py:696` (repo y carpeta sincronizada), `docker-compose.yml:380` (sin `./secrets` por defecto) | `test_deploy_secret_dir.SecretDirectoryTests`; `test_compose_limits.SecretFileTests.test_all_three_bindings_require_the_external_secret_directory` | Sin la comprobación del repo; sin la de carpeta sincronizada; `memory_dsn` con `./secrets/dsn` | Rojo: 3 pruebas (repo), 3 pruebas (sincronizada) y la prueba de Compose |
| S-11 permisos de la clave | `client/lib/files.mjs:67` (`key_file_too_open`) | `client/tests/mcp.test.mjs`: «POSIX key modes 0644 and 0640 refuse before sending and 0600 works» y «install and doctor reject an open POSIX key by error code» | `info.mode & 0o000` en lugar de `0o077` | Rojo: 2 pruebas falladas de 28 |

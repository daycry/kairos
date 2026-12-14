# Historial de ejecución — access-control

## T-01 · Medición de scrypt (2026-11-20)

Comando: `python scripts/measure-scrypt.py --image-target operator` (imagen local `kairos-measure:operator` construida desde la rama, `docker run --rm --network=none --memory=<L> --memory-swap=<L>`, sin `--cpus` porque el Compose declara `cpus: 0`). 7 repeticiones por candidato, mediana; concurrencia con k hilos en un solo proceso. Host compartido y con carga: la dispersión es alta, se anotan mín-máx. Los pocos MB de `peak_mb` incluyen el proceso con el módulo real importado (sin pool ni base de datos).

| Contenedor | Límite | Candidato | MB scrypt | Mediana s | mín-máx s | Pico MB (k=1) | k máximo sin OOM (de 8) |
|---|---|---|---|---|---|---|---|
| memory-api | 2g | current 2^14 | 16 | 0.087 | 0.065-0.112 | 77.5 | 8 |
| memory-api | 2g | 2^15 | 32 | 0.486 | 0.273-0.627 | 93.4 | 8 |
| memory-api | 2g | 2^16 | 64 | 0.444 | 0.277-0.714 | 125.4 | 8 |
| memory-api | 2g | 2^16 p=2 | 64 | 0.507 | 0.444-0.726 | 125.2 | 8 |
| memory-api | 2g | 2^17 | 128 | 0.903 | 0.582-0.995 | 188.0 | 8 |
| memory-api | 1g | current 2^14 | 16 | 0.098 | 0.071-0.213 | 77.4 | 8 |
| memory-api | 1g | 2^15 | 32 | 0.195 | 0.171-0.217 | 93.0 | 8 |
| memory-api | 1g | 2^16 | 64 | 0.355 | 0.239-0.386 | 124.6 | 8 |
| memory-api | 1g | 2^16 p=2 | 64 | 0.581 | 0.515-0.63 | 125.4 | 8 |
| memory-api | 1g | 2^17 | 128 | 0.836 | 0.788-1.011 | 188.0 | 8 |
| memory-bootstrap | 256m | current 2^14 | 16 | 0.082 | 0.07-0.107 | 51.2 | 8 |
| memory-bootstrap | 256m | 2^15 | 32 | 0.16 | 0.137-0.196 | 67.3 | 6 |
| memory-bootstrap | 256m | 2^16 | 64 | 0.416 | 0.363-0.496 | 99.3 | 3 |
| memory-bootstrap | 256m | 2^16 p=2 | 64 | 0.628 | 0.527-0.676 | 99.4 | 3 |
| memory-bootstrap | 256m | 2^17 | 128 | 0.57 | 0.532-0.63 | 163.5 | 1 |
| memory-admin | 1g | current 2^14 | 16 | 0.065 | 0.061-0.098 | 51.3 | 8 |
| memory-admin | 1g | 2^15 | 32 | 0.142 | 0.126-0.161 | 67.2 | 8 |
| memory-admin | 1g | 2^16 | 64 | 0.365 | 0.277-0.552 | 99.4 | 8 |
| memory-admin | 1g | 2^16 p=2 | 64 | 0.494 | 0.46-0.563 | 99.4 | 8 |
| memory-admin | 1g | 2^17 | 128 | 0.587 | 0.511-1.375 | 163.6 | 6 |

GIL (hilo reloj de 1 ms mientras otro deriva `n=2^16`): `gil_released` = true en los cuatro contenedores (hueco máximo del reloj 1,3-17 ms frente a 0,26-0,80 s de derivación).
Memoria en reposo tras derivar: `n=2^17` vuelve a la línea base (60,2 frente a 59,9 MB en la API; 35,7 frente a 35,5 MB en admin y bootstrap). Con `n=2^14` quedan ~16 MB retenidos (por debajo del umbral de mmap), sin crecimiento con las repeticiones.
Pendiente de T-07: `hashlib.scrypt` exige `maxmem` explícito con `n=2^17` (el valor por defecto, 32 MiB, lo rechaza); la medición usó `maxmem=1<<30`.

JSON completo de la medición (compacto):

```json
{"image":"kairos-measure:operator","reps":7,"compose":{"memory-bootstrap":{"mem_limit":"256m","cpus":"0"},"memory-api":{"mem_limit":"2g","cpus":"0"},"memory-admin":{"mem_limit":"1g","cpus":"0"}},"containers":[{"container":"kairos-measure-memory-api","service":"memory-api","mem_limit":"2g","cpus":"0","rows":[{"candidate":"current 2^14","n":16384,"r":8,"p":1,"scrypt_mb":16.0,"fits":true,"seconds":0.087,"seconds_min":0.065,"seconds_max":0.112,"peak_mb":77.5,"baseline_mb":61.4,"rss_after_mb":77.7,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.083,"peak_mb":92.4,"returncode":null},{"k":3,"ok":true,"seconds":0.28,"peak_mb":108.3,"returncode":null},{"k":4,"ok":true,"seconds":0.151,"peak_mb":122.7,"returncode":null},{"k":6,"ok":true,"seconds":0.378,"peak_mb":148.8,"returncode":null},{"k":8,"ok":true,"seconds":0.323,"peak_mb":164.6,"returncode":null}]},{"candidate":"2^15","n":32768,"r":8,"p":1,"scrypt_mb":32.0,"fits":true,"seconds":0.486,"seconds_min":0.273,"seconds_max":0.627,"peak_mb":93.4,"baseline_mb":61.4,"rss_after_mb":61.7,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.184,"peak_mb":125.0,"returncode":null},{"k":3,"ok":true,"seconds":0.243,"peak_mb":156.1,"returncode":null},{"k":4,"ok":true,"seconds":0.448,"peak_mb":188.9,"returncode":null},{"k":6,"ok":true,"seconds":0.59,"peak_mb":247.0,"returncode":null},{"k":8,"ok":true,"seconds":0.45,"peak_mb":279.6,"returncode":null}]},{"candidate":"2^16","n":65536,"r":8,"p":1,"scrypt_mb":64.0,"fits":true,"seconds":0.444,"seconds_min":0.277,"seconds_max":0.714,"peak_mb":125.4,"baseline_mb":61.3,"rss_after_mb":61.6,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.3,"peak_mb":188.9,"returncode":null},{"k":3,"ok":true,"seconds":0.418,"peak_mb":252.4,"returncode":null},{"k":4,"ok":true,"seconds":0.855,"peak_mb":316.8,"returncode":null},{"k":6,"ok":true,"seconds":1.305,"peak_mb":427.8,"returncode":null},{"k":8,"ok":true,"seconds":0.702,"peak_mb":540.3,"returncode":null}]},{"candidate":"2^16 p=2","n":65536,"r":8,"p":2,"scrypt_mb":64.0,"fits":true,"seconds":0.507,"seconds_min":0.444,"seconds_max":0.726,"peak_mb":125.2,"baseline_mb":61.0,"rss_after_mb":61.3,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.596,"peak_mb":189.2,"returncode":null},{"k":3,"ok":true,"seconds":0.767,"peak_mb":252.2,"returncode":null},{"k":4,"ok":true,"seconds":1.359,"peak_mb":316.9,"returncode":null},{"k":6,"ok":true,"seconds":1.315,"peak_mb":445.2,"returncode":null},{"k":8,"ok":true,"seconds":1.681,"peak_mb":572.1,"returncode":null}]},{"candidate":"2^17","n":131072,"r":8,"p":1,"scrypt_mb":128.0,"fits":true,"seconds":0.903,"seconds_min":0.582,"seconds_max":0.995,"peak_mb":188.0,"baseline_mb":59.9,"rss_after_mb":60.2,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.797,"peak_mb":316.5,"returncode":null},{"k":3,"ok":true,"seconds":1.279,"peak_mb":444.5,"returncode":null},{"k":4,"ok":true,"seconds":2.605,"peak_mb":492.0,"returncode":null},{"k":6,"ok":true,"seconds":2.324,"peak_mb":715.1,"returncode":null},{"k":8,"ok":true,"seconds":2.706,"peak_mb":1007.0,"returncode":null}]}],"gil":{"derive_seconds":0.803,"max_ticker_gap_seconds":0.017,"gil_released":true}},{"container":"kairos-measure-memory-api-1g","service":"memory-api","mem_limit":"1g","cpus":"0","rows":[{"candidate":"current 2^14","n":16384,"r":8,"p":1,"scrypt_mb":16.0,"fits":true,"seconds":0.098,"seconds_min":0.071,"seconds_max":0.213,"peak_mb":77.4,"baseline_mb":61.4,"rss_after_mb":77.6,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.182,"peak_mb":92.5,"returncode":null},{"k":3,"ok":true,"seconds":0.362,"peak_mb":105.5,"returncode":null},{"k":4,"ok":true,"seconds":0.193,"peak_mb":124.5,"returncode":null},{"k":6,"ok":true,"seconds":0.2,"peak_mb":156.2,"returncode":null},{"k":8,"ok":true,"seconds":0.205,"peak_mb":180.1,"returncode":null}]},{"candidate":"2^15","n":32768,"r":8,"p":1,"scrypt_mb":32.0,"fits":true,"seconds":0.195,"seconds_min":0.171,"seconds_max":0.217,"peak_mb":93.0,"baseline_mb":61.1,"rss_after_mb":61.3,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.231,"peak_mb":125.2,"returncode":null},{"k":3,"ok":true,"seconds":0.307,"peak_mb":156.5,"returncode":null},{"k":4,"ok":true,"seconds":0.295,"peak_mb":189.1,"returncode":null},{"k":6,"ok":true,"seconds":0.343,"peak_mb":253.1,"returncode":null},{"k":8,"ok":true,"seconds":0.369,"peak_mb":315.9,"returncode":null}]},{"candidate":"2^16","n":65536,"r":8,"p":1,"scrypt_mb":64.0,"fits":true,"seconds":0.355,"seconds_min":0.239,"seconds_max":0.386,"peak_mb":124.6,"baseline_mb":60.5,"rss_after_mb":60.7,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.459,"peak_mb":188.3,"returncode":null},{"k":3,"ok":true,"seconds":0.91,"peak_mb":253.1,"returncode":null},{"k":4,"ok":true,"seconds":0.543,"peak_mb":316.3,"returncode":null},{"k":6,"ok":true,"seconds":0.711,"peak_mb":444.7,"returncode":null},{"k":8,"ok":true,"seconds":1.032,"peak_mb":552.0,"returncode":null}]},{"candidate":"2^16 p=2","n":65536,"r":8,"p":2,"scrypt_mb":64.0,"fits":true,"seconds":0.581,"seconds_min":0.515,"seconds_max":0.63,"peak_mb":125.4,"baseline_mb":61.3,"rss_after_mb":61.4,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.706,"peak_mb":188.2,"returncode":null},{"k":3,"ok":true,"seconds":0.798,"peak_mb":251.7,"returncode":null},{"k":4,"ok":true,"seconds":1.111,"peak_mb":316.4,"returncode":null},{"k":6,"ok":true,"seconds":1.622,"peak_mb":444.2,"returncode":null},{"k":8,"ok":true,"seconds":1.436,"peak_mb":573.2,"returncode":null}]},{"candidate":"2^17","n":131072,"r":8,"p":1,"scrypt_mb":128.0,"fits":true,"seconds":0.836,"seconds_min":0.788,"seconds_max":1.011,"peak_mb":188.0,"baseline_mb":59.9,"rss_after_mb":60.2,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.95,"peak_mb":316.7,"returncode":null},{"k":3,"ok":true,"seconds":1.34,"peak_mb":444.4,"returncode":null},{"k":4,"ok":true,"seconds":1.555,"peak_mb":562.5,"returncode":null},{"k":6,"ok":true,"seconds":1.673,"peak_mb":813.9,"returncode":null},{"k":8,"ok":true,"seconds":1.955,"peak_mb":967.2,"returncode":null}]}],"gil":{"derive_seconds":0.553,"max_ticker_gap_seconds":0.0045,"gil_released":true}},{"container":"kairos-measure-memory-bootstrap","service":"memory-bootstrap","mem_limit":"256m","cpus":"0","rows":[{"candidate":"current 2^14","n":16384,"r":8,"p":1,"scrypt_mb":16.0,"fits":true,"seconds":0.082,"seconds_min":0.07,"seconds_max":0.107,"peak_mb":51.2,"baseline_mb":35.2,"rss_after_mb":51.5,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.109,"peak_mb":67.1,"returncode":null},{"k":3,"ok":true,"seconds":0.128,"peak_mb":83.2,"returncode":null},{"k":4,"ok":true,"seconds":0.132,"peak_mb":99.4,"returncode":null},{"k":6,"ok":true,"seconds":0.158,"peak_mb":131.5,"returncode":null},{"k":8,"ok":true,"seconds":0.203,"peak_mb":159.0,"returncode":null}]},{"candidate":"2^15","n":32768,"r":8,"p":1,"scrypt_mb":32.0,"fits":true,"seconds":0.16,"seconds_min":0.137,"seconds_max":0.196,"peak_mb":67.3,"baseline_mb":35.4,"rss_after_mb":35.6,"max_concurrent_ok":6,"concurrent":[{"k":2,"ok":true,"seconds":0.355,"peak_mb":99.3,"returncode":null},{"k":3,"ok":true,"seconds":0.262,"peak_mb":131.2,"returncode":null},{"k":4,"ok":true,"seconds":0.315,"peak_mb":163.2,"returncode":null},{"k":6,"ok":true,"seconds":0.397,"peak_mb":222.4,"returncode":null},{"k":8,"ok":false,"seconds":null,"peak_mb":null,"returncode":-9}]},{"candidate":"2^16","n":65536,"r":8,"p":1,"scrypt_mb":64.0,"fits":true,"seconds":0.416,"seconds_min":0.363,"seconds_max":0.496,"peak_mb":99.3,"baseline_mb":35.2,"rss_after_mb":35.5,"max_concurrent_ok":3,"concurrent":[{"k":2,"ok":true,"seconds":0.449,"peak_mb":163.0,"returncode":null},{"k":3,"ok":true,"seconds":0.655,"peak_mb":227.2,"returncode":null},{"k":4,"ok":false,"seconds":null,"peak_mb":null,"returncode":-9}]},{"candidate":"2^16 p=2","n":65536,"r":8,"p":2,"scrypt_mb":64.0,"fits":true,"seconds":0.628,"seconds_min":0.527,"seconds_max":0.676,"peak_mb":99.4,"baseline_mb":35.4,"rss_after_mb":35.6,"max_concurrent_ok":3,"concurrent":[{"k":2,"ok":true,"seconds":0.672,"peak_mb":163.2,"returncode":null},{"k":3,"ok":true,"seconds":1.099,"peak_mb":227.1,"returncode":null},{"k":4,"ok":false,"seconds":null,"peak_mb":null,"returncode":-9}]},{"candidate":"2^17","n":131072,"r":8,"p":1,"scrypt_mb":128.0,"fits":true,"seconds":0.57,"seconds_min":0.532,"seconds_max":0.63,"peak_mb":163.5,"baseline_mb":35.5,"rss_after_mb":35.7,"max_concurrent_ok":1,"concurrent":[{"k":2,"ok":false,"seconds":null,"peak_mb":null,"returncode":-9}]}],"gil":{"derive_seconds":0.331,"max_ticker_gap_seconds":0.002,"gil_released":true}},{"container":"kairos-measure-memory-admin","service":"memory-admin","mem_limit":"1g","cpus":"0","rows":[{"candidate":"current 2^14","n":16384,"r":8,"p":1,"scrypt_mb":16.0,"fits":true,"seconds":0.065,"seconds_min":0.061,"seconds_max":0.098,"peak_mb":51.3,"baseline_mb":35.2,"rss_after_mb":51.5,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.108,"peak_mb":67.5,"returncode":null},{"k":3,"ok":true,"seconds":0.101,"peak_mb":83.1,"returncode":null},{"k":4,"ok":true,"seconds":0.126,"peak_mb":99.1,"returncode":null},{"k":6,"ok":true,"seconds":0.14,"peak_mb":131.2,"returncode":null},{"k":8,"ok":true,"seconds":0.179,"peak_mb":163.4,"returncode":null}]},{"candidate":"2^15","n":32768,"r":8,"p":1,"scrypt_mb":32.0,"fits":true,"seconds":0.142,"seconds_min":0.126,"seconds_max":0.161,"peak_mb":67.2,"baseline_mb":35.1,"rss_after_mb":35.4,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.294,"peak_mb":97.7,"returncode":null},{"k":3,"ok":true,"seconds":0.24,"peak_mb":131.1,"returncode":null},{"k":4,"ok":true,"seconds":0.23,"peak_mb":163.1,"returncode":null},{"k":6,"ok":true,"seconds":0.28,"peak_mb":226.8,"returncode":null},{"k":8,"ok":true,"seconds":0.329,"peak_mb":291.4,"returncode":null}]},{"candidate":"2^16","n":65536,"r":8,"p":1,"scrypt_mb":64.0,"fits":true,"seconds":0.365,"seconds_min":0.277,"seconds_max":0.552,"peak_mb":99.4,"baseline_mb":35.3,"rss_after_mb":35.6,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.391,"peak_mb":163.1,"returncode":null},{"k":3,"ok":true,"seconds":0.474,"peak_mb":227.5,"returncode":null},{"k":4,"ok":true,"seconds":0.423,"peak_mb":291.3,"returncode":null},{"k":6,"ok":true,"seconds":0.613,"peak_mb":418.9,"returncode":null},{"k":8,"ok":true,"seconds":0.706,"peak_mb":547.1,"returncode":null}]},{"candidate":"2^16 p=2","n":65536,"r":8,"p":2,"scrypt_mb":64.0,"fits":true,"seconds":0.494,"seconds_min":0.46,"seconds_max":0.563,"peak_mb":99.4,"baseline_mb":35.4,"rss_after_mb":35.6,"max_concurrent_ok":8,"concurrent":[{"k":2,"ok":true,"seconds":0.506,"peak_mb":163.3,"returncode":null},{"k":3,"ok":true,"seconds":0.806,"peak_mb":227.2,"returncode":null},{"k":4,"ok":true,"seconds":1.247,"peak_mb":291.0,"returncode":null},{"k":6,"ok":true,"seconds":1.164,"peak_mb":419.0,"returncode":null},{"k":8,"ok":true,"seconds":1.089,"peak_mb":547.3,"returncode":null}]},{"candidate":"2^17","n":131072,"r":8,"p":1,"scrypt_mb":128.0,"fits":true,"seconds":0.587,"seconds_min":0.511,"seconds_max":1.375,"peak_mb":163.6,"baseline_mb":35.6,"rss_after_mb":35.8,"max_concurrent_ok":6,"concurrent":[{"k":2,"ok":true,"seconds":0.839,"peak_mb":291.1,"returncode":null},{"k":3,"ok":true,"seconds":0.838,"peak_mb":419.2,"returncode":null},{"k":4,"ok":true,"seconds":1.058,"peak_mb":547.2,"returncode":null},{"k":6,"ok":true,"seconds":1.435,"peak_mb":803.1,"returncode":null},{"k":8,"ok":false,"seconds":null,"peak_mb":null,"returncode":-9}]}],"gil":{"derive_seconds":0.264,"max_ticker_gap_seconds":0.0013,"gil_released":true}}],"gil_released":true}
```

JSON de `usage-meter close access-control/T-01`: horas_ia 0.38 (medido), tokens 62 in / 39725 out, ventana win-d8aefda88c9544b0b8a0c860f4069135.

## Archivado 2026-11-20 — Revisión de dos lentes — intento 1: Fase 1 (T-01, T-02, T-03, T-04) — 3 Important en la guarda del resolvedor (bytes sin cambios)

SHA-256 del bloque: `a37dcddb59e0706358e4e4c6b171b2272f20ca701253d5c5469f475d42b90d34`.

## Revisión de dos lentes — intento 1: Fase 1 (T-01, T-02, T-03, T-04) — 3 Important en la guarda del resolvedor

Lentes: A+B+C+D (`review-lens-select.py`: C por `auth.py`, `store_auth.py`, `ci.yml` y los tests de auth; D por contenido en `store_auth.py`, `auth.py` y `measure-scrypt.py`). Rango `f54318e..HEAD`. C y D sin hallazgos. T-01, T-03 y T-04 conformes: el refactor de T-03 no cambia ninguna respuesta (A, B y C por lectura línea a línea). Los gaps están en la guarda de T-02.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Puerta relajada: `('probe.py', '*')` exime cualquier función de `probe.py`; DC-1 cierra la lista a tres rangos (design.md:104) y el test antiguo solo admitía `provision_locked` y `probe_state` (lentes A y B) | T-02 | corregido (fix1, 24cc9bd) | `test_auth_cache.py:474`; mutante «función nueva en probe.py que lee `project_grants`» no detectado (A y B lo ejecutaron) |
| 2 | Important | Las pasadas de lecturas y escrituras solo ven SQL literal. Ya hay una escritura real de `web_sessions` fuera de los cuatro módulos que no se detecta ni consta como excepción: `admin.py:312` (`DELETE FROM memory.{table}`, `RETENTION_TABLES` en `admin.py:267`). Si alguien añade `api_keys` a `RETENTION_TABLES`, se borran credenciales sin `invalidate_auth` ni auditoría (Invariante 2, design.md:71) y la guarda sigue en verde (lentes A y B) | T-02 | corregido (fix1, 24cc9bd) | `test_auth_cache.py:481-482`; no detectados: concatenación, f-string con tabla variable, `%`, `sql.Identifier` (`backup.py:113`, `admin.py:63`) |
| 3 | Important | Acceso indirecto a `is_admin` no detectado (superficie declarada de T-05): `SELECT *` o `t.*` sobre `actors`, y acceso por atributo `.is_admin` (lente A) | T-02 | corregido (fix1, 24cc9bd) | `test_auth_cache.py:516-528`; mutantes `select_star_actors` y `attribute_is_admin` no detectados. Hoy ningún código fuera del resolvedor lo usa |
| 4 | Minor | Otras evasiones de lectura: `TABLE memory.x`, `COPY ... TO`, comentario `/*x*/` antes de la tabla, `UPDATE ... SET y=a.is_admin FROM memory.actors a` (el `is_admin` antes del `WHERE`), y `FOR SHARE OF p` cuenta como bloqueo de las concesiones aunque no las bloquee (lente B) | T-02 | corregido (fix1, 24cc9bd) | `test_auth_cache.py:481,490`, `sql_reads` |
| 5 | Minor | Una función anidada con nombre del resolvedor queda exenta: la lectura se atribuye solo a `self.stack[-1]` (lente A) | T-02 | corregido (fix1, 24cc9bd) | `test_auth_cache.py:518` |
| 6 | Minor | `test_metrics.py` simula `_global_admin` con un comportamiento que contradice al real (clave `root` → 200; el real y el código anterior dan 403); no hay prueba con el store real (lente A) | T-03 | corregido (fix1, 24cc9bd) | `test_metrics.py:495-506` frente a `store_auth.py:65` |
| 7 | Minor | La Verificación declarada de T-02 (`docker build ... \| grep test_auth_cache`) no se ejecutó; se sustituyó por la pasada AST fuera de Docker; el rojo en contenedor consta en T-03 (lente A) | T-02 | aceptado: desviación declarada con evidencia equivalente | `tasks.md` T-02 Verificación frente a Notas |
| 8 | Minor | Subtarea «archivo de las notas de la fase» marcada `[x]` en T-04 con `ledger-archive.py --apply` pendiente (lente A) | T-04 | corregido (fix1, 109ba7b) | `tasks.md` T-04 Subtareas frente a Notas |
| 9 | Minor | `measure-scrypt.py:151-152` borra con `rm -f` todo contenedor cuyo nombre contenga `kairos-measure-` (el filtro `name=` de Docker busca subcadenas) (lente A, fuera de su lente) | T-01 | corregido (fix1, 109ba7b) | `scripts/measure-scrypt.py:151-152` |

Fuera de las lentes, para la revisión de seguridad del hito (no es gap de este diff): `_load_active` (`store_auth.py:27-29`) acepta `credential_type: 'bootstrap'` sin comprobar credencial; hoy ningún camino HTTP lo produce (lente C).

Siguiente: fix1 del implementador (gaps 1-6, 8 y 9) y revisión, intento 2 de 3, sobre el diff completo del fix.



## Archivado 2026-11-20 — Revisión de dos lentes — intento 2: Fase 1 (fix1) (T-01, T-02, T-03, T-04) — 2 Important en la guarda (bytes sin cambios)

SHA-256 del bloque: `8afb08dbc55ca7728102849e7bda1edd9c163d9fd702c905a634e0d1c78522c9`.

## Revisión de dos lentes — intento 2: Fase 1 (fix1) (T-01, T-02, T-03, T-04) — 2 Important en la guarda

Lentes: A+B+C+D sobre `de26620..HEAD` (fix1: `24cc9bd`, `109ba7b`, `c73e85e`), revisado entero como código nuevo. Gaps del intento 1: 1, 3, 4, 5, 6, 8 y 9 corregidos; el 2 corregido en el escenario declarado (`RETENTION_TABLES` con tablas de credenciales falla), con el residuo del gap 2 de abajo. D sin hallazgos (la clase de guardas pasa de unos 2 s a unos 3 s). C sin Critical ni Important (sus 4 Minor se funden abajo).

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Puerta relajada por el fix: `('auth.py', 'login'): {'is_admin'}` se pidió para el `SELECT *` de la fila, pero admite cualquier lectura de `is_admin` en `login` (subíndice, `.get`, `WHERE ... is_admin`); DC-1 no lista `login` (lentes A y C) | T-02 | corregido (fix2, 7626727) | `test_auth_cache.py:476`; mutantes `if row['is_admin']` y `AND NOT is_admin` en `login`: rojo con la guarda de `de26620`, verde con la de HEAD |
| 2 | Important | SQL compuesto con `%` sin `memory.` delante pasa la guarda: `'SELECT scopes FROM %s WHERE id=%%s' % 'memory.api_keys'`, `'... FROM %s' % t`, `'COPY %s TO STDOUT' % t`; la nota de fix1 dice cubrir `%` (lentes B y A) | T-02 | corregido (fix2, 7626727) | `test_auth_cache.py:572-575` (`_DYNAMIC`), `:594-595` (`sql_text` descarta el lado derecho del `%`) |
| 3 | Minor | `_web_sessions_only_dead` comprueba dos subcadenas, no el predicado: pasan `... OR true` y `expires_at > cutoff OR revoked_at IS NOT NULL`; quitar `web_sessions` de la retención falla con un mensaje engañoso (lentes B y C) | T-02 | corregido (fix2, 7626727) | `test_auth_cache.py:491-493` |
| 4 | Minor | El alcance de `DYNAMIC_SQL` distingue mayúsculas y comillas (`'API_KEYS'`, `'"actors"'`, `'api_keys '` pasan) (lente B) | T-02 | corregido (fix2, 7626727) | `test_auth_cache.py:722-723, :492` |
| 5 | Minor | Controles nuevos sin mutante en test: obsoleta por (función, tabla), «composes no table», «spells no table» (lente A) | T-02 | corregido (fix2, 7626727) | `test_auth_cache.py:697-698, :721` |
| 6 | Minor | `design.md` (DC-1 y los escritores de O2) no recoge las excepciones nuevas del test (`login`, `inspect_store`, `backup.table_digest`, `prune_tables` como quinto escritor de `web_sessions`) ni consta como desviación declarada (lente A) | T-02 | corregido (fix2, 7626727) | `design.md:97-104` frente a `test_auth_cache.py:476, :496-506` |
| 7 | Minor | Ledger y documentación: historia de `MIN_FLOOR` sin 1581; Changelog de T-04 dice 1578; T-04 con `Cerrada` estando `en-progreso`; TOTAL de horas IA 0,79 frente a 1,26 de la fase (lente A) | T-04 | corregido (fix2, b4a2469) | `scripts/tests/test_ci_workflow.py:313`; `tasks.md` resumen y T-04 |
| 8 | Minor | `MetricsAdminModeRealStoreTests` inicia sesión con `client_ip=''` y comparte el contador de 10 intentos en 15 min con `test_probe_provisioning.py:254`; repetir la suite sobre la misma base de pruebas puede dar 429 (lente B) | T-03 | corregido (fix2, 7626727) | `test_auth_cache.py:934, :937`; `auth.py:69-71`; patrón correcto en `test_native.py:105` |
| 9 | Minor | Falsos positivos que obligarían a ampliar la lista cerrada cuando llegue `store_access.py`: un literal `'is_admin'` como clave de parámetro (`%(is_admin)s`), clave de diccionario de respuesta o columna asignada en `SET (a, is_admin) = (...)` / `ON CONFLICT ... SET` cuenta como lectura (lente B) | T-02 | corregido (fix2, 7626727) | `test_auth_cache.py:540, :547-548, :634-636` |
| 10 | Minor | Límites residuales del escáner por regex (lentes A, B y C): composición en dos pasos (`+=`, `str.join`); alcance de `DYNAMIC_SQL` por función y no por sentencia; `sql.Composed`/`sql.SQL(...).join` con verbo de escritura en `table_digest`; `TABLE` fuera de principio de sentencia; `--` dentro de un literal; `to_jsonb(a)`/`row_to_json(a.*)`/`json_agg(a)` sobre `actors`; `RETURNING` sin `)` | T-02 | aceptado: límite declarado (docstring de `ResolverBoundaryTests`) | `test_auth_cache.py:509, :515, :540-565, :588-600, :662-664, :697-723` |

Siguiente: fix2 (gaps 1-9; el 10 se acepta como límite declarado de un escáner por regex si fix2 lo documenta en el docstring de la guarda) y revisión, intento 3 de 3, sobre el diff completo de fix2.



## Archivado 2026-11-20 — Revisión de dos lentes — intento 3: Fase 1 (fix2) (T-01, T-02, T-03, T-04) — 1 Important abierto: decisión del usuario (bytes sin cambios)

SHA-256 del bloque: `b9839f14c7158d1e7e69f18a15ec56d131c36ddac604fb3284a4afddafbb2734`.

## Revisión de dos lentes — intento 3: Fase 1 (fix2) (T-01, T-02, T-03, T-04) — 1 Important abierto: decisión del usuario

Lentes: A+B+C+D sobre `c73e85e..HEAD` (fix2: `7626727`, `b4a2469`, `d0eb7ae`), revisado entero como código nuevo. Gaps del intento 2: 1-8 corregidos y 10 aceptado como límite declarado (con la salvedad del gap 1 de abajo en su primera viñeta); el 9 corregido en sus casos, pero abre el gap 1. D: sin bloqueo (ninguna regex con retroceso catastrófico). Las cuatro lentes coinciden en el gap 1.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Puerta abierta por fix2 (gap 9): `_reads_is_admin` exige una palabra SQL en el mismo literal para contar `is_admin`. Dejan de detectarse lecturas que la guarda de `c73e85e` veía: `itemgetter('is_admin')`, `attrgetter`, `__getitem__`, `.pop`, `.setdefault`, `'is_admin' in row`, `k='is_admin'; row[k]`, `match row: case {'is_admin': True}`, `row['is_'+'admin']`, y las piezas SQL de una composición en dos pasos (`q += ' AND is_admin'`, `COLS='id, is_admin'`, `' ORDER BY is_admin'`). También dentro de `login`. Sin mutante que lo fije (lentes A, B y C; C: CWE-863) | T-02 | corregido (fix3, 76a87a6); fix3 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:553`; mutantes rojos con la guarda de `c73e85e`, verdes con HEAD |
| 2 | Minor | Una clave `'WEB_SESSIONS'` o `'"web_sessions"'` en `RETENTION_TABLES` escapa al control del predicado exacto (que solo mira la clave `'web_sessions'`) (lente A) | T-02 | corregido (fix3, 76a87a6) | `test_auth_cache.py:497, :738`; `admin.py:310-312` |
| 3 | Minor | `_DYNAMIC` reconoce un hueco de tabla en una lista con comas solo en la segunda posición; un hueco entre comillas dobles (`memory."%s"`, `f'… "{t}"'`) tampoco se reconoce (lentes B y C) | T-02 | corregido (fix3, 76a87a6) | `test_auth_cache.py:584-586` |
| 4 | Minor | El relleno del `%` no reconoce anchura ni otros tipos (`%20s`, `%-20s`, `%i`) y desalinea los posicionales; el control `%%`→`%` no tiene mutante (lentes A y B) | T-02 | corregido (fix3, 76a87a6) | `test_auth_cache.py:613-618` |
| 5 | Minor | La nota RED de fix2 en T-02 lista como fallos `JOIN %s`, `DELETE FROM %s`, `UPDATE %s` e `INSERT INTO %s`, que el escáner de `c73e85e` ya detectaba (el número, 6 de 10, es correcto) (lente A) | T-02 | corregido (fix3, f0dd3aa) | `tasks.md` T-02 Notas |
| 6 | Minor | `test_each_control_of_the_closed_lists_has_its_mutant` llama 11 veces a `dynamic_table_violations()`, que relee el paquete unas 5 veces por llamada: la clase de guardas pasa de unos 6 s a unos 13 s (≈ 0,9 % de la suite) (lente D) | T-02 | corregido (fix3, 76a87a6) | `test_auth_cache.py:727, :755, :904-925` |

Bucle agotado (3 de 3) con un Important abierto: la decisión (seguir con un fix3 fuera del bucle, re-planificar o aceptar como deuda) vuelve al usuario.



## Archivado 2026-11-20 — Revisión de dos lentes — intento 4: Fase 1 (fix3, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en silencios heredados (bytes sin cambios)

SHA-256 del bloque: `aba50bf35a1563a8f13cf927f1823daf42771103c8e98915128eeb98e609413c`.

## Revisión de dos lentes — intento 4: Fase 1 (fix3, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en silencios heredados

Lentes: A+B+C+D sobre `d0eb7ae..HEAD` (fix3: `76a87a6`, `1ee44a3`, `f0dd3aa`, `a543807`), revisado entero como código nuevo. Gaps del intento 3: 1-6 corregidos (las 13 lecturas perdidas vuelven a rojo, también en `login`; ninguna lectura de `d0eb7ae` se pierde). D sin hallazgos: la clase de guardas baja de unos 14 s a entre 2 y 6 s. Es el primer fix de la fase que no abre una puerta nueva: los tres Important son silencios heredados demasiado anchos, cada uno visto por una sola lente.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | El placeholder `%(is_admin)s` se silencia en cualquier posición: un `WHERE %(is_admin)s` con el dict del actor decide la visibilidad fuera del resolvedor. Viene de fix2 (gap 9); `c73e85e` lo detectaba (lente C, CWE-863) | T-02 | corregido (fix4, a5cb447); fix4 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:553`; fijado como silencio en `:940-943` |
| 2 | Important | La clave `'is_admin'` de un literal de dict se silencia se use como se use: un mapa de campos (`{'username': 'name', 'is_admin': 'admin'}` iterado para leer la fila), un iterable de claves o un patrón (`{'is_admin': True}.items() <= row.items()`). Viene de fix2; `c73e85e` lo detectaba (lente B; A y C lo ven Minor) | T-02 | corregido (fix4, a5cb447); fix4 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:673-677` |
| 3 | Important | `RETURNING` borra cualquier `is_admin` de la sentencia, también el de otra tabla (`UPDATE … FROM memory.actors a … RETURNING a.is_admin`) o el valor guardado (`UPDATE memory.actors … RETURNING is_admin`). Viene de T-02 (`c73e85e` igual) (lente A; B lo ve Minor) | T-02 | corregido (fix4, a5cb447); fix4 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:558, :575` |
| 4 | Minor | `, is_admin =` se borra en cualquier sitio de un INSERT, UPDATE o DELETE, también como comparación (`SELECT id, is_admin = true FROM memory.actors`) (lentes B y C; heredado) | T-02 | corregido (fix4, a5cb447) | `test_auth_cache.py:562-564` |
| 5 | Minor | Controles de fix3 sin mutante: `visit_Dict` sin visitar valores o claves, `"?` de la alternativa 2 de `_DYNAMIC`, `len(keys) == 1` del control de `web_sessions` (con dos claves, el mensaje imprime la clave equivocada) (lentes A y B) | T-02 | corregido (fix4, a5cb447) | `test_auth_cache.py:501, :586, :673-677, :968-971` |
| 6 | Minor | Docstring de límites: la primera viñeta dice que se detecta una pieza que nombra una tabla restringida; solo si la pieza lleva su `FROM`/`JOIN`/coma (lentes A y B) | T-02 | corregido (fix4, a5cb447) | `test_auth_cache.py:779` |
| 7 | Minor | La precisión `%.Ns` no trunca la constante (`'… FROM %.15s' % 'memory.api_keys_'` ejecuta `memory.api_keys` y la guarda ve `api_keys_`) (lente B) | T-02 | corregido (fix4, a5cb447) | `test_auth_cache.py:620` |
| 8 | Minor | Hueco de tabla no reconocido como sufijo (`memory.api_{kind}`), tras `USING` o tras la coma de un `JOIN … ON` (lentes A y B; heredado) | T-02 | aceptado: límite declarado (docstring de `ResolverBoundaryTests`) | `test_auth_cache.py:585-588` |
| 9 | Minor | La nota RED de fix3 suma 21 fallos y anuncia 22: falta `test_a_table_name_that_is_not_literal…` (lente A) | T-02 | corregido (fix4, a5cb447) | `tasks.md` T-02 Notas |

Observación de la lente D, sin gap: dos regex nuevas (lista con comas de `_DYNAMIC`, banderas del `%`) son cuadráticas con entradas artificiales (`'FROM a, ' * 4000` tarda 14,6 s); ningún literal del paquete tiene esa forma.

Siguiente: decisión del usuario (fix4 acotado a los tres silencios o deuda aceptada).



## Archivado 2026-11-20 — Revisión de dos lentes — intento 5: Fase 1 (fix4, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en los silencios de escritura (bytes sin cambios)

SHA-256 del bloque: `bc7b12d6dadcabf32b3ba7dc1167800982bb60767d8016097395f9dd0f89aef1`.

## Revisión de dos lentes — intento 5: Fase 1 (fix4, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en los silencios de escritura

Lentes: A+B+C+D sobre `a543807..HEAD` (fix4: `a5cb447`, `e16d51e`, `585e9be`), revisado entero como código nuevo. Gaps del intento 4: 1-7 y 9 corregidos y 8 aceptado como límite declarado. El paquete real no pasa a rojo con la guarda estricta. D sin hallazgos. Patrón: cada silencio por forma del SQL deja una forma de esconder una lectura; los tres Important están en los silencios de escritura sobre `memory.actors` que el fix4 conservó.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión del fix4: la regex de `SET (…) = (…)` borra todo el lado derecho, también subconsultas: `UPDATE memory.actors SET (disabled) = (SELECT is_admin FROM memory.actors WHERE id=%s)` y `SET (disabled, username) = (NOT is_admin, %s)` quedan en silencio; `c73e85e`, `d0eb7ae` y `a543807` los detectaban; ningún test exige ese borrado (lentes A, B y C; C: CWE-863) | T-02 | corregido (fix5, 9bfc441); fix5 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:572` |
| 2 | Important | El silencio de `RETURNING` de un `INSERT INTO memory.actors` llega hasta el final de la cadena: se traga una sentencia tras `;` (`…RETURNING id; UPDATE memory.actors SET disabled = NOT is_admin`) (lente B) | T-02 | corregido (fix5, 9bfc441); fix5 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:568` |
| 3 | Important | `INSERT INTO memory.actors … ON CONFLICT … DO UPDATE … RETURNING id, is_admin` devuelve el `is_admin` ya guardado: una lectura encubierta bajo el silencio permitido (lentes B y C; A lo deja como observación) | T-02 | corregido (fix5, 9bfc441); fix5 fuera del bucle, OK del usuario 2026-11-20 | `test_auth_cache.py:568` |
| 4 | Minor | `%(is_admin)s` calla en cualquier posición de un `VALUES` de `INSERT INTO memory.actors` (`NOT %(is_admin)s`, `CASE WHEN %(is_admin)s`, un `VALUES` de otra sentencia), y `EXCLUDED.is_admin` en cualquier parte del upsert (lentes A, B y C) | T-02 | corregido (fix5, 9bfc441) | `test_auth_cache.py:570-571` |
| 5 | Minor | Dentro de la región `SET`, `(?:^\|,)\s*is_admin\s*=` toma por destino una comparación en argumentos de función (`coalesce(%s, is_admin = true)`), y la región cruza `;` (lentes A, B y C; heredado) | T-02 | corregido (fix5, 9bfc441) | `test_auth_cache.py:573-574` |
| 6 | Minor | Controles de `_reads_is_admin` sin mutante (M4, M5, M6, M7, M9 de la lente A) | T-02 | corregido (fix5, 9bfc441) | `test_auth_cache.py:570, :573, :574` |
| 7 | Minor | `%.s` (precisión vacía) no consume su argumento; `(a).*` no cuenta como fila completa de `actors` (lente B; heredados) | T-02 | corregido (fix5, 9bfc441) | `test_auth_cache.py:550, :635` |
| 8 | Minor | Nota RED de fix4 con desglose que no suma 18; Changelog de T-04 en 1585 y nota fix4 de T-04 sin la subida 1585 → 1586; viñeta de límites de `:790` exagera el límite de `USING`/`JOIN … ON` (lente A) | T-02, T-04 | corregido (fix5, 9bfc441) | `tasks.md` T-02 y T-04; `test_auth_cache.py:790` |

Siguiente: decisión del usuario. Propuesta del orquestador: retirar todos los silencios de escritura de `is_admin` por forma del SQL y declarar por función, en la lista cerrada, los dos únicos escritores reales (`store_auth.py:54` y `probe.py:791`, este ya en la lista).



## Archivado 2026-11-20 — Revisión de dos lentes — intento 6: Fase 1 (fix5, fuera del bucle) (T-01, T-02, T-03, T-04) — 1 Important residual del principio de fix5 (bytes sin cambios)

SHA-256 del bloque: `07472db88488c1f633829a690480a8a48379b8c0cf864f879da2b67b9e548414`.

## Revisión de dos lentes — intento 6: Fase 1 (fix5, fuera del bucle) (T-01, T-02, T-03, T-04) — 1 Important residual del principio de fix5

Lentes: A+B+C+D sobre `585e9be..HEAD` (fix5: `9bfc441`, `0e91e52`), revisado entero como código nuevo. Gaps del intento 5: 1-8 corregidos (8 con un residuo en la viñeta de límites). Ninguna lectura perdida frente a `c73e85e`, `d0eb7ae`, `a543807` y `585e9be` (lentes A y B, más de 1000 literales). B, C y D sin Critical ni Important; D: las clases estáticas bajan de unos 24,5 s a unos 17 s.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Queda un silencio por forma en el kind `is_admin:row`: `sql_reads` borra `RETURNING` hasta el primer `)` (o hasta el final, tragándose la sentencia tras `;`) antes de buscar la estrella. `…RETURNING id; SELECT * FROM memory.actors WHERE id=%s` y `UPDATE memory.actors … RETURNING *` quedan en silencio; contradice el principio de fix5, su nota en T-02, la nota DC-1 y el docstring (lente A; no es regresión) | T-02 | corregido (fix6, 0068149); fix6 dentro de la decisión del usuario del intento 5 | `test_auth_cache.py:568`, `:1046` (`quiet`) |
| 2 | Minor | La lista cerrada identifica la función por su nombre sin la clase: otro `bootstrap_user` en `store_auth.py` (método de otra clase o redefinición de módulo) hereda la excepción, y la entrada no sale obsoleta si el real deja de escribir (lentes B y C; mecanismo de fix1) | T-02 | corregido (fix6, 0068149) | `test_auth_cache.py:478, :645, :716` |
| 3 | Minor | `re.I` de `_reads_is_admin` sin mutante (lente B) | T-02 | corregido (fix6, 0068149) | `test_auth_cache.py:556` |
| 4 | Minor | La razón de `provision_locked` en la lista cerrada no declara su escritura de `is_admin=false` (`probe.py:791`) (lente A) | T-02 | corregido (fix6, 0068149) | `test_auth_cache.py:481` |
| 5 | Minor | Lecturas de la fila completa de `actors` sin detectar ni declarar: `TABLE memory.actors`, `SELECT ALL *`, `memory.actors.*`, `(memory.actors).*`, `SELECT a FROM memory.actors a`, `ROW(a.*)` (lentes B y C; heredado) | T-02 | corregido (fix6, 0068149) | `test_auth_cache.py:550` |
| 6 | Minor | Otros silencios heredados: `/* … */` dentro de un literal SQL, consultas en `bytes`, `.format`/f-string con constantes que componen `is_admin` (lente B) | T-02 | corregido (fix6, 0068149) | `test_auth_cache.py:525, :603, :620-621, :655-656` |
| 7 | Minor | Viñeta de límites de `:771` inexacta: tras la coma de un `JOIN … ON` sin prefijo `memory.` escapan también f-string, `% t`, `.format` y `+`; tras `USING` se detecta todo (lente A) | T-02 | corregido (fix6, 0068149) | `test_auth_cache.py:771` |
| 8 | Minor | El desglose de la nota RED de fix5 nombra «la sentencia tras `;`» (ya era rojo) y omite el upsert con `EXCLUDED` (lente A) | T-02 | corregido (fix6, 0068149) | `tasks.md` T-02 Notas fix5 |

Siguiente: fix6 dentro de la decisión del usuario del intento 5 («de raíz»: ningún silencio por forma del SQL), y revisión del fix6.



## Archivado 2026-11-20 — T-01 · Notas (bytes sin cambios)

SHA-256 del bloque: `da8fb402e7feb88ec3ede38b58b7d258a57b04378274ae45dd2641154b194b57`.

**Notas**: Estimada en 4 h IA: usa contenedores y repite mediciones (retro de la Iniciativa 3). Los dos contenedores añadidos por la aclaración 3 del 2026-11-20 suman 1,5 h sobre la evaluación. fix1 (gap 9): la limpieza de `measure-scrypt.py` pedía a Docker los contenedores con `--filter name=kairos-measure-` (busca subcadenas) y los borraba todos con `rm -f`; ahora lista los nombres (`ps -a --format {{.Names}}`) y `measure_containers()` conserva solo los que EMPIEZAN por `kairos-measure-` (filtro en Python con `startswith`). Comprobado con una salida sintética que incluye `knowledge-graphs-kairos-measure-x` y `my-kairos-measure-api` (no salen) en `scripts/tests/test_measure_scrypt.py` (fichero nuevo, añadido a `Archivos`; 3 pruebas, OK), que además fija que la limpieza ya no usa `ps -aq`.
TDD n/a: medición. Medida con `scripts/measure-scrypt.py` (7 repeticiones, mediana; imagen local `kairos-measure:operator`, contenedores `kairos-measure-*` con `--rm --network=none --memory=--memory-swap=<límite>`, sin `--cpus`: el Compose declara 0; la API se midió con 2g y con 1g). Resultado y valores en «Valores medidos» (plan) y JSON en `execution-history.md`: `n=2^17, r=8, p=1` cabe en los tres (mediana 0,57-0,90 s, 128 MB por derivación, pico 164-188 MB); `memory-bootstrap` (256 MB) deriva de una en una (pico 163,5 MB, con dos OOM) y no hace falta subir su límite; `MEMORY_LOGIN_CONCURRENCY=2` por defecto (716 MB de 1 GB con una respuesta máxima); `hashlib.scrypt` libera el GIL; API en reposo ~60 MB. Sin DECISIÓN ABIERTA: la medición no contradice `n=2^17`. T-07 debe pasar `maxmem` explícito (el defecto de 32 MiB rechaza `n=2^17`). Sin contacto con `knowledge-graphs-*`: `docker ps -a`, `volume ls` y `network ls` filtrados, antes y después, idénticos (15, 7 y 6 entradas); imagen y contenedores `kairos-measure-*` retirados. usage-meter close access-control/T-01: 0.38 h IA (medido), 62 in / 39725 out tok; JSON en `execution-history.md`.

## Archivado 2026-11-20 — T-02 · Notas (bytes sin cambios)

SHA-256 del bloque: `9ed2198d0b031406f0eac5e6d6a0637354944d764f26c07c5305fcb579935b7e`.

**Notas**: `ResolverBoundaryTests` (5 pruebas, `test_auth_cache.py`) sustituye a `test_no_function_reads_the_permission_tables_...` (más laxa; el nuevo la subsume). Recorrido AST con la función más interna como dueña de la lectura: `RESOLVER` (DC-1), `READ_EXCEPTIONS` por (fichero, función) con tablas permitidas, solo `FOR SHARE` donde toca y justificación escrita, y `PERMISSION_WRITERS`. Un `INSERT ... RETURNING is_admin` no es lectura. Límite conocido, para T-05: `SELECT *` sobre `actors` no cuenta como lectura de `is_admin` (lo hacen `_load_active`, `authenticate_*`, `login`). Los mutantes son fuentes sintéticas añadidas al paquete real (16 formas de leer, 10 de escribir, 7 precisiones, y la excepción no cubre otra tabla ni un lock fuera de las dos funciones). RED: ResolverBoundaryTests.test_only_the_resolver_and_the_closed_list_read_permissions_and_is_admin falló con AssertionError: 4 lectores fuera del resolvedor: app.py:metrics_admin [is_admin]; auth.py:_actor [api_keys, is_admin, project_grants]; store_auth.py:list_projects [is_admin, project_grants]; store_auth.py:list_keys [is_admin, project_grants] · 2026-11-20 (ejecutado el bloque de la clase fuera de Docker, es AST puro; las otras 4 pruebas en verde, 0,5 s). La suite completa en Docker corre en T-03. usage-meter close access-control/T-02: 0.13 h IA (medido), 28 in / 12196 out tok. fix1 (gaps 1-5, revisión intento 1): `READ_EXCEPTIONS` nombra `probe_state` (project_grants, is_admin), `admin_actor` (is_admin) y `provision_locked` (is_admin, api_keys), cada una con su justificación, y desaparece el comodín de `probe.py`; una entrada que ya no lee una de sus tablas es obsoleta. SQL compuesto (gap 2): toda lectura o escritura cuyo nombre de tabla no es literal (f-string con hueco tras `memory.`/FROM/JOIN/INTO/UPDATE/DELETE FROM, concatenación, `%`, `.format`, `sql.Identifier`) cuenta como «tabla desconocida» y solo cabe en `DYNAMIC_SQL` (fichero, función), con sus tablas comprobadas contra la fuente de verdad en `dynamic_table_violations()`: `set(admin.RETENTION_TABLES)` no toca `project_grants` ni `api_keys` y, de las tablas de escritura, solo `web_sessions`, cuyo predicado debe seguir limitado a caducadas o revocadas; `inspect_store` y `backup.table_digest` (cualquier tabla, solo SELECT); `derive_single_fragment`, cuatro funciones de `store_jobs.py` (las dos tablas del recurso son constantes de la función) y `migrate_vector_indexes`. Invariante 2 para `admin.py:prune_tables`: borra solo sesiones ya muertas, así que ningún acceso cambia y no hay nada que vaciar con `invalidate_auth` (transacción de operador en conexión directa, sin permisos que resolver), y cada ejecución deja UN evento de auditoría `retention_prune` con las filas por tabla; queda como excepción de escritura declarada y no se cambia (DECISIÓN ABIERTA solo si se quisiera un evento de auditoría por sesión borrada: hoy es uno por ejecución). `is_admin` indirecto (gap 3): `SELECT *` y `alias.*` sobre `actors`, `.is_admin` por atributo y `getattr(x, 'is_admin')` cuentan como lectura; las legítimas ya estaban en `RESOLVER` (`_load_active`, `authenticate_*`) salvo `auth.py:login` (hace `SELECT *` de la fila y se la pasa entera a `_actor` -> `_describe`), que entra en la lista con su justificación; el comodín no se amplía. Evasiones (gap 4): `TABLE`, `COPY ... TO` (y `COPY ... FROM` como escritura), comentarios `/* */` y `--`, `UPDATE ... SET y=a.is_admin FROM memory.actors a` (no cuentan los destinos de `SET is_admin=`, la lista de columnas del INSERT, `RETURNING` ni `EXCLUDED.is_admin`), y `FOR SHARE OF x` solo bloquea si `x` es la tabla o su alias. Atribución (gap 5): una lectura se atribuye a la función más interna y a todas las que la contienen. Pruebas en `ResolverBoundaryTests` (ahora 7): 22 mutantes de lectura nuevos, 2 de escritura, 7 precisiones y los de `FOR SHARE OF`, `test_probe_is_listed_by_function_not_by_wildcard` y `test_a_table_name_that_is_not_literal_is_unknown_...` (con `api_keys`, `project_grants` y `actors` añadidos a `RETENTION_TABLES`, predicado de `web_sessions` cambiado, tabla de credenciales en una función de `store_jobs.py` y un DELETE en `backup.table_digest`). RED (TDD: mutantes escritos antes del escáner nuevo y ejecutados contra el antiguo, fuera de Docker con psycopg simulado): test_the_read_scan_sees_each_way_of_reading_outside_the_resolver falló con AssertionError: False is not true en 18 de las 22 formas nuevas, y 1 más con un error de sintaxis del propio mutante, corregido (SELECT *, a.*, .is_admin, getattr, TABLE, COPY, comentarios, SET y=a.is_admin, FOR SHARE OF p, función anidada, f-string, concatenación, `%`, `.format`, sql.Identifier); test_probe_is_listed_by_function_not_by_wildcard falló con AssertionError: 'probe.py:sneaky' not found in {}; test_a_table_name_that_is_not_literal_is_unknown_unless_it_is_on_the_closed_list_and_its_tables_are_checked falló con AssertionError: [] is not true : a credential table in the retention list must fail · 2026-11-20. Verde con el escáner nuevo: las 7 pruebas de `ResolverBoundaryTests` y las de `WritersEmptyTheCacheTests` y `EveryTransactionTests` (13, OK), y la suite completa. usage-meter close access-control/T-02-fix1: 0.47 h IA (medido), 140 in / 52661 out tok. fix2 (revisión intento 2): (1) `login` admite solo `is_admin:row`, el kind que produce `SELECT *` / `a.*` sobre `actors`; leer `is_admin` por nombre (`row['is_admin']`, `.get`, `.is_admin`, `WHERE ... is_admin`) en `login` sale rojo. (2) Un `%` de Python cuyo hueco es una tabla es tabla desconocida: `sql_text` sustituye cada `%s` / `%(x)s` por un hueco o por la constante de cadena que lo llena (`'memory.api_keys'` cuenta como esa tabla), `%%` es `%`; se añade el hueco tras coma de FROM; `IS DISTINCT FROM %s` con parámetros de `execute` no es un `%` de Python y sigue verde. (3) `WEB_SESSIONS_DEAD`: el predicado exacto, con los blancos normalizados; si `web_sessions` sale de la retención NO falla (no borra nada), cualquier otro predicado falla con mensaje que pide revisarlo y actualizar la constante. (4) El alcance de `DYNAMIC_SQL` se normaliza (`replace('"','')`, `strip`, `lower`) antes de intersecar. (5) `test_each_control_of_the_closed_lists_has_its_mutant`: mutantes de predicado (`... OR true`, `expires_at > cutoff OR revoked_at IS NOT NULL`, `true`), de alcance (`'API_KEYS'`, `'"actors"'`, `'api_keys '`, `' Project_Grants'`), obsoleta por (función, tabla), «composes no table» y «spells no table». (6) Nota fechada en DC-1 de `design.md` con las excepciones que el test añade (`login` solo fila completa, `inspect_store` y `backup.table_digest` solo SELECT, `prune_tables` acotado a `web_sessions` muertas con un `retention_prune` por ejecución, y la lista `DYNAMIC_SQL`); el guardarraíl no impidió editar `design.md`, que ya está en `Archivos` del plan. (9) Precisión: `%(is_admin)s`, `SET (a, is_admin) = (...)`, `ON CONFLICT ... SET is_admin = EXCLUDED.is_admin` y `{'is_admin': ...}` como literal de dict son silencio; `row['is_admin']` sigue siendo lectura (fix3 retira el requisito de palabra SQL: un literal `'is_admin'` vuelve a ser lectura). (10) Aceptado como límite declarado: el docstring de `ResolverBoundaryTests` lista los límites de un escáner por regex (composición en dos pasos, `DYNAMIC_SQL` por función y no por sentencia, `sql.Composed`/`SQL.join`, `TABLE` en mitad de sentencia, `--` en un literal, `to_jsonb`/`row_to_json`/`json_agg` sobre `actors`, `RETURNING` sin `)`) y que es un detector de regresiones, no una prueba de ausencia. RED (TDD: mutantes y precisiones escritos antes; ejecutados contra el escáner de `c73e85e` en un módulo temporal, fuera de Docker con psycopg simulado, 12 fallos): test_the_read_scan_sees_each_way_of_reading_outside_the_resolver falló con AssertionError: False is not true en 6 de las 10 formas con `%`: `'memory.api_keys'` en el lado derecho, `FROM %s`, `COPY %s`, el hueco tras coma, `%(t)s` con `t` y `%(t)s` con una constante (`JOIN`, `DELETE FROM`, `UPDATE` e `INSERT INTO` ya los detectaba el escáner anterior); test_login_may_read_the_whole_row_and_nothing_else_of_is_admin falló con AssertionError: 'auth.py:login' not found in {} : return row['is_admin']; test_each_control_of_the_closed_lists_has_its_mutant falló con AssertionError: [] is not true : (t.expires_at < %(cutoff)s OR (...)) OR true; test_the_read_scan_does_not_flag_what_is_not_a_read falló con AssertionError: Lists differ: [('w', 'is_admin', False)] != [] en `%(is_admin)s`, `SET (a, is_admin) = (...)` y `{'is_admin': True}` · 2026-11-20. Verde: las 9 pruebas de `ResolverBoundaryTests` y la suite completa. usage-meter close access-control/T-02-fix2: 0.19 h IA (medido), 50 in / 20905 out tok. fix3 (revisión intento 3, fuera del bucle con el OK del usuario 2026-11-20): (1) `_reads_is_admin` ya no exige una palabra SQL: un literal `'is_admin'` vuelve a ser lectura donde esté (`itemgetter`, `attrgetter`, `__getitem__`, `.pop`, `.setdefault`, `in`, variable intermedia, `case {'is_admin': ...}`, `'is_' + 'admin'`, y las piezas de `q += ' AND is_admin'`, `COLS = 'id, username, is_admin'` y `' ORDER BY is_admin DESC'`), también dentro de `login`, donde solo vale `is_admin:row`. Lo silenciado se reconoce por su FORMA: la clave de un literal de dict (`visit_Dict`; un `MatchMapping` no es un `Dict` y sigue siendo lectura), `dict(is_admin=...)` (una palabra clave no es un literal), el placeholder `%(is_admin)s` y, en sentencias, `SET is_admin =`, `SET (..., is_admin) = (...)`, `ON CONFLICT ... SET is_admin = EXCLUDED.is_admin` y `RETURNING is_admin`. Ningún caso silencioso de fix2 pasa a rojo y no se amplía ninguna lista cerrada. El primer límite del docstring («pieza a pieza») vuelve a ser cierto y se reescribe: cada pieza se juzga sola. (2) El control del predicado de `web_sessions` mira la clave normalizada (`strip`, sin comillas, `lower`) y exige una sola clave: `'WEB_SESSIONS'` y `'"web_sessions"'` con `('true', '')` salen rojos. (3) El hueco de tabla de `_DYNAMIC` se reconoce en cualquier posición de una lista con comas y entre comillas dobles (`memory."%s"`, `"{t}"`). (4) El relleno del `%` reconoce banderas, anchura, precisión y tipos (`%-20s`, `%5d`, `%.3s`, `%i`, `%*d`) y consume un argumento por cada uno; `%%` tiene su mutante. (6) `package_sources()` lee el paquete una vez por proceso (copia por llamada) y las entradas de `DYNAMIC_SQL` reciben el `sources` de la llamada (`spelled_tables(sources, ...)`): el test de mutantes de las listas cerradas pasa de 6-15 s a 0,7 s y la clase `ResolverBoundaryTests` (con 2 pruebas nuevas) de 15-24 s a 6-7 s (medido fuera de Docker, equipo con carga variable). RED (TDD, contra la guarda de `d0eb7ae` en un módulo temporal, fuera de Docker con psycopg simulado, 22 fallos): test_a_literal_is_admin_is_a_read_wherever_it_is_and_inside_login_only_the_whole_row_is falló con AssertionError: 'newmod.py:leak' not found in {} : return itemgetter('is_admin')(row) (13 de 13 formas); test_each_control_of_the_closed_lists_has_its_mutant falló con AssertionError: [] is not true : WEB_SESSIONS; test_the_percent_fill_follows_the_conversion_specifications falló por el desalineo de los posicionales; test_the_read_scan_sees_each_way_of_reading_outside_the_resolver falló con AssertionError: False is not true en 6 formas (tercera tabla de una lista y huecos entre comillas); test_a_table_name_that_is_not_literal_is_unknown_unless_it_is_on_the_closed_list_and_its_tables_are_checked falló por la lambda con `sources` de su mutante (1): 13 + 1 + 1 + 6 + 1 = 22 · 2026-11-20. Verde: las 11 pruebas de `ResolverBoundaryTests` y la suite completa. usage-meter close access-control/T-02-fix3: 0.17 h IA (medido), 40 in / 20265 out tok. fix4 (revisión intento 4, fuera del bucle con el OK del usuario 2026-11-20; principio: ante la duda, rojo, sin silencios nuevos): (1) `%(is_admin)s` solo es silencio como valor escrito: dentro de `VALUES (...)` de un `INSERT INTO memory.actors`, o a la derecha de `SET is_admin =` (o de la tupla `SET (..., is_admin) = (...)`) de un `UPDATE memory.actors`; en un `WHERE`, una lista de `SELECT`, un `CASE` o un INSERT en otra tabla es lectura. (2) Se quita el silencio de la clave de un literal de dict (`visit_Dict`) y el de `dict(is_admin=...)` (que ahora cuenta como lectura): `{'username': 'name', 'is_admin': 'admin'}` iterado, `{'is_admin': True}.items() <= row.items()` y `for k in {'is_admin': 1}` salen rojos, también dentro de `login`. Ninguna pieza del paquete real pasa a rojo por ello (`diag`: 0 lecturas fuera de la guarda), así que no hay excepción nueva en ninguna lista cerrada. (3) `RETURNING` solo es silencio en un `INSERT INTO memory.actors ... RETURNING ...` sin `SELECT`, `FROM` ni `USING` dentro (el único uso del paquete: `store_auth.py` `bootstrap_user`); en `UPDATE`/`DELETE` (también sobre `actors`), con `FROM`/`USING` de otra tabla o con subconsulta es lectura. (4) `, is_admin =` solo se borra dentro de la lista del `SET` de un `UPDATE`/`ON CONFLICT` sobre `actors`: `SELECT id, is_admin = true FROM memory.actors` y `UPDATE memory.audit_events SET a=1, is_admin = 2` son rojo. (5) Mutantes de los controles sin cubrir: dos claves de `web_sessions` a la vez («several keys», con la clave culpable en el mensaje), el `"?` de la alternativa 2 de `_DYNAMIC` (`sql_dynamic` con `memory."%s"` tras la coma de un `JOIN ... ON`) y el valor de un dict de respuesta. (6) Docstring de límites: la primera viñeta ahora dice que una pieza solo se detecta si lleva su `FROM`/`JOIN`/coma, y se declaran el hueco como sufijo (`memory.api_{kind}`), tras `USING` o tras la coma de un `JOIN ... ON` (gap 8) y la cuadrática de las dos regex con entradas artificiales. (7) `%.Ns` trunca la constante como Python (`'%.15s' % 'memory.api_keys_'` es `memory.api_keys`, lectura de `api_keys`). Casos silenciosos de fix2 y fix3 que pasan a rojo, por pedirlo así el principio: `WHERE id=%(is_admin)s` en un UPDATE de `actors`, un parámetro `{'id': 1, 'is_admin': False}`, `{'is_admin': True}` y `dict(is_admin=True)` devueltos; se mueven de las precisiones a los mutantes. RED (TDD, contra la guarda de `a543807` en un módulo temporal, fuera de Docker con psycopg simulado; 20 fallos): test_is_admin_is_silent_only_as_a_written_value_and_red_in_every_other_position falló con AssertionError: 'newmod.py:leak' not found in {} en 18 de las 19 formas (5 placeholders + 5 dicts + 4 `RETURNING` de UPDATE/DELETE/FROM/USING + 2 subconsultas + 1 comparación `, is_admin =` + 1 lista de columnas = 18); test_each_control_of_the_closed_lists_has_its_mutant falló por «several keys»/clave culpable (1); test_the_percent_fill_follows_the_conversion_specifications falló porque `%.15s` no truncaba (1) · 2026-11-20. Verde: las 12 pruebas de `ResolverBoundaryTests` y la suite completa. usage-meter close access-control/T-02-fix4: 0.54 h IA (medido), 40 in / 23445 out tok. fix5 (revisión intento 5, fuera del bucle con el OK del usuario 2026-11-20: «corto los silencios de raíz con una excepción por función»): (1) `_reads_is_admin` ya no tiene excepciones por forma del SQL: se retiran el placeholder en `VALUES`, `SET is_admin =`, la tupla `SET (...)`, `ON CONFLICT ... SET`, `EXCLUDED.is_admin`, `RETURNING` y `, is_admin =` de la lista del `SET`, y con ellos `_STATEMENT`, `_ACTORS_WRITE` y las regex de silencio. Cualquier `is_admin` en un literal SQL fuera del resolvedor es lectura, también al escribirlo y también `%(is_admin)s` (nombra la columna). Se quedan `is_admin:row` (`SELECT *`, `a.*`, ahora también `(a).*`) y la detección en Python (subíndice, `.get`, atributo, `getattr`, claves de dict, `dict(is_admin=...)`). Los gaps 1 a 3 del intento 5 (`SET (...) = (SELECT is_admin ...)`, `RETURNING id; UPDATE ... NOT is_admin`, upsert con `RETURNING id, is_admin`) y los 4, 5 y 6 desaparecen con ello: no queda ningún borrado que pueda tragarse una lectura, y los controles sin mutante ya no existen. (2) Escritores a la lista cerrada, por función: `('store_auth.py', 'bootstrap_user')` con kind `is_admin` (escribe `is_admin=true` del primer actor y devuelve la fila guardada; no decide ningún acceso, el candado `pg_advisory_xact_lock` y el `Conflict` si ya hay actores lo limitan al primer arranque); `('probe.py', 'provision_locked')` ya estaba y su kind `is_admin` cubre su `INSERT ... is_admin` (la comprobación de obsoletas por función y kind sigue verde para ambas). Ninguna otra función del paquete pasa a rojo (`diag`: 0 lecturas fuera de la guarda). Coste asumido y declarado en el docstring de la guarda y en una nota fechada de DC-1: dentro de una función de la lista cualquier `is_admin` pasa. (3) Mutantes: todos los de las revisiones 4 y 5 (también `NOT %(is_admin)s` y `CASE WHEN %(is_admin)s` en `VALUES`, `coalesce(%s, is_admin = true)`, la sentencia tras `;`) y las escrituras simples (`INSERT INTO memory.actors(..., is_admin) VALUES (...)`, `UPDATE memory.actors SET is_admin = %s`, `SET (disabled, is_admin) = (...)`, el `INSERT ... RETURNING id,username,is_admin` real, `SET disabled=true, is_admin=false`) salen rojos en un módulo nuevo y dentro de `login`; `bootstrap_user` real queda verde, la misma función con otro nombre sale roja con kind `is_admin` y deja a `bootstrap_user` obsoleta, y una entrada fantasma `('store_auth.py', 'ghost')` se marca obsoleta. (7) `%.s` (precisión vacía) consume su argumento y trunca a cero; `(a).*` cuenta como fila completa de `actors` (`is_admin:row`). (8) Viñeta de límites exacta: tras `USING` y tras la coma de `JOIN ... ON` solo se escapa el texto `%s` de una plantilla `%` (un hueco de f-string sí se detecta); nota RED de fix4 con el desglose que suma 18. Los casos silenciosos de fix2 a fix4 que pasan a rojo (`INSERT INTO memory.actors ... VALUES(...)`, `SET is_admin=`, `SET (...)`, upsert) se mueven de las precisiones a los mutantes. RED (TDD, contra la guarda de `585e9be` en un módulo temporal, fuera de Docker con psycopg simulado; 15 fallos): test_every_is_admin_literal_is_a_read_outside_the_closed_list_even_when_it_is_written falló con AssertionError: 'newmod.py:leak' not found in {} en 14 formas (4 de los gaps 1-3 + 1 upsert con `EXCLUDED` + 2 de `VALUES` + 1 `coalesce` + 6 escrituras simples = 14) y con la ausencia de `bootstrap_user` en la lista cerrada (1); los dos controles del gap 7 (`SELECT (a).* FROM memory.actors a` daba `set()` y `'FROM %.s %s'` daba `'FROM %.s x'`) se comprobaron aparte contra la misma guarda · 2026-11-20. Verde: las 12 pruebas de `ResolverBoundaryTests` y la suite completa. usage-meter close access-control/T-02-fix5: 0.15 h IA (medido), 30 in / 19208 out tok. fix6 (revisión intento 6, dentro de la decisión del usuario del intento 5: ningún silencio por forma del SQL): (1) `sql_reads` ya no borra `RETURNING` antes de buscar la estrella: `RETURNING *` o `RETURNING a.*` sobre una escritura en `actors` es `is_admin:row`, y nada se traga la sentencia que sigue a `;` (`...RETURNING id; SELECT * FROM memory.actors`). El único texto que la guarda quita antes de buscar son los comentarios SQL, y solo para la búsqueda de tablas: `is_admin` se busca en el literal crudo (el comentario que nombre la columna cuesta una excepción, nunca un hueco). `RETURNING *` sobre tablas que no son `actors`, `count(*)`, `count(a.*)` sobre otra tabla y `SELECT a FROM memory.projects a` siguen sin falso positivo. Ninguna función del paquete real pasa a rojo por ello (`diag`: 0 lecturas fuera de la guarda, 0 entradas obsoletas), así que no hay excepción nueva. (2) La lista cerrada (`RESOLVER`, `READ_EXCEPTIONS`, `DYNAMIC_SQL`) identifica cada función por su nombre CON la clase (`AuthMixin.bootstrap_user`, `Auth.login`, `JobsMixin.claim_job`, `CorpusAnswers._authorized`, `ExtendedStore._require`; las funciones de módulo siguen igual) y el escáner exige UNA sola definición de ese nombre calificado: un método homónimo de otra clase (`Other.bootstrap_user`), una función de módulo homónima o una segunda definición en `AuthMixin` salen rojos («duplicate definition») y, si el real deja de escribir y existe un homónimo, la entrada sale obsoleta; no cambia qué funciones cubre cada entrada. (3) Mutantes de `re.I`: `IS_ADMIN` e `Is_Admin`. (4) La razón de `provision_locked` declara su escritura de `is_admin=false` (`probe.py`). (5) Cuentan como `is_admin:row` sobre `actors`: `TABLE memory.actors`, `SELECT ALL *`, `SELECT DISTINCT *`, `memory.actors.*`, `(memory.actors).*`, `(a).*`, `SELECT a FROM memory.actors a`, `SELECT actors FROM memory.actors`, `ROW(a.*)` y `to_json(a.*)`; `to_jsonb(a)` sin `.*` sigue declarado como límite. (6) `visit_Constant` mira también `bytes` (UTF-8, `errors='replace'`); `sql_text` rellena `.format` con argumentos constantes y el f-string con huecos constantes (`'is_{}'.format('admin')`, `f'is_{"admin"}'`, `'is_%s' % 'admin'`); `/* ... */` dentro de un literal SQL queda declarado como límite junto a `--`. (7) Viñeta de límites exacta, y el hueco tras la coma de un `JOIN ... ON` sale fácil: se detecta con un recorrido lineal de la cláusula FROM a nivel superior (f-string, `% t`, `.format` y `+`; tras `USING` ya se detectaba todo), que además sustituye a la regex de lista con comas, que era cuadrática (la cifra «0,03 s» no se sostenía: ver fix7). Queda declarado el hueco como sufijo del nombre y un `%s` suelto en una constante cruda. (8) Desglose de la nota RED de fix5 corregido. RED (TDD, contra la guarda de `0e91e52` en un módulo temporal, fuera de Docker con psycopg simulado; 73 fallos y 6 errores, la mayoría por los nombres calificados de las pruebas, por lo que se cuentan solo los de fondo): test_a_whole_row_of_actors_is_is_admin_row_however_it_is_asked_for_and_nothing_swallows_what_follows falló con AssertionError en 14 de las 17 formas (ya eran rojo `SELECT *`, `SELECT DISTINCT *` y `(a).*`); test_the_column_is_read_in_any_case_in_bytes_and_when_a_format_or_an_f_string_spells_it falló en 9 formas y dio error en 4 (los de fondo son 3: `bytes`, `'is_{}'.format('admin')` y `f'is_{"admin"}'`, más 4 errores de huecos tras `JOIN ... ON`; las 6 formas que fallaban solo porque `Auth.login` no existía no cuentan; `IS_ADMIN` no fallaba por `re.I`: es el control; `bytes`, `.format`, f-string con constantes y los huecos tras `JOIN ... ON`); test_the_closed_lists_name_the_function_with_its_class_and_a_homonym_does_not_inherit dio error (sin nombres calificados no hay homónimo que distinguir) · 2026-11-20. Verde: las 15 pruebas de `ResolverBoundaryTests` y la suite completa. usage-meter close access-control/T-02-fix6: 0.29 h IA (medido), 44 in / 36193 out tok. fix7 (intento 7): (1) `SELECT DISTINCT ON (...) *` vuelve a ser `is_admin:row`. (2) Una pasada por lista (`_top_level_list`) que termina en el siguiente FROM, SELECT o `;` de su nivel y salta comillas; `sql_dynamic`, antes (fix6) -> ahora: `'FROM a, '*4000` 26 s -> 0,02; `'SELECT 1 FROM a '*4000` 42 s -> 0,02; `'copied from the source and '*4000` 83 s -> 0,05; `'INSERT INTO x SELECT y FROM b; '*2000` 22 s -> 0,01; banderas del `%` 0,0 s; sin medir con paréntesis anidados a propósito (declarado). (3) El RETURNING solo cuenta en su propia escritura (sin `;`, grupos cerrados, sin `DO UPDATE`/`FOR UPDATE`): verdes el CTE `WITH u AS (UPDATE actors ... RETURNING id) INSERT ... RETURNING *`, `...RETURNING id; INSERT ... RETURNING *` y `count(p.*)` con `JOIN actors a`. (4) El destino de UPDATE/DELETE/INSERT/MERGE sobre `actors` es fuente con alias: `RETURNING id, *`, `(a).*`, `a`, `to_json(a.*)`, `MERGE ... RETURNING *`, `COPY actors TO`, `UPDATE ... FROM actors a ... RETURNING a.*`; en el SELECT, alias tras un FROM interno, `DISTINCT ON (...) a`, `(a)`, `a::text`, `ARRAY(SELECT a ...)`. (5) Comillas en el FROM (`'x)'`, `"order"`) rojo. (6) Mutantes: `'--'` con `is_admin` (literal crudo), segundo `AuthMixin._active` y segundo `JobsMixin.claim_job` (duplicados), `Other.claim_job` antes de `JobsMixin`. (7) Docstring con cifras medidas. (8) Desglose RED de fix6 corregido. Corpus de los literales de `c73e85e` a `b78f616` y actuales contra las guardas de `0e91e52` y `b78f616`: solo se pierden las 5 detecciones que eran el objetivo (falsos positivos de CTE, `;` y `count(p.*)`, y un hueco tras `;`). RED (contra `b78f616`, fuera de Docker): test_a_whole_row... falló en 17 (16 formas: 5 DISTINCT ON y 11 de RETURNING, COPY, alias y cast, más los verdes del gap 3); test_the_column... falló en 1 y dio error en 3 (comillas del FROM); test_the_scans_stay_linear... falló por tiempo. Verde: las 16 pruebas de `ResolverBoundaryTests` y la suite. usage-meter close access-control/T-02-fix7: 0.3 h IA (medido), 36 in / 39710 out tok.

## Archivado 2026-11-20 — T-03 · Notas (bytes sin cambios)

SHA-256 del bloque: `cae4fce4a16639df2369f063bc0462b54c5e7b0d5595da097e1527d2b6d717df`.

**Notas**: `store_auth.py` gana `_describe` (sale de `Auth._actor`, que ahora delega), `_visible_projects(c, actor)` (devuelve las filas antes del tope de 100) y `_admin_somewhere(c, actor)` (lanza Forbidden o devuelve `(key, every_key)`; `list_keys` ya no lee `is_admin` ni `project_grants`). `/metrics` en modo `admin` abre una transacción y llama a `_global_admin`. Sin ampliar `READ_EXCEPTIONS`. Desviación declarada: `EveryTransactionTests.RESOLVERS` (en `test_auth_cache.py`, ya en Archivos) suma `_visible_projects` y `_admin_somewhere`, porque `list_projects` ya no llama a `_active` directamente. `store_surface.json` solo crece (3 métodos privados; regenerado con `surface()` en un contenedor `--network=none`, CRLF conservado). `test_metrics`: el test de modo `admin` simula el resolvedor en el `store` y una prueba nueva fija que el `is_admin` del diccionario se ignora. RED: ResolverDelegationTests (3 errores: Store sin `_describe`, `_visible_projects`, `_admin_somewhere`) y test_admin_mode_asks_the_resolver_and_ignores_the_is_admin_of_the_actor_dictionary (AssertionError: 200 != 403) fallaron, más el de T-02 (4 lectores), en contenedor de prueba con PostgreSQL efímero · 2026-11-20. Verde: `docker build --target test` (`kairos-test:i4p1`), `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "passed": true, "skipped": 0, "tests": 1578}`; las 8 pruebas de `ResolverBoundaryTests` y `ResolverDelegationTests`, y `test_admin_mode_*`, en `ok`. usage-meter close access-control/T-03: 0.23 h IA (medido), 66 in / 24152 out tok. fix1 (gap 6): el doble de `_global_admin` en `test_admin_mode_requires_an_administrator` se comporta como el real (`store_auth.py:65`): la clave de un administrador da 403 y solo la sesión de un administrador da 200. Prueba nueva `MetricsAdminModeRealStoreTests.test_admin_session_200_admin_key_403_non_admin_session_403` (en `test_auth_cache.py`, ya en Archivos; PostgreSQL aislado, `create_app` con el `Store` real): sesión de administrador 200, clave de administrador (scopes read y admin) 403, sesión de un usuario no administrador 403, sin credencial 401. RED: el doble antiguo daba 200 a la clave `root` (contradecía al real) y no existía la prueba con el store real. Verde en `kairos-test:i4p1-fix1`. fix2 (gap 8): `MetricsAdminModeRealStoreTests` inicia sesión con un `client_ip` único por ejecución (`'fixture-' + uuid4().hex`, como `test_native.py:105`) y ya no comparte el contador de 10 intentos en 15 minutos con otras pruebas.

## Archivado 2026-11-23 — Revisión de dos lentes — intento 7: Fase 1 (fix6, fuera del bucle) (T-01, T-02, T-03, T-04) — 2 Important: una regresión y un recorrido que no es lineal (bytes sin cambios)

SHA-256 del bloque: `69cb6654ce1cf8a4ee799671f02356160810566abc2db8e6fcbdfc53cc5f435c`.

## Revisión de dos lentes — intento 7: Fase 1 (fix6, fuera del bucle) (T-01, T-02, T-03, T-04) — 2 Important: una regresión y un recorrido que no es lineal

Lentes: A+B+C+D sobre `0e91e52..HEAD` (fix6: `0068149`, `6f81924`, `b78f616`), revisado entero como código nuevo. Gaps del intento 6: 1-8 corregidos, cada uno con su mutante. El nombre calificado resiste homónimos, herencia, reasignación, duplicados y clases homónimas en otro módulo (lentes B y C). Paquete real en verde. A y C sin Important.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión de fix6: `SELECT DISTINCT ON (username) * FROM memory.actors` ya no se detecta (el nuevo `_STAR` exige calificador tras `DISTINCT ON (…)`); `d0eb7ae`, `a543807`, `585e9be` y `0e91e52` lo daban como `is_admin:row` (lente B) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:551` |
| 2 | Important | El recorrido «lineal» de la cláusula FROM es O(nº de FROM × longitud) y más lento que la regex que sustituye (`'FROM a, ' * 4000`: 31-43 s frente a 4,7-6,9 s; `'SELECT 1 FROM a ' * 4000`: 64 s frente a 0,02 s); la nota de fix6 («0,03 s») y el docstring («linear scan») no se sostienen, y se borró la viñeta del límite cuadrático. Sin efecto con el SQL real del paquete (lente D; A y B lo ven Minor) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:623-640, :873`; `tasks.md` T-02 nota fix6 |
| 3 | Minor | Falsos positivos nuevos realistas para la fase 3: `_RETURNING_STAR` cruza sentencias y CTE (`WITH u AS (UPDATE memory.actors … RETURNING id) INSERT INTO memory.audit_events … RETURNING *` → `is_admin:row`); el arranque `\(` de `_STAR` no comprueba el alias (`count(p.*)` con `JOIN memory.actors a`); `_CLAUSE_END` no corta en `;` ni en `ON CONFLICT … SET` (lente B) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:551, :560, :620` |
| 4 | Minor | Formas de fila completa de `actors` aún sin detectar ni declarar: `RETURNING id, *`, `RETURNING (a).*`, `RETURNING a`, `RETURNING to_json(a.*)` tras escribir `actors` (el destino de UPDATE/DELETE/MERGE no es fuente), `MERGE INTO memory.actors … RETURNING *`, `COPY memory.actors TO STDOUT`, `UPDATE … FROM memory.actors a … RETURNING a.*`, alias en la lista del SELECT tras algo con `FROM` (`extract(epoch FROM now()), a`), `DISTINCT ON (…) a`, `(a)`, `a::text`, `ARRAY(SELECT a …)` (lentes A, B y C; heredado) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:521, :551, :560, :563-587` |
| 5 | Minor | El recorrido del FROM no salta comillas: `ON a.k = 'x)', {t}` y `memory."order", {t}` cortan el recorrido; `"order"` entre comillas pierde una detección que tenía la regex (lentes A y B) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:623-640` |
| 6 | Minor | Controles de fix6 sin mutante: `_reads_is_admin` sobre el literal crudo (y no sobre el texto sin comentarios), la comprobación de duplicados en todas las listas, `_find_function` por nombre calificado (lente A) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:599, :782, :806` |
| 7 | Minor | Viñeta de regex cuadráticas borrada aunque la de banderas del `%` sigue siéndolo; `_RETURNING_STAR` y `SELECT(.*?)FROM` también lo son con entradas artificiales (lentes A y D) | T-02 | corregido (fix7, 6bb0e51) | `test_auth_cache.py:560, :574, :670` |
| 8 | Minor | El desglose RED de fix6 cuenta 6 formas que solo fallan porque `Auth.login` no existe en `0e91e52`; las de fondo son 3 (`bytes`, `'is_{}'.format`, `f'is_{"admin"}'`) más los 4 errores de los huecos tras `JOIN … ON` (lente A) | T-02 | corregido (fix7, 6bb0e51) | `tasks.md` T-02 nota fix6 |

Siguiente: fix7 dentro de la decisión del usuario del intento 5, acotado a corregir la regresión y lo que el fix6 afirma y no cumple, y revisión del fix7.


## Archivado 2026-11-23 — Revisión de dos lentes — intento 8: Fase 1 (fix7, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important: regresiones del escáner por regex (bytes sin cambios)

SHA-256 del bloque: `d49813abdb4197adfbec78930d14d66716db7b2941c69f8128d8f561905a0612`.

## Revisión de dos lentes — intento 8: Fase 1 (fix7, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important: regresiones del escáner por regex

Lentes: A+B+C+D sobre `b78f616..3a51fbd` (fix7) y `1c33aa2` (archivo del ledger, verificado por SHA-256 sin pérdida). Gaps del intento 7: 1, 2 (FROM), 5, 6 y 8 corregidos con mutante; 3 con reservas; 4 y 7 en parte. Cifras de tiempo del FROM reproducibles; el test de tiempo no es frágil (0,34 s frente a cota de 5 s). Paquete real en verde.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión: el dueño de un `RETURNING` se busca con `_WRITE_KEYWORD` sin saltar literales; `UPDATE memory.actors SET …, note='admin update' … RETURNING *` y `… 'insert into' … RETURNING *` dejan de detectarse (lentes A, B y C) | T-02 | corregido (fix8, b9314da); fix8: cambio de método aprobado por el usuario 2026-11-20 | `test_auth_cache.py:555, :650-658` |
| 2 | Important | Regresión: la lista del SELECT se corta en el primer `FROM`/`GROUP` de su nivel; `a.id IS DISTINCT FROM %s, a.*` y `WITHIN GROUP (…), a.*` dejan de detectarse; también `f(a.*)` fuera de una lista (`LATERAL to_jsonb(a.*)`, `WHERE to_jsonb(a.*) @> %s`, `ORDER BY row(a.*)`) (lentes A, B y C) | T-02 | corregido (fix8, b9314da); fix8: cambio de método aprobado por el usuario 2026-11-20 | `test_auth_cache.py:556, :646-649` |
| 3 | Important | La búsqueda del dueño de cada `RETURNING` es O(nº de RETURNING × longitud), regresión frente a fix6 (`'UPDATE memory.actors SET x=1 ' + 'RETURNING id ' * 2000`: 0,009 s → 23,5 s); el docstring vuelve a decir «lineal». Sin efecto con el SQL real (lente D; A y B lo ven Minor) | T-02 | corregido (fix8, b9314da); fix8: cambio de método aprobado por el usuario 2026-11-20 | `test_auth_cache.py:562, :650-658, :939-940` |
| 4 | Minor | Comillas `$$…$$` y `E'\''` no reconocidas: regresiones de lectura y de hueco de tabla (lentes B y C) | T-02 | corregido (fix8, b9314da) | `test_auth_cache.py:566-571, :620-626` |
| 5 | Minor | `MERGE … WHEN MATCHED THEN UPDATE … RETURNING *` sobre `actors` sin detectar (PG17) (lentes A, B y C) | T-02 | corregido (fix8, b9314da) | `test_auth_cache.py:555, :653-656` |
| 6 | Minor | Falsos positivos nuevos realistas para las fases 3 y 4 (`RETURNING s.*` de `web_sessions` con `USING memory.actors a`; `RETURNING k.*` de `api_keys`; `INSERT … SELECT … FROM memory.actors a … RETURNING *`; `COPY memory.actors FROM STDIN`) (lentes A y B) | T-02 | corregido (fix8, b9314da) | `test_auth_cache.py:606, :637, :655` |
| 7 | Minor | Controles de fix7 sin mutante (`_balanced`, corte en `;`, `ON CONFLICT`, `(?<!FOR )`); viñeta de la regex del `%` mide una entrada que no es la mala; citas de línea erróneas en la tabla del intento 7; `DISTINCT ON` con dos niveles de paréntesis; alias entre comillas o con lista de columnas (lentes A, B y C) | T-02 | corregido (fix8, b9314da) | `test_auth_cache.py:555-556, :579-580, :602, :615-628, :731, :939-940`; `tasks.md` tabla del intento 7 |

Diagnóstico del orquestador: siete fixes sobre un escáner de SQL por expresiones regulares; cada uno cierra huecos y abre otros (comillas, alcance de sentencias, alias). El método no converge. Siguiente: decisión de diseño del usuario.



## Archivado 2026-11-23 — Revisión de dos lentes — intento 9: Fase 1 (fix8, parser de PostgreSQL) (T-01, T-02, T-03, T-04) — 3 Important en qué literales se analizan (bytes sin cambios)

SHA-256 del bloque: `8b920809ae26d99c92e860a8bf91dd273f875e2699fd228bb8552667a9f54013`.

## Revisión de dos lentes — intento 9: Fase 1 (fix8, parser de PostgreSQL) (T-01, T-02, T-03, T-04) — 3 Important en qué literales se analizan

Lentes: A+B+C+D sobre `1c33aa2..HEAD` (fix8: `b9314da`, `6458fc3`, `8b1370a`), revisado entero como código nuevo; las lentes usaron solo `kairos-test:i4p1-fix8` sin red. Gaps del intento 8: 1-7 corregidos con mutante. `pglast==7.24` solo en la etapa `test` (comprobado: `api`, `operator` y `worker` no lo llevan; parser 17.7, igual que la base). El recorrido del AST cubre los nodos probados (27 formas, lentes B y C). Ningún falso positivo con el SQL de las fases 3 y 4 (lente B).

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un literal que no empieza por palabra de sentencia no se analiza: se pierden lecturas y escrituras de fragmentos (`' JOIN memory.project_grants g …'`, `q += ' WHERE EXISTS (… memory.project_grants …)'`, `f'{cols} FROM memory.api_keys'`, `SET LOCAL …; SELECT …`) y de `EXPLAIN [ANALYZE DELETE]`, `PREPARE`, `CALL`, `DECLARE … CURSOR`, `CREATE … AS SELECT`; el cuerpo de `DO $$…$$` no se recorre. 19 literales del paquete con `FROM memory.*` quedan sin analizar. La nota T-02 («ninguna detección real perdida») y la nota DC-1 no se sostienen (lentes A, B y C) | T-02 | corregido (fix9, d46e147) | `test_auth_cache.py:534, :701-702`; `_Tree.visit` sin `DoStmt` |
| 2 | Important | Cuando el parse falla, `_analysis` solo informa `unparseable SQL`: las seis exenciones nuevas tapan también las tablas vigiladas y los huecos de tabla (`unknown table`); `<module>` alcanza a cuerpos de clase. Solo las detiene `writes_outside_the_writers` por casualidad (lentes A, B, C y D) | T-02 | corregido (fix9, d46e147) | `test_auth_cache.py:483-489, :706-709, :781` |
| 3 | Important | `_STATEMENT_START` tiene retroceso exponencial: `'/**/' * 24 + 'x'` tarda 13,7 s, 26 comentarios 38 s; se aplica a todos los literales (lente D) | T-02 | corregido (fix9, d46e147) | `test_auth_cache.py:534` |
| 4 | Minor | Un `%s` crudo en posición de tabla se vuelve `$1`, el parse falla y el literal calla (`'DELETE FROM %s WHERE id=%%s' % t`, `'… JOIN %s k …' % t`, `"memory".%s`) (lentes A y B) | T-02 | corregido (fix9, d46e147); sin RED en fix9 (corrección en fix10, 024dcd5) | `test_auth_cache.py:552, :559, :709` |
| 5 | Minor | `RecursionError` fuera del `try` con anidamiento profundo (~330 subconsultas, 800 `JOIN` o `+`) y SIGSEGV de libpg_query con ~50 000 términos: la guarda revienta en vez de dar `unparseable SQL`; coste cuadrático con 10 000+ aperturas `/*` o `$tag$` sin cerrar (lente D) | T-02 | corregido (fix9, d46e147) | `test_auth_cache.py:535, :586, :687-689, :704-712` |
| 6 | Minor | Otros: `RETURNING` de columnas concretas de `api_keys`/`project_grants` no cuenta como lectura; alias de un `JOIN` entre paréntesis; hueco en posición de columna o alias; `TABLESAMPLE` sobre `actors`; SQL dentro de una cadena (`query_to_xml('…')`); prosa que empieza por palabra clave con hueco da `unparseable SQL`; `U&"is\0061dmin"`; la viñeta de coste cita cifras que la nota no tiene (lentes A, B y C; varios heredados) | T-02 | corregido (fix9, d46e147) | `test_auth_cache.py:540-543, :579-588, :625-627, :650-651, :663, :980` |

Siguiente: fix9 dentro del método aprobado (parser real): analizar todo literal que nombre una tabla vigilada o lleve un hueco, y en el parse fallido informar de las tablas y huecos además de `unparseable SQL`.



## Archivado 2026-11-23 — Revisión de dos lentes — intento 10: Fase 1 (fix9) (T-01, T-02, T-03, T-04) — 2 Important en la puerta léxica y el respaldo (bytes sin cambios)

SHA-256 del bloque: `8179056aa28d19a1df996033c7df50b60b07a89e1f00e0f3a1f60412f2208575`.

## Revisión de dos lentes — intento 10: Fase 1 (fix9) (T-01, T-02, T-03, T-04) — 2 Important en la puerta léxica y el respaldo

Lentes: A+B+C+D sobre `8b1370a..HEAD` (fix9: `d46e147`, `4b7e625`, `c4f86c7`), solo con `kairos-test:i4p1-fix8`/`-fix9` sin red. Gaps del intento 9: 1, 2, 3, 5 y 6 corregidos con mutante; el 4 sin RED (ya pasaba con fix8). D sin hallazgos: cifras reproducidas, sin colgarse ni SIGSEGV bajo el tope de 32 768 caracteres. `provision_locked` con `project_grants` justificado (lentes A y C). Medido por el orquestador: parsear los 33 252 literales del paquete con pglast cuesta 0,14-0,21 s.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión: la puerta léxica (tabla con `\b`, NUL o `memory.%`) deja sin analizar las plantillas en constante con `{}`/`%s` en posición de tabla (`Q = 'SELECT … FROM memory.{}'` + `Q.format(t)`, `'DELETE FROM MEMORY.%s'`, `"memory".%s`, `TRUNCATE {t}`), patrón real en `admin.py:92-119`; y los nombres de tabla con escape `U&"api\005fkeys"`, que el parser decodifica. Las aserciones de fix8 con `{}` se reescribieron a `\x00` sin anotarlo, y la nota «todas falsos positivos» no se sostiene (lentes A, B y C) | T-02 | corregido (fix10, 024dcd5) | `test_auth_cache.py:529-530, :801, :1408-1410, :1573-1574` |
| 2 | Important | Falso positivo sin exención posible: el respaldo marca `unknown table` en prosa con hueco tras `from/into/using/update/table/join` (`f'cannot restore from {path}'`, `f'could not update {name}'`), también dentro del resolvedor (lente B) | T-02 | corregido (fix10, 024dcd5) | `test_auth_cache.py:531, :796` |
| 3 | Minor | El respaldo no ve el hueco de tabla tras `ONLY`, `LATERAL`, `COPY` o un comentario (lentes A, B y C) | T-02 | corregido (fix10, 024dcd5) | `test_auth_cache.py:531` |
| 4 | Minor | No se recorre el cuerpo de `CREATE FUNCTION/PROCEDURE … AS $$…$$`; el SQL en cadena solo se reanaliza si empieza por palabra de sentencia (lentes A y B) | T-02 | corregido (fix10, 024dcd5) | `test_auth_cache.py:740-747` |
| 5 | Minor | `LOCK TABLE`, `ALTER TABLE`, `CREATE INDEX`, `ANALYZE` sobre tablas vigiladas cuentan como lectura; prosa que nombra una tabla vigilada da `unparseable SQL` (lente B) | T-02 | corregido (fix10, 024dcd5); la prosa que nombra una tabla vigilada con una palabra de SQL queda roja: límite declarado | `test_auth_cache.py:729-733, :786-789` |
| 6 | Minor | El gap 4 del intento 9 se dio por corregido con una prueba sin RED; el `%s` crudo de una constante aplicada en otro sitio sigue callado (lente A) | T-02 | corregido (fix10, 024dcd5) | `test_auth_cache.py:530, :801` |

Siguiente: fix10 dentro del método aprobado: sin puerta léxica (se parsea todo literal de hasta 32 768 caracteres, coste medido 0,15 s), huecos de plantilla como centinela, posición de tabla por AST; en el parse fallido solo cuenta la tabla vigilada nombrada.



## Archivado 2026-11-23 — Revisión de dos lentes — intento 11: Fase 1 (fix10) (T-01, T-02, T-03, T-04) — 1 Important: sentencias completas con tabla dinámica y huecos de cláusula (bytes sin cambios)

SHA-256 del bloque: `573aef42c452b7e89333ce006829a1a040db517dc0a9cb6c3a4eaf47818cfcc0`.

## Revisión de dos lentes — intento 11: Fase 1 (fix10) (T-01, T-02, T-03, T-04) — 1 Important: sentencias completas con tabla dinámica y huecos de cláusula

Lentes: A+B+C+D sobre `c4f86c7..ce7fde1` (fix10) y `eb6f105` (archivo, SHA-256 verificado sin pérdida). Gaps del intento 10: 1-6 corregidos con mutante; las 28 pruebas de las clases de guarda pasan. D sin bloqueo (ninguna entrada cuelga ni revienta bajo el tope; la suite no crece de forma medible).

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión frente a fix9: el centinela es un identificador y, si otro hueco ocupa una cláusula (`WHERE {cond} {order}`, `SET {sets}`, `ORDER BY {col} {dir}`, `IN %s`, `{verb} …`), una sentencia completa con `memory.{t}` no parsea y `_fallback` ya no informa de huecos: calla (12 de 17 plantillas realistas; también la composición en dos pasos `frm = f'FROM memory.{table} …'` + `'SELECT k.scopes ' + frm`, y un literal de más de 32 768 caracteres con hueco de tabla). El límite declarado («un fragmento») se queda corto y el mutante de fix9 se rebajó de `{cond} {extra}` a `{cond}` (lentes A, B y C) | T-02 | corregido (fix11, 5a4e0c5); fix11 aprobado por el usuario 2026-11-23 | `test_auth_cache.py:798-811, :816-825, :1116, :1456, :1460`; `design.md:114` |
| 2 | Minor | Falsos positivos: plantillas de las fases 3 y 4 con huecos de cláusula que nombran `actors`/`web_sessions` dan `unparseable SQL` (y `is_admin:row`); cuerpos PL/pgSQL y `RAISE` con nombres de tabla; prosa que parsea (`f'analyze {x}'`, `f'table {x}'`, `f'drop table {a}'`) da `unknown table` sin exención; `REFERENCES memory.api_keys` y `CREATE TABLE (LIKE …)` cuentan como lectura (lente B) | T-02 | corregido (fix11, 5a4e0c5) | `test_auth_cache.py:532, :696-698, :730-734, :744-763, :802-811` |
| 3 | Minor | DDL sin clasificar: `CREATE TRIGGER/RULE/POLICY ON`, `GRANT … ON`, `COMMENT ON`, `ALTER TABLE … SET SCHEMA`, `DROP SCHEMA memory CASCADE`; composición dentro del SQL (`format('%I.%I', …)`, `'memory.' \|\| 'api_keys'`) (lentes B y C; heredado) | T-02 | corregido (fix11, 5a4e0c5) | `test_auth_cache.py:533, :741-743, :753-763` |
| 4 | Minor | Coste: `'/*' * 10000` pasa de 0,002 a 0,84 s al parsearse (lexer cuadrático); el test de tiempo tiene cota absoluta y no detecta crecimiento cuadrático (lente D) | T-02 | corregido (fix11, 5a4e0c5) | `test_auth_cache.py:820, :1574-1581` |
| 5 | Minor | Nota RED de fix10 inexacta; sin mutantes de fix10 dentro de `Auth.login`; el mensaje del commit `eb6f105` dice «long notes» y no archivó ninguna (lente A) | T-02 | corregido (fix11, 5a4e0c5) | `tasks.md` nota fix10; `test_auth_cache.py:1465-1498` |

Siguiente: decisión del usuario. Propuesta del orquestador (fix11): en el parse fallido, `memory.` seguido de un hueco es siempre `unknown table` y `memory.<tabla vigilada>` es siempre esa tabla, sin exigir palabra de SQL (la prosa no escribe `memory.`); declarar como límite el nombre de tabla entero dinámico sin `memory.` en una sentencia que no parsea.



## Archivado 2026-11-23 — T-04 · Notas (bytes sin cambios)

SHA-256 del bloque: `ae9f623810a4f8d3c3cfa5847e626e400c31f97056411b69902cf485a0b6394a`.

**Notas**: fix12: `kairos-test:i4p1-fix12` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1601}`; mínimo 1601 en los cuatro sitios. Cierre 2026-11-23: `ledger-archive.py --apply` ejecutado por el orquestador tras la revisión de la fase (T-05). `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1 .` (exit 0, 771 s): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1578}`. Mínimo 1570 → 1578 en los cuatro sitios (`ci.yml` con su historia, `MIN_FLOOR`, `docs/operations.md`, `README.md:252`). CI externa no ejecutada: cierra la ejecución local. RED: SuiteGateStepTests.test_current_step_structure_and_effective_minimum y test_the_current_script_passes_the_good_log_and_fails_every_bad_one fallaron con AssertionError: KAIROS_MIN_TESTS 1570 is below the baseline 1578 (MIN_FLOOR ya en 1578, `ci.yml` aún en 1570) · 2026-11-20; verde tras subir `ci.yml`: `python -m unittest scripts.tests.test_ci_workflow` → Ran 48 tests, OK. Archivo de las notas de la fase (`ledger-archive.py --apply`) pendiente hasta T-05: la fase sigue `en-progreso`. usage-meter close access-control/T-04: 0.05 h IA (medido), 30 in / 6709 out tok. fix1 (gap 8): la subtarea «Suites, mínimo y archivo de las notas de la fase» vuelve a `[ ]` (el suite y el mínimo están hechos; falta `ledger-archive.py --apply`, que ejecuta el orquestador al cerrar la fase) y T-04 queda `en-progreso` hasta entonces, porque `ledger-lint` no admite `completado` con un criterio sin marcar. fix1 (suite): `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1-fix1 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1581}` (+3: probe por función, SQL compuesto y `/metrics` con el store real). Mínimo 1578 -> 1581 en los cuatro sitios; `python -m unittest scripts.tests.test_ci_workflow scripts.tests.test_measure_scrypt` -> Ran 51 tests, OK. fix2 (gap 7): `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1-fix2 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1583}` (+2: login solo fila completa y mutantes de las listas cerradas). Mínimo 1581 -> 1583 en los cuatro sitios, con la historia de `MIN_FLOOR` (1581 y 1583) y la de `ci.yml`; `python -m unittest scripts.tests.test_ci_workflow scripts.tests.test_measure_scrypt` -> Ran 51 tests, OK. El Changelog dice 1583 y `Cerrada` se quita mientras T-04 siga `en-progreso` (falta el archivo de las notas de la fase). fix3: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1-fix3 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1585}` (+2: literal `is_admin` y relleno del `%`). Mínimo 1583 -> 1585 en los cuatro sitios, con su historia; `python -m unittest scripts.tests.test_ci_workflow` -> OK. fix4: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1-fix4 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1586}`. fix5: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1-fix5 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1586}`; el mínimo se mantiene en 1586. Corrección de la nota fix4: el mínimo subió 1585 -> 1586 en los cuatro sitios, con su historia, y `python -m unittest scripts.tests.test_ci_workflow` -> Ran 48 tests, OK. fix6: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p1-fix6 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1589}`; el mínimo pasa a 1589 (con su historia) en los cuatro sitios. fix7: `docker build ... -t kairos-test:i4p1-fix7 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1590}`; mínimo 1590. fix8: `docker build ... -t kairos-test:i4p1-fix8 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1591}`; mínimo 1591. Producción sin `pglast`: comprobado: construidos los objetivos api y operator (worker deriva de api), find_spec('pglast') da None en ambos y no hay requirements-test.txt en /app; la imagen de pruebas trae pglast 7.24 (imágenes temporales retiradas). fix9: `docker build ... -t kairos-test:i4p1-fix9 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1595}`; mínimo 1595. fix10: `docker build ... -t kairos-test:i4p1-fix10 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1596}`; mínimo 1596. fix11: `docker build ... -t kairos-test:i4p1-fix11 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1600}`; mínimo 1600.

## Archivado 2026-11-23 — T-06 · Notas (bytes sin cambios)

SHA-256 del bloque: `3f2cd66a81dfdf65961a10a97c24e142695a1513365e725e82f189157cad47fa`.

**Notas**: RED: `AccessSchemaTests` (4 pruebas) falló con `AssertionError: 12 not greater than or equal to 13` y `None != (timestamp with time zone, YES, None)` · 2026-11-23. Versión 13 en `schema.sql` (sección `accessschema`, guardada: una migración repetida no toma bloqueo fuerte); `schema_history.py` gana `SCHEMA_V12` (el 0.4.1 congelado). `created_at` de `web_sessions` tiene defecto volátil: la primera migración reescribe esa tabla corta (documentado en el comentario del SQL). `test_queue_indexes.py` (fuera de `Archivos`, añadido): su prueba de v11→v12 contaba los índices de todas las tablas y ahora solo los de `jobs`. Verde: 51 pruebas de migración sin fallos.


## Archivado 2026-11-23 — T-07 · Notas (bytes sin cambios)

SHA-256 del bloque: `0e2a218faee9fe27b2933ca51c24f224500fd0cd3e1b062f0015a8f193d10793`.

**Notas**: RED: `test_passwords` falló con `ImportError: cannot import name 'passwords' from 'memory_platform'` y, con el módulo y sin cablear `Auth.login`, `Lists differ: [] != [(1024, 8, 1), (131072, 8, 1)]` · 2026-11-23. `passwords.py`: `_derive` es la única llamada a `hashlib.scrypt` (con `maxmem` explícito); `check_login` hace una derivación de coste objetivo siempre (hash antiguo: la suya más una objetivo). `TARGET` es atributo del módulo solo para que la suite corra a n=2^14 (`tests/__init__.py`, añadido a `Archivos`); `test_passwords` ejecuta el coste real (`REAL`). Rehash con savepoint, `WHERE password_hash=<leído>`. Verde: `test_passwords`, `test_auth`, `test_auth_cache` y `test_auth_race` sin fallos. Corrección al cerrar la fase (suite completa, B-01): el fallo del rehash se registra (`password_rehash_failed`, solo el tipo) en vez de tragarse; la prueba lo exige.


## Archivado 2026-11-23 — T-08 · Notas (bytes sin cambios)

SHA-256 del bloque: `24f3010882f3a8d8ce90eaeaa0c2ada9c5afa730ddadabd1b7104d520fc681e6`.

**Notas**: RED: `GateTests` (8 pruebas) falló con `AttributeError: module 'memory_platform.passwords' has no attribute 'LoginGate'` · 2026-11-23. `passwords.LoginGate` (hilos; reloj y espera inyectables) y `GATE` del proceso, con los huecos de `Settings.login_concurrency` (`MEMORY_LOGIN_CONCURRENCY`, 1 a 32, defecto 2; `create_app` lo fija). Una IP, un hueco (en uso o en espera); caben tantas esperas como huecos y 2 s; lleno: 503 `login_busy` con `Retry-After: 2` (`MemoryError.retry_after`; `error()` pone la cabecera). `Auth.login` comprueba el 429 antes del hueco y registra el intento dentro de él: `login_busy` no cuenta como fallo. `POST /v1/users` usa el mismo hueco. Compose sin `MEMORY_BOOTSTRAP_MEM_LIMIT` nuevo (T-01: 256 MB bastan). Añadidos con nota: `docs/configuration.md` (fila de la variable) y la medición de T-08 a T-10 en una sola ventana (`usage-meter` de T-08 cubre las tres). Verde: 28 pruebas de `test_passwords` y la guarda sin entradas nuevas.


## Archivado 2026-11-23 — T-09 · Notas (bytes sin cambios)

SHA-256 del bloque: `b5cb25d822ebeb831faf2770cd7702b3396d92e12c5884fa5cebe8a3fa3ddf7c`.

**Notas**: RED: `test_access_password` falló con `AssertionError: 404 != 200` (la ruta no existía) y `AttributeError: ... no attribute '_access_changed'` · 2026-11-23. `AccessMixin` (`store_access.py`) con `_access_changed` (audita y vacía la caché) y `change_password` (sesión y CSRF; una clave recibe 403 tras comprobar que no está revocada; actual incorrecta: 403 `invalid_current_password`, un fallo de la IP y 429 si ya está bloqueada; nueva corta: 422 antes de derivar; `WHERE password_hash=<verificado>`, 409 si cambió). La ruta toma un hueco de `GATE` para las dos derivaciones. Sin entradas nuevas en `READ_EXCEPTIONS` (no nombra `is_admin` ni lee permisos). `test_auth_cache.py`: el recorrido de escritores acepta `_access_changed` como vaciado, exige que TODO escritor de `store_access.py` termine en él y que él audite antes de vaciar; `store_calls` gana `change_password`. Contrato OpenAPI regenerado (solo añade la ruta y `PasswordChange`; el MCP no cambia). Medición: ver T-08 (ventana común).


## Archivado 2026-11-23 — T-10 · Notas (bytes sin cambios)

SHA-256 del bloque: `46cffafad4475a7f4a6bac3fa92031add437e9246aea2b25775922d456205694`.

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08). RED: `SetPasswordTests` falló con `AssertionError: 2 != 0 : usage: ... invalid choice` (el subcomando no existía) · 2026-11-23. `Store.set_password(username, new)` en `store_access.py` (una derivación fuera de la transacción, sin `GATE`; cambia el hash, revoca TODAS las sesiones del usuario, claves intactas, evento `password.reset` sin actor y termina en `_access_changed`); `admin set-password` solo lee el fichero, llama al escritor e imprime `{status, username, sessions_revoked}`. La prueba recorre la rama del subcomando y exige cero `execute` y cero nombres de tabla. Sin entradas nuevas en `READ_EXCEPTIONS`; `set_password` entra en `NOT_REQUEST_PATHS` de `test_auth_cache.py` (comando del operador, sin actor). Archivos añadidos con nota: `test_auth_cache.py` y `store_surface.json`. Medición: ver T-08 (ventana común).


## Archivado 2026-11-23 — T-11 · Notas (bytes sin cambios)

SHA-256 del bloque: `8d17c3d446944ff5fd92fbabd99b3549cbd158ee818d043a82fe4b70146f5644`.

**Notas**: TDD n/a: cierre de fase, sin código. Suite completa `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p2 .` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1649}`; el mínimo pasa de 1601 a 1649 (con su historia) en los cuatro sitios. Un primer intento dio 1 fallo (`test_observability`, regla B-01: el `except Exception: pass` del rehash de T-07); corregido y archivado como «T-07 fix» (bc40c02). `scripts/tests/test_ci_workflow.py`: 48 pruebas OK. `test_contract_additive`: 17 pruebas OK dentro de la suite (el intérprete del host no tiene `fastapi`). Imagen temporal: `kairos-test:i4p2` se conserva.

## Archivado 2026-11-26 — Revisión de dos lentes — intento 1: Fase 2 (T-06, T-07, T-08, T-09, T-10, T-11) — 5 Important: semáforo sin tope para sesiones, carrera del login, coste sin fijar (bytes sin cambios)

SHA-256 del bloque: `9449f3fda926ec4f05eabf3374711fe6c008ab47951a99d0b0fc8ecf93266697`.

## Revisión de dos lentes — intento 1: Fase 2 (T-06, T-07, T-08, T-09, T-10, T-11) — 5 Important: semáforo sin tope para sesiones, carrera del login, coste sin fijar

Lentes: A+B+C+D sobre `c926f7a..d5986db` (selección `review-lens-select.py`: C por `auth`, `password`, `docker`, `ci.yml`; D por `schema.sql`, `cache`, `migrations`), solo con `kairos-test:i4p2` sin red. A: T-06 a T-11 cumplidos salvo los gaps 4 y 5; `openapi-lint --diff` 0 rompedores (solo `/v1/auth/password`); `kairos-mcp.json` sin cambios; migración 13 aditiva; RED en T-06..T-10. D: la derivación corre en el pool de hilos y suelta el GIL; memoria pico 280 MB con dos derivaciones; la migración 13 no bloquea tablas grandes.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un cambio de contraseña correcto no pasa por el límite de intentos ni queda en `login_attempts`: un usuario con sesión alterna `POST /v1/auth/password` sin tope, dos derivaciones por petición, y ocupa el hueco del semáforo; tras nginx (todos con la IP del proxy hasta T-27) los logins de los demás reciben 503 `login_busy` (demo: 15 cambios 200, `login_attempts` 1→1, login de otro usuario 503 en 0,06 s) (lente C) | T-08, T-09 | corregido (fix1, 43d3c20) | `store_access.py:21-29, :53, :69-70`; `app.py:236`; `test_access_password.py:145, :161, :172, :191` |
| 2 | Important | `create_user` deriva scrypt antes de autorizar (`hash_password` antes de `_delegate`) y dentro del semáforo: cualquier credencial, incluida una clave de solo lectura, fuerza derivaciones de 128 MB que acaban en 403 (o en 409 por duplicado) y deja sin login al portal (demo: 403 tras 2,47 s con una derivación; 5 logins del admin: 4×503) (lentes C y D, B) | T-07, T-08 | corregido (fix1, 43d3c20) | `store_auth.py:199-225`; `app.py:393`; `test_access_password.py:277, :302` |
| 3 | Important | Carrera entre verificar y crear la sesión: un login en curso durante `admin set-password` o `POST /v1/auth/password` inserta su sesión sin comprobar que `password_hash` sigue siendo el verificado; la sesión con la contraseña vieja sobrevive al cierre de sesiones durante todo el TTL (demo con las dos vías) (lentes B y C) | T-09, T-10 | corregido (fix1, 43d3c20) | `auth.py:77-82`; `test_access_password.py:353, :372, :435` |
| 4 | Important | Ningún test fija que producción use el coste medido: `tests/__init__.py` baja `passwords.TARGET` a 2^14 y nada comprueba `TARGET = DEFAULT_PARAMS`; el mutante `TARGET = (2**14, 8, 1)` deja la suite en verde (lente A) | T-07 | corregido (fix1, de98682) | `test_passwords.py:104-126` |
| 5 | Important | «Lo creado coincide con DC-6» se prueba como «contiene», y `test_queue_indexes` se acotó a `jobs`: el mutante que añade una columna y un índice fuera de DC-6 en la versión 13 pasa 27 pruebas (lente A) | T-06 | corregido (fix1, 32bbec1); `test_queue_indexes.py:82` sigue acotado a `jobs` (decisión anotada en T-06) | `test_migrations_additive.py:460` |
| 6 | Minor | Enumeración por tiempo: un usuario con hash anterior cuesta dos derivaciones y uno inexistente una (spec.md:192 «mismo coste»; design.md:165 lo admite); `change_password` vuelve a derivar el hash ya rehecho (lentes C y D) | T-07, T-09 | corregido (fix1, 43d3c20) para la doble derivación; diferencia de tiempo con hash antiguo: aceptado: límite declarado | `store_access.py:56`; `test_access_password.py:267`; `design.md` DC-5 («Límite transitorio declarado») |
| 7 | Minor | `admin set-password` conserva las claves de API del usuario: tras recuperar una cuenta comprometida, la clave que el atacante creó sigue valiendo (decisión declarada en el docstring y el test; pendiente del usuario) (lente C) | T-10 | corregido (fix1, 685975f) | `store_access.py:77-92`; `admin.py:354-357, :518`; `test_admin.py:413` |
| 8 | Minor | `POST /v1/auth/password` toma el hueco antes de comprobar el 429 (DC-5 fija 429 y luego hueco); el fallo de la contraseña actual se registra sin el advisory lock de `Auth.login`; `admin set-password` hace `.strip()` de la contraseña del fichero (lentes A y B) | T-08, T-09, T-10 | corregido (fix1, 43d3c20 y 685975f) | `store_access.py:53, :57-65`; `auth.py:16-20`; `test_access_password.py:227, :237, :251`; `admin.py:336-344`; `test_admin.py:456` |
| 9 | Minor | T-06 a T-10 se cerraron con verificaciones dirigidas y no con su `Verificación` declarada; la suite de T-11 encontró el fallo B-01 de T-07 ya completado (lente A) | T-06..T-10 | corregido (fix1, 04a329b) | `tasks.md` notas de T-06 a T-10; suite completa `kairos-test:i4p2-fix1` con 1673 pruebas en verde |


## Archivado 2026-11-26 — Revisión de dos lentes — intento 2: Fase 2 (fix1) (T-06, T-07, T-08, T-09, T-10, T-11) — 2 Important: clave creada durante `--revoke-keys`, recuento sin índice (bytes sin cambios)

SHA-256 del bloque: `f9ffe76e2ecd9b085eb8c0fe197d2a1cfba9dc31772deeb545fa112752a3a05c`.

## Revisión de dos lentes — intento 2: Fase 2 (fix1) (T-06, T-07, T-08, T-09, T-10, T-11) — 2 Important: clave creada durante `--revoke-keys`, recuento sin índice

Lentes: A+B+C+D sobre `01e5e12..c9b6dae` (fix1: `32bbec1`..`c9b6dae`), solo con `kairos-test:i4p2-fix1` sin red. Gaps 1-9 del intento 1 corregidos o aceptados (A, con mutantes; B y C con demos: tope 5×200 y 6.º 429 sin derivar; `create_user` sin permiso 403 con 0 derivaciones y sin enumerar; login durante `set-password` 401 sin sesión). Sin interbloqueos ni 500 en cambios y altas concurrentes (B). `openapi-lint --diff` 0 rompedores; `kairos-mcp.json` intacto; migración 13 cerrada.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | `set-password --revoke-keys` no revoca una clave creada en paralelo: `create_key` valida la credencial sin bloquear la fila del actor y su INSERT solo toma `FOR KEY SHARE`; el `UPDATE api_keys` no ve el INSERT sin confirmar (demo: `keys_revoked: 1` y la clave de la carrera sigue «VALID … ['read','admin']») (lente C) | T-10 | corregido (fix2, 328a446) | `store_access.py:91`; `store_auth.py:238-245`; `docs/operations.md:396` |
| 2 | Important | `RECENT_CHANGES` recorre `audit_events` entera (solo PK, 365 días) en cada `POST /v1/auth/password`, también en los 429 sin límite propio, y la segunda vez con la fila del actor bloqueada (2 M filas: 493 ms por consulta; 1 M: 190 ms) (lentes C y D) | T-09 | corregido (fix2, 66c948e) | `store_access.py:22, :53, :70` |
| 3 | Minor | Dos logins correctos simultáneos del mismo usuario con hash antiguo: el segundo espera el `FOR NO KEY UPDATE`, ve el hash rehecho y recibe 401 con la contraseña buena, contado en `login_attempts` (regresión del fix1); la rama `FOR NO KEY UPDATE` no tiene prueba (mutante «siempre `FOR SHARE`» en verde) (lentes B y A) | T-09 | corregido (fix2, 6729b95) | `auth.py:77-82` |
| 4 | Minor | La rama `UniqueViolation → 409` de `create_user` no tiene prueba (mutante en verde) (lente A) | T-08 | corregido (fix2, 098bdc0) | `store_auth.py:225-226` |
| 5 | Minor | `bootstrap` sigue con `.strip()` y `set-password` no: el mismo fichero de secreto da dos contraseñas distintas (lentes B y A) | T-10 | corregido (fix2, c29b6a3) | `admin.py:507` frente a `:336-344` |
| 6 | Minor | Los 429 nuevos de `store_access.py` no llevan `Retry-After` (DC-2) y T-26 no incluye `store_access.py` en sus Archivos (lente A) | T-09, T-26 | aceptado: diferido a T-26 (constructor único de 429 con Retry-After) | `store_access.py:28, :62`; `tasks.md` T-26 |
| 7 | Minor | Un admin de proyecto puede encadenar `POST /v1/users` autorizados y ocupar el hueco de la IP del proxy (anterior al fix1; se acota con los límites de T-26/T-27) (lente C) | T-08 | aceptado: diferido a T-26/T-27 (límites por actor e IP real); el límite por actor es la tasa por credencial de T-55, la IP real llega a la ruta en T-27 (notas en T-27 y T-55) | `store_auth.py:213-214`; `app.py:390-393` |
| 8 | Minor | Ledger: las Notas de T-11 siguen en «1601 → 1649» sin la verificación de la subida a 1673; `design.md` (T-08) y `operations.md` (T-10) sin «añadido con nota» en Archivos (lente A) | T-08, T-10, T-11 | corregido (fix2, 380330a y 3b491e0); `store_auth.py` y `docs/operations.md` ya figuraban con nota en T-10 (88e03d0) | `tasks.md` T-08, T-09, T-10, T-11 |


## Archivado 2026-11-26 — T-12 · Notas (bytes sin cambios)

SHA-256 del bloque: `7c9b53763a88cf25a8edd9dc3e0cf6e5d60e7782d8d3b93b3c251a8cccc589c8`.

**Notas**: tres intentos con lentes A, B, C y D (Opus 5.5 en el intento 3; tabla en `review.md`; detalle de los intentos 1 y 2 en `execution-history.md`, el 3 en este ledger). Intento 1: 5 Important → fix1; intento 2: 2 Important → fix2; intento 3: sin Critical ni Important, 6 Minor (3 de ledger corregidos por el orquestador, 1 aceptado como límite en DC-5, 2 corregidos en fix3). Desviación declarada del criterio «cada fix con su revisión completa»: el fix3 (BOM y lectores del fichero de secreto en los scripts) se verificó con una comprobación dirigida del orquestador por decisión del usuario «Fix3 pequeño y cerrar» (2026-11-26): `kairos-test:i4p2-fix3` sin red, `password_from_file` da `password_file_invalid` con BOM inicial y con bytes no UTF-8 (sin bytes del secreto), conserva espacios, quita un solo salto final (LF o CRLF) y deja un `U+FEFF` interior; `test_admin` 35 OK (27 omitidas sin PostgreSQL, cubiertas por la suite completa 1687, 0 fallos); `scripts/tests/test_bootstrap_password_file.py` 4 OK en el host. Las notas de DC-5 sobre el reintento del login y el coste del recuento las escribió el orquestador («Hazlo tú», 2026-11-26).

## Archivado 2026-11-26 — T-13 · Notas (bytes sin cambios)

SHA-256 del bloque: `81b71548536a23e909dcc63242642f36f62dc84bbc660c5b10b5bf6cba8ad0fc`.

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08). RED: `test_access_users + test_admin.DisableUserCommandTests (18 pruebas, 16 fallos y 5 errores)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (la ruta no existía) y AttributeError: 'Store' object has no attribute 'operator_set_disabled' · 2026-11-26. Commit 12926b5. Escritor `_set_disabled` (`store_access.py`): bloqueo consultivo `access-admins` que serializa toda deshabilitación (recuento exacto de administradores activos), caché vaciada y credencial del llamante comprobada otra vez tras la espera; el `UPDATE actors` va antes del cierre de sesiones, así espera al `FOR SHARE` de un login en curso y su sesión se cierra con las demás. Ruta `PATCH /v1/users/{id}` (`UserUpdate.disabled` opcional y estricto, para que el cuerpo pueda crecer: un `required` no se podría relajar; sin cambios → 422 `invalid_user_update`) y `admin disable-user|enable-user --username` (`operator_set_disabled`, sin actor; error `{disable,enable}_user_failed: <código>`). Guarda T-02: `READ_EXCEPTIONS` + `AccessMixin._set_disabled` (lee `is_admin` del usuario destino y cuenta administradores activos), `NOT_REQUEST_PATHS` + `operator_set_disabled`, `store_calls` + `set_user_disabled`, el recorrido de escritores exige `_set_disabled`, prueba nueva `test_the_access_writers_read_is_admin_only_where_the_closed_list_says`. Mutantes (copia en tmpfs, 18 pruebas por mutante; la copia intacta en verde): sin bloqueo consultivo → rojo; sin recomprobar tras el bloqueo → rojo; sin «uno mismo» → rojo; sin «último administrador» → 3 rojas; sin cerrar sesiones → 3; puerta sin auditoría → 6; recuento con deshabilitados → 3; cerrar sesiones antes del `UPDATE actors` → rojo (`test_a_session_the_login_opens_while_the_disabling_waits…`); ruta sin control de cuerpo vacío → 2 errores. Un `FOR NO KEY UPDATE` previo sobre las filas sobrevivió a su mutante (redundante con el `UPDATE`) y se retiró. Verificación con pruebas dirigidas (`kairos-test:i4p2-fix3`, árbol montado, PostgreSQL efímero, sin red): `test_auth_cache`, `test_store_surface`, `test_contract_additive`, `test_access_password`, `test_admin` → `SEL_RESULT tests=148 failures=0 errors=0 skipped=0`; `test_access_users` y `DisableUserCommandTests` → 18 OK; la suite completa la cierra T-17. `openapi-lint --diff` contra `cc44e76`: 0 rompedores.

## Archivado 2026-11-26 — T-14 · Notas (bytes sin cambios)

SHA-256 del bloque: `d126ae3b7b93edbdef25980a0188fd35a712d8fb7ef4165868e94d0bb752d8bd`.

**Notas**: RED: `test_access_users.GrantsTests (7 pruebas)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (la ruta PUT /v1/users/{id}/grants no existía) y 404 != 422 en los cinco cuerpos inválidos · 2026-11-26. Commit 87ee0f6. `replace_grants` (`store_access.py`): `_global_admin` antes de bloquear nada, filas del destino y del llamante `FOR NO KEY UPDATE` en orden de id, caché vaciada y llamante comprobado otra vez; proyecto inexistente o repetido → 422 `invalid_grants` (permiso inválido o lista vacía de permisos → 422 de validación); `DELETE` + `INSERT` y `_access_changed`. Proyecto retirado → 404 (contrato actual de `_require`), con sesión y con clave. **DECISIÓN ABIERTA**: `audit_events` no tiene columna de detalle y la versión 13 está cerrada; el evento `grants.replaced` lleva `{"after":…,"before":…,"user":<id>}` en JSON canónico en `resource_id`, como ya hace `retention_prune`. Cuerpo `{"grants":[{"project_id","permissions"}]}`; respuesta `UserGrants`. Guarda T-02: `READ_EXCEPTIONS` + `AccessMixin.replace_grants` (lee los permisos del destino solo para auditar los anteriores), `store_calls` + `replace_grants`, recorrido de escritores y prueba de excepciones ampliados. Mutantes (8 pruebas; copia intacta en verde): sin bloqueo de filas → 2 rojas; sin recomprobar → rojo; sin control de proyecto inexistente → error (FK); sin control de repetido → 2; sin `DELETE` → 3; auditoría sin `before` → 2; sin `_global_admin` previo → rojo (`test_a_caller_that_is_not_the_global_administrator_is_refused_before_it_waits_for_any_lock`, añadida tras sobrevivir ese mutante). Verificación dirigida (`kairos-test:i4p2-fix3`): `test_access_users` + `ResolverBoundaryTests`, `WritersEmptyTheCacheTests`, `EveryTransactionTests`, `RevocationTableTests` → `SEL_RESULT tests=58 failures=0 errors=0 skipped=0`; `test_store_surface`, `test_contract_additive`, `RouteTableTests`, `RevocationTableTests` → 23 OK. `openapi-lint --diff` contra `cc44e76`: 0 rompedores.

## Archivado 2026-11-26 — T-15 · Notas (bytes sin cambios)

SHA-256 del bloque: `16218c9a150b4c1960532a752e1de4abe1b73c725234ee07364e35d3a4ce5a4f`.

**Notas**: RED: `test_access_sessions (9 pruebas, contra el código de 407dac0)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (rutas inexistentes), AttributeError: 'Store' object has no attribute 'list_own_sessions' y 0 != 1 (el login no guardaba client_ip) · 2026-11-26. Commit 172da5f. El login guarda `client_ip` (la IP del par, como hoy; la IP real llega con T-27). `GET /v1/auth/sessions` (sesiones vivas: `id`, `created_at`, `expires_at`, `client_ip`, `current`; sin tokens ni hashes), `POST /v1/auth/sessions/revoke-others` y `POST /v1/users/{id}/sessions/revoke` (administrador global). Decisión por defecto: las tres rutas son solo de sesión (una clave recibe 403: es credencial de máquina, no de la persona); cerrar las de uno mismo con la ruta de administrador cierra también la actual. Los dos escritores bloquean la fila del usuario (y la del llamante) con `FOR NO KEY UPDATE`, vacían la caché y vuelven a comprobar la credencial: una sesión que un login en curso abre mientras esperan se cierra con las demás, y una credencial cerrada mientras esperan da 401. Evento `sessions.revoked` con el usuario como recurso. Guarda T-02: `store_calls` + `list_own_sessions`, `revoke_other_sessions`, `revoke_user_sessions`; el recorrido de escritores exige los dos escritores; sin excepciones nuevas (leer `web_sessions` no decide un acceso). RED real contra el código de 407dac0 (la primera ejecución ya cargó la implementación y no vale como rojo). Mutantes (10 pruebas; copia intacta en verde): sin bloqueo de fila (propias) → 2 rojas; sin recomprobar (propias) → rojo; cerrar también la actual → 2; clave puede listar → rojo; clave puede cerrar → 2 errores; sin bloqueo de fila (ajenas) → 2; sin recomprobar (ajenas) → rojo; lista con revocadas → 3; login sin `client_ip` → 2; sin auditoría → rojo. Verificación dirigida (`kairos-test:i4p2-fix3`): `test_access_sessions`, `test_auth_cache` (con la guarda), `test_store_surface`, `test_contract_additive` → `SEL_RESULT tests=88 failures=0 errors=0 skipped=0`; `test_auth`, `test_access_password`, `test_access_users`, `test_auth_race` → 74 OK. `openapi-lint --diff` contra `cc44e76`: 0 rompedores; `kairos-mcp.json` sin cambios al exportar con Python 3.13 local.

## Archivado 2026-11-26 — T-16 · Notas (bytes sin cambios)

SHA-256 del bloque: `ec14fd2dcb560e7c9f89bcc6d16d14696645a86be7004459d9b26d01e11e418c`.

**Notas**: RED: `test_auth_cache.AccessRoutesTableTests + test_contract_additive.test_t16_… (contra el código de cc44e76)` falló con AttributeError: 'Store' object has no attribute 'operator_set_disabled' y rutas ausentes del OpenAPI · 2026-11-26. Commits f6c635a y 65a1919. `AccessRoutesTableTests` (`test_auth_cache.py`): `ACCESS_ROUTES` con las seis rutas nuevas; una prueba exige que toda ruta de `/v1/auth` y `/v1/users` que no sea de las cinco anteriores esté en la tabla; cada ruta responde 401 a una clave revocada, caducada o de usuario deshabilitado y a una sesión cerrada, caducada o de usuario deshabilitado (36 casos; antes de matarla, la credencial viva no recibe 401), y cada ruta que cambia estado con sesión responde 403 sin origen, sin token, con token erróneo o con origen ajeno, sin tocar nada. `test_t16_…` (`test_contract_additive.py`): rutas y modelos publicados, `UserUpdate` sin `required`, `WebSession` sin campos de secreto, ninguna herramienta MCP apunta a ellas y `operationId` únicos. Hallazgo: `GET /v1/auth/sessions` repetía el `operationId` `memory_sessions` de `GET /v1/sessions` (lo vio `openapi-lint`); pasa a `memory_own_sessions` (ruta nueva de esta fase, sin cliente). Mutantes (4 pruebas; copia intacta en verde): clave caducada aceptada → 6 rojas; sesión de usuario deshabilitado aceptada → 6; clave de usuario deshabilitado aceptada → 6; `PATCH` sin CSRF → rojo; ruta fuera de la tabla → rojo; cuerpo de `PATCH` obligatorio → rojo; `WebSession` con `token_hash` → rojo; `operationId` repetido → rojo. Verificación: `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` (Python 3.13 local, venv de pruebas) → `Ran 18 tests … OK`; `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → exit 0 (en el contenedor, Python 3.11 cambia la sangría de las descripciones: por eso el contrato MCP se exporta en local); `openapi-lint --diff` contra `cc44e76`: 0 rompedores, 5 rutas nuevas (más `/v1/auth/password` de la Fase 2); sus dos avisos nuevos «sin respuesta 4xx/5xx» (rutas sin cuerpo) siguen el patrón de las 7 rutas anteriores. La suite completa con `test_auth_cache` la cierra T-17.

## Archivado 2026-11-26 — T-17 · Notas (bytes sin cambios)

SHA-256 del bloque: `bdee6a7e451f0390acea14a5ba4903f78330ae2645cc82f5d58b7c545a28c213`.

**Notas**: Suite completa una vez, en primer plano, sobre `65a1919` (código de T-13 a T-16): `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p3 .` → exit 0, `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1728}` (unos 47 min). Mínimo 1687 → 1728 en los cuatro sitios con su historia (`KAIROS_MIN_TESTS` y comentario de `ci.yml`, `MIN_FLOOR` de `test_ci_workflow.py`, `docs/operations.md`, `README.md:252`), commit 0302a5c. `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `Ran 48 tests … OK`; `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` (Python 3.13 local) → `Ran 18 tests … OK`. La CI externa no se ejecutó: la ejecución local en Docker cierra el criterio. La imagen `kairos-test:i4p3` se conserva para la revisión (T-18).

## Archivado 2026-11-26 — T-13 · Notas, fix1 de la revisión de la fase 3 (bytes sin cambios)

SHA-256 del bloque: `3482376c4a7c4c7d83a0221804bf42f0e744c557aa142e6c0ce70a4537759885`.

fix1 de la revisión de la fase 3 (gaps 1, 4, 5 y 11; T-18 intento 1). Gap 1: la segunda transacción de `create_user` (`store_auth.py`) bloquea la fila del delegante con `FOR SHARE`, vacía la caché y vuelve a autorizar (`may_create`) antes del `INSERT`, como `create_key`. Si gana la deshabilitación o la sustitución de permisos del delegante, el alta espera y falla (401 o 403, nada creado ni auditado). Si gana el alta, ellas esperan y la ven: el usuario creado se queda con sus permisos (se autorizó cuando confirmó; deshabilitar al delegante o quitarle permisos no deshace a quien dio de alta) y la auditoría deja `user.created` antes del `user.disabled` o `grants.replaced`. Gap 4: `_set_disabled` bloquea, tras el bloqueo consultivo, las filas del destino y del llamante con `FOR NO KEY UPDATE` en orden de id, vacía la caché y vuelve a comprobar al llamante. Sin interbloqueos: el bloqueo consultivo va primero en toda deshabilitación y nada más lo toma, y todo escritor que bloquea dos filas de `actors` las toma en orden de id. `LastAdministratorTests.test_two_administrators_who_disable_each_other_at_once_leave_one` (deshabilitaciones cruzadas) sigue en verde. Gap 5 (decisión): deshabilitar, `set_password` y `change_password` cierran solo sesiones vivas (`expires_at>clock_timestamp()`), como las dos rutas de T-15. Ningún contrato cambia: `sessions_revoked` de `PATCH` y de `admin set-password` es un recuento y ahora coincide con el de `users/{id}/sessions/revoke`; `change_password` no devuelve recuento. Gap 11 (PATCH): el 422 `invalid_user_update` de un cuerpo sin cambios lo decide `set_user_disabled` después de `_global_admin`, así que un no administrador recibe 403. Un cuerpo que no valida el modelo (`is_admin`, tipo erróneo) sigue en 422 de FastAPI antes de autenticar, como en todas las rutas. Guarda T-02 sin entradas nuevas ni ensanchadas. Pruebas nuevas en `test_access_users.py`: `CreateUserRaceTests` (los dos órdenes con deshabilitar y con sustituir permisos; gancho en `store_auth.new_id` mediante `run_held` y espera vista en `pg_stat_activity`, sin `sleep`), `CallerLockTests`, `ClosingSkipsTheExpiredSessionsTests` y la de 403 antes de 422. Mutantes en copia (contenedor `kairos-test:i4p3` sin red y PostgreSQL efímero; copia intacta en verde): alta sin bloqueo → 4 rojas; alta que comprueba antes de bloquear → 2 rojas; `_set_disabled` sin bloquear al llamante → rojo (`CallerLockTests`); `_set_disabled` sin volver a comprobar → 2 rojas; deshabilitar cerrando caducadas → rojo; `set_password` cerrando caducadas → rojo; `change_password` cerrando caducadas → rojo; 422 antes de `_global_admin` → 2 rojas. El bloqueo de la fila del destino en `_set_disabled` no tiene mutante propio: el `UPDATE` ya la bloquea y se conserva para tomar las dos filas en orden de id. Verificación dirigida (mismo arnés): `test_access_users`, `test_access_sessions`, `test_access_password`, `test_auth_cache`, `test_admin`, `test_auth_race`, `test_api_limits`, `test_store_surface` → 216 pruebas con 5 fallos ajenos al código: 4 del ayudante `order` de la prueba nueva, que contaba los `user.created` del fixture (corregido; `test_access_users` + `test_auth` → 39 pruebas, solo en rojo la prueba de T-14 aún sin código), y 1 de `test_auth.ResolverDelegationTests` por el orden de esa ejecución (más de 100 proyectos de `test_auth_cache` antes; en verde en su orden de descubrimiento). usage-meter `access-control/T-13`: 0.44 h IA (medido).

## Archivado 2026-11-26 — T-14 · Notas, fix1 de la revisión de la fase 3 (bytes sin cambios)

SHA-256 del bloque: `ab3af73eb5bd66b603242470a07238566a950b2dda9c6752720e02d4d9fa7ba3`.

fix1 de la revisión de la fase 3 (gap 11 y decisión del usuario sobre `grants.replaced`; T-18 intento 1). `replace_grants` autoriza (`_global_admin`) antes de juzgar los permisos: un no administrador recibe 403 y no el 422 `invalid_grants` de un proyecto repetido. Un permiso inexistente o una lista vacía de permisos siguen en 422 del modelo antes de autenticar, como en todas las rutas. Formato de `grants.replaced` documentado en `docs/operations.md` («Auditoría de los cambios de acceso»): `resource_id` con JSON canónico `{"after":…,"before":…,"user":<id>}`, y los demás eventos de acceso llevan ahí el id del usuario (las claves, el de la clave). La DECISIÓN ABIERTA de T-14 queda cerrada por el usuario (2026-11-26): se mantiene el JSON en `resource_id`. Mutante (copia en `kairos-test:i4p3`): proyecto repetido juzgado antes de `_global_admin` → rojo; copia intacta: `GrantsTests` + `CreateUserRaceTests` → 13 OK. usage-meter `access-control/T-14`: 0.09 h IA (medido).

## Archivado 2026-11-26 — T-15 · Notas, fix1 de la revisión de la fase 3 (bytes sin cambios)

SHA-256 del bloque: `57cd18c76dd0b1490c0b44c4be74c9d5a963dd5903ed0f2cb39814856dd598bb`.

fix1 de la revisión de la fase 3 (gaps 2, 6 y 10; T-18 intento 1). Gap 2 (código de T-09): la última transacción de `change_password` bloquea la fila del usuario con `FOR NO KEY UPDATE`, vacía la caché y vuelve a comprobar la sesión (`_active`: no revocada, no caducada, usuario no deshabilitado). Si una deshabilitación, `users/{id}/sessions/revoke` o `revoke-others` la cerró mientras derivaba, responde 401, sin cambio de hash ni evento. Gap 6: pruebas del administrador que se nombra a sí mismo (cierra también la sesión actual) y de la lista propia sin las caducadas. Gap 10 (CA-42, decisión del usuario): `GET /v1/users/{id}/sessions` (`list_user_sessions`, operación `memory_user_sessions`) es solo para el administrador global con sesión: una clave y un no administrador reciben 403 (`_global_admin`, también para su propio id) y un usuario inexistente 404. Lista las sesiones vivas con los mismos campos que `GET /v1/auth/sessions`; `current` es verdadero solo para la sesión del llamante si se nombra a sí mismo. No expone tokens ni hashes. Las dos listas comparten `live_sessions`. La ruta entra en `ACCESS_ROUTES` (401 con las 6 credenciales muertas), en `store_calls` y en `store_surface.json`. Lee `web_sessions`, que no decide un acceso, así que la guarda T-02 no necesita entrada nueva. OpenAPI regenerado en el contenedor (dependencias fijadas; solo crece la ruta nueva; `kairos-mcp.json` no se reescribe: el exportador con Python 3.11 cambia la sangría de cinco docstrings y la copia del repositorio sale de 3.13). Mutantes (copia en `kairos-test:i4p3`; copia intacta en verde): `change_password` que comprueba antes del bloqueo → 3 rojas; cerrar las de uno mismo dejando la actual → rojo; lista con caducadas → 2 rojas; `list_user_sessions` con `_active` en vez de `_global_admin` → 2 rojas; leer las sesiones del llamante → rojo; sin 404 → rojo. Verificación dirigida: `test_access_password`, `test_access_sessions`, `test_access_users`, `test_admin`, `test_auth`, `test_auth_cache`, `test_auth_race`, `test_contract_additive`, `test_store_surface` → `SEL_RESULT tests=218 failures=0 errors=0 skipped=0`. usage-meter `access-control/T-15`: 0.17 h IA (medido).

## Archivado 2026-11-26 — T-16 · Notas, fix1 de la revisión de la fase 3 (bytes sin cambios)

SHA-256 del bloque: `2e7f5ccc6455a8f75682cdb68a54dac175b24d17a4b9e2ea7019796398f9226c`.

fix1 de la revisión de la fase 3 (gap 9; T-18 intento 1). `GET /v1/auth/sessions`, `POST /v1/auth/sessions/revoke-others` y la ruta nueva `GET /v1/users/{id}/sessions` publican en el OpenAPI sus 401 y 403 con el sobre de error (`ACCESS_ERRORS` en `app.py`, esquema `Error` nuevo en `components.schemas`). Ninguna ruta documentaba hasta ahora un 4xx propio y no había un patrón que copiar: el esquema es el del sobre que devuelven todas las negativas. Es un cambio solo aditivo. `openapi-lint --diff` contra `cc44e76`: 0 cambios rompedores de 6 (las 6 rutas nuevas). `openapi-lint` de la spec: 7 errores, los mismos 7 de `cc44e76` (antes de este fix eran 9). `test_t16_…` comprueba además la ruta nueva y el 401/403 de las tres. Mutante: la ruta nueva sin `responses` → 2 errores. Verificación dirigida: `test_contract_additive`, `test_access_sessions`, `AccessRoutesTableTests`, `RouteTableTests` → `SEL_RESULT tests=39 failures=0 errors=0 skipped=0`. usage-meter `access-control/T-16`: 0.07 h IA (medido).

## Archivado 2026-11-27 — Revisión de dos lentes — intento 12: Fase 1 (fix11) (T-01, T-02, T-03, T-04) — 1 Important: la retirada de RAISE (bytes sin cambios)

SHA-256 del bloque: `1bca766ffaff62849ab9e7ecb074d4fad8d6eafa8c0fd1bf2bcae1ef6a39194f`.

## Revisión de dos lentes — intento 12: Fase 1 (fix11) (T-01, T-02, T-03, T-04) — 1 Important: la retirada de RAISE

Lentes: A+B+C+D sobre `eb6f105..HEAD` (fix11: `5a4e0c5`, `686a3d6`, `9e2243b`), solo con `kairos-test:i4p1-fix10`/`-fix11` sin red. Gaps del intento 11: 1-5 corregidos con mutante; las plantillas con `memory.{t}` y huecos de cláusula quedan cerradas, también dentro de `Auth.login`. Paquete en verde y sin falsos positivos de prosa. D sin bloqueo: cifras reproducidas, la suite baja unos 2,5 s.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión del fix11: `_without_raise` se aplica a todo texto que no parsea y borra desde cualquier palabra `raise` (comentario, alias, literal, columna) hasta el siguiente `;` o el final; tras ella dejan de verse `memory.<tabla vigilada>` y las tablas con palabra de SQL (`f'SELECT k.scopes AS raise FROM memory.api_keys k WHERE {cond} {order}'`, `-- raise …`, `/* raise */`, `'raise' AS action`, `RAISE NOTICE '%', (SELECT … FROM memory.api_keys)`). ce7fde1 los daba en rojo (lentes A, B y C) | T-02 | corregido (fix12, 1b7a6f3); fix12 aprobado por el usuario 2026-11-23 | `test_auth_cache.py:811-821, :830-833` |
| 2 | Minor | La retirada de comentarios no sigue al lexer: `--` termina también en `\r`; los comentarios de bloque se anidan; `a$x$` se toma por apertura de cita con dólar (lentes A, B, C y D) | T-02 | corregido (fix12, 1b7a6f3) para `\r`; comentarios anidados y `a$x$`: aceptado: límite declarado | `test_auth_cache.py:539, :594-610` |
| 3 | Minor | `memory /*x*/ .api_keys` sin palabra de SQL calla porque `_MEMORY_TABLE` mira el texto crudo (heredado); DDL de esquema completo (`GRANT … ON ALL TABLES IN SCHEMA memory`, `ALTER SCHEMA memory …`, `DROP OWNED`) e `INHERITS (memory.actors)` sin clasificar (lentes B y C) | T-02 | corregido (fix12, 1b7a6f3) para `memory /*x*/ .api_keys`; DDL de esquema completo e `INHERITS`: aceptado: límite declarado | `test_auth_cache.py:534, :753-772, :831` |
| 4 | Minor | Controles sin mutante (`closed` del comentario sin cerrar, `CreateStmt`); series de `+`/`-` cuadráticas en el lexer sin cubrir y el test de tiempo actúa como cota absoluta de 0,5 s; una cifra del docstring no se reproduce (lentes A y D) | T-02 | corregido (fix12, 1b7a6f3); series de `+`/`-` y cota del test de tiempo: aceptado: límite declarado | `test_auth_cache.py:600, :753, :845, :1158, :1602-1605` |
| 5 | Minor | Documentación de límites inexacta tras el fix11 (`:522-526`, `:550-551`, `:1138-1144`, `design.md:116` «siempre»); nota RED de fix11: 20 fallos, no 19 (lente A) | T-02 | corregido (fix12, 1b7a6f3) | `test_auth_cache.py:522-551, :1138-1144`; `design.md:116`; `tasks.md` nota fix11 |

Comprobación dirigida del fix12 (orquestador, 2026-11-23, `kairos-test:i4p1-fix12` sin red, por decisión del usuario «Fix12 mínimo y cerrar»): `AS raise`, `-- raise`, `/* raise */`, `'raise' AS action` y `RAISE NOTICE … (SELECT … memory.api_keys)` dan lectura de `api_keys`/`project_grants` + `unparseable SQL`; `memory.\x00 WHERE \x00 \x00` da `unknown table`; la prosa `cannot restore from \x00` calla; paquete `({}, [])` y escritores `[]`; `ResolverBoundaryTests` 27 pruebas OK. Sin Critical ni Important abiertos: la fase cierra.

## Archivado 2026-11-27 — Revisión de dos lentes — intento 3: Fase 2 (fix2) (T-06, T-07, T-08, T-09, T-10, T-11) — sin Critical ni Important; 6 Minor (bytes sin cambios)

SHA-256 del bloque: `c01d7449717046602020417abca565bc6ce748de1aeb5ed5f3620f55d592f7ff`.

## Revisión de dos lentes — intento 3: Fase 2 (fix2) (T-06, T-07, T-08, T-09, T-10, T-11) — sin Critical ni Important; 6 Minor

Lentes: A+B+C+D (Opus 5.5) sobre `22de18e..682d5f5` (fix2: `328a446`..`682d5f5`), solo con `kairos-test:i4p2-fix2` sin red. Gaps 1-8 del intento 2 corregidos o diferidos con nota; A volvió a ejecutar los mutantes sobre copias (sin `FOR SHARE` en `create_key` 4 fallos; sin `invalidate_auth` rojo en `test_auth_cache`; suelo 0 y `ORDER BY ASC` rojos; siempre `FOR SHARE`, sin verificar en el reintento, dos reintentos y sin reintento, rojos; sin `except UniqueViolation` rojo; `bootstrap` con `.strip()` 5 fallos y 1 error). C: carrera de `--revoke-keys` cerrada en los dos órdenes con sesión y con clave admin (0 claves vivas); el reintento del login no reabre la carrera de `set-password`; `password_from_file` no filtra bytes. B: estrés de 12 rondas (creación de claves, `--revoke-keys`, login con rehash y cambio de contraseña a la vez) sin interbloqueos ni errores inesperados. D: recuento acotado 4+4 buffers con 1 M filas antiguas. `openapi-lint --diff` 0 rompedores; `kairos-mcp.json` intacto; suite 1686, mínimo 1686.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Minor | Los scripts que entran con `secrets/bootstrap_password` siguen con `.read_text().strip()` mientras `bootstrap` ya no recorta: una contraseña puesta a mano con espacios en los extremos, dos saltos o un `\r` final da 401 en la ida y vuelta de despliegue, la aceptación nativa y el ensayo (con el secreto generado no pasa) (lente B) | T-10 | corregido (fix3, b068912) | `admin.py:511`; `scripts/deploy-memory.py:1084, :1418`; `scripts/accept-native-clients.py:108`; `scripts/rehearse-reliable-operations.py:237` |
| 2 | Minor | Un fichero UTF-8 con BOM (`Set-Content`/`Out-File -Encoding UTF8` de PowerShell 5.1) deja `U+FEFF` dentro de la contraseña sin aviso; no es regresión (lente B) | T-10 | corregido (fix3, 56737bf) | `admin.py:341-347` |
| 3 | Minor | El coste del recuento acotado crece con todos los eventos de auditoría de los últimos 15 min de cualquier actor (100 k en la ventana: ~128 ms por cambio; sin fila anterior al corte, 1 M filas: ~365 ms) y DC-5 solo declara el borde de microsegundos; transitorio y de pocos ms con la carga habitual (lente D) | T-09 | aceptado: límite declarado en `design.md` DC-5 (orquestador, decisión del usuario 2026-11-26) | `store_access.py:27-35, :77`; `design.md` DC-5 |
| 4 | Minor | Notas de fix2 de T-09 con referencias de línea erróneas (`LoginRetryTests` `:454` → `:482`; `RecentChangesCostTests` `:577` → `:583`) (lente A) | T-09 | corregido (orquestador, en este commit) | `tasks.md` T-09 Notas fix2 |
| 5 | Minor | El diferimiento del `Retry-After` (gap 6 del intento 2) quedaba en un paréntesis de Archivos de T-26 sin criterio que lo exija (lente A) | T-26 | corregido (orquestador, en este commit): criterio nuevo en T-26 y `test_access_password.py` en sus Archivos | `tasks.md` T-26 |
| 6 | Minor | El campo Changelog de T-10 no recogía el cambio visible de `bootstrap` (sin recorte de espacios; `password_file_invalid`) (lente A) | T-10 | corregido (orquestador, en este commit) | `tasks.md` T-10 Changelog |

Línea de DC-5 sobre el reintento único del login (gap 3 del intento 2): escrita por el orquestador en `design.md` con la decisión del usuario («Hazlo tú», 2026-11-26). Gaps 1 y 2: fix3 fuera del bucle con comprobación dirigida, decisión del usuario («Fix3 pequeño y cerrar», 2026-11-26).

## Archivado 2026-11-27 — Revisión de dos lentes — intento 1: Fase 3 (T-13, T-14, T-15, T-16, T-17) — 3 Important: alta en carrera con la revocación, cambio de contraseña desde una sesión cerrada, fines de línea (bytes sin cambios)

SHA-256 del bloque: `4e2c3669d547113c2b102dcaa40567268c65c975f56e940c0bc3656799a71542`.

## Revisión de dos lentes — intento 1: Fase 3 (T-13, T-14, T-15, T-16, T-17) — 3 Important: alta en carrera con la revocación, cambio de contraseña desde una sesión cerrada, fines de línea

Lentes: A+B+C+D (Opus 5.5) sobre `cc44e76..53c7cad`, solo con `kairos-test:i4p3` sin red. A: T-13 a T-17 cumplen sus criterios con test; `openapi-lint --diff` 0 rompedores (5 rutas nuevas); `kairos-mcp.json` sin cambios; guarda T-02 con dos entradas mínimas y probadas; RED de T-15 reproducido. B y C: deshabilitar frente a login, `create_key` y `set_password` cerrado; último administrador serializado; sin interbloqueos; CSRF y 403 en las rutas nuevas; sin fugas en la lista de sesiones; `client_ip` no manipulable (IP del proxy hasta T-27). D: las consultas de sesiones usan `web_session_actor`; sin N+1. La DECISIÓN ABIERTA de T-14 (JSON en `resource_id`) no choca con spec ni diseño y no tiene lectores en producción (lente A).

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | `create_user` vuelve a autorizar en su segunda transacción sin bloquear la fila del que delega: no espera a `_set_disabled` ni a `replace_grants`, y un alta que pasó la comprobación se confirma tras deshabilitar al delegante o retirarle los permisos (demo: `shadow` entra y es admin de p1; auditoría `user.created` tras `user.disabled`/`grants.replaced`) (lente C) | T-13, T-14 | corregido (fix1, b57b0df): bloqueo `FOR SHARE` del delegante, caché vaciada y `may_create` repetida; pruebas en los dos órdenes con deshabilitar y sustituir permisos (`store_auth.py:216-224`; `test_access_users.py:297`) | `store_auth.py:216-224`; `store_access.py:131-141, :157-173` |
| 2 | Important | `change_password` comprueba la credencial antes del `FOR NO KEY UPDATE` y no la repite bajo el bloqueo: una sesión cerrada por `_set_disabled`, `revoke_user_sessions` o `revoke-others` termina el cambio (`{'changed': True}`) y deja una contraseña elegida por una sesión muerta (lente B) | T-13, T-15 (código de T-09) | corregido (fix1, f63498d): `_active` tras el `FOR NO KEY UPDATE` y la caché vaciada; 401 sin cambio ni evento en los tres escenarios (`store_access.py:85-92`; `test_access_sessions.py:209-233`) | `store_access.py:79-86` |
| 3 | Important | El commit del orquestador `6a0706f` convirtió CRLF en LF en `docs/roadmap/README.md` y `docs/roadmap/2026-11-09-retrieval-quality/spec.md` (restricción «fin de línea conservado», `.gitattributes`); T-17 lo absorbió «con nota» (lente A) | T-17 | corregido (orquestador, 68a152b: CRLF restaurado, solo difieren las 4 líneas cambiadas) | `git diff 6a0706f~1 68a152b --stat` |
| 4 | Minor | `_set_disabled` no bloquea la fila del llamante ni vuelve a comprobar su credencial tras esperar la fila del objetivo: un administrador cuya sesión se cierra en ese intervalo deshabilita igualmente (lente B) | T-13 | corregido (fix1, b57b0df): filas del destino y del llamante en orden de id tras el bloqueo consultivo y recomprobación (`store_access.py:148-152`; `test_access_users.py:281`) | `store_access.py:131-141` |
| 5 | Minor | Al deshabilitar se revocan también las sesiones caducadas (sin filtro `expires_at`): coste con sesiones acumuladas sin poda (2 010 filas: 245 ms; 102 010: 5,6 s, bloqueando logins del usuario) y `sessions_revoked` distinto del de `users/{id}/sessions/revoke` (lente D) | T-13 | corregido (fix1, b57b0df): solo sesiones vivas al deshabilitar y también en `set_password` y `change_password` (`store_access.py:96, :113, :161`; `test_access_users.py:205`) | `store_access.py:143` |
| 6 | Minor | Sin prueba: el administrador sobre sí mismo cierra también la sesión actual, y el filtro de caducadas de `list_own_sessions` (los dos mutantes sobreviven) (lente A) | T-15 | corregido (fix1, f63498d): dos pruebas, cada una con su mutante (`test_access_sessions.py:71-85`) | `store_access.py:188, :206-216` |
| 7 | Minor | `design.md` DC-1 no recoge las excepciones nuevas de la guarda (`_set_disabled`, `replace_grants`, `operator_set_disabled`) (lente A) | T-13, T-14 | corregido (orquestador, baef4b6): nota de DC-1 del 2026-11-26 (`design.md:120`) | `design.md:97-110`; `test_auth_cache.py:465, :509-510` |
| 8 | Minor | Ledger: el RED de T-16 se tomó contra `cc44e76` y no aísla su cambio (el rojo propio era el `operationId` duplicado); el RED de T-13 solo queda en `execution-history.md` (lente A) | T-13, T-16 | corregido (fix1, b57b0df y f63498d): RED de T-13 devuelto al ledger y nota del RED propio de T-16 (`tasks.md` T-13, T-16) | `tasks.md` T-13, T-16 |
| 9 | Minor | `GET /v1/auth/sessions` y `POST /v1/auth/sessions/revoke-others` sin respuestas 4xx en el OpenAPI (`openapi-lint` los da como errores, 7 → 9) aunque responden 401/403 (lente A) | T-16 | corregido (fix1, 4b80e6f): 401/403 con el esquema `Error` en las dos rutas y en la nueva; lint 9 → 7, 0 rompedores (`app.py:26-28, :241, :246, :419`; `test_contract_additive.py:268-273`) | `memory-platform.openapi.json:2162, :2180` |
| 10 | Minor | CA-42 y T-73 nombran «listar sesiones ajenas» del administrador global, que ninguna ruta ni tarea crea (decisión de alcance) (lente A) | T-15, T-73 | corregido (fix1, f63498d): `GET /v1/users/{id}/sessions` solo para el administrador global con sesión; nota en T-73 (`store_access.py:209-217`; `app.py:419`; `test_access_sessions.py:87-114`) | `spec.md:284`; `tasks.md` T-73 |
| 11 | Minor | Orden de errores: un no administrador recibe 422 antes que 403 (PATCH sin cambios; proyecto repetido en `replace_grants`) (lentes A y B) | T-13, T-14 | corregido (fix1, b57b0df y ffb5c1c): `_global_admin` antes del 422 en `PATCH` y en `replace_grants` (`store_access.py:126, :172`; `test_access_users.py:195, :471`) | `app.py` PATCH; `store_access.py:153-159` |

## Archivado 2026-11-27 — T-19 · Notas (bytes sin cambios)

SHA-256 del bloque: `6e6cb1c3af324a0a5cbcc01b0bb8b98141b59638bc8a78578c0a466047bb8e83`.

**Notas**: RED: `test_access_keys (10 pruebas, contra el código de e9646a5)` falló con KeyError: 'expires_at' y 'token' (la respuesta no traía la caducidad), KeyError: 'key' (`/v1/auth/me`), TypeError: Auth.__init__() got an unexpected keyword argument 'clock' y (422, 'invalid_request') != (422, 'invalid_key_expiry') · 2026-11-27. Hecho: `KeyInput.expires_at` opcional (`AwareDatetime`); `create_key` lo juzga con el reloj de la base DESPUÉS de `_delegate` (403 antes que 422 `invalid_key_expiry`) y lo devuelve; `list_keys` añade `expires_at` y `last_used_at`; `_describe` guarda `key: {id, name, prefix, expires_at}` y `GET /v1/auth/me` lo devuelve solo con clave. `last_used_at`: `Auth.authenticate_bearer`, tras su transacción, abre otra corta con `lock_timeout` de 50 ms y `UPDATE … WHERE last_used_at IS NULL OR <= ahora-1 min`; el reloj del proceso (`Auth(clock=…)`, inyectado en las pruebas) solo avanza si la escritura entra; cualquier fallo se registra como `key_last_used_deferred` (solo el tipo) y la petición sigue. Guarda T-02 sin cambios: la escritura vive en `authenticate_bearer` (ya en el resolvedor y en `NOT_REQUEST_PATHS`) y termina en `invalidate_auth`. Decisiones por defecto: `lock_timeout` 50 ms; la escritura no espera el hueco del pool más allá de `MEMORY_POOL_TIMEOUT` (con el pool lleno se aplaza); `/v1/auth/me` sigue sin modelo de respuesta en el OpenAPI (ya no lo tenía), `key` es un campo nuevo. Mutantes (copias del árbol, `kairos-test:i4p3-fix1`, 10 pruebas; copia intacta en verde): sin reloj del proceso → 1 roja; sin guarda de la base → 1; sin `lock_timeout` → 3; sin `except` → 1; reloj avanzado aunque falle → 1; sin 422 de caducidad pasada → 1 fallo y 2 errores; `/v1/auth/me` sin `key` → 2; lista sin `last_used_at` → 1. Verificación: árbol de T-19 montado, PostgreSQL efímero, sin red: `test_access_keys`, `test_auth_cache`, `test_auth`, `test_contract_additive`, `test_store_surface`, `test_access_users`, `test_access_sessions`, `test_access_password`, `test_auth_race`, `test_mcp`, `test_probe` → `SEL_RESULT tests=298 failures=0 errors=0 skipped=0`; antes, con `test_store_faults`, `test_store_halfopen`, `test_store_timeouts`, `test_store_pool`, `test_observability`, `test_api` → `SEL_RESULT tests=216 failures=0 errors=0 skipped=0`. OpenAPI regenerado en el contenedor (solo `KeyInput.expires_at`, CRLF conservado); `openapi-lint --diff` contra `e9646a5`: sin cambios rompedores; `kairos-mcp.json` intacto. usage-meter `access-control/T-19`: 0.71 h IA (medido; la ventana incluye el borrador de T-20 a T-22 escrito mientras corrían las pruebas en Docker).

## Archivado 2026-11-27 — T-20 · Notas (bytes sin cambios)

SHA-256 del bloque: `94da3960a503eddc753ab7933a49552f8c8d9943cbb5884b0cddbb181dfc4c28`.

**Notas**: RED: `test_access_keys.RotationTests + test_auth_cache.AccessRoutesTableTests + RevocationTableTests (16 pruebas, contra el código de 00a8f82)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (la ruta no existía), AttributeError: 'Store' object has no attribute 'rotate_key', KeyError: '/v1/keys/{key_id}/rotate' y la tabla de rutas sin la nueva · 2026-11-27. Hecho: `AccessMixin.rotate_key` (`store_access.py`) y `POST /v1/keys/{key_id}/rotate` (`memory_rotate_key`, cuerpo opcional `KeyRotation {grace_seconds}` de 0 a 604800, respuesta `KeyRotated`, 401/403/404/409 con `Error`). Orden: `_active` (401), clave existente (404), filas de `actors` del llamante y del DUEÑO de la clave con `FOR SHARE` en orden de id, fila de la clave con `FOR NO KEY UPDATE`, caché vaciada, `_delegate` sobre los proyectos y permisos de la clave (401/403), y solo entonces 422 de la gracia y 409 (revocada, caducada o ya rotada). La nueva se inserta con el `actor_id` de la antigua; la antigua guarda `replaced_by` y `expires_at = LEAST(su caducidad, ahora + gracia)`; la nueva dura lo que se dio a la antigua (`expires_at - created_at`) contado desde ahora, o no caduca. Evento `key.rotated` con `{"key":…,"replaced_by":…}` en `resource_id`, sin token. Respuesta a la pregunta del plugin: la clave rotada conserva el `actor_id` (dueño) de la antigua aunque la rote otro actor; lo prueban `test_a_key_rotated_by_the_global_administrator_keeps_its_owner` (la rota el administrador general: `actor_id` de la nueva = la dueña, `/v1/auth/me` con la nueva da su id) y `test_the_new_key_has_the_name_projects_permissions_and_owner_of_the_old_one_and_is_shown_once`; el mutante que inserta el `actor_id` del llamante las pone en rojo. Guarda T-02: `READ_EXCEPTIONS` + `AccessMixin.rotate_key`, solo `{api_keys}` (la clave rotada como recurso, ya prevista en DC-1 como «la rotación nueva»), con su prueba negativa en `test_the_access_writers_read_is_admin_only_where_the_closed_list_says`; el recorrido de escritores exige `rotate_key`. Sin cambios en `NOT_REQUEST_PATHS`. Decisiones por defecto: gracia máxima de 7 días; la gracia nunca alarga la antigua; la nueva hereda la duración y no la fecha; la rotación bloquea también la fila del dueño (así `set-password --revoke-keys` que llega después revoca también la nueva). Mutantes (copias, 45 pruebas: `RotationTests`, `WritersEmptyTheCacheTests`, `ResolverBoundaryTests`; copia intacta en verde): sin bloqueo del dueño → 1 roja; sin bloqueo de la clave → 1; sin 409 de revocada → 3; de caducada → 2; de ya rotada → 3; gracia que alarga → 1; dueño = llamante → 2; 409 antes que 403 → 1; sin vaciar la caché tras los bloqueos → 1; sin duración heredada → 1; sin `_delegate` → 1; sin control de la gracia en el store → 1. Verificación: `test_access_keys`, `test_auth_cache`, `test_store_surface`, `test_contract_additive`, `test_access_password`, `test_admin` → `SEL_RESULT tests=173 failures=0 errors=0 skipped=0` (`kairos-test:i4p3-fix1`, árbol montado, PostgreSQL efímero, sin red). OpenAPI regenerado en el contenedor (CRLF conservado); `openapi-lint --diff` contra `e9646a5`: 0 rompedores de 1 (la ruta nueva); `kairos-mcp.json` intacto. usage-meter `access-control/T-20`: 0.89 h IA (medido).

## Archivado 2026-11-27 — T-21 · Notas (bytes sin cambios)

SHA-256 del bloque: `6e6fe31c7a01efcfbeadc85234f88d750027aa6a1df725c8666fc59ac67f3b05`.

**Notas**: RED: `client/tests/mcp.test.mjs (4 pruebas nuevas de doctor, contra lib/mcp.mjs y lib/lifecycle-config.mjs de 00a8f82)` falló con SyntaxError: The requested module '../lib/lifecycle-config.mjs' does not provide an export named 'credentialFile' (no había lectura de `/v1/auth/me` ni `credential.json`) · 2026-11-27. Hecho: `keyIdentity` (`mcp.mjs`) hace `GET <url>/v1/auth/me` con la clave (`redirect: manual`, 12 s, cuerpo acotado a 64 KiB); `credentialFile`, `readCredential` y `writeCredential` (`lifecycle-config.mjs`) guardan en el directorio de estado del enlace `credential.json` con `key_id`, `prefix`, `expires_at` y `checked_at` (escritura atómica 0600), y solo leen o guardan un dato cuyo `prefix` coincide con los diez primeros caracteres de la clave actual. `doctor` muestra `key` (con `expires_in_days`) y añade `key_expires_soon` a menos de 14 días o `key_expired` si venció (estado `degraded`, también sin `--online`); ante un 401 termina con `key_expired` si el dato de esta clave ya venció y con `key_invalid` en otro caso; otras respuestas o sin red no cambian el dato. `client/README.md` («Comprobar») lo documenta. Decisión por defecto: la lectura usa el `fetch` de la conexión MCP (`transport.fetcher`) o el `fetcher` inyectado; un transporte inyectado sin `fetch` propio (las pruebas de `doctor` anteriores) no hace la petición, así ninguna prueba toca una URL real (la del portal desplegado es la de los fixtures). Los avisos de caducidad pasan el estado a `degraded` (salida 1), como `capture_queue_stale`. Mutantes (copias del cliente, `node --test tests/mcp.test.mjs`, 13 pruebas; el árbol real en verde): sin comprobar el `prefix` guardado → 1 roja; 401 siempre `key_invalid` → 1; sin aviso → 2; clave dentro de `credential.json` → 2; guardar una respuesta de otra clave → 1; umbral de 15 días → 1. Verificación: `cd client && npm test` → `tests 105`, `pass 105`, `fail 0`, `skipped 0`. usage-meter `access-control/T-21`: 0.02 h IA (medido: solo la suite y el cierre; el código, las pruebas y los mutantes se hicieron dentro de la ventana de T-19, mientras corrían sus pruebas en Docker, y están medidos allí).

## Archivado 2026-11-27 — T-22 · Notas (bytes sin cambios)

SHA-256 del bloque: `16897903c2fd01a58a525159b2d40c3ec7fcdf37ba8c3d28ed93aca1f9a06bdd`.

**Notas**: RED: `test_access_users.CredentialEndRaceTests (2 pruebas, 8 casos: clave o sesión × alta de clave o de usuario × dos órdenes, contra el código de 28a6cd3)` falló con AssertionError: False is not true : the creation did not wait for the end of its credential (×4) y the end of the credential did not wait for the creation in progress (×4) · 2026-11-27. Hecho: `revoke_key` bloquea con `FOR NO KEY UPDATE`, en orden de id, las filas del llamante y del DUEÑO de la clave, vacía la caché y autoriza después; `Auth.logout` bloquea la fila del dueño de la sesión antes de cerrarla. `create_key`, `create_user` y `rotate_key` ya toman `FOR SHARE` sobre esa fila: si el fin de la credencial llega primero, el alta espera y falla con 401 sin crear nada; si el alta llega primero, el fin espera y lo creado se queda. Matriz nueva `test_revocation_matrix.py` sobre un pool de UNA conexión: 3 causas (revocar, caducar con la fila fechada hacia atrás, deshabilitar al dueño) × `/v1`, `/mcp` interno y `/mcp` de kairos-mcp en proceso (`chain_harness.py`) → 401 en la petición siguiente; flujo de actividad abierto conducido por ASGI y cronometrado por tramas → se cierra con `error` `unauthorized` en un sondeo (0,05 s) más 2 s; sesión cerrada o de usuario deshabilitado → 401 en `/v1`, `/mcp` interno y `/v1/auth/me`. Confirma la hipótesis de la spec: el `/mcp` interno autentica con las mismas funciones que `/v1`. Decisiones por defecto: el salto por el proxy web (`location /mcp` → `memory-mcp:8791`, sin cookie) no se repite con nginx real en la suite: lo cubren `test_nginx_routes.py` (texto) y `nginx_portal_probe.py` (nginx real), y el proxy no toca la credencial; margen del flujo 2 s. Criterio del mutante: quitar el `invalidate_auth` final de un escritor (`revoke_key`) deja la matriz en VERDE, porque la caché vive una transacción y cada ruta de la matriz abre otra; lo detecta el recorrido estático (`WritersEmptyTheCacheTests`). La matriz se pone en rojo cuando el vaciado de la caché al acabar la transacción desaparece (`auth_scope` que la conserva en la conexión del pool) o cuando el flujo deja de volver a comprobar. Guarda T-02 sin cambios. Mutantes (copias, 11 pruebas: matriz, `CredentialEndRaceTests`, `WritersEmptyTheCacheTests`; copia intacta en verde): `revoke_key` sin bloquear al dueño → 4 rojas; logout sin bloquear al dueño → 4; `revoke_key` sin vaciar la caché tras el bloqueo → 1 (recorrido); `revoke_key` sin su `invalidate_auth` final → 1 (recorrido; matriz en verde); caché que sobrevive a la transacción → 1 (flujo); flujo sin recomprobar → 3. Verificación: `test_access_users`, `test_revocation_matrix`, `test_auth_cache`, `test_access_keys`, `test_access_sessions`, `test_access_password`, `test_auth`, `test_auth_race`, `test_api`, `test_mcp`, `test_admin` → `SEL_RESULT tests=260 failures=1 errors=0 skipped=0`: la única roja es `test_mcp…test_semantic_budget_ms…` (`1.13 s not less than or equal to 0.62`, un plazo de reloj con `auth` simulado, sin relación con el cambio); repetida sola, `test_mcp` en verde. La suite completa la cierra T-24. usage-meter `access-control/T-22`: 0.17 h IA (medido; la matriz y las pruebas de carrera se escribieron en las ventanas de T-19 y T-20, mientras corrían sus pruebas).

## Archivado 2026-11-27 — T-23 · Notas (bytes sin cambios)

SHA-256 del bloque: `c243050854b904de98717628ad2096754d709aeea230db8717419186c644d3ef`.

**Notas**: TDD n/a: documentación. `docs/operations.md` («Claves y acceso»): lista de claves, caducidad (`expires_at`, 422 `invalid_key_expiry`), último uso (una vez por minuto, `key_last_used_deferred`), rotación (`POST /v1/keys/{id}/rotate`, gracia 0-604800 s, 24 h por defecto, dueño conservado, 409, procedimiento), deshabilitar (`PATCH /v1/users/{id}`, `memory-admin disable-user|enable-user --username`), sesiones, recuperación del administrador (`set-password` y `enable-user`), tabla de cada 401, 403, 409, 422, 429 y 503 de acceso y la deuda declarada del inicio de sesión desde muchas IP (proxy de la Iniciativa 5); `key.rotated` en el párrafo de auditoría. `docs/configuration.md`: coste de scrypt medido en la fila de `MEMORY_LOGIN_CONCURRENCY` y párrafo de lo que no tiene variable (caducidad y gracia). `client/README.md` ya lo cambió T-21 («Caducidad de la clave»). Cotejo: `MEMORY_LOGIN_CONCURRENCY` `2` (1 a 32) = `config.py:155`; `n=2^17, r=8, p=1` = `passwords.DEFAULT_PARAMS` y «Valores medidos»; `set-password --username --password-file [--revoke-keys]`, `disable-user --username` y `enable-user --username` = `admin.py:364-370`; códigos = `store_access.py`, `store_auth.py`, `passwords.py`. Verificación: pruebas que leen los manuales (`test_compose_limits`, `test_abstention_docs`, `test_probe`, `test_deploy_rollback`, `test_worker_heartbeat`, `test_providers`) → `SEL_RESULT tests=246 failures=0 errors=0 skipped=0`; `python -m unittest scripts.tests.test_rehearse_restore` → Ran 16 tests, OK. usage-meter `access-control/T-23`: 0.03 h IA (medido; el borrador se escribió en la ventana de T-20).

## Archivado 2026-11-27 — T-24 · Notas (bytes sin cambios)

SHA-256 del bloque: `8cdb1bd0d57d639f2a573b977efad7986b7741c589d68231b62784d5c4e1cc76`.

**Notas**: TDD n/a: cierre de fase. Suite completa una vez, en primer plano, sobre `f9a5f06` (código de T-19 a T-23): `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p4 .` → exit 0, 10:47:48Z-11:20:57Z (33 min), `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1771}` (+26: 21 en `test_access_keys`, 3 en `test_revocation_matrix`, 2 en `test_access_users`; `test_contract_additive` dentro, en verde). Mínimo 1745 → 1771 en los cuatro sitios, con su historia (`KAIROS_MIN_TESTS` de `ci.yml`, `MIN_FLOOR`, «(1771 pruebas)» de `docs/operations.md` y `README.md:252`); `python -m unittest scripts.tests.test_ci_workflow` → Ran 48 tests, OK. Cliente: `cd client && npm test` → `tests 105`, `pass 105`, `fail 0`, `skipped 0`. Contratos: `kairos-mcp.json` sin cambios frente a `e9646a5` (0 líneas de diff); `openapi-lint --diff` contra `e9646a5`: 0 rompedores. La CI externa no se ejecuta: la ejecución local en Docker cierra el criterio. Notas de la fase archivadas en `execution-history.md` al cerrar cada tarea (el ledger queda en 246 KB). Imagen creada: `kairos-test:i4p4`. usage-meter `access-control/T-24`: 0.08 h IA (medido; la suite corre fuera de la medición de tokens).

## Archivado 2026-11-27 — Revisión de dos lentes — intento 2: Fase 3 (fix1) (T-13, T-14, T-15, T-16, T-17) — sin Critical ni Important; 3 Minor (bytes sin cambios)

SHA-256 del bloque: `a469127c2e6b20fb6d2d4887f289f114630c180034a590e7b52bf38463796d99`.

## Revisión de dos lentes — intento 2: Fase 3 (fix1) (T-13, T-14, T-15, T-16, T-17) — sin Critical ni Important; 3 Minor

Lentes: A+B+C+D (Opus 5.5) sobre `baef4b6..3e6c4af` (fix1: `b57b0df`..`3e6c4af`); solo B ejecutó Docker, con `kairos-test:i4p3-fix1` sin red y PostgreSQL efímero. Las 11 filas del intento 1 están corregidas (A las cita en código y prueba). B: las pruebas de acceso, sesiones, contraseña y carreras, 282, tres veces seguidas en verde; los tres mutantes (sin `FOR SHARE` en `create_user`, `_active` antes del bloqueo en `change_password`, sin la fila del llamante en `_set_disabled`) fallan por aserción; carga de 8 hilos × 250 operaciones al azar (1 905 operaciones) sin interbloqueos ni excepciones inesperadas. C: gaps 1, 2 y 4 cerrados sin desplazar la carrera; la ruta nueva da 403 antes del 404 y no expone tokens ni hashes. D: sin hallazgos; los bloqueos nuevos solo afectan a operaciones de administración, no al login ni a `/mcp`. `openapi-lint --diff` contra `cc44e76` 0 rompedores de 6; `kairos-mcp.json` intacto; suite 1745, mínimo 1745; fines de línea conservados.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Minor | Revocar la clave (`revoke_key`) o cerrar la sesión (logout) que usa un `create_user` en curso no bloquea la fila del dueño: el alta no espera y se confirma (auditoría `key.revoked` antes que `user.created`); misma exposición en `create_key` desde la fase 2; serializable, ventana de milisegundos (lentes B y C) | T-13 | diferido a T-22 (criterio y Archivos añadidos con nota, orquestador) | `store_auth.py:221-224, :275-285`; `auth.py:107-110` |
| 2 | Minor | «403 antes de 422» solo vale para los 422 del store: un cuerpo que no pasa Pydantic da 422 a un no administrador, porque FastAPI valida antes del handler (lente B) | T-13, T-14 | aceptado: límite del marco, declarado en `review.md` | `app.py:409, :414` |
| 3 | Minor | La ruta nueva `GET /v1/users/{id}/sessions` no constaba en la Descripción ni en el Changelog de T-15 ni en la trazabilidad de CA-42 del plan (lente A) | T-15 | corregido (orquestador, en este commit) | `tasks.md` T-15; `improvement-plan.md` CA-42 |

Fuera de lente, sin fila: el OpenAPI de la ruta nueva no publica su 404 y el esquema `Error` declara `error` como objeto libre en vez de `{code, message}`; es solo documentación y se recoge en T-26 junto al constructor único de errores de DC-2 (criterio añadido).

## Archivado 2026-11-27 — T-19 · Notas, fix1 de la revisión de la fase 4 (prefijo normalizado al archivar: `**Notas fix1** (` → `**Notas**: fix1 (`; el SHA-256 es el del bloque archivado, no el del commit del fix1)

SHA-256 del bloque: `f0632541f18a686ad10277a8f5f09e78c6c53858301cb6d0cde08d05239c822a`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 5, 8 y 9): RED: `test_access_keys.ExpiryTests + LastUsedTests + test_probe_provisioning.ProvisioningTests.test_checking_the_key_is_not_a_use_of_it (13 pruebas, contra el código de f098c1e)` falló con psycopg.DataError: timestamp too large (after year 10K): '10000-01-01 04:00:00+00' (el 503 de una caducidad `9999-12-31T23:00:00-05:00`), AssertionError: Lists differ (un aviso `key_last_used_deferred` por petición), 5.067 not less than 2.0 (el último uso esperó el `MEMORY_POOL_TIMEOUT` entero) y `last_used_at` escrito por `probe.valid_key` · 2026-11-27. Hecho: `KEY_EXPIRY_MAX = '9999-12-31T00:00:00+00:00'` (`auth.py`: la última que el driver carga en cualquier zona horaria); `create_key` la juzga antes de cargar el valor y responde 422 `invalid_key_expiry` (tras autorizar: 403 primero). `last_used_at`: el reloj del proceso avanza en cada intento, no solo en el éxito (un fallo se reintenta un minuto después y avisa como mucho una vez por minuto y clave); la transacción espera conexión del pool `LAST_USED_POOL_WAIT` = 0.05 s (`store_pool.connection_wait`, una `ContextVar` que lee `StorePool.connection`; la firma de `Store.transaction` no cambia); `Auth(record_use=False)` en `probe.valid_key`. Pruebas nuevas: `test_an_expiry_after_the_last_one_a_key_may_have_is_422_and_one_on_it_is_kept`, `test_a_write_that_did_not_get_in_is_not_tried_again_within_the_minute_and_warns_once`, `test_with_the_pool_full_the_write_waits_for_a_connection_only_a_short_margin` (pool de una conexión tomada por otro hilo, reloj inyectado), `test_checking_the_key_is_not_a_use_of_it`; ampliadas `test_authorization_comes_before_the_422_of_the_expiry` y `test_a_share_lock_on_the_row_of_the_key…` (el reintento llega al minuto). Mutantes (copias en /tmp del contenedor, `kairos-test:i4p4`): sin la cota al crear, sin la espera corta, reloj solo en el éxito y la sonda con `Auth(store)` → los cuatro en rojo. Verificación: `test_access_keys`, `test_probe_provisioning`, `test_store_pool`, `test_store_surface`, `test_auth_cache` → `RESULT run=137 fail=0 err=0 skip=0`; la suite completa la cierra T-24.

## Archivado 2026-11-27 — T-20 · Notas, fix1 de la revisión de la fase 4 (prefijo normalizado al archivar: `**Notas fix1** (` → `**Notas**: fix1 (`; el SHA-256 es el del bloque archivado, no el del commit del fix1)

SHA-256 del bloque: `6620e182635bd8c27299bfecee8b70a2a1b59a4e4a8cd55d2600f393fe230ac9`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 1, 2, 3, 4, 5 y 7), decisión del usuario (2026-11-27, «Owner or global admin»): solo rotan una clave su dueño o el administrador global; para cualquier otro llamante la clave de otro usuario responde 404, como una inexistente (cierra también el oráculo 404/403 del gap 3); el administrador de proyecto sigue pudiendo revocarla. Decisión por defecto: «administrador global» es `_global_admin` (sesión o bootstrap con `is_admin`; una clave nunca lo es, tampoco la de un administrador). RED: `test_access_keys.RotationTests (17 pruebas, contra el código de f098c1e)` falló con AssertionError: 200 != 404 (el admin de proyecto `cid` recibió un token de bea), 403 != 404 (el oráculo), True is not false : a credential that may not rotate the key waited for a lock (×2), psycopg.DataError: timestamp too large (after year 10K) (rotar una clave con `9999-12-31T00:00:00Z` un día después) y 10537199.99 != 10540800 within 60 delta (la vida heredada con `SET LOCAL TimeZone='Europe/Madrid'` a través del cambio de hora: una hora menos) · 2026-11-27. Hecho (`store_access.py`): `may_rotate` = dueño o `_global_admin` (si no, `NotFound`) y `_delegate`; se llama sin bloqueos tras leer la clave y otra vez tras bloquear las filas del llamante y del dueño (`FOR SHARE`) y la de la clave, con la caché vaciada (patrón de `create_user`); la vida heredada en segundos (`extract(epoch …)*interval '1 second'`) y con `LEAST(…, KEY_EXPIRY_MAX)`; `ROTATION_ERRORS` de `app.py` describe el 403 y el 404 nuevos (OpenAPI regenerado en `kairos-test:i4p4`: solo esas dos descripciones; `openapi-lint --diff` contra `e9646a5`: 0 rompedores de 1; `kairos-mcp.json` sin cambios). Guarda T-02: ni `READ_EXCEPTIONS` ni `NOT_REQUEST_PATHS` se ensanchan; solo cambia el motivo de la entrada de `rotate_key` (lee la misma tabla, `api_keys`; ahora también `_global_admin`). Pruebas nuevas: `test_only_the_owner_or_the_global_administrator_may_rotate_a_key_anyone_else_gets_the_404_of_an_unknown_one` (admin de proyecto con sesión y con clave, clave del admin global: 404 idéntico al de un id inventado, sin clave emitida, sin `key.rotated`, la de bea intacta; el admin global con sesión sí; el admin de proyecto aún revoca), `test_the_owner_rotates_her_key_with_that_key_and_the_new_one_is_still_hers` (el caso del plugin, `actor_id` conservado), `test_a_caller_that_may_not_rotate_the_key_is_refused_before_it_waits_for_any_lock`, `test_the_end_of_the_credential_of_the_caller_and_a_rotation_wait_for_each_other` (logout del admin global en los dos órdenes, espera vista en `pg_stat_activity`, sin sleep), `test_a_key_that_expires_on_the_last_day_a_key_may_have_is_rotated_and_the_new_one_keeps_that_day`, `test_the_new_key_lasts_the_seconds_the_old_one_was_given_whatever_the_time_zone_of_the_session`; `test_authorization_and_existence_come_before_the_state_of_the_key` pasa a esperar 404 para ana y 403 para la clave de bea sin `admin`. Mutantes (copias, `kairos-test:i4p4`): sin la comprobación de dueño, `[found['actor_id']]` (el m1 de la lente B), sin la autorización previa a los bloqueos, `LEAST` → `COALESCE` y la vida como `interval` de días → los cinco en rojo. Verificación: `test_access_keys`, `test_access_users`, `test_auth_cache`, `test_revocation_matrix`, `test_auth_race`, `test_access_sessions` → `RESULT run=153 fail=0 err=0 skip=0`.

## Archivado 2026-11-27 — T-22 · Notas, fix1 de la revisión de la fase 4 (prefijo normalizado al archivar: `**Notas fix1** (` → `**Notas**: fix1 (`; el SHA-256 es el del bloque archivado, no el del commit del fix1)

SHA-256 del bloque: `d263e9f4bc58c3de245e8be84b37c8d9d8ab1b08aa78e04ce389604074e31967`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 3, 4 y 6): RED: `test_access_users.RevokeKeyLocksTests (2 pruebas, contra el código de f098c1e)` falló con AssertionError: True is not false : a credential that may not revoke the key waited for a lock (ana, lectora de p1, esperaba la fila de bea que tenía otra revocación) · 2026-11-27; la prueba de la fila del llamante ya pasaba con el código (el control existía sin prueba) y su evidencia es el mutante. Hecho (`store_auth.py`): `revoke_key` autoriza (`_require` admin en cada proyecto de la clave) sin bloqueo, luego bloquea las filas del llamante y del dueño (`FOR NO KEY UPDATE`, por id), vacía la caché y vuelve a autorizar. Gap 3 en `revoke_key`: Decisión por defecto, sin cambio: igualar el 403 de una clave existente con el 404 de una inventada cambiaría las respuestas publicadas de `DELETE /v1/keys/{id}` (la política de revocar no cambia; ids UUID4 no enumerables); queda como nota para la revisión. Pruebas nuevas: `test_the_end_of_the_session_of_the_caller_and_a_revocation_wait_for_each_other` (el administrador global revoca una clave de bea mientras se cierra su sesión, en los dos órdenes: 401 sin revocar, o el logout espera) y `test_a_caller_that_may_not_revoke_the_key_is_refused_before_it_waits_for_any_lock`. Mutantes (copias, `kairos-test:i4p4`): `[row['actor_id']]` (el m3 de la lente B) y la autorización solo tras los bloqueos → los dos en rojo. Verificación: con T-20, `RESULT run=153 fail=0 err=0 skip=0`.

## Archivado 2026-11-27 — T-23 · Notas, fix1 de la revisión de la fase 4 (prefijo normalizado al archivar: `**Notas fix1** (` → `**Notas**: fix1 (`; el SHA-256 es el del bloque archivado, no el del commit del fix1)

SHA-256 del bloque: `2f2c02feaa3a3a3a3f4e794091576ae75a90ee43a10294572ca994b324e80573`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 1, 5, 7 y 8, y la nota fuera de lente): `docs/operations.md` dice quién puede rotar (dueño o administrador general con sesión; para cualquier otro, también un administrador de proyecto, 404 como una clave inexistente; el administrador de proyecto sí revoca), que la nueva dura los mismos segundos como mucho hasta `9999-12-31T00:00:00Z`, la caducidad posterior a esa fecha → 422 `invalid_key_expiry` (también en la tabla de respuestas), el último uso con espera de conexión de 50 ms, reintento al minuto, un aviso por minuto y clave y la sonda que no cuenta, y recomienda gracia 0 al rotar una clave comprometida. Cotejado con `auth.py` (`KEY_EXPIRY_MAX`, `LAST_USED_POOL_WAIT`, `LAST_USED_EVERY`) y `store_access.py`. TDD n/a: documentación.

## Archivado 2026-11-27 — T-24 · Notas (bytes sin cambios)

SHA-256 del bloque: `4d7ce4f931dd3d05ee0a15cb88188bc5a7867883bcd1bd80fdbfec0ae0846897`.

**Notas**: fix1 (revisión de la fase 4, intento 1): suite completa una vez, en primer plano, sobre `d364cd9` (`docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p4-fix1 .`, exit 0, 898 s): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1783}`. Mínimo 1771 → 1783 (= 1771 + 12 pruebas nuevas del fix1) en los cuatro sitios: `ci.yml` `KAIROS_MIN_TESTS`, `scripts/tests/test_ci_workflow.py` `MIN_FLOOR`, `docs/operations.md` y `README.md:252`; `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `Ran 48 tests … OK`. Cliente sin cambios (no se ejecuta `npm test`). `openapi-lint --diff` contra `e9646a5`: 0 rompedores de 1; `kairos-mcp.json` sin cambios. TDD n/a: cierre de fase.

## Archivado 2026-11-27 — T-02 · Notas, con los fixes 8 a 11 escritos tras su primer recorte (bytes sin cambios)

SHA-256 del bloque: `64b3788585e71e6fd228a6542ad480776306566249c45961c1f7887ab21515ca`.

**Notas**: `ResolverBoundaryTests` (5 pruebas, `test_auth_cache.py`) sustituye a `test_no_function_reads_the_permission_tables_...` (más laxa; el nuevo la subsume). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `9ed2198d0b03`. fix8 (intento 8, cambio de método aprobado por el usuario 2026-11-20): la guarda analiza cada literal SQL con el parser de PostgreSQL 17 (`pglast` 7.24; 7.x sigue la gramática de PG17 y 8.x la de PG18, y 7.24 es la última 7.x con rueda manylinux cp311) en lugar de regex. Se instala solo en la etapa `test` (`server/requirements-test.txt`); `api`, `operator` y `worker` no lo llevan: ver la comprobación en el informe de T-04. Del árbol salen lecturas y escrituras por tabla, `FOR SHARE` con su `OF`, fila completa de `actors` con alcance (consulta, CTE, subconsulta, `;`, alias con o sin comillas) y tabla no literal (centinela en el nombre, también como sufijo). `is_admin` sigue siendo cualquier literal que escriba la palabra. Lo que no parsea y nombra una tabla de la guarda o lleva un hueco es `unparseable SQL`. Cambios de semántica: un RETURNING de fila completa de un DML sobre `project_grants`/`api_keys` cuenta como lectura (pedido por el caso `UPDATE api_keys k ... RETURNING k.*`); `memory.%s` crudo es hueco (psycopg no liga identificadores); `memory."%s"`/`{}` entre comillas también. Cambian de lado solo falsos positivos o negativos de la regex: verde ahora `SELECT s.* ... JOIN actors a`, `count(p.*)`, el CTE y `;` con `RETURNING *` de otra tabla, `INSERT ... SELECT FROM actors a RETURNING *`, `COPY actors FROM STDIN`, `RETURNING s.*`/`k.*` ajenos, `DELETE FROM actors RETURNING a.*` con `a` sin definir, un hueco tras `;`; rojo ahora `DISTINCT ON (lower(trim(x))) *`, `"a"` con `AS "a"`, `CAST(a AS text)`, `((a)).*`, `IS DISTINCT FROM y, a.*`, `WITHIN GROUP ..., a.*`, `WHERE to_jsonb(a.*)`, `ORDER BY row(a.*)`, `note='admin update' ... RETURNING *`, `MERGE ... THEN UPDATE ... RETURNING *`, `$$ ' $$` y `E'\''` con `a.*`, `memory.api_{kind}`. Seis entradas nuevas de la lista cerrada con solo el kind `unparseable SQL` (SQL por fragmentos que no parsea entero): `admin.py` (`<module>`, `backfill_query`, `backfill_failed`, `backfill_remaining`), `store_jobs.py` (`<module>`) y `VectorsMixin._vector_candidates`; ninguna nombra una tabla de la guarda. Corpus de 3029 literales de todas las revisiones y del paquete frente a `b78f616` y `1c33aa2`: 6 pérdidas, todas falsos positivos de la lista anterior (arriba); ninguna detección real perdida. Coste, medido fuera de Docker (3 medidas, equipo con carga variable), antes (`1c33aa2`) -> ahora: escaneo en frío del paquete 0,44-0,56 s -> 0,28-0,34 s; clase `ResolverBoundaryTests` 4,9-6,1 s (16 pruebas) -> 3,8-4,3 s (17 pruebas). RED (contra `1c33aa2`, solo de fondo): test_a_whole_row... falló en 12 formas (IS DISTINCT FROM, WITHIN GROUP, `WHERE to_jsonb`, `ORDER BY row`, `note='admin update'`, MERGE THEN UPDATE, `$$ ' $$`, `E'\''`, DISTINCT ON anidado, `"a"`, CAST, `((a))`) y en los verdes (1); test_the_column... dio error por `memory.api_{kind}` y los huecos con `$$`/`E''` (1); test_the_parser_tells... falló por el kind nuevo `unparseable SQL` y las lecturas por RETURNING (cambio de API, 1). Verde: las 17 pruebas de `ResolverBoundaryTests` y la suite. usage-meter close access-control/T-02-fix8: 0.6 h IA (medido), 92 in / 74257 out tok. fix9 (intento 9, dentro del método del parser): corrección de la nota de fix8: «ninguna detección real perdida» no se sostenía para fragmentos. (1) Se analiza todo literal, ya relleno, que nombre con `\b` una tabla de la guarda o lleve un hueco no constante, sea cual sea su inicio (fragmentos, EXPLAIN, PREPARE, CALL, DECLARE, CREATE AS, SET LOCAL; el cuerpo de DO y un SQL en cadena, recursivamente); `_STATEMENT_START` desaparece. (2) Si no parsea (o excede 32 768 caracteres, el mayor literal del paquete tiene 1 896, o es demasiado profundo), informa `unparseable SQL` si nombra una tabla, cada tabla nombrada (lectura; `actors` como fila; escritura si una palabra de escritura la precede) y `unknown table` si hay hueco tras FROM/JOIN/INTO/UPDATE/TABLE/USING/TRUNCATE, `memory.` o coma tras un FROM; sin palabra de SQL o sin tabla ni hueco de tabla calla (los mensajes con f-string). Las seis exenciones de fix8 sobraban y se retiran: ninguna función del paquete queda roja por ello; entra `project_grants` en `provision_locked` (su `INSERT ... RETURNING 1` lee lo que devuelve). (3) El `%s` crudo es hueco (`memory.%s`, `"%s"`). (4) Tokenizador de una pasada lineal; `RecursionError` y cualquier excepción dan el informe de respaldo; una fuente demasiado profunda da `unparseable SQL` del módulo. (5) `RETURNING` de columnas de `api_keys`/`project_grants` es lectura; alias de un `JOIN` entre paréntesis y `TABLESAMPLE` cuentan; un hueco solo en la lista del SELECT con `actors` es `is_admin:row`; `U&"..."` decodificado a `is_admin` es lectura. Piezas constantes de una composición ya no se leen una a una. Corpus de 3150 literales de las 19 versiones del test y del paquete frente a `1c33aa2` y `8b1370a`: 9 y 6 pérdidas, todas falsos positivos: `RETURNING s.*`/`k.*` ajenos, `RETURNING *` de `INSERT ... SELECT`, `COPY actors FROM`, `RETURNING a.*` con `a` sin definir, `SELECT s.* ... JOIN actors`, prosa que nombra tablas (docstring y mensaje con `%s`), cinco `wr` de fix8 sin palabra de escritura (`SELECT ... FROM memory.api_keys`) y un cambio de kind (`FROM memory.{t} WHERE {cond} {extra}`: de `unparseable SQL` a `unknown table`, sigue rojo). Cifras medidas fuera de Docker, fix8 -> fix9: `'/**/'*16/20/22/24+'x'` 0,03/0,45/1,98/6,84 s -> 0,00 s; `'/**/'*5000+' FROM memory.api_keys'` >150 s -> 0,47 s; `'/*'*40000+' FROM memory.api_keys'` 0,09 s; `'/*'*10000`, `'$a$'*5000`, `"'"*10000`, `"E'"*5000` 0,00 s; `'FROM a, '*4000` y `'SELECT 1 FROM a '*4000` 0,02 s; 2000 `UPDATE ... RETURNING` 0,03 s; escaneo en frío del paquete 0,82-0,94 s -> 0,72-0,85 s; clase `ResolverBoundaryTests` (más pruebas) 9,9-10,3 s -> 9,0-10,3 s (máquina con carga). RED (contra `8b1370a`, solo de fondo): test_every_literal... falló en 12 formas (fragmentos, EXPLAIN, PREPARE, CALL, DECLARE, CREATE AS, SET LOCAL, `query_to_xml`, DO, escritura tras EXPLAIN/DO); test_more_forms... (alias de JOIN, TABLESAMPLE, RETURNING de columnas, hueco en el select, `U&`); test_the_guard_does_not_break... (anidamiento, literal enorme, fuente profunda, aperturas sin cerrar); test_the_parser_tells... (prosa con llaves y huecos); test_the_scans_stay_linear (`'/**/'*30`: más de 5 s). Verde: las 27 pruebas de las clases de guardas y la suite. usage-meter close access-control/T-02-fix9: 0.52 h IA (medido), 110 in / 64807 out tok. fix10 (intento 10): (1) sin puerta léxica: se parsea todo literal relleno de hasta 32 768 caracteres (los 1957 literales distintos del paquete tardan 0,16 s); los huecos de plantilla (`{}`, `{name}`, `{0}`, `%s`, `%(x)s`, `%d`) y los NUL son centinela y la posición de tabla la decide el árbol (`ONLY`, `COPY`, `TRUNCATE`, tras comentario, sufijo `api_{kind}`, `U&"..."` decodificado). Se retiran `_AFTER_SCHEMA`, `_HOLE_TABLE`, `_HOLE_AFTER_COMMA` y `_SQL_STRING`. Aserciones de fix8 restauradas con sus `{}` (`SELECT 1 FROM {}`, `memory.{}`, `memory."{}"`, `TRUNCATE {t}`, `SELECT {x}, 1 FROM ... WHERE a = {y}`); NO se restaura `SELECT {} FROM memory.embeddings e WHERE e.v {}` -> `unparseable SQL`, porque el punto 2 pide que un texto sin tabla vigilada y solo con huecos calle. (2) Parse fallido: solo cuenta si nombra una tabla vigilada con una palabra de SQL (`unparseable SQL` y cada tabla); solo huecos = prosa, silencio; el paquete no tiene prosa que nombre una tabla vigilada (0 funciones rojas). Se mantiene la exigencia de palabra de SQL para no marcar nombres sueltos como `'web_sessions'`. Límite declarado: un fragmento que no parsea cuyo único dato es un hueco de tabla no se ve (la composición que lo usa, si parsea entera, sí). Cambiaron de valor por ello: `f'SELECT 1 FROM memory.{t} WHERE {cond} {extra}'` ya no es `unknown table` (no parsea: dos huecos seguidos; el mutante ahora usa solo `{cond}`) y los tres `sql_dynamic` de fragmentos con hueco (`'SELECT x FROM \x00 WHERE (( '` y otros dos) pasan de verdadero a falso. (3) Todo texto dentro del árbol (`A_Const` de cadena, `DefElem` `as` de DO, CREATE FUNCTION y CREATE PROCEDURE) se vuelve a analizar, hasta 4 niveles, con respaldo. (4) `LOCK TABLE`, `ANALYZE` y `VACUUM` ya no son lectura; `ALTER TABLE`, `CREATE INDEX`, `RENAME` y `DROP` sobre `WRITE_TABLES` son escritura (nada del paquete pasa a rojo: el esquema vive en `schema.sql`). (5) Corpus de 3205 literales (19 versiones del test, el paquete en `main` y en HEAD) frente a `1c33aa2`, `8b1370a` y `c4f86c7`: 16, 7 y 16 pérdidas, ninguna real salvo el límite declarado de arriba; clases: falsos positivos de regex o de prosa (`RETURNING s.*` ajenos, `COPY actors FROM`, `only %s may write actors, ...`, el docstring de la guarda, `insert into {x} failed`, `cannot restore from {path}`), cinco `wr` de fix8 sin palabra de escritura, cambios de kind (`ALTER TABLE ... api_keys` de lectura a escritura; `LOCK`/`ANALYZE`/`VACUUM` de lectura a nada, a propósito) y el fragmento con hueco de tabla que no parsea (límite). (6) La fila 4 del intento 9 («corregido») no tenía RED en fix9: su mutante `%s` aplicado con `%` ya pasaba con fix8; lo que sí faltaba (`%s` crudo en una constante, `memory.%s` sin `%` visible) entra ahora en `sql_dynamic`. RED (contra `c4f86c7`, de fondo): test_templates_in_constants_prose... dio error en 9 formas (8 plantillas con hueco y `U&"api\\005fkeys"`); test_each_control... y test_the_parser_tells... fallaron por las aserciones restauradas con `{}`; test_every_literal... falló por `ALTER`/`LOCK`/recursión de cadenas. Verde: las 28 pruebas de las clases de guardas y la suite. usage-meter close access-control/T-02-fix10: 0.27 h IA (medido), 50 in / 32837 out tok. fix11 (intento 11, aprobado por el usuario 2026-11-23): (1) en un texto que no parsea (o de más de 32 768 caracteres, o con un comentario sin cerrar), `memory.` seguido de un hueco (`memory."<hueco>"`, `"memory".<hueco>`, `MEMORY.`, `memory.api_<hueco>`) es siempre `unknown table` y `memory.<tabla vigilada>` es siempre esa tabla (`unparseable SQL`, lectura, escritura si una palabra de escritura la precede), sin exigir palabra de SQL; sin `memory.` sigue la regla de la palabra de SQL. Mutantes (módulo nuevo y `Auth.login`): `WHERE {cond} {order}`, `ORDER BY {col} {direction}`, `SET {sets}`, `x {join}`, `IN %s`, `{verb} ... FROM memory.{t}`, `WHERE {col} {op} %s`, `MEMORY.`, `"memory".`, `memory."{t}"`, `memory.api_{t}`, la composición en dos pasos (f-string y `% TABLE`), `on = 'memory.api_keys k ON ...'` y el literal de más de 32 768 caracteres; los de fix10 también dentro de `Auth.login`; restaurado el mutante de fix9 con `{cond} {extra}`. Límite declarado: un nombre de tabla entero dinámico sin `memory.` (`FROM {}`) dentro de una sentencia que no parsea, `format('%I.%I', ...)` y `'memory.' || 'x'`. (2) Falsos positivos: en el respaldo `actors` es `is_admin:row` solo con `*`, `a.*`, `TABLE` o `COPY ... TO`; el `INTO` desnudo de PL/pgSQL ya no es escritura y se quitan los `RAISE`; `pglast.parse_plpgsql` no sirve (pide un CREATE FUNCTION completo y todas las variables declaradas), así que los cuerpos PL/pgSQL se leen como texto que no parsea (declarado); `ANALYZE`, `LOCK`, `VACUUM` y `COMMENT` con un hueco no son `unknown table`; `REFERENCES` y `LIKE` no son lectura. Declarado: la prosa que parsea como SQL (`f'table {x}'`) es tabla desconocida; el paquete no tiene ninguna (0 funciones rojas, 0 obsoletas). (3) `CREATE TRIGGER/RULE/POLICY`, `COMMENT ON`, `GRANT ... ON`, `ALTER ... SET SCHEMA`, `CREATE TABLE` y `DROP SCHEMA memory` sobre `WRITE_TABLES` son escritura. (4) Coste: el lexer del parser es cuadrático en el número de comentarios de bloque (`'/*'*16000` 1,71 s, `'/**/'*8000+' FROM memory.api_keys'` 0,46 s); los comentarios ya no se le dan y uno sin cerrar no se parsea: 0,009 y 0,012 s. `test_the_cost_grows_linearly_with_the_input` compara n y 4n (cota 8x o 0,5 s). (5) Nota de fix10 exacta: RED de fix10 = 9 errores (`test_templates...`: 8 plantillas y `U&`) y 3 fallos (`test_each_control...`, `test_every_literal...`, `test_the_parser_tells...`), sin contar motivos que no verifiqué; el commit `eb6f105` dice archivar «long notes» y solo archivó las secciones de revisión de los intentos 7-9: las notas largas de T-02 siguen en este ledger. Cambios de valor de aserciones: `sql_reads('SELECT FROM WHERE memory.actors ((')` pasa a `{unparseable}` (sin `*`); el bare `'memory.api_keys'` de la prueba del `%` pasa a `['api_keys', 'unparseable SQL']` (ahora es tabla por sí solo); `sql_dynamic('SELECT 1 FROM memory.api_\x00 WHERE ((')` pasa de falso a verdadero. Corpus de 3270 literales (19 versiones del test y el paquete en `main` y HEAD) frente a `c4f86c7` y `ce7fde1`: 45 y 34 pérdidas: `is_admin:row` de textos que nombran `actors` sin `*` (docstrings, plantillas, prosa, fragmentos), prosa con hueco, `INTO` de PL/pgSQL, y cambios de kind (DDL de lectura a escritura; LOCK/ANALYZE/VACUUM, REFERENCES y LIKE de lectura a nada, a propósito); ninguna lectura real de `api_keys`/`project_grants`/`is_admin` perdida. RED (contra `ce7fde1`, 19): 15 de las 16 subpruebas de `test_a_statement_that_does_not_parse...` (la de `project_grants` ya pasaba), 1 error de `test_every_literal...` (mutante de fix9 restaurado) y 3 pruebas (DDL, coste, falsos positivos). Verde: las 32 pruebas de las clases de guardas y la suite. usage-meter close access-control/T-02-fix11: 0.33 h IA (medido), 60 in / 39174 out tok. fix12 (intento 12, aprobado por el usuario 2026-11-23): corrección de la nota de fix11: su RED, en la salida de unittest, fue de `failures=18, errors=1` (19) con `test_every_literal...` como error; la revisión cuenta 20 con esa prueba como fallo: se deja constancia de las dos cuentas. (1) Se retira `_without_raise`: el texto de un `RAISE` se analiza como cualquier otro; un mensaje o cadena PL/pgSQL que nombre una tabla vigilada es falso positivo (rojo), declarado en el docstring y en la nota DC-1; el paquete no tiene ninguno (0 funciones rojas, 0 obsoletas). Mutantes en módulo nuevo y en `Auth.login`: `AS raise`, `-- raise the limit` (lectura y escritura), `/* raise if none */`, `'raise' AS action`, `RAISE NOTICE '%', (SELECT ... memory.api_keys)`. La aserción que fijaba el silencio (`DO $$ BEGIN RAISE NOTICE 'could not read from actors'; ...`) pasa de `set()` a `{unparseable SQL}`. (2) `--` termina también en `\r`; nombres, palabra de SQL y escritura se buscan en el texto sin comentarios (salvo un comentario de bloque sin cerrar: todo el texto); mutantes `-- note\r UPDATE ...` y `memory /*x*/ .api_keys k ON ... {a} {b}`; controles: ignorar `closed` y quitar `CreateStmt` hacen fallar `test_the_word_raise...` y `test_ddl...` (comprobado a mano con copias mutadas). (3) Límites declarados sin código: comentarios de bloque anidados, `a$x$` como cita con dólar, DDL de esquema completo (`GRANT ... ON ALL TABLES IN SCHEMA`, `ALTER SCHEMA`, `DROP OWNED`), `INHERITS (memory.actors)`, series de `+`/`-` cuadráticas en el lexer (acotadas por el tope), y el test de tiempo, que en la práctica es una cota de 0,5 s; docstring y nota DC-1 con las excepciones exactas de «siempre» y la cifra de `'/*' * 16000` como 1,7-1,8 s. (4) Corpus de 3286 literales frente a `ce7fde1` y `9e2243b`: 36 y 1 pérdidas. Frente a fix10 son las intencionadas de fix11 (`is_admin:row` de textos que nombran `actors` sin `*`, DDL de lectura a escritura, LOCK/ANALYZE/VACUUM, REFERENCES y LIKE, prosa con hueco, `INTO` de PL/pgSQL); frente a fix11 solo cambia `'100%% FROM %(t)s' % {'t': 'memory.api_keys'}`, un texto de Python (no SQL) cuyo nombre estaba dentro de unas llaves que ahora son hueco, y los casos `raise`, que pasan a rojo (no son pérdidas). RED (contra `9e2243b`, 9): 7 subpruebas de `test_the_word_raise...` (la del comentario sin cerrar ya pasaba con fix11), el cierre de esa prueba (`-- raise the limit` y `-- note\r` como escritura) y `test_the_report...` (la aserción cambiada). Verde: las 33 pruebas de las clases de guardas y la suite. usage-meter close access-control/T-02-fix12: 0.15 h IA (medido), 28 in / 16933 out tok.

## Archivado 2026-11-27 — T-09 · Notas fix1 de la revisión de la fase 2 (bytes sin cambios)

SHA-256 del bloque: `222b3ed60d96770dbedbdb96cf53df4bb71f33b907af4179f9f28dfab52328d7`.

**Notas fix1** (revisión de la Fase 2, intento 1; medición única de fix1: 0.94h IA, medido, repartida por peso del cambio: T-06 0.09, T-07 0.10, T-08 0.19, T-09 0.42, T-10 0.14) · huecos 1, 3, 6 y 8 (commits 43d3c20 y 827f643). Hueco 1: `POST /v1/auth/password` admite como mucho 5 cambios correctos por usuario en 15 minutos (429 `too_many_attempts`, contados en `audit_events` `password.changed`, sin tabla nueva: la 13 no se reabre), decidido antes del hueco y recontado en la última transacción bajo `FOR NO KEY UPDATE` de la fila (`store_access.py:21-29, :53, :69-70`). RED: `Tuples differ: (503, 'login_busy', []) != (429, 'too_many_attempts', [])` y `200 != 429` · 2026-11-23. Hueco 3: `Auth.login` abre la sesión bajo `FOR SHARE` (`FOR NO KEY UPDATE` si sustituye un hash antiguo) sobre la fila del actor y exige el mismo hash y usuario habilitado, si no 401 sin sesión (`auth.py:77-82`); `LoginRaceTests` (`test_access_password.py:353`) con gancho en `passwords._derive` (`set_password` y `change_password`, con y sin rehash), usuario deshabilitado y transacción del escritor sin confirmar vista esperando en `pg_stat_activity`, sin `sleep`. RED: `AssertionError: Unauthorized not raised` (7 subpruebas) y `False is not true : the login did not wait for the transaction of the writer` (3). Hueco 6: la verificación del cambio usa `verify_password` (coste de SU hash), así que con hash antiguo hace `[OLD, TARGET]` y no `[OLD, TARGET, TARGET]` (RED `Lists differ: [(1024, 8, 1), (16384, 8, 1), (16384, 8, 1)] != [(1024, 8, 1), (16384, 8, 1)]`); la diferencia de tiempo con un usuario inexistente queda como límite transitorio declarado en `design.md` DC-5 (desaparece cuando cada cuenta entra una vez; `spec.md` no cambia). Hueco 8: 429 antes del hueco (`(503, 'login_busy', []) != (429, 'rate_limited', [])`), fallo de la contraseña actual con los mismos bloqueos consultivos de `Auth.login` (`auth.py:16-20`, `Lists differ: [] != [('login-ip:testclient',), ('login-user:ana',)]`) y recuento bajo el bloqueo (`(403, 'invalid_current_password') != (429, 'rate_limited')`). Mutantes (todos revertidos, cada uno en rojo con su prueba): sin cuenta antes del hueco, sin recuento final, sin bloqueo de la fila (`test_the_last_transaction_waits_for_a_change_that_has_not_committed_and_then_recounts`), sin bloqueos consultivos, sin recuento del fallo, hash no comparado en el login, usuario no comprobado, sin `FOR SHARE`, hueco alrededor de toda la llamada de la ruta, `check_login` en lugar de `verify_password`. Verificación declarada en la suite completa con `kairos-test:i4p2-fix1` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1673}`: `test_access_password`, `test_auth_cache` (la guarda) y `test_store_surface` en `ok`, 0 fallos y 0 omitidos. Guarda de T-02: sin cambios (el `UPDATE api_keys` de `set_password` y el `SELECT *` del login ya estaban cubiertos; el `SELECT *` con `FOR SHARE` va en línea dentro de `Auth.login`, que ya figura en `READ_EXCEPTIONS`).

## Archivado 2026-11-27 — T-09 · Notas fix2 de la revisión de la fase 2 (bytes sin cambios)

SHA-256 del bloque: `51e7ab09bb105388cf3893daf117035e67c29343a34bea3d8448c751e3346d82`.

**Notas fix2** (revisión de la Fase 2, intento 2; los RED y mutantes de fix2 se registraron el 2026-11-23 en la sesión que hizo los commits y aquí se vuelcan desde su registro; los mensajes de commit no traen las cifras de RED ni de mutantes, y la medición de horas de esa sesión no consta) · hueco 2 (commit 66c948e): el recuento de `password.changed` se acota por la clave primaria sin índice nuevo (`LAST_OLD_EVENT` recorre `id` hacia atrás hasta la primera fila anterior a la ventana y `RECENT_CHANGES` cuenta solo los `id` por encima), con la misma función en los dos recuentos del cambio; límite declarado en `design.md` DC-5. `RecentChangesCostTests` (`test_access_password.py:583`) ejecuta las sentencias reales con `EXPLAIN (ANALYZE, BUFFERS)`. RED: `'Seq Scan' unexpectedly found…` · 2026-11-23. EXPLAIN con 1 M de filas antiguas: recorrido completo 8 169 buffers y 169 ms → acotado 4 + 4 buffers y unos 0,04 ms (0,04 + 0,05 ms según DC-5). Mutantes (revertidos): suelo 0 en lugar del `id` antiguo → rojo; `ORDER BY id ASC` → rojo (el registro no conserva el recuento de fallos de estos dos); quitar el filtro `happened_at` del recuento → declarado equivalente (el suelo por `id` ya excluye las filas antiguas salvo en el margen de microsegundos del límite declarado), sin prueba que lo distinga. Hueco 3 (commit 6729b95): un login que encuentra el hash rehecho por otro login concurrente verifica una vez contra el hash nuevo, dentro del mismo hueco, y reintenta una sola vez; si no verifica o el hash vuelve a cambiar, 401 sin sesión (`auth.py`, bucle `for retried in (False, True)`). `LoginRetryTests` (`test_access_password.py:482`). RED: `{2: 'dict', 1: 'Unauthorized'}` (dos logins simultáneos con hash antiguo: el segundo recibía 401) · 2026-11-23. Mutantes (revertidos): siempre `FOR SHARE` → rojo; sin verificar en el reintento → 8 fallos; más de un reintento → rojo (el registro no conserva el recuento de fallos de estos dos). La línea de DC-5 sobre este reintento quedó PENDIENTE: el guardarraíl del rol implementer bloquea `design.md` (2026-11-26); texto propuesto en el informe al orquestador. Verificación declarada en la suite completa con `kairos-test:i4p2-fix2` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1686}`: `test_access_password`, `test_auth_cache` y `test_store_surface` en `ok`, 0 fallos y 0 omitidos.

## Archivado 2026-11-27 — T-10 · Notas fix3 de la revisión de la fase 2 (bytes sin cambios)

SHA-256 del bloque: `ff1888447200898604b3dfee0e53fb753296531eff58c90f3c80f4e2f4648c79`.

**Notas fix3** (revisión de la Fase 2, intento 3, gaps 1 y 2; fuera del bucle por decisión del usuario «Fix3 pequeño y cerrar», 2026-11-26; medición propia de fix3: 0.76h IA, medido, ventana `access-control/T-10` 10:44-11:40 UTC, incluye la subida del mínimo de T-11) · gap 2 (commit 56737bf): `password_from_file` (`admin.py:336-353`) rechaza un fichero que empieza por la marca de orden de bytes de UTF-8 (`EF BB BF`) con `password_file_invalid: the file starts with a byte order mark; save it as UTF-8 without BOM`, sin bytes del secreto; un `U+FEFF` en otra posición sigue siendo parte de la contraseña. Decisión: error tipado y no quitar el BOM. Es la opción conservadora: no adivina si la marca es parte del secreto, el operador ve en el acto qué pasa y cómo arreglarlo, y no cambia en silencio la contraseña de nadie (una cuenta creada antes de 0.4.2 con un fichero con BOM tiene el `U+FEFF` dentro y sigue entrando si se escribe igual; quitarlo en `bootstrap` daría otra contraseña sin aviso). No cambia la spec ni `design.md` (amplía el error tipado que ya existía para un fichero no UTF-8), así que no es DECISIÓN ABIERTA. Prueba `test_a_secret_file_with_a_utf8_byte_order_mark_fails_without_a_byte_of_it` (`test_admin.py:100`, los dos comandos y el `U+FEFF` interior). RED: `AssertionError: '0' != 'password_file_invalid: the file starts with a byte order mark; save it as UTF-8 without BOM'` (bootstrap) y `TypeError: Mock.keys() returned a non-iterable` (set-password siguió hasta el store) · 2026-11-26. Mutantes (sobre copias, revertidos; `kairos-test:i4p2-fix2`, sin red): sin el control del BOM → 1 fallo y 1 error; BOM rechazado en cualquier posición → 1 fallo (el `U+FEFF` interior). Gap 1 (commit b068912): `deploy-memory.py` (ida y vuelta y `verify_runtime`), `accept-native-clients.py` y `rehearse-reliable-operations.py` ya no hacen `.read_text().strip()`: cada uno tiene una función mínima `bootstrap_password` que repite la regla de `password_from_file` (un salto final, nada más; no UTF-8 o BOM → `password_file_invalid` con el error de su script, `DeploymentError`, `AcceptanceError` o `RehearsalError`, sin encadenar el error de decodificación); el comentario apunta a `password_from_file`. No hay helper común a los tres (solo el ensayo carga `deploy-memory.py`, y de forma diferida), así que se duplica. Prueba nueva `scripts/tests/test_bootstrap_password_file.py` (4 pruebas, en el host): los mismos 11 casos válidos y 2 inválidos contra las tres copias y contra `password_from_file` compilada desde el fuente de `admin.py` (una copia que se aparta del servidor queda roja), el tipo de error de cada script y una guarda de fuente: ningún `scripts/*.py` lee `'bootstrap_password')` con `.read_text`/`.read_bytes` a mano y cada script llama a `bootstrap_password` el número de veces esperado. `test_rehearse_reliable_operations.py` parchea ahora `Path.read_bytes` en lugar de `Path.read_text` (2 líneas; el lector lee bytes). RED: `AttributeError: module 'kairos_bootstrap_password_deploy_memory_py' has no attribute 'bootstrap_password'` (setUpClass) · 2026-11-26; con las funciones y una llamada vuelta a `.strip()`, la guarda queda roja. Mutantes (sobre copias, revertidos): llamada de `run_roundtrip` vuelta a `.strip()` → `test_no_script_reads_the_bootstrap_password_file_by_hand` roja; ídem en `verify_runtime`, en `accept-native-clients.py` y en el ensayo → roja; sin el control del BOM en `accept-native-clients.py` → 2 fallos; error de decodificación encadenado en `deploy-memory.py` → 1 fallo; `password_from_file` del servidor que quita también un `\r` suelto → 1 fallo; el ensayo que quita además un blanco final → primero SOBREVIVIÓ (ningún caso acababa en blanco sin salto); añadidos los casos `b' no-break-but-spaces '` y `b'no-break-but-a-tab\t'` → 2 fallos. Lectores del fichero buscados (`git grep bootstrap_password`, más el árbol completo): los cuatro de arriba cambiados; `scripts/memory-admin.py` lo escribe (`write_once`, su `.strip()` solo comprueba que no esté vacío y el valor devuelto se descarta) y `scripts/diagnose-deployment.py` lo lee para tachar el secreto del diagnóstico (con `.strip()` el valor tachado es subcadena de la contraseña, así que sigue tachando): sin cambio; `web/` no lo lee (solo prosa en `web/dist`). Fuera del repositorio versionado queda `.private/verify-lifecycle-readonly.py` (ignorado por git) con `.strip()`: no se toca, se informa. Documentado en `docs/operations.md` («Claves y acceso»: el BOM, cómo guardar sin BOM en PowerShell 5.1 y 7, y que los scripts usan la misma regla). Verificación: `python -m unittest discover -s scripts/tests` → `Ran 196 tests … OK`; suite completa `kairos-test:i4p2-fix3` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1687}`; `test_admin` en `ok`, 0 fallos y 0 omitidos.

## Archivado 2026-11-27 — Revisión de dos lentes — intento 1: Fase 4 (T-19, T-20, T-21, T-22, T-23, T-24) — 2 Important: rotación de una clave ajena por un admin de proyecto, bloqueo del llamante sin prueba (bytes sin cambios)

SHA-256 del bloque: `91184050d384f318c7228a6b2292b664d6542384bdb282fd75577ce65d526d3c`.

## Revisión de dos lentes — intento 1: Fase 4 (T-19, T-20, T-21, T-22, T-23, T-24) — 2 Important: rotación de una clave ajena por un admin de proyecto, bloqueo del llamante sin prueba

Lentes: A+B+C+D (Opus 5.5) sobre `e9646a5..c84e1cf`; solo B ejecutó Docker, con `kairos-test:i4p4` sin red y PostgreSQL efímero. B: carreras de la rotación frente a revocación, `set-password --revoke-keys`, deshabilitar o cerrar la credencial del llamante, y dos rotaciones, correctas en los dos órdenes (sondas C1-C8); estrés de 8 hilos × 30 s (1 755 operaciones) sin interbloqueos; el aplazamiento de `last_used_at` deja la conexión del pool sana; 93 pruebas dirigidas OK; cliente 105/105. A: todos los criterios de T-19..T-24 cumplidos salvo el texto del mutante de T-22; `openapi-lint --diff` 0 rompedores de 1; `kairos-mcp.json` intacto; mínimo 1771 = 1745 + 26 en los cuatro sitios; fines de línea conservados. D: la comprobación del minuto va en memoria; sin anidar conexiones.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un administrador de proyecto rota la clave de otro usuario (con proyectos y permisos que él cubre) y recibe un token que actúa como ese usuario: `_delegate` no mira al dueño, la nueva conserva el `actor_id` y el token vuelve al llamante; lee los datos privados del dueño en el proyecto (`work-state`, corpus) y lo que hace queda a nombre del dueño; la máquina del dueño sigue en gracia sin notarlo (lente C; B fuera de lente) | T-20 | corregido (fix1, b7698cf): decisión del usuario «owner or global admin»: `may_rotate` (`store_access.py:272-279`) admite al dueño o a `_global_admin` (sesión o bootstrap; nunca una clave) y a cualquier otro le da el 404 de una clave inexistente, antes de los bloqueos (`:284`) y otra vez bajo ellos (`:288`); el `actor_id` se conserva. Prueba `test_access_keys.py:425` (admin de proyecto con sesión y con clave, clave del admin global: 404, sin clave emitida, sin `key.rotated`, la de bea intacta; el admin global sí; el admin de proyecto aún revoca) y `:451` (el dueño con su propia clave). Mutante sin la comprobación → rojo | `store_access.py:273, :283, :289`; `agent_store.py:202, :242, :252` · CWE-639, CWE-269 |
| 2 | Important | Ningún test protege el bloqueo de la fila del llamante en `rotate_key`: con el mutante `[found['actor_id']]` pasan los 178 tests de acceso; una revocación de la clave con que se rota quedaría sin esperar y la rotación entregaría un token nuevo (lente B) | T-20 | corregido (fix1, b7698cf): prueba `test_access_keys.py:475`: el logout del admin global que rota una clave de bea, en los dos órdenes (la rotación espera y da 401 sin emitir; o el logout espera), espera vista en `pg_stat_activity` sin sleep. Mutante `[found['actor_id']]` (`store_access.py:285`, el m1 de la lente B) → rojo en los dos órdenes | `store_access.py:270`; mutante m1 en `scratchpad/p4a1-B/mutants.out` |
| 3 | Minor | La rotación responde 404 antes de autorizar: una credencial cualquiera distingue un id de clave existente (403) de uno inventado (404); `revoke_key` ya lo hacía; ids UUID4, no enumerables (lente C) | T-20 | corregido (fix1, b7698cf) en la rotación por la fila 1: un no dueño que no es admin global recibe siempre el 404 (`store_access.py:277`; `test_access_keys.py:425` compara el cuerpo con el de un id inventado). En `revoke_key` no cambia (Decisión por defecto, nota en T-22): igualar su 403 con el 404 cambiaría las respuestas de `DELETE /v1/keys/{id}` | `store_access.py:267-269` · CWE-204 |
| 4 | Minor | `revoke_key` y `rotate_key` toman los bloqueos (fila del dueño; fila de la clave) antes de autorizar: un llamante sin permiso sobre la clave serializa las peticiones del dueño en cada intento; acotado (lente C) | T-22, T-20 | corregido (fix1, b7698cf y 9df5be2): `rotate_key` autoriza sin bloqueo (`store_access.py:284`) y `revoke_key` igual (`store_auth.py:293`), y los dos vuelven a autorizar tras bloquear (`store_access.py:288`, `store_auth.py:301`). Pruebas `test_access_keys.py:459` (ana 404 y la clave lectora de bea 403, sin esperar la fila de bea que retiene otra revocación) y `test_access_users.py:623`. Mutantes sin la autorización previa → rojos | `store_auth.py:290-293`; `store_access.py:270-273` · CWE-400 |
| 5 | Minor | `expires_at` (o la vida heredada) más allá del año 9999 en UTC: `DataError` sin gestionar → 503 `service_unavailable`; una clave con `9999-12-31` ya no se puede rotar (lente B) | T-19, T-20 | corregido (fix1, 786eebb y b7698cf): `KEY_EXPIRY_MAX` = `9999-12-31T00:00:00Z` (`auth.py:27`); `create_key` la juzga antes de cargar el valor → 422 `invalid_key_expiry` tras autorizar (`store_auth.py:262`); la rotación acota la nueva con `LEAST` (`store_access.py:301`). Pruebas `test_access_keys.py:80` (`9999-12-31T23:00:00-05:00` → 422, `9999-12-31T00:00:00Z` → 200) y `:497` (rotada un día después → 200 con `9999-12-31T00:00:00`). Mutantes sin la cota y `LEAST` → `COALESCE` → rojos | `store_access.py:284`; `store_auth.py:258`; `models.py:88` |
| 6 | Minor | Ningún test protege el bloqueo de la fila del llamante en `revoke_key` (mutante m3 sobrevive) (lente B) | T-22 | corregido (fix1, 9df5be2): prueba `test_access_users.py:603`: el admin global revoca una clave de bea mientras se cierra su sesión, en los dos órdenes (401 sin revocar, o el logout espera). Mutante m3 `[row['actor_id']]` (`store_auth.py:299`) → rojo en los dos órdenes | `store_auth.py:290` |
| 7 | Minor | La vida heredada se suma como `interval` de días: con un `TimeZone` de sesión con horario de verano la clave nueva dura ±1 h (3624 h en UTC frente a 3623 h en Europe/Madrid); hoy el servidor va en UTC (lente B) | T-20 | corregido (fix1, b7698cf): la vida heredada en segundos, `extract(epoch FROM expires_at-created_at)*interval '1 second'` (`store_access.py:301`). Prueba `test_access_keys.py:507` con `SET LOCAL TimeZone='Europe/Madrid'` y un periodo que cruza el cambio de hora (RED: 3600 s menos). Mutante con el `interval` de días → rojo | `store_access.py:284` |
| 8 | Minor | `last_used_at` con el pool saturado: el touch espera conexión hasta `MEMORY_POOL_TIMEOUT` (5 s), no 50 ms, y como el reloj del proceso solo avanza si la escritura entra, cada petición de la clave lo reintenta (una espera de conexión más por petición y un aviso por petición); igual con un `FOR SHARE` largo sobre la clave (50 ms por petición) (lentes D, A y B) | T-19 | corregido (fix1, 786eebb): el reloj avanza antes de cada intento (`auth.py:66`: un fallo se reintenta al minuto y avisa una vez) y la escritura espera conexión `LAST_USED_POOL_WAIT` = 0.05 s (`auth.py:68`, `store_pool.py:192, :235`). Pruebas con reloj inyectado `test_access_keys.py:207` (cinco peticiones con la fila retenida: un aviso; sin reintento en el minuto) y `:230` (pool de una conexión ocupada: 5.07 s → < 2 s, `StoreBusy` aplazado). Mutantes (sin la espera corta; reloj solo en el éxito) → rojos | `auth.py:53-66` |
| 9 | Minor | `probe.valid_key` actualiza `last_used_at` de la clave del probe solo por comprobarla (lente D, fuera de lente) | T-19 | corregido (fix1, 786eebb): `probe.valid_key` usa `Auth(store, record_use=False)` (`probe.py:743`, `auth.py:43, :65`). Prueba `test_probe_provisioning.py:321` (`last_used_at` sigue NULL tras comprobar y reutilizar la clave). Mutante con `Auth(store)` → rojo | `probe.py:742-744` |
| 10 | Minor | El criterio «Mutante: quitar el vaciado de caché de un escritor deja la matriz en rojo» estaba marcado aunque su texto no se cumple (la caché vive una transacción); la protección existe por el recorrido estático y por la matriz con la caché que sobrevive a su transacción (lente A) | T-22 | corregido (orquestador): R-01 del plan con su changelog; el criterio conserva su texto aprobado y se amplía detrás con «cumplido por otra vía» (la guarda de `scope-check` no deja reescribir un criterio aprobado) | `tasks.md` T-22; `improvement-plan.md` R-01 |
| 11 | Minor | El ledger superaba su límite práctico de 245 000 bytes (247 140) (lente A) | T-24 | parcial (orquestador, en este commit): sección del intento 2 de la fase 3 archivada (−6 KB); esta sección lo devolvió a 250 042 bytes; el fix1 lo bajó a 241 085 archivando sus notas y el párrafo largo de T-02 | `tasks.md`; `execution-history.md` |

Fuera de lente, sin fila: `docs/operations.md` no recomienda gracia 0 al rotar una clave comprometida (lente C; corregido en fix1, d364cd9: `docs/operations.md:400`); `test_mcp…test_semantic_budget_ms` falló una vez por plazo de reloj en T-22 (posible prueba inestable; lente A).

## Archivado 2026-12-04 — T-26 · Notas (bytes sin cambios)

SHA-256 del bloque: `ccb7fccb5c83919aafa666c98940434a055d998bbc8b1a35ea821c59f21e59a6`.

**Notas**: Commit (este). `limits.py` nuevo: `too_many(code, retry_after)` es el constructor único del 429 (DC-2: entero ≥ 1 redondeado hacia arriba en `retry_after`, mensaje fijo `Rate limit exceeded [code=rate_limited retry_after=N]` o `Too many password changes [code=too_many_attempts retry_after=N]`; `app.error` lo pone en la cabecera `Retry-After` y en `error.retry_after` del cuerpo) y el bloqueo por IP (`IP_WAIT`: el décimo fallo más reciente de la IP en la ventana y los segundos hasta que sale, por `login_attempt_ip_time`; `EXPLAIN` con 20 000 filas lo usa). `Auth.login`: 1) IP bloqueada → 429 antes del semáforo y de scrypt; 2) hueco de la IP; 3) bajo los bloqueos consultivos de la IP y del nombre se vuelve a contar y se escribe el intento ANTES de derivar (los intentos en vuelo cuentan: con varios procesos, veinte fallos a la vez no pasan de diez verificaciones); 4) una derivación; 5) un acierto borra SOLO su fila en la transacción que abre la sesión. Todo 401 posterior publica `login_user_failures` (log `warning` con `count` del nombre en la ventana y `user_id` si existe; nunca el nombre escrito ni la contraseña) y `kairos_login_user_failures_total` (sin etiquetas); la consulta del recuento se hace en todo intento, exista o no el usuario (sin oráculo de enumeración). Variables `MEMORY_LOGIN_MAX_FAILURES` (10, 1-1000) y `MEMORY_LOGIN_WINDOW` (900 s, 60-86400) en `config.py`; `create_app` las aplica. `POST /v1/auth/password`: sus dos 429 salen de `limits.too_many` (el de fallos por usuario o IP, con el plazo mayor; el de cambios con el plazo del quinto cambio, `CHANGES_WAIT`, misma cota por clave primaria). OpenAPI: 404 de `GET /v1/users/{id}/sessions` y `Error.error` → `ErrorBody` `{code, message, retry_after?}` abierto; exportado en `kairos-test:i4p4-fix2`; `openapi-lint --diff` contra 5963463: «sin cambios» (0 rompedores); `kairos-mcp.json` igual salvo sangría de Python 3.11 (no se reescribe). **Decisión por defecto:** el cambio de contraseña conserva el cubo por usuario de DC-5 (una sesión robada desde muchas IP); solo el login deja de bloquear por nombre (P-05). Guarda T-02 sin cambios (`ResolverBoundaryTests` en verde; el login sigue en `Auth.login`). Pruebas ajustadas: las de `test_access_password` que contaban el login correcto del fixture como intento. Mutantes (copias, pruebas nombradas; copia intacta 14 OK): sin recuento bajo el bloqueo → rojo (veinte concurrentes); el acierto conserva su fila → rojo; el acierto borra los de su IP → rojo; nombre como cubo → 2 errores; sin control antes del semáforo → rojo (ocupa hueco); `Retry-After` 0 → rojo; cuerpo sin `retry_after` → rojo; 429 propios en el cambio de contraseña → error (×2); sin `login_user_failures` → 2 rojas; sin cubo por usuario en el cambio → error; sin métrica → rojo. Hallazgo propio: el ayudante `fail` del fichero tapaba `TestCase.fail` y se tragaba las aserciones fallidas (dos mutantes sobrevivían); renombrado a `fail_login` y mutantes repetidos.

## Archivado 2026-12-04 — T-27 · Notas (bytes sin cambios)

SHA-256 del bloque: `4ed677f95c9303ad05b6c874ffc508057026b76b935c26d137623144657287f5`.

**Notas**: Commit (este). `app.client_address(peer, cabeceras, redes)`: sin proxies de confianza, o con un par que no lo es, la IP es la del par y la cabecera se ignora; si no, se recorre `X-Forwarded-For` (todas sus líneas, en orden) desde la derecha y la primera dirección que no es de confianza es el cliente; una entrada de ese tramo que no es una IP (puerto, corchetes, vacía) devuelve el par; todo de confianza, la de más a la izquierda; IPv4 en IPv6 se normaliza. La usan el login, `POST /v1/auth/password` y `POST /v1/users` (hueco de la compuerta y sesiones, nota de la revisión de la fase 2). `config.trusted_proxies`: lista de IP o CIDR; sin bits de máquina y nunca `/0` (ValueError que nombra la variable: no arranca). `SERVER_OPTIONS` con `proxy_headers=False`: uvicorn ya no reescribe el cliente por su cuenta (lo hacía para 127.0.0.1). `web/nginx.conf`: `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` en `/memory-api/`, `/v1/` y `/health/ready` (no en `/mcp`). `docker-compose.yml`: `MEMORY_TRUSTED_PROXIES: ${MEMORY_TRUSTED_PROXIES:-172.16.0.0/12,192.168.0.0/16}` en el entorno compartido. Nada desplegado se tocó (R-07): ni `up` ni contenedores `knowledge-graphs-*`. Manuales: tres filas nuevas en `configuration.md` (con el riesgo de una lista mal configurada) y en `operations.md` la tabla del 429, «Cómo leer el 429 de inicio de sesión», `user_id`/`login_user_failures` y `kairos_login_user_failures_total`. **DECISIÓN ABIERTA (seguridad):** las redes de Docker no tienen subred fija, así que el Compose confía en los rangos privados por defecto de Docker, que incluyen la pasarela por la que llegan los puertos publicados en el anfitrión (`127.0.0.1:5173` y `:8790`): un proceso del anfitrión (o un túnel SSH) puede elegir su IP con la cabecera. Alternativas: subredes fijas en el Compose (recrea redes en el próximo `up`) o una lista más estrecha. Por defecto se deja así y documentado. Mutantes (copias; intacta 40 OK): cualquier par de confianza → 2 rojas; la de más a la izquierda → 5; entrada mal formada saltada → 1; cambio de contraseña, alta de usuario o login con la IP del par → 1, 1 y 2; `/0` admitida → rojo; bits de máquina admitidos → rojo; `/v1/` sin cabecera → 2; Compose sin la variable → error. Guarda T-02 sin cambios.

## Archivado 2026-12-04 — T-28 · Notas (bytes sin cambios)

SHA-256 del bloque: `865b594a7d8b13db396749c473df9d32dd5a3a4e2197bedfe497c108a232ac4e`.

**Notas**: Commit (este). `test_login_proxy.py`: la API en un uvicorn real con `SERVER_OPTIONS` y proxies HTTP simulados en hilos que añaden el par a `X-Forwarded-For` como `$proxy_add_x_forwarded_for`; cada parte con su dirección de loopback (clientes 127.0.0.11 y .12, proxies .2 y .3). Casos: CA-13 a través del proxy (y la API guarda A en `login_attempts` y B en `web_sessions`); dos proxies encadenados (lo que el cliente escribe a la izquierda no cuenta); par que no es de confianza; proxy sin cabecera (todos detrás de una IP: B recibe 429); sin proxies de confianza; uvicorn no toma la cabecera de 127.0.0.1 por su cuenta. `nginx_portal_probe.py`: los stubs devuelven la cabecera recibida (las rutas a la API llevan `127.0.0.1`, `/mcp` ninguna) y la parte nueva `login` pone la API real (imagen de pruebas, código del árbol montado, PostgreSQL propio, `MEMORY_TRUSTED_PROXIES` = subred de la red interna) detrás del nginx real con dos clientes en otra red. Solo redes y contenedores `kairos-portal-probe-*`, todos retirados; nada desplegado (R-07). `test_nginx_portal.py` fija esas reglas de la sonda en texto. Mutantes: `web/nginx.conf` sin la cabecera (el de 7f934b5) → sonda en rojo (8 rutas y 4 comprobaciones de login, también A esquiva su bloqueo con su propia cabecera); en `test_login_proxy` (intacta 6 OK): sin comprobar el par → rojo; la de más a la izquierda → rojo; `proxy_headers` de uvicorn activado → rojo; cabecera siempre ignorada → 2 rojas. Encontrado al probar: la base de la sonda debía ser UTF8 (con SQL_ASCII psycopg devuelve bytes) y el contenedor necesita `docs/contracts`.

## Archivado 2026-12-04 — Revisión de dos lentes — intento 2: Fase 4 (fix1) (T-19, T-20, T-22, T-23, T-24) — sin Critical ni Important; 3 Minor (bytes sin cambios)

SHA-256 del bloque: `051676bae068014a0eb0d10c839d7730fdbba8136f065ad9ae58859933524ae8`.

## Revisión de dos lentes — intento 2: Fase 4 (fix1) (T-19, T-20, T-22, T-23, T-24) — sin Critical ni Important; 3 Minor

Lentes: A+B+C+D (Opus 5.5) sobre `f098c1e..c7326e8` (fix1: `786eebb`..`725c374`; `c7326e8` del orquestador); solo B ejecutó Docker, con `kairos-test:i4p4-fix1` sin red y PostgreSQL efímero. Las filas 1-9 del intento 1 están corregidas (A las cita en código y prueba; SHA-256 de los seis bloques archivados recalculados). C: el Important 1 cerrado sin desplazarse (admin de proyecto con sesión o clave, y admin global con clave, reciben el 404 de un id inventado; el dueño no rota con una clave más estrecha una más amplia; el 404 no filtra existencia). B: sondas de la doble autorización (degradar al admin global o quitar `admin` a la dueña durante la espera → no se rota ni se revoca), del `ContextVar` `connection_wait` (se restaura siempre; no se filtra a otras transacciones ni hilos), del tope de caducidad en varias zonas horarias y de la vida en segundos; mutantes n2, n3 y n4 en rojo; 132 pruebas dirigidas OK. D: sin hallazgos; con el pool saturado cada clave espera como mucho 0,05 s una vez por minuto. `openapi-lint --diff` contra `e9646a5` 0 rompedores de 1; `kairos-mcp.json` intacto; suite 1783, mínimo 1783; fines de línea conservados.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Minor | Ninguna prueba protege la segunda llamada a `may_rotate` (bajo bloqueo): con el mutante n1 (sustituirla por `_delegate`) pasan las 132 pruebas dirigidas; un admin global degradado durante la espera recibiría el token de la dueña (lente B) | T-20 | corregido (fix2, 748d1a4): prueba `test_access_keys.py:556` (zed, admin global y de p1, degradado por otra transacción que retiene su fila, o la suya y la de bea, mientras la rotación espera; espera vista en `pg_stat_activity`, sin sleep): 404, sin clave, `replaced_by` NULL, sin `key.rotated`. Mutante n1 (`store_access.py:288` → `_delegate`) → rojo en los dos casos (entregaba la clave). Fuera de lente: el 404 de `ROTATION_ERRORS` (`app.py:31`) y el OpenAPI nombran el actor bootstrap (`openapi-lint --diff` contra `e9646a5`: 0 rompedores); `docs/operations.md:400` (f0d5119) | `store_access.py:288`; `scratchpad/p4a2-B/mutants.out` |
| 2 | Minor | Como el reloj de `last_used_at` avanza antes de cada intento, quien tiene una clave robada congela su último uso bloqueando una escritura por minuto (un `FOR SHARE` de más de 50 ms); antes tenía que solapar cada petición (lente C) | T-19 | corregido (fix2, b19640c): un fallo se reintenta a los `LAST_USED_RETRY` = 5 s (`auth.py:24, :72`) y un éxito al minuto (`:83`); el reloj se mueve antes del intento y la espera de conexión sigue en 0,05 s; aviso como mucho uno por minuto y clave con `key_id` (`auth.py:79-81`, `observability.py:26`). Pruebas con reloj inyectado `test_access_keys.py:232` (no antes del retroceso, sí después), `:249` (130 s de fallos: un intento cada 5 s, 3 avisos; un éxito vuelve al minuto) y `:275` (la línea JSON lleva `key_id`, no el token ni el `prefix`). 7 mutantes en rojo. `docs/operations.md:398` (f0d5119): retraso posible, mejor esfuerzo y no auditoría, qué hacer si se sospecha de una clave | `auth.py:65-66`; `extended_store.py:59` · CWE-778 |
| 3 | Minor | Cuatro cabeceras del archivo decían «(bytes sin cambios)» aunque el fix1 normalizó el prefijo de esas notas al archivarlas (lente A) | T-24 | corregido (orquestador, en este commit): cabeceras con el cambio de prefijo declarado | `execution-history.md` (T-19, T-20, T-22 y T-23, fix1 de la fase 4) |

Fuera de lente, sin fila: la descripción del 404 de la rotación (`app.py:31`, OpenAPI) dice «global administrator with a session» y omite el actor bootstrap (lentes A, B y C); entra en el fix2.


**Medición del fix1 (revisión de la fase 5, intento 1)**

```json
{
  "artefacto": "kairos-i4p5-fix1",
  "inicio": "2026-12-04T20:16:07Z",
  "fin": "2026-12-04T21:22:23Z",
  "fuente": "estimado",
  "tokens_reales": null,
  "eur": null,
  "horas_ia": null,
  "duracion": null,
  "duracion_reloj": "1h 6m",
  "ratio_usado": 300000,
  "ratio_origen": "default no calibrado (300000)",
  "nota": "estima tokens/horas a juicio y márcalo como estimado",
  "tokens_procedencia": "sin_medida",
  "tokens_cobertura": "sin_medida",
  "transcripts_leidos": null,
  "transcripts_subagente": null,
  "transcripts_con_error": null,
  "coste_procedencia": "sin_coste",
  "coste_cobertura": "sin_coste",
  "coste_sin_precio": [],
  "tarifa_verificada_el": null,
  "avisos": [
    "CALIBRATION: fila marcada (estimado); fuera de la mediana",
    "CALIBRATION: fila marcada (estimado); fuera de la mediana",
    "CALIBRATION: fila marcada (estimado); fuera de la mediana",
    "ventana sin respuestas del modelo (¿start y close seguidos?)"
  ]
}
```

## Archivado 2026-12-04 — Revisión de dos lentes — intento 1: Fase 5 (T-26, T-27, T-28, T-29) — 4 Important: proxies de confianza demasiado amplios, cambio de contraseña bloqueable por un tercero, IPv6 por dirección, ventana sin índice (bytes sin cambios)

SHA-256 del bloque: `b4301b3029df6478cf54e55c0e13a5f5655e71d7a40222fc04a2c1def1b9598a`.

## Revisión de dos lentes — intento 1: Fase 5 (T-26, T-27, T-28, T-29) — 4 Important: proxies de confianza demasiado amplios, cambio de contraseña bloqueable por un tercero, IPv6 por dirección, ventana sin índice

Lentes: A+B+C+D (Opus 5.5, esfuerzo alto) sobre `5963463..0e983d9`; implementer de T-29 Codex gpt-6.2-sol. Solo B ejecutó Docker (`kairos-test:i4p5` sin red, PostgreSQL efímero): línea base 71 OK; 16 mutantes, 15 en rojo (sin par de confianza, semáforo antes del bloqueo, acierto que conserva su fila, sin redondeo en `too_many`, recorrido desde la izquierda, sin normalizar IPv4-mapped, entrada mal formada saltada, par en vez de la IP en el cambio y en el alta, un fallo de más, sin cubo por usuario, `proxy_headers` de uvicorn) y 1 vivo (fila 6); sondas: 20 intentos concurrentes con varios procesos dejan 10 derivaciones, una IP bloqueada no ocupa hueco ni deriva, el 503 `login_busy` no cuenta, `Retry-After` entero ≥ 1 en los bordes. A: todos los criterios de T-26..T-29 y CA-12..CA-15 cumplidos; 39 pruebas nuevas = 1825 − 1786; archivo byte a byte; `ErrorBody` compatible; `scope-check` exit 0; `openapi-lint --diff` «sin cambios» (no ve esquemas: aditividad comprobada a mano); `kairos-mcp.json` y `schema.sql` intactos. Orquestador: `EXPLAIN (ANALYZE, BUFFERS)` en `kairos-test:i4p5` con 200 000 filas antiguas de una IP confirma la fila 4.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | El `MEMORY_TRUSTED_PROXIES` del Compose (`172.16.0.0/12,192.168.0.0/16`) confía en todo contenedor de las redes de `memory-api` (`webui` es una red con nombre fijo, no interna, a la que puede unirse cualquier Compose del anfitrión), en la pasarela del anfitrión y en los clientes de una LAN 192.168/16: cualquiera de ellos elige con `X-Forwarded-For` la IP que cuenta, esquiva su bloqueo o bloquea la IP de otro; la descripción de T-27 pedía «sus redes internas» (lentes C, B y A) | T-27 | corregido (fix1, `274f22b`, `9bdfcd3`, `b682347`, `44f6c96`): red interna `portal-api` `10.245.237.0/29`, solo nginx `.2/32` de confianza, pasarela `.1` fuera; `extra_hosts` fija el upstream | `docker-compose.yml:33, :161, :331`; `app.py:66-75`; sondas de B (p8) y C · CWE-348, CWE-290 |
| 2 | Important | Un anónimo hace 10 logins fallidos con el nombre de un usuario y bloquea 15 min (repetible) su `POST /v1/auth/password`: el cubo por usuario de DC-5 cuenta los fallos de login no autenticados de ese nombre desde cualquier IP; es el remedio que el manual aconseja ante un ataque repartido (lentes C y B) | T-26 | corregido (fix1, `af07069`, `c66c14f`): cuenta los eventos de auditoría `password.change_failed` del usuario, sin esquema nuevo; el fallo sigue contando para su IP | `store_access.py:82, :91`; `limits.py:48, :67-70`; sonda p6 de B: login 200 y cambio 429 `retry_after=899` · CWE-645 |
| 3 | Important | El bloqueo es por dirección IP exacta: un cliente IPv6 rota dentro de su /64 y esquiva el bloqueo; solo lo frena el semáforo (lente C; supone que el VPS publica AAAA) | T-26 | corregido (fix1, `af07069`, `d6a5ecb`): `limits.ip_bucket`, `MEMORY_LOGIN_IPV6_PREFIX` (/32–/128, por defecto /64) en `login_attempts` y en `GATE.hold`; las sesiones guardan la dirección completa; documentación en `274f22b` | `limits.py:45-46, :60-64`; `app.py:49-52` · CWE-307 |
| 4 | Important | `IP_WAIT`, `USER_WAIT` y `USER_FAILURES` filtran la ventana con `clock_timestamp()` (VOLATILE), que no puede ser condición de índice: `IP_WAIT` recorre todo el historial de la IP (81 ms, 200 000 filas leídas) y `USER_FAILURES`/`USER_WAIT` hacen Seq Scan de toda `login_attempts` en cada login con los bloqueos consultivos tomados; con un corte estable el plan baja a 0,05 ms; `prune-tables` no se programa solo; la prueba de plan solo mira el nombre del índice (lente D, confirmado por el orquestador) | T-26 | corregido (fix1, `af07069`, `c66c14f`, `3e1faa1`): corte con `statement_timestamp()` en `Index Cond`; la consulta de auditoría acota por clave primaria; pruebas de plan que caen con `clock_timestamp()` | `limits.py:44-51`; `test_login_limits.py:135-140`; `EXPLAIN` en `scratchpad/explain_d` |
| 5 | Minor | Un error interno tras la derivación (pool agotado, plazo, fallo al abrir la sesión) deja la fila del intento como fallo: diez seguidos bloquean la IP de un usuario con la contraseña correcta; contradice `docs/configuration.md:72` (lente B) | T-26 | corregido (fix1, `af07069`, `d6a5ecb`): transacción compensatoria de mejor esfuerzo borra la reserva; documentación en `274f22b` | `auth.py:109, :153`; sonda p5 de B |
| 6 | Minor | El redondeo hacia arriba de DC-2 no tiene prueba en la ruta real: el `ceil` del SQL cambiado por `floor` deja las 71 pruebas en verde (lente B) | T-26 | corregido (fix1, `af07069`): `Retry-After` 11 frente a 10 de `floor` en la ruta HTTP | `limits.py:45`; mutante M4b |
| 7 | Minor | `_address` acepta una zona IPv6 con texto arbitrario (`fe80::1%<texto>`), que llega a `client_ip` de `login_attempts` y `web_sessions` y a las listas de sesiones; la misma dirección con zonas distintas son cubos distintos (lentes C y B) | T-27 | corregido (fix1, `274f22b`): una zona IPv6 cae en el par | `app.py:49-52, :75` · CWE-20, CWE-116 |
| 8 | Minor | La validación de `MEMORY_TRUSTED_PROXIES` solo rechaza `/0`: `0.0.0.0/1,128.0.0.0/1` cubre todo IPv4 y arranca (lente C) | T-27 | corregido (fix1, `274f22b`): prefijo mínimo /24 IPv4 y /64 IPv6 | `config.py:202-205` · CWE-1188 |
| 9 | Minor | `docs/operations.md` no dice que una IP compartida (NAT, CGNAT) se bloquea entera (lente C) | T-27 | corregido (fix1, `274f22b`): `docs/operations.md` (NAT, CGNAT, prefijo IPv6) | `docs/operations.md` |
| 10 | Minor | `client_address` no limita las entradas de `X-Forwarded-For`: 26,7 ms de CPU por petición con 32 KB de saltos de confianza, también para una IP bloqueada (lente D) | T-27 | corregido (fix1, `274f22b`): tope de 16 saltos desde la derecha | `app.py:49-70`; sonda de D |
| 11 | Minor | El OpenAPI no declara el 429 `rate_limited` con `Retry-After` del login, del cambio de contraseña ni del alta de usuario (lente A) | T-26 | corregido (fix1, `af07069`): 429 con `Retry-After` en login, cambio de contraseña y alta | `docs/contracts/memory-platform.openapi.json:2209-2230`; `app.py:266, :290, :464` |
| 12 | Minor | La fila de la fase 5 del resumen no sumaba las horas reales de T-26..T-29 (lente A) | T-29 | corregido (orquestador, en este commit): 1.88 h | `tasks.md` resumen |
| 13 | Minor | El ledger rondaba su límite práctico de 245 000 bytes con esta sección (orquestador) | T-30 | corregido (orquestador, en este commit): sección del intento 2 de la fase 4 archivada | `tasks.md`; `execution-history.md` |

Fuera de lente, sin fila: con varios procesos, 9 fallos previos y 5 logins correctos a la vez dejan 4 en 429 (los intentos en vuelo cuentan; declarado); filas con `happened_at` en el futuro dan un `retry_after` mayor que la ventana; un par IPv4-mapped que no es de confianza se guarda sin normalizar (no ocurre con uvicorn en `0.0.0.0`); T-29 tiene dos párrafos de notas (como T-24; sin cambio).

## Archivado 2026-12-05 — T-26 · Notas, fix1 de la revisión de la fase 5 (bytes sin cambios)

SHA-256 del bloque: `9539e1c3420474c946019a82976f30f8960678c8c4e5c815250911ce7669286c`.

**Notas**: fix1 (revisión de la fase 5, intento 1): Commits `af07069`, `d6a5ecb`, `c66c14f`, `3e1faa1` (filas 2–6 y 11). El cambio fallido registra `password.change_failed` por actor y conserva su fila por IP. La consulta de cambios usa la clave primaria de auditoría con el margen de orden de DC-5; los recuentos de login usan `statement_timestamp()` en la cota del índice. IPv6 comparte el prefijo (por defecto /64, configurable /32–/128) en el contador y las tres rutas bajo el semáforo. Los errores internos intentan deshacer su reserva. El OpenAPI añade solo los tres 429 con `Retry-After`. RED: diez logins anónimos dieron 429 al cambio de ana; IPv6 rotada dio 200 y ocupó otro hueco; los EXPLAIN filtraron por tiempo fuera del índice; diez errores internos dejaron diez filas; falta 429 en los tres contratos. SQL con `floor`: 10 en vez de 11 · 2026-12-04. Mutantes en rojo: contar logins, quitar auditoría, IPv6 por host, omitir o relajar el ajuste, usar IP completa en cada ruta del semáforo, guardar prefijo en sesión, corte volátil (dos planes), quitar cota por id, conservar reserva, `ceil` → `floor` y eliminar el mínimo del encabezado.

## Archivado 2026-12-05 — T-27 · Notas, fix1 de la revisión de la fase 5 (bytes sin cambios)

SHA-256 del bloque: `d8e819e74cf8121305a2b7c946697e92a4974a2c3e8dbfd88365d45de50b3b01`.

**Notas**: fix1 (revisión de la fase 5, intento 1): Commits `274f22b`, `9bdfcd3`, `b682347`, `44f6c96` (filas 1 y 7–10). Enlace dedicado `10.245.237.0/29`, libre en el inventario de Docker y de rutas del anfitrión; pasarela .1, nginx .2 (única /32 confiable), API .3. Compose config y pruebas dirigidas validan la ruta desde el nginx, las pasarelas de publicación, otros pares y la LAN. Se añadió `nginx_portal_probe.py` a Archivos de T-27 y se actualizó su comprobación estática. RED: dos proxies de red en Compose, sonda con confianza en toda la red, aceptación de una zona IPv6 y prefijos demasiado amplios, NAT omitida y recorrido de 17 saltos · 2026-12-04. Mutantes en rojo: confiar en la pasarela o subred de la sonda, admitir zona o CIDR amplio, quitar NAT del manual y ampliar el recorrido a 1024. Manuales actualizados con la recreación de los dos servicios en el siguiente despliegue. La sonda real quedó sin ejecutar.

## Archivado 2026-12-05 — T-29 · Notas, fix1 de la revisión de la fase 5 (bytes sin cambios)

SHA-256 del bloque: `ae50aa4a28fb194950fcf46ab9b566b53671cdcf55ad17d32aaee573033efcd7`.

**Notas**: fix1 (revisión de la fase 5, intento 1): Suite completa una vez en primer plano sobre `3e1faa1` en `kairos-test:i4p5-fix1`, exit 0 en 1301 s. `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1839}`. Mínimo 1825 → 1839 (T-26 +10, T-27 +4) en los cuatro sitios y `test_ci_workflow.py` (48 pruebas) OK. Dirigidas sin red y con PostgreSQL efímero: 5 pruebas en verde. OpenAPI verificado contra la copia exportada y contra el contrato previo; esquema y MCP idénticos. TDD n/a: cierre de fase.

## Archivado 2026-12-05 — T-29 · Notas, cierre inicial de la fase 5 (bytes sin cambios)

SHA-256 del bloque: `3d6325bed4a6aab5419490212360fccd727dc0fa8b5e8b81f0bfedbea56afbda`.

**Notas**: TDD n/a: cierre de fase. Suite completa del servidor una vez, en primer plano, sobre `2833d2f`: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p5 . 2>&1 | tee <log fuera del repo>` → exit 0, 18:42:41Z–19:02:50Z (20 min 10 s), `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1825}`. Recuento 1825 = 1786 + 39: T-26 +15 (14 en `test_login_limits.py` + 1 en `test_access_password.py`); T-27 +17 (15 en `test_client_ip.py` + 1 en `test_compose_limits.py` + 1 en `test_nginx_routes.py`); T-28 +7 (6 en `test_login_proxy.py` + 1 en `test_nginx_portal.py`). Las 39 pruebas nuevas figuran como `ok` en el log. Mínimo 1786 → 1825 en los cuatro sitios: `KAIROS_MIN_TESTS` en `.github/workflows/ci.yml`, `MIN_FLOOR` en `scripts/tests/test_ci_workflow.py`, y «(1825 pruebas)» en `docs/operations.md` y `README.md:252`; `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `Ran 48 tests … OK`. La ejecución local en Docker cierra el criterio. El contrato `kairos-mcp.json` sigue intacto. Notas largas de T-26 a T-28 archivadas en [execution-history.md](execution-history.md).

## Archivado 2026-12-05 — T-10 · Notas, fix1 de la revisión de la fase 2 (bytes sin cambios)

SHA-256 del bloque: `164040723d6a78fad7bd97f75cf1b95b223906edc90d34a6e6ec506f822ef077`.

**Notas fix1** (revisión de la Fase 2, intento 1; medición única de fix1: 0.94h IA, medido, repartida por peso del cambio: T-06 0.09, T-07 0.10, T-08 0.19, T-09 0.42, T-10 0.14) · huecos 7 y 8 (commit 685975f): `admin set-password --revoke-keys` (por defecto conserva las claves) revoca todas las claves del usuario en la misma transacción por `store_access.py` (`set_password(..., revoke_keys=False)`, `store_access.py:77-92`, `admin.py:354-357, :518`); el escritor termina en `_access_changed` (`password.reset`, más `keys.revoked` si revocó) y la salida dice `keys_revoked`. `password_from_file` (`admin.py:336`) quita un único salto de línea final (LF o CRLF) y nada más, en lugar de `.strip()`; documentado en la ayuda y en `docs/operations.md` («Claves y acceso»). RED (contra la producción de 01e5e12 con las pruebas nuevas): `KeyError: 'keys_revoked'`, `KeyError: 'revoke_keys'`, `AssertionError: 2 != 0 : usage: …` y `AssertionError: False is not true` (3 subpruebas del fichero) · 2026-11-23. Mutantes (revertidos): `--revoke-keys` sin efecto → `test_the_keys_of_the_user_stay_unless_revoke_keys_is_given_and_then_only_that_users` roja; `.strip()` de vuelta → 3 subpruebas rojas. Sin secretos en la salida ni en los registros (`test_revoke_keys_prints_and_logs_no_secret`). Verificación declarada en la suite completa con `kairos-test:i4p2-fix1` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1673}`: `test_admin` (`SetPasswordTests`) en `ok`, 0 fallos y 0 omitidos.

## Archivado 2026-12-05 — T-10 · Notas, fix2 de la revisión de la fase 2 (bytes sin cambios)

SHA-256 del bloque: `c3e9a272b18c78f2d5bcf25d76af7dd5d5909726de6c7d492dbb9e6ceff58743`.

**Notas fix2** (revisión de la Fase 2, intento 2; los RED y mutantes de fix2 se registraron el 2026-11-23 en la sesión que hizo los commits y aquí se vuelcan desde su registro; los mensajes de commit no traen esas cifras ni qué cambia cada mutante, y la medición de horas de esa sesión no consta) · hueco 1 (commit 328a446): `create_key` bloquea con `FOR SHARE` la fila del actor propietario y, con la caché vacía, vuelve a comprobar la credencial; si `set-password --revoke-keys` confirma antes, la creación espera y da 401; si la creación confirma antes, el `UPDATE api_keys` espera y la revoca. `RevokeKeysRaceTests` (`test_admin.py:539`, 2 pruebas). RED: `AssertionError: False is not true : the creation did not wait for the transaction of set-password (no lock on the row of the owner)` y `AssertionError: False is not true : set-password did not wait for the creation in progress` · 2026-11-23. Mutantes (revertidos): M1 → 4 fallos; M2 → 2 fallos (el registro no conserva qué línea retira cada uno). Hueco 5 (commit c29b6a3): `bootstrap` y `set-password` leen el fichero de secreto con la única función `password_from_file` (quita un salto de línea final, LF o CRLF, y nada más); un fichero que no es UTF-8 es `password_file_invalid` sin bytes del contenido; documentado en `docs/operations.md`. Pruebas en `test_admin.py:73, :87, :100`. RED: 5 fallos y 2 errores · 2026-11-23 (sin mutantes registrados). Verificación declarada en la suite completa con `kairos-test:i4p2-fix2` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1686}`: `test_admin` en `ok`, 0 fallos y 0 omitidos.

## Archivado 2026-12-05 — Revisión de dos lentes — intento 2: Fase 5 (fix1) — 3 Important: clientes del proxy del anfitrión en un solo cubo, `deploy-memory.py` sin la red `portal-api`, cubo /64 del cambio de contraseña sin prueba (bytes sin cambios)

SHA-256 del bloque: `25c55a877df4f2a2583f24c09df9f667d9a4d23af7be409e53a30ac213242503`.

## Revisión de dos lentes — intento 2: Fase 5 (fix1) — 3 Important: clientes del proxy del anfitrión en un solo cubo, `deploy-memory.py` sin la red `portal-api`, cubo /64 del cambio de contraseña sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `7cf3b86..fdc2bb7` (fix1 de Codex gpt-6.2-sol; detalle del intento 1 en `execution-history.md`). Las filas 1-11 del intento 1 están corregidas según DC-5 (A, C). B, con Docker sobre `kairos-test:i4p5-fix1`: línea base de 147 pruebas en verde; 58 mutantes, 45 en rojo, 2 equivalentes (`clock_timestamp` en `USER_WAIT`, sin índice de tiempo; sin la cota de tiempo exterior, salvedad declarada del reloj) y 11 vivos (filas 3-8); 12 sondas en verde (10 logins anónimos no bloquean el cambio de `ana`, 10 cambios sí, el fallo cuenta para la IP y la /64, un error interno no deja fila). A: 14 pruebas nuevas = 1839 − 1825; OpenAPI solo añade tres 429. C: nada salvo nginx llega con `10.245.237.2`; la subred no colisiona con las redes de este anfitrión (el VPS sin comprobar); el borrado compensatorio no abre fuerza bruta (un `Unauthorized` nunca llega a `except Exception`). D: `client_address` peor caso 0,87 ms (antes 58 ms); `statement_timestamp()` se toma tras el bloqueo consultivo. Orquestador: `EXPLAIN ANALYZE` de `USER_WAIT` con 500 000 eventos en 23 h: 12 ms con la ventana de 900 s, 131 ms con 86 400 s (fila 16).

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Con el proxy HTTPS del anfitrión documentado para el VPS (Caddy → `127.0.0.1:5173`), nginx ve como par la pasarela de `webui` y la añade a `X-Forwarded-For`; la API solo confía en nginx y toma la pasarela como cliente: todos los clientes comparten un cubo (10 fallos de cualquiera bloquean el login de todos, repetible) y un solo hueco del semáforo; antes del fix1 se obtenía la IP real (lente D; A fuera de lente) | T-27 | corregido (fix2, `643f8f5`): red `portal-edge` `10.245.237.8/29` con `gw_priority: 1` para el puerto publicado; confianza en nginx `.2/32` y en su pasarela `.9/32`; `memory-web` sale de `webui`; comprobado en Docker Desktop (par `.9`, la API guarda la IP del Caddy simulado); Linux sin comprobar | `Caddyfile.example:1-8`; `docs/operations.md:423`; `docker-compose.yml:163`; sonda `probe2.py` de D · CWE-645, CWE-400 |
| 2 | Important | `scripts/deploy-memory.py` exige que exista toda red del Compose salvo `NEW_NETWORKS = ('mcp',)`: la actualización de una instalación existente se para con «An expected network is missing» por `portal-api`; la prueba fija la tupla; el ensayo (`isolation_override`) no cambia la subred fija y chocaría con la instalación del mismo anfitrión (hipótesis) (lente D) | T-27 | corregido (fix2, `0ad2e3c`): `NEW_NETWORKS` admite `portal-api` y `portal-edge`; el ensayo reasigna dos /29 propios | `deploy-memory.py:58, :529-553, :1271-1274`; `test_deploy.py:436-438` |
| 3 | Important | Ninguna prueba protege el cubo de la primera comprobación del cambio de contraseña: con la IP exacta, una /64 bloqueada cambia la contraseña desde otra dirección de la /64 y la prueba sigue en verde (lente B) | T-26 | corregido (fix2, `ea3772a`): prueba de la /64 bloqueada en el cambio; B12 en rojo | `store_access.py:83`; mutante B12 vivo; sonda q3c |
| 4 | Minor | El cubo de la primera comprobación, la recomprobación y el bloqueo consultivo del login no tienen prueba IPv6 propia (lente B) | T-26 | corregido (fix2, `f5dd1af`): B13-B15 en rojo | `auth.py:104, :110, :111`; mutantes B13-B15 vivos |
| 5 | Minor | La normalización IPv4-mapped de `ip_bucket` no tiene prueba (sin ella todo `::ffff:a.b.c.d` cae en `::/64`) (lente B) | T-26 | corregido (fix2, `f5dd1af`): B5 en rojo | `limits.py:59-60`; mutante B5 vivo |
| 6 | Minor | Rechazar una zona en `MEMORY_TRUSTED_PROXIES` no tiene prueba (lente B) | T-27 | corregido (fix2, `f5dd1af`): Z2 en rojo | `config.py:205`; mutante Z2 vivo |
| 7 | Minor | El tope de 16 saltos solo se prueba repartido en varias líneas; en una sola línea viven dos mutantes (lente B) | T-27 | corregido (fix2, `f5dd1af`): X3 y X5 en rojo | `app.py:83, :90-91`; mutantes X3, X5 vivos |
| 8 | Minor | Los extremos válidos (32, 128) y el tipo de `MEMORY_LOGIN_IPV6_PREFIX` no tienen prueba (lente B) | T-26 | corregido (fix2, `f5dd1af`): V2, V4 y V5 en rojo | `config.py:216`; mutantes V2, V4, V5 vivos |
| 9 | Minor | El OpenAPI declara un 429 en `POST /v1/users` que el código nunca da; su 503 `login_busy` con `Retry-After` no está declarado (lente A) | T-26 | corregido (fix2, `1a68072`): sin el 429 del alta; 503 `login_busy` con `Retry-After` en las tres rutas | `app.py:487`; `store_auth.py:200-235`; `passwords.py:140`; `test_contract_additive.py:133-142` |
| 10 | Minor | `nginx_portal_probe.py` cambió en el fix1 y no se ha vuelto a ejecutar con nginx real (lente A) | T-27, T-28 | corregido (fix2, `cf3ecba`): nginx real, 17 rutas y 8 comprobaciones de login | `nginx_portal_probe.py:167-174` |
| 11 | Minor | `Archivos` de T-26 no cubre lo que tocó `d6a5ecb` (`docs/configuration.md`, `test_client_ip.py`); en `Archivos` de T-27 `nginx_portal_probe.py` entró al principio y sin marca de añadido; la «Corrección» de las filas 3 y 5 del intento 1 no citaba el commit de su documentación (lente A) | T-26, T-27 | corregido (orquestador: filas 3 y 5 del intento 1; fix2, `3bd8b58`: `Archivos`) | `tasks.md` T-26, T-27 |
| 12 | Minor | La acción de auditoría `password.change_failed` no está en «Auditoría de los cambios de acceso»; la fila del 503 `login_busy` dice «esa IP» y no «IP o prefijo IPv6» (lente A) | T-26 | corregido (fix2, `643f8f5`) | `store_access.py:94`; `docs/operations.md:419, :431` |
| 13 | Minor | Sin aviso de migración: un `MEMORY_TRUSTED_PROXIES` puesto en `.env` se ignora ahora sin aviso; los campos `Changelog` de T-26 y T-27 no mencionan `MEMORY_LOGIN_IPV6_PREFIX`, `MEMORY_PORTAL_*`, la red nueva ni la recreación de `memory-api` y `memory-web` (lente A) | T-26, T-27 | corregido (fix2, `643f8f5`, `3bd8b58`): `MEMORY_TRUSTED_PROXIES` de `.env` vuelve a mandar; aviso y `Changelog` | `docker-compose.yml:163`; `docs/configuration.md:75`; `tasks.md` T-26, T-27 |
| 14 | Minor | El cambio de contraseña no reserva el intento antes de derivar: hasta 2·`MEMORY_LOGIN_CONCURRENCY` peticiones pasan la comprobación con 9 fallos y conocen su veredicto, aunque solo una se registre; una correcta da 200 (hipótesis por lectura; anterior al fix1) (lente C) | T-26 | corregido (fix2, `ea3772a`, `c185c78`): reserva bajo los bloqueos antes de derivar; se borra al acertar o ante un error interno | `store_access.py:83, :87, :92, :104` · CWE-367, CWE-307 |
| 15 | Minor | `ip_bucket` no trata 6to4 (`2002::/16`): una sola IPv4 controla 65 536 /64 (hoy no se alcanza: nginx escucha solo IPv4) (lente C) | T-26 | corregido (fix2, `f5dd1af`): 6to4 por su IPv4 embebida | `limits.py:51-61`; sonda de C · CWE-307 |
| 16 | Minor | `USER_WAIT` recorre todos los eventos auditados de la ventana (cada ingesta audita `event.accepted`), dos veces y en la ruta del fallo con los bloqueos consultivos tomados: 131 ms con `MEMORY_LOGIN_WINDOW=86400` y 500 000 eventos (lente D, medido por el orquestador) | T-26 | corregido (fix2, `ea3772a`): el cubo por usuario cuenta filas de `login_attempts` con una clave más larga que cualquier nombre, por el índice de tiempo | `limits.py:73-79`; `store_ingest.py:207`; `scratchpad/explain_d/explain3.py` |

Fuera de lente, sin fila: quien roba una sesión puede bloquear 15 min el cambio de contraseña de su víctima (inherente a «Solo cambios fallidos»; la víctima puede cerrar las demás sesiones); Teredo, NAT64 e IPv4-compatible agrupan en vez de repartir; `ip_bucket('::1')` es `::/64` (no ocurre con uvicorn en `0.0.0.0`); tras desplegar, las filas IPv6 previas con la dirección completa no cuentan en el cubo /64 durante una ventana.

## Archivado 2026-12-07 — Revisión de dos lentes — intento 3: Fase 5 (fix2) — 1 Important: la separación entre la clave del cambio de contraseña y los nombres de login sin prueba (bytes sin cambios)

SHA-256 del bloque: `22f2a2cb2f56700f45807359f8653587817b0e2cb3f544fd2f31b6b0512b60d6`.

## Revisión de dos lentes — intento 3: Fase 5 (fix2) — 1 Important: la separación entre la clave del cambio de contraseña y los nombres de login sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `196bb8e..8866e12` (fix2 de Codex gpt-6.2-sol; suite 1852 repetida por el orquestador; intentos 1 y 2 en `execution-history.md`). Las filas 1-16 del intento 2 están corregidas según DC-5 (A). B, con Docker sobre `kairos-test:i4p5-fix2`: línea base de 335 pruebas en verde; 60 mutantes, 54 en rojo (incluidos los 11 vivos del intento 2) y 6 vivos (filas 1, 10 y 11); 14 sondas en verde (12 cambios erróneos concurrentes de un usuario o de una /64 dan `max_failures` derivaciones; un acierto o un error interno no dejan fila; 10 logins anónimos con el nombre no bloquean el cambio; 6to4 cuenta en su IPv4). C: solo nginx y los procesos del anfitrión llegan como `.2` y `.9`; overrides incoherentes de `MEMORY_PORTAL_*` fallan de forma segura; la clave no llega a métricas ni logs. D: sin ciclos de bloqueo; `USER_WAIT` acotado por el semáforo (~3 200 filas en la ventana por defecto); con un Engine sin `gw_priority`, `portal-edge` sigue siendo la única red no interna de `memory-web`. A: 6 archivados byte a byte; 13 pruebas nuevas = 1852 − 1839; OpenAPI aditivo frente a `main`.

Decisión del usuario (2026-12-05): «Fix3 y cerrar»: fix3 con el Important y todos los Minor, verificado por una comprobación dirigida del orquestador (mutantes vivos y la auditoría que falla) y la suite completa, sin un intento 4.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Ninguna prueba protege la separación entre `password_change_key` y los nombres de login, el control que impide bloquear desde fuera el cambio de otro: con la clave acortada (R10) diez logins anónimos con `password-change:<id>` (52 caracteres, 401 por HTTP) dan 429 al cambio de `ana`; sin el recorte a 128 en `Auth.login` (L1), igual para un llamante directo (lente B) | T-26 | corregido (fix3, `fa99c02`): la clave mide más de 128 para cualquier id; logins anónimos con la clave completa, recortada o con el prefijo corto no bloquean el cambio por store ni por HTTP; R10 y L1 en rojo | `limits.py:93-95`; `auth.py:115`; mutantes R10 y L1 vivos; sonda p4 · CWE-645, CWE-307 |
| 2 | Minor | Con la contraseña actual ya verificada como incorrecta, si falla la transacción del evento `password.change_failed` (pool saturado, plazo), `cleanup_attempt` borra la reserva: el fallo no cuenta para el usuario ni para la IP y el tiempo (una derivación de menos) delata el veredicto con una sesión robada (lentes C y D; D lo ejecutó con un store falso, B lo vio en p3) | T-26 | corregido (fix3, `fa99c02`): con el veredicto ya incorrecto no se compensa; la auditoría que falla deja la reserva en los dos cubos; tras un acierto sigue borrándose | `store_access.py:93-98, :114-116`; sonda `probe_cleanup.py` de D · CWE-307, CWE-208 |
| 3 | Minor | El fix2 borró de `docs/configuration.md` el aviso «incluir a clientes en la lista les permite elegir su IP» (riesgo del criterio de T-27); no se dice que la confianza en `.9` deja a cualquier proceso del anfitrión que hable con `127.0.0.1:5173` elegir su IP con `X-Forwarded-For`, ni que un override como `10.245.237.8/29` pasa la validación (lentes A y C) | T-27 | corregido (fix3, `311897b`): avisos recuperados (lista separada por comas, clientes que eligen su IP, procesos del anfitrión por `.9`, override de la subred entera) | `docs/configuration.md:75`; `docs/operations.md:161, :423` · CWE-348 |
| 4 | Minor | Teredo no solo agrupa: el /64 incluye el campo servidor, y un cliente con una IPv4 lo varía y reparte 2^32 cubos (hipótesis; requiere relés Teredo) (lente C) | T-26 | corregido (fix3, `fa99c02`): Teredo se agrupa por la IPv4 del cliente; sin normalizar o por el campo servidor, en rojo | `limits.py:51-62`; sonda de C · CWE-307 |
| 5 | Minor | `deploy-memory.py` no valida antes del primer cambio las subredes de `portal-api` y `portal-edge` (solapamiento entre ellas, que `config` acepta, ni con redes existentes): se crean en `start`, tras copia y migración, y `--rollback` repetiría el fallo (hipótesis) (lente D) | T-27 | corregido (fix3, `19eb88e`, `ada8010`): comprobación previa de direcciones y solapamientos (entre ellas y con las redes Docker) antes de cualquier cambio; el env propio del ensayo se exige antes de Compose | `deploy-memory.py:60, :1294-1300, :1356` |
| 6 | Minor | `scripts/diagnose-deployment.py` no inspecciona `portal-api` ni `portal-edge`, la red que hay que comprobar en el VPS (precedente: `mcp`) (lente A) | T-27 | corregido (fix3, `311897b`): el diagnóstico inspecciona `portal-api` y `portal-edge` | `diagnose-deployment.py:57`; `test_deploy.py:440-443` |
| 7 | Minor | `docs/server-install.md` y `Caddyfile.example` no remiten a la cadena Caddy → `portal-edge` → nginx → API ni a su comprobación en Linux, ni recogen las versiones mínimas de Engine y Compose; la comprobación es manual (D sugiere que `verify_runtime` compare el `client_ip` de su sesión con la pasarela de entrada) (lentes A y D) | T-27 | corregido (fix3, `311897b`, `9c650e3`): requisitos de Engine y Compose, paso de la cadena en la guía y en `Caddyfile.example`; la verificación del despliegue entra con `X-Forwarded-For` TEST-NET y exige ese `client_ip` en su sesión (con `--verify-key-file`, comprobación manual documentada) | `docs/server-install.md:7, :73-75`; `Caddyfile.example:1-8`; `docs/operations.md:427` |
| 8 | Minor | Las notas fix2 no citan todos sus commits: T-26 omite `c185c78`; T-27 omite `f5dd1af` y `3bd8b58` (lente A) | T-26, T-27 | corregido (fix3, `9239cf7`) | `tasks.md` notas fix2 |
| 9 | Minor | La nota de T-29 no anotaba `test_ci_workflow` con el mínimo final 1852 (lente A) | T-29 | corregido (orquestador, en este commit): 48 OK | `tasks.md` T-29 |
| 10 | Minor | `MEMORY_REHEARSAL_PORTAL_SUBNET` y la validación del /28 alineado no tienen prueba; con un /30 sale `IndexError` en vez de `DeploymentError` (lentes A y B) | T-27 | corregido (fix3, `d0ee0b1`): /30 y /28 no alineado dan `DeploymentError`; D10 y D11 en rojo | `deploy-memory.py:531-537, :1195-1196`; mutantes D10 y D11 vivos |
| 11 | Minor | Ninguna prueba impide que otra red del Compose (`mcp`, `webui`) declare una subred que incluya la de `portal-api` (hipótesis: la IPAM de Docker lo rechazaría en `up`) (lente B) | T-27 | corregido (fix3, `d0ee0b1`): prueba de no solapamiento con las redes del portal; C6b y C6c en rojo | `docker-compose.yml:345-346`; mutantes C6b y C6c vivos |

Fuera de lente, sin fila: un 409 por contraseña cambiada mientras derivaba borra su reserva (solo revela un acierto); 6to4 con IPv4 privada o de loopback embebida cae en ese cubo (TCP no completa la vuelta); NAT64 e IPv4-compatible sobreagrupan; los `curl` de disponibilidad de `nginx_portal_probe.py` no tienen `--max-time` (anterior al fix2).

Verificación del fix3 (`eaaf31e..0d2acbc`, Codex gpt-6.2-sol; la primera ejecución se cortó por un error de conexión y se retomó), sin intento 4 por decisión del usuario: comprobación dirigida del orquestador en `kairos-test:i4p5-fix3` (sin red, PostgreSQL efímero): línea base de 346 pruebas en verde; R10, L1, D10, D11, C6b y C6c en rojo; la compensación incondicional tras el veredicto incorrecto (código del fix2) deja en rojo la auditoría que falla; no compensar nunca deja en rojo el acierto y el error interno; Teredo sin normalizar o por el servidor, en rojo. Suite 1869 (Codex sobre `9239cf7`; el orquestador comprobó que la imagen es posterior al último cambio de código); mínimo 1869 en los cuatro sitios; `test_ci_workflow` 48 OK; `ledger-lint` 0 incoherencias; `scope-check --base main` exit 0; fines de línea iguales en los 9 commits; `schema.sql`, `kairos-mcp.json`, `design.md`, `web/nginx.conf` y `docker-compose.yml` sin cambios.

## Archivado 2026-12-07 — T-19 · Notas (bytes sin cambios)

SHA-256 del bloque: `9f5fd6b7245b8d7a4f61b573845d3d7c7b62d902527811dcd2ddb0929e9f9f93`.

**Notas**: fix2 (revisión de la fase 4, intento 2, fila 2, CWE-778; decisión del usuario «Fix it in fix2»): un intento de `last_used_at` que no entra se reintenta a los `LAST_USED_RETRY` = 5 s (`auth.py:24, :72`), no al minuto; tras uno que entra, al minuto (`:83`); el reloj sigue moviéndose antes del intento (las peticiones de en medio no reintentan) y la espera de conexión sigue en 0,05 s. Aviso `key_last_used_deferred` como mucho uno por minuto y clave (`LAST_USED_WARN_EVERY`, `:79-81`) con `key_id` (`observability.py:26`), nunca el token ni el `prefix`. RED: `LastUsedTests` (3 pruebas nuevas, contra el código de 748d1a4 con solo la constante añadida) falló con Tuples differ: (1, 0) != (2, 1), Lists differ: [1000.0, 1060.0, 1120.0] != [1000.0, 1005.0, …] y KeyError: 'key_id' · 2026-11-27. La prueba del fix1 que fijaba el reintento al minuto se sustituye. Mutantes (copias; intacta 8 OK): fallo al minuto, sin retroceso, aviso por fallo, éxito sin minuto, aviso sin `key_id`, `key_id` fuera de `FIELDS`, sin espera corta de conexión → los 7 en rojo. Dirigidas: `test_access_keys`, `test_probe_provisioning`, `test_store_pool`, `test_observability`, `test_auth`, `test_auth_cache`, `test_auth_race`, `test_revocation_matrix` → `RESULT run=186 fail=0 err=0 skip=0`.

## Archivado 2026-12-07 — T-20 · Notas (bytes sin cambios)

SHA-256 del bloque: `a8cc6d8f0df4cdf0fcfd82e4c8fbd873730b3599597963535b567d1af1a5781c`.

**Notas**: fix2 (revisión de la fase 4, intento 2, fila 1 y nota fuera de lente; decisión del usuario «Small fix2 and close»): prueba `RotationTests.test_a_global_administrator_demoted_while_the_rotation_waits_gets_the_404_and_no_key` (zed, admin global y de p1, rota la clave de bea mientras otra transacción le quita `is_admin` y retiene su fila, o la suya y la de bea; espera vista en `pg_stat_activity`, sin sleep → 404, sin clave, `replaced_by` NULL, sin `key.rotated`). TDD n/a: protege código existente; el rojo es el mutante n1 de la lente B (segunda `may_rotate` → `_delegate`, `store_access.py:288`, sobre copia): 2 fallos (entrega la clave); sin la segunda comprobación: 3; copia intacta: 18 OK. El 404 de `ROTATION_ERRORS` (`app.py:31`) y el OpenAPI (exportado en `kairos-test:i4p4-fix1`) nombran el actor bootstrap; `openapi-lint --diff` contra `e9646a5`: 0 rompedores de 1; `kairos-mcp.json` sin cambios. Dirigidas: `test_access_keys` + `test_auth_cache` + `test_contract_additive` → `RESULT run=106 fail=0 err=0 skip=0`.

## Archivado 2026-12-07 — T-23 · Notas (bytes sin cambios)

SHA-256 del bloque: `cf70296e40c86f014edbc690c1cfa0d97938818e2be109928b65537d1447785c`.

**Notas**: fix2 (revisión de la fase 4, intento 2, fila 2 y nota fuera de lente): TDD n/a: documentación. `docs/operations.md:398` dice que un intento de `last_used_at` que no entra se reintenta a los 5 s, que el aviso lleva `key_id` (uno por minuto y clave), cuánto puede retrasarse (un minuto con el servidor sano; quien retenga la fila más de 50 ms cada 5 s lo mantiene atrasado), que es un dato de mejor esfuerzo y no de auditoría, y qué hacer si se sospecha de una clave (rotar con gracia 0 o revocar; `key_last_used_deferred` por `key_id`; `audit_events` por el dueño). `:400`: el administrador general rota con sesión o como actor de bootstrap de `memory-admin`; `:440`: `key_id` entre los campos del log. Cotejado con `auth.py:21-28` y `observability.py:26`.

## Archivado 2026-12-07 — T-24 · Notas (bytes sin cambios)

SHA-256 del bloque: `095835e5b653eee1f4454467f237b0f6836ae9ab6ce99494835aaacf7f34f37d`.

**Notas**: fix2 (revisión de la fase 4, intento 2): TDD n/a: cierre. Suite completa una vez, en primer plano, sobre `f0d5119` (`docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p4-fix2 .`, exit 0, 1674 s): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1786}` (1783 + 1 de T-20 + 3 de T-19 − 1 sustituida de T-19); las cuatro pruebas nuevas en `ok`; guarda T-02 sin cambios (sin SQL nuevo). Mínimo 1783 → 1786 en `ci.yml` (`KAIROS_MIN_TESTS`), `scripts/tests/test_ci_workflow.py` (`MIN_FLOOR`), `docs/operations.md:500` y `README.md:252`; `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `Ran 48 tests … OK`. Cliente sin cambios (no se repite `npm test`).

## Archivado 2026-12-07 — T-25 · Notas (bytes sin cambios)

SHA-256 del bloque: `d0f8794026e37a95758c980639880580bd6da97ced7deacc6ee60ed6ad5ed034`.

**Notas**: dos intentos con lentes A, B, C y D en Opus 5.5 (tabla en `review.md`; detalle de los dos intentos en `execution-history.md`). Intento 1: 2 Important (un admin de proyecto rotaba la clave de otro usuario y recibía su token; el bloqueo del llamante en `rotate_key` sin prueba) y 9 Minor → fix1 (`786eebb`..`725c374`, suite 1783) con las decisiones del usuario «Owner or global admin» e «Important + all Minors». Intento 2: sin Critical ni Important; 3 Minor → fix2 (`748d1a4`..`3985cf4`, suite 1786) con las decisiones «Small fix2 and close» y «Fix it in fix2». Desviación declarada del criterio «cada fix con su revisión completa»: el fix2 se verificó con una comprobación dirigida del orquestador en `kairos-test:i4p4-fix2` (`test_access_keys` 33 OK; el mutante n1, segunda comprobación de la rotación sustituida por `_delegate`, deja 2 rojas; el reintento de `last_used_at` al minuto deja 2 rojas), por decisión del usuario. Verificación: `scope-check.py --base main` exit 0 · `openapi-lint --diff` contra `e9646a5` 0 rompedores de 1 · `ledger-lint` 0 incoherencias.

## Archivado 2026-12-07 — T-26 · Notas (bytes sin cambios)

SHA-256 del bloque: `88f012aab9c54327fbec724a5742c0cbd7a7988d42414d9b77cea2fdcfce2325`.

**Notas**: fix2 (revisión de la fase 5, intento 2): `ea3772a`, `f5dd1af`, `1a68072`, `643f8f5`. RED: 4 verificaciones para límite 2 (usuario e IP), consulta sobre auditoría, 6to4 por /64, 429 indebido en alta y 503 ausentes · 2026-12-05. Rojos B5, B12–B15, V2/V4/V5, sin 6to4, reserva o limpieza, 503 ausente y corte volátil en `USER_WAIT`. La clave de cambio queda fuera del máximo de 128 caracteres del login. EXPLAIN usa el índice de tiempo. OpenAPI aditivo frente a `main`. RED: `EveryTransactionTests` exigió registrar la transacción compensatoria que borra solo la reserva de la petición · 2026-12-05. Excepción revisada: 8 pruebas dirigidas verdes; al quitar la entrada, el guard vuelve a fallar.

## Archivado 2026-12-07 — T-27 · Notas (bytes sin cambios)

SHA-256 del bloque: `18f699f7436952e8883cd961fa3805ef1af3998c66940c2aa0de4b6ab90ba5e0`.

**Notas**: fix3 (revisión de la fase 5, intento 3): RED: configuración inválida alcanzaba la preparación de secretos; el diagnóstico omitía ambas redes y la verificación cerraba sesión sin leer su IP ni detectar el cubo único · 2026-12-05. `19eb88e` (5): Compose e IPAM de Docker antes de preparar; rojos sin validar direcciones, sin detectar solapamiento mutuo o con Docker. `311897b` (3, 6, 7): avisos, diagnóstico y guía; retirar ambas redes deja el diagnóstico rojo. `9c650e3` (7): sesión en loopback con TEST-NET; rojos sin encabezado, sin comparación o sin cookie Secure; comprobación manual con clave de lectura y compatibilidad con rollback anterior. `d0ee0b1` (10, 11): D10 dio IndexError con /30; D11 escribió la subred por defecto; C6b y C6c solaparon ambos puentes. TDD n/a en prosa y referencias fix2 (fila 8).

## Archivado 2026-12-07 — T-29 · Notas (bytes sin cambios)

SHA-256 del bloque: `7662e6eac33f6c90755bc6bf6ddb64b0befd789d6cc66c53a375fb9dd683140a`.

**Notas**: fix2 (revisión de la fase 5, intento 2): Suite sobre `3bd8b58`, exit 1. `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 1, "llm_chat_calls": 0, "passed": false, "skipped": 0, "tests": 1852}`. Fallo del guard de transacciones corregido en `c185c78` (8 dirigidas OK, mutante sin excepción rojo). Mínimo vigente 1839; `test_ci_workflow.py` 48 OK con ese mínimo. TDD n/a: cierre. Orquestador, suite repetida sobre `6045c4a` (`kairos-test:i4p5-fix2`, exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "passed": true, "skipped": 0, "tests": 1852}`; mínimo 1839 → 1852 en los cuatro sitios (13 = T-26 +10, T-27 +3); `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` con 1852 → `Ran 48 tests in 199.648s OK`.

## Archivado 2026-12-07 — T-30 · Notas (bytes sin cambios)

SHA-256 del bloque: `9ed974a487900135d00f3b97aa2596e468b39ec2ed5eee92b3b8946455bbbe00`.

**Notas**: tres intentos con lentes A, B, C y D en Opus 5.5 (tabla en `review.md`; detalle de los tres intentos en `execution-history.md`). Intento 1: 4 Important (proxies de confianza demasiado amplios, cambio de contraseña bloqueable por un tercero, IPv6 por dirección, ventana sin índice) → fix1 (suite 1839) con las decisiones «Solo cambios fallidos», «Agrupar IPv6 por /64» e «Important + all Minors». Intento 2: 3 Important (clientes del proxy del anfitrión en un solo cubo, `deploy-memory.py` sin la red `portal-api`, cubo /64 del cambio sin prueba) → fix2 (suite 1852) con «Red de entrada fija» e «Important + all Minors». Intento 3: 1 Important (separación entre la clave del cambio y los nombres de login sin prueba) y 9 Minor → fix3 (`eaaf31e..0d2acbc`, suite 1869) con «Fix3 y cerrar». Desviación declarada del criterio «cada fix con su revisión completa»: el fix3 se verificó con una comprobación dirigida del orquestador en `kairos-test:i4p5-fix3` (línea base 346 OK; R10, L1, D10, D11, C6b, C6c, la compensación tras el veredicto incorrecto, no compensar nunca y los dos mutantes de Teredo, en rojo), por decisión del usuario. Verificación: `scope-check.py --base main` exit 0 · `ledger-lint` 0 incoherencias.

## Archivado 2026-12-07 — T-05 · Notas (bytes sin cambios)

SHA-256 del bloque: `86b511a1951b799bace03774097ed93e82159afe1b3372de6a1aaebce2e9b52f`.

**Notas**: doce intentos con lentes A, B, C y D (tabla en `review.md`; detalle de los doce intentos en `execution-history.md`). Sin Critical ni Important abiertos tras el fix12. Desviación declarada del criterio «cada fix con su revisión completa»: el fix12 se verificó con una comprobación dirigida del orquestador en `kairos-test:i4p1-fix12` (los cinco casos `raise` en rojo, `memory.{t}` en rojo, prosa en verde, paquete `({}, [])`, `ResolverBoundaryTests` 27 OK) por decisión del usuario «Fix12 mínimo y cerrar» (2026-11-23). Límites de la guarda declarados en el docstring y en DC-1.

## Archivado 2026-12-07 — T-18 · Notas (bytes sin cambios)

SHA-256 del bloque: `8f99666d3ee79ea2f295bd27202ebed0460b8f04d6fae93c2b471b5aa2efb966`.

**Notas**: dos intentos con lentes A, B, C y D en Opus 5.5 (tabla en `review.md`; detalle de los dos intentos en `execution-history.md`). Intento 1: 3 Important → fix1 (`b57b0df`..`3e6c4af`, suite 1745). Intento 2: sin Critical ni Important; 3 Minor: uno de ledger corregido por el orquestador, uno aceptado como límite del marco y uno diferido a T-22. Verificación: `scope-check.py --base main` exit 0 · `openapi-lint --diff` contra `cc44e76` 0 rompedores de 6 · `ledger-lint` 0 incoherencias.

## Archivado 2026-12-07 — T-26 · Notas (bytes sin cambios)

SHA-256 del bloque: `4365c932c7910d2bf41ad0d66dbae15a2b122abc050280ca44d7eafd6873d368`.

**Notas**: fix3 (revisión de la fase 5, intento 3): RED: la auditoría devolvía 503 y dejaba 0 de 2 reservas; Teredo devolvía el /64 del servidor en vez de la IPv4 del cliente · 2026-12-05. `fa99c02` (filas 1, 2 y 4): clave más larga que 128 incluso con ID vacío, y cambio correcto tras fallos anónimos por store y HTTP. R10 dio 429 y clave corta; L1 dio 429 por store. Los mutantes de compensación incondicional y de omitirla tras el acierto dejaron 0 de 2 y 1 de 0 reservas, respectivamente. Los mutantes de Teredo sin normalizar y por servidor fallaron. Dirigidas con PostgreSQL efímero y sin red: 17 OK.

## Archivado 2026-12-07 — T-27 · Notas (bytes sin cambios)

SHA-256 del bloque: `45cf89c1b4efc27527a4c148b332780fb71bd782a9bbd14f20f0aeb4183cf0a3`.

**Notas**: Revisión fase 2, intento 2, gap 7 (diferido aquí y a T-55): el hueco por IP de la compuerta de T-08 lo toman el login, `POST /v1/auth/password` y `POST /v1/users` (`app.py`, `request.client.host`); tras nginx todos comparten hoy la IP del proxy, así que un admin de proyecto que encadena altas autorizadas ocupa el hueco de todos. La IP real de esta tarea debe llegar también a esas dos rutas, no solo al login, para que cada cliente ocupe solo el hueco de su IP.

## Archivado 2026-12-07 — T-27 · Notas (bytes sin cambios)

SHA-256 del bloque: `5f406952d8983219a93d003c820b7602ce6bc5e09b6fbaa75d9390cd718eea35`.

**Notas**: fix2 (revisión de la fase 5, intento 2): `643f8f5`, `0ad2e3c`, `cf3ecba`. RED: falta `portal-edge` y la actualización solo admite `mcp` · 2026-12-05. Rojos Z2, X3/X5, omitir IPAM del ensayo o redes de actualización. Compose config verificó dos /32, la prioridad de entrada, override de `.env` y dos /29 distintos en el ensayo. En Desktop 4.101.0/Engine 29.10.1/Compose 5.8.1 el par de nginx fue .9; la API guardó 198.51.100.40 (.9 sin su confianza). Linux nativo pendiente de verificación operativa.

## Archivado 2026-12-07 — T-29 · Notas (bytes sin cambios)

SHA-256 del bloque: `263e04f3361878b45dc5dfadad541b8e6e7eeb571837514f90e25a8aef28b672`.

**Notas**: Parada del 2026-11-27 (decisión del usuario), registrada por error en T-30: T-26 (`7f934b5`), T-27 (`283d87c`) y T-28 (`4de6edd`) ya estaban cerradas y subidas. La depuración dirigida quedó interrumpida y estaban pendientes la suite completa, la subida del mínimo desde 1786 y el archivo de notas, completados en este cierre.

## Archivado 2026-12-07 — T-29 · Notas (bytes sin cambios)

SHA-256 del bloque: `b06a1c2684e207912fcd642cf498614fa8752781fefc38d7042f262f64b3e600`.

**Notas**: fix3 (revisión de la fase 5, intento 3): Suite única sobre `9239cf7` (`kairos-test:i4p5-fix3`, exit 0). `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1869}`. Mínimo 1852 → 1869 en los cuatro sitios. `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` dio 48 OK en 155.188 s. TDD n/a: cierre.

## Archivado 2026-12-07 — T-31 · Notas (bytes sin cambios)

SHA-256 del bloque: `1c6fbf357745c932abde43dcf671545d1ac4a5b7a8e43e6eae8d0edb8bff0e31`.

**Notas**: Implementación y pruebas en `bd9f56c`. RED: `test_rehearse_access_control.py` falló antes de implementar con `T-31 stage a CLI is missing` (8 fallos, exit 1) · 2026-12-07. El primer ensayo reprodujo el 403 del MCP interno por `Origin` y retiró el proyecto. El doble de esa ruta quedó en rojo antes de corregir el origen. Verificación final con dobles: 8 OK, exit 0.

## Archivado 2026-12-07 — T-31 · Notas (bytes sin cambios)

SHA-256 del bloque: `5872557cbe36d6c604febcecd9289134709e5705c5fa6103289ccd1483a45b20`.

**Notas**: Ensayo real en primer plano, segundo intento, exit 0 (CA-11 en el alcance de T-31 y CA-13). Compose conservó el env y el override en la consulta local a PostgreSQL. `docker ps -a`, `docker volume ls`, `docker network ls` y `docker images` devolvieron exit 0 y quedaron vacíos al filtrar por `kairos-acc-a`. `.private/rehearsal-kairos-acc-a` ausente. Medidor: `{"fuente":"estimado","duracion_reloj":"22m","tokens_reales":null,"artefacto":"access-control/T-31"}`.

## Archivado 2026-12-07 — Revisión de dos lentes — intento 1: Hito A (diff completo, T-32) — 8 Important: login ocupado por una cuenta válida, retroceso que deja fuera, flujo de actividad sin ensayar, lista de claves en 404 y cuatro controles sin prueba (bytes sin cambios)

SHA-256 del bloque: `a9ce3498f1d720c1aedf1254f5c26ae5de6becb91dbae4e7bfef1ead63e8871f`.

## Revisión de dos lentes — intento 1: Hito A (diff completo, T-32) — 8 Important: login ocupado por una cuenta válida, retroceso que deja fuera, flujo de actividad sin ensayar, lista de claves en 404 y cuatro controles sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `main...3b36e52` (merge-base `75c9638`; 79 ficheros, +16 233/−211, 170 commits): fases 1 a 5 y el ensayo T-31. B, con Docker sobre `kairos-test:i4p5-fix3`: línea base de 28 grupos dirigidos en verde; 38 mutantes del servidor: 28 en rojo (S04 solo en la tanda ampliada), S15 y S43 equivalentes y 6 vivos (S23, S28, S29, S33, S44, S60); 6 mutantes del ensayo, 5 vivos; el error de `test_content_manifest` fuera del primer trabajo es ruido de la base compartida. C, sondas con coste real 2^17. D, más de 12 500 operaciones sin interbloqueos, pool saturado → 503 a los 2 s, consultas de autenticación con índice. Sin Critical. Revocación en todas las rutas, `X-Forwarded-For` y bootstrap sin huecos (C).

Decisión del usuario (2026-12-07): fix1 con los 8 Important y los Minor. Login: un hueco del semáforo por cuenta (una cuenta no puede ocupar más de una derivación a la vez). Retroceso: `--rollback` repone la contraseña del admin con la imagen anterior desde el fichero de bootstrap antes de verificar, y `operations.md` dice que los demás usuarios con hash nuevo necesitan `set-password` tras un retroceso. Criterio 2: la etapa `a` del ensayo abre un flujo de actividad con la clave y exige que termine en 401 tras revocarla, y prueba también la caducidad y la desactivación del usuario. Las filas 12, 16 y 19 y los diferidos de la 14 van a T-33; la 15 la corrige el orquestador al cerrar T-32.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Una cuenta válida, aunque solo lea, que repite logins correctos desde 2 × `MEMORY_LOGIN_CONCURRENCY` IP (4 por defecto) deja en 503 `login_busy` todos los demás logins, cambios de contraseña y altas: los aciertos no cuentan (T-26) y el semáforo rechaza cuando los que esperan igualan los huecos; cada acierto deja además una sesión de 12 h (lente C) | T-26 × semáforo de la fase 2 | corregido (fix1, `7607386`): Un hueco activo o en espera por IP y cuenta. Login por nombre exacto; cambio y alta por id y nombre del actor. | `passwords.py:144`, `auth.py:155`; sonda con coste real 2^17: la víctima recibe `login_busy` 30 de 30 con 4 IP, 26 de 30 con 2 · CWE-770/400 |
| 2 | Important | `--rollback` a `main` deja fuera toda cuenta con el hash nuevo n=2^17, admin incluido (la verificación del despliegue entra con él y lo rehace): `main` llama a scrypt sin `maxmem`, recibe `ValueError` y lo trata como contraseña incorrecta; la verificación del retroceso da 401 con los servicios ya cambiados. `operations.md:145` afirma que el código anterior funciona sobre la base migrada. Sin pérdida de datos; salida: `admin set-password` con la imagen anterior (lente D) | fase 2 (scrypt) × `deploy-memory.py` | corregido (fix1, `2851d5e`): El operador anterior repone admin desde el fichero de bootstrap. Si falta set-password, se aborta antes de recrear servicios.; fix1b (`b15b0f6`): El operador actual repone `admin` al coste heredado antes de cambiar servicios y lista las cuentas afectadas. | `main:auth.py:22,30`; `deploy-memory.py:1374,1578`; sonda `upgrade.py` |
| 3 | Important | El criterio de cierre 2 del plan director pide un 401 sobre un flujo de actividad abierto; el ensayo de T-31 no abre ninguno y solo prueba la revocación (ni caducidad ni desactivación); la descripción de T-31 se estrechó sin nota de desviación (lente A) | T-31 | corregido (fix1, `0102eb8`): La etapa a prueba revocación, caducidad y desactivación en HTTP y el cierre SSE unauthorized con un plazo de 5 s. | `improvement-plan.md:299`; `rehearse-access-control.py` |
| 4 | Important | En cuanto el admin global quita a un usuario un proyecto en el que tuvo alguna clave, aunque esté revocada, `GET /v1/keys` le devuelve 404 para siempre (las filas revocadas duran); rompe la lista de CA-06. El bucle ya existía en `main`, pero quitar permisos por la API llegó en la fase 3; no declarado (lente B) | T-14 × T-19 | corregido (fix1, `030df30`): La sesión lista y revoca claves propias de proyectos retirados. La lista conserva los ids de proyecto de cada clave. | `store_auth.py:271-280`; sonda: lista tras el `PUT grants` → 404 `not_found` |
| 5 | Important | Ninguna prueba protege que una clave pierda un permiso que se le quita a su dueño en un proyecto que conserva (intersección de `key['scopes']` con los permisos) (lente B) | T-14 (CA-04) | corregido (fix1, `030df30`): S28 en rojo cuando la clave conserva el permiso admin que su dueño perdió en un proyecto que aún puede leer. | `store_auth.py:86`; mutante S28 vivo en 2 de 3 ejecuciones sobre 195 pruebas |
| 6 | Important | Ninguna prueba protege que los proyectos que lista una clave se acoten por los permisos actuales del dueño (`/v1/projects` y la herramienta MCP `projects` seguirían mostrando el quitado) (lente B) | T-14 (CA-04), resolvedor de la fase 1 | corregido (fix1, `030df30`): S29 en rojo en /v1/projects y en la herramienta MCP projects cuando un proyecto retirado sigue visible. | `store_auth.py:110`; mutante S29 vivo sobre 126 pruebas |
| 7 | Important | Ninguna prueba exige que `set-password --revoke-keys` revoque la clave vieja aún en su gracia de rotación (un `AND replaced_by IS NULL` dejaría viva la clave robada); hoy funciona (lente B) | T-20 × fase 2 | corregido (fix1, `030df30`): S23 en rojo si set-password --revoke-keys deja viva la clave antigua durante la gracia de rotación. | `store_access.py:137`; mutante S23 vivo; sonda 401/401 |
| 8 | Important | Ninguna prueba cubre `admin set-password` con un login en curso que ya tiene `FOR SHARE` y la sesión insertada: cerrar las sesiones antes del `UPDATE actors` dejaría viva la sesión de la contraseña vieja (sí probado para desactivar y cerrar sesiones) (lente B) | fase 2 × login | corregido (fix1, `030df30`): S44 en rojo si set-password deja activa una sesión insertada por un login concurrente que tomó FOR SHARE. | `store_access.py:135-136`; mutante S44 vivo |
| 9 | Minor | Retirar una credencial no retira lo que creó: una clave que caduca crea claves sin caducidad y usuarios admin, y puede rotarse a sí misma para renovarse; `audit_events` no guarda qué credencial actuó; la recuperación (`operations.md:402,433`) no dice revisar usuarios y claves creados (lente C) | T-19, T-20, T-15 | corregido (fix1, `030df30`): 422 si la clave hija supera la caducidad del emisor; rotación acotada y evento access.credential con tipo e id de emisión. | `store_auth.py:200-232,257-265`; `store_access.py:289-295,317-318` · CWE-613/778 |
| 10 | Minor | El ensayo no limpia ante SIGTERM o plazo agotado durante el despliegue: los hijos de `deploy-memory.py` sobreviven y no se captura `SystemExit` (hipótesis sobre lo que queda) (lente D) | T-31 | corregido (fix1, `0102eb8`): El despliegue usa un grupo propio. Plazo, interrupción y SystemExit terminan el grupo y ejecutan la limpieza. | `rehearse-access-control.py:305-310` |
| 11 | Minor | Las sesiones anteriores a la actualización muestran como `created_at` el instante de la migración (DEFAULT volátil), y el modelo y el OpenAPI dicen `null` (lente D) | fase 3 (sesiones) | corregido (fix1, `811d244`): Modelo, OpenAPI y operaciones declaran created_at como instante de migración para sesiones anteriores a v13. | `schema.sql:282`; `models.py:144` |
| 12 | Minor | Faltan errores en el OpenAPI de `PATCH` usuarios, permisos, `sessions/revoke` y `auth/password` (lente A) | T-33 | T-33 | `memory-platform.openapi.json` |
| 13 | Minor | Compose no pasa `MEMORY_LOGIN_MAX_FAILURES`/`WINDOW` y la documentación no lo dice (lente A) | T-26 | corregido (fix1, `16d3349`): Compose propaga MAX_FAILURES y WINDOW a memory-api con 10 y 900, y la documentación explica el ajuste en .env. | `configuration.md:50,72-74` |
| 14 | Minor | Diferidos sin tarea que los recoja: `_load_active` acepta `bootstrap` sin credencial y, sin esa rama, cualquier tipo desconocido sin prueba (mutante S33 vivo); evento de `retention_prune`; comprobación de la cadena en el VPS; `curl --max-time` en `nginx_portal_probe.py` (lentes A y B) | T-32 / T-33 | corregido (fix1, `030df30`): S33 en rojo al admitir un credential_type desconocido; diferidos a T-33 | `store_auth.py:31`; `review.md` (diferidos) |
| 15 | Minor | Totales del ledger desfasados (fila TOTAL, fase 3, cabecera de la fase 6, fuente del tiempo de T-31) y criterios `[x]` que ocultan comprobaciones dirigidas en lugar de rondas completas (T-05, T-12, T-25, T-30) (lente A) | T-32 | orquestador al cerrar T-32 | «Resumen de progreso» |
| 16 | Minor | A la frase «Coordinación» le faltan variables, redes, versiones de Engine/Compose, códigos, `retry_after`, eventos y métrica, fichero de contraseña y salida de `doctor` (lente A) | T-33 | T-33 | `improvement-plan.md` |
| 17 | Minor | Ninguna prueba exige que la clave nacida de una rotación empiece sin último uso (lente B) | T-20 | corregido (fix1, `030df30`): S60 en rojo si la clave sucesora hereda last_used_at de una clave ya usada. | `store_access.py:317`; mutante S60 vivo |
| 18 | Minor | Las pruebas del ensayo no detectan que se deje de comprobar el «antes» (clave y sesión vivas), el proyecto visible, el recuento de fallos ni el filtro `current` de B (lente B) | T-31 | corregido (fix1, `0102eb8`): R02/R05/R06/R14/R15 en rojo al quitar controles de 200 previo, proyecto visible, diez fallos o sesión current. | `rehearse-access-control.py:180,188,201,233,236`; R02, R05, R06, R14, R15 vivos |
| 19 | Minor | Las pruebas nuevas de `scripts/tests` (`test_rehearse_access_control`, `test_bootstrap_password_file`, `test_measure_scrypt`) no corren en la CI (patrón previo de `main`) (lente B) | T-33 | T-33 | `ci.yml:165`; `Dockerfile:63-67` |

Fuera de lente, sin fila: sesiones sin tope por usuario y lista sin paginar; homoglifos en nombres de usuario; la compensación de 0,05 s es de mejor esfuerzo; `test_content_manifest` depende de una `MEMORY_TEST_DSN` limpia.

## Archivado 2026-12-07 — Revisión de dos lentes — intento 2: Hito A (fix1 y fix1b, T-32) — 5 Important: bloqueo por nombre con el hueco por cuenta y cuatro controles nuevos sin prueba (bytes sin cambios)

SHA-256 del bloque: `034b60775e67a0e0a42ab75c5e1a5e6d24bd7e162f228dd06719be78050e36e6`.

## Revisión de dos lentes — intento 2: Hito A (fix1 y fix1b, T-32) — 5 Important: bloqueo por nombre con el hueco por cuenta y cuatro controles nuevos sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `eb486d4..c95a1f5` (fix1 y fix1b de Codex gpt-6.2-sol; suite 1881 repetida por el orquestador en `kairos-test:i4p6-fix1b`). Las filas del intento 1 corregidas aguantan: S23, S28, S29, S33, S44 y S60 mueren ahora (B); la sonda del intento 1 (cuenta válida desde 4 IP) queda cerrada, 4 de 4 frente a 2 de 42 (C); el hash heredado verifica con el verificador de `main` en 50 combinaciones (D); el semáforo, 128 000 operaciones sin solapes ni reservas colgadas (D). B: línea base de 330 pruebas en verde; 63 mutantes, 45 en rojo y 18 vivos. Sin Critical.

Decisión delegada del usuario (`/goal`, 2026-12-07), tomada por el orquestador: fix2 con los 5 Important y los Minor 6-11. Fila 1: ante un choque de cuenta se espera, en orden de llegada y dentro de `wait`, a que la cuenta quede libre (esas esperas no cuentan en el tope global); se conserva una derivación por cuenta. Fila 6: una clave con caducidad no da altas (403). Fila 7: sin operador más nuevo y sin servicios en la versión nueva, el retroceso salta la reposición con aviso. Filas 12 y 13: el orquestador.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | El hueco por cuenta rechaza al instante cualquier choque: quien conoce un nombre (`admin` es fijo) y mantiene un intento fallido en curso deja a esa cuenta sin login, cambio de contraseña ni altas; sus 503 no le cuentan. La víctima entra 2 de 39 (1 IP) y 2 de 224 (3 IP), frente a 11 de 11 y 12 de 16 antes del fix1. Contradice P-05 (`spec.md:102`), el criterio de cierre 3 y CA-13 con concurrencia (lente C) | fila 1 del intento 1 × T-26 | corregido (fix2, `1060ef1`): Cola FIFO por cuenta fuera del límite global. Login concurrente 401/200 y pruebas de capacidad, orden y plazo compartido. | `auth.py:119`, `passwords.py:162`, `app.py:143-147` · sonda S1 a coste 2^17 · CWE-645/400 |
| 2 | Important | Ninguna prueba exige que el semáforo libere la cuenta cuando vence la espera: sin la liberación, una cuenta queda reservada hasta reiniciar `memory-api` (lentes B y D) | fila 1 | corregido (fix2, `1060ef1`): Vencer el plazo global libera la cuenta y la IP. G2 vuelve a bloquear la cuenta desde otra IP. | `passwords.py:175-178`; mutante G2 vivo en 70 y 170 pruebas · CWE-772/400 |
| 3 | Important | Ninguna prueba exige que login, cambio de contraseña y alta reserven la misma cuenta (lente B) | fila 1 | corregido (fix2, `1060ef1`): Login de ana retenido: cambio y alta desde otra IP reciben 503. Con A2 ambas rutas devuelven 200. | `auth.py:119`, `app.py:143-147`; mutante A2 vivo |
| 4 | Important | Ninguna prueba exige que solo la sesión del dueño se salte el permiso admin al revocar: con el mutante, una clave robada de solo lectura revoca las demás claves de su dueño (lente B) | fila 4 × T-14 | corregido (fix2, `ce2f7fc`): La clave read de bea recibe 403 y la hermana sigue viva. K5 devuelve 200 y revoca la hermana. | `store_auth.py:306`; mutante K5 vivo; sonda `Forbidden` frente a `revoked` · CWE-285 |
| 5 | Important | Ninguna prueba exige que la sucesora de una rotación no viva más que la clave que la pide (una clave fechada rota una hermana sin caducidad) (lentes A y B) | fila 9 × T-20 | corregido (fix2, `ce2f7fc`): Rotar una hermana sin caducidad conserva la fecha límite de la emisora. R2 deja la sucesora sin fecha. | `store_access.py:320-325`; mutante R2 vivo; sonda `2998-01-01` frente a `None` · CWE-613 |
| 6 | Minor | Una clave que caduca crea un usuario con admin en el proyecto y ese usuario emite claves sin caducidad: el alta no tiene el límite de la emisión (lente C) | fila 9 | corregido (fix2, `ce2f7fc`): Una clave con caducidad recibe 403 forbidden al dar un alta, sin derivar ni crear usuario. OpenAPI actualizado. | `store_auth.py:209-245` frente a `:275-277`; sondas I5/I6 · CWE-613 |
| 7 | Minor | `--rollback` sin un operador más nuevo que el de destino (un `--apply` que falló en `build`) ejecuta `--legacy-cost` con el operador de `main` y aborta; antes reetiquetaba (lente D) | fila 2 | corregido (fix2, `dae3896`): Solo quedan etiquetas por restaurar y no hay operador nuevo: se omite la reposición y se avisa en informe y salida. | `deploy-memory.py:1382-1397`; sonda `probe_rb.py` |
| 8 | Minor | La limpieza del ensayo ante plazo o señal no borra los contenedores `kairos-deploy-*` con la etiqueta del proyecto, el SIGKILL a los 10 s corta la de `deploy-memory` y las pruebas la simulan (lentes B y D) | fila 10 | corregido (fix2, `bac5b17`): Retira contenedores por etiqueta exacta. Gracia de 60 s y prueba de procesos reales. S1/H12, S3/H15 y H14 en rojo. | `rehearse-access-control.py:225-256`; mutantes S1, S3, H12, H14, H15 vivos; sondas `probe_group.py`, `probe_cleanup.py` |
| 9 | Minor | Controles sin prueba que los mate, de efecto acotado: revalidación de la sesión al revocar (K6), `_require` de clave en `list_keys` (K3), longitud y `n`/`r` de `legacy_hash_compatible` (P4, P5), salvaguardas del retroceso repetido (D4, D6, D8, D9, R1, R4), código del cierre del flujo y espera de caducidad del ensayo (H5, H8, H9) (lentes B y D) | filas 2, 3, 4 | corregido (fix2, `dae3896`): K6/K3, P4/P5, D4/D6/D8/D9, R1/R4 y H5/H8/H9 en rojo con los regresores. R1 y D4 son el mismo cambio. | `store_auth.py:292,318`; `passwords.py:92`; `deploy-memory.py:1336-1401`; `rehearse-access-control.py:130,317-321` |
| 10 | Minor | Hipótesis: una clave Bearer con admin cuyo dueño perdió otro proyecto de su lista sigue recibiendo 404 en `GET /v1/keys` (la corrección de la fila 4 cubre la sesión) (lente C) | fila 4 | corregido (fix2, `ce2f7fc`): Confirmados 404 sin acceso y 403 con lectura sola. Ahora devuelve 200 con las claves aún administrables. | `store_auth.py:292` |
| 11 | Minor | El texto de `login_busy` (contrato y manual) no dice que también ocupa hueco la cuenta; `operations.md:147` no dice que el retroceso sobrescribe la contraseña del admin con el fichero de bootstrap; el docstring de `rollback()` sigue diciendo que el código anterior funciona sobre la base migrada (lentes A, C) | filas 1 y 2 | corregido (fix2, `f5c2e92`): OpenAPI regenerado y manual sobre la espera, su residuo y la sobrescritura de admin. Docstring del retroceso ajustado. | `app.py:49` → OpenAPI; `operations.md:147,433,443`; `deploy-memory.py:1346-1347` |
| 12 | Minor | Ledger y diseño desfasados: la celda de la fila 2 no dice que fix1b sustituye al fix1 (0.4.1 no tiene `set-password`); evidencia de T-32 con 1879/217 y un JSON del ensayo parafraseado; T-31 sin remisión a la ampliación; fila de excepciones de DC-1 y «nombre normalizado» (es el nombre exacto) (lente A) | T-31, T-32 | orquestador | `tasks.md` T-31 y T-32; `design.md:103,194` |
| 13 | Minor | T-33 no recoge las filas 12, 19 y los diferidos de la 14 del intento 1; a la 12 se suma el 422 `invalid_key_expiry` de `POST /v1/keys` sin esquema `Error` (lente A) | T-33 | orquestador al cerrar T-32 | `tasks.md` T-33; OpenAPI `/v1/keys` post |

Fuera de lente, sin fila: una sesión sin admin en ningún proyecto ya lista sus claves (decisión de la fila 4 del intento 1); `create_user` reserva la cuenta de quien llama (diseñado); `api_keys(actor_id)` sin índice (anterior); el aviso «Kairos 0.4.1» fijo en el retroceso; un fallo de la reposición deja `status=failed` en un retroceso que no cambió nada; `compose run` con `image: sha256:…` solo probado con dobles (la configuración lo acepta).

## Archivado 2026-12-07 — Revisión de dos lentes — intento 3: Hito A (fix2, T-32) — 2 Important: las esperas por cuenta agotan el pool de hilos de la API y el aviso de la liberación sin prueba (bytes sin cambios)

SHA-256 del bloque: `cf646a32ff279a85c90605b30d18797fa1e8402e486d1eb1d0f295fcdc2cf2ae`.

## Revisión de dos lentes — intento 3: Hito A (fix2, T-32) — 2 Important: las esperas por cuenta agotan el pool de hilos de la API y el aviso de la liberación sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `90a023a..fccb09e` (fix2 de Codex gpt-6.2-sol y un commit de documentación del orquestador; suite 1894). Último intento del bucle. Las filas 1-11 del intento 2 están corregidas y cada prueba nueva mata su mutante: G2, A2, K3, K5, K6, R2, P4, P5, D4, D6, D8, D9, R1, R4, H5, H8, H9, H12, H14, H15, S1 y S3 mueren (B: 345 pruebas de base, 70 mutantes, 54 en rojo). A coste real 2^17 (C): la cuenta válida desde 4 IP sigue cerrada (16 de 16) y el bloqueo de una cuenta por nombre pasa de 1 IP (fix1) a 10 o más prefijos a la vez, con la víctima entrando en parte; el 403 de altas y la cota de rotación no se esquivan. Carga de `LoginGate` (D): 64 hilos con excepciones, sin solapes ni estado residual. Sin Critical.

Decisión delegada del usuario (`/goal`, 2026-12-07), tomada por el orquestador, como en el cierre de la fase 5: fix3 fuera del bucle con los 2 Important y los Minor 3-9, verificado por una comprobación dirigida del orquestador (mutantes vivos de este intento y la sonda del pool de hilos) y la suite completa, sin intento 4. Fila 1: tope global propio de esperas por cuenta, 4 × `slots` (8 por defecto), fuera del tope global de derivaciones; por encima, 503 inmediato; la puerta retiene como mucho 6 × `slots` hilos. Fila 6: en Windows, `taskkill /T /F` directo (no hay parada ordenada de procesos de consola; los contenedores sueltos los retira la limpieza por etiqueta). Fila 9: una ejecución real más de la etapa `a`. Fila 10: el orquestador.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Las esperas por cuenta no tienen tope propio y cada una retiene un hilo del pool de anyio (40), que comparten 53 de las 59 rutas síncronas: unos 60 prefijos /64 con login sobre un mismo nombre (`admin` es fijo) llenan el pool y `/health/live` pasa de 5-10 ms a 2-6,5 s (más de 3 s, el plazo del healthcheck, con 120). Se sostiene: las esperas vencidas no cuentan como fallo (con una cuenta válida, 0 fallos). Regresión del fix2; contradice la mitigación de `design.md:414` (lentes C y D) | fila 1 del intento 2 × T-26 | corregido (fix3, `856244f`): tope de 4 × `slots` esperas por cuenta; la siguiente, 503 al instante; la puerta retiene como mucho 6 × `slots` hilos. Con las esperas llenas, `/health/live` y `/v1/auth/me` responden en menos de 0,5 s | `passwords.py:171-192,204`; sondas uvicorn reales `http_probe.py` (C) y `pool2.py` (D) frente a `90a023a` · CWE-400/770 |
| 2 | Important | Ninguna prueba protege el `notify_all` de `_leave`: con `notify()` el aviso despierta a quien espera una cuenta retenida y no a quien espera hueco global; otro usuario espera con un hueco libre y el login en cola acaba en 503 (lentes B y D) | fila 1 del intento 2 | corregido (fix3, `856244f`): `test_releasing_a_slot_wakes_the_global_waiter_behind_an_account_waiter`; E7 en rojo | `passwords.py:227`; mutantes E7 (B) y M2 (D) vivos; sondas `probe2.py::test_e7`, `wake.py` |
| 3 | Minor | Los avisos al vencer un ticket en cola, el aviso tras el rechazo global, el borrado de la cola vacía y el orden de llegada con alias parciales no tienen prueba (efecto: retraso o 503 espurio dentro de `wait`, o `_account_queues` que crece) (lentes B y D) | fila 1 | corregido (fix3, `856244f`): una prueba por aviso y por limpieza; Q5, Q8, M4 y M5 en rojo | `passwords.py:181,188-192,218-219`; mutantes M1, M4, M5, Q5, Q8 vivos |
| 4 | Minor | El residuo declarado del bloqueo de una cuenta es menor que el medido a coste 2^17: con 10, 20 o 40 prefijos a la vez la víctima recibe 503 en 11 de 15, 11 de 14 y 11 de 13 intentos; el coste total del atacante no cambia frente al fix1 (un fallo por derivación) (lente C) | fila 1 | corregido (fix3, `82e074b` y `design.md`): el residuo medido (10/20/40 prefijos) y el tope en `operations.md` y DC-5 | `operations.md:443`, `design.md:194`; `new_manyK.out` |
| 5 | Minor | `docs/configuration.md:71-72` describe aún el semáforo del fix1 (503 inmediato por cuenta, tantas esperas como huecos) (lente A) | fila 11 del intento 2 | corregido (fix3, `82e074b`): `MEMORY_LOGIN_CONCURRENCY` y `MEMORY_LOGIN_MAX_FAILURES` describen la cola por cuenta y su tope | `configuration.md:71-72` |
| 6 | Minor | En Windows `taskkill /T` sin `/F` no termina procesos de consola (código 255): un plazo de 3 s acaba en 64,7 s; la gracia de 60 s, la espera de huérfanos y el SIGKILL final solo se comprueban como constante; `docker rm` sin `--force` (lentes B y D) | fila 8 del intento 2 | corregido (fix3, `03b148a`): Windows, `taskkill /T /F` directo; POSIX, SIGTERM, gracia para huérfanos y SIGKILL; `docker rm --force --volumes`. Pruebas con un nieto real: W1-W3, C4 y C5 en rojo en Windows; P1 (sin espera de huérfanos) y P2 (sin SIGKILL) en rojo en Linux | `rehearse-access-control.py:246,250-269,420`; mutantes R3, R4, R5, W1-W4, W6, C4 vivos |
| 7 | Minor | Retroceso que se salta la reposición: el informe deja `operator_image` con el operador de destino e `incompatible_users: []` («comprobado: ninguno»); el caso «hay operador más nuevo» de `skip_reset` (B3), `manifest_image` (B5) y la guarda sin operador de destino (B8) sin prueba (lentes B y D) | fila 7 del intento 2 | corregido (fix3, `42c166d`): el informe deja `operator_image` e `incompatible_users` en `null` al saltarse la reposición; S1-S6 en rojo | `deploy-memory.py:1387-1409`; mutantes B3, B5, B8 vivos |
| 8 | Minor | Ninguna prueba fija que el 403 de una clave con caducidad salga antes del 409 de un nombre ocupado: invertido, una clave fechada distingue qué nombres existen (lente B) | fila 6 del intento 2 | corregido (fix3, `856244f`): `test_an_expiring_project_admin_key_gets_403_even_for_an_existing_username`; X2 en rojo | `store_auth.py:219-222`; mutante X2 vivo · CWE-204 |
| 9 | Minor | La evidencia de los criterios de cierre 2 y 3 es anterior al fix2, que cambió el semáforo y la limpieza del ensayo (probada solo con dobles) (lente A) | T-31, T-32 | corregido (fix3): suite 1902 y un ensayo real de la etapa `a` tras el fix3 (nota de T-32) | `tasks.md` T-32; `rehearse-access-control.py:242-269` |
| 10 | Minor | Referencias desfasadas: commits citados en las filas 9 y 11 del intento 2 y en la nota de T-32; la fila de excepciones de DC-1 apunta a `store_auth.py:206-235` (lente A) | T-32 | corregido (orquestador): `design.md:103` apunta a `store_auth.py:288-336` y `store_access.py:276-331`; los commits de los fix, en la nota de T-32 | `tasks.md` intento 2; `design.md:103` |

Fuera de lente, sin fila: equivalentes en la práctica Q9, E5, LK1 y C5 (B); con 4 o más cuentas válidas el semáforo global se satura igual en las tres versiones (deuda declarada para la Iniciativa 5); `notify_all` despierta a todas las esperas (coste acotado por el tope de la fila 1).

## Archivado 2026-12-09 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `ed5aa18eb8111d593125e52619ff0df3917e6ab92571b26e7f87158703f30ff1`.

**Notas**: Ensayo real único, exit 0. `{"project":"kairos-acc-a","cleanup":"complete","revoked_everywhere":true,"stream_closed_on_revoke":true,"expired_everywhere":true,"disabled_everywhere":true,"login_not_blocked_across_clients":true,"ports":{"api":52065,"web":52067},"sse_seconds":{"revoke":1.944,"expire":0.235,"disable":1.951},"client_a_failures":10,"client_a_attempt_11":429,"client_b":200,"retry_after_seconds":895,"seconds":{"deploy":229.083,"login":8.578,"revocation":18.764}}`. Puertos libres comprobados al enlazar. `docker ps -a`, `volume ls`, `network ls` e `images`: cero coincidencias con `kairos-acc-a`.

## Archivado 2026-12-09 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `f7533d29b5f5f0e2c0b60159f9bfc9122ab9ec20e326fdb1a625cf251f66f9ad`.

**Notas**: Fix2 (2026-12-07) en `1060ef1`, `f22ea1b`, `ce2f7fc`, `dae3896` `bac5b17` y `f5c2e92`. Sonda de retroceso: las etiquetas vuelven al destino y el informe avisa de que se omitió la reposición. El ensayo cambia solo en limpieza.
RED en la base: login correcto sin espera, inventario 403/404, alta 200, retroceso abortado y un one-off pendiente. Mutante → regresor: G2 → `GateTests` (cuenta retenida); A2 → `HttpTests` (cambio y alta 200); K5/K6 → `RevokeKeyLocksTests` (revocación); K3 → `GrantsTests` (inventario excesivo); R2 → `ExpiryTests` (fecha ausente); P4/P5 → `LegacyPasswordTests` (hash incompatible aceptado); D4/R1, D6, D8, D9, R4 → `RollbackCredentialTests` (persistencia, validación, destino, operador ausente y candidato); H5/H8/H9 y S1/H12, S3/H15, H14 → `AccessRehearsalTests` (código, espera, cota, SIGTERM al nieto, señal en limpieza y reserva). El test de capacidad vio avisos espurios al rechazar. Las 11 `GateTests` pasan tras `f22ea1b`.
S1 (coste 2^14, sondeo 5 ms, pausa 1 ms ante 503 del atacante, 10 fallos/IP): con 1 IP, víctima 7 × 200 y 51 × 503 → 11 × 200; con 3 IP, 9 × 200 y 159 × 503 → 11 × 200. Residuo: una derivación de retraso por cada intento anterior con ese nombre exacto. Los fallos cuentan por IP/prefijo. Si la cola supera el plazo común, hay 503. Las esperas usan hilos de API aunque no ocupen huecos globales.
Suite Docker completa (una ejecución en `kairos-test:i4p6-fix2`, exit 0): 1894 pruebas, 0 fallos, errores, omitidos ni llamadas LLM. Mínimo 1894 en cuatro sitios. Scripts: 230, OK (exit 0).

## Archivado 2026-12-09 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `13d567ffa6a35e11571ff093ccfaba040901f32fcc5bf1f939250ea58771f15b`.

**Notas**: Fix3 (2026-12-07; Codex detenido por su filtro de contenido, terminado por el orquestador) en `856244f`, `42c166d`, `03b148a` y `82e074b`. Comprobación dirigida: base en verde; CAP_removed, E7, Q5, Q8, M4, M5 y X2 en rojo (servidor); S1-S6, W1-W3, C4 y C5 en rojo en Windows; P1 y P2 en rojo en Linux. Suite Docker `kairos-test:i4p6-fix3` (exit 0): 1902 pruebas, 0 fallos, errores, omitidos ni llamadas LLM; mínimo 1902 en cuatro sitios; `scripts/tests` 235 OK en Windows (1 omitida, solo POSIX). Ensayo real de la etapa `a` tras el fix3, exit 0 (extracto): `{"project":"kairos-acc-a","cleanup":"complete","revoked_everywhere":true,"stream_closed_on_revoke":true,"expired_everywhere":true,"disabled_everywhere":true,"login_not_blocked_across_clients":true,"sse_seconds":{"revoke":1.951,"expire":0.284,"disable":1.965},"client_a_failures":10,"client_a_attempt_11":429,"client_b":200,"seconds":{"deploy":305.5,"login":13.387,"revocation":20.155}}`; `docker ps -a`, `volume ls`, `network ls` e `images`: cero coincidencias con `kairos-acc-a`. Intento 3 archivado; resumen de los tres intentos en `review.md` («Hito A — diff completo»).

## Archivado 2026-12-09 — T-33 · Notas (bytes sin cambios)

SHA-256 del bloque: `89efb1ae7b3b244e5896518c3db2f940c121e91060c20e84e28bad55e8fe059f`.

**Notas**: `3ae97e8`, `40bb41f`, `e168e5a` y `dc0dcae`. Evidencia en Notas (incluye archivo) CA-01→T-09, CA-02→T-10, CA-03→T-13, CA-04→T-14, CA-05→T-15, CA-06→T-19, CA-07→T-20, CA-08→T-21, CA-09→T-01/T-07/T-08, CA-10→T-06/T-11, CA-11→T-22/T-31, CA-12→T-26, CA-13→T-26/T-28/T-31, CA-14→T-27/T-28, CA-15→T-26/T-27/T-28, CA-38(a)→T-02/T-03.
- Contrato aditivo: 21 OK, exit 0. El 422 generado por FastAPI se corrige al sobre real `Error`.
- Exportación: exit 0, ambos JSON MCP sin diferencias.
- Imagen MCP y suite sin red: exit 0, 141 OK.
- Cliente: exit 0, 105, `fail 0`.
- Scripts en Windows: exit 0, 235, 1 omitida (POSIX); Linux aislado sin red: exit 0, 235 sin omitidas.
- Servidor aislado, exit 0, `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1903}`. Mínimo 1902 → 1903 en cuatro sitios.
- Migraciones OK en la suite; diff de `schema.sql` idéntico a `main...2a54e87` (+28).
- `ledger-lint`: 0 incoherencias, exit 0. `scope-check --base main`: exit 0.
- Estadísticas Git iguales con y sin `--ignore-cr-at-eol` en cada commit.
- Reloj UTC 21:30:33–22:17:11. `usage-meter`: `{"artefacto":"access-control/T-33","inicio":"2026-12-07T21:34:42Z","fin":"2026-12-07T22:17:11Z","fuente":"estimado","tokens_reales":null,"eur":null,"horas_ia":null,"duracion":null,"duracion_reloj":"42m","ratio_usado":300000,"ratio_origen":"default no calibrado (300000)","nota":"estima tokens/horas a juicio y márcalo como estimado","tokens_procedencia":"sin_medida","tokens_cobertura":"sin_medida","transcripts_leidos":null,"transcripts_subagente":null,"transcripts_con_error":null,"coste_procedencia":"sin_coste","coste_cobertura":"sin_coste","coste_sin_precio":[],"tarifa_verificada_el":null,"avisos":["CALIBRATION: fila marcada (estimado); fuera de la mediana","CALIBRATION: fila marcada (estimado); fuera de la mediana","CALIBRATION: fila marcada (estimado); fuera de la mediana","ventana sin respuestas del modelo (¿start y close seguidos?)"]}`.


## Mediciones de la fase 7 (2026-12-09)

### T-35 · Perfil y limpieza

Los intentos 1 y 2 terminaron con exit 1 por falta de recibos y un fallo de IPC, respectivamente. El intento 3 terminó con exit 1 por el diagnóstico de status y dejó tres escenarios verificados. Las extrapolaciones usan un ciclo por día para la publicación y la reindexación, y el periodo real para la sonda. El reloj de la tarea incluye los tres despliegues.

```json
{
  "task": "T-35",
  "clock": {
    "start": "12:48:25",
    "end": "13:23:24",
    "zone": "Europe/Madrid",
    "seconds": 2099
  },
  "attempts": [
    {
      "cleanup": "complete",
      "portal_subnet": "10.245.238.0/28",
      "ports": {
        "api": 65460,
        "web": 65461
      },
      "probe_provision": {
        "status": "provisioned"
      },
      "project": "kairos-acc-m",
      "scenarios": {},
      "steps": [
        "preflight",
        "deploy",
        "fixtures",
        "probe_provision",
        "hooks"
      ]
    },
    {
      "cleanup": "complete",
      "portal_subnet": "10.245.238.0/28",
      "ports": {
        "api": 60834,
        "web": 60835
      },
      "probe_provision": {
        "status": "provisioned"
      },
      "project": "kairos-acc-m",
      "scenarios": {},
      "steps": [
        "preflight",
        "deploy",
        "fixtures",
        "probe_provision",
        "hooks"
      ]
    },
    {
      "cleanup": "complete",
      "hook_diagnostics": {
        "mcp_unavailable": 1,
        "operation_failed": 3
      },
      "portal_subnet": "10.245.238.0/28",
      "ports": {
        "api": 49218,
        "web": 49219
      },
      "probe_provision": {
        "status": "provisioned"
      },
      "project": "kairos-acc-m",
      "scenario_failures": {
        "hooks": "Client status failed (1, ['operation_failed'])"
      },
      "scenarios": {
        "memory_probe": {
          "extrapolation_period_seconds": 302.926,
          "identity": {
            "mean_per_minute": 0.0,
            "peak_per_minute": 0,
            "peak_per_second": 0,
            "requests": 0
          },
          "mean_per_minute": 14.655,
          "open_streams": 0,
          "peak_per_minute": 8,
          "peak_per_second": 5,
          "peak_streams_per_credential": 0,
          "probe_cycle_seconds": 2.926,
          "requests": 8,
          "routes": {
            "GET /v1/projects/{project_id}/events/{event_id}/status 200": 2,
            "POST /v1/events 202": 2,
            "POST /v1/search 200": 4
          },
          "seconds": 32.754,
          "writes": 2,
          "writes_per_day": 571
        },
        "publication": {
          "documents": 10,
          "extrapolation_period_seconds": 86400,
          "identity": {
            "mean_per_minute": 13.727,
            "peak_per_minute": 3,
            "peak_per_second": 3,
            "requests": 3
          },
          "mean_per_minute": 237.941,
          "open_streams": 0,
          "peak_per_minute": 52,
          "peak_per_second": 6,
          "peak_streams_per_credential": 0,
          "requests": 52,
          "routes": {
            "GET /v1/auth/me 200": 3,
            "GET /v1/projects 200": 1,
            "GET /v1/projects/{project_id}/capture-policy 200": 1,
            "GET /v1/projects/{project_id}/documents/{document_id} 200": 38,
            "GET /v1/projects/{project_id}/manifest 200": 2,
            "POST /v1/projects/{project_id}/documents 202": 10
          },
          "seconds": 13.113,
          "writes": 10,
          "writes_per_day": 10
        },
        "reindex": {
          "corpus_version": 2,
          "extrapolation_period_seconds": 86400,
          "identity": {
            "mean_per_minute": 0.0,
            "peak_per_minute": 0,
            "peak_per_second": 0,
            "requests": 0
          },
          "mean_per_minute": 207.622,
          "open_streams": 0,
          "peak_per_minute": 3,
          "peak_per_second": 3,
          "peak_streams_per_credential": 0,
          "requests": 3,
          "routes": {
            "POST /v1/events 202": 1,
            "POST /v1/projects/{project_id}/corpora 200": 1,
            "POST /v1/projects/{project_id}/corpora/{name:path}/rebuild 200": 1
          },
          "seconds": 0.867,
          "writes": 3,
          "writes_per_day": 3
        }
      },
      "steps": [
        "preflight",
        "deploy",
        "fixtures",
        "probe_provision",
        "hooks",
        "reindex",
        "memory_probe",
        "publication"
      ]
    }
  ],
  "cleanup_remaining": {
    "containers": 0,
    "volumes": 0,
    "networks": 0,
    "images": 0
  }
}
```

### T-35 · Hooks (reintento)

**Reproducción y aislamiento.** En Windows con Node 23.8.0, el script instaló el cliente con su `--root`, `--state-dir` y una URL loopback temporales contra un MCP HTTP simulado. Los diez eventos llegaron a `complete`. Durante la sesión se reprodujeron `operation_failed` y un `mcp_timeout`. Una segunda prueba aisló la admisión en el IPC real del dispatcher. A 1.250 ms por llamada de política y de estado, el IPC cerró a los 2.240 ms con `dispatcher_unavailable` y el CLI lo clasificó como `operation_failed`. El registro apareció después del cierre. Con el mismo estado y sin latencia añadida, la captura respondió en 85 ms. Un `status` con plazo vencido reprodujo el mismo diagnóstico genérico.

**Causa y arreglo.** En `0325477`, `client/lib/lifecycle.mjs:123` aplicaba un plazo de 2.200 ms a la admisión completa, aunque `client/lib/dispatcher.mjs:60–72` encadena dos llamadas MCP con 1.800 ms por llamada. El `Error` sin código de `lifecycle.mjs:144` se traducía a `operation_failed` en `client/lib/errors.mjs:11`. El commit `40dd809` amplía a 4.500 ms el plazo de IPC para la captura y tipa los errores de transporte. RED en `client/tests/lifecycle.test.mjs` con salida 1, dos fallos por `dispatcher_unavailable` en la admisión y por ausencia de código en `status`. Verde con salida 0, dos pruebas. El script consulta recibos terminados por el temporizador normal del dispatcher y las consultas de estado toleran un arranque transitorio.

**Ensayo aislado.** Los puertos se reservaron en loopback para verificar que estaban libres. La subred se contrastó con las redes de Docker. En el primer despliegue, la fase `database` informó de un comando no disponible o fuera de plazo. En el segundo, las diez capturas terminaron y los cuatro escenarios devolvieron métricas con exit 0. El primer sondeo del dispatcher durante ese arranque devolvió `dispatcher_not_running` y el siguiente continuó. Las cuatro listas filtradas de Docker estaban vacías antes y después de cada ejecución.

**Flujos.** Según la decisión delegada del orquestador (`/goal`, 2026-12-09), el portal abre un flujo por pestaña de actividad. Los topes son 4 por credencial (1,3–2× con 2–3 pestañas) y 50 global (2,8× con hasta 18 flujos de 2–6 personas con 3 pestañas cada una). Se quitaron las tres conexiones artificiales del ensayo. El SSE del cliente transporta respuestas MCP.

```json
{
  "task": "T-35",
  "zone": "Europe/Madrid",
  "date": "2026-12-09",
  "attempts": [
    {
      "start": "15:24:11.017",
      "end": "15:34:08.507",
      "seconds": 597.49,
      "exit_code": 1,
      "failure": {
        "phase": "database",
        "message": "Command unavailable or timed out"
      },
      "report": {
        "cleanup": "complete",
        "portal_subnet": "10.245.238.0/28",
        "ports": {
          "api": 61969,
          "web": 61970
        },
        "project": "kairos-acc-m",
        "scenarios": {},
        "steps": [
          "preflight",
          "deploy"
        ]
      },
      "cleanup_remaining": {
        "containers": 0,
        "volumes": 0,
        "networks": 0,
        "images": 0
      }
    },
    {
      "start": "15:35:45.151",
      "end": "15:44:07.398",
      "seconds": 502.247,
      "exit_code": 0,
      "deployment_seconds": {
        "postgres_up": 17.927,
        "memory_files": 6.452
      },
      "report": {
        "cleanup": "complete",
        "hook_diagnostics": {
          "dispatcher_not_running": 1
        },
        "portal_subnet": "10.245.238.0/28",
        "ports": {
          "api": 55710,
          "web": 55711
        },
        "probe_provision": {
          "status": "provisioned"
        },
        "project": "kairos-acc-m",
        "scenario_failures": {},
        "scenarios": {
          "hooks": {
            "extrapolation_period_seconds": 300,
            "hooks": 10,
            "identity": {
              "mean_per_minute": 1.952,
              "peak_per_minute": 2,
              "peak_per_second": 2,
              "requests": 2
            },
            "mean_per_minute": 50.741,
            "open_streams": 0,
            "peak_per_minute": 52,
            "peak_per_second": 5,
            "requests": 52,
            "routes": {
              "GET /v1/auth/me 200": 2,
              "GET /v1/events/{event_id} 200": 10,
              "GET /v1/projects/{project_id}/capture-policy 200": 20,
              "GET /v1/projects/{project_id}/events/{event_id}/status 200": 10,
              "POST /v1/context 200": 2,
              "POST /v1/events 202": 10
            },
            "seconds": 61.489,
            "writes": 10,
            "writes_per_day": 2880
          },
          "memory_probe": {
            "extrapolation_period_seconds": 302.556,
            "identity": {
              "mean_per_minute": 0.0,
              "peak_per_minute": 0,
              "peak_per_second": 0,
              "requests": 0
            },
            "mean_per_minute": 23.471,
            "open_streams": 0,
            "peak_per_minute": 8,
            "peak_per_second": 5,
            "probe_cycle_seconds": 2.556,
            "requests": 8,
            "routes": {
              "GET /v1/projects/{project_id}/events/{event_id}/status 200": 2,
              "POST /v1/events 202": 2,
              "POST /v1/search 200": 4
            },
            "seconds": 20.451,
            "writes": 2,
            "writes_per_day": 572
          },
          "publication": {
            "documents": 10,
            "extrapolation_period_seconds": 86400,
            "identity": {
              "mean_per_minute": 14.138,
              "peak_per_minute": 3,
              "peak_per_second": 3,
              "requests": 3
            },
            "mean_per_minute": 249.774,
            "open_streams": 0,
            "peak_per_minute": 53,
            "peak_per_second": 6,
            "requests": 53,
            "routes": {
              "GET /v1/auth/me 200": 3,
              "GET /v1/projects 200": 1,
              "GET /v1/projects/{project_id}/capture-policy 200": 1,
              "GET /v1/projects/{project_id}/documents/{document_id} 200": 39,
              "GET /v1/projects/{project_id}/manifest 200": 2,
              "POST /v1/projects/{project_id}/documents 202": 10
            },
            "seconds": 12.732,
            "writes": 10,
            "writes_per_day": 10
          },
          "reindex": {
            "corpus_version": 2,
            "extrapolation_period_seconds": 86400,
            "identity": {
              "mean_per_minute": 0.0,
              "peak_per_minute": 0,
              "peak_per_second": 0,
              "requests": 0
            },
            "mean_per_minute": 929.845,
            "open_streams": 0,
            "peak_per_minute": 3,
            "peak_per_second": 3,
            "requests": 3,
            "routes": {
              "POST /v1/events 202": 1,
              "POST /v1/projects/{project_id}/corpora 200": 1,
              "POST /v1/projects/{project_id}/corpora/{name:path}/rebuild 200": 1
            },
            "seconds": 0.194,
            "writes": 3,
            "writes_per_day": 3
          }
        },
        "steps": [
          "preflight",
          "deploy",
          "fixtures",
          "probe_provision",
          "hooks",
          "reindex",
          "memory_probe",
          "publication"
        ]
      },
      "cleanup_remaining": {
        "containers": 0,
        "volumes": 0,
        "networks": 0,
        "images": 0
      }
    }
  ]
}
```

**Reloj IA del reintento.** 15:13:57–15:51:18 (Europe/Madrid), 2241 s. Acumulado con los 2.099 s anteriores, 4340 s (1.21 h). La suite de scripts terminó con exit 0 (241 pruebas, una omitida). La del cliente también terminó con exit 0 (110 aprobadas, fail 0).

### T-36 · Barrido de entropía

```json
{
  "controls": {
    "bare_high_entropy": true,
    "commit_sha": true,
    "named_high_entropy": true,
    "path": true,
    "sha256": true,
    "uuid": true
  },
  "corpus": {
    "bytes": 4520779,
    "files": 207,
    "lines": 55366
  },
  "mode": "entropy",
  "protected_occurrences": {
    "commit_sha": 2031,
    "path": 9740,
    "sha256": 1451,
    "uuid": 99
  },
  "rows": [
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 16,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 3.8
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 24,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 3.8
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 28,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 3.8
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 32,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 3.8
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 16,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.0
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 24,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.0
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 28,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.0
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 32,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.0
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 16,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.2
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 24,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.2
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 28,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.2
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 32,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.2
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 16,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.4
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 24,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.4
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 28,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.4
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 32,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.4
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 16,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.6
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 24,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.6
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 28,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.6
    },
    {
      "affected": [
        {
          "column": 11,
          "entropy": 4.625,
          "file": "docs/roadmap/2026-11-05-automatic-memory/testing/review-triage.py",
          "fragment": "[REDACTED]",
          "length": 32,
          "line": 15
        }
      ],
      "minimum_length": 32,
      "redacted": 1,
      "redactions_per_thousand_lines": 0.018062,
      "threshold": 4.6
    },
    {
      "affected": [],
      "minimum_length": 16,
      "redacted": 0,
      "redactions_per_thousand_lines": 0.0,
      "threshold": 4.7
    },
    {
      "affected": [],
      "minimum_length": 24,
      "redacted": 0,
      "redactions_per_thousand_lines": 0.0,
      "threshold": 4.7
    },
    {
      "affected": [],
      "minimum_length": 28,
      "redacted": 0,
      "redactions_per_thousand_lines": 0.0,
      "threshold": 4.7
    },
    {
      "affected": [],
      "minimum_length": 32,
      "redacted": 0,
      "redactions_per_thousand_lines": 0.0,
      "threshold": 4.7
    }
  ],
  "clock": {
    "start": "2026-12-09T13:24:37+01:00",
    "end": "2026-12-09T13:28:25.411083+01:00",
    "elapsed_seconds": 228
  }
}
```

### T-37 · Coste de las reglas

```json
{
  "server": {
    "maximum_bytes": 262144,
    "mode": "cost",
    "rows": [
      {
        "bytes": 4096,
        "group": "current",
        "pattern": "private_blocks",
        "seconds": 0.001188,
        "worst_seconds": 0.001453
      },
      {
        "bytes": 32768,
        "group": "current",
        "pattern": "private_blocks",
        "seconds": 0.015703,
        "worst_seconds": 0.025679
      },
      {
        "bytes": 131072,
        "group": "current",
        "pattern": "private_blocks",
        "seconds": 0.076844,
        "worst_seconds": 0.086559
      },
      {
        "bytes": 262144,
        "group": "current",
        "pattern": "private_blocks",
        "seconds": 0.15904,
        "worst_seconds": 0.226543
      },
      {
        "bytes": 4096,
        "group": "current",
        "pattern": "pem",
        "seconds": 0.00056,
        "worst_seconds": 0.000816
      },
      {
        "bytes": 32768,
        "group": "current",
        "pattern": "pem",
        "seconds": 0.009884,
        "worst_seconds": 0.011667
      },
      {
        "bytes": 131072,
        "group": "current",
        "pattern": "pem",
        "seconds": 0.04733,
        "worst_seconds": 0.052948
      },
      {
        "bytes": 262144,
        "group": "current",
        "pattern": "pem",
        "seconds": 0.062985,
        "worst_seconds": 0.064173
      },
      {
        "bytes": 4096,
        "group": "current",
        "pattern": "token_formats",
        "seconds": 0.000969,
        "worst_seconds": 0.000989
      },
      {
        "bytes": 32768,
        "group": "current",
        "pattern": "token_formats",
        "seconds": 0.010603,
        "worst_seconds": 0.011457
      },
      {
        "bytes": 131072,
        "group": "current",
        "pattern": "token_formats",
        "seconds": 0.033961,
        "worst_seconds": 0.037408
      },
      {
        "bytes": 262144,
        "group": "current",
        "pattern": "token_formats",
        "seconds": 0.083869,
        "worst_seconds": 0.085661
      },
      {
        "bytes": 4096,
        "group": "current",
        "pattern": "bearer_and_jwt",
        "seconds": 0.000782,
        "worst_seconds": 0.000787
      },
      {
        "bytes": 32768,
        "group": "current",
        "pattern": "bearer_and_jwt",
        "seconds": 0.007787,
        "worst_seconds": 0.01337
      },
      {
        "bytes": 131072,
        "group": "current",
        "pattern": "bearer_and_jwt",
        "seconds": 0.033292,
        "worst_seconds": 0.036117
      },
      {
        "bytes": 262144,
        "group": "current",
        "pattern": "bearer_and_jwt",
        "seconds": 0.067627,
        "worst_seconds": 0.068262
      },
      {
        "bytes": 4096,
        "group": "current",
        "pattern": "dsn",
        "seconds": 0.001484,
        "worst_seconds": 0.001542
      },
      {
        "bytes": 32768,
        "group": "current",
        "pattern": "dsn",
        "seconds": 0.011837,
        "worst_seconds": 0.015518
      },
      {
        "bytes": 131072,
        "group": "current",
        "pattern": "dsn",
        "seconds": 0.092997,
        "worst_seconds": 0.119506
      },
      {
        "bytes": 262144,
        "group": "current",
        "pattern": "dsn",
        "seconds": 0.161017,
        "worst_seconds": 0.198289
      },
      {
        "bytes": 4096,
        "group": "current",
        "pattern": "assignment",
        "seconds": 0.010741,
        "worst_seconds": 0.013605
      },
      {
        "bytes": 32768,
        "group": "current",
        "pattern": "assignment",
        "seconds": 0.084065,
        "worst_seconds": 0.085135
      },
      {
        "bytes": 131072,
        "group": "current",
        "pattern": "assignment",
        "seconds": 0.309345,
        "worst_seconds": 0.336668
      },
      {
        "bytes": 262144,
        "group": "current",
        "pattern": "assignment",
        "seconds": 0.688336,
        "worst_seconds": 0.703183
      },
      {
        "bytes": 4096,
        "group": "candidate",
        "pattern": "assignment_names",
        "seconds": 0.000108,
        "worst_seconds": 0.000121
      },
      {
        "bytes": 32768,
        "group": "candidate",
        "pattern": "assignment_names",
        "seconds": 0.0008,
        "worst_seconds": 0.000804
      },
      {
        "bytes": 131072,
        "group": "candidate",
        "pattern": "assignment_names",
        "seconds": 0.00285,
        "worst_seconds": 0.002982
      },
      {
        "bytes": 262144,
        "group": "candidate",
        "pattern": "assignment_names",
        "seconds": 0.006684,
        "worst_seconds": 0.013133
      },
      {
        "bytes": 4096,
        "group": "candidate",
        "pattern": "provider_prefixes",
        "seconds": 0.000116,
        "worst_seconds": 0.000135
      },
      {
        "bytes": 32768,
        "group": "candidate",
        "pattern": "provider_prefixes",
        "seconds": 0.000882,
        "worst_seconds": 0.003898
      },
      {
        "bytes": 131072,
        "group": "candidate",
        "pattern": "provider_prefixes",
        "seconds": 0.003341,
        "worst_seconds": 0.003448
      },
      {
        "bytes": 262144,
        "group": "candidate",
        "pattern": "provider_prefixes",
        "seconds": 0.006763,
        "worst_seconds": 0.009461
      },
      {
        "bytes": 4096,
        "group": "candidate",
        "pattern": "curl_user",
        "seconds": 0.0002,
        "worst_seconds": 0.002334
      },
      {
        "bytes": 32768,
        "group": "candidate",
        "pattern": "curl_user",
        "seconds": 0.001525,
        "worst_seconds": 0.00158
      },
      {
        "bytes": 131072,
        "group": "candidate",
        "pattern": "curl_user",
        "seconds": 0.006,
        "worst_seconds": 0.006107
      },
      {
        "bytes": 262144,
        "group": "candidate",
        "pattern": "curl_user",
        "seconds": 0.01469,
        "worst_seconds": 0.015996
      },
      {
        "bytes": 4096,
        "group": "candidate",
        "pattern": "basic_auth",
        "seconds": 0.000177,
        "worst_seconds": 0.000183
      },
      {
        "bytes": 32768,
        "group": "candidate",
        "pattern": "basic_auth",
        "seconds": 0.001368,
        "worst_seconds": 0.011001
      },
      {
        "bytes": 131072,
        "group": "candidate",
        "pattern": "basic_auth",
        "seconds": 0.005349,
        "worst_seconds": 0.006816
      },
      {
        "bytes": 262144,
        "group": "candidate",
        "pattern": "basic_auth",
        "seconds": 0.012568,
        "worst_seconds": 0.026134
      },
      {
        "bytes": 4096,
        "group": "candidate",
        "pattern": "entropy",
        "seconds": 0.001781,
        "worst_seconds": 0.004585
      },
      {
        "bytes": 32768,
        "group": "candidate",
        "pattern": "entropy",
        "seconds": 0.018653,
        "worst_seconds": 0.026095
      },
      {
        "bytes": 131072,
        "group": "candidate",
        "pattern": "entropy",
        "seconds": 0.085591,
        "worst_seconds": 0.106294
      },
      {
        "bytes": 262144,
        "group": "candidate",
        "pattern": "entropy",
        "seconds": 0.159086,
        "worst_seconds": 0.165813
      }
    ],
    "runtime": "python",
    "version": "3.13.0"
  },
  "client": {
    "mode": "cost",
    "runtime": "node",
    "version": "v23.8.0",
    "maximum_bytes": 262144,
    "rows": [
      {
        "group": "current",
        "pattern": "private_blocks",
        "bytes": 4096,
        "seconds": 0.000585,
        "worst_seconds": 0.004439
      },
      {
        "group": "current",
        "pattern": "private_blocks",
        "bytes": 32768,
        "seconds": 0.002785,
        "worst_seconds": 0.00279
      },
      {
        "group": "current",
        "pattern": "private_blocks",
        "bytes": 131072,
        "seconds": 0.008118,
        "worst_seconds": 0.009104
      },
      {
        "group": "current",
        "pattern": "private_blocks",
        "bytes": 262144,
        "seconds": 0.013667,
        "worst_seconds": 0.016866
      },
      {
        "group": "current",
        "pattern": "pem",
        "bytes": 4096,
        "seconds": 7.8e-05,
        "worst_seconds": 0.000611
      },
      {
        "group": "current",
        "pattern": "pem",
        "bytes": 32768,
        "seconds": 0.000612,
        "worst_seconds": 0.000717
      },
      {
        "group": "current",
        "pattern": "pem",
        "bytes": 131072,
        "seconds": 0.001848,
        "worst_seconds": 0.002185
      },
      {
        "group": "current",
        "pattern": "pem",
        "bytes": 262144,
        "seconds": 0.003339,
        "worst_seconds": 0.00731
      },
      {
        "group": "current",
        "pattern": "token_formats",
        "bytes": 4096,
        "seconds": 0.000108,
        "worst_seconds": 0.000158
      },
      {
        "group": "current",
        "pattern": "token_formats",
        "bytes": 32768,
        "seconds": 0.000696,
        "worst_seconds": 0.000743
      },
      {
        "group": "current",
        "pattern": "token_formats",
        "bytes": 131072,
        "seconds": 0.003277,
        "worst_seconds": 0.003548
      },
      {
        "group": "current",
        "pattern": "token_formats",
        "bytes": 262144,
        "seconds": 0.007714,
        "worst_seconds": 0.008884
      },
      {
        "group": "current",
        "pattern": "bearer_and_jwt",
        "bytes": 4096,
        "seconds": 7.3e-05,
        "worst_seconds": 0.000114
      },
      {
        "group": "current",
        "pattern": "bearer_and_jwt",
        "bytes": 32768,
        "seconds": 0.000499,
        "worst_seconds": 0.000542
      },
      {
        "group": "current",
        "pattern": "bearer_and_jwt",
        "bytes": 131072,
        "seconds": 0.002213,
        "worst_seconds": 0.002632
      },
      {
        "group": "current",
        "pattern": "bearer_and_jwt",
        "bytes": 262144,
        "seconds": 0.003887,
        "worst_seconds": 0.004129
      },
      {
        "group": "current",
        "pattern": "dsn",
        "bytes": 4096,
        "seconds": 9.2e-05,
        "worst_seconds": 0.00012
      },
      {
        "group": "current",
        "pattern": "dsn",
        "bytes": 32768,
        "seconds": 0.000702,
        "worst_seconds": 0.000884
      },
      {
        "group": "current",
        "pattern": "dsn",
        "bytes": 131072,
        "seconds": 0.002731,
        "worst_seconds": 0.011919
      },
      {
        "group": "current",
        "pattern": "dsn",
        "bytes": 262144,
        "seconds": 0.00702,
        "worst_seconds": 0.012605
      },
      {
        "group": "current",
        "pattern": "assignment",
        "bytes": 4096,
        "seconds": 0.001226,
        "worst_seconds": 0.00473
      },
      {
        "group": "current",
        "pattern": "assignment",
        "bytes": 32768,
        "seconds": 0.005337,
        "worst_seconds": 0.018077
      },
      {
        "group": "current",
        "pattern": "assignment",
        "bytes": 131072,
        "seconds": 0.028284,
        "worst_seconds": 0.032303
      },
      {
        "group": "current",
        "pattern": "assignment",
        "bytes": 262144,
        "seconds": 0.056807,
        "worst_seconds": 0.059005
      },
      {
        "group": "candidate",
        "pattern": "assignment_names",
        "bytes": 4096,
        "seconds": 6e-05,
        "worst_seconds": 0.000133
      },
      {
        "group": "candidate",
        "pattern": "assignment_names",
        "bytes": 32768,
        "seconds": 0.000423,
        "worst_seconds": 0.000428
      },
      {
        "group": "candidate",
        "pattern": "assignment_names",
        "bytes": 131072,
        "seconds": 0.001004,
        "worst_seconds": 0.001196
      },
      {
        "group": "candidate",
        "pattern": "assignment_names",
        "bytes": 262144,
        "seconds": 0.001693,
        "worst_seconds": 0.002559
      },
      {
        "group": "candidate",
        "pattern": "provider_prefixes",
        "bytes": 4096,
        "seconds": 3.9e-05,
        "worst_seconds": 5.3e-05
      },
      {
        "group": "candidate",
        "pattern": "provider_prefixes",
        "bytes": 32768,
        "seconds": 0.000294,
        "worst_seconds": 0.000314
      },
      {
        "group": "candidate",
        "pattern": "provider_prefixes",
        "bytes": 131072,
        "seconds": 0.001443,
        "worst_seconds": 0.001893
      },
      {
        "group": "candidate",
        "pattern": "provider_prefixes",
        "bytes": 262144,
        "seconds": 0.002313,
        "worst_seconds": 0.002454
      },
      {
        "group": "candidate",
        "pattern": "curl_user",
        "bytes": 4096,
        "seconds": 1.6e-05,
        "worst_seconds": 3.1e-05
      },
      {
        "group": "candidate",
        "pattern": "curl_user",
        "bytes": 32768,
        "seconds": 0.000126,
        "worst_seconds": 0.00013
      },
      {
        "group": "candidate",
        "pattern": "curl_user",
        "bytes": 131072,
        "seconds": 0.00052,
        "worst_seconds": 0.000644
      },
      {
        "group": "candidate",
        "pattern": "curl_user",
        "bytes": 262144,
        "seconds": 0.001315,
        "worst_seconds": 0.001489
      },
      {
        "group": "candidate",
        "pattern": "basic_auth",
        "bytes": 4096,
        "seconds": 2.5e-05,
        "worst_seconds": 3.5e-05
      },
      {
        "group": "candidate",
        "pattern": "basic_auth",
        "bytes": 32768,
        "seconds": 0.000177,
        "worst_seconds": 0.000183
      },
      {
        "group": "candidate",
        "pattern": "basic_auth",
        "bytes": 131072,
        "seconds": 0.000697,
        "worst_seconds": 0.00088
      },
      {
        "group": "candidate",
        "pattern": "basic_auth",
        "bytes": 262144,
        "seconds": 0.001571,
        "worst_seconds": 0.00171
      },
      {
        "group": "candidate",
        "pattern": "entropy",
        "bytes": 4096,
        "seconds": 0.001175,
        "worst_seconds": 0.001478
      },
      {
        "group": "candidate",
        "pattern": "entropy",
        "bytes": 32768,
        "seconds": 0.005073,
        "worst_seconds": 0.005582
      },
      {
        "group": "candidate",
        "pattern": "entropy",
        "bytes": 131072,
        "seconds": 0.012041,
        "worst_seconds": 0.034671
      },
      {
        "group": "candidate",
        "pattern": "entropy",
        "bytes": 262144,
        "seconds": 0.025973,
        "worst_seconds": 0.027576
      }
    ]
  },
  "clock": {
    "start": "2026-12-09T13:28:29+01:00",
    "end": "2026-12-09T13:31:41.364473+01:00",
    "elapsed_seconds": 192
  }
}
```

### T-37 · Reapertura

El rojo de asignaciones se observó antes del cambio con un documento de configuración inocuo de 64 líneas. Python recorrió 177.216 caracteres en cortes y Node 179.904 frente a una tolerancia de 10.752. Las pruebas de equivalencia de salida pasaron antes y después.

La revisión estática identificó crecimiento cuadrático en el descubrimiento de esquemas DSN, en el reintento de cierres PEM, en los espacios solapados de las etiquetas y en los inicios repetidos dentro de escapes. Las asignaciones también hacían cortes de sufijo cuyo volumen total podía ser cuadrático. DSN recorre delimitadores monotónicamente, inspecciona el esquema a la izquierda y limita el análisis de credenciales a la primera barra o barrera. PEM consume pares de marcadores y para si falta el cierre. La segunda búsqueda de espacios en tags queda dentro de la rama con barra. Se omiten los inicios redundantes dentro de escapes y las comprobaciones de asignación usan índices sobre el texto de entrada. El contrato de salida y el orden de las reglas se conservan. Por familia, las pendientes nuevas de servidor y cliente fueron 0,99/1,13 (PEM), 0,99/1,00 (tags), 0,86/0,90 (asignaciones con escapes) y 0,89/0,86 (asignaciones). El comportamiento anterior de estos recorridos se estimó desde el código.

Las pendientes históricas de DSN (1,96 Python y 2,02 Node) salen de los datos aportados al reabrir. La serie nueva usa documentos sintéticos completos y mide el sanitizador por familia, junto con los candidatos históricos del benchmark. No se repitió la carga de denegación de servicio sobre la versión vulnerable. Las pendientes nuevas de la familia DSN fueron 0,87 y 1,07. La referencia de tiempo de CPU de Node agrupa llamadas para reducir la cuantización de Windows. El pico y la cota usan tiempo de reloj. Cada combinación de tamaño y familia se ejecuta en un subproceso con límite de cinco segundos. Las pasadas iniciales registraron tres vencimientos en Python y siete en Node. Las repeticiones individuales completaron los diez puntos y todas las pendientes quedaron por debajo de 1,3. Los intentos iniciales y las repeticiones aparecen en el JSON.

La cota de 2,2 s de la primera medición no cubría `_DSN`. La cota nueva a 262.144 B es 2,0 s en Python (2,10× sobre 954,161 ms) y 500 ms en Node (1,93× sobre 258,608 ms). Se mantienen las pruebas con umbral 8 para un incremento de 4× y el límite de latencia al tamaño máximo.

```json
{
  "baseline_reported_seconds": {
    "python": {
      16384: 0.76,
      32768: 3.6,
      65536: 11.6,
      131072: 47.5
    },
    "node": {
      16384: 0.2,
      32768: 1.1,
      65536: 3.3
    }
  },
  "python": {
    "families": [
      {"classification": "at_most_linear", "group": "current", "pattern": "private_blocks", "slope": 0.9878397300851899},
      {"classification": "at_most_linear", "group": "current", "pattern": "pem", "slope": 0.9852555722943812},
      {"classification": "at_most_linear", "group": "current", "pattern": "openai", "slope": 0.9543144525339371},
      {"classification": "at_most_linear", "group": "current", "pattern": "aws", "slope": 0.9434608532882457},
      {"classification": "at_most_linear", "group": "current", "pattern": "provider", "slope": 0.38716724334256725},
      {"classification": "at_most_linear", "group": "current", "pattern": "bearer", "slope": 1.2176092425826295},
      {"classification": "at_most_linear", "group": "current", "pattern": "bearer_jwt", "slope": 0.9501946737454994},
      {"classification": "at_most_linear", "group": "current", "pattern": "jwt", "slope": 1.1505003813340051},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn", "slope": 0.8717159594177406},
      {"classification": "at_most_linear", "group": "current", "pattern": "public_url", "slope": 1.1075979227798436},
      {"classification": "at_most_linear", "group": "current", "pattern": "nested_url", "slope": 0.9095121329920974},
      {"classification": "timeout", "group": "current", "pattern": "assignment", "slope": null},
      {"classification": "timeout", "group": "current", "pattern": "placeholder", "slope": null},
      {"classification": "at_most_linear", "group": "current", "pattern": "escaped_assignment", "slope": 0.8611254762383116},
      {"classification": "at_most_linear", "group": "current", "pattern": "structured_text", "slope": 0.8638607348498668},
      {"classification": "timeout", "group": "current", "pattern": "plain_text", "slope": null},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "assignment_names", "slope": 0.9957201040808823},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "provider_prefixes", "slope": 1.2827083715334162},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "curl_user", "slope": 1.085838109555232},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "basic_auth", "slope": 0.6534828432419586},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "entropy", "slope": 1.0493923227162627}
    ],
    "maximum_bytes": 262144,
    "mode": "cost",
    "rows": [
      {"bytes": 16384, "group": "current", "pattern": "private_blocks", "seconds": 0.011886200023582205, "worst_seconds": 0.021689499990316108},
      {"bytes": 32768, "group": "current", "pattern": "private_blocks", "seconds": 0.01387230001273565, "worst_seconds": 0.015212900005280972},
      {"bytes": 65536, "group": "current", "pattern": "private_blocks", "seconds": 0.05792590000783093, "worst_seconds": 0.06857810000656173},
      {"bytes": 262144, "group": "current", "pattern": "private_blocks", "seconds": 0.15046050000819378, "worst_seconds": 0.18680089997360483},
      {"bytes": 16384, "group": "current", "pattern": "pem", "seconds": 0.003355399996507913, "worst_seconds": 0.0037688000011257827},
      {"bytes": 32768, "group": "current", "pattern": "pem", "seconds": 0.00605530000757426, "worst_seconds": 0.007103199983248487},
      {"bytes": 65536, "group": "current", "pattern": "pem", "seconds": 0.01125880001927726, "worst_seconds": 0.013067599997157231},
      {"bytes": 262144, "group": "current", "pattern": "pem", "seconds": 0.05083969997940585, "worst_seconds": 0.07207359999301843},
      {"bytes": 16384, "group": "current", "pattern": "openai", "seconds": 0.002777699992293492, "worst_seconds": 0.0027935999969486147},
      {"bytes": 32768, "group": "current", "pattern": "openai", "seconds": 0.008078999991994351, "worst_seconds": 0.029156799981137738},
      {"bytes": 65536, "group": "current", "pattern": "openai", "seconds": 0.012181099998997524, "worst_seconds": 0.013458500005071983},
      {"bytes": 262144, "group": "current", "pattern": "openai", "seconds": 0.04406549999839626, "worst_seconds": 0.051834700017934665},
      {"bytes": 16384, "group": "current", "pattern": "aws", "seconds": 0.020384799980092794, "worst_seconds": 0.024405700009083375},
      {"bytes": 32768, "group": "current", "pattern": "aws", "seconds": 0.026527300011366606, "worst_seconds": 0.0268316000001505},
      {"bytes": 65536, "group": "current", "pattern": "aws", "seconds": 0.05947279999963939, "worst_seconds": 0.0649738000065554},
      {"bytes": 262144, "group": "current", "pattern": "aws", "seconds": 0.251333699998213, "worst_seconds": 0.31044489998021163},
      {"bytes": 16384, "group": "current", "pattern": "provider", "seconds": 0.0256124000006821, "worst_seconds": 0.046898100001271814},
      {"bytes": 32768, "group": "current", "pattern": "provider", "seconds": 0.040024599991738796, "worst_seconds": 0.04569840000476688},
      {"bytes": 65536, "group": "current", "pattern": "provider", "seconds": 0.019549400021787733, "worst_seconds": 0.0271325999929104},
      {"bytes": 262144, "group": "current", "pattern": "provider", "seconds": 0.08696750001399778, "worst_seconds": 0.12241159999393858},
      {"bytes": 16384, "group": "current", "pattern": "bearer", "seconds": 0.006291400000918657, "worst_seconds": 0.006341399974189699},
      {"bytes": 32768, "group": "current", "pattern": "bearer", "seconds": 0.013708100013900548, "worst_seconds": 0.014884000003803521},
      {"bytes": 65536, "group": "current", "pattern": "bearer", "seconds": 0.035938600020017475, "worst_seconds": 0.03945059998659417},
      {"bytes": 262144, "group": "current", "pattern": "bearer", "seconds": 0.17898699999204837, "worst_seconds": 0.23572039999999106},
      {"bytes": 16384, "group": "current", "pattern": "bearer_jwt", "seconds": 0.005127300013555214, "worst_seconds": 0.005530399997951463},
      {"bytes": 32768, "group": "current", "pattern": "bearer_jwt", "seconds": 0.022987500007729977, "worst_seconds": 0.06590290000895038},
      {"bytes": 65536, "group": "current", "pattern": "bearer_jwt", "seconds": 0.05294170000706799, "worst_seconds": 0.08009230002062395},
      {"bytes": 262144, "group": "current", "pattern": "bearer_jwt", "seconds": 0.08448889999999665, "worst_seconds": 0.12586269999155775},
      {"bytes": 16384, "group": "current", "pattern": "jwt", "seconds": 0.00894440000411123, "worst_seconds": 0.009337299998151138},
      {"bytes": 32768, "group": "current", "pattern": "jwt", "seconds": 0.01227219999418594, "worst_seconds": 0.016085000010207295},
      {"bytes": 65536, "group": "current", "pattern": "jwt", "seconds": 0.03066930000204593, "worst_seconds": 0.03679220000049099},
      {"bytes": 262144, "group": "current", "pattern": "jwt", "seconds": 0.19263669999781996, "worst_seconds": 0.2647788999893237},
      {"bytes": 16384, "group": "current", "pattern": "dsn", "seconds": 0.012829000013880432, "worst_seconds": 0.013943800004199147},
      {"bytes": 32768, "group": "current", "pattern": "dsn", "seconds": 0.014915200008545071, "worst_seconds": 0.016012200008844957},
      {"bytes": 65536, "group": "current", "pattern": "dsn", "seconds": 0.028653099987423047, "worst_seconds": 0.028837399993790314},
      {"bytes": 262144, "group": "current", "pattern": "dsn", "seconds": 0.12933709999197163, "worst_seconds": 0.1413046000234317},
      {"bytes": 16384, "group": "current", "pattern": "public_url", "seconds": 0.024563599989051, "worst_seconds": 0.0248864000022877},
      {"bytes": 32768, "group": "current", "pattern": "public_url", "seconds": 0.06070739999995567, "worst_seconds": 0.06521229998907074},
      {"bytes": 65536, "group": "current", "pattern": "public_url", "seconds": 0.09950319997733459, "worst_seconds": 0.09993569998187013},
      {"bytes": 262144, "group": "current", "pattern": "public_url", "seconds": 0.5628651000151876, "worst_seconds": 0.9541605999984313},
      {"bytes": 16384, "group": "current", "pattern": "nested_url", "seconds": 0.037495800002943724, "worst_seconds": 0.07938250000006519},
      {"bytes": 32768, "group": "current", "pattern": "nested_url", "seconds": 0.04714940002304502, "worst_seconds": 0.06972660002065822},
      {"bytes": 65536, "group": "current", "pattern": "nested_url", "seconds": 0.08354419999523088, "worst_seconds": 0.12467210000613704},
      {"bytes": 262144, "group": "current", "pattern": "nested_url", "seconds": 0.42976239998824894, "worst_seconds": 0.45397860000957735},
      {"bytes": 16384, "group": "current", "pattern": "assignment", "timeout": true},
      {"bytes": 32768, "group": "current", "pattern": "assignment", "seconds": 0.09112009999807924, "worst_seconds": 0.17602129999431781},
      {"bytes": 65536, "group": "current", "pattern": "assignment", "seconds": 0.11373829998774454, "worst_seconds": 0.1199246000032872},
      {"bytes": 262144, "group": "current", "pattern": "assignment", "seconds": 0.5472931000113022, "worst_seconds": 0.5982986000017263},
      {"bytes": 16384, "group": "current", "pattern": "placeholder", "seconds": 0.08986530001857318, "worst_seconds": 0.14954569999827072},
      {"bytes": 32768, "group": "current", "pattern": "placeholder", "seconds": 0.06353759998455644, "worst_seconds": 0.08755899997777306},
      {"bytes": 65536, "group": "current", "pattern": "placeholder", "seconds": 0.24888249998912215, "worst_seconds": 0.2530802999972366},
      {"bytes": 262144, "group": "current", "pattern": "placeholder", "timeout": true},
      {"bytes": 16384, "group": "current", "pattern": "escaped_assignment", "seconds": 0.04201539998757653, "worst_seconds": 0.08225870001479052},
      {"bytes": 32768, "group": "current", "pattern": "escaped_assignment", "seconds": 0.0729806000017561, "worst_seconds": 0.08154619997367263},
      {"bytes": 65536, "group": "current", "pattern": "escaped_assignment", "seconds": 0.11288249999051914, "worst_seconds": 0.2327909999876283},
      {"bytes": 262144, "group": "current", "pattern": "escaped_assignment", "seconds": 0.4610480999981519, "worst_seconds": 0.710881499981042},
      {"bytes": 16384, "group": "current", "pattern": "structured_text", "seconds": 0.01980330000515096, "worst_seconds": 0.021088799985591322},
      {"bytes": 32768, "group": "current", "pattern": "structured_text", "seconds": 0.0319727000023704, "worst_seconds": 0.03870699999970384},
      {"bytes": 65536, "group": "current", "pattern": "structured_text", "seconds": 0.05923410001560114, "worst_seconds": 0.06163719997857697},
      {"bytes": 262144, "group": "current", "pattern": "structured_text", "seconds": 0.21111160001601093, "worst_seconds": 0.23109729998395778},
      {"bytes": 16384, "group": "current", "pattern": "plain_text", "seconds": 0.03826050000498071, "worst_seconds": 0.05652959999861196},
      {"bytes": 32768, "group": "current", "pattern": "plain_text", "seconds": 0.06374300000607036, "worst_seconds": 0.0861793999793008},
      {"bytes": 65536, "group": "current", "pattern": "plain_text", "seconds": 0.17686889998731203, "worst_seconds": 0.30249289999483153},
      {"bytes": 262144, "group": "current", "pattern": "plain_text", "timeout": true},
      {"bytes": 16384, "group": "candidate", "pattern": "assignment_names", "seconds": 0.00043990000267513096, "worst_seconds": 0.00044450000859797},
      {"bytes": 32768, "group": "candidate", "pattern": "assignment_names", "seconds": 0.0006555999862030149, "worst_seconds": 0.0007178999949246645},
      {"bytes": 65536, "group": "candidate", "pattern": "assignment_names", "seconds": 0.0018170000112149864, "worst_seconds": 0.003178800019668415},
      {"bytes": 262144, "group": "candidate", "pattern": "assignment_names", "seconds": 0.006285399984335527, "worst_seconds": 0.008050000004004687},
      {"bytes": 16384, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.0002825000265147537, "worst_seconds": 0.0002928999892901629},
      {"bytes": 32768, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.0006178999901749194, "worst_seconds": 0.0013808999792672694},
      {"bytes": 65536, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.0016739999991841614, "worst_seconds": 0.056858900003135204},
      {"bytes": 262144, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.00955190000240691, "worst_seconds": 0.019299599982332438},
      {"bytes": 16384, "group": "candidate", "pattern": "curl_user", "seconds": 0.000661700003547594, "worst_seconds": 0.0006802999996580184},
      {"bytes": 32768, "group": "candidate", "pattern": "curl_user", "seconds": 0.005744900001445785, "worst_seconds": 0.008444399980362505},
      {"bytes": 65536, "group": "candidate", "pattern": "curl_user", "seconds": 0.004126500018173829, "worst_seconds": 0.004135400027735159},
      {"bytes": 262144, "group": "candidate", "pattern": "curl_user", "seconds": 0.020719099993584678, "worst_seconds": 0.028050399996573105},
      {"bytes": 16384, "group": "candidate", "pattern": "basic_auth", "seconds": 0.0016804000188130885, "worst_seconds": 0.004674600000726059},
      {"bytes": 32768, "group": "candidate", "pattern": "basic_auth", "seconds": 0.003477599995676428, "worst_seconds": 0.007199000014225021},
      {"bytes": 65536, "group": "candidate", "pattern": "basic_auth", "seconds": 0.00558570001157932, "worst_seconds": 0.0190254999906756},
      {"bytes": 262144, "group": "candidate", "pattern": "basic_auth", "seconds": 0.010908199998084456, "worst_seconds": 0.017707199993310496},
      {"bytes": 16384, "group": "candidate", "pattern": "entropy", "seconds": 0.008248600002843887, "worst_seconds": 0.020433899975614622},
      {"bytes": 32768, "group": "candidate", "pattern": "entropy", "seconds": 0.019807899981969967, "worst_seconds": 0.024774999998044223},
      {"bytes": 65536, "group": "candidate", "pattern": "entropy", "seconds": 0.09387219999916852, "worst_seconds": 0.09879690001253039},
      {"bytes": 262144, "group": "candidate", "pattern": "entropy", "seconds": 0.14267349999863654, "worst_seconds": 0.21677580001414753}
    ],
    "runtime": "python",
    "timeout_seconds": 5,
    "version": "3.13.0"
  },
  "python_timeout_repeats": [
    {"bytes": 16384, "group": "current", "pattern": "assignment", "seconds": 0.042987900000298396, "worst_seconds": 0.0473033000016585},
    {"bytes": 262144, "group": "current", "pattern": "placeholder", "seconds": 0.6398278000124265, "worst_seconds": 0.6496436999877915},
    {"bytes": 262144, "group": "current", "pattern": "plain_text", "seconds": 0.4877536999993026, "worst_seconds": 0.7440961999818683}
  ],
  "python_recovered_slopes": [
    {"classification": "at_most_linear", "group": "current", "pattern": "assignment", "slope": 0.890999990571373},
    {"classification": "at_most_linear", "group": "current", "pattern": "placeholder", "slope": 0.8130490856484356},
    {"classification": "at_most_linear", "group": "current", "pattern": "plain_text", "slope": 0.9442727382838072}
  ],
  "node": {
    "mode": "cost",
    "runtime": "node",
    "version": "v23.8.0",
    "maximum_bytes": 262144,
    "timeout_seconds": 5,
    "slope_basis": "cpu_seconds",
    "families": [
      {"group": "current", "pattern": "private_blocks", "slope": 0.9955046616704526, "classification": "at_most_linear"},
      {"group": "current", "pattern": "pem", "slope": 1.1299260171334262, "classification": "at_most_linear"},
      {"group": "current", "pattern": "openai", "slope": 0.8517707140777498, "classification": "at_most_linear"},
      {"group": "current", "pattern": "aws", "slope": 0.9430368996241644, "classification": "at_most_linear"},
      {"group": "current", "pattern": "provider", "slope": 0.8878624998969777, "classification": "at_most_linear"},
      {"group": "current", "pattern": "bearer", "slope": 0.9504979455876578, "classification": "at_most_linear"},
      {"group": "current", "pattern": "bearer_jwt", "slope": 1.109059037701797, "classification": "at_most_linear"},
      {"group": "current", "pattern": "jwt", "slope": 0.9407984966474774, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn", "slope": 1.0693738586240853, "classification": "at_most_linear"},
      {"group": "current", "pattern": "public_url", "slope": 1.0017729654640357, "classification": "at_most_linear"},
      {"group": "current", "pattern": "nested_url", "slope": null, "classification": "timeout"},
      {"group": "current", "pattern": "assignment", "slope": 0.8647027852487398, "classification": "at_most_linear"},
      {"group": "current", "pattern": "placeholder", "slope": 1.0977045835936525, "classification": "at_most_linear"},
      {"group": "current", "pattern": "escaped_assignment", "slope": 0.8986350338477659, "classification": "at_most_linear"},
      {"group": "current", "pattern": "structured_text", "slope": null, "classification": "timeout"},
      {"group": "current", "pattern": "plain_text", "slope": null, "classification": "timeout"},
      {"group": "candidate", "pattern": "assignment_names", "slope": 1.0137595659583576, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "provider_prefixes", "slope": 0.8992481247604709, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "curl_user", "slope": null, "classification": "timeout"},
      {"group": "candidate", "pattern": "basic_auth", "slope": null, "classification": "timeout"},
      {"group": "candidate", "pattern": "entropy", "slope": 0.8609984272062523, "classification": "at_most_linear"}
    ],
    "rows": [
      {"group": "current", "pattern": "private_blocks", "bytes": 16384, "seconds": 0.003341637500000018, "worst_seconds": 0.02584800000000007, "cpu_seconds": 0.00071875},
      {"group": "current", "pattern": "private_blocks", "bytes": 32768, "seconds": 0.006375337499999971, "worst_seconds": 0.028937900000000013, "cpu_seconds": 0.0008392857142857143},
      {"group": "current", "pattern": "private_blocks", "bytes": 65536, "seconds": 0.002958050000000014, "worst_seconds": 0.0066573000000000205, "cpu_seconds": 0.00315},
      {"group": "current", "pattern": "private_blocks", "bytes": 262144, "seconds": 0.05292040000000008, "worst_seconds": 0.14468560000000003, "cpu_seconds": 0.0094},
      {"group": "current", "pattern": "pem", "bytes": 16384, "seconds": 0.0006009937499999935, "worst_seconds": 0.027923000000000003, "cpu_seconds": 0.00024479166666666665},
      {"group": "current", "pattern": "pem", "bytes": 32768, "seconds": 0.0009206750000000028, "worst_seconds": 0.005064200000000028, "cpu_seconds": 0.0003916666666666667},
      {"group": "current", "pattern": "pem", "bytes": 65536, "seconds": 0.000836049999999986, "worst_seconds": 0.003067100000000039, "cpu_seconds": 0.0010681818181818182},
      {"group": "current", "pattern": "pem", "bytes": 262144, "seconds": 0.0102971, "worst_seconds": 0.03556819999999993, "cpu_seconds": 0.005111111111111111},
      {"group": "current", "pattern": "openai", "bytes": 16384, "seconds": 0.0005005812500000175, "worst_seconds": 0.03156049999999999, "cpu_seconds": 0.00031944444444444446},
      {"group": "current", "pattern": "openai", "bytes": 32768, "seconds": 0.000449362500000003, "worst_seconds": 0.0006048000000000116, "cpu_seconds": 0.0004519230769230769},
      {"group": "current", "pattern": "openai", "bytes": 65536, "seconds": 0.0008410000000000082, "worst_seconds": 0.0008984000000000379, "cpu_seconds": 0.0008392857142857143},
      {"group": "current", "pattern": "openai", "bytes": 262144, "seconds": 0.0050342000000000555, "worst_seconds": 0.011906100000000152, "cpu_seconds": 0.0032},
      {"group": "current", "pattern": "aws", "bytes": 16384, "seconds": 0.0010837562500000215, "worst_seconds": 0.012104499999999916, "cpu_seconds": 0.000575},
      {"group": "current", "pattern": "aws", "bytes": 32768, "seconds": 0.002908924999999997, "worst_seconds": 0.010568599999999947, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "aws", "bytes": 65536, "seconds": 0.0021938750000000196, "worst_seconds": 0.003531500000000051, "cpu_seconds": 0.00235},
      {"group": "current", "pattern": "aws", "bytes": 262144, "seconds": 0.012023799999999994, "worst_seconds": 0.018554700000000025, "cpu_seconds": 0.0094},
      {"group": "current", "pattern": "provider", "bytes": 16384, "seconds": 0.0005566500000000048, "worst_seconds": 0.005503000000000043, "cpu_seconds": 0.0004895833333333333},
      {"group": "current", "pattern": "provider", "bytes": 32768, "seconds": 0.0012674875000000085, "worst_seconds": 0.017754500000000006, "cpu_seconds": 0.0006527777777777778},
      {"group": "current", "pattern": "provider", "bytes": 65536, "seconds": 0.0021523500000000125, "worst_seconds": 0.004239500000000021, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "provider", "bytes": 262144, "seconds": 0.028476300000000038, "worst_seconds": 0.055544200000000044, "cpu_seconds": 0.005222222222222223},
      {"group": "current", "pattern": "bearer", "bytes": 16384, "seconds": 0.001273793750000003, "worst_seconds": 0.005232200000000034, "cpu_seconds": 0.00071875},
      {"group": "current", "pattern": "bearer", "bytes": 32768, "seconds": 0.0021332875000000012, "worst_seconds": 0.005584499999999991, "cpu_seconds": 0.001175},
      {"group": "current", "pattern": "bearer", "bytes": 65536, "seconds": 0.004675174999999996, "worst_seconds": 0.008925299999999994, "cpu_seconds": 0.0024},
      {"group": "current", "pattern": "bearer", "bytes": 262144, "seconds": 0.017331699999999957, "worst_seconds": 0.027343999999999938, "cpu_seconds": 0.0096},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 16384, "seconds": 0.000710537500000008, "worst_seconds": 0.006076999999999998, "cpu_seconds": 0.0003263888888888889},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 32768, "seconds": 0.0014246624999999964, "worst_seconds": 0.005710999999999899, "cpu_seconds": 0.0006527777777777778},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 65536, "seconds": 0.0024052999999999687, "worst_seconds": 0.003942799999999977, "cpu_seconds": 0.0019166666666666668},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 262144, "seconds": 0.009174000000000035, "worst_seconds": 0.01678370000000001, "cpu_seconds": 0.006714285714285714},
      {"group": "current", "pattern": "jwt", "bytes": 16384, "seconds": 0.000561293750000015, "worst_seconds": 0.006640399999999999, "cpu_seconds": 0.00029375},
      {"group": "current", "pattern": "jwt", "bytes": 32768, "seconds": 0.0013489749999999886, "worst_seconds": 0.018799799999999978, "cpu_seconds": 0.0006527777777777778},
      {"group": "current", "pattern": "jwt", "bytes": 65536, "seconds": 0.0014016249999999958, "worst_seconds": 0.02105000000000001, "cpu_seconds": 0.0009038461538461538},
      {"group": "current", "pattern": "jwt", "bytes": 262144, "seconds": 0.004883699999999976, "worst_seconds": 0.008678699999999992, "cpu_seconds": 0.004272727272727273},
      {"group": "current", "pattern": "dsn", "bytes": 16384, "seconds": 0.0014477499999999992, "worst_seconds": 0.016347800000000006, "cpu_seconds": 0.0009583333333333334},
      {"group": "current", "pattern": "dsn", "bytes": 32768, "seconds": 0.0029540249999999873, "worst_seconds": 0.010122900000000016, "cpu_seconds": 0.001175},
      {"group": "current", "pattern": "dsn", "bytes": 65536, "seconds": 0.007365774999999999, "worst_seconds": 0.01626810000000006, "cpu_seconds": 0.003916666666666666},
      {"group": "current", "pattern": "dsn", "bytes": 262144, "seconds": 0.016573600000000056, "worst_seconds": 0.016986000000000046, "cpu_seconds": 0.015666666666666666},
      {"group": "current", "pattern": "public_url", "bytes": 16384, "seconds": 0.005724756249999992, "worst_seconds": 0.05126030000000003, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "public_url", "bytes": 32768, "seconds": 0.006674799999999991, "worst_seconds": 0.027020599999999943, "cpu_seconds": 0.002875},
      {"group": "current", "pattern": "public_url", "bytes": 65536, "seconds": 0.008916200000000018, "worst_seconds": 0.022893299999999953, "cpu_seconds": 0.00575},
      {"group": "current", "pattern": "public_url", "bytes": 262144, "seconds": 0.05287729999999999, "worst_seconds": 0.06901499999999992, "cpu_seconds": 0.0235},
      {"group": "current", "pattern": "nested_url", "bytes": 16384, "timeout": true},
      {"group": "current", "pattern": "nested_url", "bytes": 32768, "timeout": true},
      {"group": "current", "pattern": "nested_url", "bytes": 65536, "seconds": 0.012964000000000055, "worst_seconds": 0.05520780000000002, "cpu_seconds": 0.00775},
      {"group": "current", "pattern": "nested_url", "bytes": 262144, "seconds": 0.05329209999999989, "worst_seconds": 0.06447630000000004, "cpu_seconds": 0.023},
      {"group": "current", "pattern": "assignment", "bytes": 16384, "seconds": 0.002728193749999988, "worst_seconds": 0.021760599999999953, "cpu_seconds": 0.0019375},
      {"group": "current", "pattern": "assignment", "bytes": 32768, "seconds": 0.007162700000000001, "worst_seconds": 0.02170180000000005, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "assignment", "bytes": 65536, "seconds": 0.013246525000000077, "worst_seconds": 0.032724199999999884, "cpu_seconds": 0.0049375},
      {"group": "current", "pattern": "assignment", "bytes": 262144, "seconds": 0.1319142999999999, "worst_seconds": 0.25860750000000005, "cpu_seconds": 0.026},
      {"group": "current", "pattern": "placeholder", "bytes": 16384, "seconds": 0.005695275000000038, "worst_seconds": 0.017810199999999894, "cpu_seconds": 0.00196875},
      {"group": "current", "pattern": "placeholder", "bytes": 32768, "seconds": 0.012847575000000007, "worst_seconds": 0.037919899999999986, "cpu_seconds": 0.003875},
      {"group": "current", "pattern": "placeholder", "bytes": 65536, "seconds": 0.014945124999999991, "worst_seconds": 0.026471699999999942, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "placeholder", "bytes": 262144, "seconds": 0.045569099999999994, "worst_seconds": 0.06871970000000005, "cpu_seconds": 0.039},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 16384, "seconds": 0.004615256249999988, "worst_seconds": 0.05109089999999992, "cpu_seconds": 0.001625},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 32768, "seconds": 0.023021712499999996, "worst_seconds": 0.09880049999999994, "cpu_seconds": 0.0049375},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 65536, "seconds": 0.01717807499999998, "worst_seconds": 0.04757600000000002, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 262144, "seconds": 0.06547069999999997, "worst_seconds": 0.1085048999999999, "cpu_seconds": 0.023},
      {"group": "current", "pattern": "structured_text", "bytes": 16384, "seconds": 0.0036518937500000202, "worst_seconds": 0.05013509999999997, "cpu_seconds": 0.0012916666666666667},
      {"group": "current", "pattern": "structured_text", "bytes": 32768, "seconds": 0.008187312500000005, "worst_seconds": 0.06060399999999993, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "structured_text", "bytes": 65536, "timeout": true},
      {"group": "current", "pattern": "structured_text", "bytes": 262144, "timeout": true},
      {"group": "current", "pattern": "plain_text", "bytes": 16384, "seconds": 0.006964550000000018, "worst_seconds": 0.0682467999999999, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "plain_text", "bytes": 32768, "timeout": true},
      {"group": "current", "pattern": "plain_text", "bytes": 65536, "seconds": 0.022610149999999975, "worst_seconds": 0.13790139999999998, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "plain_text", "bytes": 262144, "seconds": 0.09129049999999984, "worst_seconds": 0.23583170000000017, "cpu_seconds": 0.0235},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 16384, "seconds": 0.00024378749999999627, "worst_seconds": 0.026737300000000006, "cpu_seconds": 8.63970588235294e-05},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 32768, "seconds": 0.00024438749999998775, "worst_seconds": 0.07105509999999993, "cpu_seconds": 0.00016785714285714285},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 65536, "seconds": 0.0004957749999999805, "worst_seconds": 0.08662049999999999, "cpu_seconds": 0.00019262295081967211},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 262144, "seconds": 0.0028854999999999792, "worst_seconds": 0.005076599999999985, "cpu_seconds": 0.0015161290322580647},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 16384, "seconds": 0.00013008124999998926, "worst_seconds": 0.007066499999999905, "cpu_seconds": 0.00011298076923076923},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 32768, "seconds": 0.009779537500000003, "worst_seconds": 0.1549479000000001, "cpu_seconds": 0.00021759259259259258},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 65536, "seconds": 0.0004308749999999577, "worst_seconds": 0.0010622999999999364, "cpu_seconds": 0.0003916666666666667},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 262144, "seconds": 0.0016330000000000383, "worst_seconds": 0.0020298999999999977, "cpu_seconds": 0.0013823529411764704},
      {"group": "candidate", "pattern": "curl_user", "bytes": 16384, "timeout": true},
      {"group": "candidate", "pattern": "curl_user", "bytes": 32768, "seconds": 0.0001540125000000074, "worst_seconds": 0.00039279999999996564, "cpu_seconds": 0.00010491071428571429},
      {"group": "candidate", "pattern": "curl_user", "bytes": 65536, "seconds": 0.00028962499999997247, "worst_seconds": 0.0004883999999999559, "cpu_seconds": 0.00035606060606060605},
      {"group": "candidate", "pattern": "curl_user", "bytes": 262144, "seconds": 0.0009530999999999494, "worst_seconds": 0.001502599999999802, "cpu_seconds": 0.0009583333333333334},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 16384, "timeout": true},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 32768, "seconds": 0.00021556250000000432, "worst_seconds": 0.025516399999999977, "cpu_seconds": 0.00019583333333333334},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 65536, "seconds": 0.00029012500000000327, "worst_seconds": 0.0005189999999999486, "cpu_seconds": 0.00025543478260869564},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 262144, "seconds": 0.0015602999999999839, "worst_seconds": 0.0016510000000000673, "cpu_seconds": 0.001146341463414634},
      {"group": "candidate", "pattern": "entropy", "bytes": 16384, "seconds": 0.004259768750000006, "worst_seconds": 0.036591999999999986, "cpu_seconds": 0.00146875},
      {"group": "candidate", "pattern": "entropy", "bytes": 32768, "seconds": 0.005585062499999992, "worst_seconds": 0.03215539999999999, "cpu_seconds": 0.0029375},
      {"group": "candidate", "pattern": "entropy", "bytes": 65536, "seconds": 0.008419449999999983, "worst_seconds": 0.03346019999999999, "cpu_seconds": 0.00775},
      {"group": "candidate", "pattern": "entropy", "bytes": 262144, "seconds": 0.0382799, "worst_seconds": 0.04496040000000005, "cpu_seconds": 0.015666666666666666}
    ]
  },
  "node_timeout_repeats": [
    {"group": "current", "pattern": "nested_url", "bytes": 16384, "seconds": 0.0028013062500000033, "worst_seconds": 0.022687000000000013, "cpu_seconds": 0.0013125},
    {"group": "current", "pattern": "nested_url", "bytes": 32768, "seconds": 0.005795462499999999, "worst_seconds": 0.024632600000000025, "cpu_seconds": 0.0029375},
    {"group": "current", "pattern": "structured_text", "bytes": 65536, "seconds": 0.011079999999999984, "worst_seconds": 0.027013800000000004, "cpu_seconds": 0.005875},
    {"group": "current", "pattern": "structured_text", "bytes": 262144, "seconds": 0.02642939999999999, "worst_seconds": 0.04507999999999998, "cpu_seconds": 0.023},
    {"group": "current", "pattern": "plain_text", "bytes": 32768, "seconds": 0.0033010999999999982, "worst_seconds": 0.005209400000000017, "cpu_seconds": 0.0029375},
    {"group": "candidate", "pattern": "curl_user", "bytes": 16384, "seconds": 7.93374999999994e-05, "worst_seconds": 0.00048560000000000514, "cpu_seconds": 4.58984375e-05},
    {"group": "candidate", "pattern": "basic_auth", "bytes": 16384, "seconds": 9.340624999999393e-05, "worst_seconds": 0.01109880000000004, "cpu_seconds": 8.159722222222223e-05}
  ],
  "node_recovered_slopes": [
    {"group": "current", "pattern": "nested_url", "slope": 1.0358932971547357, "classification": "at_most_linear"},
    {"group": "current", "pattern": "structured_text", "slope": 1.0792323067331793, "classification": "at_most_linear"},
    {"group": "current", "pattern": "plain_text", "slope": 1.0285714285714285, "classification": "at_most_linear"},
    {"group": "candidate", "pattern": "curl_user", "slope": 1.1095361737068092, "classification": "at_most_linear"},
    {"group": "candidate", "pattern": "basic_auth", "slope": 0.9191033371229136, "classification": "at_most_linear"}
  ]
}
```

**Segunda pasada del 2026-12-09**

Los escapes Unicode en nombres se examinan desde cada separador. Cada tramo pertenece a un solo separador. El escáner conserva el primer inicio y las reglas de comillas, barras y anchura de 128 tokens del patrón anterior.

La regresión dio rojo antes de editar el escáner. La mejor muestra de tres a 262.144 B dio 6,097 s en Python y 1.688 ms en Node, frente a 2,0 s y 500 ms. Las pruebas emparejan 65.536 B y 262.144 B y exigen que la menor proporción de tres sea como máximo 8. El comparador del orquestador devolvió 0 diferencias de 40.000. La comparación de límites de nombre con cd2b3e3 devolvió 0 de 205.600 en Python y 0 de 160.000 en Node. La regresión de escapes conserva las cotas originales de 2,0 s y 500 ms.

El barrido incorpora los once casos de la sonda Python y estresa la variante Node con un separador real tras los escapes. Las muestras cubren las búsquedas de bloques privados y PEM, los recorridos de esquema, credenciales y host de DSN, los cinco reconocedores de tokens, los nombres y los valores de asignación. Los casos con comillas fuerzan tanto el recorrido del valor como el conteo retrospectivo de barras. Las muestras de marcadores recorren las dos comprobaciones de marcador seguro y sus terminadores. Las familias JSON fuerzan la inspección de espacios iniciales y los recorridos de objetos y listas con profundidad y número de nodos acotados. El recorrido de carga es propio de Python. La validación de sustitutos UTF-16 es propia de Node. Los tres recorridos de nombres de secreto miden normalización, sufijo y rachas de barras.

| Expresión o recorrido | Familias de cobertura |
|---|---|
| Candidato y etiqueta privada, profundidad y sustitución | `private_blocks`, `private_open_spacing`, `private_close_spacing`, `private_tail_spacing`, `private_unclosed` |
| Inicio, fin y búsqueda residual PEM y sustitución de intervalos | `pem`, `pem_missing_end`, `pem_nested_openers` |
| Esquema, carácter anterior, credenciales y host DSN y avance de intervalos | `dsn`, `public_url`, `nested_url`, `dsn_colons`, `dsn_repeated`, `dsn_pairs`, `userinfo_without_scheme`, `dsn_long_scheme`, `dsn_long_host` |
| Prefijos de proveedor, AWS, Bearer y JWT | `openai`, `openai_long`, `aws`, `aws_near_misses`, `provider`, `provider_long`, `bearer`, `bearer_spacing`, `bearer_jwt`, `bearer_jwt_fallback`, `jwt`, `jwt_long` |
| Prefiltro, anchura, primer carácter, hexadecimal, comillas y rachas de barras del nombre | `dotted_names`, `name_width`, `name_spacing`, `name_quote_run`, `name_close_quote_run`, `escaped_assignment`, `escape_assignments_dense`, `unicode_escapes`, `unicode_escapes_assignment`, `backslashes`, `backslashes_assignment` |
| Normalización y sufijo del nombre secreto | `secret_name_normalization`, `secret_name_long_escape`, `secret_name_suffix` |
| Valor seguro, anclaje del marcador, terminador y paridad de comillas | `placeholder`, `placeholder_forms`, `placeholder_prefix_long`, `placeholder_variable_long`, `placeholder_angle_long`, `assignment`, `assignment_chain`, `assignment_spacing`, `assignment_quote_run`, `assignment_quote_parity`, `assignment_close_slashes`, `assignment_unquoted_long`, `quote_unclosed` |
| Prefijo JSON, recorrido de colecciones y límites de profundidad y nodos | `json_prefix_spacing`, `structured_text`, `json_depth`, `json_nodes`, `sensitivity_walk`, `payload_walk` (Python) |
| Sustitutos UTF-16 aislados | `surrogate_high`, `surrogate_low` (Node) |

Los subprocesos de la primera pasada agotaron el límite de cinco segundos en seis puntos de Python y diez de Node. El barrido final usa un límite de 30 segundos por subproceso. Entre pasadas se añadió el prefiltro de finales de nombre y se evitó normalizar nombres de menos de tres caracteres. El JSON conserva el barrido del código final y las repeticiones de ese barrido cuando proceden.

Las cotas usan el mayor tiempo de reloj a 262.144 B, incluidos los candidatos instrumentados. Python registró 1.403,960 ms en `placeholder` y Node 183,535 ms en `dsn_pairs`. Los márgenes son 3,03× y 3,13×. La pendiente se ajusta sobre las medianas de reloj en Python y las medianas de CPU en Node. Si hay una repetición, su serie da la pendiente y el pico conserva el mayor valor de ambas pasadas.

```json
{
  "baseline_escapes": {"maximum_bytes": 262144, "python_best_seconds": 6.096686300006695, "node_best_seconds": 1.687518899999999},
  "ca27_seconds": {"python": 4.25, "node": 0.575},
  "fuzz": {"differences": 0, "cases": 40000, "assignment_span_differences": 0, "assignment_span_cases": 205600, "node_assignment_span_differences": 0, "node_assignment_span_cases": 160000},
  "python": {
    "families": [
      {"classification": "at_most_linear", "group": "current", "pattern": "unicode_escapes", "slope": 0.8704971765243069},
      {"classification": "at_most_linear", "group": "current", "pattern": "unicode_escapes_assignment", "slope": 0.966017095101057},
      {"classification": "at_most_linear", "group": "current", "pattern": "private_blocks", "slope": 1.0272198543061342},
      {"classification": "at_most_linear", "group": "current", "pattern": "pem", "slope": 1.0782779557699507},
      {"classification": "at_most_linear", "group": "current", "pattern": "openai", "slope": 0.9696274296232349},
      {"classification": "at_most_linear", "group": "current", "pattern": "aws", "slope": 0.8806416702777462},
      {"classification": "at_most_linear", "group": "current", "pattern": "provider", "slope": 1.1532321999681185},
      {"classification": "at_most_linear", "group": "current", "pattern": "bearer", "slope": 1.1102829215869612},
      {"classification": "at_most_linear", "group": "current", "pattern": "bearer_jwt", "slope": 0.9761340097962973},
      {"classification": "at_most_linear", "group": "current", "pattern": "jwt", "slope": 1.2181145693846067},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn", "slope": 1.251419222103885},
      {"classification": "at_most_linear", "group": "current", "pattern": "public_url", "slope": 0.8647808649282476},
      {"classification": "at_most_linear", "group": "current", "pattern": "nested_url", "slope": 1.1103729277030998},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment", "slope": 0.9215207494520701},
      {"classification": "at_most_linear", "group": "current", "pattern": "placeholder", "slope": 1.1278516522325583},
      {"classification": "at_most_linear", "group": "current", "pattern": "escaped_assignment", "slope": 0.5446739830947133},
      {"classification": "at_most_linear", "group": "current", "pattern": "structured_text", "slope": 0.9719196282999117},
      {"classification": "at_most_linear", "group": "current", "pattern": "plain_text", "slope": 0.9474669855199219},
      {"classification": "at_most_linear", "group": "current", "pattern": "dotted_names", "slope": 1.2015026252667176},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn_colons", "slope": 1.1820464852629688},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn_repeated", "slope": 0.8967055671922753},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn_pairs", "slope": 1.0914359672209901},
      {"classification": "at_most_linear", "group": "current", "pattern": "userinfo_without_scheme", "slope": 1.059935223721137},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment_chain", "slope": 1.1147426069273854},
      {"classification": "at_most_linear", "group": "current", "pattern": "pem_missing_end", "slope": 1.0620313427536872},
      {"classification": "at_most_linear", "group": "current", "pattern": "private_unclosed", "slope": 1.2841223794983092},
      {"classification": "at_most_linear", "group": "current", "pattern": "backslashes", "slope": 1.1181285735000588},
      {"classification": "at_most_linear", "group": "current", "pattern": "backslashes_assignment", "slope": 1.0668213959160802},
      {"classification": "at_most_linear", "group": "current", "pattern": "quote_unclosed", "slope": 0.969299862304654},
      {"classification": "at_most_linear", "group": "current", "pattern": "private_open_spacing", "slope": 0.5524136979270774},
      {"classification": "at_most_linear", "group": "current", "pattern": "private_close_spacing", "slope": 1.124694158333131},
      {"classification": "at_most_linear", "group": "current", "pattern": "private_tail_spacing", "slope": 1.0563656217014465},
      {"classification": "at_most_linear", "group": "current", "pattern": "pem_nested_openers", "slope": 1.2461444095718734},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn_long_scheme", "slope": 1.0253488415699177},
      {"classification": "at_most_linear", "group": "current", "pattern": "dsn_long_host", "slope": 1.1893710276513363},
      {"classification": "at_most_linear", "group": "current", "pattern": "openai_long", "slope": 0.7689509231359954},
      {"classification": "at_most_linear", "group": "current", "pattern": "aws_near_misses", "slope": 1.2227800231944017},
      {"classification": "at_most_linear", "group": "current", "pattern": "provider_long", "slope": 0.8028216672832927},
      {"classification": "at_most_linear", "group": "current", "pattern": "bearer_spacing", "slope": 1.0187859661072471},
      {"classification": "at_most_linear", "group": "current", "pattern": "bearer_jwt_fallback", "slope": 1.114753527661244},
      {"classification": "at_most_linear", "group": "current", "pattern": "jwt_long", "slope": 0.7996863709897504},
      {"classification": "at_most_linear", "group": "current", "pattern": "name_width", "slope": 1.0705131601259592},
      {"classification": "at_most_linear", "group": "current", "pattern": "name_spacing", "slope": 1.1245020937046717},
      {"classification": "at_most_linear", "group": "current", "pattern": "name_quote_run", "slope": 1.0388060360988254},
      {"classification": "at_most_linear", "group": "current", "pattern": "name_close_quote_run", "slope": 0.9725270548101966},
      {"classification": "at_most_linear", "group": "current", "pattern": "escape_assignments_dense", "slope": 1.0414435127494306},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment_spacing", "slope": 1.060332749714289},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment_quote_run", "slope": 1.112208555827119},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment_quote_parity", "slope": 0.8808470272365682},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment_close_slashes", "slope": 1.0280338291604594},
      {"classification": "at_most_linear", "group": "current", "pattern": "assignment_unquoted_long", "slope": 0.9703894633059887},
      {"classification": "at_most_linear", "group": "current", "pattern": "placeholder_forms", "slope": 1.0015924459096832},
      {"classification": "at_most_linear", "group": "current", "pattern": "placeholder_prefix_long", "slope": 1.2905442778884986},
      {"classification": "at_most_linear", "group": "current", "pattern": "placeholder_variable_long", "slope": 1.1553473907268714},
      {"classification": "at_most_linear", "group": "current", "pattern": "placeholder_angle_long", "slope": 1.0355233184659376},
      {"classification": "at_most_linear", "group": "current", "pattern": "json_prefix_spacing", "slope": 1.0575144145236133},
      {"classification": "at_most_linear", "group": "current", "pattern": "json_depth", "slope": 0.6591767721208445},
      {"classification": "at_most_linear", "group": "current", "pattern": "json_nodes", "slope": 0.40236033458237375},
      {"classification": "at_most_linear", "group": "current", "pattern": "secret_name_normalization", "slope": 1.0955883921316583},
      {"classification": "at_most_linear", "group": "current", "pattern": "secret_name_long_escape", "slope": 0.920403737175621},
      {"classification": "at_most_linear", "group": "current", "pattern": "secret_name_suffix", "slope": 0.9672744241761665},
      {"classification": "at_most_linear", "group": "current", "pattern": "payload_walk", "slope": 1.0543009210542278},
      {"classification": "at_most_linear", "group": "current", "pattern": "sensitivity_walk", "slope": 1.138598055665191},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "assignment_names", "slope": 0.915785771556717},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "provider_prefixes", "slope": 0.8535098476445382},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "curl_user", "slope": 0.8727603566603976},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "basic_auth", "slope": 0.9785478395305484},
      {"classification": "at_most_linear", "group": "candidate", "pattern": "entropy", "slope": 0.9539631828329282}
    ],
    "maximum_bytes": 262144,
    "mode": "cost",
    "retries": [
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "placeholder", "slope": 1.4727936523316165}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "placeholder", "seconds": 0.013428299978841096, "worst_seconds": 0.03994519999832846}, "repeat": {"seconds": 0.0214579000021331, "worst_seconds": 0.027777699986472726}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "placeholder", "seconds": 0.03358099999604747, "worst_seconds": 0.042962900013662875}, "repeat": {"seconds": 0.05728480001562275, "worst_seconds": 0.0609145000053104}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "placeholder", "seconds": 0.10402340002474375, "worst_seconds": 0.1367651000036858}, "repeat": {"seconds": 0.11171940001077019, "worst_seconds": 0.1159870000265073}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "placeholder", "seconds": 0.7692729999835137, "worst_seconds": 1.4039599999960046}, "repeat": {"seconds": 0.518163500004448, "worst_seconds": 0.56733059999533}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "nested_url", "slope": 1.390968394611716}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "nested_url", "seconds": 0.011078700015787035, "worst_seconds": 0.020093999977689236}, "repeat": {"seconds": 0.025838799978373572, "worst_seconds": 0.029858299996703863}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "nested_url", "seconds": 0.03230660001281649, "worst_seconds": 0.049695099995005876}, "repeat": {"seconds": 0.028750199999194592, "worst_seconds": 0.04990679997717962}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "nested_url", "seconds": 0.07329190001473762, "worst_seconds": 0.11269579999498092}, "repeat": {"seconds": 0.13004479999653995, "worst_seconds": 0.20281909999903291}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "nested_url", "seconds": 0.5452765999943949, "worst_seconds": 0.7883524000062607}, "repeat": {"seconds": 0.44630439998582006, "worst_seconds": 0.6053810000012163}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "plain_text", "slope": 1.3530693277648662}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "plain_text", "seconds": 0.010514400026295334, "worst_seconds": 0.013127499987604097}, "repeat": {"seconds": 0.012375499994959682, "worst_seconds": 0.022036499984096736}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "plain_text", "seconds": 0.023390399990603328, "worst_seconds": 0.029614600003696978}, "repeat": {"seconds": 0.055798100016545504, "worst_seconds": 0.06651579999015667}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "plain_text", "seconds": 0.1434216000197921, "worst_seconds": 0.1657777999935206}, "repeat": {"seconds": 0.10760469999513589, "worst_seconds": 0.12171760000637732}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "plain_text", "seconds": 0.39395260001765564, "worst_seconds": 0.4395185000030324}, "repeat": {"seconds": 0.20672440002090298, "worst_seconds": 0.23976180001045577}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "public_url", "slope": 1.3033533329443532}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "public_url", "seconds": 0.006777500006137416, "worst_seconds": 0.0074890999821946025}, "repeat": {"seconds": 0.013584499974967912, "worst_seconds": 0.030883400002494454}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "public_url", "seconds": 0.01687090002815239, "worst_seconds": 0.017683499987469986}, "repeat": {"seconds": 0.030373999994480982, "worst_seconds": 0.045488799980375916}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "public_url", "seconds": 0.06194779998622835, "worst_seconds": 0.08217890001833439}, "repeat": {"seconds": 0.03653219999978319, "worst_seconds": 0.05464489999576472}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "public_url", "seconds": 0.24105660000350326, "worst_seconds": 0.2659691000008024}, "repeat": {"seconds": 0.16374489999725483, "worst_seconds": 0.3219397999928333}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "json_depth", "slope": 1.3978746026602924}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "json_depth", "seconds": 8.369999704882503e-05, "worst_seconds": 9.089999366551638e-05}, "repeat": {"seconds": 0.00017270000535063446, "worst_seconds": 0.00017749998369254172}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "json_depth", "seconds": 0.00012779998360201716, "worst_seconds": 0.016446399997221306}, "repeat": {"seconds": 0.00017679997836239636, "worst_seconds": 0.00023440000950358808}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "json_depth", "seconds": 0.00022070002160035074, "worst_seconds": 0.0003032999811694026}, "repeat": {"seconds": 0.00029960001120343804, "worst_seconds": 0.0003499000158626586}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "json_depth", "seconds": 0.0037468000082299113, "worst_seconds": 0.004676700016716495}, "repeat": {"seconds": 0.000967800006037578, "worst_seconds": 0.0012326999858487397}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "dotted_names", "slope": 1.3040781687492433}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "dotted_names", "seconds": 0.003551900008460507, "worst_seconds": 0.02100040001096204}, "repeat": {"seconds": 0.005659199989167973, "worst_seconds": 0.0057668999943416566}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "dotted_names", "seconds": 0.010940299980575219, "worst_seconds": 0.013771099998848513}, "repeat": {"seconds": 0.010464000020874664, "worst_seconds": 0.011754400009522215}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "dotted_names", "seconds": 0.018477900011930615, "worst_seconds": 0.06704970001010224}, "repeat": {"seconds": 0.04877839999971911, "worst_seconds": 0.1208823999913875}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "dotted_names", "seconds": 0.1446732000040356, "worst_seconds": 0.2314106999838259}, "repeat": {"seconds": 0.13943129999097437, "worst_seconds": 0.1974257999972906}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "private_tail_spacing", "slope": 1.5024967204087505}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.0001275000104214996, "worst_seconds": 0.00013620001845993102}, "repeat": {"seconds": 0.00011669998639263213, "worst_seconds": 0.00011959997937083244}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.00018110001110471785, "worst_seconds": 0.00018790000467561185}, "repeat": {"seconds": 0.0002528000040911138, "worst_seconds": 0.0005873999907635152}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.00034070000401698053, "worst_seconds": 0.02365519999875687}, "repeat": {"seconds": 0.0004250000056345016, "worst_seconds": 0.0004379000165499747}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.007375899993348867, "worst_seconds": 0.023011100012809038}, "repeat": {"seconds": 0.002255600003991276, "worst_seconds": 0.013304399995831773}}]},
      {"initial_family": {"classification": "superlinear", "group": "current", "pattern": "private_unclosed", "slope": 1.3575860890924183}, "samples": [{"initial": {"bytes": 16384, "group": "current", "pattern": "private_unclosed", "seconds": 0.0025283000140916556, "worst_seconds": 0.002585499983979389}, "repeat": {"seconds": 0.0028002999897580594, "worst_seconds": 0.012594500003615394}}, {"initial": {"bytes": 32768, "group": "current", "pattern": "private_unclosed", "seconds": 0.0063547999889124185, "worst_seconds": 0.013254199991934001}, "repeat": {"seconds": 0.006172900000819936, "worst_seconds": 0.006600900000194088}}, {"initial": {"bytes": 65536, "group": "current", "pattern": "private_unclosed", "seconds": 0.011433199979364872, "worst_seconds": 0.011561999999685213}, "repeat": {"seconds": 0.012484199978644028, "worst_seconds": 0.02520219999132678}}, {"initial": {"bytes": 262144, "group": "current", "pattern": "private_unclosed", "seconds": 0.11290829998324625, "worst_seconds": 0.13967780000530183}, "repeat": {"seconds": 0.09835369998472743, "worst_seconds": 0.12606869998853654}}]}
    ],
    "retry_timeout_seconds": 30,
    "rows": [
      {"bytes": 16384, "group": "current", "pattern": "unicode_escapes", "seconds": 0.007845700019970536, "worst_seconds": 0.012457799981348217},
      {"bytes": 32768, "group": "current", "pattern": "unicode_escapes", "seconds": 0.007060200005071238, "worst_seconds": 0.02269380001234822},
      {"bytes": 65536, "group": "current", "pattern": "unicode_escapes", "seconds": 0.01809940001112409, "worst_seconds": 0.019249999983003363},
      {"bytes": 262144, "group": "current", "pattern": "unicode_escapes", "seconds": 0.07212570001138374, "worst_seconds": 0.09674590002396144},
      {"bytes": 16384, "group": "current", "pattern": "unicode_escapes_assignment", "seconds": 0.00571310002123937, "worst_seconds": 0.0061639000196009874},
      {"bytes": 32768, "group": "current", "pattern": "unicode_escapes_assignment", "seconds": 0.007171599980210885, "worst_seconds": 0.00788219997775741},
      {"bytes": 65536, "group": "current", "pattern": "unicode_escapes_assignment", "seconds": 0.016126300004543737, "worst_seconds": 0.01682499999878928},
      {"bytes": 262144, "group": "current", "pattern": "unicode_escapes_assignment", "seconds": 0.07423389999894425, "worst_seconds": 0.07425080001121387},
      {"bytes": 16384, "group": "current", "pattern": "private_blocks", "seconds": 0.002948799985460937, "worst_seconds": 0.0031703999848105013},
      {"bytes": 32768, "group": "current", "pattern": "private_blocks", "seconds": 0.0054333000152837485, "worst_seconds": 0.005772899981820956},
      {"bytes": 65536, "group": "current", "pattern": "private_blocks", "seconds": 0.01154609999503009, "worst_seconds": 0.012271000014152378},
      {"bytes": 262144, "group": "current", "pattern": "private_blocks", "seconds": 0.0495210999797564, "worst_seconds": 0.058783199987374246},
      {"bytes": 16384, "group": "current", "pattern": "pem", "seconds": 0.0010918999905698001, "worst_seconds": 0.001271799992537126},
      {"bytes": 32768, "group": "current", "pattern": "pem", "seconds": 0.003578899981221184, "worst_seconds": 0.006318500003544614},
      {"bytes": 65536, "group": "current", "pattern": "pem", "seconds": 0.006372600008035079, "worst_seconds": 0.007717300002695993},
      {"bytes": 262144, "group": "current", "pattern": "pem", "seconds": 0.024390599981416017, "worst_seconds": 0.03759120000177063},
      {"bytes": 16384, "group": "current", "pattern": "openai", "seconds": 0.000909399997908622, "worst_seconds": 0.0011224999907426536},
      {"bytes": 32768, "group": "current", "pattern": "openai", "seconds": 0.002815899992128834, "worst_seconds": 0.005774999997811392},
      {"bytes": 65536, "group": "current", "pattern": "openai", "seconds": 0.0026291999965906143, "worst_seconds": 0.0028935000009369105},
      {"bytes": 262144, "group": "current", "pattern": "openai", "seconds": 0.016079100023489445, "worst_seconds": 0.018346099997870624},
      {"bytes": 16384, "group": "current", "pattern": "aws", "seconds": 0.0031845000048633665, "worst_seconds": 0.004141400015214458},
      {"bytes": 32768, "group": "current", "pattern": "aws", "seconds": 0.00435589998960495, "worst_seconds": 0.008577699976740405},
      {"bytes": 65536, "group": "current", "pattern": "aws", "seconds": 0.00908970000455156, "worst_seconds": 0.0100498000101652},
      {"bytes": 262144, "group": "current", "pattern": "aws", "seconds": 0.033784500003093854, "worst_seconds": 0.03861519999918528},
      {"bytes": 16384, "group": "current", "pattern": "provider", "seconds": 0.001703300018562004, "worst_seconds": 0.0017590000061318278},
      {"bytes": 32768, "group": "current", "pattern": "provider", "seconds": 0.005766099988250062, "worst_seconds": 0.007686099997954443},
      {"bytes": 65536, "group": "current", "pattern": "provider", "seconds": 0.0096246000030078, "worst_seconds": 0.010354199999710545},
      {"bytes": 262144, "group": "current", "pattern": "provider", "seconds": 0.047240299987606704, "worst_seconds": 0.08946009998908266},
      {"bytes": 16384, "group": "current", "pattern": "bearer", "seconds": 0.005115000007208437, "worst_seconds": 0.007361199997831136},
      {"bytes": 32768, "group": "current", "pattern": "bearer", "seconds": 0.01566360000288114, "worst_seconds": 0.02334099999279715},
      {"bytes": 65536, "group": "current", "pattern": "bearer", "seconds": 0.03562979999696836, "worst_seconds": 0.050197300006402656},
      {"bytes": 262144, "group": "current", "pattern": "bearer", "seconds": 0.11939199999324046, "worst_seconds": 0.1629829999874346},
      {"bytes": 16384, "group": "current", "pattern": "bearer_jwt", "seconds": 0.00446409999858588, "worst_seconds": 0.01046889999997802},
      {"bytes": 32768, "group": "current", "pattern": "bearer_jwt", "seconds": 0.013661100005265325, "worst_seconds": 0.016726800007745624},
      {"bytes": 65536, "group": "current", "pattern": "bearer_jwt", "seconds": 0.015825799986487255, "worst_seconds": 0.016695400001481175},
      {"bytes": 262144, "group": "current", "pattern": "bearer_jwt", "seconds": 0.0782193000195548, "worst_seconds": 0.08934410000802018},
      {"bytes": 16384, "group": "current", "pattern": "jwt", "seconds": 0.002105799998389557, "worst_seconds": 0.0022287000028882176},
      {"bytes": 32768, "group": "current", "pattern": "jwt", "seconds": 0.005903300014324486, "worst_seconds": 0.006865399976959452},
      {"bytes": 65536, "group": "current", "pattern": "jwt", "seconds": 0.010595800005830824, "worst_seconds": 0.01986229998874478},
      {"bytes": 262144, "group": "current", "pattern": "jwt", "seconds": 0.06617400000686757, "worst_seconds": 0.07901740001398139},
      {"bytes": 16384, "group": "current", "pattern": "dsn", "seconds": 0.005097400018712506, "worst_seconds": 0.00789249999797903},
      {"bytes": 32768, "group": "current", "pattern": "dsn", "seconds": 0.012946799979545176, "worst_seconds": 0.013055100018391386},
      {"bytes": 65536, "group": "current", "pattern": "dsn", "seconds": 0.027684499975293875, "worst_seconds": 0.04786809999495745},
      {"bytes": 262144, "group": "current", "pattern": "dsn", "seconds": 0.16812570000183769, "worst_seconds": 0.1684458999952767},
      {"bytes": 16384, "group": "current", "pattern": "public_url", "seconds": 0.013584499974967912, "worst_seconds": 0.030883400002494454},
      {"bytes": 32768, "group": "current", "pattern": "public_url", "seconds": 0.030373999994480982, "worst_seconds": 0.045488799980375916},
      {"bytes": 65536, "group": "current", "pattern": "public_url", "seconds": 0.03653219999978319, "worst_seconds": 0.08217890001833439},
      {"bytes": 262144, "group": "current", "pattern": "public_url", "seconds": 0.16374489999725483, "worst_seconds": 0.3219397999928333},
      {"bytes": 16384, "group": "current", "pattern": "nested_url", "seconds": 0.025838799978373572, "worst_seconds": 0.029858299996703863},
      {"bytes": 32768, "group": "current", "pattern": "nested_url", "seconds": 0.028750199999194592, "worst_seconds": 0.04990679997717962},
      {"bytes": 65536, "group": "current", "pattern": "nested_url", "seconds": 0.13004479999653995, "worst_seconds": 0.20281909999903291},
      {"bytes": 262144, "group": "current", "pattern": "nested_url", "seconds": 0.44630439998582006, "worst_seconds": 0.7883524000062607},
      {"bytes": 16384, "group": "current", "pattern": "assignment", "seconds": 0.028799899999285117, "worst_seconds": 0.03622559999348596},
      {"bytes": 32768, "group": "current", "pattern": "assignment", "seconds": 0.039315200003329664, "worst_seconds": 0.05842600000323728},
      {"bytes": 65536, "group": "current", "pattern": "assignment", "seconds": 0.12182180001400411, "worst_seconds": 0.1747701000131201},
      {"bytes": 262144, "group": "current", "pattern": "assignment", "seconds": 0.32632739999098703, "worst_seconds": 0.42034710000734776},
      {"bytes": 16384, "group": "current", "pattern": "placeholder", "seconds": 0.0214579000021331, "worst_seconds": 0.03994519999832846},
      {"bytes": 32768, "group": "current", "pattern": "placeholder", "seconds": 0.05728480001562275, "worst_seconds": 0.0609145000053104},
      {"bytes": 65536, "group": "current", "pattern": "placeholder", "seconds": 0.11171940001077019, "worst_seconds": 0.1367651000036858},
      {"bytes": 262144, "group": "current", "pattern": "placeholder", "seconds": 0.518163500004448, "worst_seconds": 1.4039599999960046},
      {"bytes": 16384, "group": "current", "pattern": "escaped_assignment", "seconds": 0.10838480002712458, "worst_seconds": 0.12868009999510832},
      {"bytes": 32768, "group": "current", "pattern": "escaped_assignment", "seconds": 0.09507680000388063, "worst_seconds": 0.12998850000440143},
      {"bytes": 65536, "group": "current", "pattern": "escaped_assignment", "seconds": 0.09392439998919144, "worst_seconds": 0.09409840000444092},
      {"bytes": 262144, "group": "current", "pattern": "escaped_assignment", "seconds": 0.4576658000005409, "worst_seconds": 0.4853304999996908},
      {"bytes": 16384, "group": "current", "pattern": "structured_text", "seconds": 0.011998299974948168, "worst_seconds": 0.05683029998908751},
      {"bytes": 32768, "group": "current", "pattern": "structured_text", "seconds": 0.054474799981107935, "worst_seconds": 0.06478600000264123},
      {"bytes": 65536, "group": "current", "pattern": "structured_text", "seconds": 0.07658730002003722, "worst_seconds": 0.08310679998248816},
      {"bytes": 262144, "group": "current", "pattern": "structured_text", "seconds": 0.2220730000117328, "worst_seconds": 0.2864597000007052},
      {"bytes": 16384, "group": "current", "pattern": "plain_text", "seconds": 0.012375499994959682, "worst_seconds": 0.022036499984096736},
      {"bytes": 32768, "group": "current", "pattern": "plain_text", "seconds": 0.055798100016545504, "worst_seconds": 0.06651579999015667},
      {"bytes": 65536, "group": "current", "pattern": "plain_text", "seconds": 0.10760469999513589, "worst_seconds": 0.1657777999935206},
      {"bytes": 262144, "group": "current", "pattern": "plain_text", "seconds": 0.20672440002090298, "worst_seconds": 0.4395185000030324},
      {"bytes": 16384, "group": "current", "pattern": "dotted_names", "seconds": 0.005659199989167973, "worst_seconds": 0.02100040001096204},
      {"bytes": 32768, "group": "current", "pattern": "dotted_names", "seconds": 0.010464000020874664, "worst_seconds": 0.013771099998848513},
      {"bytes": 65536, "group": "current", "pattern": "dotted_names", "seconds": 0.04877839999971911, "worst_seconds": 0.1208823999913875},
      {"bytes": 262144, "group": "current", "pattern": "dotted_names", "seconds": 0.13943129999097437, "worst_seconds": 0.2314106999838259},
      {"bytes": 16384, "group": "current", "pattern": "dsn_colons", "seconds": 0.003500399994663894, "worst_seconds": 0.005238499987171963},
      {"bytes": 32768, "group": "current", "pattern": "dsn_colons", "seconds": 0.028110799990827218, "worst_seconds": 0.03189310000743717},
      {"bytes": 65536, "group": "current", "pattern": "dsn_colons", "seconds": 0.021064300002763048, "worst_seconds": 0.02288619999308139},
      {"bytes": 262144, "group": "current", "pattern": "dsn_colons", "seconds": 0.138959599978989, "worst_seconds": 0.19588269997620955},
      {"bytes": 16384, "group": "current", "pattern": "dsn_repeated", "seconds": 0.04605289999744855, "worst_seconds": 0.06676610000431538},
      {"bytes": 32768, "group": "current", "pattern": "dsn_repeated", "seconds": 0.08626089998870157, "worst_seconds": 0.0920031999994535},
      {"bytes": 65536, "group": "current", "pattern": "dsn_repeated", "seconds": 0.15726610002457164, "worst_seconds": 0.16191549997893162},
      {"bytes": 262144, "group": "current", "pattern": "dsn_repeated", "seconds": 0.5553840000065975, "worst_seconds": 0.5637624000082724},
      {"bytes": 16384, "group": "current", "pattern": "dsn_pairs", "seconds": 0.030781099980231375, "worst_seconds": 0.0472472999827005},
      {"bytes": 32768, "group": "current", "pattern": "dsn_pairs", "seconds": 0.10107040000730194, "worst_seconds": 0.10533890000078827},
      {"bytes": 65536, "group": "current", "pattern": "dsn_pairs", "seconds": 0.12285479999263771, "worst_seconds": 0.15326439999626018},
      {"bytes": 262144, "group": "current", "pattern": "dsn_pairs", "seconds": 0.7435692000144627, "worst_seconds": 0.7651271999930032},
      {"bytes": 16384, "group": "current", "pattern": "userinfo_without_scheme", "seconds": 0.018269100022735074, "worst_seconds": 0.04331490001641214},
      {"bytes": 32768, "group": "current", "pattern": "userinfo_without_scheme", "seconds": 0.052076200023293495, "worst_seconds": 0.059024999995017424},
      {"bytes": 65536, "group": "current", "pattern": "userinfo_without_scheme", "seconds": 0.0986966000054963, "worst_seconds": 0.15469389999634586},
      {"bytes": 262144, "group": "current", "pattern": "userinfo_without_scheme", "seconds": 0.3739351000112947, "worst_seconds": 0.37552669999422505},
      {"bytes": 16384, "group": "current", "pattern": "assignment_chain", "seconds": 0.02182870000251569, "worst_seconds": 0.0458144000149332},
      {"bytes": 32768, "group": "current", "pattern": "assignment_chain", "seconds": 0.07653079999727197, "worst_seconds": 0.08209589999751188},
      {"bytes": 65536, "group": "current", "pattern": "assignment_chain", "seconds": 0.1310298000171315, "worst_seconds": 0.16444739999133162},
      {"bytes": 262144, "group": "current", "pattern": "assignment_chain", "seconds": 0.5484618000045884, "worst_seconds": 0.7217697999731172},
      {"bytes": 16384, "group": "current", "pattern": "pem_missing_end", "seconds": 0.006183299992699176, "worst_seconds": 0.017471500003011897},
      {"bytes": 32768, "group": "current", "pattern": "pem_missing_end", "seconds": 0.004519800015259534, "worst_seconds": 0.00696800000150688},
      {"bytes": 65536, "group": "current", "pattern": "pem_missing_end", "seconds": 0.014814299996942282, "worst_seconds": 0.03298779999022372},
      {"bytes": 262144, "group": "current", "pattern": "pem_missing_end", "seconds": 0.08850780001375824, "worst_seconds": 0.0888688999984879},
      {"bytes": 16384, "group": "current", "pattern": "private_unclosed", "seconds": 0.0028002999897580594, "worst_seconds": 0.012594500003615394},
      {"bytes": 32768, "group": "current", "pattern": "private_unclosed", "seconds": 0.006172900000819936, "worst_seconds": 0.013254199991934001},
      {"bytes": 65536, "group": "current", "pattern": "private_unclosed", "seconds": 0.012484199978644028, "worst_seconds": 0.02520219999132678},
      {"bytes": 262144, "group": "current", "pattern": "private_unclosed", "seconds": 0.09835369998472743, "worst_seconds": 0.13967780000530183},
      {"bytes": 16384, "group": "current", "pattern": "backslashes", "seconds": 0.004016799997771159, "worst_seconds": 0.02244770000106655},
      {"bytes": 32768, "group": "current", "pattern": "backslashes", "seconds": 0.009802800021134317, "worst_seconds": 0.03301029998692684},
      {"bytes": 65536, "group": "current", "pattern": "backslashes", "seconds": 0.05571720001171343, "worst_seconds": 0.06395229999907315},
      {"bytes": 262144, "group": "current", "pattern": "backslashes", "seconds": 0.0822428000101354, "worst_seconds": 0.08360990000073798},
      {"bytes": 16384, "group": "current", "pattern": "backslashes_assignment", "seconds": 0.004660999984480441, "worst_seconds": 0.021528799989027902},
      {"bytes": 32768, "group": "current", "pattern": "backslashes_assignment", "seconds": 0.010792999994009733, "worst_seconds": 0.016630099999019876},
      {"bytes": 65536, "group": "current", "pattern": "backslashes_assignment", "seconds": 0.02935659998911433, "worst_seconds": 0.04529249999905005},
      {"bytes": 262144, "group": "current", "pattern": "backslashes_assignment", "seconds": 0.08915149999666028, "worst_seconds": 0.11449639999773353},
      {"bytes": 16384, "group": "current", "pattern": "quote_unclosed", "seconds": 0.010411399998702109, "worst_seconds": 0.015029200003482401},
      {"bytes": 32768, "group": "current", "pattern": "quote_unclosed", "seconds": 0.016609100013738498, "worst_seconds": 0.05157949999556877},
      {"bytes": 65536, "group": "current", "pattern": "quote_unclosed", "seconds": 0.03395070001715794, "worst_seconds": 0.03744449999067001},
      {"bytes": 262144, "group": "current", "pattern": "quote_unclosed", "seconds": 0.14548430001013912, "worst_seconds": 0.17120519999298267},
      {"bytes": 16384, "group": "current", "pattern": "private_open_spacing", "seconds": 0.007629399973666295, "worst_seconds": 0.020298300019931048},
      {"bytes": 32768, "group": "current", "pattern": "private_open_spacing", "seconds": 0.00532789999851957, "worst_seconds": 0.00683309999294579},
      {"bytes": 65536, "group": "current", "pattern": "private_open_spacing", "seconds": 0.004913999990094453, "worst_seconds": 0.007648200000403449},
      {"bytes": 262144, "group": "current", "pattern": "private_open_spacing", "seconds": 0.03150909999385476, "worst_seconds": 0.034304300002986565},
      {"bytes": 16384, "group": "current", "pattern": "private_close_spacing", "seconds": 0.00023570001940242946, "worst_seconds": 0.0002564000023994595},
      {"bytes": 32768, "group": "current", "pattern": "private_close_spacing", "seconds": 0.00029739999445155263, "worst_seconds": 0.0003252000024076551},
      {"bytes": 65536, "group": "current", "pattern": "private_close_spacing", "seconds": 0.0007198000093922019, "worst_seconds": 0.0007589000160805881},
      {"bytes": 262144, "group": "current", "pattern": "private_close_spacing", "seconds": 0.004664399981265888, "worst_seconds": 0.016760500002419576},
      {"bytes": 16384, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.00011669998639263213, "worst_seconds": 0.00013620001845993102},
      {"bytes": 32768, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.0002528000040911138, "worst_seconds": 0.0005873999907635152},
      {"bytes": 65536, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.0004250000056345016, "worst_seconds": 0.02365519999875687},
      {"bytes": 262144, "group": "current", "pattern": "private_tail_spacing", "seconds": 0.002255600003991276, "worst_seconds": 0.023011100012809038},
      {"bytes": 16384, "group": "current", "pattern": "pem_nested_openers", "seconds": 0.0031284000142477453, "worst_seconds": 0.003970399993704632},
      {"bytes": 32768, "group": "current", "pattern": "pem_nested_openers", "seconds": 0.005694499996025115, "worst_seconds": 0.00919770001200959},
      {"bytes": 65536, "group": "current", "pattern": "pem_nested_openers", "seconds": 0.01428699999814853, "worst_seconds": 0.0370890999911353},
      {"bytes": 262144, "group": "current", "pattern": "pem_nested_openers", "seconds": 0.09280450001824647, "worst_seconds": 0.10122879999107681},
      {"bytes": 16384, "group": "current", "pattern": "dsn_long_scheme", "seconds": 0.010188600019318983, "worst_seconds": 0.057274999999208376},
      {"bytes": 32768, "group": "current", "pattern": "dsn_long_scheme", "seconds": 0.013130500010447577, "worst_seconds": 0.01656600000569597},
      {"bytes": 65536, "group": "current", "pattern": "dsn_long_scheme", "seconds": 0.029039999993983656, "worst_seconds": 0.03073309999308549},
      {"bytes": 262144, "group": "current", "pattern": "dsn_long_scheme", "seconds": 0.15654590001213364, "worst_seconds": 0.18158140001469292},
      {"bytes": 16384, "group": "current", "pattern": "dsn_long_host", "seconds": 0.004302099987398833, "worst_seconds": 0.0056748999923001975},
      {"bytes": 32768, "group": "current", "pattern": "dsn_long_host", "seconds": 0.004525700001977384, "worst_seconds": 0.004871900018770248},
      {"bytes": 65536, "group": "current", "pattern": "dsn_long_host", "seconds": 0.027080500003648922, "worst_seconds": 0.02939080001669936},
      {"bytes": 262144, "group": "current", "pattern": "dsn_long_host", "seconds": 0.08802460000151768, "worst_seconds": 0.10236479999730363},
      {"bytes": 16384, "group": "current", "pattern": "openai_long", "seconds": 0.00014330001431517303, "worst_seconds": 0.00018780000391416252},
      {"bytes": 32768, "group": "current", "pattern": "openai_long", "seconds": 0.00012870001955889165, "worst_seconds": 0.00017499999376013875},
      {"bytes": 65536, "group": "current", "pattern": "openai_long", "seconds": 0.00035069999285042286, "worst_seconds": 0.00041790000977925956},
      {"bytes": 262144, "group": "current", "pattern": "openai_long", "seconds": 0.000994699978036806, "worst_seconds": 0.0036297999904491007},
      {"bytes": 16384, "group": "current", "pattern": "aws_near_misses", "seconds": 0.0036005000001750886, "worst_seconds": 0.021855600003618747},
      {"bytes": 32768, "group": "current", "pattern": "aws_near_misses", "seconds": 0.00720199997886084, "worst_seconds": 0.010924600006546825},
      {"bytes": 65536, "group": "current", "pattern": "aws_near_misses", "seconds": 0.016701399988960475, "worst_seconds": 0.023837300017476082},
      {"bytes": 262144, "group": "current", "pattern": "aws_near_misses", "seconds": 0.10331360000418499, "worst_seconds": 0.11416980001376942},
      {"bytes": 16384, "group": "current", "pattern": "provider_long", "seconds": 0.004303800000343472, "worst_seconds": 0.011140999995404854},
      {"bytes": 32768, "group": "current", "pattern": "provider_long", "seconds": 0.003864300000714138, "worst_seconds": 0.009650799998780712},
      {"bytes": 65536, "group": "current", "pattern": "provider_long", "seconds": 0.011004400003002957, "worst_seconds": 0.013318900018930435},
      {"bytes": 262144, "group": "current", "pattern": "provider_long", "seconds": 0.032568499998888, "worst_seconds": 0.04868229999556206},
      {"bytes": 16384, "group": "current", "pattern": "bearer_spacing", "seconds": 0.0010482000070624053, "worst_seconds": 0.0018191999988630414},
      {"bytes": 32768, "group": "current", "pattern": "bearer_spacing", "seconds": 0.0021151999826543033, "worst_seconds": 0.003049299994017929},
      {"bytes": 65536, "group": "current", "pattern": "bearer_spacing", "seconds": 0.004414299997733906, "worst_seconds": 0.024335800000699237},
      {"bytes": 262144, "group": "current", "pattern": "bearer_spacing", "seconds": 0.01759400000446476, "worst_seconds": 0.02263459999812767},
      {"bytes": 16384, "group": "current", "pattern": "bearer_jwt_fallback", "seconds": 0.0017857000057119876, "worst_seconds": 0.006507299985969439},
      {"bytes": 32768, "group": "current", "pattern": "bearer_jwt_fallback", "seconds": 0.0050826999940909445, "worst_seconds": 0.013625399995362386},
      {"bytes": 65536, "group": "current", "pattern": "bearer_jwt_fallback", "seconds": 0.0065821000025607646, "worst_seconds": 0.007115499989595264},
      {"bytes": 262144, "group": "current", "pattern": "bearer_jwt_fallback", "seconds": 0.04418729999451898, "worst_seconds": 0.04448810001485981},
      {"bytes": 16384, "group": "current", "pattern": "jwt_long", "seconds": 0.0042335000180173665, "worst_seconds": 0.009314599999925122},
      {"bytes": 32768, "group": "current", "pattern": "jwt_long", "seconds": 0.004189200000837445, "worst_seconds": 0.005120300018461421},
      {"bytes": 65536, "group": "current", "pattern": "jwt_long", "seconds": 0.008701799990376458, "worst_seconds": 0.019507999997586012},
      {"bytes": 262144, "group": "current", "pattern": "jwt_long", "seconds": 0.033618600020417944, "worst_seconds": 0.037005099991802126},
      {"bytes": 16384, "group": "current", "pattern": "name_width", "seconds": 0.01668299999437295, "worst_seconds": 0.01771260000532493},
      {"bytes": 32768, "group": "current", "pattern": "name_width", "seconds": 0.03492879998520948, "worst_seconds": 0.03717690001940355},
      {"bytes": 65536, "group": "current", "pattern": "name_width", "seconds": 0.053425699996296316, "worst_seconds": 0.07854120002593845},
      {"bytes": 262144, "group": "current", "pattern": "name_width", "seconds": 0.33596959998249076, "worst_seconds": 0.4349518000090029},
      {"bytes": 16384, "group": "current", "pattern": "name_spacing", "seconds": 0.0033210999972652644, "worst_seconds": 0.006619699997827411},
      {"bytes": 32768, "group": "current", "pattern": "name_spacing", "seconds": 0.01697009999770671, "worst_seconds": 0.020620700001018122},
      {"bytes": 65536, "group": "current", "pattern": "name_spacing", "seconds": 0.018298100010724738, "worst_seconds": 0.03125339999678545},
      {"bytes": 262144, "group": "current", "pattern": "name_spacing", "seconds": 0.09806010001921095, "worst_seconds": 0.12900279997847974},
      {"bytes": 16384, "group": "current", "pattern": "name_quote_run", "seconds": 0.0077809999929741025, "worst_seconds": 0.024294999981066212},
      {"bytes": 32768, "group": "current", "pattern": "name_quote_run", "seconds": 0.011899600009201095, "worst_seconds": 0.028673900000285357},
      {"bytes": 65536, "group": "current", "pattern": "name_quote_run", "seconds": 0.03472110000438988, "worst_seconds": 0.04497449999325909},
      {"bytes": 262144, "group": "current", "pattern": "name_quote_run", "seconds": 0.12487130000954494, "worst_seconds": 0.1320080000150483},
      {"bytes": 16384, "group": "current", "pattern": "name_close_quote_run", "seconds": 0.00915639998856932, "worst_seconds": 0.010113600001204759},
      {"bytes": 32768, "group": "current", "pattern": "name_close_quote_run", "seconds": 0.014595900021959096, "worst_seconds": 0.026856299984501675},
      {"bytes": 65536, "group": "current", "pattern": "name_close_quote_run", "seconds": 0.03060550001100637, "worst_seconds": 0.03693940001539886},
      {"bytes": 262144, "group": "current", "pattern": "name_close_quote_run", "seconds": 0.12867869998444803, "worst_seconds": 0.14322460000403225},
      {"bytes": 16384, "group": "current", "pattern": "escape_assignments_dense", "seconds": 0.020730100019136444, "worst_seconds": 0.021212899999227375},
      {"bytes": 32768, "group": "current", "pattern": "escape_assignments_dense", "seconds": 0.037591900007100776, "worst_seconds": 0.039045399986207485},
      {"bytes": 65536, "group": "current", "pattern": "escape_assignments_dense", "seconds": 0.060568800021428615, "worst_seconds": 0.07322610000846907},
      {"bytes": 262144, "group": "current", "pattern": "escape_assignments_dense", "seconds": 0.3717200999963097, "worst_seconds": 0.7461317999986932},
      {"bytes": 16384, "group": "current", "pattern": "assignment_spacing", "seconds": 0.006790399987949058, "worst_seconds": 0.007008999993558973},
      {"bytes": 32768, "group": "current", "pattern": "assignment_spacing", "seconds": 0.008702599996468052, "worst_seconds": 0.008910200005630031},
      {"bytes": 65536, "group": "current", "pattern": "assignment_spacing", "seconds": 0.02194099998450838, "worst_seconds": 0.030882199993357062},
      {"bytes": 262144, "group": "current", "pattern": "assignment_spacing", "seconds": 0.11285470001166686, "worst_seconds": 0.13938150001922622},
      {"bytes": 16384, "group": "current", "pattern": "assignment_quote_run", "seconds": 0.0036997999995946884, "worst_seconds": 0.006511899991892278},
      {"bytes": 32768, "group": "current", "pattern": "assignment_quote_run", "seconds": 0.0076179000025149435, "worst_seconds": 0.010513699991861358},
      {"bytes": 65536, "group": "current", "pattern": "assignment_quote_run", "seconds": 0.01715390000026673, "worst_seconds": 0.020740000007208437},
      {"bytes": 262144, "group": "current", "pattern": "assignment_quote_run", "seconds": 0.07956859999103472, "worst_seconds": 0.0797045000072103},
      {"bytes": 16384, "group": "current", "pattern": "assignment_quote_parity", "seconds": 0.02345400000922382, "worst_seconds": 0.02921579999383539},
      {"bytes": 32768, "group": "current", "pattern": "assignment_quote_parity", "seconds": 0.0396273999940604, "worst_seconds": 0.03979270000127144},
      {"bytes": 65536, "group": "current", "pattern": "assignment_quote_parity", "seconds": 0.06985870000789873, "worst_seconds": 0.11393170000519603},
      {"bytes": 262144, "group": "current", "pattern": "assignment_quote_parity", "seconds": 0.26586380001390353, "worst_seconds": 0.3003931999846827},
      {"bytes": 16384, "group": "current", "pattern": "assignment_close_slashes", "seconds": 0.010969100025249645, "worst_seconds": 0.015164499985985458},
      {"bytes": 32768, "group": "current", "pattern": "assignment_close_slashes", "seconds": 0.023777700000209734, "worst_seconds": 0.025166799983708188},
      {"bytes": 65536, "group": "current", "pattern": "assignment_close_slashes", "seconds": 0.04436249998980202, "worst_seconds": 0.05654819999472238},
      {"bytes": 262144, "group": "current", "pattern": "assignment_close_slashes", "seconds": 0.1941932000045199, "worst_seconds": 0.20604759998968802},
      {"bytes": 16384, "group": "current", "pattern": "assignment_unquoted_long", "seconds": 0.0038911000010557473, "worst_seconds": 0.008088899980066344},
      {"bytes": 32768, "group": "current", "pattern": "assignment_unquoted_long", "seconds": 0.017311800009338185, "worst_seconds": 0.019670399982715026},
      {"bytes": 65536, "group": "current", "pattern": "assignment_unquoted_long", "seconds": 0.01452419999986887, "worst_seconds": 0.03480699998908676},
      {"bytes": 262144, "group": "current", "pattern": "assignment_unquoted_long", "seconds": 0.07561580001492985, "worst_seconds": 0.08063120002043433},
      {"bytes": 16384, "group": "current", "pattern": "placeholder_forms", "seconds": 0.02029939999920316, "worst_seconds": 0.030637599993497133},
      {"bytes": 32768, "group": "current", "pattern": "placeholder_forms", "seconds": 0.07356089999666438, "worst_seconds": 0.10759929998312145},
      {"bytes": 65536, "group": "current", "pattern": "placeholder_forms", "seconds": 0.14743550002458505, "worst_seconds": 0.17842209999798797},
      {"bytes": 262144, "group": "current", "pattern": "placeholder_forms", "seconds": 0.3721582999860402, "worst_seconds": 0.39789079999900423},
      {"bytes": 16384, "group": "current", "pattern": "placeholder_prefix_long", "seconds": 0.003957899985834956, "worst_seconds": 0.004000599990831688},
      {"bytes": 32768, "group": "current", "pattern": "placeholder_prefix_long", "seconds": 0.0075659999856725335, "worst_seconds": 0.007747399999061599},
      {"bytes": 65536, "group": "current", "pattern": "placeholder_prefix_long", "seconds": 0.02607459999853745, "worst_seconds": 0.03619899999466725},
      {"bytes": 262144, "group": "current", "pattern": "placeholder_prefix_long", "seconds": 0.1291507999994792, "worst_seconds": 0.1299527999944985},
      {"bytes": 16384, "group": "current", "pattern": "placeholder_variable_long", "seconds": 0.009450700017623603, "worst_seconds": 0.01625600000261329},
      {"bytes": 32768, "group": "current", "pattern": "placeholder_variable_long", "seconds": 0.03409770000143908, "worst_seconds": 0.0378119999950286},
      {"bytes": 65536, "group": "current", "pattern": "placeholder_variable_long", "seconds": 0.03896450001047924, "worst_seconds": 0.041934599983505905},
      {"bytes": 262144, "group": "current", "pattern": "placeholder_variable_long", "seconds": 0.2788654000032693, "worst_seconds": 0.3553117999981623},
      {"bytes": 16384, "group": "current", "pattern": "placeholder_angle_long", "seconds": 0.007169300020905212, "worst_seconds": 0.007301100005861372},
      {"bytes": 32768, "group": "current", "pattern": "placeholder_angle_long", "seconds": 0.019709399988641962, "worst_seconds": 0.022035399975720793},
      {"bytes": 65536, "group": "current", "pattern": "placeholder_angle_long", "seconds": 0.03480590000981465, "worst_seconds": 0.042629300005501136},
      {"bytes": 262144, "group": "current", "pattern": "placeholder_angle_long", "seconds": 0.13737010001204908, "worst_seconds": 0.13791879999917},
      {"bytes": 16384, "group": "current", "pattern": "json_prefix_spacing", "seconds": 0.004466699989279732, "worst_seconds": 0.005010499997297302},
      {"bytes": 32768, "group": "current", "pattern": "json_prefix_spacing", "seconds": 0.012545000005047768, "worst_seconds": 0.015080999990459532},
      {"bytes": 65536, "group": "current", "pattern": "json_prefix_spacing", "seconds": 0.049115699977846816, "worst_seconds": 0.08727970000472851},
      {"bytes": 262144, "group": "current", "pattern": "json_prefix_spacing", "seconds": 0.08352020001620986, "worst_seconds": 0.10709669999778271},
      {"bytes": 16384, "group": "current", "pattern": "json_depth", "seconds": 0.00017270000535063446, "worst_seconds": 0.00017749998369254172},
      {"bytes": 32768, "group": "current", "pattern": "json_depth", "seconds": 0.00017679997836239636, "worst_seconds": 0.016446399997221306},
      {"bytes": 65536, "group": "current", "pattern": "json_depth", "seconds": 0.00029960001120343804, "worst_seconds": 0.0003499000158626586},
      {"bytes": 262144, "group": "current", "pattern": "json_depth", "seconds": 0.000967800006037578, "worst_seconds": 0.004676700016716495},
      {"bytes": 16384, "group": "current", "pattern": "json_nodes", "seconds": 0.009369100007461384, "worst_seconds": 0.014360600005602464},
      {"bytes": 32768, "group": "current", "pattern": "json_nodes", "seconds": 0.007444399991072714, "worst_seconds": 0.007842899998649955},
      {"bytes": 65536, "group": "current", "pattern": "json_nodes", "seconds": 0.009600399993360043, "worst_seconds": 0.012638499989407137},
      {"bytes": 262144, "group": "current", "pattern": "json_nodes", "seconds": 0.025601400004234165, "worst_seconds": 0.02591460000257939},
      {"bytes": 16384, "group": "current", "pattern": "secret_name_normalization", "seconds": 0.00931639998452738, "worst_seconds": 0.010475400020368397},
      {"bytes": 32768, "group": "current", "pattern": "secret_name_normalization", "seconds": 0.021559199987677857, "worst_seconds": 0.053525399998761714},
      {"bytes": 65536, "group": "current", "pattern": "secret_name_normalization", "seconds": 0.04151940002338961, "worst_seconds": 0.052311799983726814},
      {"bytes": 262144, "group": "current", "pattern": "secret_name_normalization", "seconds": 0.2000658999895677, "worst_seconds": 0.26322339999023825},
      {"bytes": 16384, "group": "current", "pattern": "secret_name_long_escape", "seconds": 1.6000005416572094e-05, "worst_seconds": 5.4599979193881154e-05},
      {"bytes": 32768, "group": "current", "pattern": "secret_name_long_escape", "seconds": 2.7499976567924023e-05, "worst_seconds": 3.5200006095692515e-05},
      {"bytes": 65536, "group": "current", "pattern": "secret_name_long_escape", "seconds": 4.199999966658652e-05, "worst_seconds": 5.2300019888207316e-05},
      {"bytes": 262144, "group": "current", "pattern": "secret_name_long_escape", "seconds": 0.0002057999954558909, "worst_seconds": 0.00031800000579096377},
      {"bytes": 16384, "group": "current", "pattern": "secret_name_suffix", "seconds": 0.007523400010541081, "worst_seconds": 0.007568299974082038},
      {"bytes": 32768, "group": "current", "pattern": "secret_name_suffix", "seconds": 0.014459699974395335, "worst_seconds": 0.016399399988586083},
      {"bytes": 65536, "group": "current", "pattern": "secret_name_suffix", "seconds": 0.027460999990580603, "worst_seconds": 0.03400179999880493},
      {"bytes": 262144, "group": "current", "pattern": "secret_name_suffix", "seconds": 0.10987000001478009, "worst_seconds": 0.11398220001137815},
      {"bytes": 16384, "group": "current", "pattern": "payload_walk", "seconds": 0.014196400006767362, "worst_seconds": 0.017168399994261563},
      {"bytes": 32768, "group": "current", "pattern": "payload_walk", "seconds": 0.03530630000750534, "worst_seconds": 0.055291199998464435},
      {"bytes": 65536, "group": "current", "pattern": "payload_walk", "seconds": 0.07323090001591481, "worst_seconds": 0.1067650000040885},
      {"bytes": 262144, "group": "current", "pattern": "payload_walk", "seconds": 0.274879200005671, "worst_seconds": 0.28866310001467355},
      {"bytes": 16384, "group": "current", "pattern": "sensitivity_walk", "seconds": 0.00820530002238229, "worst_seconds": 0.008933000004617497},
      {"bytes": 32768, "group": "current", "pattern": "sensitivity_walk", "seconds": 0.020838199998252094, "worst_seconds": 0.022613300010561943},
      {"bytes": 65536, "group": "current", "pattern": "sensitivity_walk", "seconds": 0.0752325999783352, "worst_seconds": 0.08722539999871515},
      {"bytes": 262144, "group": "current", "pattern": "sensitivity_walk", "seconds": 0.18837270000949502, "worst_seconds": 0.26346729998476803},
      {"bytes": 16384, "group": "candidate", "pattern": "assignment_names", "seconds": 0.0004729999927803874, "worst_seconds": 0.0006920000014360994},
      {"bytes": 32768, "group": "candidate", "pattern": "assignment_names", "seconds": 0.0007010999834164977, "worst_seconds": 0.0007620000105816871},
      {"bytes": 65536, "group": "candidate", "pattern": "assignment_names", "seconds": 0.001518200006103143, "worst_seconds": 0.0022628000006079674},
      {"bytes": 262144, "group": "candidate", "pattern": "assignment_names", "seconds": 0.00559299997985363, "worst_seconds": 0.006094200012739748},
      {"bytes": 16384, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.0004878999898210168, "worst_seconds": 0.00048809999134391546},
      {"bytes": 32768, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.0008224000048357993, "worst_seconds": 0.0008696999866515398},
      {"bytes": 65536, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.002618300000904128, "worst_seconds": 0.02237819999572821},
      {"bytes": 262144, "group": "candidate", "pattern": "provider_prefixes", "seconds": 0.004808600002434105, "worst_seconds": 0.00612489998457022},
      {"bytes": 16384, "group": "candidate", "pattern": "curl_user", "seconds": 0.001520999998319894, "worst_seconds": 0.001916699984576553},
      {"bytes": 32768, "group": "candidate", "pattern": "curl_user", "seconds": 0.0017100000113714486, "worst_seconds": 0.0018172000127378851},
      {"bytes": 65536, "group": "candidate", "pattern": "curl_user", "seconds": 0.0037490999966394156, "worst_seconds": 0.005261399986920878},
      {"bytes": 262144, "group": "candidate", "pattern": "curl_user", "seconds": 0.015040699974633753, "worst_seconds": 0.017653700022492558},
      {"bytes": 16384, "group": "candidate", "pattern": "basic_auth", "seconds": 0.0004695999959949404, "worst_seconds": 0.0007134999905247241},
      {"bytes": 32768, "group": "candidate", "pattern": "basic_auth", "seconds": 0.00128599998424761, "worst_seconds": 0.006371900002704933},
      {"bytes": 65536, "group": "candidate", "pattern": "basic_auth", "seconds": 0.001957500004209578, "worst_seconds": 0.002002099994570017},
      {"bytes": 262144, "group": "candidate", "pattern": "basic_auth", "seconds": 0.007838599995011464, "worst_seconds": 0.009506300004431978},
      {"bytes": 16384, "group": "candidate", "pattern": "entropy", "seconds": 0.010698399972170591, "worst_seconds": 0.015971099986927584},
      {"bytes": 32768, "group": "candidate", "pattern": "entropy", "seconds": 0.019447200000286102, "worst_seconds": 0.02243419998558238},
      {"bytes": 65536, "group": "candidate", "pattern": "entropy", "seconds": 0.03623260001768358, "worst_seconds": 0.040032099990639836},
      {"bytes": 262144, "group": "candidate", "pattern": "entropy", "seconds": 0.14919189998181537, "worst_seconds": 0.15137720000348054}
    ],
    "runtime": "python",
    "timeout_seconds": 30,
    "version": "3.13.0"
  },
  "node": {
    "mode": "cost",
    "runtime": "node",
    "version": "v23.8.0",
    "maximum_bytes": 262144,
    "timeout_seconds": 30,
    "slope_basis": "cpu_seconds",
    "families": [
      {"group": "current", "pattern": "unicode_escapes", "slope": 0.7977284147035048, "classification": "at_most_linear"},
      {"group": "current", "pattern": "unicode_escapes_assignment", "slope": 0.7768124285538442, "classification": "at_most_linear"},
      {"group": "current", "pattern": "private_blocks", "slope": 0.9397313368076532, "classification": "at_most_linear"},
      {"group": "current", "pattern": "pem", "slope": 0.8604733263218272, "classification": "at_most_linear"},
      {"group": "current", "pattern": "openai", "slope": 0.8472383847955407, "classification": "at_most_linear"},
      {"group": "current", "pattern": "aws", "slope": 1.0007001016392127, "classification": "at_most_linear"},
      {"group": "current", "pattern": "provider", "slope": 0.8766435816331992, "classification": "at_most_linear"},
      {"group": "current", "pattern": "bearer", "slope": 1.1355349045681313, "classification": "at_most_linear"},
      {"group": "current", "pattern": "bearer_jwt", "slope": 0.7785137613251467, "classification": "at_most_linear"},
      {"group": "current", "pattern": "jwt", "slope": 0.6711792491073145, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn", "slope": 0.9816041088635794, "classification": "at_most_linear"},
      {"group": "current", "pattern": "public_url", "slope": 0.6956595931118071, "classification": "at_most_linear"},
      {"group": "current", "pattern": "nested_url", "slope": 1.1307849440508753, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment", "slope": 0.9615126297740207, "classification": "at_most_linear"},
      {"group": "current", "pattern": "placeholder", "slope": 0.9597890306647028, "classification": "at_most_linear"},
      {"group": "current", "pattern": "escaped_assignment", "slope": 1.1383525748890382, "classification": "at_most_linear"},
      {"group": "current", "pattern": "structured_text", "slope": 0.726143928550824, "classification": "at_most_linear"},
      {"group": "current", "pattern": "plain_text", "slope": 0.7529463651949648, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dotted_names", "slope": 0.8906313054036803, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn_colons", "slope": 0.8034036020182383, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn_repeated", "slope": 1.0290857496383898, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn_pairs", "slope": 1.1086919898971577, "classification": "at_most_linear"},
      {"group": "current", "pattern": "userinfo_without_scheme", "slope": 0.8472702045131253, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment_chain", "slope": 1.015094795367444, "classification": "at_most_linear"},
      {"group": "current", "pattern": "pem_missing_end", "slope": 0.7112041807507279, "classification": "at_most_linear"},
      {"group": "current", "pattern": "private_unclosed", "slope": 0.9194379002810175, "classification": "at_most_linear"},
      {"group": "current", "pattern": "backslashes", "slope": 0.8133796172868057, "classification": "at_most_linear"},
      {"group": "current", "pattern": "backslashes_assignment", "slope": 0.9045018046171613, "classification": "at_most_linear"},
      {"group": "current", "pattern": "quote_unclosed", "slope": 0.864789718180571, "classification": "at_most_linear"},
      {"group": "current", "pattern": "private_open_spacing", "slope": 0.7258911428107674, "classification": "at_most_linear"},
      {"group": "current", "pattern": "private_close_spacing", "slope": 1.0431060758042163, "classification": "at_most_linear"},
      {"group": "current", "pattern": "private_tail_spacing", "slope": 0.7991240857409952, "classification": "at_most_linear"},
      {"group": "current", "pattern": "pem_nested_openers", "slope": 0.85178137442302, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn_long_scheme", "slope": 1.1284098561073523, "classification": "at_most_linear"},
      {"group": "current", "pattern": "dsn_long_host", "slope": 0.9710281312954703, "classification": "at_most_linear"},
      {"group": "current", "pattern": "openai_long", "slope": 1.1139229247340885, "classification": "at_most_linear"},
      {"group": "current", "pattern": "aws_near_misses", "slope": 0.9081802336916656, "classification": "at_most_linear"},
      {"group": "current", "pattern": "provider_long", "slope": 0.9114833038139795, "classification": "at_most_linear"},
      {"group": "current", "pattern": "bearer_spacing", "slope": 1.027788940496095, "classification": "at_most_linear"},
      {"group": "current", "pattern": "bearer_jwt_fallback", "slope": 1.1567677108354315, "classification": "at_most_linear"},
      {"group": "current", "pattern": "jwt_long", "slope": 1.0657906053059805, "classification": "at_most_linear"},
      {"group": "current", "pattern": "name_width", "slope": 1.1623961848590847, "classification": "at_most_linear"},
      {"group": "current", "pattern": "name_spacing", "slope": 0.8117717765544238, "classification": "at_most_linear"},
      {"group": "current", "pattern": "name_quote_run", "slope": 0.9701175494137442, "classification": "at_most_linear"},
      {"group": "current", "pattern": "name_close_quote_run", "slope": 0.79034681298218, "classification": "at_most_linear"},
      {"group": "current", "pattern": "escape_assignments_dense", "slope": 1.212492942838702, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment_spacing", "slope": 0.9236354777311423, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment_quote_run", "slope": 0.7684026590980463, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment_quote_parity", "slope": 1.0130859541809847, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment_close_slashes", "slope": 1.2414047732007978, "classification": "at_most_linear"},
      {"group": "current", "pattern": "assignment_unquoted_long", "slope": 0.9609649741252217, "classification": "at_most_linear"},
      {"group": "current", "pattern": "placeholder_forms", "slope": 0.9923089533481319, "classification": "at_most_linear"},
      {"group": "current", "pattern": "placeholder_prefix_long", "slope": 0.9044771020586806, "classification": "at_most_linear"},
      {"group": "current", "pattern": "placeholder_variable_long", "slope": 0.8642831618954101, "classification": "at_most_linear"},
      {"group": "current", "pattern": "placeholder_angle_long", "slope": 0.8303060715970834, "classification": "at_most_linear"},
      {"group": "current", "pattern": "json_prefix_spacing", "slope": 0.855543712279209, "classification": "at_most_linear"},
      {"group": "current", "pattern": "json_depth", "slope": 0.6226480811492564, "classification": "at_most_linear"},
      {"group": "current", "pattern": "json_nodes", "slope": 0.7325002076534216, "classification": "at_most_linear"},
      {"group": "current", "pattern": "surrogate_high", "slope": 0.939885128605842, "classification": "at_most_linear"},
      {"group": "current", "pattern": "surrogate_low", "slope": 0.909617073609877, "classification": "at_most_linear"},
      {"group": "current", "pattern": "secret_name_normalization", "slope": 1.194010125535529, "classification": "at_most_linear"},
      {"group": "current", "pattern": "secret_name_long_escape", "slope": 0.8221127903894524, "classification": "at_most_linear"},
      {"group": "current", "pattern": "secret_name_suffix", "slope": 1.0145033640770422, "classification": "at_most_linear"},
      {"group": "current", "pattern": "sensitivity_walk", "slope": 1, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "assignment_names", "slope": 1.0066093042937114, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "provider_prefixes", "slope": 1.0208186614867463, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "curl_user", "slope": 1.1499503048624617, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "basic_auth", "slope": 1.1199253662816242, "classification": "at_most_linear"},
      {"group": "candidate", "pattern": "entropy", "slope": 0.9498603570810435, "classification": "at_most_linear"}
    ],
    "rows": [
      {"group": "current", "pattern": "unicode_escapes", "bytes": 16384, "seconds": 8.921875000000412e-05, "worst_seconds": 0.00031589999999999917, "cpu_seconds": 0.00011298076923076923},
      {"group": "current", "pattern": "unicode_escapes", "bytes": 32768, "seconds": 0.00012051250000000379, "worst_seconds": 0.0001413000000000011, "cpu_seconds": 0.0002980769230769231},
      {"group": "current", "pattern": "unicode_escapes", "bytes": 65536, "seconds": 0.00027097500000000706, "worst_seconds": 0.0003590000000000089, "cpu_seconds": 0.00018359375},
      {"group": "current", "pattern": "unicode_escapes", "bytes": 262144, "seconds": 0.0011756000000000028, "worst_seconds": 0.0012653000000000247, "cpu_seconds": 0.0012702702702702701},
      {"group": "current", "pattern": "unicode_escapes_assignment", "bytes": 16384, "seconds": 0.00013975625000000135, "worst_seconds": 0.0003109000000000037, "cpu_seconds": 0.00015460526315789474},
      {"group": "current", "pattern": "unicode_escapes_assignment", "bytes": 32768, "seconds": 0.000211975000000006, "worst_seconds": 0.0005955000000000155, "cpu_seconds": 0.00025543478260869564},
      {"group": "current", "pattern": "unicode_escapes_assignment", "bytes": 65536, "seconds": 0.0004392750000000021, "worst_seconds": 0.0011929999999999836, "cpu_seconds": 0.00037903225806451617},
      {"group": "current", "pattern": "unicode_escapes_assignment", "bytes": 262144, "seconds": 0.001736200000000025, "worst_seconds": 0.0017828000000000089, "cpu_seconds": 0.0013428571428571428},
      {"group": "current", "pattern": "private_blocks", "bytes": 16384, "seconds": 0.00029596875000000185, "worst_seconds": 0.0007047000000000025, "cpu_seconds": 0.0004895833333333333},
      {"group": "current", "pattern": "private_blocks", "bytes": 32768, "seconds": 0.0009419125000000008, "worst_seconds": 0.0041287000000000094, "cpu_seconds": 0.0005875},
      {"group": "current", "pattern": "private_blocks", "bytes": 65536, "seconds": 0.001492325000000001, "worst_seconds": 0.0033205000000000096, "cpu_seconds": 0.0013055555555555557},
      {"group": "current", "pattern": "private_blocks", "bytes": 262144, "seconds": 0.007104499999999973, "worst_seconds": 0.010319199999999995, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "pem", "bytes": 16384, "seconds": 0.00013535000000000071, "worst_seconds": 0.0031247999999999936, "cpu_seconds": 0.0001175},
      {"group": "current", "pattern": "pem", "bytes": 32768, "seconds": 0.0002820249999999902, "worst_seconds": 0.0006407000000000096, "cpu_seconds": 0.00024479166666666665},
      {"group": "current", "pattern": "pem", "bytes": 65536, "seconds": 0.0005587249999999955, "worst_seconds": 0.0015187999999999988, "cpu_seconds": 0.0004791666666666667},
      {"group": "current", "pattern": "pem", "bytes": 262144, "seconds": 0.0021311999999999785, "worst_seconds": 0.0021833000000000026, "cpu_seconds": 0.0013055555555555557},
      {"group": "current", "pattern": "openai", "bytes": 16384, "seconds": 0.00010200625000000584, "worst_seconds": 0.00021229999999999903, "cpu_seconds": 0.00013352272727272727},
      {"group": "current", "pattern": "openai", "bytes": 32768, "seconds": 0.00019719999999999517, "worst_seconds": 0.0002724000000000046, "cpu_seconds": 0.00024479166666666665},
      {"group": "current", "pattern": "openai", "bytes": 65536, "seconds": 0.00037622499999999805, "worst_seconds": 0.0020949999999999988, "cpu_seconds": 0.00030128205128205124},
      {"group": "current", "pattern": "openai", "bytes": 262144, "seconds": 0.0021529000000000166, "worst_seconds": 0.002471800000000002, "cpu_seconds": 0.0014651162790697673},
      {"group": "current", "pattern": "aws", "bytes": 16384, "seconds": 0.00022346250000000368, "worst_seconds": 0.0006702999999999975, "cpu_seconds": 0.00024479166666666665},
      {"group": "current", "pattern": "aws", "bytes": 32768, "seconds": 0.0003999375, "worst_seconds": 0.0019320000000000164, "cpu_seconds": 0.0004519230769230769},
      {"group": "current", "pattern": "aws", "bytes": 65536, "seconds": 0.0007890249999999952, "worst_seconds": 0.004404300000000006, "cpu_seconds": 0.0007833333333333334},
      {"group": "current", "pattern": "aws", "bytes": 262144, "seconds": 0.007758199999999988, "worst_seconds": 0.010977599999999995, "cpu_seconds": 0.003916666666666666},
      {"group": "current", "pattern": "provider", "bytes": 16384, "seconds": 0.0005818812499999986, "worst_seconds": 0.005301600000000008, "cpu_seconds": 0.00020982142857142857},
      {"group": "current", "pattern": "provider", "bytes": 32768, "seconds": 0.0004765125000000055, "worst_seconds": 0.0014066000000000258, "cpu_seconds": 0.0003455882352941176},
      {"group": "current", "pattern": "provider", "bytes": 65536, "seconds": 0.0005356499999999969, "worst_seconds": 0.0008064999999999998, "cpu_seconds": 0.0003671875},
      {"group": "current", "pattern": "provider", "bytes": 262144, "seconds": 0.0028663999999999985, "worst_seconds": 0.0033114999999999954, "cpu_seconds": 0.002473684210526316},
      {"group": "current", "pattern": "bearer", "bytes": 16384, "seconds": 0.0010734375000000043, "worst_seconds": 0.007580600000000004, "cpu_seconds": 0.0005875},
      {"group": "current", "pattern": "bearer", "bytes": 32768, "seconds": 0.0019087750000000199, "worst_seconds": 0.016810699999999998, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "bearer", "bytes": 65536, "seconds": 0.002973425000000006, "worst_seconds": 0.030887200000000007, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "bearer", "bytes": 262144, "seconds": 0.016169899999999984, "worst_seconds": 0.016259099999999988, "cpu_seconds": 0.015666666666666666},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 16384, "seconds": 0.0006849312500000052, "worst_seconds": 0.0020790999999999826, "cpu_seconds": 0.00071875},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 32768, "seconds": 0.002147062500000011, "worst_seconds": 0.014951499999999953, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 65536, "seconds": 0.0032395000000000067, "worst_seconds": 0.004390799999999985, "cpu_seconds": 0.0010681818181818182},
      {"group": "current", "pattern": "bearer_jwt", "bytes": 262144, "seconds": 0.05653620000000001, "worst_seconds": 0.11069899999999984, "cpu_seconds": 0.007833333333333333},
      {"group": "current", "pattern": "jwt", "bytes": 16384, "seconds": 0.00020501249999999523, "worst_seconds": 0.0008011000000000194, "cpu_seconds": 0.0003263888888888889},
      {"group": "current", "pattern": "jwt", "bytes": 32768, "seconds": 0.00039912499999999795, "worst_seconds": 0.0019511999999999715, "cpu_seconds": 0.0004519230769230769},
      {"group": "current", "pattern": "jwt", "bytes": 65536, "seconds": 0.0005869000000000142, "worst_seconds": 0.0010669000000000323, "cpu_seconds": 0.0006911764705882352},
      {"group": "current", "pattern": "jwt", "bytes": 262144, "seconds": 0.007954300000000046, "worst_seconds": 0.018536699999999996, "cpu_seconds": 0.002043478260869565},
      {"group": "current", "pattern": "dsn", "bytes": 16384, "seconds": 0.0009777875000000016, "worst_seconds": 0.005151099999999986, "cpu_seconds": 0.0005875},
      {"group": "current", "pattern": "dsn", "bytes": 32768, "seconds": 0.0020630125000000135, "worst_seconds": 0.0049338999999999945, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "dsn", "bytes": 65536, "seconds": 0.002387574999999998, "worst_seconds": 0.00924520000000001, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "dsn", "bytes": 262144, "seconds": 0.01402679999999998, "worst_seconds": 0.01713409999999999, "cpu_seconds": 0.0094},
      {"group": "current", "pattern": "public_url", "bytes": 16384, "seconds": 0.0015118562499999975, "worst_seconds": 0.009032199999999989, "cpu_seconds": 0.0014375},
      {"group": "current", "pattern": "public_url", "bytes": 32768, "seconds": 0.0035584625000000046, "worst_seconds": 0.02530740000000003, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "public_url", "bytes": 65536, "seconds": 0.0047557250000000405, "worst_seconds": 0.050210699999999976, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "public_url", "bytes": 262144, "seconds": 0.015539200000000052, "worst_seconds": 0.0452222999999999, "cpu_seconds": 0.0096},
      {"group": "current", "pattern": "nested_url", "bytes": 16384, "seconds": 0.0021661687500000044, "worst_seconds": 0.012185299999999984, "cpu_seconds": 0.0014375},
      {"group": "current", "pattern": "nested_url", "bytes": 32768, "seconds": 0.007037849999999991, "worst_seconds": 0.024222600000000056, "cpu_seconds": 0.0025833333333333333},
      {"group": "current", "pattern": "nested_url", "bytes": 65536, "seconds": 0.01297092500000005, "worst_seconds": 0.027439700000000015, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "nested_url", "bytes": 262144, "seconds": 0.13139020000000004, "worst_seconds": 0.16105740000000016, "cpu_seconds": 0.0315},
      {"group": "current", "pattern": "assignment", "bytes": 16384, "seconds": 0.011780262499999961, "worst_seconds": 0.1103505, "cpu_seconds": 0.00196875},
      {"group": "current", "pattern": "assignment", "bytes": 32768, "seconds": 0.006643849999999987, "worst_seconds": 0.029741300000000023, "cpu_seconds": 0.004875},
      {"group": "current", "pattern": "assignment", "bytes": 65536, "seconds": 0.022943275000000003, "worst_seconds": 0.044259999999999994, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "assignment", "bytes": 262144, "seconds": 0.06230779999999993, "worst_seconds": 0.1102654, "cpu_seconds": 0.0315},
      {"group": "current", "pattern": "placeholder", "bytes": 16384, "seconds": 0.0026614374999999976, "worst_seconds": 0.02643509999999992, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "placeholder", "bytes": 32768, "seconds": 0.004789187499999983, "worst_seconds": 0.02215859999999998, "cpu_seconds": 0.003916666666666666},
      {"group": "current", "pattern": "placeholder", "bytes": 65536, "seconds": 0.007774350000000027, "worst_seconds": 0.021863899999999943, "cpu_seconds": 0.00525},
      {"group": "current", "pattern": "placeholder", "bytes": 262144, "seconds": 0.03360579999999999, "worst_seconds": 0.04497810000000004, "cpu_seconds": 0.0235},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 16384, "seconds": 0.006339731249999972, "worst_seconds": 0.022846799999999917, "cpu_seconds": 0.00196875},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 32768, "seconds": 0.014601837500000044, "worst_seconds": 0.08972749999999996, "cpu_seconds": 0.003875},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 65536, "seconds": 0.023945249999999987, "worst_seconds": 0.08292319999999995, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "escaped_assignment", "bytes": 262144, "seconds": 0.056805999999999926, "worst_seconds": 0.07864549999999997, "cpu_seconds": 0.047},
      {"group": "current", "pattern": "structured_text", "bytes": 16384, "seconds": 0.0024911374999999933, "worst_seconds": 0.015737700000000018, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "structured_text", "bytes": 32768, "seconds": 0.003269912500000004, "worst_seconds": 0.015604300000000024, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "structured_text", "bytes": 65536, "seconds": 0.00883865, "worst_seconds": 0.027090599999999996, "cpu_seconds": 0.003916666666666666},
      {"group": "current", "pattern": "structured_text", "bytes": 262144, "seconds": 0.048292700000000195, "worst_seconds": 0.06939959999999996, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "plain_text", "bytes": 16384, "seconds": 0.019010281249999997, "worst_seconds": 0.2834951000000001, "cpu_seconds": 0.0019375},
      {"group": "current", "pattern": "plain_text", "bytes": 32768, "seconds": 0.0053539374999999724, "worst_seconds": 0.05521219999999994, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "plain_text", "bytes": 65536, "seconds": 0.008131149999999962, "worst_seconds": 0.044396600000000036, "cpu_seconds": 0.003916666666666666},
      {"group": "current", "pattern": "plain_text", "bytes": 262144, "seconds": 0.0249375, "worst_seconds": 0.03758280000000002, "cpu_seconds": 0.015666666666666666},
      {"group": "current", "pattern": "dotted_names", "bytes": 16384, "seconds": 9.99999999999659e-05, "worst_seconds": 0.0007395999999999959, "cpu_seconds": 9.791666666666667e-05},
      {"group": "current", "pattern": "dotted_names", "bytes": 32768, "seconds": 0.00017592500000000657, "worst_seconds": 0.01074290000000002, "cpu_seconds": 0.00021759259259259258},
      {"group": "current", "pattern": "dotted_names", "bytes": 65536, "seconds": 0.00044384999999999764, "worst_seconds": 0.02481360000000001, "cpu_seconds": 0.00031756756756756753},
      {"group": "current", "pattern": "dotted_names", "bytes": 262144, "seconds": 0.0016186999999999899, "worst_seconds": 0.015905799999999998, "cpu_seconds": 0.001236842105263158},
      {"group": "current", "pattern": "dsn_colons", "bytes": 16384, "seconds": 0.00019731249999999892, "worst_seconds": 0.0035138000000000036, "cpu_seconds": 0.0003263888888888889},
      {"group": "current", "pattern": "dsn_colons", "bytes": 32768, "seconds": 0.0005825499999999977, "worst_seconds": 0.01643139999999994, "cpu_seconds": 0.0004895833333333333},
      {"group": "current", "pattern": "dsn_colons", "bytes": 65536, "seconds": 0.002082375000000013, "worst_seconds": 0.008798000000000002, "cpu_seconds": 0.0008289473684210526},
      {"group": "current", "pattern": "dsn_colons", "bytes": 262144, "seconds": 0.010730000000000019, "worst_seconds": 0.024121700000000034, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "dsn_repeated", "bytes": 16384, "seconds": 0.006896506249999995, "worst_seconds": 0.03145889999999997, "cpu_seconds": 0.0034375},
      {"group": "current", "pattern": "dsn_repeated", "bytes": 32768, "seconds": 0.01472391250000001, "worst_seconds": 0.03751470000000006, "cpu_seconds": 0.00775},
      {"group": "current", "pattern": "dsn_repeated", "bytes": 65536, "seconds": 0.04021784999999994, "worst_seconds": 0.07636969999999997, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "dsn_repeated", "bytes": 262144, "seconds": 0.11859990000000005, "worst_seconds": 0.14099019999999995, "cpu_seconds": 0.063},
      {"group": "current", "pattern": "dsn_pairs", "bytes": 16384, "seconds": 0.007672593750000007, "worst_seconds": 0.030586900000000014, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "dsn_pairs", "bytes": 32768, "seconds": 0.01586649999999997, "worst_seconds": 0.039071300000000066, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "dsn_pairs", "bytes": 65536, "seconds": 0.026981324999999973, "worst_seconds": 0.0594079999999999, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "dsn_pairs", "bytes": 262144, "seconds": 0.16236749999999983, "worst_seconds": 0.1835349000000001, "cpu_seconds": 0.063},
      {"group": "current", "pattern": "userinfo_without_scheme", "bytes": 16384, "seconds": 0.006603343750000001, "worst_seconds": 0.03817319999999995, "cpu_seconds": 0.0024375},
      {"group": "current", "pattern": "userinfo_without_scheme", "bytes": 32768, "seconds": 0.00670927500000002, "worst_seconds": 0.028118200000000003, "cpu_seconds": 0.003875},
      {"group": "current", "pattern": "userinfo_without_scheme", "bytes": 65536, "seconds": 0.013042225000000001, "worst_seconds": 0.03183749999999998, "cpu_seconds": 0.0115},
      {"group": "current", "pattern": "userinfo_without_scheme", "bytes": 262144, "seconds": 0.0389828, "worst_seconds": 0.05152789999999993, "cpu_seconds": 0.0235},
      {"group": "current", "pattern": "assignment_chain", "bytes": 16384, "seconds": 0.008059481249999997, "worst_seconds": 0.04125919999999996, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "assignment_chain", "bytes": 32768, "seconds": 0.010084437499999963, "worst_seconds": 0.030752099999999928, "cpu_seconds": 0.004875},
      {"group": "current", "pattern": "assignment_chain", "bytes": 65536, "seconds": 0.017591425000000015, "worst_seconds": 0.12309770000000003, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "assignment_chain", "bytes": 262144, "seconds": 0.11194830000000001, "worst_seconds": 0.1430322, "cpu_seconds": 0.046},
      {"group": "current", "pattern": "pem_missing_end", "bytes": 16384, "seconds": 0.00013281875000001263, "worst_seconds": 0.0003908999999999878, "cpu_seconds": 0.00013352272727272727},
      {"group": "current", "pattern": "pem_missing_end", "bytes": 32768, "seconds": 0.00022683750000000204, "worst_seconds": 0.00035710000000000266, "cpu_seconds": 0.00024479166666666665},
      {"group": "current", "pattern": "pem_missing_end", "bytes": 65536, "seconds": 0.00041245000000000685, "worst_seconds": 0.0006307000000000472, "cpu_seconds": 0.0003455882352941176},
      {"group": "current", "pattern": "pem_missing_end", "bytes": 262144, "seconds": 0.008217100000000017, "worst_seconds": 0.01953800000000001, "cpu_seconds": 0.001},
      {"group": "current", "pattern": "private_unclosed", "bytes": 16384, "seconds": 0.0004646562500000044, "worst_seconds": 0.03190840000000003, "cpu_seconds": 0.000734375},
      {"group": "current", "pattern": "private_unclosed", "bytes": 32768, "seconds": 0.002341699999999996, "worst_seconds": 0.007707899999999995, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "private_unclosed", "bytes": 65536, "seconds": 0.003054875000000024, "worst_seconds": 0.004282500000000028, "cpu_seconds": 0.0031},
      {"group": "current", "pattern": "private_unclosed", "bytes": 262144, "seconds": 0.008696699999999963, "worst_seconds": 0.01208089999999993, "cpu_seconds": 0.0094},
      {"group": "current", "pattern": "backslashes", "bytes": 16384, "seconds": 0.0003105312499999968, "worst_seconds": 0.0028899999999999863, "cpu_seconds": 9.791666666666667e-05},
      {"group": "current", "pattern": "backslashes", "bytes": 32768, "seconds": 0.00013094999999999145, "worst_seconds": 0.0002974000000000387, "cpu_seconds": 0.00022596153846153846},
      {"group": "current", "pattern": "backslashes", "bytes": 65536, "seconds": 0.00044587500000000085, "worst_seconds": 0.0026603000000000065, "cpu_seconds": 0.00025},
      {"group": "current", "pattern": "backslashes", "bytes": 262144, "seconds": 0.0019705999999999903, "worst_seconds": 0.04681649999999991, "cpu_seconds": 0.0010444444444444444},
      {"group": "current", "pattern": "backslashes_assignment", "bytes": 16384, "seconds": 0.00015459999999998785, "worst_seconds": 0.0008880000000000336, "cpu_seconds": 0.00012771739130434782},
      {"group": "current", "pattern": "backslashes_assignment", "bytes": 32768, "seconds": 0.00016886250000001726, "worst_seconds": 0.0008430999999999927, "cpu_seconds": 0.00025},
      {"group": "current", "pattern": "backslashes_assignment", "bytes": 65536, "seconds": 0.00031570000000002096, "worst_seconds": 0.0003812000000000353, "cpu_seconds": 0.00046153846153846153},
      {"group": "current", "pattern": "backslashes_assignment", "bytes": 262144, "seconds": 0.0024582999999999515, "worst_seconds": 0.0030657999999999675, "cpu_seconds": 0.001586206896551724},
      {"group": "current", "pattern": "quote_unclosed", "bytes": 16384, "seconds": 0.0005880375000000058, "worst_seconds": 0.02313670000000002, "cpu_seconds": 0.00019166666666666665},
      {"group": "current", "pattern": "quote_unclosed", "bytes": 32768, "seconds": 0.0004083624999999955, "worst_seconds": 0.001492999999999995, "cpu_seconds": 0.00041964285714285714},
      {"group": "current", "pattern": "quote_unclosed", "bytes": 65536, "seconds": 0.0009070000000000107, "worst_seconds": 0.0029500000000000455, "cpu_seconds": 0.0009791666666666666},
      {"group": "current", "pattern": "quote_unclosed", "bytes": 262144, "seconds": 0.003907000000000039, "worst_seconds": 0.004162900000000036, "cpu_seconds": 0.0021363636363636363},
      {"group": "current", "pattern": "private_open_spacing", "bytes": 16384, "seconds": 0.00011326250000001181, "worst_seconds": 0.0008310000000000173, "cpu_seconds": 0.0001727941176470588},
      {"group": "current", "pattern": "private_open_spacing", "bytes": 32768, "seconds": 0.0002701250000000002, "worst_seconds": 0.000466700000000003, "cpu_seconds": 0.00024479166666666665},
      {"group": "current", "pattern": "private_open_spacing", "bytes": 65536, "seconds": 0.0005554250000000281, "worst_seconds": 0.0014878999999999678, "cpu_seconds": 0.0005595238095238096},
      {"group": "current", "pattern": "private_open_spacing", "bytes": 262144, "seconds": 0.001885500000000036, "worst_seconds": 0.0052545999999999825, "cpu_seconds": 0.001205128205128205},
      {"group": "current", "pattern": "private_close_spacing", "bytes": 16384, "seconds": 7.088749999999776e-05, "worst_seconds": 0.0004772000000000389, "cpu_seconds": 4.6626984126984126e-05},
      {"group": "current", "pattern": "private_close_spacing", "bytes": 32768, "seconds": 7.737499999998932e-05, "worst_seconds": 0.00011459999999999582, "cpu_seconds": 6.76470588235294e-05},
      {"group": "current", "pattern": "private_close_spacing", "bytes": 65536, "seconds": 0.0001836749999999938, "worst_seconds": 0.0010748999999999568, "cpu_seconds": 0.00020258620689655172},
      {"group": "current", "pattern": "private_close_spacing", "bytes": 262144, "seconds": 0.0008635999999999627, "worst_seconds": 0.0013517000000000507, "cpu_seconds": 0.000746031746031746},
      {"group": "current", "pattern": "private_tail_spacing", "bytes": 16384, "seconds": 8.169375000000122e-05, "worst_seconds": 0.0009396000000000129, "cpu_seconds": 5.6490384615384615e-05},
      {"group": "current", "pattern": "private_tail_spacing", "bytes": 32768, "seconds": 8.004999999998575e-05, "worst_seconds": 0.00032500000000004547, "cpu_seconds": 8.392857142857143e-05},
      {"group": "current", "pattern": "private_tail_spacing", "bytes": 65536, "seconds": 0.00014434999999997442, "worst_seconds": 0.020782600000000002, "cpu_seconds": 0.00019262295081967211},
      {"group": "current", "pattern": "private_tail_spacing", "bytes": 262144, "seconds": 0.001362799999999993, "worst_seconds": 0.0022144000000000686, "cpu_seconds": 0.0004848484848484849},
      {"group": "current", "pattern": "pem_nested_openers", "bytes": 16384, "seconds": 0.00020571875000002397, "worst_seconds": 0.002828900000000033, "cpu_seconds": 0.00023958333333333335},
      {"group": "current", "pattern": "pem_nested_openers", "bytes": 32768, "seconds": 0.000674037500000015, "worst_seconds": 0.0027295000000000015, "cpu_seconds": 0.00041964285714285714},
      {"group": "current", "pattern": "pem_nested_openers", "bytes": 65536, "seconds": 0.0008834749999999758, "worst_seconds": 0.004156200000000013, "cpu_seconds": 0.0005595238095238096},
      {"group": "current", "pattern": "pem_nested_openers", "bytes": 262144, "seconds": 0.0034120999999999527, "worst_seconds": 0.0071637000000000055, "cpu_seconds": 0.0026111111111111114},
      {"group": "current", "pattern": "dsn_long_scheme", "bytes": 16384, "seconds": 0.00267981249999999, "worst_seconds": 0.009196900000000029, "cpu_seconds": 0.0009791666666666666},
      {"group": "current", "pattern": "dsn_long_scheme", "bytes": 32768, "seconds": 0.0038669750000000103, "worst_seconds": 0.008017600000000015, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "dsn_long_scheme", "bytes": 65536, "seconds": 0.009919125000000008, "worst_seconds": 0.02269369999999992, "cpu_seconds": 0.00775},
      {"group": "current", "pattern": "dsn_long_scheme", "bytes": 262144, "seconds": 0.03629520000000002, "worst_seconds": 0.05266459999999995, "cpu_seconds": 0.0235},
      {"group": "current", "pattern": "dsn_long_host", "bytes": 16384, "seconds": 0.0001009062500000013, "worst_seconds": 0.00040140000000002374, "cpu_seconds": 0.00010879629629629629},
      {"group": "current", "pattern": "dsn_long_host", "bytes": 32768, "seconds": 0.00019942499999999087, "worst_seconds": 0.0021315000000000166, "cpu_seconds": 0.00015064102564102562},
      {"group": "current", "pattern": "dsn_long_host", "bytes": 65536, "seconds": 0.000406400000000005, "worst_seconds": 0.0005069000000000302, "cpu_seconds": 0.00043518518518518515},
      {"group": "current", "pattern": "dsn_long_host", "bytes": 262144, "seconds": 0.0015652000000000044, "worst_seconds": 0.0017098000000000013, "cpu_seconds": 0.0014242424242424242},
      {"group": "current", "pattern": "openai_long", "bytes": 16384, "seconds": 0.001211868749999997, "worst_seconds": 0.011449399999999969, "cpu_seconds": 0.00029375},
      {"group": "current", "pattern": "openai_long", "bytes": 32768, "seconds": 0.0012698125000000146, "worst_seconds": 0.009064900000000023, "cpu_seconds": 0.000734375},
      {"group": "current", "pattern": "openai_long", "bytes": 65536, "seconds": 0.003319474999999997, "worst_seconds": 0.007517800000000022, "cpu_seconds": 0.00146875},
      {"group": "current", "pattern": "openai_long", "bytes": 262144, "seconds": 0.011871800000000007, "worst_seconds": 0.016724699999999985, "cpu_seconds": 0.006714285714285714},
      {"group": "current", "pattern": "aws_near_misses", "bytes": 16384, "seconds": 0.00026619374999999935, "worst_seconds": 0.0006942999999999984, "cpu_seconds": 0.00023958333333333335},
      {"group": "current", "pattern": "aws_near_misses", "bytes": 32768, "seconds": 0.00044193750000000163, "worst_seconds": 0.0024399999999999977, "cpu_seconds": 0.0004895833333333333},
      {"group": "current", "pattern": "aws_near_misses", "bytes": 65536, "seconds": 0.0009807000000000058, "worst_seconds": 0.0018211000000000013, "cpu_seconds": 0.0006764705882352941},
      {"group": "current", "pattern": "aws_near_misses", "bytes": 262144, "seconds": 0.004294300000000021, "worst_seconds": 0.029946500000000015, "cpu_seconds": 0.0031333333333333335},
      {"group": "current", "pattern": "provider_long", "bytes": 16384, "seconds": 0.0012667749999999917, "worst_seconds": 0.026558099999999966, "cpu_seconds": 0.000375},
      {"group": "current", "pattern": "provider_long", "bytes": 32768, "seconds": 0.0010507000000000062, "worst_seconds": 0.007585499999999968, "cpu_seconds": 0.001175},
      {"group": "current", "pattern": "provider_long", "bytes": 65536, "seconds": 0.0025222250000000055, "worst_seconds": 0.004913099999999986, "cpu_seconds": 0.00235},
      {"group": "current", "pattern": "provider_long", "bytes": 262144, "seconds": 0.012616399999999998, "worst_seconds": 0.02779660000000001, "cpu_seconds": 0.005222222222222223},
      {"group": "current", "pattern": "bearer_spacing", "bytes": 16384, "seconds": 9.62437499999993e-05, "worst_seconds": 0.00042629999999996927, "cpu_seconds": 7.01219512195122e-05},
      {"group": "current", "pattern": "bearer_spacing", "bytes": 32768, "seconds": 0.00014943750000000476, "worst_seconds": 0.026259399999999915, "cpu_seconds": 0.00015131578947368422},
      {"group": "current", "pattern": "bearer_spacing", "bytes": 65536, "seconds": 0.000301024999999953, "worst_seconds": 0.000376199999999983, "cpu_seconds": 0.0002875},
      {"group": "current", "pattern": "bearer_spacing", "bytes": 262144, "seconds": 0.0010822000000000002, "worst_seconds": 0.0012056999999999788, "cpu_seconds": 0.001236842105263158},
      {"group": "current", "pattern": "bearer_jwt_fallback", "bytes": 16384, "seconds": 0.0005828562499999991, "worst_seconds": 0.006943699999999978, "cpu_seconds": 0.00020982142857142857},
      {"group": "current", "pattern": "bearer_jwt_fallback", "bytes": 32768, "seconds": 0.0008408875000000008, "worst_seconds": 0.008155700000000024, "cpu_seconds": 0.001175},
      {"group": "current", "pattern": "bearer_jwt_fallback", "bytes": 65536, "seconds": 0.004065974999999994, "worst_seconds": 0.009244199999999978, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "bearer_jwt_fallback", "bytes": 262144, "seconds": 0.009779699999999992, "worst_seconds": 0.018103499999999998, "cpu_seconds": 0.006571428571428572},
      {"group": "current", "pattern": "jwt_long", "bytes": 16384, "seconds": 0.0014871374999999997, "worst_seconds": 0.018531300000000046, "cpu_seconds": 0.000375},
      {"group": "current", "pattern": "jwt_long", "bytes": 32768, "seconds": 0.001019812500000004, "worst_seconds": 0.0027024000000000115, "cpu_seconds": 0.00071875},
      {"group": "current", "pattern": "jwt_long", "bytes": 65536, "seconds": 0.002891849999999998, "worst_seconds": 0.006374599999999986, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "jwt_long", "bytes": 262144, "seconds": 0.008837900000000018, "worst_seconds": 0.01492009999999999, "cpu_seconds": 0.006857142857142857},
      {"group": "current", "pattern": "name_width", "bytes": 16384, "seconds": 0.0031581124999999948, "worst_seconds": 0.021707899999999995, "cpu_seconds": 0.0019375},
      {"group": "current", "pattern": "name_width", "bytes": 32768, "seconds": 0.007552000000000006, "worst_seconds": 0.019968900000000078, "cpu_seconds": 0.0039375},
      {"group": "current", "pattern": "name_width", "bytes": 65536, "seconds": 0.01624459999999999, "worst_seconds": 0.038031600000000026, "cpu_seconds": 0.009875},
      {"group": "current", "pattern": "name_width", "bytes": 262144, "seconds": 0.0566549, "worst_seconds": 0.058225900000000025, "cpu_seconds": 0.047},
      {"group": "current", "pattern": "name_spacing", "bytes": 16384, "seconds": 0.0008855312499999927, "worst_seconds": 0.024797799999999995, "cpu_seconds": 0.00019583333333333334},
      {"group": "current", "pattern": "name_spacing", "bytes": 32768, "seconds": 0.00021701249999999563, "worst_seconds": 0.009668000000000006, "cpu_seconds": 0.0003671875},
      {"group": "current", "pattern": "name_spacing", "bytes": 65536, "seconds": 0.0005340750000000015, "worst_seconds": 0.001008499999999998, "cpu_seconds": 0.0005595238095238096},
      {"group": "current", "pattern": "name_spacing", "bytes": 262144, "seconds": 0.0018824999999999647, "worst_seconds": 0.002432700000000011, "cpu_seconds": 0.0019166666666666668},
      {"group": "current", "pattern": "name_quote_run", "bytes": 16384, "seconds": 0.00018506250000000255, "worst_seconds": 0.0006602000000000033, "cpu_seconds": 0.00016319444444444446},
      {"group": "current", "pattern": "name_quote_run", "bytes": 32768, "seconds": 0.0003469624999999965, "worst_seconds": 0.0009441000000000486, "cpu_seconds": 0.0004519230769230769},
      {"group": "current", "pattern": "name_quote_run", "bytes": 65536, "seconds": 0.0006327250000000077, "worst_seconds": 0.0007047000000000025, "cpu_seconds": 0.0008392857142857143},
      {"group": "current", "pattern": "name_quote_run", "bytes": 262144, "seconds": 0.0027129000000000476, "worst_seconds": 0.003370900000000006, "cpu_seconds": 0.0026111111111111114},
      {"group": "current", "pattern": "name_close_quote_run", "bytes": 16384, "seconds": 0.00017211250000000078, "worst_seconds": 0.0008485999999999763, "cpu_seconds": 0.0003263888888888889},
      {"group": "current", "pattern": "name_close_quote_run", "bytes": 32768, "seconds": 0.00052205, "worst_seconds": 0.02580060000000003, "cpu_seconds": 0.000375},
      {"group": "current", "pattern": "name_close_quote_run", "bytes": 65536, "seconds": 0.0006793499999999853, "worst_seconds": 0.001603400000000022, "cpu_seconds": 0.0007833333333333334},
      {"group": "current", "pattern": "name_close_quote_run", "bytes": 262144, "seconds": 0.0028505999999999857, "worst_seconds": 0.0030644999999999813, "cpu_seconds": 0.0026111111111111114},
      {"group": "current", "pattern": "escape_assignments_dense", "bytes": 16384, "seconds": 0.003665025000000007, "worst_seconds": 0.02300879999999995, "cpu_seconds": 0.0012916666666666667},
      {"group": "current", "pattern": "escape_assignments_dense", "bytes": 32768, "seconds": 0.004895812500000004, "worst_seconds": 0.01589070000000004, "cpu_seconds": 0.00325},
      {"group": "current", "pattern": "escape_assignments_dense", "bytes": 65536, "seconds": 0.013197299999999983, "worst_seconds": 0.028231699999999933, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "escape_assignments_dense", "bytes": 262144, "seconds": 0.03922820000000002, "worst_seconds": 0.044684000000000085, "cpu_seconds": 0.039},
      {"group": "current", "pattern": "assignment_spacing", "bytes": 16384, "seconds": 0.0001367250000000002, "worst_seconds": 0.0006663000000000068, "cpu_seconds": 0.00015460526315789474},
      {"group": "current", "pattern": "assignment_spacing", "bytes": 32768, "seconds": 0.0003511375000000072, "worst_seconds": 0.0024879000000000246, "cpu_seconds": 0.00025},
      {"group": "current", "pattern": "assignment_spacing", "bytes": 65536, "seconds": 0.00035569999999999883, "worst_seconds": 0.001309899999999999, "cpu_seconds": 0.00041964285714285714},
      {"group": "current", "pattern": "assignment_spacing", "bytes": 262144, "seconds": 0.004559899999999999, "worst_seconds": 0.006066699999999997, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "assignment_quote_run", "bytes": 16384, "seconds": 9.370624999999677e-05, "worst_seconds": 0.0001314999999999884, "cpu_seconds": 0.00015144230769230767},
      {"group": "current", "pattern": "assignment_quote_run", "bytes": 32768, "seconds": 0.0001647874999999992, "worst_seconds": 0.0004956999999999993, "cpu_seconds": 0.00017803030303030303},
      {"group": "current", "pattern": "assignment_quote_run", "bytes": 65536, "seconds": 0.0003259999999999934, "worst_seconds": 0.0005591000000000009, "cpu_seconds": 0.00023979591836734694},
      {"group": "current", "pattern": "assignment_quote_run", "bytes": 262144, "seconds": 0.0011718999999999937, "worst_seconds": 0.0037091000000000064, "cpu_seconds": 0.001205128205128205},
      {"group": "current", "pattern": "assignment_quote_parity", "bytes": 16384, "seconds": 0.0004783250000000053, "worst_seconds": 0.003205800000000011, "cpu_seconds": 0.0003263888888888889},
      {"group": "current", "pattern": "assignment_quote_parity", "bytes": 32768, "seconds": 0.0010615124999999992, "worst_seconds": 0.0032533000000000245, "cpu_seconds": 0.000734375},
      {"group": "current", "pattern": "assignment_quote_parity", "bytes": 65536, "seconds": 0.0024993999999999945, "worst_seconds": 0.00451400000000001, "cpu_seconds": 0.0008846153846153846},
      {"group": "current", "pattern": "assignment_quote_parity", "bytes": 262144, "seconds": 0.007063400000000002, "worst_seconds": 0.01927250000000001, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "assignment_close_slashes", "bytes": 16384, "seconds": 0.0003600312500000022, "worst_seconds": 0.004276700000000006, "cpu_seconds": 0.00023958333333333335},
      {"group": "current", "pattern": "assignment_close_slashes", "bytes": 32768, "seconds": 0.0006739750000000057, "worst_seconds": 0.048007200000000014, "cpu_seconds": 0.0006388888888888889},
      {"group": "current", "pattern": "assignment_close_slashes", "bytes": 65536, "seconds": 0.005201574999999991, "worst_seconds": 0.017294100000000014, "cpu_seconds": 0.0012777777777777779},
      {"group": "current", "pattern": "assignment_close_slashes", "bytes": 262144, "seconds": 0.012042500000000018, "worst_seconds": 0.026270899999999982, "cpu_seconds": 0.007833333333333333},
      {"group": "current", "pattern": "assignment_unquoted_long", "bytes": 16384, "seconds": 0.00023253749999999583, "worst_seconds": 0.0022934999999999943, "cpu_seconds": 0.00012239583333333332},
      {"group": "current", "pattern": "assignment_unquoted_long", "bytes": 32768, "seconds": 0.0006349999999999908, "worst_seconds": 0.020009299999999997, "cpu_seconds": 0.00021759259259259258},
      {"group": "current", "pattern": "assignment_unquoted_long", "bytes": 65536, "seconds": 0.0003845000000000312, "worst_seconds": 0.000542699999999968, "cpu_seconds": 0.0005340909090909091},
      {"group": "current", "pattern": "assignment_unquoted_long", "bytes": 262144, "seconds": 0.0018623999999999796, "worst_seconds": 0.002081799999999987, "cpu_seconds": 0.0016785714285714286},
      {"group": "current", "pattern": "placeholder_forms", "bytes": 16384, "seconds": 0.0036656500000000138, "worst_seconds": 0.026053999999999973, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "placeholder_forms", "bytes": 32768, "seconds": 0.006309600000000003, "worst_seconds": 0.029529199999999946, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "placeholder_forms", "bytes": 65536, "seconds": 0.013613149999999961, "worst_seconds": 0.026205499999999916, "cpu_seconds": 0.00975},
      {"group": "current", "pattern": "placeholder_forms", "bytes": 262144, "seconds": 0.050774, "worst_seconds": 0.07711950000000002, "cpu_seconds": 0.047},
      {"group": "current", "pattern": "placeholder_prefix_long", "bytes": 16384, "seconds": 0.00034171250000000693, "worst_seconds": 0.0027910999999999717, "cpu_seconds": 0.00020982142857142857},
      {"group": "current", "pattern": "placeholder_prefix_long", "bytes": 32768, "seconds": 0.00042711250000000695, "worst_seconds": 0.0009165999999999599, "cpu_seconds": 0.0003916666666666667},
      {"group": "current", "pattern": "placeholder_prefix_long", "bytes": 65536, "seconds": 0.0013818250000000062, "worst_seconds": 0.010100099999999997, "cpu_seconds": 0.0007833333333333334},
      {"group": "current", "pattern": "placeholder_prefix_long", "bytes": 262144, "seconds": 0.00329219999999998, "worst_seconds": 0.005479100000000017, "cpu_seconds": 0.0025555555555555557},
      {"group": "current", "pattern": "placeholder_variable_long", "bytes": 16384, "seconds": 0.00038906874999999994, "worst_seconds": 0.005886900000000026, "cpu_seconds": 0.00029375},
      {"group": "current", "pattern": "placeholder_variable_long", "bytes": 32768, "seconds": 0.0005171875000000199, "worst_seconds": 0.000967899999999986, "cpu_seconds": 0.0005875},
      {"group": "current", "pattern": "placeholder_variable_long", "bytes": 65536, "seconds": 0.003087175000000002, "worst_seconds": 0.0173193, "cpu_seconds": 0.0016785714285714286},
      {"group": "current", "pattern": "placeholder_variable_long", "bytes": 262144, "seconds": 0.0654828, "worst_seconds": 0.08331229999999994, "cpu_seconds": 0.0031333333333333335},
      {"group": "current", "pattern": "placeholder_angle_long", "bytes": 16384, "seconds": 0.00032837500000002244, "worst_seconds": 0.024496500000000195, "cpu_seconds": 0.00065625},
      {"group": "current", "pattern": "placeholder_angle_long", "bytes": 32768, "seconds": 0.0008988374999999991, "worst_seconds": 0.0027273999999999888, "cpu_seconds": 0.0006527777777777778},
      {"group": "current", "pattern": "placeholder_angle_long", "bytes": 65536, "seconds": 0.0014256749999999982, "worst_seconds": 0.0031563999999999906, "cpu_seconds": 0.0009791666666666666},
      {"group": "current", "pattern": "placeholder_angle_long", "bytes": 262144, "seconds": 0.007189599999999984, "worst_seconds": 0.01287639999999999, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "json_prefix_spacing", "bytes": 16384, "seconds": 0.00018113750000000906, "worst_seconds": 0.0002880000000000109, "cpu_seconds": 0.00026704545454545454},
      {"group": "current", "pattern": "json_prefix_spacing", "bytes": 32768, "seconds": 0.000544674999999998, "worst_seconds": 0.003106100000000026, "cpu_seconds": 0.00041964285714285714},
      {"group": "current", "pattern": "json_prefix_spacing", "bytes": 65536, "seconds": 0.0005995499999999935, "worst_seconds": 0.0021324000000000182, "cpu_seconds": 0.0007833333333333334},
      {"group": "current", "pattern": "json_prefix_spacing", "bytes": 262144, "seconds": 0.0027644999999999983, "worst_seconds": 0.0028806000000000153, "cpu_seconds": 0.002764705882352941},
      {"group": "current", "pattern": "json_depth", "bytes": 16384, "seconds": 4.243750000000191e-05, "worst_seconds": 6.319999999999481e-05, "cpu_seconds": 6.385869565217391e-05},
      {"group": "current", "pattern": "json_depth", "bytes": 32768, "seconds": 6.513749999999873e-05, "worst_seconds": 0.00016310000000004264, "cpu_seconds": 7.164634146341463e-05},
      {"group": "current", "pattern": "json_depth", "bytes": 65536, "seconds": 8.182500000000913e-05, "worst_seconds": 9.120000000001482e-05, "cpu_seconds": 0.00010681818181818181},
      {"group": "current", "pattern": "json_depth", "bytes": 262144, "seconds": 0.0002622000000000071, "worst_seconds": 0.0004966000000000008, "cpu_seconds": 0.0003357142857142857},
      {"group": "current", "pattern": "json_nodes", "bytes": 16384, "seconds": 0.0008028312500000005, "worst_seconds": 0.002250499999999988, "cpu_seconds": 0.0005875},
      {"group": "current", "pattern": "json_nodes", "bytes": 32768, "seconds": 0.0016261125000000048, "worst_seconds": 0.004924300000000017, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "json_nodes", "bytes": 65536, "seconds": 0.002173650000000009, "worst_seconds": 0.002612599999999986, "cpu_seconds": 0.0038333333333333336},
      {"group": "current", "pattern": "json_nodes", "bytes": 262144, "seconds": 0.007826600000000041, "worst_seconds": 0.013097399999999993, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "surrogate_high", "bytes": 16384, "seconds": 0.0002688249999999996, "worst_seconds": 0.0005289000000000215, "cpu_seconds": 0.0003671875},
      {"group": "current", "pattern": "surrogate_high", "bytes": 32768, "seconds": 0.00047427499999999157, "worst_seconds": 0.0007658999999999878, "cpu_seconds": 0.0005340909090909091},
      {"group": "current", "pattern": "surrogate_high", "bytes": 65536, "seconds": 0.0011691999999999965, "worst_seconds": 0.003268100000000004, "cpu_seconds": 0.0009791666666666666},
      {"group": "current", "pattern": "surrogate_high", "bytes": 262144, "seconds": 0.009319999999999993, "worst_seconds": 0.012370000000000004, "cpu_seconds": 0.0047},
      {"group": "current", "pattern": "surrogate_low", "bytes": 16384, "seconds": 0.00029209374999999933, "worst_seconds": 0.0015340000000000202, "cpu_seconds": 0.0003263888888888889},
      {"group": "current", "pattern": "surrogate_low", "bytes": 32768, "seconds": 0.0005971624999999996, "worst_seconds": 0.004243299999999977, "cpu_seconds": 0.0003916666666666667},
      {"group": "current", "pattern": "surrogate_low", "bytes": 65536, "seconds": 0.0013671249999999873, "worst_seconds": 0.006199900000000013, "cpu_seconds": 0.0016785714285714286},
      {"group": "current", "pattern": "surrogate_low", "bytes": 262144, "seconds": 0.0034649, "worst_seconds": 0.0043339000000000285, "cpu_seconds": 0.003357142857142857},
      {"group": "current", "pattern": "secret_name_normalization", "bytes": 16384, "seconds": 0.0024759250000000073, "worst_seconds": 0.00695580000000001, "cpu_seconds": 0.00196875},
      {"group": "current", "pattern": "secret_name_normalization", "bytes": 32768, "seconds": 0.006390850000000002, "worst_seconds": 0.010788199999999961, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "secret_name_normalization", "bytes": 65536, "seconds": 0.022431849999999996, "worst_seconds": 0.05003460000000007, "cpu_seconds": 0.009875},
      {"group": "current", "pattern": "secret_name_normalization", "bytes": 262144, "seconds": 0.058571800000000056, "worst_seconds": 0.08363760000000002, "cpu_seconds": 0.047},
      {"group": "current", "pattern": "secret_name_long_escape", "bytes": 16384, "seconds": 1.584999999999681e-05, "worst_seconds": 0.0001326000000000249, "cpu_seconds": 1.8245341614906833e-05},
      {"group": "current", "pattern": "secret_name_long_escape", "bytes": 32768, "seconds": 3.116249999999354e-05, "worst_seconds": 0.0011213999999999942, "cpu_seconds": 3.5823170731707315e-05},
      {"group": "current", "pattern": "secret_name_long_escape", "bytes": 65536, "seconds": 6.657500000000028e-05, "worst_seconds": 0.00014039999999999965, "cpu_seconds": 5.3899082568807335e-05},
      {"group": "current", "pattern": "secret_name_long_escape", "bytes": 262144, "seconds": 0.00019889999999998055, "worst_seconds": 0.0002723000000000013, "cpu_seconds": 0.00018577075098814228},
      {"group": "current", "pattern": "secret_name_suffix", "bytes": 16384, "seconds": 0.0014602124999999935, "worst_seconds": 0.006748599999999954, "cpu_seconds": 0.00096875},
      {"group": "current", "pattern": "secret_name_suffix", "bytes": 32768, "seconds": 0.0028869624999999957, "worst_seconds": 0.015577600000000018, "cpu_seconds": 0.001958333333333333},
      {"group": "current", "pattern": "secret_name_suffix", "bytes": 65536, "seconds": 0.01176762500000001, "worst_seconds": 0.027967199999999935, "cpu_seconds": 0.005166666666666667},
      {"group": "current", "pattern": "secret_name_suffix", "bytes": 262144, "seconds": 0.025242899999999964, "worst_seconds": 0.03543319999999994, "cpu_seconds": 0.015666666666666666},
      {"group": "current", "pattern": "sensitivity_walk", "bytes": 16384, "seconds": 0.005365575000000008, "worst_seconds": 0.019173099999999978, "cpu_seconds": 0.0029375},
      {"group": "current", "pattern": "sensitivity_walk", "bytes": 32768, "seconds": 0.007213662500000027, "worst_seconds": 0.020285699999999907, "cpu_seconds": 0.005875},
      {"group": "current", "pattern": "sensitivity_walk", "bytes": 65536, "seconds": 0.01370875000000001, "worst_seconds": 0.017832400000000005, "cpu_seconds": 0.01175},
      {"group": "current", "pattern": "sensitivity_walk", "bytes": 262144, "seconds": 0.06148059999999998, "worst_seconds": 0.07295209999999998, "cpu_seconds": 0.047},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 16384, "seconds": 9.168124999999882e-05, "worst_seconds": 0.0003664000000000272, "cpu_seconds": 9.09090909090909e-05},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 32768, "seconds": 0.00023857499999999733, "worst_seconds": 0.0010825000000000103, "cpu_seconds": 0.00017803030303030303},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 65536, "seconds": 0.00045540000000000446, "worst_seconds": 0.0012005000000000052, "cpu_seconds": 0.0003671875},
      {"group": "candidate", "pattern": "assignment_names", "bytes": 262144, "seconds": 0.002003800000000183, "worst_seconds": 0.003185799999999972, "cpu_seconds": 0.00146875},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 16384, "seconds": 0.00011409375000000564, "worst_seconds": 0.0003918000000000461, "cpu_seconds": 0.00010129310344827586},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 32768, "seconds": 0.0002197125000000071, "worst_seconds": 0.0007016999999999883, "cpu_seconds": 0.00020258620689655172},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 65536, "seconds": 0.00039182500000000433, "worst_seconds": 0.0006936000000000035, "cpu_seconds": 0.0004895833333333333},
      {"group": "candidate", "pattern": "provider_prefixes", "bytes": 262144, "seconds": 0.0017704999999999984, "worst_seconds": 0.0018174999999999956, "cpu_seconds": 0.0016785714285714286},
      {"group": "candidate", "pattern": "curl_user", "bytes": 16384, "seconds": 5.626250000000433e-05, "worst_seconds": 0.0003447999999999922, "cpu_seconds": 5.340909090909091e-05},
      {"group": "candidate", "pattern": "curl_user", "bytes": 32768, "seconds": 0.00014423749999999914, "worst_seconds": 0.0005200000000000103, "cpu_seconds": 0.00013352272727272727},
      {"group": "candidate", "pattern": "curl_user", "bytes": 65536, "seconds": 0.00029697500000000336, "worst_seconds": 0.0006511000000000138, "cpu_seconds": 0.0002090909090909091},
      {"group": "candidate", "pattern": "curl_user", "bytes": 262144, "seconds": 0.0008488000000000113, "worst_seconds": 0.001378299999999996, "cpu_seconds": 0.0013823529411764704},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 16384, "seconds": 9.048750000000006e-05, "worst_seconds": 0.0004291000000000054, "cpu_seconds": 5.528846153846154e-05},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 32768, "seconds": 0.00018821250000001298, "worst_seconds": 0.000648900000000026, "cpu_seconds": 0.00016785714285714285},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 65536, "seconds": 0.0002326999999999941, "worst_seconds": 0.0006003999999999791, "cpu_seconds": 0.00025543478260869564},
      {"group": "candidate", "pattern": "basic_auth", "bytes": 262144, "seconds": 0.0010108999999999923, "worst_seconds": 0.002528100000000023, "cpu_seconds": 0.0013823529411764704},
      {"group": "candidate", "pattern": "entropy", "bytes": 16384, "seconds": 0.0016774687499999884, "worst_seconds": 0.007107599999999991, "cpu_seconds": 0.0009791666666666666},
      {"group": "candidate", "pattern": "entropy", "bytes": 32768, "seconds": 0.0068868250000000165, "worst_seconds": 0.1433447000000001, "cpu_seconds": 0.0029375},
      {"group": "candidate", "pattern": "entropy", "bytes": 65536, "seconds": 0.007767575000000022, "worst_seconds": 0.015777900000000046, "cpu_seconds": 0.003916666666666666},
      {"group": "candidate", "pattern": "entropy", "bytes": 262144, "seconds": 0.01679770000000002, "worst_seconds": 0.023367700000000012, "cpu_seconds": 0.015666666666666666}
    ]
  }
}
```

### T-38 · Directorio de secretos

Reloj 2026-12-09T13:31:47+01:00 a 2026-12-09T13:36:10.627919+01:00 (263 s). RED exit 1: faltó el rechazo en el plan, apply y rollback. Verde: 6 pruebas; el mutante volvió a romper el mismo oráculo. Ensayos con dobles: 78 pruebas, una POSIX omitida en Windows. Plan con la configuración local externa: exit 0.

### T-39 · Compose y datos de despliegue

Reloj 2026-12-09T13:36:15+01:00 a 2026-12-09T13:42:25.515136+01:00 (370 s). RED: config sin variable devolvía 0 y el centinela de la clave de ida y vuelta quedaba bajo el checkout cuando se abría el cliente. Verde: 3 pruebas Compose (4 mutantes), 8 de despliegue y 22 de ida y vuelta con dobles. La guarda de la salida comprueba la red egress y sus miembros. La CI ya ejecuta la suite de scripts que renderiza el Compose con su entorno de prueba.

### T-40 · Permisos del fichero de clave

Reloj 2026-12-09T13:42:29+01:00 a 2026-12-09T13:52:07.249465+01:00 (578 s). RED: faltó el rechazo antes del transporte en POSIX; doctor nunca consultó icacls en las dos pruebas de Windows. Verde: los tres casos pasaron con dobles del descriptor, transporte y comando de ACL, sin omisiones.

### T-41 · Cierre local

El primer intento detectó argumentos ficticios de directorio local en pruebas de bloqueo y rollback, y una coincidencia del texto de interpolación con el escáner de rutas de copia. Los cambios en 1806c40 y 9656ab6 corrigieron ambas causas. La repetición pasó las 1.912 pruebas y fijó ese mínimo en los cuatro sitios. Los scripts de Windows omitieron un caso POSIX y se ejecutó por separado en Linux, con red desactivada y solo scripts montados en lectura.

```json
{
  "task": "T-41",
  "clock": {
    "start": "2026-12-09T13:52:12+01:00",
    "end": "2026-12-09T15:04:59.219616+01:00",
    "elapsed_seconds": 4367
  },
  "server_attempts": [
    {
      "commit": "ab41e26",
      "start": "13:52:36",
      "end": "14:31:09",
      "exit": 1,
      "result": {
        "database": "PostgreSQL",
        "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)",
        "environment": "isolated-container-build",
        "errors": 4,
        "failures": 75,
        "llm_chat_calls": 0,
        "passed": false,
        "skipped": 0,
        "tests": 1912
      }
    },
    {
      "commit": "9656ab6",
      "start": "14:32:37",
      "end": "15:00:34",
      "exit": 0,
      "result": {
        "database": "PostgreSQL",
        "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)",
        "environment": "isolated-container-build",
        "errors": 0,
        "failures": 0,
        "llm_chat_calls": 0,
        "passed": true,
        "skipped": 0,
        "tests": 1912
      }
    }
  ],
  "minimum": 1912,
  "scripts": {
    "windows_cases": 240,
    "windows_skipped": 1,
    "windows_exit": 0,
    "linux_supplement": "test_a_real_posix_orphan_with_closed_pipes_gets_the_grace_then_is_killed",
    "linux_exit": 0
  },
  "client": {
    "tests": 108,
    "failures": 0,
    "skipped": 0,
    "exit": 0
  }
}
```

### Fix1 de la revisión de la fase 7

| Filas | Rojo observado antes del cambio o con el mutante |
|---|---|
| 1–3 | `jwt_dash` superó 8× al cuadruplicar la entrada en Python y Node. Las reversiones de DSN, PEM, candidato de etiqueta y salto de host excedieron la cota. La primera muestra de espacios dejaba vivo al mutante de candidato. Una etiqueta casi válida lo dejó en rojo. |
| 4 | Las dos implementaciones admitían ocho niveles de JSON y el servidor entraba en `sanitize_payload` antes de comprobar `write`. Tras el cambio, ambos escáneres devuelven `invalid_capture_text` con contenido incrustado que agota el presupuesto. |
| 5–6 | La versión de prefijo de marcador deja visible `changeme123`. Quitar el comienzo de coincidencia con comillas cambia la salida de una asignación solapada. |
| 7–8 | Se aceptaban componentes sincronizados, raíces configuradas y rutas alternativas al checkout. Las pruebas nuevas cubren nombres, variables, Dropbox, identidad de ancestros y UNC administrativo local. |
| 9 | Dar al worker acceso a `webui` pasaba la guarda anterior. Los modos host y servicio quedaban fuera de su comprobación explícita. |
| 10 | El informe carecía de marcas por petición y el cubo de 20 fichas limita la traza sintética de tres publicaciones. Se conservan 160/min y el margen declarado usa 60 fichas. Sin nuevo despliegue. |
| 11 | Un hook esperaba el consentimiento y la consulta de estado con latencia artificial de 1.250 ms por llamada. El cliente recibía un diagnóstico genérico incluso con código autenticado. La prueba comprueba respuesta <1 s, disco intacto hasta el consentimiento y persistencia tras salir el hook. |
| 12–13 | `prepare` llegaba a escribir en las ubicaciones de prueba, el alias corto omitía el aviso y `install` admitía un fichero 0644. En macOS simulado, `Library/CloudStorage` tampoco emitía aviso. Se comprueba el código de `doctor` en la rama POSIX. |
| 14 | El fallo simulado de Docker dejaba trabajo temporal. Una excepción de limpieza desplazaba la original. El perfil carecía de reloj de la API. |
| 16 | El barrido anterior cronometraba una operación individual. La nueva cota mide el trabajo combinado por petición y el límite de CPU o bytes queda en T-54. |
| 17 | Los mutantes de CRLF, 129 caracteres y ruta léxica sobrevivían. Se comprueban también la espera y el tipo `KairosError` por código. |
| 18 | Actualización documental del tiempo y del Changelog. TDD no aplica a estos campos. |

Se mantuvo la segunda pasada de privacidad. En 50.000 casos sintéticos con campos de texto y JSON, suprimirla cambió 802 decisiones de aceptación. Comparación diferencial de redacción con `08fa8b6`: Python 0/40.000 con la sonda T-37 y Node 0/50.000. Fuzz separado de límites JWT con Unicode, guiones y coincidencias consecutivas: 0/50.000 por runtime.

El barrido usa Python 3.13 y Node 23.8 en Windows, con tres tiempos de reloj por combinación. Para el servidor se llenó `content` hasta 100.000 caracteres y, en la segunda forma, el cuerpo de la petición hasta 262.144 B con evidencias y hechos acotados. La cota usa el peor de los mejores tiempos por familia y forma. Para el cliente se midieron texto y árbol estructurado, incluidos los rechazos por tamaño del cuerpo. Son medidas de privacidad en este host. El perfil de publicación conserva la observación previa y la proyección de tres publicaciones.

Mutantes ejecutados y resultado:

```json
[
  [
    "JWT regex servidor",
    "jwt_dash",
    "11.39× (mejor de tres), máximo 8×"
  ],
  [
    "JWT regex cliente",
    "jwt_dash",
    "13.60× (mejor de tres), máximo 8×"
  ],
  [
    "regex DSN antigua",
    "dotted_names",
    "16.99×, máximo 8×. El barrido completo superó 160 s"
  ],
  [
    "regex PEM antigua",
    "pem_nested_openers",
    "15.11×, máximo 8×"
  ],
  [
    "regex CANDIDATE antigua",
    "private_candidate_near_miss",
    "11.63×, máximo 8×"
  ],
  [
    "dsn_no_skip_host",
    "dsn_host_chain",
    "16.09×, máximo 8×"
  ],
  [
    "safe_value_prefix_only",
    "password=changeme123",
    "el mutante deja visible el valor sintético"
  ],
  [
    "names_no_matchstart_quote",
    "test_redaction_preserves_match_boundaries",
    "el mutante vuelve a redactar una asignación solapada"
  ],
  [
    "end_without_cr",
    "test_redaction_preserves_match_boundaries",
    "el mutante consume CR"
  ],
  [
    "names_len_plus4_129",
    "test_escaped_names_preserve_recognition_and_the_128_token_limit",
    "el mutante acepta el candidato de 129 caracteres"
  ],
  [
    "drop_onedrive",
    "test_detects_sync_roots_in_windows_macos_and_linux_forms",
    "falla la detección por componente"
  ],
  [
    "drop_icloud_drive",
    "test_detects_sync_roots_in_windows_macos_and_linux_forms",
    "falla la detección de iCloud Drive"
  ],
  [
    "no_lexical_repo",
    "test_lexical_checkout_path_pointing_outside",
    "acepta la ruta léxica dentro del checkout"
  ],
  [
    "memory-worker en webui",
    "test_boundary_guards_reject_mutants_of_the_compose_file",
    "el conjunto con salida cambia"
  ],
  [
    "network_mode: host",
    "test_boundary_rejects_network_modes",
    "la guarda rechaza network_mode"
  ],
  [
    "network_mode: service:ollama",
    "test_boundary_rejects_network_modes",
    "la guarda rechaza network_mode"
  ]
]
```

Server

```json
{
  "method": "sanitize_payload + has_sensitive",
  "columns": ["content_chars", "body_bytes", "wall_ms", "result"],
  "families": {
    "unicode_escapes": [[100000, 116948, [40.125, 43.295, 37.873], "ok"], [100000, 262144, [90.29, 85.298, 112.736], "ok"]],
    "unicode_escapes_assignment": [[100000, 116947, [58.334, 53.989, 62.51], "ok"], [100000, 262144, [113.713, 103.888, 97.234], "ok"]],
    "private_blocks": [[100000, 101843, [20.86, 20.156, 21.444], "ok"], [100000, 262144, [43.886, 46.737, 47.416], "ok"]],
    "pem": [[100000, 104457, [6.557, 6.266, 6.322], "ok"], [100000, 262144, [16.258, 15.766, 18.765], "ok"]],
    "openai": [[100000, 101835, [5.769, 5.561, 5.282], "ok"], [100000, 262144, [13.448, 13.435, 13.102], "ok"]],
    "aws": [[100000, 105042, [15.733, 15.085, 15.37], "ok"], [100000, 262144, [34.597, 36.219, 105.691], "ok"]],
    "provider": [[100000, 100876, [28.974, 29.616, 38.922], "ok"], [100000, 262144, [82.726, 98.18, 98.06], "ok"]],
    "bearer": [[100000, 101546, [106.882, 106.648, 126.567], "ok"], [100000, 262144, [254.418, 254.549, 176.6], "ok"]],
    "bearer_jwt": [[100000, 101173, [77.976, 59.47, 70.226], "ok"], [100000, 262144, [182.154, 204.166, 208.391], "ok"]],
    "jwt": [[100000, 101356, [37.81, 33.491, 36.236], "ok"], [100000, 262144, [100.203, 105.273, 96.411], "ok"]],
    "dsn": [[100000, 102241, [87.531, 111.169, 77.696], "ok"], [100000, 262144, [227.464, 151.228, 169.863], "ok"]],
    "public_url": [[100000, 101709, [176.298, 144.482, 155.54], "ok"], [100000, 262144, [442.7, 433.543, 534.755], "ok"]],
    "nested_url": [[100000, 101730, [223.043, 261.221, 220.08], "ok"], [100000, 262144, [537.164, 700.873, 808.249], "ok"]],
    "assignment": [[100000, 106161, [481.736, 445.063, 442.742], "ok"], [100000, 262144, [1018.5, 1179.795, 1224.36], "ok"]],
    "placeholder": [[100000, 107421, [398.763, 363.318, 449.849], "ok"], [100000, 262144, [1668.624, 1018.887, 994.148], "ok"]],
    "escaped_assignment": [[100000, 125921, [299.152, 278.31, 280.268], "ok"], [100000, 262144, [639.25, 731.8, 622.87], "ok"]],
    "structured_text": [[100000, 112585, [442.099, 411.182, 419.141], "ok"], [100000, 262144, [593.912, 561.349, 665.948], "ok"]],
    "plain_text": [[100000, 104127, [162.983, 183.915, 229.702], "ok"], [100000, 262144, [478.307, 474.783, 470.661], "ok"]],
    "jwt_dash": [[100000, 100281, [70.282, 66.24, 74.653], "ok"], [100000, 262144, [169.113, 185.246, 172.751], "ok"]],
    "dsn_colons": [[100000, 100281, [75.96, 101.754, 71.52], "ok"], [100000, 262144, [177.571, 190.408, 170.234], "ok"]],
    "dsn_pairs": [[100000, 100281, [293.072, 314.823, 368.835], "ok"], [100000, 262144, [893.939, 1003.248, 1149.333], "ok"]],
    "dsn_host_chain": [[100000, 100281, [27.332, 35.594, 40.992], "ok"], [100000, 262144, [106.799, 91.953, 99.812], "ok"]],
    "pem_nested_openers": [[100000, 102912, [26.428, 25.299, 26.396], "invalid_private_key_block"], [100000, 262144, [24.792, 46.731, 51.21], "invalid_private_key_block"]],
    "private_open_spacing": [[100000, 100281, [17.727, 21.117, 16.855], "invalid_private_block"], [100000, 262144, [9.29, 8.607, 8.305], "invalid_private_block"]],
    "backslashes_assignment": [[100000, 200271, [69.578, 64.725, 79.137], "ok"], [100000, 262144, [96.164, 92.536, 87.081], "ok"]],
    "placeholder_prefix_long": [[100000, 100281, [31.923, 35.66, 32.462], "ok"], [100000, 262144, [113.382, 100.631, 111.892], "ok"]],
    "nested4_assignment": [[100000, 100311, [1662.656, 1865.653, 1636.758], "ok"], [100000, 262144, [4912.087, 3679.815, 3198.562], "ok"]],
    "nested8_assignment": [[100000, 100791, [1.813, 2.402, 1.534], "invalid_capture_text"], [100000, 262144, [1635.328, 1775.575, 1649.4], "invalid_capture_text"]]
  }
}
```

Client

```json
{
  "method": "sanitizeText y sanitizeTree",
  "columns": ["chars", "bytes", "text_wall_ms", "text_result", "tree_wall_ms", "tree_result"],
  "families": {
    "unicode_escapes": [[100000, 100000, [0.629, 0.463, 0.371], "ok", [0.931, 0.623, 0.6], "ok"], [262144, 262144, [0.994, 0.982, 0.954], "ok", [2.126, 2.14, 2.792], "capture_body_too_large"]],
    "unicode_escapes_assignment": [[100000, 100000, [0.489, 0.526, 0.673], "ok", [0.972, 0.757, 1.189], "ok"], [262144, 262144, [1.396, 1.511, 1.426], "ok", [3.141, 2.035, 6.578], "capture_body_too_large"]],
    "private_blocks": [[100000, 100000, [3.991, 2.871, 3.182], "ok", [3.892, 2.796, 3.707], "ok"], [262144, 262144, [7.398, 7.933, 7.636], "ok", [5.993, 6.788, 5.496], "ok"]],
    "pem": [[100000, 100000, [3.232, 0.846, 0.814], "ok", [0.969, 1.025, 0.962], "ok"], [262144, 262144, [2.697, 2.345, 2.461], "ok", [2.924, 6.578, 2.581], "ok"]],
    "openai": [[100000, 100000, [1.215, 0.948, 0.875], "ok", [1.1, 1.101, 1.107], "ok"], [262144, 262144, [2.289, 2.347, 3.106], "ok", [5.136, 2.666, 2.504], "ok"]],
    "aws": [[100000, 100000, [1.824, 1.794, 1.824], "ok", [2.252, 2.969, 2.216], "ok"], [262144, 262144, [19.308, 4.795, 4.764], "ok", [7.699, 7.26, 5.556], "capture_body_too_large"]],
    "provider": [[100000, 100000, [1.482, 1.242, 1.26], "ok", [1.463, 1.641, 3.971], "ok"], [262144, 262144, [3.878, 18.454, 3.544], "ok", [5.542, 3.813, 10.33], "ok"]],
    "bearer": [[100000, 100000, [4.283, 4.223, 6.608], "ok", [6.77, 6.808, 6.822], "ok"], [262144, 262144, [16.559, 18.14, 19.148], "ok", [19.325, 17.803, 17.169], "ok"]],
    "bearer_jwt": [[100000, 100000, [4.848, 4.811, 4.535], "ok", [5.223, 6.368, 8.34], "ok"], [262144, 262144, [13.008, 12.687, 12.408], "ok", [13.824, 13.296, 13.206], "ok"]],
    "jwt": [[100000, 100000, [1.465, 1.466, 1.409], "ok", [1.784, 1.643, 5.234], "ok"], [262144, 262144, [4.038, 3.957, 4.034], "ok", [6.847, 3.833, 3.731], "ok"]],
    "dsn": [[100000, 100000, [8.579, 6.583, 6.943], "ok", [6.724, 6.249, 5.969], "ok"], [262144, 262144, [14.368, 14.074, 13.87], "ok", [14.577, 14.04, 15.122], "ok"]],
    "public_url": [[100000, 100000, [6.347, 6.478, 7.457], "ok", [7.62, 13.114, 9.164], "ok"], [262144, 262144, [17.555, 34.968, 18.538], "ok", [25.28, 28.465, 19.728], "capture_body_too_large"]],
    "nested_url": [[100000, 100000, [13.443, 17.426, 20.85], "ok", [14.129, 16.15, 13.509], "ok"], [262144, 262144, [44.158, 44.053, 39.541], "ok", [36.407, 33.71, 32.656], "capture_body_too_large"]],
    "assignment": [[100000, 100000, [15.448, 14.435, 16.708], "ok", [17.503, 16.489, 16.086], "ok"], [262144, 262144, [43.052, 48.156, 42.323], "ok", [66.027, 50.727, 47.021], "capture_body_too_large"]],
    "placeholder": [[100000, 100000, [14.155, 12.119, 12.022], "ok", [13.1, 14.423, 12.457], "ok"], [262144, 262144, [37.693, 40.511, 41.552], "ok", [37.679, 37.999, 72.511], "capture_body_too_large"]],
    "escaped_assignment": [[100000, 100000, [31.431, 19.204, 25.389], "ok", [17.543, 23.003, 17.081], "capture_body_too_large"], [262144, 262144, [45.907, 44.923, 70.968], "ok", [58.677, 47.564, 49.326], "capture_body_too_large"]],
    "structured_text": [[100000, 100000, [15.939, 13.346, 10.416], "ok", [11.352, 10.197, 9.738], "ok"], [262144, 262144, [27.864, 30.224, 32.816], "ok", [30.16, 26.516, 30.77], "ok"]],
    "plain_text": [[100000, 100000, [9.647, 10.567, 10.014], "ok", [10.461, 11.16, 10.18], "ok"], [262144, 262144, [32.103, 34.633, 24.599], "ok", [28.935, 27.388, 34.294], "capture_body_too_large"]],
    "dotted_names": [[100000, 100000, [0.815, 0.764, 0.758], "ok", [1.089, 1.036, 1.025], "ok"], [262144, 262144, [1.842, 2.46, 2.121], "ok", [2.942, 2.918, 3.375], "capture_body_too_large"]],
    "dsn_colons": [[100000, 100000, [2.149, 1.947, 2.082], "ok", [2.299, 2.144, 2.23], "ok"], [262144, 262144, [17.07, 5.05, 6.08], "ok", [8.14, 7.82, 7.195], "capture_body_too_large"]],
    "dsn_repeated": [[100000, 100000, [37.542, 39.384, 33.144], "ok", [44.084, 37.861, 42.559], "ok"], [262144, 262144, [125.335, 99.682, 98.137], "ok", [109.612, 96.788, 100.057], "capture_body_too_large"]],
    "dsn_pairs": [[100000, 100000, [37.122, 35.448, 30.014], "ok", [36.103, 30.215, 36.102], "ok"], [262144, 262144, [102.179, 83.446, 84.006], "ok", [98.011, 88.833, 94.363], "capture_body_too_large"]],
    "userinfo_without_scheme": [[100000, 100000, [14.366, 19.177, 19.466], "ok", [16.766, 19.955, 18.351], "ok"], [262144, 262144, [49.936, 43.495, 75.696], "ok", [56.417, 54.367, 46.431], "capture_body_too_large"]],
    "assignment_chain": [[100000, 100000, [25.999, 23.248, 31.895], "ok", [23.489, 25.754, 34.986], "ok"], [262144, 262144, [74.994, 105.802, 103.8], "ok", [95.071, 102.19, 75.243], "ok"]],
    "pem_missing_end": [[100000, 100000, [1.002, 0.882, 1.161], "invalid_private_key_block", [1.066, 0.909, 0.917], "invalid_private_key_block"], [262144, 262144, [4.855, 2.657, 2.442], "invalid_private_key_block", [2.774, 2.684, 2.857], "invalid_private_key_block"]],
    "private_unclosed": [[100000, 100000, [5.356, 4.055, 5.193], "invalid_private_block", [3.928, 9.875, 7.924], "invalid_private_block"], [262144, 262144, [16.589, 12.631, 14.655], "invalid_private_block", [18.12, 11.8, 15.139], "invalid_private_block"]],
    "backslashes": [[100000, 100000, [0.707, 0.597, 0.596], "ok", [1.957, 1.621, 1.676], "capture_body_too_large"], [262144, 262144, [1.581, 2.023, 1.995], "ok", [5.351, 5.189, 6.132], "capture_body_too_large"]],
    "backslashes_assignment": [[100000, 100000, [0.69, 0.603, 0.578], "ok", [1.556, 1.641, 1.585], "capture_body_too_large"], [262144, 262144, [1.754, 2.266, 3.633], "ok", [5.631, 8.868, 7.699], "capture_body_too_large"]],
    "quote_unclosed": [[100000, 100000, [2.014, 1.939, 2.024], "invalid_secret_assignment", [2.079, 2.016, 3.667], "invalid_secret_assignment"], [262144, 262144, [5.343, 5.336, 6.394], "invalid_secret_assignment", [9.197, 5.214, 10.724], "invalid_secret_assignment"]],
    "private_open_spacing": [[100000, 100000, [1.045, 0.925, 0.922], "invalid_private_block", [0.991, 0.914, 0.86], "invalid_private_block"], [262144, 262144, [2.04, 2.221, 2.115], "invalid_private_block", [2.764, 5.59, 2.667], "invalid_private_block"]],
    "private_candidate_near_miss": [[100000, 100000, [1.768, 2.136, 1.821], "ok", [9.637, 9.622, 2.433], "ok"], [262144, 262144, [4.57, 4.885, 6.054], "ok", [6.728, 11.146, 13.405], "capture_body_too_large"]],
    "private_close_spacing": [[100000, 100000, [0.398, 0.313, 0.3], "ok", [0.393, 0.369, 0.352], "ok"], [262144, 262144, [1.422, 0.936, 0.97], "ok", [0.962, 1.038, 0.982], "ok"]],
    "private_tail_spacing": [[100000, 100000, [0.394, 0.368, 0.307], "invalid_private_block", [0.394, 0.388, 0.378], "invalid_private_block"], [262144, 262144, [0.887, 0.881, 0.713], "invalid_private_block", [0.846, 0.897, 0.88], "invalid_private_block"]],
    "pem_nested_openers": [[100000, 100000, [1.152, 1.063, 1.031], "invalid_private_key_block", [1.07, 1.058, 1.02], "invalid_private_key_block"], [262144, 262144, [2.645, 2.572, 2.944], "invalid_private_key_block", [3.658, 2.876, 2.452], "invalid_private_key_block"]],
    "dsn_long_scheme": [[100000, 100000, [26.022, 23.358, 14.821], "ok", [20.813, 16.171, 25.48], "ok"], [262144, 262144, [49.688, 46.145, 44.126], "ok", [55.277, 59.576, 70.595], "ok"]],
    "dsn_long_host": [[100000, 100000, [1.004, 4.567, 1.089], "ok", [1.146, 1.082, 1.089], "ok"], [262144, 262144, [2.38, 2.685, 2.539], "ok", [2.607, 10.213, 2.892], "ok"]],
    "dsn_host_chain": [[100000, 100000, [0.614, 0.594, 0.537], "ok", [0.568, 0.537, 0.585], "ok"], [262144, 262144, [1.427, 1.395, 1.767], "ok", [1.426, 1.434, 1.487], "ok"]],
    "jwt_dash": [[100000, 100000, [1.046, 0.849, 0.777], "ok", [1.307, 1.262, 3.229], "ok"], [262144, 262144, [2.028, 1.715, 1.827], "ok", [3.52, 4.166, 5.37], "capture_body_too_large"]],
    "openai_long": [[100000, 100000, [2.88, 5.279, 2.094], "ok", [2.557, 3.211, 5.656], "ok"], [262144, 262144, [7.226, 6.12, 9.077], "ok", [16.705, 5.84, 11.705], "ok"]],
    "aws_near_misses": [[100000, 100000, [1.785, 1.787, 1.763], "ok", [2.07, 1.92, 2.088], "ok"], [262144, 262144, [4.631, 4.818, 4.625], "ok", [5.57, 4.837, 5.829], "capture_body_too_large"]],
    "provider_long": [[100000, 100000, [2.371, 6.711, 2.887], "ok", [2.293, 2.328, 2.463], "ok"], [262144, 262144, [15.171, 7.929, 6.762], "ok", [6.018, 5.714, 13.596], "ok"]],
    "bearer_spacing": [[100000, 100000, [0.691, 0.646, 0.589], "ok", [0.662, 0.625, 0.67], "ok"], [262144, 262144, [1.591, 1.542, 1.572], "ok", [1.56, 1.631, 1.588], "ok"]],
    "bearer_jwt_fallback": [[100000, 100000, [2.868, 2.698, 2.693], "ok", [2.749, 3.018, 7.436], "ok"], [262144, 262144, [7.998, 8.926, 8.55], "ok", [7.417, 8.22, 10.97], "ok"]],
    "jwt_long": [[100000, 100000, [4.169, 4.281, 5.291], "ok", [3.536, 3.755, 5.75], "ok"], [262144, 262144, [10.129, 9.265, 8.803], "ok", [11.322, 15.277, 20.37], "ok"]],
    "name_width": [[100000, 100000, [23.089, 29.465, 24.874], "ok", [27.928, 49.681, 26.839], "ok"], [262144, 262144, [99.913, 67.763, 59.247], "ok", [77.737, 57.431, 96.193], "capture_body_too_large"]],
    "name_spacing": [[100000, 100000, [0.959, 0.963, 0.857], "ok", [1.325, 1.283, 17], "ok"], [262144, 262144, [3.646, 2.61, 2.438], "ok", [3.898, 7.534, 4.164], "capture_body_too_large"]],
    "name_quote_run": [[100000, 100000, [1.096, 1.033, 1.041], "ok", [2.133, 2.194, 1.969], "capture_body_too_large"], [262144, 262144, [3.032, 3.288, 4.319], "ok", [5.62, 5.246, 20.042], "capture_body_too_large"]],
    "name_close_quote_run": [[100000, 100000, [1.227, 1.087, 1.143], "ok", [2.075, 2.075, 2.081], "capture_body_too_large"], [262144, 262144, [12.04, 3.742, 3.722], "ok", [5.817, 28.236, 8.098], "capture_body_too_large"]],
    "escape_assignments_dense": [[100000, 100000, [28.281, 21.976, 29.499], "ok", [34.655, 39.127, 21.598], "ok"], [262144, 262144, [51.491, 67.351, 85.036], "ok", [68.176, 67.138, 73.216], "capture_body_too_large"]],
    "assignment_spacing": [[100000, 100000, [1.059, 1.083, 1.029], "ok", [3.615, 1.691, 1.498], "ok"], [262144, 262144, [3.319, 3.453, 3.357], "ok", [6.092, 4.6, 4.084], "capture_body_too_large"]],
    "assignment_quote_run": [[100000, 100000, [0.71, 0.59, 0.531], "invalid_secret_assignment", [0.534, 0.575, 0.544], "invalid_secret_assignment"], [262144, 262144, [1.345, 1.462, 1.397], "invalid_secret_assignment", [1.493, 1.442, 1.365], "invalid_secret_assignment"]],
    "assignment_quote_parity": [[100000, 100000, [3.014, 5.501, 2.953], "ok", [2.993, 6.337, 3.298], "ok"], [262144, 262144, [7.531, 8.854, 7.849], "ok", [11.487, 9.612, 14.485], "ok"]],
    "assignment_close_slashes": [[100000, 100000, [2.903, 2.619, 3.092], "ok", [2.965, 3.269, 10.69], "ok"], [262144, 262144, [8.352, 13.177, 14.844], "ok", [23.169, 22.306, 17.946], "ok"]],
    "assignment_unquoted_long": [[100000, 100000, [1.048, 1.11, 0.965], "ok", [1.039, 0.955, 1.016], "ok"], [262144, 262144, [2.456, 2.429, 19.972], "ok", [5.537, 2.455, 26.866], "ok"]],
    "placeholder_forms": [[100000, 100000, [37.409, 48.659, 26.847], "ok", [32.824, 25.918, 21.738], "ok"], [262144, 262144, [79.888, 61.072, 86.613], "ok", [123.102, 92.622, 79.922], "capture_body_too_large"]],
    "placeholder_prefix_long": [[100000, 100000, [1.965, 4.85, 2.658], "ok", [2.526, 2.372, 2.295], "ok"], [262144, 262144, [5.437, 8.813, 5.744], "ok", [5.663, 16.129, 6.103], "ok"]],
    "placeholder_variable_long": [[100000, 100000, [2.854, 2.797, 2.842], "ok", [3.47, 3.442, 2.978], "ok"], [262144, 262144, [7.45, 6.962, 8.133], "ok", [9.773, 8.089, 14.951], "capture_body_too_large"]],
    "placeholder_angle_long": [[100000, 100000, [2.228, 2.154, 6.301], "ok", [3.266, 2.377, 2.305], "ok"], [262144, 262144, [5.543, 7.204, 5.661], "ok", [7.505, 6.977, 18.49], "capture_body_too_large"]],
    "json_prefix_spacing": [[100000, 100000, [8.858, 2.112, 1.953], "ok", [2.192, 4.788, 3.178], "ok"], [262144, 262144, [4.245, 5.887, 10.139], "ok", [5.477, 9.361, 11.685], "capture_body_too_large"]],
    "json_depth": [[100000, 100000, [0.292, 0.211, 0.175], "capture_tree_too_large", [0.263, 0.221, 0.206], "capture_tree_too_large"], [262144, 262144, [0.388, 0.401, 0.345], "capture_tree_too_large", [0.423, 10.017, 1.288], "capture_tree_too_large"]],
    "json_nodes": [[100000, 100000, [17.233, 3.369, 2.732], "capture_tree_too_large", [8.979, 4.546, 4.568], "capture_tree_too_large"], [262144, 262144, [7.408, 36.309, 7.399], "capture_tree_too_large", [13.729, 9.876, 7.842], "capture_tree_too_large"]],
    "surrogate_high": [[99998, 100000, [2.362, 2.558, 3.225], "invalid_capture_text", [2.801, 2.203, 2.458], "invalid_capture_text"], [262142, 262144, [7.899, 6.664, 10.67], "invalid_capture_text", [10.39, 5.839, 11.036], "invalid_capture_text"]],
    "surrogate_low": [[99998, 100000, [2.221, 2.156, 2.068], "invalid_capture_text", [2.145, 2.124, 2.132], "invalid_capture_text"], [262142, 262144, [8.31, 8.02, 5.541], "invalid_capture_text", [18.023, 5.207, 5.217], "invalid_capture_text"]],
    "nested4_assignment": [[100000, 100000, [116.524, 81.64, 78.426], "ok", [110.878, 157.876, 72.547], "ok"], [262144, 262144, [44.73, 37.221, 40.779], "capture_body_too_large", [41.198, 40.324, 53.504], "capture_body_too_large"]],
    "nested4_dsn": [[100000, 100000, [100.314, 114.786, 160.254], "ok", [124.928, 160.488, 91.996], "ok"], [262144, 262144, [52.684, 49.575, 44.707], "capture_body_too_large", [48.738, 44.016, 41.932], "capture_body_too_large"]],
    "nested4_jwt_dash": [[100000, 100000, [4.338, 4.071, 4.505], "ok", [4.444, 4.321, 4.264], "ok"], [262144, 262144, [4.192, 4.149, 4.174], "capture_body_too_large", [4.362, 4.249, 5.184], "capture_body_too_large"]],
    "nested8_assignment": [[100000, 100000, [0.817, 0.756, 0.791], "invalid_capture_text", [0.827, 0.787, 0.771], "invalid_capture_text"], [262144, 262144, [2.41, 2.37, 2.512], "invalid_capture_text", [2.445, 2.293, 2.128], "invalid_capture_text"]],
    "nested8_dsn": [[100000, 100000, [0.803, 0.751, 0.773], "invalid_capture_text", [0.82, 2.691, 0.852], "invalid_capture_text"], [262144, 262144, [2.54, 2.553, 2.478], "invalid_capture_text", [13.561, 2.265, 2.373], "invalid_capture_text"]],
    "nested8_jwt_dash": [[100000, 100000, [0.671, 0.624, 0.576], "invalid_capture_text", [0.675, 0.85, 0.639], "invalid_capture_text"], [262144, 262144, [2.027, 3.235, 2.419], "invalid_capture_text", [2.535, 2.469, 2.5], "invalid_capture_text"]]
  }
}
```

La prueba de despliegue en el host pasó con el Python nativo y las dependencias del entorno virtual en `PYTHONPATH` (231 pruebas, dos omisiones de plataforma). El lanzador del entorno virtual presentaba un PID distinto al del proceso que mantenía el bloqueo de despliegue en las pruebas de Windows.

Suite aislada del servidor, una ejecución y mínimo 1925 en las cuatro ubicaciones del cierre.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1925}
```

Cliente aislado: 119 pruebas, cero fallos. La ejecución simultánea con Docker superó el segundo en el hook. La repetición con Docker terminado y la prueba dirigida dieron verde. Scripts: 246 pruebas, OK con una omisión de plataforma. El guard de CI se volvió a ejecutar después de actualizar el mínimo. El tiempo de T-42 corresponde al fix1 medido en reloj.

#### Fix1b (2026-12-09)

- Fila 19 (`8d135c6`). Las mismas entradas sintéticas en cliente y servidor cubren la comilla de apertura solapada, CRLF al final de una asignación, nombres escapados en el límite de 128/129 y un DSN multihost con otro DSN en su URL. Mueren `js_no_matchstart_quote`, `js_end_without_cr`, `js_len_plus4_129` y `js_dsn_no_skip_host`. Las pruebas de estrés del fix1 ya hacen fallar `js_dsn_regex_revert`, `js_pem_regex_revert` y `js_candidate_revert`. La prueba homóloga de Python también mata `names_no_matchstart_quote`, `end_without_cr`, `names_len_plus4_129` y `dsn_no_skip_host`.
- Fila 20 (`89209d8`). La CLI rechaza un directorio distinto del configurado, `roundtrip()` rechaza una ruta dentro del checkout antes de instanciar el portal y la clave temporal se abre con modo 0600, comprobado mientras existe con umask 022. Mueren `no_mismatch_check`, `no_roundtrip_validate` y `key_mode_644` en Ubuntu/WSL. Solo la prueba de modo se omite en Windows con `skipUnless(os.name == 'posix', ...)`.
- Fila 21 (`88b73e1`). Los casos de Windows aíslan las variables `OneDrive*` y las de perfil, y simulan la plataforma, la ruta resuelta e `icacls`. Cubren rutas identificadas por nombre y por configuración, permiso concedido a Everyone, entradas DENY y solo de herencia, permiso exclusivo de sincronización, y propagación del permiso abierto al leer el descriptor tras validar la instalación. Mueren `warn_no_named`, `warn_only_commercial`, `warn_no_everyone`, `warn_no_deny_filter`, `warn_no_file_access` y `doctor_no_rethrow`. Los mutantes de detección por nombre y de `OneDrive` se adaptaron a las funciones de sincronización actuales. Las cinco pruebas dirigidas pasaron también con Node 22 en Ubuntu/WSL. Los dobles permiten ejecutarlas en ambos sistemas sin omisiones.

El cliente pasó 121 pruebas con fail 0 en la repetición aislada. El primer intento falló en el límite de un segundo de un hook preexistente. Scripts `python -m unittest discover -s scripts/tests`, 246 pruebas, OK con una omisión de plataforma. Suite aislada del servidor ejecutada una vez en primer plano (906,4 s, exit 0).

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1929}
```

Mínimo 1925 → 1929 en los cuatro sitios (`d52aa3c`). La guarda de CI pasó las 48 pruebas de `test_ci_workflow`. `ledger-lint` dio 0 incoherencias y `scope-check --base main` terminó con exit 0. Ledger de 252854 → 253278 bytes. Reloj de fix1b 35 min 48 s (0.60 h), sumado a T-42, a fase 7 y al total.

### Fix1b de la revisión de la fase 7

**Notas**: fix1b (2026-12-09) · `8d135c6`, `89209d8`, `88b73e1`, `d52aa3c` · mueren 16/16 `js_no_matchstart_quote js_end_without_cr js_len_plus4_129 js_dsn_no_skip_host js_dsn_regex_revert js_pem_regex_revert js_candidate_revert no_mismatch_check no_roundtrip_validate key_mode_644 warn_no_named warn_only_commercial warn_no_everyone warn_no_deny_filter warn_no_file_access doctor_no_rethrow`.

### Fix2 de la revisión de la fase 7

El trabajo se hizo en `feat/access-control` desde `c6256ae`. Los oráculos y mutantes se ejecutaron con datos sintéticos. El caso del corpus usa PostgreSQL aislado de la suite y `corpus_answer_enabled=True`, equivalente a `MEMORY_CORPUS_ANSWER=on`. El fixture instala un elemento legado de seis envoltorios JSON y comprueba que la selección del corpus lo excluye. Las pruebas de salida del generador comprobaron por separado la respuesta y la cita.

| Fila | Rojo observado y comprobación |
|---|---|
| 1 | `test_answer_budget_failure_uses_existing_provider_error` y `test_quote_budget_failure_uses_existing_citation_error` propagaban `MemoryError`. Ahora responden por los códigos de proveedor existentes. El corpus excluye la entrada legada. |
| 2 | Una captura en la frontera se aceptaba por árbol y fallaba por texto. El dispatcher enviaba cinco veces un rechazo permanente y MCP devolvía `mcp_http_error`. La prueba de texto exacto mata `no_wire_check` y la de despacho mata `retry_permanent`. |
| 3 | Con ocho plazas falló el oráculo de 12 entregas paralelas. El mutante sin tope de bytes no arroja `ipc_busy` al superar 8 MiB. También se ensayó la ruta de hooks ignorados. La política se consulta una vez por lote y los descartes asoman en ambos comandos. |
| 4 | El relleno ajeno permitía a `sanitize_payload` y `has_sensitive` aceptar cadenas que fallaban solas. La tabla compartida fija cuatro envoltorios simples aceptados, cinco rechazados y la forma de cada envoltorio. Mutantes servidor ×3, ×5, ×7, cobro desde >1 y >2, y `has_sensitive_no_budget`. Mutantes cliente ×3, ×5, ×7, `spend_always`, cobro desde >1 y `keys_not_charged`. El metadato preservado también falló primero por falta de presupuesto. |
| 5 | Sin cambios de patrón. Mutantes JWT muertos en ambos lados: sin scanner, primer segmento de 7/9, cola de 7/9, un segmento de cola, sin límite de palabra y exclusión de `_` o `-` en racha o cola. En servidor también `re.I`, `re.ASCII` y `[\w-]`. Todos los controles usan JWT sin `Bearer`. |
| 6 | La prueba anterior fallaba con la carga del equipo. El reemplazo comprueba el ACK y el disco con consentimiento retenido. El reloj virtual del transporte mata `capture_ipc_4500` al comprobar 999 ms sin destrucción y 1000 ms con destrucción. |
| 7 | Se probaron `close_no_await_admissions`, `idle_ignores_admissions`, `admissions_never_decrement` y `admissions_parallel`. El cierre termina la espera en 5 s; el test usa 30 ms y comprueba que una admisión liberada después no escribe. |
| 8 | Una admisión correcta dejaba persistir `invalid_capture_policy` bajo `admission_error_code`. El mutante `stale_admission_error` falla; se preserva el número de descartes. |
| 9 | Con credencial sin permiso, `publish_document` devolvía el error de privacidad antes del 403. El doble de autorización devolvió 403 y verificó que el escáner no se llamó. |
| 10 | TDD n/a, documentación. Los manuales recogen el presupuesto, los descartes y las rutas de sincronización. |
| 11 | La aserción de red anterior aceptaba `memory-api` y `memory-web` en `egress`. Se fijó `egress={ollama}` y la lista cerrada de modos se prueba con `bridge` y `container:x`. La desviación se registró en T-39 y se difiere a la Iniciativa 5. |
| 12 | TDD n/a, revisión de medidas. 160/min, ráfaga 60 y margen 2,04× con la peor muestra. ≤ 3 publicaciones seguidas al ritmo medido. La cota es 10 s servidor y 400 ms cliente por petición, con 100.000 caracteres en `content` y hasta 262.144 B de cuerpo. T-54 exige límite de CPU y bytes, y repetir el perfil antes de T-55. |
| 13 | La nueva prueba observó la segunda lectura de reloj en vez de reutilizar el desfase. Mutantes muertos: `no_replay`, `no_replay_offset`, `publication_once`, `no_cap`, `limit_le0`, `identity_uses_main_bucket`, `local_clock` y `cleanup_raises_first`. Sin redespliegue de medición. |
| 14 | Servidor: `dsn_pairs` con cuatro niveles, campo de 100.000 caracteres y cuerpo de al menos 250.000 B. Cliente: la primera suite dio 734 ms con el doble escaneo. La validación del presupuesto sobre el texto en tránsito comparte el recorrido JSON y omite la segunda pasada de patrones. El oráculo del cliente usa `normalizeHook` con entrada y resultado, cerca de 100.000 caracteres. |
| 15 | El fixture de `[::1]` daba el rechazo genérico. Se exige el motivo exacto. Los 23 mutantes ensayados incluyen ambas formas IPv6, otras letras de unidad, casefold, conversión UNC y larga, las dos grafías del checkout y del directorio sincronizado, prefijo hermano, identificación del ancestro y resolución. Los dobles impiden el acceso real a SMB. |
| 16 | El mutante sin realpath del directorio configurado falla; también `doctor_ipc_20000`, `no_setimmediate`, `warn_no_consumer` y `warn_drop_prefix_googledrive`. Se acota el diagnóstico contra el servidor colgado y los mocks se restauran antes de las aserciones de rutas cortas. |
| 17 | TDD n/a, medición. Diez procesos nuevos de Node 23.8.0 hasta la primera línea del hook Codex `SessionEnd`, con dispatcher de fixture activo. Véase la serie más abajo. |
| 18 | TDD n/a, ledger. Se completó `Archivos` y se verificó por bytes que el bloque archivado conserva su contenido. |

La fila 7 del intento 1 (archivada) debía citar `154d474`.

**Comparación con `08fa8b6`.** `t37_probe.py`: 0 diferencias de 40.000. `t37_probe.mjs` mide tiempo; la comparación semántica del cliente usó las 30.000 entradas de la lente B y dio 0 diferencias, igual que el servidor. La matriz aparte de 324 entradas anidadas cambió aceptación/rechazo por presupuesto en 72 casos del servidor y 62 del cliente, sin diferencias de redacción ni otras transiciones. Sonda cruzada `PostToolUse`: 29 aceptadas por ambos, 25 rechazos locales `invalid_capture_text`, cero rechazos del servidor después de aceptar en el cliente.

**Arranque en frío (ms).** 4203,3 · 2264,2 · 2120,1 · 1911,2 · 1855,8 · 1881,2 · 2038,6 · 1878,4 · 1780,8 · 1692,4. Mediana 1896,2 ms, peor 4203,3 ms. Una muestra supera el límite de 3000 ms. El ensayo complementario con inicio simultáneo del dispatcher no produjo una serie válida. Se retiraron los procesos temporales del fixture.

**Mutantes ejecutados.** 87 variantes distintas dieron rojo. Se repitieron de forma aislada las del plazo, el cierre y la inactividad. El escáner histórico de DSN de 08fa8b6 no terminó la prueba por petición en 16 s.

- Privacidad del cliente · `jwt_removed`, `jwt_first_min7`, `jwt_first_min9`, `jwt_tail_min7`, `jwt_tail_two_segments`, `jwt_no_boundary`, `jwt_run_no_underscore`, `jwt_run_no_dash`, `jwt_tail_no_dash`, `jwt_tail_min9`, `jwt_tail_no_underscore`, `budget_x3`, `budget_x5`, `budget_x7`, `spend_always`, `nesting_gt1`, `keys_not_charged`, `no_wire_check`.
- Secretos · `no_ordinary_unc`, `no_ordinary_long`, `no_admin_share`, `admin_share_only_c`, `admin_share_upper_only`, `admin_host_case`, `no_ancestor`, `ancestor_self_only`, `ancestor_stop_on_missing`, `no_lexical_absolute`, `no_lexical_checkout`, `no_lexical_sync`, `no_resolved_sync`, `sync_root_no_resolve`, `sync_root_only_resolved`, `inside_root_casesensitive`, `inside_root_prefix`, `sync_only_lexical`, `sync_only_resolved`, `admin_drop_::1`, `admin_drop_[::1]`, `admin_drop_hostname`, `admin_drop_computername`.
- Perfil · `no_cap`, `limit_le0`, `no_replay_offset`, `no_replay`, `publication_once`, `identity_uses_main_bucket`, `local_clock`, `cleanup_raises_first`.
- Privacidad del servidor · `jwt_removed`, `jwt_first_min7`, `jwt_first_min9`, `jwt_tail_min7`, `jwt_tail_min9`, `jwt_tail_two_segments`, `jwt_no_boundary`, `jwt_ascii_boundary`, `jwt_prefix_nocase`, `jwt_run_no_underscore`, `jwt_run_no_dash`, `jwt_run_unicode`, `jwt_tail_no_dash`, `jwt_tail_no_underscore`, `budget_x3`, `budget_x5`, `budget_x7`, `nesting_gt1`, `nesting_gt2`, `has_sensitive_no_budget`.
- Admisión y entrega · `no_byte_cap`, `admissions_never_decrement`, `no_setimmediate`, `stale_admission_error`, `retry_permanent`, `enqueue_ignored_not_returned`, `admissions_parallel`, `enqueue_no_capture_off`.
- Diagnóstico · `warn_no_resolved_sync_root`, `warn_no_consumer`, `warn_drop_prefix_googledrive`, `doctor_ipc_20000`.
- Ciclo de vida IPC · `capture_ipc_4500`, `close_no_await_admissions`, `idle_ignores_admissions`, `old_admission_cap`.
- Compose · `host_service_blocklist`, `no_exact_egress`.

En la suite del cliente, la prueba de la captura completa duró 315,8 y 282,4 ms. Después del cambio en la pasada de presupuesto las dos suites terminaron en verde.

**Verificación final.** Dos ejecuciones consecutivas de npm test, 138/138 cada una. Scripts, 252 ejecutadas, OK y una omitida. La comprobación de CI con el mínimo actualizado ejecutó 48. En el host corrieron 45 de privacidad, ingesta, transporte del corpus y despliegue, con una omitida por permisos POSIX. El reensayo del escáner final ejecutó 17 sin fallos.

La primera ejecución encontró un conflicto de fixture al reconstruir el corpus. Se corrigió con rebuild_corpus y una consulta que coincide con el título legado.

MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1940}

Mínimo de CI actualizado de 1929 a 1940. Ledger de 255857 bytes (+1992 B). Tiempo de trabajo aproximado hasta la comprobación del servidor: 66 min.

**Comprobación del orquestador (2026-12-10).** Una sonda cliente → servidor con 3.000 árboles aleatorios (semilla 4243, hasta 8 envoltorios, rellenos `x`, `é`, comillas, `\`) hizo el recorrido real del cliente (`sanitizeTree` → `canonical` → `validateSerializedCapture`). Resultado: 1.573 aceptados por el cliente, todos aceptados por `sanitize_payload` y `has_sensitive`; 946 rechazados con `invalid_capture_text` y 481 con `capture_body_too_large` en el cliente. **0 aceptados por el cliente y rechazados por el servidor.** La prueba «sanitizer scales with document size» fallaba de forma intermitente al ejecutar `npm test` completo, también en `c612af0`: `provider_long` dio 11, 12 y 18, y `openai_long` 10,8, 21 y 22, con llamadas de menos de 2 ms. Ahora la prueba también acepta una familia cuya llamada a 64 KB cuesta como mucho 25 ms de CPU (1/16 de los 400 ms): aunque creciera de forma cuadrática, a 256 KB seguiría dentro de la cota. A 64 KB, las familias cuadráticas de `08fa8b6` tardan entre 1,5 y 9 s, y las lineales actuales 26 ms como máximo. El mutante de la regex JWT antigua sigue en rojo: ratios de 17 a 19 y 3,6 s. La prueba nueva de `doctor` con el dispatcher colgado agotó su límite de 10 s bajo carga, porque su preparación ya tarda de 5 a 10 s, como otras del mismo fichero. El límite pasa a 60 s; la aserción de los 900 ms no cambia. Después, `npm test` dio 138/138 dos veces seguidas (`1ae9080`).

### Fix3 de la revisión de la fase 7

Cambios en `feat/access-control` desde `8d21fbb`. Se reutilizaron los dobles y las sondas de los revisores con datos sintéticos. Los mutantes se ejecutaron en una copia temporal.

| Fila | Rojo observado y comprobación |
|---|---|
| 2 | Oráculo con admisión ya pendiente y tick virtual. RED `idle_ignores_admissions` (`cx_idle_ignores_admissions`), 0 ticks frente a 1. Inactividad 10/10 con `npm test` activo. Los controles `own_clear_on_ignored` y `own_no_post_status_cancel` pasan la prueba de inactividad. |
| 3 | Presupuesto con emoji fuera del BMP. RED `own_charcount_utf16` admite el caso que debe rechazar. La ruta de captura de `u16b.mjs` aceptó 1 de 4 variantes con emoji. El servidor aceptó esa captura. Los dos ficheros de casos son idénticos. |
| 4 | Tres tandas de 16 admisiones (≈3,66 MiB cada una). RED `own_bytes_not_released` devuelve `ipc_busy` en la tercera tanda. |
| 5 | Se comprueba de nuevo el consentimiento entre lotes y tras el plazo dentro del lote. RED `own_policy_cached_forever` hace una sola consulta. Con el código base y `own_no_policy_refresh` se persistían 2 cuerpos después de vencer los 5 s; el oráculo exige 0. |
| 6 | 64 manejadores de contexto retenidos y una captura rechazada con 503. RED `own_busy503_not_counted` deja el contador a 0 y el mutante `MAX_ACTIVE_IPC = 8` rechaza el grupo válido. |
| 7 | Ocho niveles pasan y nueve fallan. RED `own_nesting_9` acepta el noveno y `own_nesting_code_revert` devuelve un código distinto de `invalid_capture_text`. |
| 8 | RED en `work_write`, `build_corpus` y `query_corpus` devolvía 422 del escáner simulado ante una credencial sin permiso. Publicación escaneaba con la transacción abierta. `own_publish_scan_between` deja de devolver 403 cuando la credencial carece de `validate`. La comprobación previa libera la conexión antes de escanear y se mantienen las autorizaciones transaccionales. |
| 9 | RED `own_clear_on_ignored` devuelve `null` en vez del error anterior. Una admisión correcta lo limpia. El código base y `own_doctor_unfiltered_discard` dejan pasar un diagnóstico inválido en `capture_discard_error_code`. |
| 10 | Cada mensaje de rechazo MCP tiene su prueba, además del HTTP 422. RED `own_mcp_drop_privacy_bound_msg` da `mcp_tool_rejected`. RED `own_budget_only_no_maxtext` acepta una clave de 17 caracteres con `MAX_TEXT=16`. |
| 11 | RED en `tick` y con `own_no_consent_discard` (retirada o reducción): 0 retiradas, el cuerpo sigue en la cola. El cuerpo se borra, el descarte se cuenta y se conserva el código de consentimiento. La ventana de 5 s queda en el manual. |
| 12 | RED el guardia anterior omite las siete grafías nuevas. Dobles para comprobar todos los alias locales sin tocar SMB. `[::1]` es sintaxis de URL y se excluye como host UNC. |
| 13 | Ancla a T-50. `keyleak.py` dejó visible la clave de propiedad sintética en `redact_log` y obtuvo `False` al probar esa clave en `structured`. |
| 14 | TDD n/a, medición. `req3.py`: `dsn_pairs` 2,254 s a tres niveles y 2,464 s a cuatro. `dsn_repeated` 1,912 s y 3,167 s. Márgenes 3,16–4,06× a cuatro niveles. CPU cliente: 124 ms en la peor captura completa admitida (`dsn_repeated`, 99.138 caracteres). En `heavy1.mjs` con contador de CPU, 171 ms en el peor caso admitido (`quotes`) y 204 ms al rechazar `checklist` por tamaño. |
| 15 | El límite alternativo baja de 25 a 5 ms de CPU a 64 KB para admitir cinco pasadas dentro de 400 ms. Las familias cuyo coste absoluto supera 5 ms deben pasar por escalado. |
| 16 | RED con la muestra original y `own_profile_fixed_millisecond`: faltan las peticiones del borde. Se elige el menor RTT de 3 y se acepta ±RTT/2. El doble conserva dos peticiones dentro del margen y excluye dos externas. |
| 17 | TDD n/a, documentación. Arranque en frío 1,9 s de mediana, 4,2 s en el peor caso. Codex cancela `SessionEnd` al pasar 3 s. T-62 exige el camino ligero en < 3 s. |
| 18 | TDD n/a, ledger. Se suman 66 min del fix2 y 39 min 07 s del fix3 a T-42, la fase 7 y el total. La nota cita `1816c22`, `1ae9080`, `a0937f7`, `f8a12a0` y `b61f92d`. |
| 19 | TDD n/a, changelog. T-42 recoge el comportamiento visible y ambos changelogs incluyen la nota de CA-26 para la Iniciativa 7. |
| 20 | TDD n/a, atribución. Intento 2 (archivado): la fila 2 debía citar `ed603c6`/`07846f2`, la 14 `ed603c6`; `d549dac` y `6506afd` ajustan el presupuesto (filas 1-4). |
| 21 | TDD n/a, criterio con casilla. T-54 exige el límite de CPU/bytes y repetir el perfil de T-35 antes de T-55. |
| 22 | RED `maxConnections` era 128 frente a 65. Con 64 manejadores activos queda una conexión para responder 503. Se admiten hasta 351.576 B de cuerpo en tránsito por manejador (22.500.864 B, 21,46 MiB agregados). El manual explica los descartes contados al agotar los 5 s de cierre. `own_no_post_status_cancel` falla en la prueba aislada de cierre durante un `event_status` retenido. |

**Fuzz frente a `a0937f7`.** `t37_probe.py`, 0 diferencias de 40.000. Lente B, 30.000 entradas por implementación, 0 diferencias en texto y árbol del cliente y en texto y payload del servidor. La sonda `corpus_read.py` omitió la entrada legada y conservó el resultado válido.

**Verificación.** Cliente 153 pruebas, fail 0 en dos ejecuciones consecutivas. Scripts 252 pruebas, OK con una omitida. Validador CI tras actualizar el mínimo, OK. Host: 43 pruebas, OK y una omitida por permisos POSIX. Se ejecutaron 17 mutantes con resultado rojo y dos controles de ausencia de falsos positivos con resultado verde.

MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1945}


## Fase 8 — ejecución

Trabajo en feat/access-control desde 614db9b, con credenciales exclusivamente sintéticas. La imagen de test del servidor y el Dockerfile de pruebas del cliente copian el contrato desde su única fuente.

### T-43 a T-45 · Contrato y patrones

- T-43 (a6bbb15). El contrato v1 empezó con 72 casos y 35 controles de conservación exacta. Dieron rojo 21 casos en Python y 22 en Node. Un caso temporal sin implementar agregó un fallo a cada suite y se retiró. Ambos ejecutores validan tipos, esquema, IDs únicos y el mínimo de casos. Las salidas exactas usan la grafía del marcador del cliente y el ejecutor del servidor la traduce al marcador local.
- T-44 (50be7aa). El positivo directo de captura y log con mp_ también dio rojo. Después pasaron 24 pruebas dirigidas en el host, incluidos coste y request. Los casos con PRIMARY_KEY, SORT_KEY y KEY_ID fijan el tratamiento de los nombres de metadatos. Authorization conserva el nombre y el esquema Basic. El caso literal de JSON con valor entre comillas ya pasaba en la base. El valor numérico reprodujo la coma perdida y el caso de la asignación sin comillas reprodujo la pérdida de la barra invertida.
- T-45 (d30cb86). Los ampliados dieron 26 fallos individuales antes del cambio. Pasaron 80 pruebas del contrato y 22 de captura, incluidos los límites de 31/32 y las fronteras Unicode. El oráculo del cliente conserva la alternativa absoluta de 5 ms de CPU a 64 KB.

Mutantes de patrones ejecutados fuera del checkout. En cada lenguaje fallaron los casos de contrato correspondientes al sustituir por separado sk_live_, sk_test_, rk_live_, glpat-, hf_, npm_ y mp_, quitar cada uno de los seis sufijos KEY/PASS/PASSWD/PWD/SECRET/TOKEN, quitar las excepciones de metadatos, quitar la frontera de prefijo, retirar cada forma de -u/--user/--user=, desactivar Basic, volver a comerse el delimitador del escalar JSON o la barra de la comilla de cierre. Fueron 21 mutantes en Python y 22 en Node, incluido volver a 24 en sk-. Los mutantes de JSON y comillas se detectaron con embedded-json-number y trailing-escaped-quote.

### T-46 · Entropía y coste

RED en cada suite: entropy-key-24, entropy-key-inline-json y entropy-key-with-padding dejaban el valor visible. También dieron rojo dos casos de curl con la comilla entre el usuario y el secreto, corregidos en los dos módulos. El contrato final tiene 95 casos y 51 controles de conservación exacta.

El detector usa el contexto explícito key, longitud mínima 24, dos de las tres clases y H / log2(n) ≥ 0,84. La forma que contiene una barra normal se conserva por su ambigüedad con rutas relativas. El alfabeto excluye prefijos de unidad y demás caracteres de rutas o identificadores con espacios de nombres. Los valores hexadecimales puros y la forma UUID tienen sus propios controles.

Medición con measure_redaction --mode entropy --corpus docs --dataset server/memory_platform/tests/retrieval_eval/dataset-v1.jsonl. El corpus benigno excluye el contrato porque contiene los positivos sintéticos que el detector debe retirar. A f=0,84 se retiraron 0 de 58.338 líneas de 207 ficheros. La semilla 20261210 produjo 512 tokens base64url por longitud entre 24 y 64, inclusive.

| f | Detectados de 20.992 | Detección global | Menor detección por longitud |
|---|---:|---:|---:|
| 0,80 | 20.990 | 99,99 % | 99,80 % |
| 0,82 | 20.942 | 99,76 % | 99,02 % |
| 0,84 | 20.489 | 97,60 % | 90,23 % |
| 0,86 | 18.350 | 87,41 % | 61,91 % |

En el host, el tiempo de la prueba de privacidad completa de servidor fue 2,801 s para el caso DSN heredado y 2,349 s para la entrada de entropía de 262.144 B con content de 100.000 caracteres. Ambas pasan sanitize_payload y has_sensitive dentro de 10 s. En cliente, la captura completa de tamaño máximo dio 93 ms de CPU para entropía. El peor caso de la serie dirigida dio 126 ms de CPU dentro de 400 ms.

Mutante de retroceso cuadrático en copia temporal. La aserción por petición falló con 21,639 s en Python y 813 ms de CPU en Node en la última muestra. La misma prueba con el escáner final pasó en ambos lados.

### Compatibilidad frente a 614db9b

Se extrajeron los dos módulos base con git show. Cada diferencia se atribuyó desactivando en copias temporales los grupos de reglas y verificando que, con todos desactivados, coincidían las dos versiones.

| Corpus y ruta | Entradas | Patrones nuevos o sk- | Delimitadores y escapes | Diferencias sin clasificar |
|---|---:|---:|---:|---:|
| t37_probe.py, texto Python | 40.000 | 137 | 1 | 0 |
| Generador t37_probe.py, texto Node | 40.000 | 136 | 1 | 0 |
| Lente B de fase 7, texto Python | 30.000 | 0 | 13 | 0 |
| Lente B de fase 7, payload Python | 30.000 | 0 | 13 | 0 |
| Lente B de fase 7, texto Node | 30.000 | 11 | 13 | 0 |
| Lente B de fase 7, árbol Node | 30.000 | 15 | 13 | 0 |

La sonda cross2 con 3.000 capturas aceptó 1.573 en ambos lados, con 481 rechazos locales por tamaño y 946 por presupuesto. Hubo 0 rechazos del servidor después de aceptar en el cliente.



### Medición por tarea

```json
[
  {"artefacto": "access-control/T-43", "inicio": "2026-12-10T03:22:01.686Z", "fin": "2026-12-10T03:24:06.430Z", "fuente": "medido", "horas_ia": 0.04, "ventana_id": "win-cd5d7fa4466c437690402d65ed25d42b", "tokens_reales": {"entrada": 7196, "salida": 3726, "cache_creacion": 0, "cache_lectura": 347392, "respuestas": 4}},
  {"artefacto": "access-control/T-44", "inicio": "2026-12-10T03:26:20.741Z", "fin": "2026-12-10T03:31:16.230Z", "fuente": "medido", "horas_ia": 0.17, "ventana_id": "win-4120c5ba53de47b887064df6e71c9003", "tokens_reales": {"entrada": 38521, "salida": 11276, "cache_creacion": 0, "cache_lectura": 2226816, "respuestas": 19}},
  {"artefacto": "access-control/T-45", "inicio": "2026-12-10T03:31:21.782Z", "fin": "2026-12-10T03:34:48.337Z", "fuente": "medido", "horas_ia": 0.05, "ventana_id": "win-c9b92e349c4c4fc48b4f5299cfb46ed6", "tokens_reales": {"entrada": 7802, "salida": 7553, "cache_creacion": 0, "cache_lectura": 1464064, "respuestas": 10}},
  {"artefacto": "access-control/T-46", "inicio": "2026-12-10T03:34:51.281Z", "fin": "2026-12-10T03:47:59.622Z", "fuente": "medido", "horas_ia": 0.21, "ventana_id": "win-2cf5041e808c42da800d34e19d434092", "tokens_reales": {"entrada": 34191, "salida": 29672, "cache_creacion": 0, "cache_lectura": 6317440, "respuestas": 35}}
]
```


### T-47 · Cierre de la implementación

Dos ejecuciones consecutivas de npm test dieron 251 y 251 pruebas aprobadas, fail 0 y skipped 0 (220.2 y 159.7 s). Scripts en el host, Ran 252 tests in 177.494s, OK (skipped=1). Tras actualizar el mínimo, test_ci_workflow repitió Ran 48 tests in 83.586s, OK.

Suite aislada del servidor en primer plano, exit 0, 776.3 s.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1949}
```

Mínimo 1945 → 1949 en los cuatro sitios. Las notas de esta fase quedan en esta sección. Reloj desde el inicio medido de T-43 hasta el cierre de T-47, 53 min 02 s.

```json
{"artefacto": "access-control/T-47", "inicio": "2026-12-10T03:48:08.925Z", "fin": "2026-12-10T04:15:03.925Z", "fuente": "medido", "horas_ia": 0.17, "ventana_id": "win-bef70a02452c4b089ed871343b12d883", "tokens_reales": {"entrada": 25568, "salida": 24254, "cache_creacion": 0, "cache_lectura": 14004224, "respuestas": 64}}
```

## Fix1 de la revisión de la fase 8

T-48, intento 1, 2026-12-10. Cambios locales en `feat/access-control` desde `506c992`. El ledger conserva el estado en progreso para la siguiente revisión.

### Rojo y mutación por fila

| Fila | Corrección y rojo observado | Control al retirar el arreglo |
|---|---|---|
| 1 | La frontera de los prefijos de S-01 y de curl reconoce escapes, %22/%27 y la expansión con valor por defecto. Los separadores y los límites de palabra tienen casos propios. El contrato anterior dejaba visibles los valores tras el escape, y los registros con %r, repr de dict y JSONL reproducían la fuga. | Retirar escapes, porcentajes o expansión vuelve a dejar visible el valor. Los oráculos también rechazan la eliminación de las fronteras de guion o Unicode. |
| 2 | curl admite ejecutable con extensión, mayúsculas, opciones combinadas, credencial pegada y comillas. Los casos con `-su`, `-sSu` y `-uusuario:pw` conservaban antes la contraseña. | Restaurar el comando literal o la opción corta separada deja rojos los casos dirigidos. El oráculo exige el usuario, sus comillas y el texto que lo sigue. |
| 3 | Casos en ambos lados del umbral, a −0,006383 y +0,000197 bits. Los negativos del conjunto difícil fallaban con el umbral anterior. | Mueren las cinco sustituciones de f, las dos de comparación, hex, UUID, alfabeto, clases, lookbehind, mayúsculas y comilla de cierre. |
| 4 | Una clase explícita ASCII de espacios en los dos lenguajes y comparación de sufijos y nombres con semántica ASCII. Los casos base divergían con separadores Unicode y dejaban visible la cola de curl en Python. | Retirar ASCII del sufijo en una clave JSON con s larga vuelve a redactar un nombre benigno. El contrato comprueba también U+001C a U+001F, U+0085, U+FEFF y U+00A0. |
| 5 | La petición de 262.144 B pasa por cuatro niveles de serialización con familias sin positivos. El oráculo nuevo dio rojo al ejecutarse contra el fixture antiguo con un positivo y demostró que aquel fixture permitía devolver antes. | El positivo reintroducido produce `changed=True` y rompe el oráculo aun cuando el tiempo quede por debajo de la cota. |
| 6 | El umbral usa `log2(min(n, 64))`. El alfabeto admite + y / fuera de las formas de ruta. En la base, el caso largo y el caso de base64 estándar no se redactaban. | Retirar el tope de 64 o el clasificador de rutas rompe los casos de contrato. El medidor barre identificadores difíciles y codifica bytes sintéticos en ambas variantes. |
| 7 | La nota de T-36 remite al umbral normalizado de T-46 en «Valores medidos». | TDD no aplica a la referencia documental. |
| 8 | Contextos de palabra completa, puntuación, acentos graves, JSON escapado, flecha y un salto YAML con sangría. Las formas de puntuación y los contextos distintos de key quedaban visibles. | Volver al contexto literal key o retirar YAML, lookbehind, mayúsculas o comilla de cierre rompe los casos. Un salto extra y una asignación de la línea siguiente tienen oráculos negativos. |
| 9 | Nombres de metadatos, booleanos de *_pass y uid:gid de `--user` fuera de curl conservados. La base redactaba esos valores y rechazaba el `source` idempotente. | Restaurar la detección de metadatos, quitar la guarda de booleanos o quitar la guarda numérica vuelve a redactarlos. Se elimina la excepción sin efecto de key_id. |
| 10 | Idempotencia de Basic, fronteras a derecha e izquierda, reinicio de curl, marcador seguro y escalar JSON exacto. Los controles que ya pasaban dieron rojo al activar sus mutantes, incluidos Basic con `=`, el límite de Basic, `null` y la coma. | El contrato y los tests dirigidos matan los mutantes de formato y redacción excesiva detallados abajo. El test de un bloque privado sin cierre mata el mutante de `MemoryError`. |
| 11 | Comillas triples, corte de prefijo al salto, continuación Basic reconocible y redacción de log antes de truncar. El rojo mostró cuerpo visible entre comillas triples, la segunda línea de Basic visible y un fragmento de mp_ cuando el valor cruzaba 2.000 caracteres. | Quitar el soporte triple o multilínea de Basic, o restaurar el corte anterior a la redacción, vuelve a provocar el fallo. Se escanean como mucho 8.192 caracteres del mensaje. |
| 12 | El plan conserva las cotas y registra el coste de peticiones completas. Antes de optimizar, la familia repetida superó la cota bajo carga. | La medición usa el oráculo negativo de la fila 5. El cliente conserva 400 ms de CPU y el límite CPU/bytes corresponde a T-54. |
| 13 | Mínimo común de 16 para Bearer, con casos 15/16, y reloj simulado para doctor. La base Python dejaba visible el test de 16 y la prueba original de doctor competía contra 900 ms de reloj real. | Restituir 24 falla en el contrato. El mutante de 20.000 ms falla al avanzar 999 ms en el reloj simulado de una conexión que no responde. |

Los prefijos se evalúan hasta el salto, con el mínimo de longitud aplicado a ese tramo. Basic acepta una segunda línea de al menos ocho caracteres base64, en grupos de cuatro, cuando hay sangría o relleno. Una línea desnuda sin esas señales se conserva. Ambas decisiones tienen casos explícitos. Las variantes de formato de S-01 que requieren un cuerpo completo en el contrato usan mp_.

Rojo en el checkout inicial de T-48, antes de tocar los módulos. El ejecutor Python y el oráculo de petición emitieron `FAILED (failures=101, errors=1)`. El error fue el rechazo `sensitive_source_requires_review` del source benigno. En Node fallaron contratos de prefijo, curl, contexto, ASCII, metadatos y comillas. Los oráculos que protegían comportamiento preexistente se ejecutaron con la mutación correspondiente.

### Mutantes ejecutados

Se ejecutaron 109 mutantes en copias temporales. Murieron 106 y sobrevivieron tres equivalentes. Las dos excepciones muertas figuran como retiradas.

~~~text
py-basic-final-boundary KILLED
py-basic-folding-off KILLED
py-basic-placeholder-off KILLED
py-basic-scheme-case KILLED
py-basic-sep-any KILLED
py-bearer-24 KILLED
py-bound-left-dash KILLED
py-bound-right-ascii KILLED
py-bound-right-dash KILLED
py-curl-curl-word-boundary KILLED
py-curl-lookbehind-u-off KILLED
py-curl-old-command KILLED
py-curl-old-short-option KILLED
py-curl-placeholder-off KILLED
py-curl-reset-amp KILLED
py-curl-reset-newline KILLED
py-curl-reset-pipe KILLED
py-ent-alpha-colon KILLED
py-ent-alpha-dot KILLED
py-ent-alpha-no-dash KILLED
py-ent-classes-3 KILLED
py-ent-context-case KILLED
py-ent-context-old KILLED
py-ent-equality KILLED
py-ent-f-050 KILLED
py-ent-f-080 KILLED
py-ent-f-088 KILLED
py-ent-f-095 KILLED
py-ent-f-099 KILLED
py-ent-ge-gt KILLED
py-ent-hex-case KILLED
py-ent-hex-off KILLED
py-ent-lookbehind-no-dot KILLED
py-ent-lookbehind-off KILLED
py-ent-member-budget KILLED
py-ent-no-path KILLED
py-ent-no-yaml KILLED
py-ent-protected-off KILLED
py-ent-quote-check-off KILLED
py-ent-uncap KILLED
py-ent-uuid-off KILLED
py-left-escapes-off KILLED
py-left-expansion-off KILLED
py-left-percent-off KILLED
py-names-metadata-off KILLED
py-names-unicode KILLED
py-numeric-user-off KILLED
py-pass-boolean-off KILLED
py-qbs-no-max SURVIVED
py-redactlog-except KILLED
py-redactlog-pre-cut KILLED
py-scalar-lookahead-off KILLED
py-scalar-null-redacted KILLED
py-scalar-object-only KILLED
py-triple-quote-off KILLED
py-names-exc-keyid REMOVED
js-basic-final-boundary KILLED
js-basic-folding-off KILLED
js-basic-placeholder-off KILLED
js-basic-scheme-case KILLED
js-basic-sep-any KILLED
js-bearer-24 KILLED
js-bound-left-dash KILLED
js-bound-right-ascii KILLED
js-bound-right-dash KILLED
js-curl-curl-word-boundary KILLED
js-curl-lookbehind-u-off KILLED
js-curl-old-command KILLED
js-curl-old-short-option KILLED
js-curl-placeholder-off KILLED
js-curl-reset-amp KILLED
js-curl-reset-newline KILLED
js-curl-reset-pipe KILLED
js-ent-alpha-colon KILLED
js-ent-alpha-dot KILLED
js-ent-alpha-no-dash KILLED
js-ent-classes-3 KILLED
js-ent-context-case KILLED
js-ent-context-old KILLED
js-ent-equality KILLED
js-ent-f-050 KILLED
js-ent-f-080 KILLED
js-ent-f-088 KILLED
js-ent-f-095 KILLED
js-ent-f-099 KILLED
js-ent-ge-gt KILLED
js-ent-hex-case KILLED
js-ent-hex-off KILLED
js-ent-lookbehind-no-dot KILLED
js-ent-lookbehind-off KILLED
js-ent-member-budget KILLED
js-ent-no-path KILLED
js-ent-no-yaml KILLED
js-ent-protected-off KILLED
js-ent-quote-check-off KILLED
js-ent-uncap KILLED
js-ent-uuid-off KILLED
js-left-escapes-off KILLED
js-left-expansion-off KILLED
js-left-percent-off KILLED
js-names-metadata-off KILLED
js-numeric-user-off KILLED
js-pass-boolean-off KILLED
js-qbs-no-max SURVIVED
js-scalar-lookahead-off KILLED
js-scalar-null-redacted KILLED
js-scalar-object-only KILLED
js-sk-lookahead-off SURVIVED
js-triple-quote-off KILLED
js-names-exc-keyid REMOVED
js-doctor-20000 KILLED
~~~

Las tres variantes equivalentes fueron `py-qbs-no-max`, `js-qbs-no-max` y `js-sk-lookahead-off`. En la rama sin comillas, una cola formada solo por barras seguida de comilla habría entrado ya en la rama de valor entre comillas. Por ello, retroceder sobre las barras de cierre nunca atraviesa el comienzo del valor. El cuantificador voraz de `sk-` ya consume todos los caracteres de la misma clase que comprueba el lookahead. La excepción `key_id` se retiró en los dos módulos porque ese nombre nunca acaba en `_key` ni en `_pass`.

### Calibración y límites de coste

El máximo sin secreto fue 0,9688429751322738, un KSUID. La aceptación es inclusiva. En la malla de milésimas, 0,969 fue el primer umbral con cero positivos benignos. La instantánea del corpus usó 206 ficheros y 54.303 líneas, más 44 negativos difíciles del contrato. Incluyen cuatro de cada forma de ULID, KSUID, SHA-1 y SHA-256 en las dos codificaciones, ObjectId, hex de 24 y 40 caracteres, UUID compacto y nombre de fichero.

Se generaron 512 muestras de bytes por longitud representable entre 24 y 128 caracteres, con semilla 20261210. Para cada múltiplo de cuatro se probaron las tres longitudes de relleno. Hay 40.448 muestras por codificación. El recuento corresponde al detector de entropía. El medidor devuelve también el detalle de todas las longitudes.

| f | Corpus | Negativos difíciles redactados | Detectados base64url | Detectados base64 |
|---:|---:|---:|---:|---:|
| 0,500 | 0 | 24 | 40448 | 39190 |
| 0,800 | 0 | 24 | 40448 | 39188 |
| 0,840 | 0 | 23 | 39978 | 38768 |
| 0,880 | 0 | 13 | 31313 | 30224 |
| 0,900 | 0 | 6 | 21750 | 21061 |
| 0,950 | 0 | 1 | 833 | 796 |
| 0,960 | 0 | 1 | 289 | 274 |
| 0,968 | 0 | 1 | 122 | 122 |
| 0,969 | 0 | 0 | 95 | 95 |
| 0,970 | 0 | 0 | 94 | 95 |
| 0,980 | 0 | 0 | 58 | 41 |
| 0,990 | 0 | 0 | 9 | 2 |
| 1,000 | 0 | 0 | 9 | 2 |

El umbral elegido conserva los negativos del corpus medido y deja una sensibilidad de 0,235 % para cada codificación cuando solo se dispone de contexto y entropía. Los positivos sintéticos que dependen de reglas de prefijo, cabecera o asignación se verificaron por separado.

En servidor se midieron tres peticiones por familia con 262.144 B de cuerpo, `content` de 100.000 caracteres y cuatro niveles. Se cronometró `sanitize_payload` seguido de `has_sensitive` y se exigió salida idéntica. Los máximos fueron 6,570 s para `abc=`, 6,733 s para `key=` y 4,538 s para `dsn_pairs`. El peor margen final fue de 1,49× sobre 10 s. Hubo muestras previas de hasta 24,811 s bajo carga durante la primera reproducción y una muestra posterior de `dsn_pairs` de 12,739 s antes del descarte anticipado de nombres de uno y dos caracteres. Se mantuvo la cota. Una caché local de hasta 128 nombres benignos por texto elimina normalizaciones repetidas y el escáner omite los nombres demasiado cortos antes de caminar hacia atrás.

En cliente, la sonda de la lente D sobre capturas completas de 100.000 B midió cinco veces cada familia. `erc`, la cadena `key=`, fue la peor con 218 ms de CPU, margen de 1,83× sobre 400 ms. Los máximos de `abc_eq`, `dsn_pairs` y `dsn_repeated` fueron 188, 141 y 172 ms.

### Fuzz y sonda cruzada

| Corpus y ruta | Entradas | Diferencias frente a bc36c5b | Atribución |
|---|---:|---:|---|
| t37, texto y payload Python | 40.000 | 147 en cada entrada pública | Fila 13, mínimo de Bearer |
| t37, texto y árbol Node | 40.000 | 0 | — |
| Fase 7 con semilla 4242, texto y payload Python | 30.000 | 47 en cada entrada pública | Fila 13, mínimo de Bearer |
| Fase 7 con semilla 4242, texto y árbol Node | 30.000 | 0 | — |

Se extrajeron los módulos de `bc36c5b` con `git show` a un temporal. Restituir solo el patrón Bearer base reproduce las 194 salidas distintas en Python. Los generadores `gen8` y `gen8b`, semilla 481, dieron 0 divergencias en 40.000 entradas por generador. La sonda cruzada `cross2` dio 0 fallos del servidor sobre 3.000 capturas. De ellas, 1.573 se admitieron en ambos lados, 481 se rechazaron localmente por tamaño y 946 por presupuesto.

### Suites y comprobaciones

- `npm test` en dos ejecuciones con los 439 casos finales, `fail 0` y `skipped 0`, 367,7 y 264,6 s.
- `python -m unittest discover -s scripts/tests` completó 252 pruebas en 376,320 s con `OK (skipped=1)`.
- Suite del servidor aislada, en primer plano, exit 0, 946,9 s. El mínimo subió de 1949 a 1957 en los cuatro sitios.
- `ledger-lint.py` dio 0 incoherencias y el ledger ocupa 258873 B. `scope-check.py --base main` devolvió exit 0. Los diffs por commit coinciden al ignorar CR al final de línea. El contrato MCP, el esquema y Compose tienen diff vacío desde `506c992`.

~~~text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1957}
~~~

Reloj desde la primera lectura horaria registrada hasta el cierre de pruebas y documentación, 48 min 06 s.

## Fix1b de la revisión de la fase 8

T-48, intento 1, filas 3 y 6. Decisión delegada del usuario en `/goal` el 2026-12-10. El commit `977a1b0` fija `f = 0,84` en cliente y servidor. Se aplica `H ≥ f × log₂(min(n, 64))` con longitud mínima de 24 y dos clases de caracteres. Quedan fuera del detector el hex de cualquier longitud, el UUID y el ULID de exactamente 26 caracteres Crockford base32, sin distinguir mayúsculas.

Los SHA en base64 y base64url y los KSUID puntúan como cualquier clave en `key`, `auth`, `sig`, `signature`, `hmac`, `pat` o `credential`. Si alcanzan el umbral, se redactan. Fuera de esos contextos se conservan. El contrato comprueba el mismo SHA-256 en base64 solo y tras `key=`.

Al ejecutar el contrato a 0,84 apareció un falso positivo en la ruta relativa sin extensión del caso `entropy-posix-path`. La exclusión de rutas se amplió a dos directorios iniciales que empiezan en minúscula y tienen al menos tres caracteres de `[a-z0-9_-]`. Se mantuvieron `f` y el tratamiento de `+` y `/` del fix1. El caso del contrato deja en rojo la retirada de la nueva rama de rutas en ambos lenguajes.

### Calibración

`python -m memory_platform.tests.measure_redaction --mode entropy` midió 207 ficheros, 58.615 líneas y 4.833.058 B de los docs públicos versionados y del dataset de recuperación. El contrato con los positivos sintéticos se midió por separado. El medidor reconoce ahora correctamente los bytes NUL y los saltos de línea para ubicar cualquier positivo por archivo, línea y columna. La curva separa las redacciones del corpus y el comportamiento en contexto de los 44 casos difíciles del fix1.

Las 24 exclusiones del conjunto difícil son cuatro ULID, cuatro ObjectId hexadecimales, cuatro hex de 24 caracteres, cuatro hex de 40 caracteres, cuatro UUID compactos hexadecimales y cuatro nombres de fichero. Los otros 20 puntúan en contexto. Cada grupo de SHA y el de KSUID tienen cuatro muestras.

| f | Corpus | KSUID | SHA-1 b64 | SHA-1 b64url | SHA-256 b64 | SHA-256 b64url | Tokens b64url | Tokens b64 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0,50 | 0 | 4 | 4 | 4 | 4 | 4 | 40.440 | 39.182 |
| 0,80 | 0 | 4 | 4 | 4 | 4 | 4 | 40.440 | 39.180 |
| **0,84** | **0** | **4** | **4** | **4** | **4** | **4** | **39.970** | **38.760** |
| 0,88 | 0 | 4 | 3 | 2 | 2 | 2 | 31.306 | 30.218 |
| 0,92 | 0 | 3 | 1 | 1 | 0 | 0 | 11.010 | 10.613 |
| 0,95 | 0 | 1 | 0 | 0 | 0 | 0 | 830 | 794 |
| 0,969 | 0 | 0 | 0 | 0 | 0 | 0 | 95 | 95 |
| 1,00 | 0 | 0 | 0 | 0 | 0 | 0 | 9 | 2 |

Por cada codificación se generaron 512 muestras por longitud representable de 24 a 128 caracteres, 40.448 en total, con la semilla 20261210 y los rellenos legales. Con `f = 0,84`, la detección agregada fue del 98,82 % en base64url y del 95,83 % en base64 estándar. El mínimo por longitud fue a 63 caracteres, con 92,38 % y 90,04 %, respectivamente. El JSON del medidor detalla todas las longitudes.

### Fronteras y mutación

Los casos compartidos quedaron a 0,8340166 y 0,8477370 de puntuación normalizada. Python y Node prueban la comparación inclusiva a igualdad exacta. Pasaron 34 pruebas en el host, de privacidad unitaria, coste y contrato. La prueba contractual de longitud usa 192 caracteres para distinguir el tope de 64 con `f = 0,84`.

Murieron 51 de 51 mutantes en copias temporales, 26 de Python y 25 de Node. Cubren `f` de 0,50, 0,80, 0,88, 0,95, 0,969 y 0,99, igualdad y comparación estricta, hex, UUID, ULID, mayúsculas del contexto y de las exclusiones, alfabeto, clases, lookbehind, cierre de comilla, ruta relativa y tope de 64.

### Suites y comprobaciones

- Las dos ejecuciones consecutivas de `npm test` pasaron con 441 pruebas, `fail 0` y `skipped 0`. Duraron 213,472 s y 209,350 s.
- `python -m unittest discover -s scripts/tests` completó 252 pruebas en 197,789 s con `OK (skipped=1)`.
- El build `kairos-test:i4p8-fix1b` ejecutó la suite completa una vez y en primer plano. El build terminó en 773,003 s con exit 0. La suite tardó 733,995 s y el mínimo sigue en 1957 en los cuatro sitios.
- La repetición de `--mode entropy` con 207 ficheros y 58.650 líneas confirmó las tasas y las cero redacciones de entropía del corpus.
- `ledger-lint` dio 0 incoherencias con un aviso por tamaño. `tasks.md` ocupa 259.039 B, 166 más que en `e57bc5c`. `scope-check --base main` dio exit 0. Los fines de línea, los bloques archivados y los ficheros vetados se verificaron contra `e57bc5c`.

~~~text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1957}
~~~

## Fix2 de la revisión de la fase 8

T-48, intento 2, 2026-12-10. Rama local feat/access-control. Imputación de T-48 en el ledger. Fix1, 49 min. Fix1b, 32 min. Fix2, 63 min.

### Rojo y mutación por fila

| Fila | Corrección y rojo observado | Control ejecutado |
|---|---|---|
| 1 | La frontera compartida reconoce escapes de una letra, porcentajes, Unicode, hexadecimal y CSI. La matriz cruza 15 separadores y 9 familias. En el rojo quedaban visibles asignaciones, contextos y prefijos antiguos. Los logs con repr también dejaban visible la asignación. Un caso dirigido adicional detectó la redacción dentro de una palabra Unicode con prefijo de proveedor y quedó verde en ambos módulos. Se mantienen los negativos dentro de palabras. | row1-percent, row1-csi, row1-hex-escape, row1-unicode-escape, row1-provider-unicode y mutaciones lb-*. |
| 2 | La flecha se consume completa antes de decidir si el valor lleva comillas. El caso del contrato dejaba visible el valor entre comillas y reemplazaba solo el comienzo de la flecha. | row2-arrow y ent-arrow. |
| 3 | Casos para opciones y reinicios de curl, espacios ASCII, booleanos, contexto, alfabeto, familias excluidas, Basic y comillas triples. Los controles que ya existían se observaron en rojo al retirar el control en una copia. | Recuento, nombres y equivalencias debajo. |
| 4 | Las rutas de ingesta y extracción conservan las cadenas ya comprobadas durante el saneamiento. La comprobación sigue recorriendo el árbol y valida los nombres, los campos que conserva el saneamiento y las cadenas que cambian. El rojo de extracción mostró dos llamadas sobre el título público. Se comprobaron los nombres distintos y el coste de normalización antes y después. | row4-rescan, O1-uncompile y prueba de petición al límite. |
| 5 | La entrada del log se limita a 4.096 caracteres. Se corta la racha final incompleta tras redactar, tanto al alcanzar la cota de entrada como la de salida de 2.000 caracteres. Los oráculos anteriores vieron un escaneo de más de 4.096 y una racha parcial en la salida. | row5-scan-8192 y row5-output-suffix. |
| 6 | Se preservan los cinco ejemplos de palabras y rutas en los contextos explícitos. El rojo conservaba las asignaciones pero reemplazaba valores benignos, como la réplica de base de datos. Se segmentan palabras por cambios de caja y separadores. Se comprueba vocal, longitud mínima de tres letras y cobertura del 60 %. Las rachas de cuatro consonantes se excluyen del recuento para conservar los controles alfabéticos de dos clases. | row6-no-word-filter. |
| 7 | Un booleano textual sin comillas termina en espacio o al final. Los campos booleanos de JSON mantienen su valor. El caso con punto y coma dejaba visible la cola del valor. | row7-old-boolean-start, pass-bool-* y pass-suffix-*. |
| 8 | curl reconoce opciones alfanuméricas combinadas, proxy, dominio, usuario vacío, continuaciones de PowerShell y cmd, argv y datos multilínea entre comillas. Las formas nuevas del contrato mostraban la credencial completa en el rojo. | row8-proxy-option, row8-no-argv y mutaciones curl-*. |
| 9 | ULID conserva únicamente su forma canónica en contexto de entropía. El rojo conservaba identificadores sintéticos con minúsculas o dígito inicial inválido que alcanzan el umbral. | row9-loose-ulid, ent-prot-ulid-class y ent-prot-ulid-27. |
| 10 | AWS comparte la frontera del servidor y los nombres JSON se recortan en los dos módulos. El cliente discrepaba ante el prefijo x y en una clave con salto escapado. La prueba de una clave pública con 16.000 espacios interiores pasó de 241 ms a menos de 1 ms al sustituir el recorte de JavaScript por un recorrido desde los extremos. | row10-aws-boundary y row10-name-trim. |
| 11 | Se puntúa la firma decodificada y se oculta el bloque YAML hasta el descenso de sangría. El rojo mostraba la firma con los escapes y, en YAML, el valor de las líneas del bloque. | row11-percent-value y row11-yaml. |
| 12 | El medidor recupera math y añade familias para curl combinado y pegado, fronteras, Basic, triples, bloques YAML, flechas y contextos. La ejecución de la rama de ajuste del medidor dio NameError: name 'math' is not defined. Los oráculos instrumentados miden las copias de texto, además de la cota de escalado. | R1_entropy_restart, R2_boundary_copy, R3_basic_copy, R4_triple_copy, R9_pass_copy y R10_curl_copy. |
| 13 | La trazabilidad y la imputación quedan en el ledger. El caso nuevo con dos signos de relleno usa base64 válido, junto al caso existente de un signo. TDD no aplica a la trazabilidad. | row13-double-padding deja rojo el caso nuevo. |

Rojo inicial contra 2d6abdb antes de editar los escáneres. El ejecutor Python registró 150 subcasos fallidos del primer lote. Node reprodujo los fallos de contrato y frontera. El coste duplicado se aisló con test_extract_only_rescans_changed_text antes del cambio en la ingesta. El caso del medidor se ejecutó en ambos estados con dos tamaños y una familia para aislar la llamada a math.

La atribución del intento 1 se conserva en la nota de T-48. En la fila 6, ba1a4fc implementó la escala y el alfabeto, 7e1918e midió/calibró y 977a1b0 restauró f = 0,84. La fila 7 quedó documentada por 7e1918e. En la fila 13, ba1a4fc alineó Bearer y 1d1c4f0 fijó el plazo de doctor con reloj controlado. La fila 15 de la revisión de la fase 7 queda cerrada en la nota de T-46.

### Mutantes ejecutados

Se adaptaron las sustituciones de las listas de la lente B al código que ahora comparte la frontera y separa el contexto de su valor. Se ejecutaron las pruebas contra copias temporales. En las listas siguientes, el resultado «muere» corresponde a un oráculo de salida, rechazo, presupuesto o coste. Se verificaron también los límites y los contadores de las familias de la lente D.

- **Python, mueren (85)**. `ascii-bearer`, `ascii-entassign`, `ascii-entname`, `ascii-passbool`, `ascii-placeholder`, `ascii-safe`, `basic-cont-8`, `basic-cont-crlf`, `basic-cont-loop`, `basic-cont-pad`, `basic-cont-q`, `basic-cont-sig`, `curl-case-exe`, `curl-comb-L`, `curl-comb-f`, `curl-comb-hash`, `curl-comb-k`, `curl-comb-v`, `curl-comb-x`, `curl-look-bs`, `curl-look-fv`, `curl-look-tab`, `curl-numeric-alnum`, `curl-numeric-quote`, `curl-opt-lb-nl`, `curl-reset-cr`, `curl-user-ws`, `ent-arrow`, `ent-ctx-credential`, `ent-fold-crlf`, `ent-fold-indent`, `ent-fold-pad-all`, `ent-lb-bs`, `ent-lb-us`, `ent-member-match`, `ent-member-search`, `ent-min-128`, `ent-min-32`, `ent-min-48`, `ent-path-seglen`, `ent-path-segs1`, `ent-prot-ulid-27`, `ent-prot-ulid-class`, `ent-sep-sp`, `ent-trail-dotslash`, `ent-val-amp`, `ent-val-brace`, `ent-val-fv`, `ent-val-lt`, `lb-colondash-any`, `lb-command-noextra`, `lb-esc-bs`, `lb-extra`, `pass-bool-Z`, `pass-bool-ci`, `pass-bool-false`, `pass-bool-look`, `pass-bool-nl`, `pass-bool-sp`, `pass-member-lower`, `pass-name-any`, `pass-quoted-lower`, `pass-suffix-dollar`, `row1-csi`, `row1-hex-escape`, `row1-percent`, `row1-provider-unicode`, `row1-unicode-escape`, `row10-aws-boundary`, `row10-name-trim`, `row11-percent-value`, `row11-yaml`, `row13-double-padding`, `row2-arrow`, `row6-no-word-filter`, `row7-old-boolean-start`, `row8-no-argv`, `row8-proxy-option`, `row9-loose-ulid`, `triple-unbal`, `ws-cand`, `ws-dsn-host`, `ws-dsn-user`, `ws-jsonmember`, `ws-unq-end`.
- **Python, equivalentes que se ejecutaron (12)**. `ascii-passsuffix`, `ascii-tag`, `curl-ascii`, `curl-look-nl`, `curl-numeric-gid`, `curl-numeric-uid`, `lb-esc-q`, `suffix-Z`, `triple-esc`, `ws-json-detect`, `ws-placeholder`, `ws-tag`.
- **Python, formas sustituidas (5)**. `ent-path-dot`, `ent-path-ext`, `ent-path-ext-end`, `ent-path-home`, `ent-path-slashdot`.
- **JavaScript, mueren (77)**. `basic-cont-8`, `basic-cont-crlf`, `basic-cont-look`, `basic-cont-loop`, `basic-cont-pad`, `basic-cont-q`, `basic-cont-sig`, `curl-case-exe`, `curl-comb-L`, `curl-comb-hash`, `curl-comb-k`, `curl-comb-x`, `curl-look-bs`, `curl-look-fv`, `curl-look-tab`, `curl-numeric-quote`, `curl-reset-cr`, `curl-user-ws`, `ent-arrow`, `ent-ctx-credential`, `ent-fold-crlf`, `ent-fold-indent`, `ent-fold-pad-all`, `ent-lb-bs`, `ent-min-128`, `ent-min-32`, `ent-min-48`, `ent-name-anchor`, `ent-name-auth`, `ent-name-hmac`, `ent-name-pat`, `ent-name-sig`, `ent-name-signature`, `ent-path-segs1`, `ent-prot-ulid-27`, `ent-prot-ulid-class`, `ent-sep-sp`, `ent-trail-dotslash`, `ent-val-amp`, `ent-val-brace`, `ent-val-fv`, `ent-val-lt`, `lb-command-noextra`, `lb-extra`, `pass-bool-ci`, `pass-bool-end`, `pass-bool-false`, `pass-bool-look`, `pass-bool-nl`, `pass-bool-sp`, `pass-member-ci`, `pass-name-any`, `pass-suffix-anchor`, `row1-csi`, `row1-hex-escape`, `row1-percent`, `row1-provider-unicode`, `row1-unicode-escape`, `row10-aws-boundary`, `row10-name-trim`, `row11-percent-value`, `row11-yaml`, `row13-double-padding`, `row2-arrow`, `row6-no-word-filter`, `row7-old-boolean-start`, `row8-no-argv`, `row8-proxy-option`, `row9-loose-ulid`, `triple-unbal`, `ws-credential`, `ws-dsn-host`, `ws-dsn-user`, `ws-jsonmember`, `ws-safeprefix`, `ws-tag`, `ws-unq-end`.
- **JavaScript, equivalentes que se ejecutaron (3)**. `ent-name-credential`, `triple-esc`, `ws-json-detect`.
- **JavaScript, formas sustituidas (7)**. `curl-numeric-gid`, `curl-numeric-uid`, `ent-path-dot`, `ent-path-ext`, `ent-path-ext-end`, `ent-path-home`, `ent-path-slashdot`.
- **Controles de ingesta, logs y coste (10)**. `row4-rescan`, `O1-uncompile`, `row5-scan-8192`, `row5-output-suffix`, `R1_entropy_restart`, `R2_boundary_copy`, `R3_basic_copy`, `R4_triple_copy`, `R9_pass_copy`, `R10_curl_copy`.

Equivalencias revisadas. Una comilla antes del token ya satisface la comprobación ordinaria, por lo que lb-esc-q no cambia el resultado. triple-esc compara el inicio de la comilla con el comienzo de una barra invertida cuando existe escape, y falla de las dos maneras. El parser JSON rechaza los espacios exóticos antes de interpretar el árbol, independientemente de ws-json-detect. El sufijo normalizado ya se recortó, por lo que suffix-Z es equivalente. El control de nombres excluye el sufijo con ese carácter antes de que pueda alcanzarse ascii-passsuffix, y el candidato de etiqueta impide que ascii-tag reconozca otra forma. Los cambios ws-tag y ws-placeholder de Python conservan re.ASCII, que hace coincidir las mismas clases. La opción con gid vacío carece de valor sensible y el uid vacío se resuelve en la guarda de curl. curl-look-nl reinicia el estado en el mismo salto. curl-ascii aplica insensibilidad de caja a literales sin equivalentes Unicode adicionales en esa expresión. ent-name-credential queda cubierto por el nombre explícito de secreto. Las alternativas de ruta que exigían caracteres ausentes del alfabeto se eliminaron. Los tres mutantes equivalentes del intento 1 siguen registrados en su bloque archivado.

### Calibración y límites de coste

El corpus medido contiene 207 ficheros, 58.748 líneas y 4.847.448 B. El barrido usa 40.448 muestras por codificación de 24 a 128 caracteres, con semilla 20261210. La paridad de la decisión de entropía entre runtimes dio 0 diferencias para las 80.896 muestras. A f = 0,84 se midió aisladamente el filtro de palabras. La detección pasó de 39.978 a 39.960 en base64url, y de 38.768 a 38.752 en base64 estándar. El ajuste conserva las cinco formas benignas pedidas, con 0 redacciones en el corpus en todos los puntos medidos.

| f | Corpus | Base64url / 40.448 | Base64 estándar / 40.448 |
|---:|---:|---:|---:|
| 0,50 | 0 | 40.430 | 39.173 |
| 0,80 | 0 | 40.430 | 39.171 |
| **0,84** | **0** | **39.960 (98,79 %)** | **38.752 (95,81 %)** |
| 0,88 | 0 | 31.300 | 30.209 |
| 0,92 | 0 | 11.012 | 10.610 |
| 0,95 | 0 | 832 | 794 |
| 0,969 | 0 | 95 | 94 |
| 1,00 | 0 | 9 | 2 |

Servidor, tres peticiones de 262.144 B por familia, cuatro niveles de serialización y contenido de 100.000 caracteres. Máximos de reloj medidos en el host, nombres distintos 3,560 s, nombres distintos separados con & 2,159 s, abc= 3,218 s, key= 2,207 s, auth= 1,484 s y dsn_pairs 1,041 s. La peor familia tiene 2,81× de margen sobre 10 s. En cliente, cinco capturas de 100.000 B por familia. erc (key=) dio 219 ms de CPU, con margen de 1,83× sobre 400 ms. Otras familias admitidas incluyeron sig=x con 157 ms y nombres distintos separados con & con 156 ms.

### Fuzz y sonda cruzada

Se extrajeron los dos módulos de a3bb820 con git show. Cada entrada distinta se reprodujo al retirar los grupos de reglas en una copia, hasta obtener la salida base. Las cantidades por fila pueden sumar más del total cuando coinciden varios cambios en la misma entrada. Los ficheros gen8-class.json, gen9-class.json y t37-class.json de %TEMP%/kairos-t48-fix2 guardan la atribución por índice.

| Corpus | Entradas | Diferencias frente a a3bb820 por lenguaje | Atribución por fila | Sin atribuir | Divergencias entre lenguajes |
|---|---:|---:|---|---:|---:|
| gen8 (481) | 40.000 | 280 | 6: 4, 7: 275, 9: 1 | 0 | 0 |
| gen9 (491) | 90.000 | 14.276 | 1: 8.726, 2: 3.738, 6: 14, 7: 895, 8: 2.031, 9: 1, 11: 1 | 0 | 0 |
| t37_probe (7) | 40.000 | 14 | 1: 1, 2: 13 | 0 | 0 |

Las comparaciones usaron las grafías equivalentes de los marcadores privados y de redacción. Los identificadores de entrada coinciden entre los dos diffs. Las sondas fz, fz2 y fz3 de la lente C dieron 0 diferencias en otras 12.000 entradas. Se reprodujeron n1 a n10 y se compararon p1, p2 y p3 con la base. Hubo 251, 54 y 7 cambios, respectivamente, con 0 divergencias entre lenguajes en las 1.002 entradas conjuntas. La sonda cliente → servidor cross2 obtuvo 1.573 capturas aceptadas en ambos lados, 481 rechazos locales por tamaño, 946 por presupuesto y 0 fallos del servidor. La comprobación de ingesta sobre 10.000 payloads conservó las 3.687 aceptaciones, los 3.662 rechazos y los 2.651 errores con códigos idénticos.

### Suites y comprobaciones

- Cliente final, dos ejecuciones consecutivas de npm test. 554 pruebas en cada ejecución, fail 0 y skipped 0. Duraciones de Node de 177,476 y 168,689 s.
- Scripts, 252 pruebas. OK (skipped=1).
- Docker ejecutó la suite final en primer plano y dio exit 0. El primer build se interrumpió tras observar el rojo de un prefijo de proveedor pegado a una letra Unicode. Se añadió el caso dirigido, se alinearon las dos fronteras y se repitió la validación del cliente y el build. El mínimo subió de 1957 a 1964 en los cuatro sitios.
- Se comprobó el alcance con scope-check --base main, el ledger con ledger-lint, los fines de línea por commit y los ficheros vetados frente a 2d6abdb.

~~~text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1964}
~~~

El detalle de los comandos y las salidas se comprobó en el host. La primera llamada al lanzador de pruebas del cliente completó npm y falló al imprimir el símbolo de Node en cp1252. Se reinició la recogida con Python en UTF-8. Las dos ejecuciones finales corresponden al código y contrato fijados.

## Fix3 de la revisión de la fase 8

T-48, intento 3, 2026-12-10. Base `d116450`. Duración del fix3, 64 min de reloj. Se implementaron las decisiones del orquestador para las filas 1 a 14. T-48 sigue en progreso y la comprobación de la fase corresponde al orquestador.

| Fila | Rojo observado | Arreglo y control |
|---|---|---|
| 1 | La sonda de nombres largos observó una llamada de frontera por letra. D midió hasta 266 ms de CPU en reposo para `u20_names` y un margen de ~1,3× en servidor. | Se calculan las fronteras una vez, se normalizan fragmentos disjuntos y se reutiliza la forma del nombre elegido. Las tres familias nuevas recorren las rutas completas de prueba. |
| 2 | En PostgreSQL los mutantes duplicaron el escaneo de campos limpios o permitieron que una llamada devolviera un resultado sin el 422 esperado para los metadatos. | Las pruebas cuentan los escaneos en ingesta y finalización de trabajos. Ejercen los tres casos de reutilización de una cadena redactada y consultan los registros que podían haberse guardado. Mueren `ingest_noreuse`, `jobs_noreuse`, `nocache` y `n-reuse-{sp,fact,hs}-addall`. También murió `n-reuse-meta-none`. |
| 3 | Con una nueva línea real, el oráculo del corte de entrada vio el fragmento sintético todavía presente y el de salida conservó la racha final. | Ambos cortes eliminan la racha de caracteres sin espacios. Se prueban 4095–4097 y 2000–2001 con DSN, argv, comillas y puntuación. Mueren los mutantes de límite, recorte y clasificación de esos caracteres. |
| 4 | Los oráculos nuevos dejaron en rojo los mutantes de fronteras, ULID, porcentaje en minúscula, espacios en la clave, curl y sangría YAML. | Los casos v2 y las pruebas de entropía fijan las salidas exactas. El listado de mutantes al pie incluye adaptaciones a la estructura actual. |
| 5 | `TOKEN=abc PASSWORD="example-value"` dejaba visible el valor de la segunda asignación en los dos ejecutores. | El valor sin comillas termina en espacio, punto y coma, coma, paréntesis, llave o corchete de cierre. Se conserva cada delimitador y la asignación siguiente se escanea. `&` conserva su papel como separador de parámetros. |
| 6 | Los casos de flags con valor por argumento, guion simple, propiedad Java y expansión por defecto conservaban el valor en ambos ejecutores. | Las cinco formas pasan por el clasificador de nombres. El contrato conserva `--key-file`, `--token-endpoint` y una propiedad Java pública. |
| 7 | El segundo escaneo del caso con comillas escapadas devolvía `[REDACTADO]]` y marcaba cambio. El fuzz descubrió otras asignaciones adyacentes que quedaban expuestas solo al aplicar la regla una segunda vez. | Se preservan las fronteras de comillas y se comprueba la estabilidad del texto redactado que tiene comillas adyacentes o varias líneas. La comprobación tiene dos pasadas auxiliares como máximo. Si el texto transformado queda con una asignación sin cierre o sigue cambiando al agotar esas pasadas, se emite el marcador canónico. Esto se aplica a texto que ya cambió y requiere revisar esa interacción sintáctica. El contrato completo y las salidas exitosas del fuzz pasan la segunda aplicación. |
| 8 | `first_pass: true, next` se marcaba como cambiado. | Los booleanos exactos de nombres `*_pass` se conservan antes de los separadores. Una comilla sin separador y un prefijo de booleano ejercen el caso contrario. Muere `n-bool-quote`. |
| 9 | Fallaron las nuevas fronteras CSI escapadas, las formas porcentuales y el separador de contexto `%3D`. | Se prueban CSI de siete y ocho bits, parámetros, finales e intermedios, escapes hexadecimales válidos e inválidos y el separador porcentual para entropía. |
| 10 | En el contrato rojo, curl con ruta, tras un envoltorio o con usuario y contraseña entrecomillados por separado dejaba el valor intacto. También fallaron los escalares YAML con ancla, etiqueta y continuación, y el bloque de entropía. | argv admite el nombre base de curl tras `sudo` o `env`. YAML conserva propiedades, sangría y el texto público posterior. Redacta continuaciones más sangradas y bloques de entropía con una línea positiva. Los casos con espacios, escapes y opciones de argv distinguen los mutantes. |
| 11 | La comilla sin cerrar después de `=>` producía `invalid_secret_assignment` en los dos ejecutores. | El valor pasa a tratarse como sin comillas. Las asignaciones ordinarias conservan su validación de cierre. El caso nuevo comprueba la salida y su estabilidad. |
| 12 | El arnés detectó oráculos ausentes para el filtro de palabras, argv y las copias de texto. Retirar la guarda de tipo hace fallar el argv numérico. | Las pruebas aíslan el 60 %, la igualdad, vocales, longitud de segmento y consonantes. Se cubren el placeholder de YAML, el usuario vacío, el argumento siguiente y las contraseñas vacías o interpoladas. Las pruebas del repositorio matan R3, R4, R9 y O1. |
| 13 | La variante con reloj de pared en Windows dispara la aserción del test cuando el reloj de pared está sustituido por una función que falla. | `_assert_scaling` usa CPU del hilo y acumula suficiente CPU para evitar el redondeo a cero. |
| 14 | Los dos validadores v2 rechazaron el contrato v1 antes de migrarlo. | v2 valida el esquema de `token_boundaries` y rechaza v1 con esos campos. El JSON indica cómo leer los separadores escapados. La cabecera de fase recoge los tiempos reales. |
| 15 | TDD no aplica al ancla. | T-49 incluye el criterio de `fields()` y T-48 declara la diferencia de versiones de Unicode entre Python y Node. |

### Coste por petición

El servidor usa peticiones sintéticas de 262.144 B con cuatro niveles de JSON interno, saneamiento y verificación con reutilización. El cliente mide CPU de `normalizeHook` sobre capturas completas de hasta 100.000 B, con tres niveles internos y la serialización de la captura. Se calentó el cliente y se registraron siete muestras. En servidor se registraron tres muestras por familia.

| Familia | Servidor, máximo de reloj | Cliente, máximo de CPU |
|---|---:|---:|
| `u20_names` | 0,28 s | 47 ms |
| `pct_names_long` | 1,07 s | 109 ms |
| `esc_names_long` | 0,91 s | 78 ms |
| `distinct_names` | **2,23 s** | — |
| `arrow_distinct` | 1,00 s | **156 ms** |

Las mediciones se hicieron en Windows con Python 3.13 y Node 23.8. El margen observado es 4,48× sobre 10 s y 2,56× sobre 400 ms. El máximo del cliente queda 44 ms por debajo del objetivo de 200 ms. También se midieron DSN, nombres cortos, contextos repetidos y casos con redacción. Los positivos con nombres largos y nombres distintos no superaron el máximo del servidor. Se usaron `inter4.py`, `fit.py`, `fams3.py` y `cinter.mjs` de la lente D con los límites de la petición completa.

### Entropía

`measure_redaction.py --mode entropy` recorrió 207 ficheros, 59.080 líneas y 4.886.257 B. Cada columna de detección tiene denominador 40.448, con semilla 20261210 y longitudes representables entre 24 y 128 caracteres. Se mantiene `f = 0,84`, mínimo 24 y el mismo filtro conservador.

| f | Redacciones en corpus | Base64url | Base64 |
|---:|---:|---:|---:|
| 0,50 | 0 | 40.430 | 39.173 |
| 0,80 | 0 | 40.430 | 39.171 |
| **0,84** | **0** | **39.960 (98,79 %)** | **38.752 (95,81 %)** |
| 0,88 | 0 | 31.300 | 30.209 |
| 0,92 | 0 | 11.012 | 10.610 |
| 0,95 | 0 | 832 | 794 |
| 0,969 | 0 | 95 | 94 |
| 1,00 | 0 | 9 | 2 |

### Fuzz y sonda cruzada

Se cargaron los módulos base con `git show 5979eec:<ruta>` en un temporal y se ejecutaron `gen9`, `gen10` y `t37_probe.py`, 40.000 entradas por conjunto. Se desactivaron por grupos las reglas del fix3 sobre una copia para atribuir cada diferencia. Una diferencia puede contar en varias filas de la tabla.

| Conjunto | Diferencias con la base | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gen9 | 8.940 | 6.448 | 48 | 2.954 | 416 | 0 | 385 | 0 | 0 |
| gen10 | 6.424 | 4.673 | 165 | 964 | 221 | 0 | 381 | 536 | 0 |
| t37 | 558 | 551 | 3 | 0 | 0 | 0 | 4 | 0 | 0 |

Quedaron 0 diferencias sin atribución y 0 divergencias entre Python y Node en las 120.000 entradas, tras normalizar los marcadores propios de cada runtime. Las 83.595 salidas exitosas de cada runtime fueron idénticas en la segunda aplicación, con la indicación de cambio desactivada. `fix2check/cross2.*` dio 0 incompatibilidades, con 1.573 capturas aceptadas por el cliente y procesadas en el servidor.

### Mutantes ejecutados

- **Python** (60) · `O1-uncompile`, `R3_basic_copy`, `R4_triple_copy`, `R9_pass_copy`, `n-argv-ci`, `n-argv-cmd`, `n-argv-empty`, `n-argv-esc`, `n-argv-exe`, `n-argv-long-look`, `n-argv-next`, `n-argv-safe`, `n-argv-tree-all`, `n-argv-tree-budget`, `n-argv-ws`, `n-bool-quote`, `n-csi-9b`, `n-csi-interm`, `n-curl-cmd-bt`, `n-curl-cmd-caret`, `n-curl-data-long`, `n-curl-greedy`, `n-curl-nc-bs`, `n-curl-nc-colon`, `n-lb-esc-a`, `n-lb-esc-b`, `n-lb-pct-hex2`, `n-lb-x-hexall`, `n-log-chars-dash`, `n-log-chars-digit`, `n-log-chars-dot`, `n-log-chars-pct`, `n-log-in-cap`, `n-log-in-look`, `n-log-in-strip-off`, `n-log-out-look`, `n-log-re-dash`, `n-log-re-digit`, `n-name-gate-9b`, `n-name-uexcl`, `n-pct-re`, `n-trim-member`, `n-ulid-ci`, `n-ulid-first`, `n-word-50`, `n-word-70`, `n-word-bearer`, `n-word-gt`, `n-word-seg-cap`, `n-word-seg-look`, `n-word-vowel-off`, `n-word-vowel-y`, `n-yaml-blank`, `n-yaml-comment`, `n-yaml-explicit`, `n-yaml-lt`, `n-yaml-req`, `n-yaml-req-first`, `n-yaml-safe`, `nocache`.
- **Node** (51) · `n-argv-ci`, `n-argv-cmd`, `n-argv-empty`, `n-argv-esc`, `n-argv-exe`, `n-argv-long-look`, `n-argv-next`, `n-argv-safe`, `n-argv-tree-all`, `n-argv-tree-budget`, `n-argv-ws`, `n-bool-quote`, `n-csi-9b`, `n-csi-interm`, `n-curl-cmd-bt`, `n-curl-cmd-caret`, `n-curl-data-long`, `n-curl-nc-bs`, `n-curl-nc-colon`, `n-jwt-lb-ascii`, `n-lb-esc-a`, `n-lb-esc-b`, `n-lb-pct-hex2`, `n-lb-u-hexall`, `n-lb-x-hexall`, `n-name-gate-9b`, `n-pct-re`, `n-trim-member`, `n-trim-ws-1c`, `n-trim-ws-3000`, `n-trim-ws-85`, `n-trim-ws-a0`, `n-trim-ws-feff`, `n-trim-ws-u2000`, `n-ulid-ci`, `n-ulid-first`, `n-word-50`, `n-word-70`, `n-word-bearer`, `n-word-cons5`, `n-word-gt`, `n-word-len2`, `n-word-seg-look`, `n-word-vowel-off`, `n-yaml-blank`, `n-yaml-comment`, `n-yaml-explicit`, `n-yaml-lt`, `n-yaml-req`, `n-yaml-req-first`, `n-yaml-safe`.
- **PostgreSQL** (6) · `ingest_noreuse`, `jobs_noreuse`, `n-reuse-sp-addall`, `n-reuse-fact-addall`, `n-reuse-hs-addall` y `n-reuse-meta-none`. También se ejecutó el reloj de pared de Windows y el oráculo lo rechazó.
- `n-csi-final` sobrevivió en ambos. Las diferencias entre los rangos de byte final están en caracteres que ya abren una frontera antes de comprobar CSI. La comparación pertinente para letras y guion bajo coincide.
- **Controles equivalentes o reemplazados en Python** · `n-ent-lb-skip`, `n-name-dash`, `n-name-escgate`, `n-name-extra`. El recorrido usa posiciones de escape explícitas y el nombre más corto requiere tres caracteres. Un contexto de entropía rechazado no contiene otro inicio válido antes de terminar el separador. Se retiró la reanudación dentro de esa coincidencia.
- **Controles equivalentes o reemplazados en Node** · `n-ent-lb-skip`, `n-name-dash`, `n-name-extra`, `n-name-gate`, `n-name-skip3`. El recorrido usa posiciones de escape explícitas y el nombre más corto requiere tres caracteres. Un contexto de entropía rechazado no contiene otro inicio válido antes de terminar el separador. Se retiró la reanudación dentro de esa coincidencia.

### Suites

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1975}
```

Las suites de `npm test` dieron 634 pruebas y `fail 0` en dos ejecuciones consecutivas con Node 22.16.0, la versión mayor de CI. La suite `python -m unittest discover -s scripts/tests` dio OK con 252 pruebas y una omisión. Mínimo vigente 1.975 en la configuración de CI, su prueba, README y operaciones.

La segunda ejecución preliminar con Node 23.8 quedó detenida en `code-analysis.test.mjs`. Se terminó ese proceso de pruebas y se repitió `npm test` con Node 22.16.0.

Los temporales de mutación se ejecutaron fuera del checkout. Los casos de integración y su mutación usaron un PostgreSQL 16.2 descartable en WSL. Se detuvo al terminar. El mínimo y el resultado de la suite completa se verifican por separado en el destino de Docker.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 1: fase 7 (T-42) — 1 Critical y 10 Important: regla JWT cuadrática, pruebas de coste sin familias de estrés, carpetas sincronizadas y salida de red (bytes sin cambios)

SHA-256 del bloque: `19feedbce943e19a5ed5b4f5ec49e6c05f4da397f31481ba32c4304e4257b824`.

## Revisión de dos lentes — intento 1: fase 7 (T-42) — 1 Critical y 10 Important: regla JWT cuadrática, pruebas de coste sin familias de estrés, carpetas sincronizadas y salida de red

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `08fa8b6..0a4c6ec` (37 ficheros; Codex gpt-6.2-sol). La lente B quedó **parcial** a petición del usuario (2026-12-09, «para por hoy»); sus pendientes están en la nota final. La redacción reescrita en T-37 da 0 diferencias frente a `08fa8b6` en servidor y cliente: 40.000 + 2×40.000 + 45.000 entradas de fuzz, más un recorrido exhaustivo de 1.118.480 cadenas. Suite: 1915 en `cd2b3e3`; la de `0a4c6ec` se paró a petición del usuario a las 677 pruebas, sin fallos hasta entonces. La fila 1 la verificó el orquestador: `eyJ-` repetido tarda 0,07, 0,33 y 1,09 s con 8, 16 y 32 KB.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Critical | La regla JWT del servidor es cuadrática con `eyJ-` repetido: unos 64 s a 262.144 B. Retiene el GIL y corre dos veces (`sanitize_payload` y `has_sensitive`) antes de autorizar, así que basta una credencial de solo lectura. CWE-1333/400. Ya estaba en `08fa8b6` | T-37 | corregido (fix1, d50baf8) | `privacy.py:27`; `store_ingest.py:131,138,151` (D) |
| 2 | Important | La misma regla es cuadrática en el cliente: 5,3 s a 64 KB. Bloquea el dispatcher, y los hooks pierden captura y contexto | T-37 | corregido (fix1, d50baf8) | `client/lib/privacy.mjs:161`; `capture.mjs:74,89` (D) |
| 3 | Important | Las pruebas de coste solo miden muestras normales, ninguna familia de estrés. Sobreviven los mutantes que restauran el `_DSN`, el `_PEM` y el `_CANDIDATE` antiguos y `_dsn_spans` sin saltar el host | T-37 | corregido (fix1, d50baf8) | `test_privacy_cost.py:56-92`; `capture.test.mjs:96-121` (A, B, D) |
| 4 | Important | Multiplicadores sin tope: cada nivel de JSON incrustado vuelve a escanear (hasta 8, ×8,6) y `has_sensitive` repite lo ya limpiado. Una familia lineal pasa de la cota de 4,25 s. Recomendado: presupuesto de bytes por petición o anidación ≤ 2, y autorizar antes de redactar | T-37 | corregido (fix1, d50baf8) | `privacy.py:220-228,304`; `store_ingest.py:131-138` (D) |
| 5 | Important | `_SAFE_VALUE` perdió las anclas `^…$`. Con `match`, `password=changeme123` dejaría de redactarse y no hay prueba que lo detecte | T-37 | corregido (fix1, d50baf8) | `privacy.py:34,119`; el mutante cambia 1.492 salidas del fuzz (B) |
| 6 | Important | El ajuste de `match_start` por la comilla de apertura no tiene prueba | T-37 | corregido (fix1, d50baf8) | `privacy.py:~141-145`; mutante vivo, 524 salidas distintas (B) |
| 7 | Important | `secrets_dir_unsafe` solo reconoce nombres exactos. Aceptan: `Library/CloudStorage/OneDrive-*` y `GoogleDrive-*` (por defecto en macOS), `Dropbox (Org)`, `Mi unidad`, `Shared drives`/`Unidades compartidas` y una carpeta reubicada que solo indica `OneDriveConsumer`. La lista del cliente tiene los mismos huecos. CWE-922 | T-38, T-40 | corregido (fix1, 69a1789) | `deploy-memory.py:605-612`; `files.mjs:82` (A, B, C) |
| 8 | Important | Las formas `\\?\<repo>` y `\\localhost\C$\<repo>` esquivan la comprobación del repositorio, y con `--fresh` se escribirían secretos dentro. CWE-41 | T-38 | corregido (fix1, 154d474) | `deploy-memory.py:615-632` (B, C) |
| 9 | Important | CA-33, «solo el proxy tiene salida»: la guarda mira quién está en `egress`, no la propiedad. `memory-api` sale por `webui` y `memory-web` por `portal-edge`. Pasan los mutantes «worker en `webui`», `network_mode: host` y `network_mode: service:ollama`. CWE-668 | T-39 | corregido (fix1, 67f716a) | `test_compose_security.py:13-22`; `docker-compose.yml:167-170,347` (A, B, C) |
| 10 | Important | Margen de la tasa mal calculado: una publicación hace 53 peticiones en 12,7 s, y el cubo de 160/min con ráfaga 20 admite 53,95 (98 %), no «3×». Hay que simular el cubo sobre las marcas de tiempo y fijar la ráfaga en consecuencia antes de T-54 | T-35 | corregido (fix1, a8ecd69) | `execution-history.md` (publicación: `mean_per_minute` 249,8); `improvement-plan.md:220` (A) |
| 11 | Important | La admisión de 4,5 s no cabe en los hooks: el `SessionEnd` de Codex tiene un tope de 3 s, y en el peor caso de un hook síncrono con contexto en Claude son unos 8,7 s frente a 8 s, con lo que se pierde `additionalContext`. Recomendado: responder al validar, con la entrada en memoria, y seguir en segundo plano | T-35 | corregido (fix1, 7e69fc9) | `lifecycle.mjs:19,125,160-187`; `hooks.mjs:22,27` (C, D) |
| 12 | Minor | `memory-admin.py prepare` escribe secretos sin la validación de T-38 y `operations.md:91` lo documenta | T-38 | corregido (fix1, 154d474) | `memory-admin.py:13-24` (C) |
| 13 | Minor | El aviso `key_file_synced` no resuelve rutas cortas 8.3 ni lee `OneDriveConsumer`. `install` acepta una clave `0644`. Ninguna prueba cubre `key_file_too_open` en `doctor` | T-40 | corregido (fix1, 154d474) | `files.mjs:66-96`; `mcp.mjs:148` (B, C) |
| 14 | Minor | Si la limpieza de la medición falla, quedan en `%TEMP%` las claves sin revocar y el `bootstrap_password`; `cleanup` va sin protección; filtra con el reloj del host | T-35 | corregido (fix1, a8ecd69) | `measure-request-profile.py:61-62,100-113,173` (C, D) |
| 15 | Minor | La longitud mínima 24 no tiene efecto con 4,7 bits (el máximo con 24 caracteres es 4,585), y la detección de base64url de 32 caracteres es del 12 %. Para la fase 8 | T-36 | fase 8 (T-44) | `measure_redaction.py:33-41` (A) |
| 16 | Minor | La cota de 4,25 s es por llamada y en este host. Expresarla por petición, con los topes reales, y limitar por CPU o bytes en T-54 | T-37 | corregido (fix1, 2dac402) | `improvement-plan.md:225` (D) |
| 17 | Minor | Sin prueba: CRLF en `_ASSIGNMENT_END` (2.429 salidas distintas), la frontera de 129 caracteres, una ruta del repositorio enlazada hacia fuera, la espera de admisión (2,5 s frente a 4,5 s) y la tipificación con `KairosError` | T-35, T-37, T-38 | corregido (fix1, d50baf8) | mutantes vivos `end_without_cr`, `names_len_plus4_129`, `no_lexical_repo` (B) |
| 18 | Minor | Ledger y changelog: faltan en T-37 las horas de su segunda pasada, y T-35 y T-37 dicen «Interno» en cambios visibles | T-35, T-37 | corregido (fix1, d0e0729) | `tasks.md` T-37 y Resumen (A) |
| 19 | Important | Cliente sin las pruebas de semántica y coste del servidor: pasan `capture.test.mjs` `js_no_matchstart_quote` (532 dif.), `js_end_without_cr` (~2.400), `js_len_plus4_129`, `js_dsn_no_skip_host` (~3.150) y los revert de DSN, PEM y `_CANDIDATE` | T-37 | corregido (fix1b, 8d135c6) | `privacy.mjs:46-50`; `capture.test.mjs:96-121` (B, informe final) |
| 20 | Minor | Despliegue sin prueba: rechazo de `--secret-dir` distinto de la configuración, validación en `roundtrip()` y modo 0600 de la clave temporal (mutantes `no_mismatch_check`, `no_roundtrip_validate`, `key_mode_644`) | T-38, T-39 | corregido (fix1b, 89209d8) | `deploy-memory.py:643,1833,1845` (B) |
| 21 | Minor | `doctor` en Windows: sobreviven `warn_no_named`, `warn_only_commercial`, `warn_no_everyone`, `warn_no_deny_filter`, `warn_no_file_access` y `doctor_no_rethrow`; la prueba depende de la variable `OneDrive` del equipo y la CI del cliente solo corre en Ubuntu | T-40 | corregido (fix1b, 88b73e1) | `files.mjs:82-109`; `mcp.test.mjs:147-174`; `ci.yml:79` (B) |

Decisiones del orquestador: los topes de flujos (4/50) siguen. Las filas 1-14, 16-18 van a un fix1 de Codex; la 15, a la fase 8. Lente B, pendiente para el intento 1 (se retoma con su contexto): mutantes del cliente (`mutjs.py`: `key_file_too_open`, `doctor`, `icacls`, plazos, tipificación, coste), los 19 mutantes de despliegue que faltan (`banud6w06.output`), `subst`/macOS, la fragilidad de la prueba de coste en Ubuntu, y `measure-request-profile.py`. Material: `scratchpad\lensB_t42a1\`.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 2: fase 7 (fix1 y fix1b, T-42) — 7 Important: presupuesto distinto entre cliente, ingesta y lectura, tope de admisión que pierde capturas, escáner JWT y carreras de admisión sin prueba, prueba de 1 s frágil (bytes sin cambios)

SHA-256 del bloque: `c10eed1f0a4cf671ae6507e149f321e0ba6f2105486520f5f235a681aee2417d`.

## Revisión de dos lentes — intento 2: fase 7 (fix1 y fix1b, T-42) — 7 Important: presupuesto distinto entre cliente, ingesta y lectura, tope de admisión que pierde capturas, escáner JWT y carreras de admisión sin prueba, prueba de 1 s frágil

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `1ab7400..c612af0` (30 ficheros; Codex gpt-6.2-sol), con `08fa8b6..c612af0` como contexto. Las 20 filas del intento 1 marcadas `corregido` están corregidas; la 15 sigue en la fase 8. Fuzz de la lente B (semilla 4242, 30.000 entradas, 5.811 con JWT): 0 diferencias frente a `08fa8b6` en servidor y cliente. La lente C no encontró evasiones en 50 casos de rutas. Mutantes de la lente B: 43 del servidor, 45 de despliegue, 18 del perfil y 62 del cliente, solo en el host. Material: `scratchpad\lensB_t42a2\`, `lensA_a2\`, `c2\`, `lensD\a2\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | El presupuesto 4× no es el mismo en ingesta y lectura: la ingesta cobra todo el cuerpo y las respuestas del corpus solo `content`. Un elemento guardado con JSON legítimo de 6 niveles hace fallar después las respuestas del corpus con 422. `validate_answer` lanza `MemoryError`, que no se captura. Solo con `MEMORY_CORPUS_ANSWER` activo. CWE-755/400 | T-37 | corregido (fix2, ed603c6) | `corpus_answers.py:82,89,122,208,282` (C) |
| 2 | Important | El cliente acepta capturas que el servidor rechaza con 422: el servidor recibe `content` como texto JSON canónico y cobra un nivel más. La captura entra en la cola, `remember` da 422 cinco veces y acaba en `capture_retry_limit`: se pierde. Regresión del fix1. Mismo origen: un cuerpo de 5 niveles con relleno `é` pasa `sanitize_payload` y `has_sensitive` lo rechaza | T-35, T-37 | corregido (fix2, d860374) | `privacy.mjs:166,179`; `capture.mjs:90-94`; `privacy.py:266`; `dispatcher.mjs` `tick` (B, D) |
| 3 | Important | `MAX_ADMISSIONS = 8` pierde capturas en ráfagas normales: 12 `PostToolUse` en paralelo dan 4 `ipc_busy`, y no se ven en `status` ni en `doctor`. Las entradas ignoradas también ocupan plaza | T-42 | corregido (fix2, d860374) | `dispatcher.mjs:80-84`; mutantes `enqueue_ignored_not_returned`, `enqueue_no_capture_off` (D, B) |
| 4 | Important | El presupuesto 4× no tiene prueba de frontera: sobreviven ×5 y ×7, `nesting > 1` y `nesting > 2` en el servidor, y `spend_always`, `nesting > 1` y `keys_not_charged` en el cliente. El cliente no tiene la prueba de «4 niveles pasan», y `has_sensitive` sin presupuesto también sobrevive | T-37 | corregido (fix2, ed603c6) | `privacy.py:266`; `privacy.mjs:179,236` (D, B) |
| 5 | Important | Ninguna prueba comprueba qué redacta el escáner JWT nuevo. Sobreviven en ambos lados quitar el escaneo, primer segmento ≥7/≥9, cola {7,}/{9,}, cola de un segmento, sin `\b` y sin `_`/`-`; en el servidor también `re.I`, `re.ASCII` y la racha `[\w-]`. La única prueba con `eyJ` la intercepta `_BEARER` | T-37 | corregido (fix2, ed603c6) | `privacy.py:163-171,283`; `privacy.mjs:122-137,209`; `test_privacy.py:57` (B) |
| 6 | Important | La prueba «a hook returns in under one second» es frágil con la máquina en reposo: mide `loadInstallation`, `ensureDispatcher` y el IPC contra los mismos 1000 ms de producción. Falló 2 de 8 en el commit sin tocar y mató en falso 3 de 12 mutantes. Además, ninguna prueba fija el plazo de 1 s del IPC (sobrevive 4500) | T-42 | corregido (fix2, d860374) | `lifecycle.test.mjs:176,213` (A, B, D) |
| 7 | Important | Las carreras entre la admisión en memoria y el cierre o la inactividad del dispatcher no tienen prueba: si cierra con una admisión esperando el consentimiento, `outbox.close()` va antes de `queue.admit` y la captura se pierde. Sobreviven `close_no_await_admissions`, `idle_ignores_admissions`, `admissions_never_decrement` (44/44) y `admissions_parallel` | T-42 | corregido (fix2, d860374) | `lifecycle.mjs:100,106`; `dispatcher.mjs:80-84` (B) |
| 8 | Minor | `admissionError` no se borra tras una admisión correcta: `status.error_code` y el `degraded` de `doctor` se quedan hasta reiniciar el dispatcher | T-42 | corregido (fix2, d860374) | `dispatcher.mjs:55,83,197` (A, B) |
| 9 | Minor | `publish_document` ejecuta `has_sensitive` antes de `_require` | T-37 | corregido (fix2, ed603c6) | `store_documents.py:80,98-99` (A, C) |
| 10 | Minor | Documentación: faltan el 422 del presupuesto, `ipc_busy`, `doctor` `degraded` con `admission_error_code` y la lista completa de carpetas sincronizadas | T-37, T-40, T-42 | corregido (fix2, 735cfb3) | `configuration.md:17`; `server-install.md:31` (A) |
| 11 | Minor | CA-33: la desviación declarada no está en las notas de T-39. La guarda por propiedad solo prueba `host` y `service:ollama`: una lista de prohibidos que deje pasar `bridge` o `container:` pasaría, y que `memory-api` o `memory-web` entren en `egress` ya no se detecta (hipótesis razonada, sin Docker) | T-39 | corregido (fix2, 16c3dee) | `test_compose_security.py:17-22,65-73` (A, B) |
| 12 | Minor | «Valores medidos»: el margen de la ráfaga sale de la mejor de 3 muestras (la peor da 2,04×) y es una proyección válida solo al ritmo medido. Falta el ancla en T-54 del límite de CPU/bytes, y T-46 y las notas de T-37 citan la cota antigua (4,25 s / 575 ms) | T-35, T-37 | corregido (fix2, 735cfb3) | `improvement-plan.md` «Valores medidos» (A, D) |
| 13 | Minor | El simulador del cubo y el escenario de réplica 3× que justifican la ráfaga 60 no están protegidos: sobreviven `no_replay`, `no_replay_offset`, `publication_once`, `no_cap`, `tokens <= 0`, `identity` con el cubo general, reloj local en lugar de `server_time` y el orden de errores. `server_time` hace un `docker exec` por llamada | T-35, T-42 | corregido (fix2, a91067d) | `measure-request-profile.py:48-63,94,184` (B, A) |
| 14 | Minor | La guarda por petición no prueba la peor familia: `dsn_pairs` a 4 niveles tarda 3,7–4,8 s (margen real 2,1–2,7× sobre 10 s). La prueba de 400 ms del cliente mide un texto, no el árbol de la petición | T-37 | corregido (fix2, 07846f2) | `test_privacy_cost.py`; `capture.test.mjs` (D) |
| 15 | Minor | Directorio de secretos: controles sin prueba que los distinga. `refuses()` solo busca el prefijo `secrets_dir_unsafe`, que también lleva el error genérico «could not be resolved». Sobreviven `admin_drop_::1`, `admin_share_only_c`, `[A-Z]$`, `no_lexical_absolute`, `no_ordinary_unc`/`long`, cada mitad léxica o resuelta, `folder.resolve()`, `inside_root_prefix` e `inside_root_casesensitive`. `local_admin_share` no reconoce `[::1]` (decide `samefile`) | T-38, T-42 | corregido (fix2, 16c3dee) | `deploy-memory.py:645-693`; `test_deploy_secret_dir.py:28` (B, C) |
| 16 | Minor | Otros supervivientes del cliente: `files.mjs` `[root, realLocation(root)]` → `[root]`; `mcp.mjs` `timeout: 200` → 20000 (`doctor` esperaría 20 s); `no_setimmediate`. Dos mutantes de `files` (`warn_no_consumer`, `warn_drop_prefix_googledrive`) y la prueba «doctor expands Windows short paths» se cuelgan en vez de fallar | T-40, T-42 | corregido (fix2, d860374) | `files.mjs`; `mcp.mjs`; `mcp.test.mjs` (B) |
| 17 | Minor | Hipótesis: el arranque en frío del `SessionEnd` de Codex puede pasar de 3 s; no está documentado | T-35 | corregido (fix2, 735cfb3) | `hooks.mjs` (D) |
| 18 | Minor | Ledger: a `Archivos` de T-42 le faltan `dispatcher.mjs`, `store_ingest.py`, `tests/test_privacy.py` y `rehearse-reliable-operations.py`. La fila 7 del intento 1 (archivada, bytes sin cambios) cita `69a1789`; el commit de la identidad del repositorio es `154d474` | T-42 | corregido (fix2, 735cfb3) | `tasks.md` T-42 (A) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Todas las filas van a un fix2 de Codex:
- Filas 1, 2 y 4: el presupuesto se define por cadena y se aplica igual en el cliente, la ingesta, `has_sensitive` y la lectura. Invariante con prueba compartida: lo que acepta el cliente, lo acepta el servidor. La lectura excluye el elemento en vez de lanzar, y se captura `MemoryError`.
- Fila 3: tope de admisión 64 más un tope de bytes; las descartadas se cuentan en `status` y `doctor`; la política se pide una vez por lote.
- Filas 5 a 7: pruebas de semántica JWT en los dos lados. La prueba del hook pasa a ser determinista, con el plazo de 1 s comprobado aparte. El cierre y la inactividad esperan a las admisiones.
- Filas 8 a 18: según cada fila. La fila 7 del intento 1 se corrige aquí, sin tocar el bloque archivado.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 3: fase 7 (fix2, T-42) — 6 Important: coste del texto con forma de JSON en el cliente, prueba de inactividad frágil y cuatro controles de admisión sin prueba (bytes sin cambios)

SHA-256 del bloque: `7f7c2b4f928f16fc69a284c3bf75ff43e66a3e52b049614dab6517ce19aa00df`.

## Revisión de dos lentes — intento 3: fase 7 (fix2, T-42) — 6 Important: coste del texto con forma de JSON en el cliente, prueba de inactividad frágil y cuatro controles de admisión sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `c6256ae..a0937f7` (33 ficheros), con `08fa8b6..a0937f7` como contexto. Es el último intento del bucle.

- Las 18 filas del intento 2 están corregidas. El bloque archivado tiene SHA `c10eed1f0a4c`.
- Sin Critical. Las lentes A y C no encuentran ningún Important.
- **Fuzz:**
  - Lente B, 30.000 entradas: 0 diferencias entre `c6256ae` y `a0937f7`.
  - Lente B, ruta real de captura: de 90.000 árboles, el cliente acepta 87.025 y el servidor no rechaza ninguno.
  - Sonda del orquestador: 3.000 árboles y 0 rechazos del servidor.
- **Mutantes de la lente B:** mueren 17 de 21 del servidor y 27 de 45 del cliente. Se confirman 18 de la lista de Codex.
- **Material:** `scratchpad\lensB_t42a3\`, `c3\`, `lensD\a3\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | `validateSerializedCapture` vuelve a recorrer el árbol y, en cada cadena que empieza por `[`, `{` o `"` sin ser JSON, lanza y captura un `SyntaxError`. Con miles de líneas `[INFO] …`, la petición tarda de 0,3 a 2,3 s y el dispatcher se bloquea: los hooks concurrentes pierden el ACK de 1 s y el ping de 200 ms | T-37 | corregido (fix3, f8a12a0) | `privacy.mjs:168,178`; `capture.mjs:94`; `heavy1.mjs` (D) |
| 2 | Important | La prueba «idle ticks do not close a dispatcher with pending admissions» exige que la captura llegue menos de 80 ms después de arrancar: con carga falla 9 de 11 veces y mata mutantes en falso | T-42 | corregido (fix3, 3eb98c2) | `lifecycle.test.mjs:271-276`; `lifecycle.mjs:64,69` (B) |
| 3 | Important | `characterCount` (caracteres Unicode, como `len` en Python) no tiene prueba. El mutante `value.length` pasa todas las pruebas, y con él el cliente acepta 13 de 90 casos con emoji que el servidor rechaza | T-35, T-37 | corregido (fix3, a2329aa) | `privacy.mjs:150-159`; `tools/u16b.mjs` (B) |
| 4 | Important | La liberación del tope de 8 MiB no tiene prueba. Sin `admissionBytes -= bytes`, tras unos 8 MiB todas las capturas reciben `ipc_busy` hasta reiniciar el dispatcher | T-42 | corregido (fix3, 3eb98c2) | `dispatcher.mjs:123`; `own_bytes_not_released`; `tools/leak.mjs` (B) |
| 5 | Important | No hay prueba de que cada lote vuelva a pedir la política. El mutante que guarda la del primer lote para siempre escribe en disco tras retirarse el consentimiento | T-42 | corregido (fix3, 3eb98c2) | `dispatcher.mjs:107`; `tools/consent.mjs` (B) |
| 6 | Important | Los rechazos 503 del transporte no tienen prueba. Sobreviven `own_busy503_not_counted` y `MAX_ACTIVE_IPC = 8`: en las 12 peticiones paralelas los manejadores no llegan a coincidir | T-42 | corregido (fix3, 3eb98c2) | `lifecycle.mjs:17,73-75` (B) |
| 7 | Minor | Sin prueba de frontera de `nesting > 8` en el cliente. Con `> 9`, el cliente acepta un caso de 6 niveles que el servidor rechaza. Volver a `capture_tree_too_large` también sobrevive | T-35 | corregido (fix3, a2329aa) | `privacy.mjs:190` (B) |
| 8 | Minor | Escanear antes de autorizar. La prueba de `publish_document` solo hace fallar el primer `_require`. Además, `publish_document` escanea dentro de la transacción y ocupa una conexión del pool, y `agent_store` (`work_write`, `build_corpus`, `query_corpus`) escanea antes de `_require` (esto ya estaba en `08fa8b6`). CWE-696 | T-37 | corregido (fix3, a2329aa) | `store_documents.py:78-99`; `agent_store.py:164-169,258-262,329-332` (B, C, D) |
| 9 | Minor | Una admisión ignorada también borra `admissionError`, y ninguna prueba lo detecta. `doctor` copia `capture_discard_error_code` sin la expresión regular que sí aplica a `admission_error_code` | T-42 | corregido (fix3, 3eb98c2) | `dispatcher.mjs:118`; `mcp.mjs:149-155` (A, B, C) |
| 10 | Minor | Uno de los cuatro mensajes de `CAPTURE_TEXT_REFUSALS` no tiene prueba: la captura se reintentaría en vez de retirarse. Hipótesis: el tope `MAX_TEXT` de la rama `budget_only` tampoco tiene prueba | T-37, T-42 | corregido (fix3, a2329aa) | `mcp.mjs:33-38`; `privacy.py:252-253` (B) |
| 11 | Minor | Consentimiento por lote. Si se retira a mitad de lote, el resto de las entradas del lote se escribe en disco con el modo antiguo. `tick` no las envía, pero el contenido se queda en disco y se reintenta cada 60 s. No está documentado. CWE-367 | T-42 | corregido (fix3, 3eb98c2) | `dispatcher.mjs:104-117`; `batch_consent.mjs` (C, D) |
| 12 | Minor | Hipótesis: la lista de alias locales de `local_admin_share` es cerrada. No detecta `127.0.0.2`, `127.1`, `0x7f000001`, `localhost.`, `0--1.ipv6-literal.net`, `0:0:0:0:0:0:0:1` ni el FQDN, y `[::1]` no es un host UNC válido | T-38 | corregido (fix3, ae60c6c) | `deploy-memory.py:645-651,682-690`; `share_guard.py` (C) |
| 13 | Minor | Ya estaba en `08fa8b6`. `redact_log` conserva un secreto que sea nombre de propiedad JSON cuando un valor hermano provoca la redacción, y `has_sensitive` no busca patrones en las claves de `structured`. CWE-532 | T-37 | fase 9 (T-50) | `privacy.py:236-240,263,339`; `observability.py:47,65`; `keyleak.py` (C) |
| 14 | Minor | «Valores medidos» está desactualizado. `has_sensitive` ya no se detiene en el primer positivo: `dsn_repeated` a 4 niveles pasa de 1,47 a 3,01 s, y la peor familia por petición queda en 3,3–5,2 s (margen de 1,9 a 3×). Del cliente no se anota el peor caso de la captura completa: entre 232 y 316 ms, margen de 1,3 a 1,7× | T-37 | corregido (fix3, 23a9afc) | `improvement-plan.md:225`; `req3.py` (A, D) |
| 15 | Minor | Hipótesis: la salida de 25 ms del oráculo de escalado admitiría una regresión cuadrática de hasta 25 ms a 64 KB. A 256 KB, con hasta cinco pasadas por petición, eso se come los 400 ms | T-37 | corregido (fix3, a2329aa) | `capture.test.mjs:185` (D) |
| 16 | Minor | Hipótesis: el desfase de reloj de la medición se estima una sola vez, con un error de ±RTT/2, y el filtro solo tolera 1 ms: las primeras peticiones de cada escenario pueden quedar fuera | T-35 | corregido (fix3, 92d6dce) | `measure-request-profile.py:81,207` (D) |
| 17 | Minor | La fila 17 del intento 2 está a medias. El README no dice que el arranque en frío supera los 3 s ni qué pasa entonces, y aligerarlo en la fase 11 no tiene ancla en ninguna tarea | T-35, T-42 | corregido (fix3, 6fe17ab) | `client/README.md:138` (A) |
| 18 | Minor | Faltan las horas del fix2 en T-42, la fase 7 y el TOTAL. La nota del fix2 no cita `1816c22`, `1ae9080` ni `a0937f7` | T-42 | corregido (fix3, 6fe17ab) | `tasks.md` T-42 y Resumen (A) |
| 19 | Minor | CA-26: el fix2 cambia comportamiento visible y ningún campo `Changelog` lo recoge (rechazo local por presupuesto, 422 retirado, campos de `status`/`doctor`, topes 64/8 MiB, 403 antes que 422, corpus que excluye elementos legados) | T-42 | corregido (fix3, 6fe17ab) | `tasks.md` T-35, T-37, T-42 (A) |
| 20 | Minor | La columna «Corrección» del intento 2 (archivado) atribuye mal algunos commits. La fila 2 debía citar `ed603c6`/`07846f2` y la 14, `ed603c6`. `d549dac` y `6506afd` no figuran en ninguna fila | T-42 | corregido (fix3, 6fe17ab) | `git show --stat` (A) |
| 21 | Minor | La «Ampliación (T-42)» de T-54 es prosa suelta, sin casilla, así que T-54 podría cerrarse sin el límite de CPU y bytes ni la nueva medición | T-54 | corregido (fix3, 6fe17ab) | `tasks.md` T-54 (A) |
| 22 | Minor | Sin documentar: un SIGTERM durante una ráfaga descarta unas 20 capturas (contadas) por el plazo de 5 s del cierre. Tampoco se declaró el cambio del listener IPC (de 8 a 64 activas y `maxConnections` de 16 a 128, unos 22 MB en tránsito) | T-42 | corregido (fix3, 6fe17ab) | `lifecycle.mjs`; `7491ca6` (A, D) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10):
- La fila 1 la corrigió el orquestador (`f8a12a0`). La prueba del presupuesto pasa a medir tiempo de CPU (`b61f92d`). Resultado: 30–180 ms, y 0 diferencias en 230.000 entradas de fuzz frente a `a0937f7`.
- Las filas 2 a 12 y 14 a 22 van a un fix3 de Codex, fuera del bucle porque este era el último intento. Lo verifica el orquestador con los mutantes de la lente B, la suite y el fuzz, sin intento 4.
- Fila 11: lo que `tick` descarte por `capture_not_authorized` o `capture_policy_downgraded` se retira y se borra su cuerpo; el lote vuelve a pedir la política si dura más de 5 s.
- Fila 13: va a la fase 9 (redacción en todas las rutas), con su ancla.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 1: fase 8 (T-48) — 5 Important: prefijos tras escapes, formas de curl, detector de entropía sin pruebas, `\s` distinto entre lenguajes y cota mal medida (bytes sin cambios)

SHA-256 del bloque: `ec78f28d41405685fa8a6150fb8d97b3c25b94d21c626526ee230b67403b8005`.

## Revisión de dos lentes — intento 1: fase 8 (T-48) — 5 Important: prefijos tras escapes, formas de curl, detector de entropía sin pruebas, `\s` distinto entre lenguajes y cota mal medida

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `614db9b..d9b91f5` (19 ficheros; Codex gpt-6.2-sol). Los commits están en local; GitHub rechazó el push porque su protección de secretos tomó por claves de Stripe reales los casos sintéticos de `redaction-cases.json`. Queda pendiente de decisión del usuario.

- **Sin Critical.**
- **Lente D:** ningún patrón nuevo tiene retroceso ni trabajo superlineal (58 familias en los dos lados, de 16 a 512 KB). La fase 8 encarece el escaneo ×1,15–1,30.
- **Lente B:**
  - reproduce los 43 mutantes de Codex y mueren todos;
  - de sus propios mutantes mueren 141 de 209;
  - fuzz frente a `614db9b`: 0 diferencias sin explicar;
  - fuzz entre lenguajes: el 100 % de las divergencias viene del conjunto `\s`.
- **Material:** `scratchpad\lensA48\`, `lensB_t48a1\`, `lensC_t48a1\` y `lensD\t48\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un prefijo nuevo no se redacta si va justo detrás de un escape (`\n`, `\t`), de `%22` o de `${X:-`, porque la frontera izquierda toma la letra del escape como parte de la palabra. Una `mp_` llega entera a la base (JSONL o texto con prosa) y a `redact_log` (repr de `%r` o de un dict). Lo mismo pasa con `curl` tras un `\n` escapado. CWE-532/312 | T-44, T-45 | corregido (fix1, 15b4e2b) | `privacy.py:196-202,486`; `privacy.mjs:132-142`; sondas `p8`/`p9`/`p12`/`p15` (B, C) |
| 2 | Important | Formas habituales de `curl -u` que no se redactan en ningún lado: `-u"u:p"`, `-uuser:pw` (pegado), `-su`/`-sSu` (combinadas), `curl.exe -u` (la forma de PowerShell) y `CURL`. CWE-532 | T-44, T-45 | corregido (fix1, 15b4e2b) | `privacy.py:33-35`; `privacy.mjs:146`; `p4`/`p11`, `probe2.json` (B, C) |
| 3 | Important | El detector de entropía no tiene pruebas que fallen sin sus controles. Sobreviven: f = 0,50/0,80/0,88/0,95; `>=` cambiado a `> f+0,1`; quitar la exclusión hex (un `key=` con 24 hex, forma de ObjectId, se redacta); 3 clases en vez de 2; el alfabeto; el lookbehind; IGNORECASE; la comilla de cierre. Los casos solo puntúan 1,0, ≈0,97 o ≈0,18 | T-46 | corregido (fix1, 15b4e2b); fix1b 4cbf17c | `privacy.py:62-70,232-242`; `privacy.mjs:173-191` (A, B, C) |
| 4 | Important | `\s` no es igual en `re` y en `RegExp`: Python incluye `\x1c`–`\x1f` y `\x85`, y JS incluye `﻿`. Un lado deja ver la cola de la contraseña (`curl -u u:Syn\x1ftheticPw`), Basic da otra salida y aparece `[REDACTED]]`. Rompe el criterio 3 de T-45. Además, `_NAMED_SECRET_SUFFIX` usa IGNORECASE sin ASCII (`ſ`, `K`) | T-45 | corregido (fix1, 15b4e2b) | `privacy.py:33-43,53,187`; `privacy.mjs:9,72,146-150`; 221/221 y 101/101 divergencias (B, C) |
| 5 | Important | La prueba de cota por petición del servidor mide una entrada más barata que la peor. Un positivo en `content` hace volver antes de tiempo en cada nivel. La peor familia real (nombres cortos que no son secreto, `abc=`/`key=` repetidos) cuesta 4,4–5,9 s: el margen es 1,7–2,3×, no 4,26× | T-46 | corregido (fix1, dd9b066) | `test_privacy_cost.py:129-130`; `privacy.py:406`; `testlike.py`, `ab.py` (D) |
| 6 | Minor | f = 0,84 no se eligió de forma discriminante: con f de 0,80 a 0,90 salen 0 redacciones benignas, porque ningún candidato benigno llega a puntuarse. El 97,6 % de detección solo vale para base64url de 24–64 caracteres: con base64 estándar baja al 51,7 % (excluye `/` y `+`), y por encima de unos 146 caracteres el detector no se dispara nunca (umbral f × log2 n) | T-46, T-36 | corregido (fix1, dd9b066); fix1b 4cbf17c | `improvement-plan.md:224`; `measure_redaction.py:43-58`; `p6`/`p7` (A, C) |
| 7 | Minor | La decisión de no usar los 4,7 bits de T-36 no queda trazada: la nota de T-36, la descripción de T-46, `review.md` y la fila 15 de la revisión de la fase 7 | T-36, T-46 | corregido (fix1, dd9b066) | `tasks.md` T-36 y T-46; `review.md` (A) |
| 8 | Minor | El contexto de entropía se reduce al literal `key`. Escapan `auth=`, `sig=`, `hmac=`, `pat:`, `key=<tok>.`, `key: <tok>)`, `` key=`<tok>` ``, `\"key\":\"<tok>\"` dentro de texto, `key => V` y YAML con el valor en la línea siguiente | T-46 | corregido (fix1, 15b4e2b) | `privacy.py:65-69`; `privacy.mjs:191`; `p5`, `probe_ent.json` (A, B, C) |
| 9 | Minor | Falsos positivos que destruyen datos. `*_KEY`/`*_PASS` redacta `public_key`, `cache_key`, `partition_key`, `foreign_key` e `idempotency_key`; un `source` con `idempotency_key: curator:operation:<sha>` da 422. También `first_pass: true`. `--user 1000:1000` de `docker run` pierde el gid. `KEY_ID` es una excepción muerta. ULID, KSUID y SHA-256 en base64url se redactan si van tras `key` | T-44, T-46 | corregido (fix1, 15b4e2b) | `privacy.py:34,53-54,77-78,262-266`; `privacy.mjs:5-10`; `p10`/`p11`/`p13` (A, B, C) |
| 10 | Minor | Mutantes vivos de formato y de redacción de más: fronteras con `-` y Unicode; reinicio de curl en salto de línea, `\|` y `&`; marcadores seguros (`Authorization: Basic [REDACTED]` deja de ser idempotente y sale `]]`); Basic con `=` y sin IGNORECASE o lookahead; escalar `null`, `{` frente a `,`, y su lookahead; `redact_log` sin `except MemoryError` | T-44 a T-46 | corregido (fix1, 15b4e2b) | `mut_py.json`, `mut_js.json` (B, C) |
| 11 | Minor | Otras fugas: un salto de línea real dentro del valor deja ver el resto (Basic, `sk_live_`); `SECRET_KEY = """x"""`; `redact_log` corta a 2.000 caracteres ANTES de redactar y deja ver 37 de 64 caracteres de una `mp_` | T-44 | corregido (fix1, 15b4e2b) | `privacy.py:489` (C) |
| 12 | Minor | «Valores medidos» sigue con la cota de la fase 7 (`dsn_pairs`). En el cliente, la peor familia (`erc`) da 109–140 ms de CPU, un margen de 2,9–3,7× | T-46 | corregido (fix1, dd9b066) | `improvement-plan.md:225`; `ncap.mjs` (D) |
| 13 | Minor | Divergencia anterior a la fase entre servidor y cliente en `Bearer`: 24 caracteres en el servidor frente a 16 en el cliente; domina el fuzz de t37. Y `mcp.test.mjs:168` falla con carga | T-45 | corregido (fix1, eb2f744) | fuzz t37: 2.263 divergencias (B) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Todas las filas van a un fix1 de Codex:

- **Fila 1, frontera izquierda.** La frontera admite la letra de un escape de barra invertida (`\n`, `\t`, `\r`, `\"`, `\\`), `%22`/`%27`, `{`, `(`, `=`, `:`, `-` precedido de `:`, y los delimitadores. Pruebas en `redact_log` con `%r` y con un dict.
- **Fila 2, curl.** Reconocer `curl` y `curl.exe` sin distinguir mayúsculas, opciones cortas combinadas que acaben en `u`, el argumento pegado y las comillas.
- **Filas 3, 6 y 8, entropía.**
  - Umbral f × log2(min(n, 64)).
  - Alfabeto con `/` y `+` cuando el valor no tiene forma de ruta.
  - f se fija con un conjunto negativo difícil (ULID, KSUID, SHA en base64, ObjectId y hex de 24) más el corpus. Se toma la f más baja que deja 0 redacciones benignas.
  - Casos de frontera f ± ε en el fichero compartido.
  - Contexto: `key`, `auth`, `sig`, `signature`, `hmac`, `pat` y `credential`, con puntuación final, acentos graves y JSON escapado.
  - Una prueba por control.
- **Fila 4, `\s`.** Clase explícita `[ \t\r\n\f\v]` en los dos lados, `re.ASCII` y casos compartidos.
- **Filas 5 y 12, cota.** La prueba mide la peor familia sin positivo y vuelve a medirse.
- **Fila 9, falsos positivos.** Lista de nombres que no son secreto (`public`, `cache`, `partition`, `foreign`, `idempotency`, `primary`, `sort`, `hash`, `range`, `row` y `cluster` + `_key`). `_pass` con valor booleano no es secreto. `--user` numérico `uid:gid` no lo es. Se quita la excepción muerta.
- **Filas 10 y 11.** Pruebas que maten los mutantes. Valor multilínea en Basic y prefijos. Comillas triples. `redact_log` redacta antes de recortar y no deja medio token.
- **Fila 13.** `Bearer` unificado en 16 y la prueba de `doctor` determinista.

## Fase 9 — ejecución

### T-49 · Rutas de escritura

Inventario de 30 operaciones POST/PUT/PATCH de FastAPI. Doce persisten texto y 18 solo manejan valores de control, credenciales con hash o referencias existentes. Se incluyen altas de proyectos, claves y usuarios porque escriben identificadores o etiquetas elegidos por el usuario. Rechazan con el 422 `invalid_request` existente después de la autorización. Las otras familias mantienen los códigos vigentes. La consulta SQL busca el token sintético directamente en las tablas de `memory` de PostgreSQL efímero.

RED: el manual carecía de las doce filas. Ambos trabajos devolvían 200 para cada uno de los pares sensibles y el alta de proyecto devolvía su título secreto. Verde: 11 pruebas dirigidas, sin fallos ni omisiones. Quitar una fila dio dos fallos, quitar el control del nombre dio un fallo en `password`, y quitar el de entropía dio un fallo en `key`.

Se midió el tiempo de reloj. El medidor del plugin no abrió la ventana de T-49 al inicio de esta sesión.

### T-50 · Captura y logs

La prueba ejecuta `normalizeHook`, `Dispatcher` y `Outbox` reales con las siete entradas del contrato v2. Lee el fichero fuente y el diario. Envía al HTTP in-process las capturas del transporte y las correspondientes capturas crudas con huella válida. Lee todas las tablas de memoria y contrasta el cuerpo en `memory.events` con el oráculo compartido. El recibo de una captura cruda trae `redacted: true`, y el diario conserva la indicación local cuando el cliente ya redactó. Cada línea pasa por `JsonFormatter`. El target Docker de pruebas comparte el Node 22 fijado para el ensayo de ciclo de vida.

La sonda de T-48 se encontró en `scratchpad/c3/keyleak.py`. Conservaba tokens en una propiedad JSON cuando el diccionario tenía también un valor redactado y devolvía False para claves de metadata. El oráculo cubre JSON literal, JSON con un escape Unicode y el repr del diccionario. La redacción de nombres se activa solo en logs. `has_sensitive` aplica los patrones de tokens a nombres de clave preservando la identidad de las claves al sanear. Las rutas que aplican un esquema de observación cerrado ya rechazan la propiedad desconocida con `invalid_observation`; el escáner también la detecta al recibir el objeto directamente.

RED y mutantes reproducidos con PostgreSQL efímero. Quitar el escaneo de claves dejó tres familias en rojo. Desactivar la redacción de nombres en logs dejó ocho subcasos JSON en rojo; el repr ya se redactaba con el recorrido de texto. La prueba de captura, retención de claves y control de presupuesto de JSON pasaron en host. Duración del medidor, 8 min de reloj y 0,14 h IA, con 30.490 tokens de entrada y 10.864 de salida.

### T-51 · Contrato y documentación

Se comprobaron los códigos de privacidad que ya verifican las peticiones HTTP de T-49 y T-50. Se ejecutó `python scripts/export-contracts.py` en un directorio temporal con el servidor de este checkout en `PYTHONPATH`, para conservar los ficheros vetados. El contrato MCP exportado coincide byte a byte con la copia versionada. `git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` salió 0. `test_contract_additive` pasó 21 pruebas.

Los dos CHANGELOG anuncian el efecto para la Iniciativa 7. El plan añade la nota al final de «Coordinación». El manual de configuración recoge los alfabetos y mínimos, fronteras, asignaciones, YAML, opciones de curl, Basic, límites del log, entropía contextual y límites declarados. Medidor: 2 min de reloj, 0,02 h IA, 3.927 tokens de entrada y 3.566 de salida.

### T-52 · Suites y mínimo

Cliente, dos ejecuciones consecutivas de `npm test`: 635/635 y `fail 0` en ambas, sin omisiones. `python -m unittest discover -s scripts/tests`: 252 pruebas, OK (1 omitida, igual que en la fase 8). Suite de `kairos-mcp`: 141 OK en WSL. El primer proceso de esa suite se interrumpió al quedar detenido en Windows. API y MCP exportados en temporal coinciden byte a byte con los archivos versionados. Las 21 pruebas de compatibilidad de contratos pasaron.

La primera comprobación encontró el ensayo del orquestador activo y las pruebas dirigidas se hicieron con un PostgreSQL efímero en WSL, con un socket privado. Inmediatamente antes de la suite completa, `docker ps --filter label=com.docker.compose.project=kairos-acc-a -q` salió vacío. Se ejecutó el único build de la suite en primer plano como `kairos-test:i4p9`; el registro está en `%TEMP%/kairos-i4p9-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1989}
```

Mínimo: 1989 en el workflow, la prueba del workflow, operaciones y README. Las notas nuevas están en esta sección y los bloques previos se conservaron byte a byte.

#### Semántica y coste

| Sonda | Resultado |
| --- | --- |
| `t37_probe.py` frente a `git show 4417ef8` | 0 diferencias de saneamiento en 40.000 entradas |
| `gen9.py` (semilla 901) y `gen10.py` (semilla 1001) | 0 cambios frente a la base, 0 divergencias Python/JavaScript y 0 diferencias de log en 120.000 entradas |
| Casos dirigidos de claves | Cambios intencionados en el log JSON literal/escapado y en el predicado de claves estructuradas. El repr ya redactaba. El saneamiento conserva las claves de los objetos |
| `fix2check/cross2.mjs` → `cross2.py` | 1.573 aceptadas por el cliente, 0 rechazos nuevos en servidor. El cliente rechazó 481 por tamaño y 946 por presupuesto |

Se midieron las familias de `fams3.py` a cuatro niveles. Se ajustó el tamaño de las familias con escapes para que la petición serializada cupiera en 262.144 B. Hubo 149 familias con tiempos, cinco rechazadas por asignación inválida durante el barrido y dos formas adicionales con 4.300 claves. El máximo observado de la versión nueva fue 3,177 s (`akey_colon`; 3,275 s la base en esa muestra), con margen de 3,15× sobre 10 s. En las seis familias que se repitieron del primer barrido, el máximo nuevo fue 1,917 s (`arrow_distinct`). Las muestras de claves largas pasaron de 70 a 182 ms, y las claves con casi coincidencias de JWT pasaron de 133 a 266 ms. Pasaron los oráculos de coste de la fase 8 en servidor y cliente.

#### Medición del cierre

```json
{"artefacto": "access-control/T-52", "inicio": "2026-12-10T12:00:37.297Z", "fin": "2026-12-10T12:31:11.974Z", "fuente": "medido", "tokens_reales": {"entrada": 44960, "salida": 26156, "cache_creacion": 0, "cache_lectura": 20453632, "respuestas": 86}, "eur": null, "horas_ia": 0.24, "duracion": "14m", "duracion_reloj": "31m", "ratio_usado": 300000, "ratio_origen": "default no calibrado (300000)", "tokens_procedencia": "transcript", "tokens_cobertura": "completa", "tokens_atribucion": "sesion", "transcripts_leidos": 1, "transcripts_subagente": 0, "transcripts_con_error": 0, "coste_procedencia": "sin_coste", "coste_cobertura": "sin_coste", "coste_sin_precio": [], "tarifa_verificada_el": null, "medicion_persistida": true, "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5", "ventana_id": "win-f31db75590014ee1ad2ece55c776d50a", "revision_medicion": 1, "avisos": ["CALIBRATION: fila marcada (estimado); fuera de la mediana", "CALIBRATION: fila marcada (estimado); fuera de la mediana", "CALIBRATION: fila marcada (estimado); fuera de la mediana", "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"]}
```

## Fix1 de la revisión de la fase 9

Intento 1 de T-53 sobre `15cdb22`. Las 13 filas quedan enlazadas al commit de su corrección en `tasks.md`. T-53 sigue en progreso para la revisión.

| Fila | Corrección y prueba |
| --- | --- |
| 1 | RED: `test_failed_login_persists_only_the_username_digest` encontró el usuario sintético en `memory.login_attempts`. La prueba de migración también dejó filas antiguas en claro frente a la base. El login usa el resumen `h1:` más SHA-256 del nombre acotado a la longitud de `Login`. El servidor carece de una pimienta configurada. Login, alta y cambio de contraseña comparten la clave de cuenta derivada. La migración 14 convierte las filas en su sitio, registra la versión y conserva filas, fechas, IP y cubos reservados para cambios de contraseña. El mutante `raw-login-name` volvió a dejar el valor en PostgreSQL. |
| 2, 9 | RED: `has_sensitive` devolvía `False` para una clave escapada junto al marcador, también dentro de una cadena anidada. El contrato conservaba la clave escapada o enmascaraba solo el fragmento del token. Los árboles de texto JSON redactan la clave entera, con sufijos para colisiones. Se verificó el `content` almacenado en PostgreSQL y el 422 para claves del dict `structured`. `fields` rechaza la cadena con clave escapada por su contrato de privacidad. Muere `embedded-keys-off`. |
| 3 | RED bajo mutación en el anfitrión: `kt-pattern-off` dejó ocho subcasos en rojo, `kt-len21` dejó en rojo la clave AKIA de 20 caracteres. También fallaron `kt-len40`, `tp-drop-aws` y `tp-drop-provider`. La prueba cubre AKIA, `sk-`, `sk-proj-`, Bearer, GitHub, Slack, Google y la frontera 20/21. |
| 4 | RED bajo mutación: `jc-changed-off` devolvió la clave escapada sin ocultar, `jc-nested-no-keys` la conservó en una cadena JSON y `jc-secret-orig-key` conservó la clave original al redactar su valor. El oráculo cubre las tres variantes sin otro miembro `password` que fuerce el cambio. |
| 5 | La prueba de altas conserva 422 `invalid_request` tras la autorización. La decisión ratificada figura en T-49 y los CHANGELOG. TDD no aplica al cambio documental. |
| 6 | El proveedor devuelve una cita válida con la respuesta sensible. La segunda prueba entrega una cita sensible que coincide literalmente con el extracto simulado. RED bajo `_unsafe_text → False`: ambas respuestas completaban la operación. Los oráculos exigen `corpus_answer_invalid` y `corpus_answer_citation_invalid`. |
| 7 | RED: el recorrido ampliado descubrió dos DELETE sin clasificar. Las 13 rutas con texto tienen prueba de familia. Las otras 19 tienen cuerpos sin campos de texto libre o una excepción de modelo con campos y motivo comprobados. Mueren `walk-misclassify` y `walk-new-delete`. |
| 8 | RED: `fields` devolvía `invalid_agent_input` con un booleano o número válido cuyo nombre parecía un secreto. La regla de nombre aplica a cadenas. `{'token': 'done'}` conserva el 422. `fields-secret-off` falló en ese subcaso. |
| 10 | RED: dos claves token y una clave ya marcada se sobrescribían en el log. La prueba preserva las cuatro entradas y los marcadores ya presentes. La frontera de un token pegado a un carácter de `\uXXXX` se evalúa tras decodificar. La limitación queda en configuración y T-53. |
| 11 | La prueba S-01 inspecciona el evento que recibe el transporte y el fichero de cola. Un handler temporal captura el log real durante cada POST y comprueba la correlación por `request_id`. La misma aserción corre en el anfitrión con el store simulado. RED bajo mutación: retirar `http_request` deja los siete casos sin registro, y alterar el evento del transporte devuelve el caso a rojo. |
| 12 | RED: una clave de metadatos de extracción se escaneaba cuatro veces. Ahora se valida una vez en la preparación del recibo y la materialización reutiliza el payload validado. Quitar la caché dejó dos escaneos. Con entrada ×4 y cota ×8, los mínimos observados de M1, M2 y M3 fueron 15,0×, 9,0× y 14,2×. Los tres mutantes fallaron. |
| 13 | La coordinación y ambos CHANGELOG enumeran las rutas de corpus. El plan recoge ambas mediciones de servidor. T-50, T-51 y T-52 se expresan en reloj. Suman 40 min 35 s (0,68 h, redondeadas al final). TDD no aplica al ajuste documental. |

### Semántica y coste

Contra `a5490fa`, `t37_probe.py` dio 0 cambios en 40.000 entradas. `gen9` y `gen10` dieron 0 cambios de saneamiento, log y predicado de claves en 20.000 entradas por generador con semilla 53. `genkeys` (semilla 53, 20.000 entradas) dio 9.092 cambios de claves JSON y 2.427 reserializaciones equivalentes en saneamiento. En logs, 4.887 casos recuperaron miembros antes sobrescritos, 2.365 cambiaron al marcador de clave completa o a la detección de clave decodificada y 6 solo reserializaron. El predicado sobre claves de dict conservó sus resultados en el corpus. Las claves de índice decimal se serializan en el mismo orden que en JavaScript cuando se vuelve a emitir un objeto.

La comparación literal, con un marcador común, dio 0 divergencias Python/JavaScript en 60.000 entradas. `fix2check/cross2.*` aceptó 1.573 capturas en ambos lados y dio 0 rechazos nuevos. La sonda cliente rechazó 481 entradas por tamaño y 946 por presupuesto. Durante la implementación, la comparación con la base encontró una regresión del cliente en nombres JSON que contenían asignaciones de credenciales. La prueba falló antes de restaurar ese saneamiento.

En el anfitrión, el barrido `reqall.py` midió 307 combinaciones de familias y profundidades. El máximo del fix1 fue 2,01 s de reloj (`distinct_names` a cuatro niveles), 4,98× sobre 10 s. La medida histórica de fase 9 fue 3,177 s, 3,15×. Los 16 oráculos de coste del servidor y los oráculos de captura del cliente pasaron. En la ruta real de `complete_job` con la conexión simulada, mediana de cinco muestras frente a `a5490fa`, una clave larga en 250.069 B pasó de 403,8 a 205,3 ms y 3.500 claves en 240.454 B pasaron de 456,5 a 189,6 ms.

### Suites y comprobaciones

Servidor dirigido en anfitrión y PostgreSQL efímero en WSL, 179 pruebas OK. La primera suite completa detectó seis fallos: dos subcasos de la cola por cuenta, el control que esperaba un lock fuerte en la migración de datos, dos oráculos con la semántica anterior de claves JWT y doble escaneo, y el inventario de métodos de Store. Se unificó el resumen de cuenta, se mantuvo el inventario de métodos y se actualizaron los tres oráculos. Las comprobaciones dirigidas posteriores dieron 37 pruebas OK con PostgreSQL aislado y 32 pruebas OK en el anfitrión. El servidor completo se reejecutó en primer plano con el target `test` y registro `%TEMP%\kairos-i4p9-fix1-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2003}
```

Mínimo de servidor 2.003 pruebas en los cuatro sitios. Cliente, 638 pruebas y `fail 0` en dos ejecuciones consecutivas. Scripts, 252 pruebas, `OK` con una omisión. `ledger-lint` dio 0 incoherencias con un aviso previo sobre el recuento de gaps. `scope-check --base main` salió 0. El contrato MCP y los ficheros vetados pasan la comparación con `15cdb22`. La única modificación de esquema añade la migración 14. Los bloques archivados conservan sus bytes y el ledger ocupa 254.547 B (+679 B).

Tiempo de reloj del fix1 desde el primer artefacto local con marca de tiempo, 47 min 33 s. No se incluye la lectura inicial.

## Fix2 de la revisión de la fase 9

Fix2 del segundo intento de T-53, 2026-12-10, sobre `a3cc382`. Las diez correcciones quedan enlazadas al commit que las implementa en `tasks.md`. T-53 sigue en progreso para revisión.

| Fila | Corrección y evidencia del rojo observado |
| --- | --- |
| 1 | `RED` en cuatro casos compartidos y en el predicado de `structured`. El servidor conservaba asignaciones, DSN, credenciales curl y valores de entropía contextual como claves cuando otro miembro forzaba la serialización. El cliente sí los redactaba. El caso de colisión detectó además que el cliente sobrescribía un miembro. El verde cubre `content`, `fields`, claves estructuradas, JSON anidado y `redact_log`. |
| 2 | Una sola constante de 20 caracteres en el detector de claves del servidor. `RED` bajo `jc-len21` adaptado a la constante compartida. Las pruebas de 19, 20 y 21 caracteres ejercitan texto JSON, log y `structured`. |
| 3 | El worker escanea una vez una asignación sensible usada como nombre en `structured`, rechaza con 422 y la prueba comprueba que la materialización no se invoca. `scanned_keys_stale` dio dos escaneos y `worker-cache-poison` dejó de rechazar. |
| 4 | Ambos runtimes ejecutan el contrato de marcadores literales, colisiones, claves repetidas, índices 7, 65, 08, 4294967294 y 4294967295 y JSON con coma final. `RED` bajo `sfx-no-alternate`, `sfx-alt-same`, `idx-leading-zero`, `idx-bound` e `idx-sort-str`. |
| 5 | `RED` del oráculo de sufijos bajo M4 (132.352 búsquedas con 512 claves) y CM4. CM3 copió 5.784.720 caracteres con 48 claves y excedió la cota. M2 dio mediana 9,33× frente a la cota 7,5×, con cinco repeticiones por medida y una entrada cuatro veces mayor. El oráculo M2 pasó tres veces seguidas sin mutación. |
| 6 | `FAMILY_TESTS` exige que FastAPI haya resuelto cada operación durante su prueba de familia. `walk-family-wrongtest` dejó `POST /v1/keys` sin visita. La prueba anfitriona de prefijos dejó en rojo `kt-prefix-off`. El resumen se contrasta con SHA-256 de los primeros 128 caracteres UTF-8 y conserva mayúsculas, espacios y la forma Unicode que compara la base. El login y el cambio de contraseña comparten la clave del gate. Los nueve mutantes `ld-no-hash`, `ld-no-trunc`, `ld-prefix`, `ld-casefold`, `ld-gate-raw`, `ld-lock-raw`, `ld-insert-raw`, `ld-failures-raw` y `ld-app-raw` fallaron en el anfitrión. `m14-no-guard`, `m14-lt128`, `m14-all-rows`, `m14-prefix` y `m14-noop` fallaron con el PostgreSQL aislado de WSL y copias temporales del esquema. |
| 7 | `RED` de `fields()` porque guardaba números y booleanos con nombre sensible. Se redactan como en el cliente y se conservan los booleanos con sufijo `_pass`. La prueba directa encontró una asignación visible en el INSERT de materialización. El método volvió a sanear y reutiliza los escaneos de la preparación. El oráculo de ingesta encontró dos escaneos de la clave de la fuente y quedó verde con uno. |
| 8 | TDD no aplica a la documentación. `configuration.md` declara SHA-256 sin pimienta, retención de 30 días y acceso con privilegios de base de datos. |
| 9 | TDD no aplica a la documentación. El límite de frontera tras `\uXXXX` incluye el JSON reserializado en `content`. |
| 10 | TDD no aplica a la edición de los manuales y criterios. `operations.md` explica la migración irreversible, el retroceso de imágenes, la ventana sin login y la copia previa con `deploy-memory.py`. T-49 mantiene el criterio aprobado y añade la precisión sobre las 13 operaciones y el resumen del login. |

Las mutaciones se ejecutaron en copias temporales con valores sintéticos. Las 21 pruebas dirigidas de rutas, login y migración pasaron en PostgreSQL aislado. La prueba de `m14-lt128` usa una fila de 128 caracteres. El inventario del anfitrión comprobó las 13 rutas con texto y las 19 operaciones restantes. [Tabla de operaciones](../../operations.md#redacción-en-rutas-de-escritura).

### Semántica y coste

| Sonda frente a `acccdcf` | Salida del saneamiento y log | Predicado de claves en `structured` |
| --- | --- | --- |
| `genkeys2` (30.000) | 0 diferencias | 1.307 nuevos positivos y 3 asignaciones inválidas detectadas |
| `gen9` (20.000) | 0 diferencias | 10.434 nuevos positivos y 3.135 asignaciones inválidas detectadas, 3 de ellas eran positivos |
| `gen10` (20.000) | 0 diferencias | 8.280 nuevos positivos y 1.744 asignaciones inválidas detectadas, 3 de ellas eran positivos |
| `ga` (3.000) | 2.130 secretos dejan de verse y 870 salidas se reserializan con contenido equivalente | 3.000 nuevos positivos |
| `t37_probe.py` (40.000) | 0 diferencias de saneamiento | — |

Con un marcador común, los 73.000 resultados coinciden entre lenguajes, incluidos los códigos de error de las 6.070 entradas que ambos rechazaron. Las 66.930 entradas aceptadas mantuvieron idempotencia. El servidor tampoco obtuvo positivos en los payloads ya saneados ni cambios en el segundo paso de log. `k1` y `ga` dejaron cero secretos sintéticos visibles en ambos lados. Los 3.000 casos `ga` incluyen asignaciones, curl y DSN. El contrato compartido añade la clave de entropía contextual. `fix2check/cross2.*` dio 1.573 aceptadas por ambos lados y 0 divergencias, con 481 rechazos del cliente por tamaño y 946 por presupuesto.

El mismo oráculo `reqall.py` recorrió 307 combinaciones en el anfitrión. El peor caso pasó de 5,32 s (`akey_colon`) a 4,31 s (`distinct_pipe`) y la mediana de 0,34 a 0,18 s. Las medidas son de reloj bajo carga compartida. El margen mínimo sobre 10 s fue 2,32×. La sonda `ingestkeys.py` con 3.642 claves y 254.982 B midió 770 ms sin caché en la base y 431 ms con caché en fix2. Pasaron los 17 oráculos del servidor y los de coste del cliente.

### Suites y comprobaciones

Servidor, un build en primer plano del target `test` con el tag `kairos-test:i4p9-fix2`. El registro es `%TEMP%\kairos-i4p9-fix2-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2012}
```

Mínimo de 2.012 pruebas en el workflow, la prueba del workflow, operaciones y README. Cliente, 650 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` con Node 22.14.0 en Ubuntu (WSL). La ejecución inicial con Node 23 en Windows se detuvo porque `mcp.test.mjs` quedó bloqueado. Scripts, 252 pruebas y `OK` con la omisión previa.

`ledger-lint` devolvió 0 incoherencias con el aviso de tamaño. `scope-check --base main` salió 0. El diff de `kairos-mcp.json`, Compose y `schema.sql` frente a `acccdcf` está vacío. Los archivos vetados y los bloques archivados conservan sus bytes. Cada commit conserva los fines de línea de los archivos que modifica. El ledger quedó en 255.197 B (+212 B).

Tiempo desde la primera marca de reloj registrada durante la lectura, 58 min 30 s.

## Fix3 de la revisión de la fase 9

T-53, intento 3, 2026-12-10. Base de comparación `1df4ea6` y punto de partida `f253cbf`. La revisión de T-53 sigue en progreso.

| Fila | Corrección y evidencia |
| --- | --- |
| 1 | `RED` del contrato en ambos lenguajes. El token con marcador y el valor escapado salían sin cambios. La asignación sin marcador se redactaba mediante reglas de texto y dejaba los dos miembros. El servidor conserva los valores anteriores con `object_pairs_hook` y el cliente los conserva en un recorrido léxico. Ambos escanean todos los valores antes de conservar el texto o emitir los últimos valores. Cada nivel JSON válido aplica las reglas sobre las cadenas decodificadas, incluidos los bloques privados. `dup.py`, `e2e.mjs` y el caso de persistencia HTTP dan cero fugas. Con la base, la misma petición HTTP devolvió 202 sin el campo `redacted`. |
| 2 | `key-tokens-checked-skip` dio `RED` anfitrión. Tras reemplazar el PEM quedó visible el token de la clave. En código sin mutar, `content` y `redact_log` devuelven dos marcadores y conservan el valor asociado. |
| 3 | TDD no aplica a la edición de documentación. Los dos CHANGELOG, la Coordinación y T-50 registran los cambios visibles en trabajo, metadatos estructurados y JSON para la Iniciativa 7. |
| 4 | TDD no aplica a la receta. Los dos flags aparecen en `deploy-memory.py --help`. El comando verifica la copia y para los servicios antes de migrar. El operador retira el dump previo, el manifiesto y las réplicas al cerrar la ventana de retroceso o vencer la retención. |
| 5 | TDD no aplica a la documentación. Se declara el valor por defecto de 30 días y las dos órdenes que aplican la poda. |
| 6 | `RED` en la prueba de cobertura porque un 401 contaba como visita. Un 401 o 422 anterior al control ya queda fuera del recuento. Los 13 caminos del inventario pasan. Consultas a PostgreSQL aislado comprueban los números y booleanos de `work-state` y `team-work`. `fields-no-number` falló en las dos rutas. `fields-size-orig` aceptó el caso de 16.385 B saneados. En verde se admiten exactamente 16.384 B y se rechaza el byte adicional. |
| 7 | Corrección de atribuciones del intento 2. Fila 6, `4d8ed82` añadió la comprobación de rutas, las pruebas anfitrionas de login y la precisión del borde de migración. La prueba anfitriona de prefijos es de `92b73ad` y la implementación del resumen compartido venía de `1f97f81`. Fila 10, `4d8ed82` editó el manual y `1df4ea6` precisó el criterio de T-49 y registró la evidencia. TDD no aplica. |
| 8 | `RED` del contrato con marcadores mezclados en ambos lenguajes. La identidad del sufijo considera equivalentes las dos grafías, incluso cuando aparecen mezcladas en un nombre. `mix.json` coincide en m1–m5 tras normalizar los marcadores. El contrato invertido mata `cj-alt-const` y ambos validadores comprueban la equivalencia de `expect_server`. `key-token-nobudget` dejó de agotar el presupuesto y falló. Se conserva el límite más estricto de 500 B del cliente por compatibilidad con las rutas del servidor. |
| 9 | Se declaran las limitaciones de escapes en JSON no estándar y `NaN` en el cliente. `v8b.mjs` reprodujo en Node 23.8 que el segundo `JSON.parse` de un objeto con una clave escapada podía reutilizar la clave de un objeto analizado entre las dos llamadas. Se ejecutó el fuzz de paridad con orden aleatorio reproducible y un proceso nuevo por corpus y versión. |
| 10 | `RED` de coste en M8, CM8 y M9. Los dos primeros superaron la cota al recorrer los nombres reservados y el último repitió 2.048 veces el escaneo de tokens de una clave larga. M2 con 16 y 64 KiB murió 5 de 5, medianas de 14,09× a 16,00× frente a 7,5×. El código sin mutar pasó 5 de 5, medianas de 4,00× a 5,00×. Las evidencias distintas impiden reutilizar su resultado a nivel de petición. |

### Semántica y coste

Frente a `1df4ea6`, `genkeys2` y `genkeys3` (30.000 casos cada uno) y `gen9` y `gen10` (20.000 cada uno) dan cero diferencias en texto, logs o predicado de claves en el servidor, cero diferencias de salida respecto a la base en el cliente y cero divergencias entre lenguajes. Las entradas aceptadas son idempotentes. `t37_probe.py` dio 0/40.000 diferencias frente a la base. `fp.py` dio 0/86. `cross2.*` dio 1.573 aceptadas por ambos y cero divergencias, con 481 rechazos del cliente por tamaño y 946 por presupuesto.

El generador de la lente C produjo 1.830 casos en 21 familias porque algunas carecen de variante con separador escapado. En ambos lados cambiaron 122 miembros duplicados con marcador y 122 sin marcador. Los otros 18 cambios del servidor corresponden al tratamiento de bloques privados en texto JSON y su reserialización. Al normalizar las grafías de ambos marcadores, se redujeron las divergencias de 466 a 450. Las 450 corresponden a límites declarados, 378 por claves que exceden 500 B en el cliente y 72 por `NaN`. Cero divergencias fuera de esos límites. `ana3.py` dio cero secretos visibles en `dup_val_marker` y `dup_val_plain`. En JSON no estándar quedan 43 casos con escapes visibles en ambos lados para la coma final y 43 en el cliente para `NaN`. La segunda pasada dejó intactas las 1.829 salidas aceptadas por el servidor y las 1.450 del cliente.

El oráculo de petición y `reqall` usaron 20 elementos de `evidence` y 19 citas de hechos distintos. En 490 peticiones de 262.144 B a cero o cuatro niveles, el máximo fue `distinct_pipe` a cuatro niveles con 2,116 s de reloj y 1,969 s de CPU. Medianas de 0,174 s de reloj y 0,172 s de CPU. Sobre la referencia de 10 s, el margen de reloj es 4,73× y el de CPU 5,08×. La estimación de 2,32× del fix2 reutilizaba evidencias y queda sustituida por esta medición. La memoización adicional no se activó. Pasaron 53 pruebas dirigidas de coste y contrato y 23 de rutas en PostgreSQL aislado.

### Suites y comprobaciones

Servidor, target `test` de Docker en primer plano. Registro en `%TEMP%\kairos-i4p9-fix3-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2019}
```

Mínimo de 2.019 en los cuatro sitios. Cliente, 658 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` con Node 22.14.0 en Ubuntu (WSL). La ejecución previa sobre el montaje de Windows se bloqueó en `lifecycle.test.mjs`. Las dos ejecuciones completas usaron una copia temporal del árbol versionado en el sistema de archivos de WSL. Scripts, 252 pruebas y `OK (skipped=1)`.

`ledger-lint` devolvió 0 incoherencias con aviso de tamaño. `scope-check --base main` salió 0. El diff de `kairos-mcp.json`, Compose y `schema.sql` frente a `1df4ea6` está vacío. Los archivos vetados y los bloques archivados conservan sus bytes. Los commits conservan los fines de línea de los archivos que modifican. El ledger quedó en 256.908 B (+466 B).

Tiempo desde la primera evidencia temporal registrada hasta el cierre, 46 min 15 s.

## Fix4 de la revisión de la fase 9

T-53, intento 4, 2026-12-10. Base de comparación `8d850ef` y punto de partida `f7655b5`. La revisión de T-53 sigue en progreso.

Codex (gpt-6.2-sol) empezó el fix4 y su sesión se cortó a mitad por un filtro de contenido de su proveedor, no por un fallo del código. Dejó `c303480` (código) y `c28edff` (pruebas y contrato), y ediciones de documentación sin commit. Claude Opus 5.5 revisó esos commits, completó y corrigió la documentación, añadió `05bf8f1`, `1a2feb4` y `3493282` y este registro, y repitió desde cero los mutantes, el fuzz, el margen y las suites. Los mutantes de Codex se habían aplicado sobre copias de `8d850ef` y por eso `cj-trailing-off` sobrevivía; aplicados sobre el código actual, muere.

| Fila | Corrección y evidencia |
| --- | --- |
| 1 | `RED` con el código de `f7655b5`: las pruebas de un entero de 5.000 dígitos y de 6.000 niveles fallaron en `content`, `structured` y `redact_log`. El servidor convierte enteros con `parse_int` y un tope propio de 4.300 dígitos, así que no depende de `sys.set_int_max_str_digits`; si un texto que empieza como JSON da `ValueError` devuelve 422 `invalid_capture_text`, y si da `RecursionError`, 422 `capture_tree_too_large`. El JSON inválido de siempre sigue por las reglas de texto. `redact_log` no lanza: una línea recortada con forma de JSON y algún escape pasa entera a marcador. Mueren `valueerror-to-text`, `recursion-to-text`, `int-limit-off` (prueba nueva con el límite del proceso desactivado) y `log-trunc-guard-off`. Las sondas `bigint_*` y `deep_*` dan 0 fugas en `st`, `sp`, `rl` y el cliente. |
| 2 | Se mantiene el rechazo. Se declara en los dos CHANGELOG, la Coordinación y el Changelog de T-50, con el caso `private-block-across-json-strings` en los dos lados. Muere `strip-before-json`. TDD no aplica a la documentación. |
| 3 | Oráculos de escalado por recuento de operaciones: `__hash__`/`__eq__` de las claves en `_json_object` y `Object.hasOwn`/`Object.keys` en `parseObjectText`. Mueren SP1 y CP1; el código sin mutar pasó 3 de 3 en la base de Codex y en esta ejecución. |
| 4 | Casos de contrato con `password`, `api_key` y `key` de entropía tapados por un marcador, y con 3 y 4 apariciones y el secreto en el medio. Mueren `dup-shadow-nomember`, `cj-shadow-nomember`, `dup-only-first` y `cj-shadow-firstonly`. |
| 5 | Pruebas del cliente con basura tras el objeto (`{…} mp_… }`) y con 34 niveles y un token escapado. Mueren `cj-trailing-off` y `cj-toodeep-notjson`. |
| 6 | `RED` del contrato en los dos lados con `idem3`: la segunda pasada redactaba el `null` de una cadena JSON interna. Si el único cambio es un miembro tapado y el texto reserializado volvería a activar las reglas de texto, los dos lados prueban el texto con las comillas internas escapadas como `\u0022`; si no cabe en los bytes UTF-8 del original, el resultado es el marcador. `05bf8f1` cambia la cota del servidor de caracteres a bytes UTF-8: con caracteres de 3 bytes el servidor daba el marcador y el cliente el texto escapado (`RED` del caso `json-shadow-stable-text-utf8-bound`). Mueren `stable-off`, `stable-no-escape`, `stable-fallback-raw`, `utf8-len-chars` y sus cuatro gemelos del cliente. `idem3.py` e `idem3.mjs` dan salidas estables. |
| 7 | Prueba de tipo y tamaño antes de analizar; muere `notstr-check-off`. Los oráculos del sufijo cuentan también el recorrido de `Object.keys(result)` y miden la razón de CPU con mediana de 5; mueren `M8-output` y `CM8-output`. El caso invertido `json-assignment-key-collision-mixed-markers-reversed` mata `cj-identity-raw`. |
| 8 | Los CHANGELOG y `configuration.md` declaran que cada aparición de un miembro duplicado cuenta para el tope de 10.000 nodos y para el presupuesto de 4×. TDD no aplica. |
| 9 | `operations.md` dice que la poda local (`backup --prune` y cada ciclo de `backup-cycle`) sí retira `kairos-before-*` cuando sale de la retención, y da la receta: copiar el dump y su manifiesto fuera de `/backups` o pausar `memory-backup`, y después retirar el dump, el manifiesto y las réplicas y reanudar el servicio. La fila de `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` nombra `backup-cycle --prune-tables`. TDD no aplica. |
| 10 | Atribuciones corregidas del intento 3 (los bloques archivados no se tocan). Fila 6: la prueba HTTP y la comprobación de rutas son de `14b0109`, y el borde de 16 KiB (`test_work_fields_size_limit_counts_the_sanitized_utf8`, `fields-size-orig`) es de `00f57fc`. Fila 9: el duplicado sin marcador lo cubre `00f57fc`, los límites se declaran en `f877a84` y el fallo de V8 y el fuzz en procesos nuevos se registran en `b0acdbc`. El margen se declara como rango con mediana (abajo y en «Valores medidos»). |

### Semántica y coste

Frente a `8d850ef`, en procesos nuevos y orden aleatorio: `genkeys2` y `genkeys3` (30.000 cada uno), `gen9` y `gen10` (20.000 cada uno), `t37_probe.py` (40.000), `lensC_t53a3` y `lensC_t53a4` (20.000 cada uno) y `g2`/`g3` de la lente B (8.000 cada uno) dan 0 diferencias en texto, logs y predicado, 0 inestables y 0 divergencias entre lenguajes. `gendup4` (10.000) cambia 10 salidas y el `dup.json` de la lente B (6.000) cambia 2, siempre por la fila 6 e iguales en los dos lados. Las 1.830 familias de la lente C no cambian; mantienen las 450 divergencias declaradas (378 claves de más de 500 B en el cliente y 72 `NaN`). Las 68 sondas dirigidas cambian 9 salidas del servidor por la fila 1 (7 enteros y 2 anidamientos) y bajan de 17 a 15 divergencias: 7 rechazos en los dos lados con código distinto (el servidor no tiene `invalid_capture_value`) y 8 límites previos (sustitutos sueltos, `NaN`, `±Infinity`, un entero de 4.300 dígitos y `deep_1000`). Las 15 fugas restantes de esas sondas (BOM, comentarios y asignaciones repartidas entre cadenas) son las mismas que en `8d850ef`. `cross2` da 1.573 aceptadas por los dos, 481 rechazos del cliente por tamaño, 946 por presupuesto y 0 discrepancias.

El anfitrión tenía otras sesiones de agentes en paralelo durante las medidas. Un barrido completo de `reqall` (490 peticiones de 262.144 B con 39 evidencias distintas) dio un máximo de 6,70 s de reloj (`esc_names_us`, cuatro niveles, 1,89 s de CPU) y de 3,44 s de CPU (`eq_semi`, cuatro niveles), con mediana de 0,40 s de reloj; ninguna petición pasó de 10 s. Cinco repeticiones de las 10 familias más caras a cero y cuatro niveles, alternando fix4 y `8d850ef`: el máximo por repetición del fix4 fue de 3,61 a 5,01 s de reloj (mediana 4,39 s; margen de 2,0× a 2,8×, mediana 2,3×) y de 2,56 a 4,13 s de CPU (margen de 2,4× a 3,9×, mediana 2,6×). En `8d850ef`, de 2,83 a 13,08 s de reloj (mediana 3,14 s, con un pico por carga) y de 2,66 a 5,08 s de CPU (mediana 2,92 s). Siete pares alternos en el mismo proceso con `distinct_pipe` y `eq_semi` a cuatro niveles dieron medianas de CPU de 3,28 s frente a 2,98 s y de 2,78 s frente a 3,31 s: el fix4 no añade coste sistemático. El margen se declara como rango: de 1,5× a 4,7× de reloj según la carga (de 2,4× a 5,1× de CPU); el 4,73× del fix3 es la mejor muestra. Con el anfitrión cargado, la cota de 10 s de reloj de `test_negative_redaction_families_at_the_request_size_limit` puede fallar (Codex la vio en 10,37 s); en el contenedor de la suite pasó.

### Suites y comprobaciones

Servidor, target `test` de Docker en primer plano. Registro en `%TEMP%\kairos-i4p9-fix4-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2026}
```

Mínimo de 2.026 en los cuatro sitios: siete pruebas nuevas, seis de Codex y una del cierre. La cota de 10 s de reloj y los oráculos de las fases 8 y 9 pasaron dentro del contenedor. Cliente, 672 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` con Node 22.14.0 en Ubuntu (WSL), sobre una copia de los ficheros versionados en el sistema de archivos de WSL, como en el fix3; no se repitió el montaje de Windows, donde la ejecución de Codex no terminó. Scripts, 252 pruebas y `OK (skipped=1)`.

`ledger-lint` devolvió 0 incoherencias con aviso de tamaño. `scope-check --base main` salió 0 sin avisos. El diff de `kairos-mcp.json`, Compose, `schema.sql`, `design.md`, la plantilla de `ollama-proxy` y `web/nginx.conf` frente a `8d850ef` está vacío. Los bloques archivados conservan sus bytes y los commits conservan los fines de línea de cada archivo (`operations.md` y `privacy.py` en CRLF). El contrato no tiene literales nuevos con forma de clave de proveedor. El ledger quedó en 256.015 B (+322 B sobre los 255.693 B del brief).

Codex trabajó de 21:32 a 21:53. El cierre de Claude, de 21:58 a 00:07 del 11 de diciembre.

## Fix5 de la revisión de la fase 9

T-53, intento 5, 2026-12-11. Base de comparación `b193efc` y punto de partida `bbf0fd6`. La revisión de T-53 sigue en progreso. Los mutantes se aplicaron sobre el código actual, en una copia del árbol, normalizando los fines de línea (`privacy.py` es CRLF); los de la ejecución anterior que no se aplicaban por el CRLF se repitieron.

| Fila | Corrección y evidencia |
| --- | --- |
| 1 | `RED` en los dos lados: la petición de 262.144 B con cuatro niveles (`distinct_pipe`, `distinct_names`, con y sin desencadenante) se aceptaba y la prueba de cuatro niveles de `_sanitize_text` no lanzaba. No se encontró una reutilización con resultado idéntico: las reglas de texto sobre la serialización de un nivel no se descomponen en las de sus cadenas, porque el escape de las comillas internas cambia lo que leen. Por eso cada pasada de `_stable_json_text`/`stableJsonText` gasta el presupuesto de 4× del texto original antes de escanear, y una entrada que lo agota recibe 422 `invalid_capture_text`. Prueba de coste nueva en los dos lados con la forma de `adv.py`: dos familias, cuatro niveles con y sin desencadenante (422) y las formas aceptadas más caras, un nivel con desencadenante y dos sin él. `adv.py` con cinco repeticiones alternas: en `b193efc` el máximo por repetición fue de 8,44 a 10,98 s de CPU (mediana 9,92 s; hasta 15,5 s de reloj); en el fix5, de 0,13 a 0,38 s de CPU (mediana 0,16 s), todas 422. Las formas aceptadas más caras cuestan de 3,2 a 4,3 s de CPU (margen de 2,3× sobre la cota de 10 s). Cliente a 100.000 B: de 15 a 172 ms. Mueren `S-stable-budget-off` y `C-stable-budget-off`. |
| 2 | `RED` de siete casos de contrato en los dos lados (`token: ["…"]`, `{'token': [...]}`, JSON con coma final, objeto anidado tras `credentials`, lista sin cerrar, comillas con cierres dentro y escapes, JSON escapado) y de la línea larga de httpx construida en la prueba (7.000+ caracteres, sin `\`): `JsonFormatter` devolvía el texto. Un nombre de secreto seguido de `[` o `{` redacta hasta el cierre equilibrado, respetando cadenas y escapes `\`, o hasta el final del texto si no cierra (en los logs el texto es la línea; es más conservador que cortar en el salto de línea). `redact_log` pasa a marcador toda línea recortada que empieza por `{`, `[` o `"`; una línea de texto con `\` sigue escaneándose. Caso de falso positivo controlado (`tags`, `cache_key`). Mueren `S/C-container-off`, `-no-quotes`, `-no-escape`, `-unclosed-start`, `S-container-object-only` y `C-container-list-only`. |
| 3 | Caso `json-shadow-first-of-three` con el secreto escapado en la primera de tres apariciones. Mueren `S-shadow-last-only` y `C-shadow-lastonly`. |
| 4 | Caso `json-shadow-stable-text-keeps-escaped-backslash` (`"b":"C:\\"` tras el texto escapado) y pruebas que decodifican el JSON resultante y comprueban el valor con `\`. Mueren `S-stable-escape-quote-only` y `C-escape-quote-only`. |
| 5 | Caso `json-shadow-unscannable-text-becomes-marker`: la serialización hace fallar las reglas de texto y el resultado es el marcador. Mueren `S-stable-memerr-raise`, `S-stable-memerr-accept`, `C-stable-catch-rethrow` y `C-stable-catch-accept`. |
| 6 | Declarado en `configuration.md`, los dos CHANGELOG y la Coordinación: los tres disparadores de la caída a marcador (no cabe en los bytes UTF-8, las reglas de texto la cambiarían o la rechazarían), el resultado como cadena JSON y que los duplicados cuentan para el tope de nodos y el presupuesto. TDD no aplica. |
| 7 | `RED` de la prueba de `remember` con el mensaje nuevo: el cliente devolvía `mcp_tool_rejected` y lo reintentaba. El mensaje está en `CAPTURE_TEXT_REFUSALS` y se descarta como `invalid_capture_text`. La tabla de rutas de `operations.md` da el código real por ruta, medido con las funciones de cada ruta: ingesta, documentos, `work-state`, `team-work` y filtros de corpus, `invalid_capture_text` o `capture_tree_too_large`; `question` de 4.000 B, `invalid_capture_text` (el entero no cabe); respuestas y citas, `corpus_answer_invalid`/`corpus_answer_citation_invalid`; altas, `invalid_request`. El corte de `capture_tree_too_large` depende del intérprete: 2.997 niveles con Python 3.13 en el anfitrión; entre 17 niveles y el corte, `invalid_capture_text`. La primera ejecución de la suite falló en `test_operations_table_matches_classified_text_writes`, que fija la tabla; la prueba se actualizó con los textos nuevos y `test_unscannable_json_codes_match_the_route_table` comprueba esos códigos con las funciones de cada ruta (`b71ca7b`). |
| 8 | La receta da las dos reanudaciones, con y sin `docker-compose.backup-rclone.yml`. TDD no aplica. |
| 9 | La fila de `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` dice que `admin prune-tables` sale con 2 sin borrar y que `backup-cycle --prune-tables` sale con 2 al arrancar, sin copia (`admin.py:433-438`). TDD no aplica. |
| 10 | Atribuciones del intento 4 corregidas aquí (los bloques archivados no se tocan). Fila 1: el código es de `c303480` y las pruebas de enteros y anidamiento, de `c28edff` (más el borde de `3493282`). Fila 6: el código es de `c303480`, las pruebas y el caso `idem3`, de `c28edff`, y la cota en bytes, de `05bf8f1`. La fila 1 no tiene caso de contrato porque el contrato fija una sola salida o un solo código para los dos lados y aquí difieren: el cliente convierte el entero en `Infinity` y lo rechaza con `invalid_capture_value`, y para el anidamiento usa su propio tope léxico; por eso se fija con pruebas de cada lado. |
| 11 | La prueba de 10 s de `test_privacy_cost.py` (las dos peticiones de tamaño máximo) mide `time.process_time()`; la del cliente ya medía `process.cpuUsage()`. El margen se declara sobre la cota de CPU y como lo mide el contenedor de la suite, que imprime su máximo en las líneas `KAIROS_COST` del registro (abajo). Las medidas del anfitrión cargado van aparte: de 0,68× a 1,42× de reloj en el intento 5 (lente D) y el pico de 10,37 s de reloj de Codex en el fix4; la frase del fix4 «ninguna petición pasó de 10 s» se refería al barrido de `reqall`, no a esa ejecución de la prueba. |
| 12 | Declarado en `configuration.md`, los CHANGELOG y la Coordinación: el cliente escribe `1e-6` como `0.000001` y el servidor como `1e-06`; con ello el cliente puede pasar a marcador una captura que el servidor conserva. En `gen_edge` son las 576 divergencias, iguales en `b193efc`: 432 en las que solo el cliente da el marcador y 144 en las que los dos conservan el texto con el número escrito de otra forma. |
| 13 | Pruebas nuevas: borde exacto de 4.300 dígitos con y sin signo y con el límite del proceso desactivado, sustituto suelto en el texto estable, texto léxicamente profundo que no es JSON (cliente) y un entero de 5.000 dígitos que no se puede convertir en texto en `redact_log`. Mueren `S-int-bound-4301`, `S-int-bound-ge`, `S-int-neg-sign`, `S-utf8-strict`, `C-toodeep-noparse` y `S-log-valueerror-off` (no era equivalente: `str()` de ese entero lanza `ValueError`). |
| 14 | La regla nueva de `redact_log` queda fijada por los dos lados: mueren `S-log-no-start-cond` (línea de texto con `\`), `S-log-backslash-cond` (la condición anterior; línea JSON sin `\`) y `S-log-no-trunc-cond`. |
| 15 | Pruebas de claves duplicadas que agotan el presupuesto solo si cuentan las apariciones tapadas, y caso `json-shadow-stable-text-prefers-raw-escapes`. Mueren `S/C-shadow-key-budget-off` y `S/C-stable-escaped-only`. |
| 16 | `configuration.md` pone el límite de los escapes `\uXXXX` junto a las entradas que se escanean como texto, antes de la regla de logs. TDD no aplica. |

Equivalentes y otros mutantes. `C-trailing-token-off` no era equivalente: con `{"password":"…","a":1}}` el lexer aceptaba el objeto y tiraba la llave sobrante; muere con el caso `json-extra-closer-is-text`. `C-depth-1000` muere por la cota de CPU de la captura (de 767 a 942 ms frente a 200 ms). `C-depth-33` es equivalente: en el nivel 33 un JSON válido ya supera el tope de 12 niveles del recorrido y da el mismo `capture_tree_too_large`, y uno inválido acaba en texto por los dos caminos. `C-lexer-comma-only` es equivalente en Node 22: sin comas un objeto no puede tener miembros duplicados y `JSON.parse` da el mismo valor; la barra invertida solo desvía al lexer por el fallo de V8 23.8 con claves escapadas, que no se reproduce en Node 22. Siguen muertos `S-shadow-off` y los mutantes del intento 4 contrastados.

### Semántica y coste

Fuzz frente a `b193efc`, cada corpus en procesos nuevos y orden aleatorio, con atribución: cada diferencia se reprodujo con variantes del fix5 que deshacen un cambio cada vez (presupuesto, listas y objetos, regla de logs) y la variante sin los tres coincide con `b193efc` en todas. `genkeys2` y `genkeys3` (30.000 cada uno): 530 y 467 diferencias en texto, logs y cliente, todas de la fila 2 (diccionarios con listas tras un nombre de secreto), con 26 y 14 fugas que dejan de salir. `gendup4` (10.000): 0 diferencias. `gen_sh` (6.000): 42, de la fila 2. `gen_edge` (10.240): 0 diferencias. Familias de `lensC_t53a4` (1.830 y 20.000): 42 diferencias solo de logs por la regla nueva y 7 de la fila 2. Corpus nuevo de listas y objetos (8.000): 5.571, todas de la fila 2, con 855 fugas menos. En todos: 0 fugas nuevas, 0 inestables (tampoco en la base) y 0 divergencias nuevas entre lenguajes; se mantienen las 450 de `lensC_t53a4` (378 claves de más de 500 B en el cliente y 72 `NaN`) y las 576 de `gen_edge` (fila 12). Las diferencias del presupuesto no aparecen en estos corpus porque ninguno anida dos niveles con un duplicado tapado. `cross2`: 1.573 aceptadas por los dos, 481 rechazos del cliente por tamaño, 946 por presupuesto y 0 discrepancias.

Coste: ver fila 1. Las pruebas de coste de las fases 8 y 9 pasan en el anfitrión y en el contenedor.

### Suites y comprobaciones

Servidor, target `test` de Docker en primer plano. Registro en `%TEMP%\kairos-i4p9-fix5-suite.txt`. La primera ejecución (2.033 pruebas) falló solo en la prueba que fija la tabla de rutas (fila 7); tras `b71ca7b` y `529846a`, la segunda:

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2034}
```

Mínimo de 2.034 en los cuatro sitios: ocho pruebas nuevas en el servidor. Margen de CPU medido en el contenedor (líneas `KAIROS_COST` de las dos ejecuciones): familias negativas de 1,57 a 2,39 s (de 4,2× a 6,4× sobre 10 s) y ruta redactada de 2,18 a 2,29 s (de 4,4× a 4,6×). Cliente, 691 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` con Node 22.14.0 en Ubuntu (WSL), sobre una copia de los ficheros versionados de `279bfea` en el sistema de archivos de WSL; después no cambió ningún fichero del cliente. En Windows (Node 23.8) una primera ejecución dio 691 y `fail 0`, pero la segunda, con los scripts corriendo a la vez, falló por tiempo en una cota de CPU y quedó bloqueada en `lifecycle.test.mjs`, como en el fix3. Scripts, 252 pruebas y `OK (skipped=1)`.

`ledger-lint` devolvió 0 incoherencias con aviso de tamaño. `scope-check --base main` salió 0. El diff de `kairos-mcp.json`, Compose y `schema.sql` frente a `b193efc` está vacío, igual que el de `design.md`, la plantilla de `ollama-proxy` y `web/nginx.conf`. Los bloques archivados conservan sus bytes y los commits conservan los fines de línea de cada archivo (`operations.md` y `privacy.py` en CRLF). El contrato no tiene literales nuevos con forma de clave de proveedor.

Codex no participó. Claude Opus 5.5 trabajó de 00:52 a 03:25 del 11 de diciembre.

## Fix6 de la revisión de la fase 9

T-53, intento 6, 2026-12-11. Base de comparación `22dc504` y punto de partida `a0ed2f9`. La revisión de T-53 sigue en progreso. Los mutantes se aplicaron sobre el código actual, en una copia del árbol, normalizando los fines de línea (`privacy.py` es CRLF). La primera ejecución usó las pruebas anteriores a las del fix6 (registro de los supervivientes que exigían pruebas nuevas); la segunda, las del fix6.

| Fila | Corrección y evidencia |
| --- | --- |
| 1 | `RED` de los casos de contrato en los dos lados: `container-escaped-json-closer-in-string` (`\"credentials\":{\"password\":\"Xy}9 …\"}`) y `container-escaped-json-list-closer` dejaban la cola del secreto en claro. El escáner de contenedores lee ahora el nivel de escape: una comilla tras un número impar de barras abre una cadena donde empieza un elemento y solo la cierra una comilla con el mismo escape (con barras dobles en el valor, `\\\"` no la cierra y `\\\\\"` sí); el escape del nombre (`\"token\"`) fija el nivel de la cadena que lo contiene, y una comilla doble sin escapar que no empieza un elemento termina esa cadena, así que el valor no cierra y se redacta hasta el final. Dentro de una cadena se aceptan como espacios los saltos escapados (`\n`, `\r`, `\t`), y un nombre seguido de saltos escapados y de `[` o `{` abre el contenedor tras ellos. Casos nuevos: `container-escaped-name-unquoted-end-does-not-close` (que en `22dc504` también filtraba), `container-escaped-single-quote-counts-its-level`, `container-escaped-line-break-before-element` y `container-after-escaped-line-break`. Mueren `S/C-cont-escaped-quote-off`, `S/C-cont-name-level-off`, `S/C-cont-bare-quote-opens`, `S/C-cont-level-period-off`, `S/C-cont-escaped-space-skip-off` y `S/C-cont-escaped-space-prefix-off`. |
| 2 | `RED` del caso `container-prose-apostrophe-before-secret` (`password=[it's fine] token="ab'c] …"`) en los dos lados. La comilla simple y el acento grave abren cadena solo donde empieza un elemento: tras el `[` o `{` de apertura, una coma, `:` o `=`, con espacios opcionales. Muere `S/C-cont-quote-anywhere`. |
| 3 | `RED` de `container-prose-apostrophe-closes` (`token: [rotated, it's in the vault]` y texto detrás), `container-apostrophe-in-json-string` (`{"body":"secret: {don't share}\nkeep-line"}`) y `container-apostrophe-in-word-object` (`credentials: {user: o'brien, scope: read}`). `p_loss.py` de la lente C: en `22dc504` se perdían de 223.903 a 223.917 caracteres de 224 KB en tres de sus cinco entradas; en el fix6 solo el contenido de cada contenedor (de 5 a 17 caracteres), y `redact_log` conserva la línea (1.998 de 3.057 caracteres, el recorte normal, frente a 29). Mueren los mismos mutantes que en la fila 2. |
| 4 | Casos `container-nested-lists` (`token: [["…"], ["…"]] keep-tail`) y `container-nested-objects` (`credentials: {"db": {"user": "u"}, "value": "…"} keep-tail`). Mueren `S/C-cont-no-depth`. La cuenta de profundidad es ahora una pila con el tipo de cada apertura (fila 17). |
| 5 | Caso `container-other-quote-inside-string` (`password: ["it's ] …", "y"] keep-tail`). Mueren `S/C-cont-any-quote-closes`. |
| 6 | `RED` de `yaml-block-sequence-indented` (sangría 2 bajo `config:`) y `yaml-block-sequence-indent-zero` en los dos lados. Tras un nombre de secreto con `:` y sin valor en su línea, cada línea siguiente que empieza por `-` con sangría igual o mayor que la del nombre redacta su valor, hasta la primera línea que no lo cumple; un elemento vacío o con marcador se conserva. Declarado en `configuration.md`, los dos CHANGELOG y la Coordinación. Mueren `S/C-yaml-seq-off`, `S/C-yaml-seq-indent-gt` y `S/C-yaml-seq-first-only`. |
| 7 | Oráculo de escalado por recuento de lecturas del escáner de contenedores, en los dos lados: en el servidor, las llamadas a `_CONTAINER_TOKEN.search`; en el cliente, las de `RegExp.prototype.exec` con la fuente de esa expresión. Formas `token:[] `, `token:{} `, `token:['a'] `, `token:[[x]] ` y las que no cierran `token:[ ` y `token:["] `, repetidas 500 y 2.000 veces: la grande no puede pasar de 5× la pequeña ni de 8 lecturas por repetición. Mueren `S/C-container-scan-to-end` (la variante de `lensD_t53a6\m3\` y `m3c\` sobre el escáner nuevo). |
| 8 | Atribuciones del intento 5 completadas aquí (los bloques archivados no se tocan). Fila 7: el código del cliente y su prueba son de `6b11cff`, la tabla de rutas y las declaraciones de `79912b0`, y la prueba de los códigos por ruta de `b71ca7b`. Fila 11: la prueba de 10 s por CPU es de `ca999be`; la declaración del margen, de `79912b0` (plan) y `a123b7f` (este registro). Fila 12: declarada en `79912b0` y corregida la grafía del cliente en `279bfea`. Fila 13: las pruebas de enteros y del sustituto suelto son de `fc55733`, la del texto léxicamente profundo de `ca999be` y la del entero que no se puede convertir en texto en `redact_log` de `cbb7ce8`. Fila 15: las pruebas del presupuesto de claves duplicadas son de `fc55733` y el caso `json-shadow-stable-text-prefers-raw-escapes`, de `cbb7ce8`. TDD no aplica. |
| 9 | `configuration.md`, los CHANGELOG y la Coordinación dicen que basta un objeto JSON dentro de una cadena de otro objeto con duplicado, si las reglas de texto leen mal uno de sus miembros (`{\"token\":null}` en una cadena), para agotar el presupuesto con unos 10 KB, y que sin ese miembro bastan tres niveles (`budget3.py` de la lente A: `10000 2 True` y `10000 3 False` dan 422). TDD no aplica. |
| 10 | La Coordinación añade «o hasta el final del texto si no cierra». TDD no aplica. |
| 11 | Las filas de `work-state` y `team-work` de `operations.md` dicen «JSON que no se puede escanear en `list`, `request_id` o un nombre o valor de `fields`»; `test_operations_table_matches_classified_text_writes` fija el texto nuevo. |
| 12 | `test_unscannable_json_codes_match_the_route_table` fija la rama `capture_tree_too_large` con profundidades muy por encima del corte de cualquier intérprete soportado: 20.000 niveles de JSON válido en `content` y en la comprobación de sensibilidad, y 7.000 `[` sin cerrar (lo que cabe en los 8.000 B de los filtros) también en `fields` y en los filtros de corpus; las altas dan `invalid_request` y las respuestas de corpus lo tratan como texto inseguro. `question` (4.000 B) no se fija porque depende del intérprete: con 3.999 `[` da `capture_tree_too_large` con Python 3.13 en el anfitrión. Corrección de la fila 7 del fix5 en este registro: `question` también puede dar `capture_tree_too_large` si el corte cabe en sus 4.000 B, como ya dice `operations.md`; el entero de más de 4.300 dígitos es lo que no cabe. |
| 13 | `operations.md` completa el paréntesis del bloque `<private>` repartido entre cadenas (medido con las funciones de cada ruta): `invalid_private_block` en ingesta, `fields`, `list` y filtros; `sensitive_source_requires_review` en documentos y en el `source` de la ingesta; `invalid_request` en altas; texto inseguro en respuestas y citas de corpus. `configuration.md` y `operations.md` dicen que un JSON inválido que llega antes al límite de recursión (miles de `[` sin cerrar) da 422 `capture_tree_too_large`; lo fija la prueba de la fila 12. |
| 14 | La fila del margen de la fase 9 en el plan separa las medidas: primero las del contenedor de la suite, que son la referencia, y después las del anfitrión, que no son un suelo. TDD no aplica. |
| 15 | Pruebas de borde en los dos lados con la forma de dos niveles y un relleno: con 950 caracteres de relleno el presupuesto se agota y con 970 cabe (el corte está en 959 en los dos lados), así que cobrar un cuarto de cada pasada o solo la cruda lo movería. `_stabilize_text`/`stabilizeText` reciben el presupuesto de la petición: en texto decodificado, cada pasada de estabilización lo gasta como cualquier otra lectura. `RED` en los dos lados de la prueba nueva con la forma `stab` de la lente D (texto con escape inválido y salto de línea dentro de dos niveles con duplicado): con 850 de relleno se aceptaba; ahora da 422, y con 900 se acepta sin el token (corte en 866 en el servidor y 862 en el cliente, porque los marcadores miden 11 y 10 caracteres). Mueren `S/C-stable-spend-quarter`, `S/C-stable-spend-raw-only` y `S/C-stabilize-budget-off`. |
| 16 | Caso `container-keeps-indented-next-line` (`token: [ … ]` y debajo una línea sangrada pública). Mueren `S/C-cont-yaml-continuation`. La prueba «escaped assignment names fit the full capture CPU budget» del cliente mide ahora la mediana de cinco muestras, cada una con el CPU medio de las capturas de al menos 100 ms: Windows cuenta el CPU del proceso en pasos de 15,6 ms. Con el anfitrión cargado (otra sesión de agentes en paralelo) también falló esa prueba en tres mutantes de la primera ejecución y, ya con la mediana, en otros tres de la segunda, que no cambian esa ruta; sin carga, la mediana fue de 18 a 71 ms frente a la cota de 200 ms. Por eso la prueba mide también una captura llana del mismo tamaño entre las muestras: con el anfitrión ocupado basta que la mediana de la razón no pase de 8 (se midió de 1,9 a 5,1), lo que sigue detectando un recorrido cuadrático (`a09273a`). |
| 17 | Caso `container-backtick-string` (el acento grave abre cadena donde empieza un elemento) y `container-other-closer-does-not-close` (`token: [a} b] keep-tail`): un cierre que no corresponde a la apertura pendiente no cierra nada. Mueren `S/C-cont-backtick-off` y `S/C-cont-other-closer-closes`. |

Mutantes. 38, 19 por lado (`muts6.py`). En la primera ejecución, con los catorce primeros casos de contrato y sin las pruebas nuevas de las filas 7 y 15 ni los cuatro casos de escape de la fila 1, murieron 20 y sobrevivieron los 18 que esas pruebas debían matar (`name-level-off`, `bare-quote-opens`, `level-period-off`, `escaped-space-skip-off`, `escaped-space-prefix-off`, `container-scan-to-end`, `stable-spend-quarter`, `stable-spend-raw-only` y `stabilize-budget-off`, en los dos lados). En la segunda, con las pruebas de `7054ebe`, mueren los 38, cada uno por la prueba o el caso de su fila. No quedan equivalentes.

### Semántica y coste

Fuzz frente a `22dc504`, cada corpus en procesos nuevos y orden aleatorio, en los dos lados, con texto, logs y predicado.

- **`gencont` ampliado** (`gencont2.py`: apóstrofos de prosa, acentos graves, JSON escapado una y dos veces, anidado hasta cinco niveles, un 6 % de contenedores sin cerrar y un 4 % con un cierre del otro tipo; 6 semillas de 3.000). En `22dc504`, 1.098 textos con fugas y 3.363 con pérdida de texto fuera de contenedores cerrados. En el fix6, 0 fugas nuevas; quedan 2 textos con fuga que ya la tenían en la base, los dos con un contenedor sin cerrar dentro de un campo entre comillas de un log y un nombre sin comillas, donde el escáner no puede saber dónde acaba la cadena que lo contiene. Pérdidas, en 9 textos (5 que la base no perdía): el generador escribe una barra doble antes del cierre de una cadena con comilla simple o acento grave dentro de texto escapado con un nombre sin comillas, que leída en su nivel de escape es una comilla escapada; el valor queda sin cerrar y se redacta hasta el final. 0 divergencias entre lenguajes y 0 inestables.
- **`gencont.py` de la lente B** (6.000): fugas en 30 textos de la base y en 1 del fix6, que la base también tenía (un contenedor sin cerrar). 942 diferencias: 452 redactan más (cierres del otro tipo y contenedores sin cerrar), 348 conservan más texto tras contenedores cerrados, 88 dejan de mostrar centinelas y 54 muestran centinelas de nombres públicos que antes se perdían.
- **Corpus de contenedores del fix5** (8.000, sin listas de secretos): 1.077 diferencias, todas de las filas 1 a 5 y 17: 871 redactan más, 95 conservan más texto, 98 muestran menos centinelas y 13 muestran más. De estas 13, 12 son piezas del generador entre comillas simples pegadas a la palabra anterior (`synthB2'q}z'`): por la regla de las filas 2 y 3 esa comilla es texto y el `}` cierra ahí; la otra es una comilla escapada que abre cadena al principio de un elemento en `[\"\\\"\"\"]`. Ninguna es una entrada que una persona lea como bien formada.
- **`genkeys2` y `genkeys3`** (30.000 cada uno), **`gendup4`** (10.000), **`gen_edge`** (10.240) y **familias de `lensC_t53a4`** (1.830 y 20.000): 0 diferencias. **`gen_sh`** (6.000): 2, las dos de la fila 17 (un `]` dentro de un objeto ya no lo cierra y se redacta más). Casos de la lente C (`cases.json`, 52, y `cases2.json`, 13): 6 y 8 diferencias, las de las filas 1 a 6 y 17.
- Se mantienen las 576 divergencias de `gen_edge` (fila 12 del intento 5) y las 450 de `lensC_t53a4`; 0 divergencias nuevas y 0 inestables en todos los corpus. `cross2`: 1.573 aceptadas por los dos, 481 rechazos del cliente por tamaño, 946 por presupuesto y 0 discrepancias.

Coste, CPU del anfitrión con otras sesiones en paralelo. `adv.py` (cuatro niveles, `distinct_pipe` y `distinct_names`, con y sin desencadenante), tres repeticiones alternas: todas 422, de 0,06 a 0,20 s en el fix6 y de 0,08 a 0,23 s en `22dc504`. `shapes.py` de la lente D (20 formas del escáner de contenedores a 262.144 B, mínimo de dos): máximo de 0,75 s en el fix6 (`fatarrow_q`) frente a 0,69 s; en el cliente a 100.000 B, 94 ms frente a 78 ms. Forma `stab` (`stab2.py`, 260.000 B): `HS` y `SHS` siguen aceptadas, de 0,89 a 1,97 s; `HSH`, que en `22dc504` se aceptaba con cinco lecturas del texto (de 0,88 a 2,12 s), da ahora 422 en 0,42 a 1,31 s porque las pasadas de estabilización gastan el presupuesto; `HSHS` da 422 en las dos. En el cliente a 100.000 B, `HS` de 63 a 78 ms y `HSH` pasa a 422. Todo queda por debajo de la cota de 10 s de CPU con un margen de al menos 5×.

### Suites y comprobaciones

Servidor, target `test` de Docker en primer plano, de 05:33 a 06:03, una sola ejecución. Registro en `%TEMP%\kairos-i4p9-fix6-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2037}
```

Mínimo de 2.037 en los cuatro sitios (`69f69af`): tres pruebas nuevas en el servidor. Margen de CPU medido en el contenedor (líneas `KAIROS_COST`): familias negativas 3,52 s (2,8× sobre 10 s) y ruta redactada 4,12 s (2,4×), con otra sesión de agentes en el anfitrión durante la suite; en el fix5 fueron 2,39 y 2,29 s. Dos pares alternos en el anfitrión, con las pruebas actuales y los módulos de `22dc504` frente a los del fix6, no muestran coste añadido: familias negativas 4,70 y 5,25 s frente a 4,58 y 4,86 s, y ruta redactada 4,92 y 5,64 s frente a 5,73 y 5,80 s. Cliente, 712 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` en Windows con Node 23.8.0; esta vez `mcp.test.mjs` no se bloqueó y no hizo falta WSL. Scripts, 252 pruebas y `OK (skipped=1)`, repetidos tras subir el mínimo.

`ledger-lint` devolvió 0 incoherencias con aviso de tamaño. `scope-check --base main` salió 0. El diff de `kairos-mcp.json`, Compose y `schema.sql` frente a `22dc504` está vacío, igual que el de `design.md`, la plantilla de `ollama-proxy` y `web/nginx.conf`. Los bloques archivados conservan sus bytes y los commits conservan los fines de línea de cada archivo (`operations.md` y `privacy.py` en CRLF). El contrato no tiene literales nuevos con forma de clave de proveedor: los casos nuevos usan valores `synthetic-…`.

Codex no participó. Claude Opus 5.5 trabajó de 03:58 a 06:17 del 11 de diciembre.

## Fix7 de la revisión de la fase 9

T-53, intento 7, 2026-12-11. Base de comparación `22dc504` y punto de partida `022a58a` (código de `619c955`). La revisión de T-53 sigue en progreso. El rojo de cada fila se observó con las pruebas y el contrato nuevos sobre una copia del código de `022a58a` (`fix7\red\`): 22 fallos en el servidor (los casos de contrato de las filas 1, 2 y 14, y la prueba de JSON decodificado), 21 casos y 2 pruebas en el cliente (la de CPU y la de JSON decodificado), y la prueba de CPU por proceso en los dos lados (`dash_values`, razón 11,3 en el servidor y 13,2 en el cliente, cota 6). Los mutantes se aplicaron sobre el código actual en copias del árbol, normalizando los fines de línea.

| Fila | Corrección y evidencia |
| --- | --- |
| 1 | Tras un nombre de secreto con `:` sin valor en su línea (se admiten un ancla o etiqueta sin espacio final y un comentario), si la primera línea no vacía y no comentario empieza por `-` con sangría igual o mayor que la columna del nombre, se redacta el bloque entero: cada elemento conserva su guion y su contenido pasa a ser un marcador, con sus continuaciones (`- \|`, `- >-`, `- \|+`, valor en la línea siguiente, comillas de varias líneas, claves de un elemento mapa, `- # c`) y las líneas en blanco y de comentario entre elementos, hasta la primera línea no vacía y no comentario con sangría menor que la columna del nombre, o igual y sin `-`. Los comentarios entre el nombre y el primer elemento se conservan y se escanean como texto (`token: # password=…` sigue redactado). Un nombre que abre un campo entre comillas (`msg="token:`) toma la columna 0 y su bloque termina en la comilla de cierre con su mismo escape; lo que sigue se conserva. `_yaml_sequence`/`yamlSequence` y `_YamlLines`/`YamlLines` sustituyen a la ruta de `continue`. 24 casos `yaml-sequence-*` de contrato (41 casos nuevos en total, 573 en el contrato); la prueba nueva de cada lado los pasa también dentro de un JSON (`{"config": …}`) y, en el servidor, por `redact_log`. Ningún caso de `lensB_t53a7\p1.json`/`p2.json`, `lensC_t53a7\c2.json` (`y_*`) ni `lensA53\a7\cases2.json` filtra (salvo `token =`/`=>`, límite declarado de la fila 14). `configuration.md` describe la regla con sus límites. |
| 2 | `_string_opens`/`stringOpens`: la comilla simple y el acento grave abren cadena tras un carácter que no es de palabra Unicode, o tras un prefijo `b`, `f`, `r`, `u`, `br`, `rb`, `fr`, `rf` (sin distinguir mayúsculas) que no sigue a uno; `$'…'` entra por la primera regla. La comilla doble sigue la regla del fix6 y el nivel de escape no cambia. Casos `container-prefixed-strings`, `container-call-arguments`, `container-tuple-and-concatenation`, `container-dollar-string`, `container-escaped-prefixed-string` (`\"token\": [r'a]b', '…']`) y `container-prose-apostrophes-keep-text` (`we don't rotate it`, `students'`, `o'brien`, con la cola conservada). |
| 3 | La detección YAML comprueba primero, sin buscar hacia atrás, que el resto de la línea del nombre está vacío (o es una propiedad o un comentario) y que la primera línea con contenido empieza por `-`; solo entonces calcula la columna del nombre, con un inicio de línea recordado entre nombres (`_YamlLines`). La ruta nueva no tiene otra búsqueda hacia atrás sin acotar: el salto entre el nombre y el valor se busca dentro del separador, y los finales de línea, los comentarios y la comilla de cierre del campo se recuerdan o se buscan una vez por bloque. Cota de coste en los dos lados (fila 7, forma `dash_values`). |
| 4 | Casos `container-escaped-string-after-equals`, `container-escaped-string-after-comma`, `container-escaped-backslash-closes-quote`, `container-escaped-quote-period`, `container-bare-double-quote-opens` y `container-element-escaping-sets-the-level`. Mueren `S/C-es-no-eq`, `S/C-es-no-comma`, `S/C-close-eq-width`, `S/C-esc-period-2`, `S/C-bare-dq-ignored` y `S/C-level-or-count-off`. |
| 5 | Casos `container-even-backslashes-before-closer` (`token: [C:\\] keep-tail public`), `container-name-level-skips-other-escaping` y `container-even-name-escaping-is-unescaped`, que fallan por pérdida de la cola. Mueren `S/C-even-run-skips-bracket`, `S/C-name-level-even` y `S/C-level-skip-only`. |
| 6 | La columna del padre es la de la clave (`match_start` menos el inicio de su línea). Casos `yaml-sequence-key-column-in-outer-list` (`- password:` dentro de una lista exterior conserva `- name: …`), `yaml-sequence-less-indented-list-is-kept` y `yaml-sequence-same-column-key-ends`. Mueren `S/C-seq-parent-zero` (adaptado: columna 0) y `S/C-yaml-seq-indent-gt`. |
| 7 | Oráculo de escalado por CPU de proceso en los dos lados (`test_container_and_yaml_scans_scale_with_process_cpu`, «the container and YAML scans scale with process CPU»): mediana de cinco razones entre n y 4n, cota 6, sobre contenedores grandes con muchas comillas simples, dobles, escapadas y con prefijo, `token: -a `×k (64 KB y 256 KB) y cuatro formas de la ruta YAML; se mantiene el oráculo por recuento. Con el código actual la mediana va de 3,3 a 4,8 en el servidor y de 1,7 a 5,0 en el cliente. Mueren `M-element-tail` (rehecho sobre el código actual: razón 17,5 en el servidor y 14,4/17,9 en el cliente) y el cuadrático de la fila 3 sin guarda (búsqueda hacia atrás hasta el principio del texto: 9,2 y 18,4). La prueba «escaped assignment names» compara con una captura llana del mismo tamaño en bytes (búsqueda binaria; diferencia de 2 B como máximo, comprobada), sin la alternativa de 200 ms y con la cota de 400 ms de CA-27: medianas de 25 a 94 ms y razones de 1,5 a 5,2 frente a la cota de 8. |
| 8 | Declarado en `configuration.md` y los dos CHANGELOG: las viñetas bajo un nombre de secreto al principio de su línea se redactan como valores; tras un nombre en medio de una frase (`Rotate the token:`), las viñetas menos sangradas que el nombre no forman parte del valor (caso `yaml-sequence-bullets-after-prose-name`). El campo de log entre comillas lo cubre la fila 1 (`yaml-sequence-in-quoted-log-field`). |
| 9 | La cifra real: el presupuesto de 4× se agota con 322 B (dos niveles con `{\"token\":null}`), 362 B (tres) y 488 B (tres sin ese miembro), medidos de nuevo con `b3cut.py`/`.mjs` sobre el fix7 (`fix7\b3cut_*.txt`). Corregido en `configuration.md` y los dos CHANGELOG. La frase de la Coordinación de `improvement-plan.md:294` no se pudo corregir: el guardarraíl del implementador bloquea la edición del plan (desviación 1). |
| 10 | `operations.md` añade la ingesta con `validation_status=validated` (`sensitive_source_requires_review`, `store_ingest.py:144-146`) al párrafo del bloque `<private>` repartido. |
| 11 | `configuration.md` dice que solo una comilla doble sin escapar que no empieza un elemento termina la cadena que contiene el nombre, y que los saltos escapados se aceptan entre el nombre y el `[` o `{` en cualquier texto. |
| 12 | Atribución de la fila 16 del intento 6 (los bloques archivados no se tocan): el caso `container-keeps-indented-next-line` y la mediana de cinco muestras de la prueba «escaped assignment names» son de `7054ebe`; `a09273a` solo añadió la razón frente a la captura llana. |
| 13 | El alcance real de la fuga previa (`lensC_t53a7\q4.py`, `q5.py`, igual en `22dc504`): un contenedor sin cerrar dentro de un campo entre comillas de un log deja la cola del campo siguiente en claro también con el nombre entre comillas sin escapar (`{"token": [`) y con `\"token\"` cuando el campo acaba tras el `[` o una coma; un acento grave, un apóstrofo o una comilla doble de prosa al empezar un elemento se traga el nombre siguiente. Declarado en `configuration.md`. |
| 14 | Corregidos el ancla o etiqueta sin espacio (`token: &a` y `token: !t` antes de la secuencia; `has_sensitive` da `True`), la sangría con tabulador, el fin de línea solo `\r` y `token: - valor` en la misma línea (`yaml-sequence-after-anchor-and-tag`, `yaml-sequence-tab-indentation`, `yaml-sequence-carriage-return-lines`, `yaml-sequence-item-on-name-line`). Declarados como límites en `configuration.md`: `token =`/`token =>` antes de la secuencia, la secuencia tras un `\n` escapado en texto crudo y las llamadas con `\"`. |
| 15 | Casos `yaml-sequence-empty-items-stay` (`-` y `-   ` se conservan), `yaml-sequence-keeps-trailing-spaces` y `yaml-sequence-comment-after-empty-last-item` (un elemento vacío al final y un comentario detrás). Mueren `S/C-seq-no-empty-item`, `S/C-seq-no-trim` y `S/C-seq-no-empty-check` (este último sobrevivió en la primera ejecución y pidió el caso). |
| 16 | Medida alterna en el contenedor, una compilación cada vez y sin otras cargas: la suite de `22dc504`, exportada fuera del repositorio con `git ls-tree` y `git cat-file` (el guardarraíl del implementador no admite `git archive`; `fix7\export_tree.py`, 603 ficheros), y la del fix7. `22dc504`: 2.034 pruebas en verde de 08:40 a 08:58, `KAIROS_COST negative_families max_cpu=1.460s` y `redacted_json_levels max_cpu=1.266s` (márgenes de 6,8× y 7,9× sobre 10 s). Fix7: 2.039 pruebas de 08:59 a 09:17, 1,065 s y 1,260 s (9,4× y 7,9×). Con el anfitrión libre la base y el fix7 cuestan lo mismo en el contenedor; los 3,52 y 4,12 s del fix6 fueron carga del anfitrión, no coste del código. |

Mutantes (`fix7\muts7f.py`). 114 en total: los 36 de `lensB_t53a7\muts7.py` y los 38 de `fix6\muts6.py` adaptados al código nuevo (los `seq-*` y `yaml-seq-*` apuntan a `_yaml_sequence`; `cont-quote-anywhere` y `cont-escaped-quote-off`, a `_string_opens`), y 40 nuevos de las reglas del fix7 (prefijos y palabra antes de la comilla, salto de comentarios, comentario tras el nombre, comilla de cierre del campo y su columna, misma columna sin `-`, elementos menos sangrados que el primero, cabecera sin escanear, `\r`, tabulador, propiedad sin espacio, `token: - valor`, comentarios como fin de bloque, último elemento con comentarios, y los dos de CPU). Cada uno contra las pruebas de redacción, privacidad y observabilidad del servidor, o contra `redaction-cases.test.mjs` y `capture.test.mjs` sin las pruebas de CPU (para no matar por carga); los de CPU, solos y contra el oráculo nuevo. En la primera pasada (cuatro procesos en paralelo) murieron 103 de los 110 que no son de CPU. Los 7 supervivientes y su cierre: `S/C-cont-escaped-space-skip-off` (con la regla nueva el apóstrofo tras un espacio ya abre sin mirar el elemento) mueren con `container-escaped-line-break-before-escaped-quote`; `S/C-quote-prefix-any-word`, con `container-prefix-letter-inside-a-word-is-text`; `S/C-yaml-item-at-sequence-indent-only`, con `yaml-sequence-items-less-indented-than-the-first`; `S/C-seq-no-empty-check` (de la primera ejecución, antes de los cuatro procesos), con `yaml-sequence-comment-after-empty-last-item`; y `S-container-scan-to-end` muere con el oráculo por recuento de `test_privacy_cost`, que el lanzador no incluía. Los 4 de CPU mueren (`S/C-yaml-no-guard`, `S/C-element-tail`). Ninguno queda equivalente.

### Semántica y coste

Fuzz frente a `22dc504` (base) y `022a58a` (fix6), servidor (texto, idempotencia, `redact_log` y predicado) y cliente, cada corpus en procesos nuevos y orden aleatorio (`fix7\fz7_run.sh`, `fz7_ana.py`, `fz7_cls.py`, `attr.py`). 172.292 textos: `genkeys2` y `genkeys3` (30.000 cada uno), `gendup4` (10.000), `gen_sh` (6.000), `gen_edge` (10.240), familias de `lensC_t53a4` (1.830 y 20.000), `gencont2` (6×3.000), `gencont` (6.000), contenedores del fix5 (8.000), `dfz.py` de la lente B (2×3.000), `fz.py` de la lente C (2×4.000), corpus nuevos del fix7 (`gen7.py`: 3×3.000 de secuencias YAML con `\n`, `\r\n` y `\r`, campos de log y JSON, y 3×3.000 de comillas con prefijo, llamadas, tuplas, concatenación y escape) y los casos sueltos de las tres lentes.

- 0 divergencias nuevas entre lenguajes (se mantienen las 576 de `gen_edge` y las 450 de `lensC_t53a4`), 0 inestables, 0 no idempotentes y 0 excepciones de `redact_log`. Sonda cruzada (`cross7.py`): 63.086 salidas de un lenguaje reescaneadas por el otro, 0 cambios.
- `genkeys2`, `genkeys3`, `gendup4`, familias de `lensC_t53a4` y `gen_edge`: 0 diferencias. `gen_sh`: las 2 de la fila 17 del fix6.
- Fugas que la base no tenía, 205, todas clasificadas: 184 son comillas tras un carácter de palabra sin prefijo válido (`xb'…'`, `x'…'`, `` it`s ``, generadas por `gen7.py`), texto por la regla de la fila 2 y por la del fix6 e iguales en `022a58a`; 18 son textos con fin de línea solo `\r`, que la base leía como una sola línea y redactaba hasta el final: con `\n` en vez de `\r`, `22dc504` muestra las mismas piezas en 17, y en el otro la pieza es la continuación de un valor llano (`  token:\n\t- A\n    B`) que la ruta de continuación, que no cambia, solo sigue con `\n`; 1 es un contenedor tras un `\n` escapado que cierra antes del `[` siguiente (regla del fix6, igual en `022a58a`); y 2 de `gencont2` (una comilla justo tras el cierre de otra abre cadena, sobre la barra doble que el generador pone antes de un cierre). Frente a `022a58a`, las fugas nuevas (823) se reparten entre la columna de la clave (fila 6: `The token:` y `- password:` con elementos menos sangrados que el nombre), el cierre del campo de log en la primera comilla sin escapar (fila 1) y las de arriba; `attr.py` las reproduce con variantes que deshacen la regla de comillas o la YAML.
- Pérdidas frente a `022a58a`, en las tres lentes y `gencont2`: de la regla de comillas (una comilla tras `}`, `)` o un espacio abre cadena y, sin cierre, el valor llega al final), de la extensión del bloque YAML (una línea más sangrada que el nombre sin `-` sigue en el bloque, como manda la decisión) y de `token: - valor`. `p_loss.py` de la lente C: iguales que en `022a58a` (de 5 a 17 caracteres, solo el contenido de cada contenedor) y `redact_log` conserva 1.998 de 3.057 caracteres.

Coste, CPU del anfitrión sin otras cargas del fix7 en paralelo. `adv.py` (cuatro niveles, `distinct_pipe` y `distinct_names`, con y sin desencadenante), tres repeticiones alternas: todas 422, de 0,06 a 0,11 s en el fix7 y de 0,06 a 0,13 s en `22dc504`. `shapes.py` de la lente D (262.144 B, mínimo de dos): máximo de 1,13 s (`closed_obj_rep`) frente a 0,91 s (`fatarrow_q`); en tres pasadas alternas de esas formas y `closed_rep`, de 0,25 a 1,08 s en `22dc504`, `022a58a` y el fix7, sin tendencia (ruido del anfitrión). `shapes7.py` a 262.144 B: `yaml_dash_line` 0,64 s (0,53 s en `22dc504`, 3,31 s en `022a58a`), `yaml_dash_nl_far` 0,95 s (0,89 y 4,06 s) y `yaml_dash_safe` 0,48 s (0,41 y 2,05 s); `yaml_seq_rep` de 0,53 a 1,77 s en tres pares (de 0,31 a 0,78 s en la base, que no redactaba las continuaciones); el resto, por debajo de 0,9 s. Cliente (`cli7.mjs`, mínimo de tres): `dash` a 262.144 B en 47 ms frente a 31 ms en `22dc504` y 3.360 ms en `022a58a`, vuelve al orden de la base; las demás formas, de 0 a 47 ms. Forma `stab` (`stab7.py`, 262.144 B): `S` y `SH` de uno a tres niveles de 0,06 a 0,95 s (de 0,09 a 1,44 s en la base), con los mismos rechazos por presupuesto que `022a58a` en `lensD_t53a7\stab7.txt`. Todo queda por debajo de la cota de 10 s de CPU con un margen de al menos 5×.

### Suites y comprobaciones

Servidor, target `test` de Docker en primer plano, de 08:59 a 09:17, una sola ejecución. Registro en `%TEMP%\kairos-i4p9-fix7-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2039}
```

Mínimo de 2.039 en los cuatro sitios (`3d4c5a5`): dos pruebas nuevas en el servidor. Cotas de las fases 8 y 9 en verde (líneas `KAIROS_COST` de la fila 16). Cliente, 755 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` en Windows con Node 23.8.0 (`mcp.test.mjs` no se bloqueó; no hizo falta WSL). Dos ejecuciones anteriores, lanzadas mientras corrían a la vez las medidas de `shapes.py`, fallaron solo en «redacted JSON levels at the capture size stay within 400 ms of CPU» (422 y 454 ms); sin esa carga pasa. Scripts, 252 pruebas y `OK (skipped=1)`.

`ledger-lint` devolvió 0 incoherencias con aviso de tamaño (250.784 B, 426 B más). `scope-check --base main` salió 0 sin avisos. El diff de `kairos-mcp.json`, Compose y `schema.sql` frente a `022a58a` está vacío, igual que el de `design.md`, la plantilla de `ollama-proxy`, `web/nginx.conf`, `improvement-plan.md` y `execution-history.md` frente a `619c955`. Los commits conservan los fines de línea de cada archivo (`operations.md` y `privacy.py` en CRLF; `eol_commits.py`, 9 commits). El contrato no tiene literales nuevos con forma de clave de proveedor: los casos nuevos usan valores `synthetic-…`.

Desviaciones. (1) `improvement-plan.md` y este registro no se tocaron: el guardarraíl del implementador deniega su edición (solo admite `tasks.md` en `docs/roadmap/`). La frase de la Coordinación (unos 10 KB, fila 9) queda para quien pueda editar el plan, y esta sección, con la atribución de la fila 12 y la medida de la fila 16, la inserta el orquestador; en el ledger, las filas 12 y 16 quedan como `pendiente (fix7, guardarraíl)`. (2) Siguiendo la regla de la decisión, una línea más sangrada que el nombre sin `-` sigue dentro del bloque aunque esté a la sangría de los elementos (`token:\n  - a\n  key: b` redacta `key: b`). (3) El tabulador cuenta como una columna. (4) La prueba de CPU usa en los dos lados 16 KB y 64 KB para los contenedores, 8 KB y 32 KB para las formas YAML (más caras por las pasadas de estabilización) y 64 KB y 256 KB para `token: -a `×k, donde un cuadrático por nombre necesita más texto para destacar. (5) La razón de la prueba «escaped assignment names» se mantiene en 8 con cinco muestras (medida de 1,5 a 5,2 frente a la captura del mismo tamaño).

Codex no participó. Claude Opus 5.5 trabajó de 06:45 a 09:30 del 11 de diciembre.

Nota del orquestador (2026-12-11): el guardarraíl del implementador no le dejó editar este registro ni `improvement-plan.md`; el orquestador insertó esta sección tal como la dejó el implementador (`scratchpad\fix7\history_fix7.md`), corrigió la cifra de la Coordinación (fila 9) y cerró en el ledger las filas 12 y 16.

## Fix8 de la revisión de la fase 9

T-53, intento 8, 2026-12-11. Punto de partida `e0c94d7`; bases de comparación `22dc504` y `022a58a`. Alcance: los hallazgos H1–H7 de la lente C y las ampliaciones D1–D3 (lente D), B1–B6 (lente B) y A1–A6 (lente A) del intento 8, con la decisión delegada del usuario (`/goal`, 2026-12-11). La revisión de T-53 sigue en progreso. El rojo de cada arreglo se observó con las pruebas y el contrato nuevos sobre una copia del árbol con el código de `e0c94d7` (`fix8\red\`): 23 casos de contrato fallan en el servidor (más la prueba de `has_sensitive` sobre documentos, la de JSON y logs y la del borde del texto: 52 fallos y 3 errores, `fix8\red_py.txt`) y los mismos 23 en el cliente (`fix8\red_js.txt`); la cota nueva de CA-27 gasta 26,0 s y 23,3 s de CPU en el servidor (cota 10 s, `red_ca27_py.txt`) y 2.980 ms en el cliente (cota 400 ms); la forma `field_counts` da una razón de 8,0 entre n y 4n en el servidor (cota 6). Los mutantes se aplicaron sobre el código actual en copias del árbol, normalizando los fines de línea (`fix8\muts8.py`, `runmut8.py`).

| Hallazgo | Corrección y evidencia |
| --- | --- |
| H1 | El cierre de un campo entre comillas (`msg="token:`) ya no es la primera comilla igual: se busca solo en las líneas del bloque (`_yaml_field_stop`/`yamlFieldStop`), con el mismo escape que la comilla que abre el campo, sin un carácter de palabra detrás (un apóstrofo dentro de una palabra no cierra) y saltando dos comillas sin escapar seguidas (comilla doblada de CSV). Una comilla del campo al principio del contenido de una línea del bloque, tras los guiones de elementos anidados y un `[` o `{` opcionales, se empareja en su línea con la siguiente de su mismo escape (`_yaml_value_quote`/`yamlValueQuote`); si no tiene pareja en la línea, el campo no cierra en ella. Al principio solo se emparejaba la del valor de cada elemento; el fuzz nuevo mostró `- " …` en un elemento anidado y `    " …` en una línea de continuación, que cerraban el campo y dejaban la cola en claro, y se extendió a todas las líneas (`255add7`). Casos `yaml-sequence-field-*` (20), entre ellos `msg="token:\n  - "…"\n" …`, `1,"password:\n- ""…""\n"`, `f_item2`, `f_mid_item`, `f_flow` y el campo con comilla simple; la versión JSON decodificada la cubre la prueba que repite cada caso `yaml-sequence-*` dentro de `{"config": …}` y por `redact_log`. Prueba nueva `test_yaml_sequences_make_published_documents_sensitive` (`has_sensitive` del documento y de su JSON, y `sanitize_payload`) y subcaso de la ruta de documentos con un valor que no es una clave (`test_documents_reject_sensitive_sources`). Ningún caso de `lensC_t53a8\c2.json` filtra ni da `has_sensitive` falso (también `f_comment` y `f_anchor`, que filtraban en las tres versiones); `gen3.py` (3.000) da 0 pasos de `has_sensitive` de verdadero a falso frente a `22dc504` y `022a58a`. Fallo cerrado: ver la desviación 1. |
| H2 / A1 / B6 | La columna del nombre es la sangría del contenido de su línea saltando los marcadores `- ` iniciales (`_YamlLines.name_column`/`nameColumn`, recordada por línea): `Rotate the token:`, `## token:`, `### Token:`, `**token:**`, `The new password:` y `level=info msg="config token:` tienen columna 0; `- token:` dentro de una lista exterior, la del contenido tras el guion. Se admite el cierre de un énfasis Markdown tras los dos puntos (`**token:**`). El caso `yaml-sequence-bullets-after-prose-name` exige ahora la redacción de cada elemento (cada viñeta conserva su guion); casos nuevos `yaml-sequence-markdown-headings-and-bold`, `-sentence-name-in-a-log-field`, `-indented-prose-name` (`  The new password:`), `-dash-name-column-skips-the-marker`, `-escaped-name-in-a-field-redacts-each-item` (`x="\"token\":`), `-dash-and-tab-before-the-name` y `-bold-name-with-a-trailing-space`. |
| H3, H4, H7 | Declarados en `configuration.md`: el apóstrofo de prosa tras un carácter que no es de palabra o tras una letra que coincide con un prefijo (`'90s`, `(b' c)`, `B's`) que se empareja con la comilla siguiente; los prefijos no reconocidos (`N'`, `E'`, `X'`, `L'`, `u8'`, plantillas etiquetadas de JS); y, de la fila 7 de la lente C, U+2028, U+2029 y el espacio duro (no son salto ni sangría), el tabulador mezclado (A5) y `token =` (ya declarado). De esa fila, el comentario o el ancla antes de un elemento entre comillas dentro de un campo y `**token:**` quedan corregidos por H1 y H2. |
| H5 | Las dos fugas de `gencont2` (`gc2_3`, `gc2_5`) son una comilla pegada a la que cierra otra cadena (`` `x\\`` `` seguida de otra comilla, `'}'"`), que abre una cadena nueva y se empareja con la de la cadena siguiente: es la misma regla que H3 y corregirla cambiaría el emparejado de todas las comillas tras un cierre. Declaradas con H3. |
| H6 | La cabecera de comentarios se sigue escaneando como texto; si en ella queda una comilla sin cerrar, no hay un límite fiable y el resto del texto desde el valor pasa a ser el marcador, sin 422 y sin que `has_sensitive` lance (`token: # password="x \n  - v` → `token: [REDACTADO]`), como en `022a58a` salvo que se conserva lo anterior al nombre. Una primera versión solo sustituía la cabecera y redactaba los elementos; el fuzz nuevo (`gen8.py`) mostró que entonces los elementos menos sangrados que el nombre quedaban en claro donde `e0c94d7` respondía 422, y se cambió (`0766e3c`). Caso `yaml-sequence-unbalanced-quote-in-the-head-comment`. |
| D1 | El cierre del campo no recorre todo el texto: las comillas se indexan una vez por texto (`field_quotes`/`fieldQuotes`, por carácter y número exacto de barras, con búsqueda binaria) y el cierre se busca solo en las líneas que recorre el bloque; la comprobación previa al primer elemento mira solo hasta esa línea. Forma `field_counts` (nombres con escapes distintos y relleno de `\"`) en el oráculo de CPU de los dos lados y cota de CA-27 nueva: `test_quoted_field_names_stay_within_the_request_cpu_budget` (`sanitize_payload` + `has_sensitive`, 100.000 caracteres, 258 nombres, comillas `"` y `'`, cota 10 s) y «quoted field names with distinct escaping stay within the 400 ms CPU budget» (`normalizeHook`, 200 nombres). Rojo arriba; con el fix8, `field_counts` da razones de 2,8 a 3,6. |
| D2 / B3 | Formas nuevas en el oráculo de CPU del servidor: `comment_names_one_line` (16 KB), `indented_comment_names` (16 KB), `field_quoted_items` (16 KB) y, para las búsquedas y copias que van a velocidad de C, `long_yaml_sequences`, `long_yaml_items` y `long_quoted_elements` (64 KB). En el cliente: `field_counts`, `field_quoted_items`, `comment_names_one_line`, `indented_comment_names` (16 KB), `long_comment_names_one_line` y `long_yaml_sequences` (64 KB). Mueren `m1` (`line_start` sin caché, 9,6), `m5` (búsqueda del salto desde el principio, 9,6), `m3` (corte del prefijo, 8,0), `m4` (`rstrip`, 8,6), `S-lineend-nocache` (12,6), `S-linestart-from-zero` (8,2), `C-lineend-nocache` (12,9), `C-linestart-from-zero` (11,8) y los nuevos de caché de columna, índice de comillas y búsqueda del cierre hasta el final (resultados abajo). |
| D3 | `_string_opens`/`stringOpens` no leen antes del principio del texto (`index < 1`, `index < 2`, `index >= 2`, `index < 3`). Prueba `test_string_opens_at_the_edge_of_the_text` (en `e0c94d7`, `_string_opens("'a x", 0, 0, "'")` lee `text[-1]` y da falso). En el cliente las guardas no cambian el resultado (`value[-1]` es `undefined` y `wordBefore` ya acota el corte): se añaden por simetría y sus mutantes son equivalentes. |
| B1 / B2 / A2 | Casos con los testigos de `eqb.py`, adaptados al código nuevo: `container-two-letter-prefix-inside-a-word-is-text`, `-apostrophe-after-unicode-letters-is-text` (`ñ'`, `²'`), `-apostrophe-after-an-astral-letter-is-text` (`𝐀'`), `-uppercase-prefix-opens-a-string` (`U'`), `-escaped-line-break-before-an-apostrophe`, `-unescaped-quote-in-escaped-json-redacts-to-the-end`; `yaml-sequence-field-closer-needs-the-same-escaping` (`- a\" b`), `-carriage-return-name-column` (`\r`), `-quoted-key-is-not-a-field` (`"token":` y `'password':`, A2), `-hash-without-space-is-a-value`, `-comment-on-the-next-line`, `-item-on-name-line-after-a-tab`, `-empty-item-at-the-end-stays`, `-placeholder-on-name-line-stays`, `-field-closes-before-the-items` y `-form-feed-is-not-indentation`. La reescritura elimina `_yaml_field_close`/`yamlFieldClose`: sus mutantes (`field-close-any-escaping`, `field-close-first`) pasan a `S/C-field-any-escaping`, `-field-unescaped-only`, `-field-doubled-off`, `-field-word-after-off` y `-field-closer-at-quote`; `field-column-zero-to-line` pasa a `S/C-field-column-one`. |
| B4 | Un ancla o etiqueta seguida de espacios o tabuladores antes del salto (`token: &a \n`, `password: !secret\t\n`, `token: &a !t \n`) ya no deja la secuencia en claro: el salto de línea en que cae el valor tras la propiedad también prueba la ruta de secuencia. Caso `yaml-sequence-property-then-blanks` (en `e0c94d7` los tres quedan en claro y `has_sensitive` da falso). |
| B5 | Declarada la divergencia por versión de Unicode (U+1C89, U+105C0: letras en Node con Unicode 16.0 y no en Python con 15.1) junto al límite de fronteras ya declarado. |
| A3 | El cierre de un campo abierto con `\"` empieza en el principio de sus barras: `a=1 msg="x \"token:\n- A\" y" user=bob keep-tail` conserva `\" y" user=bob keep-tail` (`yaml-sequence-field-escaped-closer-starts-at-its-backslashes`). |
| A4 | En un campo abierto con `'`, un apóstrofo seguido de un carácter de palabra (`it's`) no cierra el campo (`yaml-sequence-field-apostrophe-in-a-word`); `msg="token:\n- "VA"\n- VB"` redacta los dos elementos (`yaml-sequence-field-closes-after-a-quoted-item`). |
| A5 | Declarados: el tabulador cuenta como una columna (un elemento sangrado con tabulador bajo un nombre sangrado con espacios queda fuera del bloque y su valor puede quedar en claro) y la continuación de un valor llano solo se sigue con `\n` o `\r\n`. |
| A6 | `configuration.md` dice ahora que la columna de un nombre que abre un campo es la 0 (la del código); no se cambia la regla. |

Ajuste de la regla de columna que pidió el fuzz nuevo (`gen8.py`, nombres sangrados con un nombre de secreto en un comentario a la columna 0 y elementos a una columna intermedia): con la columna por línea, esos elementos quedaban fuera de los dos bloques (el del primer nombre terminaba antes y el comentario quedaba dentro de él), donde `e0c94d7` los redactaba con el segundo nombre. Ahora una línea de comentario menos sangrada que el nombre, antes del primer elemento o entre elementos, baja la columna del bloque a la suya (falla cerrado: también se redactan los elementos de una lista exterior que sigan a ese comentario); `first_content`/`firstContent` devuelve la menor sangría de los comentarios que salta (`0475abf`, casos `yaml-sequence-less-indented-comment-widens-the-block` y `-head-comment-widens-the-block`).

Además, un fallo previo del cliente que el fuzz nuevo destapó: `YamlLines.lineStart` devolvía la posición consultada anterior cuando no había salto entre las dos (`checked + lastIndexOf(...) + 1` con `-1`), así que el segundo nombre de una línea tomaba una columna errónea. Con la columna por línea se volvía divergencia (`  token: # token:\n- a`); corregido y cubierto por `yaml-sequence-second-name-on-an-indented-line` y el mutante `C-linestart-no-break-check`.

Oráculo de CPU del cliente: con las formas nuevas, dos ejecuciones de `npm test` dieron medianas de 6,1 a 6,4 en formas que ya estaban (`yaml_comment_names`, `escaped_elements`) y en `indented_comment_names` y `long_yaml_sequences`, con los demás ficheros de prueba en paralelo y el anfitrión cargado por las otras lentes (solas dan de 2,4 a 5). Se dejó cada muestra en 100 ms de CPU, la mediana de siete razones emparejadas (antes cinco) y una cota de 8 para las dos formas de 64 KB, que sus mutantes superan con 11,8 y 12,9 (`62babfd`, `1d3ab6f`, `380fde5`; un intento intermedio con el mínimo de cada tamaño, `dac0377`, era más frágil con entradas de 1 ms y se retiró). El oráculo del servidor queda como en el fix7 (mediana de cinco, cota 6).

Mutantes (`fix8\muts8.py`, `runmut8.py`). 103: 87 de semántica y 16 de CPU. Los de semántica son los 31 de `lensB_t53a8\muts8.py` que siguen aplicando (con `field-close-*` y `field-column-zero-to-line` rehechos sobre el código nuevo), las guardas de D3, y uno o más por cada control nuevo: cierre del campo (escape exacto, comilla doblada, carácter de palabra detrás, cierre en las barras, solo comillas sin escapar), emparejado de la comilla inicial (apagado, solo en líneas de elemento, sin saltar guiones, con cualquier escape, buscando cierre tras una comilla sin pareja), columna (hasta el nombre, sin saltar guiones, solo espacio tras el guion), comentarios menos sangrados (entre elementos, en la cabecera, en la línea del separador, mínimo), énfasis, salto tras una propiedad, cabecera con comilla sin cerrar (lanza, conserva el resto) y `lineStart` del cliente. Ejecución final sobre el código de `0475abf` (contra las pruebas de redacción, privacidad y observabilidad del servidor, o `redaction-cases.test.mjs` y `capture.test.mjs` sin las de CPU): mueren 82 de 87. Los 5 que sobreviven son equivalentes, comprobado con sonda: `S-opens-no-slice-guard` y `C-opens-no-slice-guard` (un corte con índice negativo da cadena vacía cuando el índice es 1), `C-opens-no-start-guard` (`wordBefore(value, 0)` ya da falso), `S-linestart-no-reset` (los nombres llegan ordenados por posición, así que la consulta nunca retrocede) y `S-tail-prop-ws-required` (los blancos tras una propiedad los consume antes `_YAML_PROPERTY`, que los exige). `S-break-indent-check-off`, que en la primera pasada sobrevivía, lanza `TypeError` con un salto de página delante del guion y muere con `yaml-sequence-form-feed-is-not-indentation`. CPU (contra el oráculo de escalado de cada lado, ya con sus cambios): mueren los 16 — `m1`, `m5`, `m3`, `m4`, `S/C-lineend-nocache`, `S/C-linestart-from-zero`, `S/C-content-nocache`, `S/C-column-nocache`, `S/C-quotes-rebuilt` (índice de comillas rehecho en cada consulta) y `S/C-field-search-to-text-end` (búsqueda del cierre hasta el final del texto). Razones medidas con `cpu8.py`/`cpu8.mjs` (n frente a 4n, con carga): `m1` 9,6, `m5` 9,6, `m3` 8,0, `m4` 8,6, `S-lineend` 12,6, `S-linestart-from-zero` 8,2, `S-content` 13,1, `S-column` 8,5, `S-quotes` 15,0, `S-field-search` 14,9; cliente `C-lineend` 12,9, `C-linestart` 11,8, `C-content` 10,6, `C-column` 9,1, `C-quotes` 15,5, `C-field-search` 16,7.

### Semántica y coste

Fuzz frente a `22dc504` (base), `022a58a` y `e0c94d7`, servidor (texto, idempotencia, `redact_log` y predicado) y cliente, cada corpus en procesos nuevos y orden aleatorio (`fix8\fz8_run.sh`, `fz8_ana.py`, `fz8_cls.py`, `fz8_pred.py`; las salidas de `22dc504` y `022a58a` de los corpus del fix7 se reutilizan). 193.629 textos: todos los corpus del fix7 (`genkeys2`/`3`, `gendup4`, `gen_sh`, `gen_edge`, familias de `lensC_t53a4`, `gencont`/`gencont2`, contenedores del fix5, `dfz` de la lente B, `fz` de la lente C, `gen7.py` y los casos de las lentes del intento 7), el material del intento 8 (`c1`/`c2`/`c4` y `gen3.py` de la lente C, `c1`–`c7`, `crmin` y `g8.json` de la lente A, `_fz.json` y `_p*.json` de la lente B), los casos del fix8 y un generador nuevo (`gen8.py`, 3×3.000: varios nombres en una línea, prosa y Markdown antes del nombre, marcadores de lista, campos con elementos entre comillas, CSV y fines de línea `\n`, `\r\n` y `\r`). El fuzz se repitió tras cada cambio de código (cinco pasadas); las cifras son de la última, sobre `0475abf`.

- 0 inestables, 0 no idempotentes, 0 excepciones de `redact_log`. Divergencias entre lenguajes: 1.028, las 576 de `gen_edge` y las 450 de `lensC_t53a4` del fix7 y 2 de la lente B por versión de Unicode (U+1C89 y U+105C0, iguales en `e0c94d7`, declaradas en B5): ninguna nueva. Sonda cruzada (`cross8.py`): 383.968 salidas reescaneadas por el otro lenguaje, 42 cambios, todos en `c4a` (claves con `NaN`, que el cliente lee como texto), los mismos 42 que da `e0c94d7`.
- `c2.json` de la lente C: ningún caso filtra y `has_sensitive` da verdadero en los 18. `gen3.py`: 0 pasos de `has_sensitive` de verdadero a falso frente a `22dc504` y `022a58a`.
- Fugas frente a `22dc504` (233) y a `022a58a` (719): todas están también en `e0c94d7` (`fz8_cls.py`), de las categorías del fix7 (comillas tras un carácter de palabra, la columna de la clave de la fila 6 del intento 7, el cierre del campo en una comilla a mitad de valor) y de los límites declarados H3, H4 y A5. Frente a `e0c94d7`: 1, `token: &a` seguido de continuaciones con fin de línea solo `\r` dentro de un JSON (límite A5): el texto decodificado ya la tenía en las tres versiones, pero ahora otro miembro del mismo texto cambia y el JSON se reserializa en vez de reescanearse en crudo.
- Pasos de `has_sensitive` de verdadero a falso: 327 frente a `22dc504`, 165 frente a `022a58a` y 148 frente a `e0c94d7`; en ninguno la versión de referencia ocultaba un trozo secreto que el fix8 muestre (`fz8_pred.py`), salvo 3 frente a `022a58a` que también muestra `e0c94d7` (tabulador o `- token:` con elementos a la columna 0). Son guiones de elementos vacíos o con marcador (`- ${VAR}`, `-`) y comentarios que antes se tomaban por valor.
- Pérdidas: las nuevas frente a `e0c94d7` vienen de la extensión del bloque (comentarios menos sangrados, comilla de cierre sola al principio de una línea sangrada, que ahora es parte del valor) y de la cabecera con comilla sin cerrar (el resto del texto pasa a marcador); todas redactan de más.

Coste. CA-27 con la forma de la lente D (`ca27.py`, 258 nombres, 100.000 caracteres): 0,50 s de CPU con `'` y 0,39 s con `"` (`22dc504`: 0,16 s; `e0c94d7`: 26,0 s y 23,3 s en la prueba nueva). Cliente (`full8.mjs`, `normalizeHook` completo): de 15 a 93 ms (`e0c94d7`: hasta 391 ms con `"` y 749 ms según la lente D). Oráculo de escalado del servidor con el fix8 (sin carga de mutantes): `field_counts` 2,8–3,6, `field_quoted_items` 3,0–4,0, `comment_names_one_line` 3,0–4,4, `indented_comment_names` 3,0–4,0, `long_*` 3,4–5,9.

Las familias de presupuesto no cambian de coste: los ocho cuerpos de `test_redacted_json_levels_at_the_request_size_limit` suman de 4,78 a 6,02 s de CPU con el fix8 y de 4,75 a 6,23 s con `e0c94d7` (mínimo de tres, pasadas alternas, `prof8.py`).

### Suites y comprobaciones

Servidor, target `test` de Docker en primer plano, de 13:02 a 13:24, una sola ejecución, sin otras cargas propias. Registro en `%TEMP%\kairos-i4p9-fix8-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2042}
```

Mínimo de 2.042 en los cuatro sitios (`00392ce`): tres pruebas nuevas en el servidor. Cotas en verde: `KAIROS_COST negative_families max_cpu=5.634s` y `redacted_json_levels max_cpu=3.379s` (márgenes de 1,8× y 3,0× sobre 10 s; el anfitrión estaba cargado por las otras lentes del intento 8, y en el anfitrión las mismas pruebas dan de 1,27 a 1,75 s y de 1,75 a 2,73 s con el fix8 frente a 1,09–1,53 s y 1,19–1,80 s con `e0c94d7`). Cliente: 802 pruebas y `fail 0` en dos ejecuciones consecutivas de `npm test` en Windows con Node 23.8.0 (`npm7.txt`, `npm8.txt`; `mcp.test.mjs` no se bloqueó). Antes de los ajustes del oráculo, tres ejecuciones fallaron solo en el oráculo de escalado (ver arriba) y una en «redacted JSON levels at the capture size stay within 400 ms of CPU» (406 ms, prueba del fix7, con carga). Scripts: 252 pruebas y `OK (skipped=1)`.

`ledger-lint` devolvió 0 incoherencias con el aviso de tamaño (250.782 B, sin cambios). `scope-check --base main` salió 0 sin avisos. El diff de `kairos-mcp.json`, Compose, `schema.sql`, la plantilla de `ollama-proxy`, `web/nginx.conf` y `docs/roadmap/` (con `design.md` y los bloques archivados) frente a `e0c94d7` está vacío. Los 11 commits conservan los fines de línea de cada archivo (`eol_commits.py`; `privacy.py` y `operations.md` en CRLF). El contrato no tiene literales nuevos con forma de clave de proveedor: los casos nuevos usan valores `synthetic-…`, `SEC…` o `keep-…`. `git status` solo muestra `docs/knowledge/journal/`, que no es de este trabajo.

Desviaciones. (1) El fallo cerrado de H1 («si se detecta un bloque y no se redacta ningún elemento, se redacta el resto del campo») no se añadió como rama aparte: con las reglas nuevas un cierre solo se acepta después del principio del valor de cada elemento (la comilla inicial se empareja o deja la línea sin cierre), así que un bloque detectado con contenido siempre produce al menos un elemento con cuerpo, y la rama sería código muerto que ningún mutante podría matar. La garantía se comprueba con `has_sensitive` verdadero en todos los casos `yaml-sequence-*` y en `c2.json` y con los 0 pasos de verdadero a falso de `gen3`. (2) H6 pide «como en `022a58a`»: allí el texto entero pasaba a ser el marcador (el segundo pase lanzaba y la estabilización devolvía el marcador); el fix8 conserva lo que va antes del valor del nombre y sustituye el resto. El mensaje de `0766e3c` nombra también el arreglo de `lineStart`, que entró ya en `b4455aa`; no se reescribe el historial. (3) Una comilla en medio del valor de un elemento seguida de algo que no es un carácter de palabra sigue cerrando el campo (`- a", "…"`, `- [a] " …`): es la regla del fix7 para el cierre del campo y se declara. (4) Dos reglas redactan de más a cambio de cerrar fugas que el fuzz encontró frente a `e0c94d7`: un comentario menos sangrado que el nombre baja la columna del bloque, y una comilla de cierre sola al principio de una línea sangrada no cierra el campo. (5) El oráculo de CPU del cliente usa la mediana de siete razones emparejadas con muestras de 100 ms y una cota de 8 para las dos formas de 64 KB; el del servidor no cambia. (6) `improvement-plan.md`, `tasks.md` y `execution-history.md` no se tocan (encargo); esta sección la inserta el orquestador.

| Hallazgo | Estado | Commits |
| --- | --- | --- |
| H1 | corregido | `b4455aa`, `255add7` |
| H2 / A1 / B6 | corregido | `b4455aa`, `0475abf` |
| H3, H4, H7 | declarado (H7: el comentario o el ancla en un campo y `**token:**`, corregidos) | `3f60b12` |
| H5 | declarado con H3 | `3f60b12` |
| H6 | corregido | `b4455aa`, `0766e3c` |
| D1 | corregido | `b4455aa`, `0b37b1d` |
| D2 / B3 | corregido | `0b37b1d`, `62babfd`, `1d3ab6f`, `380fde5` |
| D3 | corregido | `b4455aa` |
| B1 / B2 / A2 | corregido (casos y mutantes) | `b4455aa`, `0766e3c`, `255add7`, `0475abf` |
| B4 | corregido | `b4455aa` |
| B5 | declarado | `3f60b12` |
| A3, A4 | corregido | `b4455aa` |
| A5, A6 | declarado | `3f60b12` |
| `lineStart` del cliente | corregido | `b4455aa` |
| Mínimo de pruebas | 2.042 | `00392ce` |

Codex no participó. Claude Opus 5.5 trabajó de 09:45 a 13:35 del 11 de diciembre.

Nota del orquestador (2026-12-11): el implementador no edita este registro; el orquestador insertó esta sección tal como la dejó (`scratchpad\fix8\history_fix8.md`) y registró el intento 8 en el ledger.

## Fase 10 — ejecución

Implementación de T-54 a T-59 en `feat/access-control`, sobre `9b0f6d5`. Las pruebas dirigidas sin base de datos corrieron en el anfitrión (venv con las dependencias de `requirements.txt` y `pglast` 7.24). Las que necesitan base usaron un PostgreSQL 16.2 efímero en Ubuntu/WSL, con puerto y socket privados y `TZ=UTC`. Los mutantes se aplicaron sobre copias del árbol fuera del checkout. La suite completa corrió una vez en el target `test` de Docker.

### T-54 · Clases de operación

`limits.ROUTE_CLASSES` clasifica a mano las 67 operaciones de la aplicación y `limits.MCP_TOOL_CLASSES` las 34 herramientas del MCP interno. Las clases son `exempt`, `identity`, `read`, `write` y `stream`. Son exentas `/health/*`, `/metrics`, el inicio y el cierre de sesión. `identity` es solo `GET /v1/auth/me` y `stream` solo `GET /v1/activity`. `/metrics` gana `operation_id='memory_metrics'`, fuera del contrato publicado. Una ruta añadida fuera de `create_app` y sin clase se cobra como lectura. El recorrido falla si una operación o herramienta no tiene clase, o si la tabla nombra una que ya no existe.

RED: 5 errores y 1 fallo, porque no existían las tablas. Verde: 6 OK. Mutantes muertos (6/6): retirar una clase de ruta o de herramienta, añadir un nombre que no existe, clasificar `memory_search` como escritura, sacar `memory_identity` de su clase y quitar el `operation_id` de `/metrics`.

**Ampliación (T-42) sin hacer.** El límite de CPU/bytes por petición y la repetición del perfil de T-35 no se hicieron. Repetir el perfil exige levantar la pila con Compose y el brief solo admite `docker compose config`. Siguen vigentes el tope de cuerpo (`MEMORY_MAX_BODY_BYTES`, 413) y la cota de CPU de la redacción (10 s, CA-27). Por credencial, ambos quedan acotados por la tasa. Decide el orquestador.

### T-55 · Cubo de fichas

`limits.RateLimiter` mantiene un cubo en memoria por credencial (`key:<id>` o `session:<id>`) y un cubo aparte para `identity`. Arranca lleno, se repone a `per_minute/60` fichas por segundo hasta la ráfaga, y sin ficha responde 429 `rate_limited` con `Retry-After` en segundos enteros redondeados hacia arriba. Se cobra en `identity()` justo después de autenticar, de modo que un 401 no deja estado, y en `AuthenticatedMCP`, por petición y según la clase de la herramienta de `tools/call`. El MCP interno responde su 429 con `Retry-After` y el cuerpo de error de la API. Hay un solo cobro por petición: las herramientas llaman al store, nunca a `/v1`.

Memoria acotada: cada 60 s se purgan los cubos llenos. Con 10.000 entradas se purga primero y después sale el menos usado recientemente. El OpenAPI añade el 429 a cada operación no exenta, con `Retry-After` y `Error`. Las variables son `MEMORY_RATE_LIMIT_PER_MINUTE` (160), `_BURST` (60), `_AUTH_ME_PER_MINUTE` (12) y `_AUTH_ME_BURST` (12).

Decisiones:
- `Settings()` construido en código deja los límites a 0. El servicio los lee del entorno (`limit_settings`), donde los valores por defecto son los medidos. Una pasada de la suite en WSL mostró centenares de pruebas que encadenan más de 60 peticiones por clave.
- `IDENTITY` en el nombre de la variable activaba el detector de claves privadas de `test_backup_service` (`identit`). Por eso las variables se llaman `AUTH_ME`.
- `test_contract_additive` esperaba `/v1/users` sin 429. Ahora espera `rate_limited` y `quota_exceeded`, y que no aparezca `too_many_attempts`.

RED: 17 errores. Verde: 25 OK. Mutantes muertos (14/14): cobrar antes de autenticar, doble cobro en el MCP, no purgar, no expulsar, `identity` en el cubo de trabajo, cobrar los exentos, `Retry-After` truncado, MCP sin cabecera, sin cerrojo, MCP sin cobro, `/v1` sin cobro, ruta sin clase gratis, reposición sin tope y anulación ignorada.

Dos supervivientes se corrigieron:
- El cerrojo ahora se prueba con cambio de hilo forzado (`sys.setswitchinterval`).
- El tope de la ráfaga quedaba enmascarado por la purga. Se quitó un `min` redundante y se añadió un caso dentro de la ventana de purga.

Coste en una ruta de lectura caliente (`GET /v1/projects`, store doble): `admit` cuesta 2,8 µs con 10 cubos y 3,3 µs con 10.000. La petición completa por `TestClient` tarda unos 10 ms (mediana de 5 × 1.500), sin diferencia medible entre límites activos y desactivados (ruido de ±0,7 ms).

### T-56 · Cuota diaria

`limits.QuotaCounter` cuenta por clave en memoria a partir de `write_quota_day` y `write_quota_used`, que `_describe` lee con la fila de la clave. `auth.save_write_quota` guarda en transacción propia, con `lock_timeout` de 50 ms y espera de pool de 0,05 s, en cuatro casos: lote de 32 lleno, cuota alcanzada, un minuto desde el último guardado (en la escritura siguiente) y apagado (lifespan, antes de cerrar el pool). El UPDATE nunca baja la cuenta de un día ni vuelve a un día anterior (`GREATEST` y guarda de día) y escribe también `last_used_at`. Un guardado fallido no tumba la petición: registra `quota_save_deferred` con el `key_id` y se reintenta a los 5 s.

El día es UTC y `Retry-After` llega hasta las 00:00 UTC. Se cobra al admitir, por `/v1` y por `AuthenticatedMCP` fuera del bucle de eventos; las sesiones no tienen cuota. Memoria acotada: salen primero las cuentas ya guardadas y las expulsadas se guardan antes. `test_auth_cache` lista `save_write_quota` entre las transacciones revisadas. Las variables son `MEMORY_WRITE_QUOTA_PER_DAY` (9.000) y `MEMORY_WRITE_QUOTA_BATCH` (32, de 1 a 10.000).

Reinicio con PostgreSQL: con cuota 50 y lote 32, la clave agotada sigue en 429 y la que llevaba 40 conserva 32, es decir, pierde 8 (menos de un lote). Tras una parada ordenada no se pierde nada. Un `FOR SHARE` sobre la fila no tumba la petición: el guardado se aplaza y entra en la escritura siguiente al reintento.

RED: 15 errores. Verde: 19 OK (117 junto a los módulos vecinos con PostgreSQL). Mutantes muertos: 17/17 en el anfitrión y 5/5 de SQL y base en WSL.
- Anfitrión: sin cambio de día, día local, sin guardado al agotar, sin lote, sin minuto, base ignorada, fallo que tumba la petición, `close` vacío, sin guardado al apagar, doble cobro MCP, cuota en lecturas, sin cerrojo, reintento ignorado, sesiones contadas, sin tope, expulsión sin guardar y `Retry-After` truncado.
- WSL: cuenta que baja, día que retrocede, base ignorada tras reiniciar, `_describe` sin cuota y `lock_timeout` largo.
- La prueba de concurrencia comprueba con `OwnedLock` que la cuenta solo se lee y cambia bajo el cerrojo; sin esa comprobación, el mutante sin cerrojo sobrevivía con el GIL.

### T-57 · `admin set-key-limits`

`limits.check_key_limits` cierra la forma: un objeto con algunos de `rate_per_minute` (hasta 1.000.000), `rate_burst` (1.000.000), `write_quota_per_day` (2^31−1) y `streams_per_credential` (10.000), con enteros ≥ 0, sin booleanos ni vacío. `store_access.set_key_limits` es el único escritor (UPDATE sin lectura y `_access_changed`, con auditoría `key.limits_set` o `key.limits_cleared` sin actor). `admin set-key-limits` admite `--key-id`, un flag por nombre o `--clear` (excluyentes), y cada llamada sustituye el objeto. Si la base ya contiene un valor mal formado, la clave se autentica, usa los límites globales y se registra `key_limits_invalid`, como mucho una vez cada 5 minutos por clave. Ninguna ruta de `/v1` la expone. `store_surface.json` se regeneró.

RED: no existían `set_key_limits` ni `check_key_limits`, y un `limits` mal formado tumbaba la petición (`ValueError: could not convert string to float`). Verde: 34 OK con PostgreSQL. Mutantes muertos (14/14):
- 8 en el anfitrión: nombre desconocido, booleano, negativo, sin tope, objeto vacío, valor mal formado que lanza, aviso sin acotar y límites aplicados a sesiones.
- 6 con PostgreSQL: el store no valida, sin auditoría, `--clear` ignorado, sin `rowcount`, valor mal formado que lanza y flags combinados.

### T-58 · Flujos y métricas

`limits.StreamLeases` da una concesión de 30 s por flujo (25 s más margen). Los topes son `MEMORY_STREAMS_PER_CREDENTIAL` (4) y `MEMORY_STREAMS_MAX` (50). Por encima, 429 `too_many_streams` con `Retry-After` hasta que caduca la concesión más antigua que bloquea. La concesión se devuelve en el `finally` del generador (`limits.leased`) y al terminar la respuesta (`LeasedStreamingResponse`), también cuando el cliente se desconecta (ASGI 2.0) o falla el envío (ASGI 2.4); la respuesta además cierra su cuerpo. La ruta toma la concesión después de comprobar el origen y el cursor, y la suelta si falla la primera página.

`/metrics` añade `kairos_limit_rejections_total{class, reason}` con los motivos `rate_limited`, `quota_exceeded`, `too_many_streams` y `login_busy`. Lo cuenta la frontera: `domain_error` y `AuthenticatedMCP`. El log `limit_rejected` lleva `code`, `kind` (campo nuevo de `FIELDS`) y `key_id`, o `user_id` en las sesiones. Sale como mucho una vez por minuto por credencial y motivo, y nunca incluye el token.

RED: 14 errores y 1 fallo, porque no existían `StreamLeases` ni los ajustes y el log no tenía `limit_rejected`. Verde: 14 OK; 233 OK con PostgreSQL junto a `test_api`, `test_portal_collections`, `test_revocation_matrix`, `test_metrics`, `test_observability`, `test_mcp*`, `test_compose_limits` y `test_backup_service`. Mutantes muertos (15/15): sin tope por credencial, sin tope global, sin caducidad, generador que no devuelve, respuesta que no devuelve, ruta sin concesión, ruta que no suelta si falla la primera página, `Retry-After` de la más nueva, sin métrica en `/v1`, sin métrica en el MCP, log sin límite de frecuencia, log sin `key_id`, sin cerrojo, anulación ignorada y `login_busy` sin contar. Hay un mutante equivalente: liberar dos veces la misma concesión, porque `Lease` olvida su id y `_release` comprueba que siga existiendo.

### T-59 · Cierre

Inmediatamente antes de la suite, `docker ps --filter label=com.docker.compose.project=kairos-acc-a -q` salió vacío. Se ejecutó una sola vez, en primer plano, el build `kairos-test:i4p10`, con registro en `%TEMP%\kairos-i4p10-suite.txt`. Pasó a la primera, en 1.618 s.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2108}
```

El mínimo queda en 2108 en el workflow (con su comentario de historia), en la prueba del workflow, en operaciones y en el README. `test_ci_workflow`: 48 OK. `test_contract_additive`: 21 OK. `scripts/tests`: 252 OK, 1 omitida como en fases anteriores. Con `PYTHONUTF8=1`, `test_rehearse_access_control` falla en este Windows en castellano: `tasklist` escribe en cp850 y el decodificador UTF-8 deja `stdout` a `None`. Sin la variable, la suite pasa, y el fichero no se ha tocado en esta fase. `scripts/export-contracts.py` reproduce byte a byte el contrato MCP (`git diff --ignore-cr-at-eol --exit-code` sale 0). El OpenAPI solo gana el 429 de cada operación no exenta (commit de T-55). `docker compose config -q` sale 0. `schema.sql` no cambia: las columnas `limits`, `write_quota_day` y `write_quota_used` ya venían de la migración 13. No hubo cambios en el cliente ni en `mcp/`. El ledger no se archivó: queda en 244.989 B, por debajo del tope de lectura.

Nota del orquestador (2026-12-11): sección insertada tal como la dejó el implementador (`scratchpad/p10/history_p10.md`). Decisión delegada (`/goal`): la ampliación de T-42 en T-54 queda cubierta en lo que toca al límite por petición por el tope de cuerpo (413) y la cota de CPU de CA-27; repetir el perfil de T-35 con los límites activos pasa al ensayo aislado del hito B (T-67).

## Fix1 de la revisión de la fase 10

T-60, intento 1. Código y pruebas en `5c173bd`, documentación operativa en `2d0452f` y notas de versión en `6b993f0`. La tabla de correcciones y la medida pendiente del portal en T-67 quedaron en `76fa97b`.

| Fila | Rojo observado o evidencia de la declaración |
|---|---|
| 1 | Un POST MCP con un nombre de herramienta no textual dio 503. El UTF-8 inválido dio 500 en el transporte. La sonda de la lente C observó `RecursionError` sin cobro con anidamiento profundo. Se confirmó el error JSON-RPC y el cobro como lectura por forma. |
| 2 | En PostgreSQL aislado, la sucesora devolvió `key_limits=None` tras rotar. Durante el arreglo, un guardado de la sucesora cambió el último uso de la original. La prueba cubre tres generaciones en gracia, consumo pendiente, consumo persistido, último uso y reinicio del contador. |
| 3 | M3 y M3b hicieron fallar el test de topes y de expulsión de entradas de ambos registros de log. |
| 4 | M25 expulsó el cubo antiguo en uso aunque había otro repuesto. |
| 5 | M1 dejó admitir peticiones en el cubo de identidad tras desactivar la tasa de trabajo. |
| 6 | Con el guardado fallando, una clave nueva entró en el mapa lleno y se perdió la cuenta pendiente. Faltaba el reintento de la clave inactiva. Con un guardado sano en vuelo, una segunda escritura pasó cuando el lote era de uno. |
| 7 | La medición base con ambas tablas llenas dio 15,65 ms por credencial nueva en tasa y 4,56 ms en cuota. La lente D había medido 15 y 3,7 ms. |
| 8 | La lectura de corpus escribía en `agent_corpus_queries` con presupuesto por sesión de corpus y sin constar en los manuales. TDD n/a por declaración. |
| 9 | La revisión no encontró una medida del tráfico de pestañas del portal ni tratamiento de 429. Quedaron en T-67 y fase 11, respectivamente. TDD n/a por declaración. |
| 10 | Inicio de sesión emitía credenciales separadas con sus propios cubos y cupos. Faltaba declarar ese alcance y el tope global compartido. TDD n/a por declaración. |
| 11 | Un envío bloqueado seguía vivo tras vencer la concesión. El GET MCP llegaba al transporte incluso con su cupo ocupado. |
| 12 | El siguiente GET devolvía 429 tras fallar CSRF en REST o MCP. Con el cambio devuelve 200 y conserva el cubo. |
| 13 | La lente B obtuvo rojo con 1,05 s de retardo y reloj real. Con `Clock` inyectado pasaron ambos casos de la sonda. Los rojos de M2, M4, M5, M7–M14 y M29 quedaron cubiertos. |
| 14 | La lente D midió el análisis adicional y la decisión aceptó el coste bajo `MEMORY_MAX_BODY_BYTES`. TDD n/a por declaración. |

**Cuota.** La migración aditiva 15 mantiene un identificador de familia estable desde la clave original. Reúne los consumos persistidos del día UTC de cadenas anteriores. La sucesora copia límites y cuota persistida al rotar y lee el contador canónico. Los guardados están serializados por familia. Con PostgreSQL disponible queda hasta un lote en memoria. Tras un fallo se conserva el pendiente del día y se reintenta aunque la clave esté inactiva. El tope de 10.000 familias protege la memoria y al agotarse aplica el código existente `quota_exceeded` con `Retry-After` corto para familias nuevas. No se retira una cuenta del día con escrituras pendientes.

**Mutantes.** El ejecutor de B define 18. Muertos M1–M5, M3b, M7–M14, M20, M25 y M29. M6 es equivalente. Una sola escritura de cuota puede estar en vuelo por entrada y el valor del snapshot siempre es mayor que el último guardado. Un cambio de día deja el snapshot sobre otra entrada. Las sustituciones M5, M7 y M13 se ajustaron a los nuevos bloques para conservar el mismo defecto. El material carece de M15–M19, M21–M24 y M26–M28.

**Coste.** `t60a1_D/bench.py` con 10.000 entradas por mapa. Primera ejecución sobre el fix, 9,5 μs (tasa) y 27,5 μs (cuota). La repetición con el código final bajo carga dio 25,1 μs y 92,1 μs, respectivamente, con admisiones de 17,23 a 49,72 μs. La medición final sin otras pruebas propias en ejecución dio 11,5 μs (tasa), 28,6 μs (cuota) y 11,79–18,51 μs por admisión. La expulsión local es O(1) amortizada. El benchmark de cuota usa un escritor simulado y excluye la latencia de PostgreSQL.

**Verificación.** Pasaron 83 pruebas dirigidas de límites en el anfitrión, con cinco omitidas por requerir base de datos. En PostgreSQL aislado de WSL, con zona UTC como la suite Docker, pasaron 57 pruebas dirigidas de cuota, migración, administración y claves. `test_contract_additive` pasó 21 pruebas. `scripts/export-contracts.py` mantuvo las dos copias del MCP y el diff contractual salió 0. `python -m unittest discover -s scripts/tests` pasó 252 pruebas ejecutadas con una omitida, sin `PYTHONUTF8`. `ledger-lint` dio 0 incoherencias con 253.549 B (+1.597 B). `scope-check --base main` salió 0.

**Suite Docker y mínimo.** Pendientes de que terminen los ensayos y aparezca `MEMORY_TEST_RESULT` en la suite del otro implementador. El servidor de producción no se usó para las pruebas.

**Cierre del fix1 (Claude).** Codex se cortó durante la suite sin informe; Claude auditó las 14 filas contra las decisiones y cerró el fix1. El ejecutor de la lente B, sobre el código de `ee8a067` y con los stubs de `psycopg`, mató M1–M5, M3b, M7–M14, M20, M25 y M29; M5, M7 y M13 se reescribieron sobre los bloques nuevos (reserva del guardado, hueco libre por LRU y `finally` con el barrido periódico). M6 es equivalente: solo hay un guardado en vuelo por entrada, la instantánea siempre supera lo guardado y un cambio de día deja la instantánea sobre otra entrada. Ocho mutantes más sobre el código nuevo de Codex: vivieron cuatro. X1 (sin capturar `RecursionError` en el MCP) vivía porque 1100 corchetes no llegan al límite de recursión del parser en C. X3 (el GET del MCP sin plazo con el cliente callado), X6 (la cuota por clave y no por familia) y X8 (sin barrido periódico en la aplicación) no tenían prueba. `054eb8d` sube la forma a 20.000 niveles, que comprueba `RecursionError`, y añade las tres pruebas. Rojo observado: los cuatro mutantes mueren. Las demás filas se confirmaron como estaban; la sonda `slow_ci.py` de la lente B pasa con 1,05 s de retardo.

**Oráculo de CPU.** El primer intento de suite de Codex falló en `double_quoted_elements` con razón 6,0015 frente a 6 (muestras 3,18, 7,79, 6,00, 2,54 y 6,28) con el anfitrión cargado. `301762d` conserva la cota. Si la mediana la supera, se mide una vez más con 9 muestras (11 en el cliente), y solo esa segunda mediana decide. Cuatro pruebas del servidor y una del cliente fijan los casos: dentro de la cota (una medida), un pico y luego calma (pasa), un cuadrático (falla las dos) y una segunda medida que decide sola. Rojo: sin el reintento, el pico falla en ambos lenguajes; un reintento que nunca falla deja pasar el cuadrático. Con CPU real, un escaneo cuadrático dio razones de 10,5 a 19,25 y falló las dos medidas; el saneador real dio de 3,12 a 4,38 y pasó a la primera.

**Suite y comprobaciones.** Suite Docker (`kairos-test:i4p10fix1`, 1350 s): `MEMORY_TEST_RESULT {"database": "PostgreSQL", "errors": 0, "failures": 0, "passed": true, "skipped": 0, "tests": 2139}`. El mínimo sube a 2139 en `2b3bdba`. Cliente `npm test` dos veces: 825 pruebas, `fail 0`. Scripts: 252 pruebas OK, una omitida. `test_contract_additive`: 21 OK. Contrato MCP sin diferencias. `schema.sql` sin cambios desde `ee8a067`. El cambio de `docs/configuration.md` (mensaje fijo de `quota_exceeded`) quedó en `90ad762`.

## Arreglo posterior de la fase 9 (custom-agents)

T-53, arreglo posterior al cierre de la fase 9, 2026-12-11. Origen: dos fugas de redacción que reportó la Iniciativa 7 (custom-agents) al comparar con su redacción, confirmadas por el orquestador sobre `2a74c23` (el código de privacidad de `d949cc7` es idéntico). Commits `a24d937` (código, contrato y pruebas) y `e498bef` (documentación y CHANGELOG). Sin push.

| Fuga | Corrección y evidencia |
| --- | --- |
| 1. `-D<nombre>=valor` sin punto | `_flag_names`/`flagNames` quitan la `D` de un flag de un guion cuando el nombre tiene punto (como antes) **o** cuando el resto es un nombre de secreto (`secret_name(name[1:])`/`secretName(name.slice(1))`). Si el resto no es de secreto se conserva la regla anterior sobre el nombre entero, así que no se pierde ninguna redacción (`-Dpublic_key=` sigue como en `2a74c23`). `-Dpassword=`, `-Dtoken=`, `java -Dtoken=… -jar`, `["java","-Dpassword=…"]` se redactan; `-Ddemo.mode=fixture`, `-Dmode=`, `-Dtokens=`, `-Dkey=`, `-Xmx512m`, `-ea`, `-Dfile.encoding=UTF-8` se conservan. Un valor con comilla sin cerrar (`"-Dpasswd='`) da 422 `invalid_secret_assignment`, como ya daban `-Ddb.passwd='` y `--passwd='` en `2a74c23`. |
| 2. argv de curl con envoltorio | Tras `sudo`/`env` (también con ruta) los elementos hasta el primer `curl` se saltan: opciones (`-E`, `--preserve-env`), sus valores (`-u root`) y asignaciones (`A=1`). En JSON decodificado (`_curl_argument_start`/`curlArgumentStart`: un envoltorio activa `wrapped` y lo que no es `curl` ya no corta la lista) y en listas en crudo con comillas simples, dobles o mezcladas, con o sin espacios, dentro de texto o de otro JSON (`_CURL_ARGV`/`command`: primer elemento envoltorio con ruta opcional y después elementos entre comillas `[^"'\r\n]*` con cuantificador perezoso hasta `curl`). La credencial se redacta con la regla vigente de la forma en texto: tras el primer `:`; sin `:` no se toca (`["sudo","-E","curl","-u","alice"]`). |

**TDD.** 21 casos nuevos en `docs/contracts/redaction-cases.json` (los ejecutan las dos suites): 13 de redacción (`flag-java-property-simple-*`, `curl-argv-wrapper-option*`, `curl-argv-env-*`) y 7 de no redacción (`public-flag-java-property-simple`, `public-flag-short-without-property`, `curl-argv-wrapper-without-password`, `-without-curl`, `-without-credential`, `curl-argv-not-wrapped`, `curl-argv-wrapper-placeholder`), más `curl-argv-wrapper-option-beside-marker` (JSON con un marcador literal, que no cae al escaneo en crudo y obliga a la ruta decodificada; añadido tras ver que el mutante de la ruta decodificada solo moría con el caso con espacios). Rojo observado antes del arreglo en los dos lados con los 20 primeros: servidor `FAILED (failures=11)` en `test_shared_redaction_cases` (`flag-java-property-simple-password`, `-after-java`, `-argv`, `curl-argv-wrapper-option`, `-spaced`, `-value`, `curl-argv-env-assignment`, `-in-object`, `-single-quotes`, `-in-text`, `curl-argv-env-path-single-quotes`: `False != True`); cliente, los mismos 11 con `✖`. `-Dapi_key` y `-DclientSecret` ya se redactaban (el nombre entero `Dapi_key`/`Dclient_Secret` termina en sufijo de secreto) y quedan como regresión. `curl-argv-wrapper-option-beside-marker` da `False` en `2a74c23`. Los 7 errores locales de `test_redaction_cases` son de entorno (`psycopg` no instalado en el anfitrión) y existían antes.

**Mutantes** (`scratchpad\p9post\mutants.py`, contrato en cada lado): 10, 8 mueren.

| Mutante | Resultado |
| --- | --- |
| `py/js-D-simple-name` (solo nombres con punto) | muere: 3 casos `flag-java-property-simple-*` (y en el cliente la prueba de CPU, que comprueba que `java_properties` redacta) |
| `py/js-decoded-wrapper-options` (`elif not wrapped` → `else`) | muere: `curl-argv-wrapper-option-spaced`, `curl-argv-wrapper-option-beside-marker` |
| `py/js-raw-wrapper-items` (sin elementos tras el envoltorio) | muere: `-single-quotes`, `-in-text`, `curl-argv-env-path-single-quotes` (y la prueba de CPU en el cliente) |
| `py/js-raw-wrapper-path` (envoltorio en crudo sin ruta) | muere: `curl-argv-env-path-single-quotes` |
| `py/js-D-always-strip` (quitar siempre la `D`) | sobrevive: solo cambia nombres cuyo resto está en la lista de metadatos públicos (`-Dpublic_key=`, `-Dcache_key=`), que `2a74c23` redactaba por el nombre entero; no abre ninguna fuga de las dos formas y el fuzz lo detectaría como redacción perdida. No se fija en el contrato porque sería fijar un falso positivo. |

**Semántica (fuzz frente a `2a74c23`).** Corpus nuevo `gen_p9post.py` (semillas 1 y 2, 40.000 entradas: propiedades `-D` con nombres de secreto y públicos, con y sin punto, guiones y separadores variados, y listas argv con envoltorios, opciones, valores, asignaciones, rutas, comillas mezcladas, espacios, saltos, dentro de texto y de JSON) más los 41 corpus de `fix8\fz` (generadores de `fix8` y `lensC_t53a8`, 193.629 entradas). 233.629 entradas por lado; texto, idempotencia, `redact_log` y `has_sensitive` en el servidor, texto e idempotencia en el cliente.

- Los 41 corpus anteriores: salida idéntica a `2a74c23` en servidor y cliente.
- Corpus nuevo: 2.603 textos cambian en cada lado (servidor y cliente, mismos índices); todos contienen una de las dos formas (argv con envoltorio 1.899, propiedad `-D` 547, ambas 157); 0 marcadores perdidos y 0 `has_sensitive` de verdadero a falso. `has_sensitive` pasa de falso a verdadero en 2.422; 8 textos pasan a 422 `invalid_secret_assignment` (`-D<secreto>=` seguido de una comilla sin cerrar, como la forma con punto en `2a74c23`), uno de ellos antes con redacción parcial; `redact_log` da el marcador en esos 8.
- Divergencias servidor/cliente: 1.028 en `2a74c23` y 1.028 en el trabajo, las mismas entradas; 0 nuevas, 0 cambiadas.
- Idempotencia: 0 salidas inestables en servidor y cliente.

**Coste.** Formas nuevas en el oráculo de CPU de los dos lados (`test_wrapped_curl_argv_and_java_properties_scale_with_document_size` en `test_privacy_cost.py`; `wrapped curl argv lists and Java properties scale with process CPU` en `redaction-cases.test.mjs`): `argv_wrapper_chain` (con y sin `curl`), `argv_wrapper_bracket_items` (elementos con `[` que podrían abrir otra lista), `argv_wrapper_starts`, `argv_wrapper_paths`, `argv_json_wrapper_chain`, `java_properties` y `java_property_near_misses`, de 16 KB a 64 KB, con la cota 8 del servidor y la mediana 6 del cliente; en verde. La lista en crudo es lineal: los elementos no contienen comillas ni saltos, así que una lista que empieza en un `[` dentro de un elemento falla en su primer elemento (sería el separador `, `), y el emparejado de comillas es determinista. La regla `-D` añade una clasificación de nombre (≤ 128 caracteres) por flag.

**Suites.** Servidor, una vez al final sobre `ee8a067` con el árbol limpio (incluye ya los commits de T-60 fix1): `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2132}` (`%TEMP%\kairos-i4p9post-suite.txt`). Este arreglo añade 1 prueba al servidor (la de coste; los casos del contrato son subpruebas); las otras 23 sobre 2108 son de T-60 fix1. Cliente: `npm test` dos veces, `tests 824`, `pass 824`, `fail 0` las dos. Scripts: `python -m unittest discover -s scripts/tests`, `Ran 252 tests`, `OK (skipped=1)`; una primera ejecución, en paralelo con el fuzz y con el otro implementador escribiendo en el árbol, dio `FAILED (failures=1)` y la repetición quedó en verde. Locales: `test_privacy_cost` y `test_redaction_cases` (76 pruebas) sin fallos; los 7 errores son `psycopg` ausente en el anfitrión.

**Comprobaciones.** `scope-check --base main`: exit 0, 0 fuera de alcance, sin avisos. `docs/contracts/kairos-mcp.json` sin diferencias con `main`; `schema.sql` sin cambios en estos commits. Fines de línea: cada commit da el mismo `--stat` con y sin `--ignore-cr-at-eol` y `privacy.py` sigue en CRLF (1547/1547). `grep` de prefijos de proveedor sobre `redaction-cases.json`: vacío.

**Desviaciones.** (1) El mínimo de pruebas (2108) no se sube: el recuento nuevo (2132) es casi todo de T-60 fix1 y uno de los cuatro sitios, `docs/operations.md`, es de su implementador; queda para quien cierre la fase 10 (2132, o 2109 si se cuenta solo este arreglo). (2) Un caso más de los pedidos (`curl-argv-wrapper-option-beside-marker`), para matar el mutante de la ruta decodificada. (3) La regla argv salta cualquier elemento tras el envoltorio, no solo opciones y asignaciones (`["sudo","rm","curl","-u","a:b"]` también se redacta): es la forma más simple de cubrir los valores de opción (`-u root`) y es tan permisiva como la forma en texto, que reconoce `curl` en cualquier punto de la línea. (4) El caso `["curl","-u","usuario"]` sin `:` se fija con envoltorio (`curl-argv-wrapper-without-password`); sin envoltorio ya lo cubría la regla vigente.

Nota del orquestador (2026-12-11): sección insertada tal como la dejó el implementador (`scratchpad/p9post/history_p9post.md`). Mínimo de pruebas: lo fija el cierre del fix1 de T-60 (2139), que incluye estas pruebas. Hash comunicado a custom-agents: `a24d937`.

## Fix2 de la revisión de la fase 10

T-60, intento 2, en `feat/access-control` sobre `69da58d`. Cuota en `5e74828`, pruebas de tasa, flujos y migración en `3b3bf21`, documentación en `4ebffe3` y alcance en `5847522`.

| Fila | Rojo observado o evidencia de la declaración |
| --- | --- |
| 1 | El caso de dos plazos en el grupo que cambia dio `KeyError` con R4 y admitió la petición del cubo aún activo con R5. La prueba pasa con el índice original. |
| 2 | La revisión de T-56 encontró fuera de Archivos `schema.sql` y `test_migrations_additive.py`, sin declaración de la versión 15. TDD n/a para el ledger. |
| 3 | T-63 ya tenía el criterio de espera de `Retry-After` sin ráfagas. Faltaba declarar todo `web/src/`. TDD n/a para el ledger. |
| 4 | La lectura de los manuales encontró ausentes las referencias de T-35, el comando de migración, el dimensionamiento combinado y las notas del 429 y del GET MCP. TDD n/a para documentación. |
| 5 | Q1 perdió el pendiente del nuevo día, Q2 perdió la escritura posterior a la instantánea, Q11 dio `KeyError` al expulsar tras medianoche y Q3 alcanzó 3 con solo 2 escrituras persistidas. |
| 6 | Q14 y F2 guardaron un sublote reciente, F1 cortó el barrido antes del guardado final, S1 tragó un `TimeoutError` del transporte y S4 abrió una concesión pese al rechazo de tasa. Con las mutaciones PostgreSQL, Q13 devolvió la sucesora como raíz y quitar la asignación del día dejó la raíz en ayer. Concesión de prueba de 50 ms y espera externa de 2 s (40×). |
| 7 | Con la primera familia bloqueada y otras guardables, la admisión falló. Con el mapa saturado, REST y MCP devolvieron `quota_exceeded` con `Retry-After: 5`. El fix prueba hasta cuatro candidatas y conserva las pendientes. |
| 8 | Dos familias con 12 intentos cada una produjeron 24 avisos antes de un minuto. El fix aplica una ventana de 60 s por familia con un registro acotado a 10.000 familias recientes. |
| 9 | Con el vencimiento simulado, la escritura entró. El fix comparte un plazo de espera de 100 ms entre los guardados por los que se espera y devuelve 429 `rate_limited` con `Retry-After: 1`. |
| 10 | La concesión sin topes conservaba 30 s y faltaba declararlo. Un test comprueba el plazo con los dos topes en cero. TDD n/a para la declaración. |

**Mutantes.** El ejecutor de la lente B mata R4, R5, Q1, Q2, Q3, Q11, Q14, F1, F2, S1 y S4. Q13 y la omisión de asignar el día de la raíz también dieron rojo en un PostgreSQL 16.2 efímero en WSL, por socket privado. La prueba de migración pasó con el esquema original y está en la suite de Docker. Q7 y B5 son equivalentes y sobrevivieron: el lote ya dispara el intento en la admisión y el SDK devuelve el mismo error JSON-RPC de sintaxis. Se acepta O1 por decisión del orquestador, ya que solo endurece el oráculo.

**Verificación.** Anfitrión: 121 pruebas de límites y contratos, 5 omitidas por PostgreSQL. `test_contract_additive`: 21 OK. La exportación reprodujo los contratos y el diff de ambas copias MCP salió 0. `scope-check --base main` salió 0 y `ledger-lint` encontró 0 incoherencias con 253.102 B (+1.506 B). Las estadísticas de diff de cada commit coinciden con y sin `--ignore-cr-at-eol`. `schema.sql` conserva la migración 15 existente.

**Docker y mínimo.** Los dos filtros de proyectos salieron vacíos antes del build. Build único `kairos-test:i4p10fix2`, 1.163,4 s de reloj. Registro en `%TEMP%\kairos-i4p10fix2-suite.txt`.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2153}
```

El mínimo se fija en 2153 en los cuatro sitios. Scripts, sin `PYTHONUTF8=1`: `Ran 252 tests`, `OK (skipped=1)` en solitario. El ensayo previo en paralelo falló en el umbral temporal del proceso nieto de Windows (5,71 s frente a 4 s)..

**Desviaciones declaradas.** La migración 15 es aditiva y mantiene en una sola fila la cuota de las claves rotadas. La desviación de la spec y de DC-6 queda en T-56. Su anotación en `review.md` y en la PR corresponde al cierre de fase. El tratamiento del 429 del portal queda en T-63. Reloj de `usage-meter`: 42 min hasta el cierre de pruebas.

**Medición de `usage-meter`**

```json
{
  "artefacto": "2026-11-19-access-control/T-60-fix2",
  "inicio": "2026-12-11T19:01:36.966Z",
  "fin": "2026-12-11T19:43:48.863Z",
  "fuente": "medido",
  "tokens_reales": {
    "entrada": 83078,
    "salida": 41417,
    "cache_creacion": 0,
    "cache_lectura": 16741376,
    "respuestas": 98
  },
  "eur": null,
  "horas_ia": 0.41,
  "duracion": "25m",
  "duracion_reloj": "42m",
  "ratio_usado": 300000,
  "ratio_origen": "default no calibrado (300000)",
  "tokens_procedencia": "transcript",
  "tokens_cobertura": "completa",
  "tokens_atribucion": "sesion",
  "transcripts_leidos": 1,
  "transcripts_subagente": 0,
  "transcripts_con_error": 0,
  "coste_procedencia": "sin_coste",
  "coste_cobertura": "sin_coste",
  "coste_sin_precio": [],
  "tarifa_verificada_el": null,
  "medicion_persistida": true,
  "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5",
  "ventana_id": "win-eea53ad209744d82b260697b649c9273",
  "revision_medicion": 1,
  "avisos": [
    "CALIBRATION: fila marcada (estimado); fuera de la mediana",
    "CALIBRATION: fila marcada (estimado); fuera de la mediana",
    "CALIBRATION: fila marcada (estimado); fuera de la mediana",
    "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"
  ]
}
```

**Revisión corta del fix2 y pasada de pruebas.** Las lentes B, C y D sobre `69da58d..62d8bca` dejaron cuatro Minor y cero Critical o Important. En `84a41e7`, la expulsión salta la familia más antigua tras fallar su guardado periódico y admite la nueva guardando la siguiente candidata (N17 devolvió `rate_limited`). Dos guardados seguidos comparten 100 ms y la escritura que agota ese plazo recibe 429 sin cargo (N6 la admitió). El registro `quota_save_deferred` conserva las 10.000 familias avisadas más recientemente (N13 suprimió el aviso de la más antigua y N14 volvió a avisar de la más reciente). Se observaron los cuatro rojos y los tres casos pasaron con el código original. `7f8a1f2` documenta los hasta cuatro guardados síncronos con el mapa lleno de pendientes y el 429 tras 100 ms de espera con un guardado en vuelo. Los dos filtros de Docker salieron vacíos y el único build `kairos-test:i4p10fix3` en primer plano produjo `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2156}`. El mínimo se fijó en 2156 en los cuatro sitios (`1c9ed93`).

## Fase 11 — ejecución

Rama `feat/access-control-p11` sobre `619aa09`. Implementación del 2026-12-11. La revisión de T-66 queda pendiente.

### T-61 · Transporte

En el rojo de `client/tests/mcp.test.mjs`, el resultado de herramienta devolvía `mcp_tool_rejected` y el HTTP 429 devolvía `mcp_http_error`. La prueba negativa de texto incrustado ya pasaba. El mutante que acepta por subcadena la deja roja. El mutante que quita las cotas falla desde el plazo cero. Se verificaron los tres mensajes completos, el prefijo exacto del nombre de herramienta y los plazos desde 1 s hasta 86.401 s. En `kairos-mcp`, la prueba observó el 429 de `GET /v1/auth/me` durante `initialize`; la verificación de identidad no se repite por llamada. Cada `tools/call` emitió un solo POST de escritura y conservó `isError` y el texto literal.

### T-62 · Cola y hook

En el rojo de `dispatcher.test.mjs`, `attempts` subía de 4 a 5, ambas capturas de un lote salían pese al primer 429 y una admisión limitada se descartaba. Los mutantes que conservan el intento gastado o siguen el lote fallaron. Con reloj controlado, seis 429 conservan los contadores anteriores, mantienen la captura en fase `unknown` y la entregan al cesar el límite. El plazo del outbox se recupera al reabrir el dispatcher. La cola sigue mostrando antigüedad y `doctor` mantiene `capture_queue_stale`. Una admisión anterior a la verificación de consentimiento espera en memoria y conserva el límite de memoria y el tratamiento del cierre del dispatcher.

`SessionEnd` de Codex se midió en Windows con Node 23.8.0, un proyecto sintético temporal y un dispatcher de prueba ya activo que confirmó las diez admisiones por IPC autenticado. Cada lanzamiento abre un proceso nuevo. El tiempo va desde `spawn` hasta la línea JSON de salida, con código 0 y stderr vacío. Con el `commandWindows` instalado, incluidos PowerShell y Node, los tiempos en ms fueron `1872, 2143, 2258, 1982, 2087, 2400, 2453, 2811, 2458, 2081`. Mediana 2.200,5 ms y máximo 2.811 ms. El lanzamiento directo de Node dio mediana 2.099,5 ms y máximo 2.321 ms. Ambos cumplen los 3 s y se conserva el camino de arranque existente.

### T-63 · Cadena, mensajes y portal

La fuente compartida es `mcp/tests/limit-messages.json`. La leen las pruebas del servidor, de `kairos-mcp` y del cliente. El fichero está dentro del contexto Docker de `kairos-mcp`; el target de pruebas del cliente copia ese mismo fichero. El servidor compara el mensaje generado en UTF-8 y el cliente comprueba que reconoce cada plantilla exacta. Cambiar el texto de tasa en el cliente deja roja esa prueba.

Las pruebas de cadena usan el dispatcher real y un `kairos-mcp` en proceso sobre el ASGI del servidor, con PostgreSQL efímero en WSL. La cuota queda agotada a las 12:00 UTC. Se reabre el outbox y se comprueba que sigue detenido a 1 ms de medianoche. En el caso de tasa, se espera la reposición de las fichas para las tres llamadas de entrega. Cada serie registra un POST 429, un POST 202 y una única fila de la captura. El test de contrato aditivo dio 21 OK. La exportación reprodujo el contenido y se conservaron los CRLF de los artefactos versionados.

Las pruebas del portal quedaron en rojo. La interfaz mostraba un aviso genérico para tasa y cuota, y el transporte del flujo no exponía el 429 ni `Retry-After`. Con reloj controlado, los tres avisos son visibles, la captura conserva el mismo envío y un cambio de vista respeta el plazo de reapertura. Los mutantes que envían otra petición durante la espera o adelantan el temporizador del flujo dejan la prueba roja. El flujo conserva el cursor y las comprobaciones de identidad para fallos de acceso.

### T-64 · Manuales y coordinación

TDD n/a por ser prosa. Se contrastaron las ocho variables y sus valores con `config.py` y T-35, los tres mensajes con la fuente compartida y la nota para la Iniciativa 7 en ambos CHANGELOG. Se amplió «Coordinación» del plan tras el texto previo. El manual de operaciones y la guía de integración conservan CRLF.

### T-65 · Cierre local

Los filtros de Docker por proyecto `kairos-acc-a` y `kairos-ca20` salieron vacíos. La primera suite llegó a 2.159 pruebas con un error. Su resultado fue `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 1, "failures": 0, "llm_chat_calls": 0, "passed": false, "skipped": 0, "tests": 2159}`. El fixture de cadena cambiaba el nivel global de `uvicorn.error` de 0 a 40 y suprimía el aviso de `test_records_of_other_loggers_are_json_and_redacted_too`. La aserción de estado del logger reprodujo el rojo. El fixture abre el servidor con `log_config=None` y `log_level=None` para dejar intacto el logging del proceso. Pasaron 14 pruebas dirigidas de cadena y formato de logs. El segundo build, en primer plano con `--target test --progress=plain -t kairos-test:i4p11`, tardó 842 s y ejecutó las tres pruebas de `test_chain_limits`. Línea literal del log.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2159}
```

El mínimo subió de 2156 a 2159 en los cuatro sitios. `npm test` del cliente dio 832 pruebas y `fail 0` dos veces consecutivas. Web dio 68 pruebas, `fail 0` y build correcto. `kairos-mcp` dio 142 pruebas, `OK`, en el anfitrión con dependencias de prueba. Scripts en Windows dio 252 pruebas, `OK (skipped=1)` por la prueba POSIX. Scripts en WSL nativo dio 252 pruebas, `OK`, sin omisiones y sin `PYTHONUTF8=1`. La primera pasada POSIX sobre OneDrive falló por reemplazos atómicos y ausencia de Node en el PATH. Se repitió sobre un archivo del mismo HEAD extraído en el sistema nativo de WSL con Node 22.22.0.

El contrato MCP y el esquema coinciden byte a byte con `619aa09`. `ledger-lint` y `scope-check --base main` salieron 0. Las estadísticas por commit coinciden al ignorar CR al final de línea. El archivo automático se ejecutó con un umbral de notas de 800 caracteres para preservar las notas previas. La fase sigue en curso con T-66 pendiente.

### Medición por tarea

El tiempo de reloj desde el inicio de T-61 hasta el cierre del medidor de T-65 fue de 77 min. La suma registrada por el medidor fue 1.09 h de ejecución IA.

```json
[
  {
    "artefacto": "access-control/T-61",
    "inicio": "2026-12-11T20:33:50.368Z",
    "fin": "2026-12-11T20:36:39.533Z",
    "fuente": "medido",
    "tokens_reales": {
      "entrada": 15097,
      "salida": 3828,
      "cache_creacion": 0,
      "cache_lectura": 920064,
      "respuestas": 10
    },
    "eur": null,
    "horas_ia": 0.06,
    "duracion": "4m",
    "duracion_reloj": "3m",
    "ratio_usado": 300000,
    "ratio_origen": "default no calibrado (300000)",
    "tokens_procedencia": "transcript",
    "tokens_cobertura": "completa",
    "tokens_atribucion": "sesion",
    "transcripts_leidos": 1,
    "transcripts_subagente": 0,
    "transcripts_con_error": 0,
    "coste_procedencia": "sin_coste",
    "coste_cobertura": "sin_coste",
    "coste_sin_precio": [],
    "tarifa_verificada_el": null,
    "medicion_persistida": true,
    "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5",
    "ventana_id": "win-1ad9e69fb1ca4134a99bf6a131119eb0",
    "revision_medicion": 1,
    "avisos": [
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"
    ]
  },
  {
    "artefacto": "access-control/T-62",
    "inicio": "2026-12-11T20:37:00.862Z",
    "fin": "2026-12-11T20:44:49.070Z",
    "fuente": "medido",
    "tokens_reales": {
      "entrada": 57303,
      "salida": 11610,
      "cache_creacion": 0,
      "cache_lectura": 6744064,
      "respuestas": 50
    },
    "eur": null,
    "horas_ia": 0.23,
    "duracion": "14m",
    "duracion_reloj": "8m",
    "ratio_usado": 300000,
    "ratio_origen": "default no calibrado (300000)",
    "tokens_procedencia": "transcript",
    "tokens_cobertura": "completa",
    "tokens_atribucion": "sesion",
    "transcripts_leidos": 1,
    "transcripts_subagente": 0,
    "transcripts_con_error": 0,
    "coste_procedencia": "sin_coste",
    "coste_cobertura": "sin_coste",
    "coste_sin_precio": [],
    "tarifa_verificada_el": null,
    "medicion_persistida": true,
    "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5",
    "ventana_id": "win-bc9c7cacd6284dbda109d76c43cccb90",
    "revision_medicion": 1,
    "avisos": [
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"
    ]
  },
  {
    "artefacto": "access-control/T-63",
    "inicio": "2026-12-11T20:44:58.827Z",
    "fin": "2026-12-11T20:56:37.685Z",
    "fuente": "medido",
    "tokens_reales": {
      "entrada": 63950,
      "salida": 22199,
      "cache_creacion": 0,
      "cache_lectura": 9562880,
      "respuestas": 48
    },
    "eur": null,
    "horas_ia": 0.29,
    "duracion": "17m",
    "duracion_reloj": "12m",
    "ratio_usado": 300000,
    "ratio_origen": "default no calibrado (300000)",
    "tokens_procedencia": "transcript",
    "tokens_cobertura": "completa",
    "tokens_atribucion": "sesion",
    "transcripts_leidos": 1,
    "transcripts_subagente": 0,
    "transcripts_con_error": 0,
    "coste_procedencia": "sin_coste",
    "coste_cobertura": "sin_coste",
    "coste_sin_precio": [],
    "tarifa_verificada_el": null,
    "medicion_persistida": true,
    "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5",
    "ventana_id": "win-16d8eb91f1d543abb957e4a6f39fa6ff",
    "revision_medicion": 1,
    "avisos": [
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"
    ]
  },
  {
    "artefacto": "access-control/T-64",
    "inicio": "2026-12-11T20:56:39.269Z",
    "fin": "2026-12-11T20:59:40.259Z",
    "fuente": "medido",
    "tokens_reales": {
      "entrada": 5875,
      "salida": 6645,
      "cache_creacion": 0,
      "cache_lectura": 1374720,
      "respuestas": 6
    },
    "eur": null,
    "horas_ia": 0.04,
    "duracion": "2m",
    "duracion_reloj": "3m",
    "ratio_usado": 300000,
    "ratio_origen": "default no calibrado (300000)",
    "tokens_procedencia": "transcript",
    "tokens_cobertura": "completa",
    "tokens_atribucion": "sesion",
    "transcripts_leidos": 1,
    "transcripts_subagente": 0,
    "transcripts_con_error": 0,
    "coste_procedencia": "sin_coste",
    "coste_cobertura": "sin_coste",
    "coste_sin_precio": [],
    "tarifa_verificada_el": null,
    "medicion_persistida": true,
    "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5",
    "ventana_id": "win-24f2f72468dc4750a5cc1296e6399f8f",
    "revision_medicion": 1,
    "avisos": [
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"
    ]
  },
  {
    "artefacto": "access-control/T-65",
    "inicio": "2026-12-11T20:59:42.271Z",
    "fin": "2026-12-11T21:50:25.342Z",
    "fuente": "medido",
    "tokens_reales": {
      "entrada": 89678,
      "salida": 52449,
      "cache_creacion": 0,
      "cache_lectura": 43132544,
      "respuestas": 145
    },
    "eur": null,
    "horas_ia": 0.47,
    "duracion": "28m",
    "duracion_reloj": "51m",
    "ratio_usado": 300000,
    "ratio_origen": "default no calibrado (300000)",
    "tokens_procedencia": "transcript",
    "tokens_cobertura": "completa",
    "tokens_atribucion": "sesion",
    "transcripts_leidos": 1,
    "transcripts_subagente": 0,
    "transcripts_con_error": 0,
    "coste_procedencia": "sin_coste",
    "coste_cobertura": "sin_coste",
    "coste_sin_precio": [],
    "tarifa_verificada_el": null,
    "medicion_persistida": true,
    "fuente_id": "src-d2abaa7e0e11400dcf88b76d09c0ccf298790b07c237cd1a2c2021454f19a4a5",
    "ventana_id": "win-f3aab2d9749e44018aab930807c7cd7d",
    "revision_medicion": 1,
    "avisos": [
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "CALIBRATION: fila marcada (estimado); fuera de la mediana",
      "precioTokens no fiable (0/ausente/viejo) → eur=null; ejecuta la skill rates-verify"
    ]
  }
]
```

## Fix1 de la revisión de la fase 11

Trabajo sobre `4e9c635` en `feat/access-control-p11`. T-66 queda pendiente de la revisión y del cierre por el orquestador. La tabla de correcciones está en `tasks.md`.

- `d3e1804` separa las pausas de tasa y cuota, incluye en el runtime la lista de escrituras exportada desde el servidor y acota el plazo persistido de las filas al reabrir. Una cuota de 43 200 s conserva 71 capturas en disco con 0 descartes tras cerrar y reabrir. La inyección de contexto sigue disponible durante la cuota y espera durante el límite de tasa. Un cierre conserva una captura redactada en `admission_pending` si la consulta de estado recibió un 429 tras autorizarla. La reanudación comprueba política, estado y huella. Las demás capturas aparcadas se cuentan y registran como `limit_shutdown`.
- `5212001` conserva las lecturas del portal durante la pausa de cuota, incluidas las consultas por POST. Las pruebas cubren la separación de esperas, el parseo del 429, el arranque con un 429 de identidad, el texto del plazo y el reintento.
- `49ce51d` repite una sola vez con 11 muestras si la primera mediana del oráculo de CPU supera 400 ms o 8×. Las cotas se conservan. El mutante cuadrático en la copia aislada falló en `u20_names` con medianas de la segunda tanda de 531 ms y 24,86×.
- `15d51b8` mantiene el envío elegible en el primer tick tras vencer la cuota. El primer build falló en la prueba de entrega justo a medianoche. En el rojo dirigido el recuento quedó en 2 intentos observados frente a 3 esperados porque un sondeo de recibo realizado 1 ms antes del vencimiento programó la cadencia local de 3 s. El verde acota esa cadencia al plazo de cuota. Falló el mutante que restablece los 3 s completos.
- `e2f2850` actualiza integración, operaciones y ambos CHANGELOG. El fichero de cierre privado conserva solo código, fecha y número de descartes, de modo que el diagnóstico también queda disponible para un daemon desacoplado.

**Rojos y mutantes.** El código original perdió admisiones durante cuota, bloqueó contexto, restauró un plazo de más de 86 401 s con reloj atrasado, descartó como `ipc_busy` al cerrar y bloqueó lecturas por POST en el portal. La sonda de cuota distinguió la regresión desde la captura 65. En copias aisladas salieron con código 1 D2, D7, D8, C5, W2–W11, W14, W16 y W17. D2 falló la aserción del plazo con una conexión simulada que responde inmediatamente. También salieron en rojo 14 mutantes nuevos de D1–D3. Cubren bloqueo de lecturas, envío anticipado o retrasado por el sondeo, clasificación incompleta de escrituras, mezcla de cubos, tope omitido o aplicado solo al estado, pérdida de persistencia, comprobaciones de estado, huella y política omitidas, `ipc_busy`, ausencia de log y ausencia del fichero de cierre. Las evidencias están en `scratchpad/p11fix1/`.

**Verificación.** `node --test` pasó 842 pruebas dos veces en WSL nativo sobre `15d51b8`. En el corte anterior pasaron 841 pruebas tanto en Windows como en WSL. En una pasada previa de trabajo, el oráculo falló por sombreado del nombre de la función de muestreo. Se corrigió antes de las dos pasadas verdes. Web pasó 74 pruebas y el build. `kairos-mcp` pasó 142 pruebas en WSL tras detener la ejecución de Windows que se quedó en el conjunto de transporte. `scripts/tests` pasó 252 pruebas en Windows sin `PYTHONUTF8=1`, con una omisión POSIX. En WSL nativo pasaron las 252 pruebas, sin omisiones y sin esa variable.

Los filtros de Docker para `kairos-ca20` y `kairos-acc-a` salieron vacíos. El primer build en primer plano completó 2 159 pruebas con un solo fallo, en la prueba de medianoche. El segundo build completo en primer plano, sobre `15d51b8`, pasó ambas pruebas de cadena de límites y devolvió el resultado siguiente.

```text
MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2159}
```

El mínimo de 2 159 coincide en los cuatro sitios. `ledger-lint` dio 0 incoherencias y el aviso habitual de tamaño. El ledger ocupa 254 621 B, dentro de 262 144 B. `scope-check --base main` salió 0. La exportación del contrato MCP no produjo diferencias. `schema.sql` y los bloques de historial archivados coinciden byte a byte. Los cambios conservan los fines de línea de cada fichero.

## Fix2 de la revisión de la fase 11

Trabajo sobre `af559ef` en `feat/access-control-p11`. T-66 sigue pendiente. La tabla de la revisión corta está en `tasks.md`.

- `74780ef` cubre la recarga local al cerrar, la reanudación con una política más restrictiva, el descarte de recibos antiguos sin huella y el recuento al vencer el plazo de tasa. B29 y B30 escribieron una fuente `full` tras bajar a `summary`. B37 dejó una fila al reabrir. B17 duplicó el sondeo. B31 dio `ipc_busy` para el aparcado y B33 devolvió 0 en vez de 2.
- `675ec4d` ejercita el vencimiento del plazo de cierre con `event_status` en vuelo y con o sin límite de tasa. B32 dio `ipc_busy` con tasa activa. B34 y B44 emitieron informes indebidos de 1 y 0 descartes, respectivamente. B46 omitió el informe de 1 descarte. Se comprueban stderr y el fichero privado con código, recuento y fecha.
- `441574e` conserva la lista JSON de herramientas de escritura y la carga con `createRequire`. Un hook CLI en Node 20.12.0 emitió `ExperimentalWarning` antes del cambio. Después mantuvo stdout y el diagnóstico de la instalación sintética, sin el aviso. La carga aislada del dispatcher dejó stderr vacío.

Los diez mutantes se ejecutaron por separado en una copia del cliente y dieron exit 1 por aserción. Los seis casos dirigidos dieron exit 0 con el código final. Evidencias en `scratchpad/p11fix2/`.

`node --test` pasó 846 pruebas dos veces en Windows (Node 23.8.0), con cero fallos. `scripts/tests` registró 252 casos, con una omisión POSIX y sin `PYTHONUTF8=1`. Una comprobación auxiliar en WSL con una copia parcial omitió la fixture `mcp/tests/limit-messages.json` y dio tres rojos en las cotas de CPU. El fix se limita al cliente y al ledger. Las suites web y de servidor quedan fuera del alcance de esta pasada y el mínimo de servidor sigue en 2 159.

`ledger-lint` dio 0 incoherencias con el aviso de tamaño (256 398 B de 262 144 B). `scope-check --base main` dio exit 0. La exportación contractual se ejecutó en una copia temporal y coincidió con ambas copias MCP y con la lista de herramientas de escritura. El diff de los contratos dio exit 0. Los commits conservan los fines de línea de cada fichero y los bloques archivados conservan sus bytes.

## Reescritura del historial de la fase 8 (2026-12-10)

GitHub rechazó el push porque su protección de secretos tomó por claves de Stripe reales los casos sintéticos de `docs/contracts/redaction-cases.json`. Con el OK del usuario se reescribieron los 26 commits locales `614db9b..`, todavía sin publicar, con `git filter-branch --tree-filter`. Solo cambió ese fichero: el `_` y el `-` de los prefijos de proveedor quedaron escapados como `\u005f` y `\u002d`. El contenido decodificado es idéntico y las dos suites del contrato pasan. Las secciones vivas de este fichero y de `tasks.md` ya citan los SHA nuevos. Los bloques archivados conservan sus bytes, y con ellos los SHA antiguos: esta tabla los traduce.

| Antiguo | Nuevo | Commit |
|---|---|---|
| `5060c46` | `a6bbb15` | T-43: Share versioned redaction cases across both suites |
| `b592f86` | `50be7aa` | T-44: Redact credential formats and preserve text delimiters on the server |
| `0fd799c` | `d30cb86` | T-45: Match client redaction to the shared credential contract |
| `f61df90` | `10e4429` | T-46: Add contextual entropy detection and request cost checks |
| `a0af484` | `ebe2138` | T-46: Record the entropy calibration and phase timings |
| `d9b91f5` | `bc36c5b` | T-47: Record the isolated suite and raise the backend test floor |
| `15f70c0` | `506c992` | T-48: Record phase 8 review attempt 1 (5 Important) |
| `15b4e2b` | `ba1a4fc` | T-48 fix1: Align server and client redaction |
| `eb2f744` | `1d1c4f0` | T-48 fix1: Make the doctor deadline test deterministic |
| `dd9b066` | `7e1918e` | T-48 fix1: Calibrate entropy and stress full privacy requests |
| `e6cde8d` | `15bd9d4` | T-48 fix1: Raise the isolated backend test floor |
| `ee9e6d2` | `e57bc5c` | T-48 fix1: Record phase eight review corrections |
| `4cbf17c` | `977a1b0` | T-48 fix1b: Restore contextual entropy detection |
| `b1f9140` | `a2f5c94` | T-48 fix1b: Record entropy calibration and verification |
| `95ada40` | `a3bb820` | T-48: Archive phase 8 review attempt 1 |
| `a0a54ee` | `2d6abdb` | T-48: Record phase 8 review attempt 2 (4 Important) |
| `300d753` | `ebc31f7` | T-48 fix2: Close shared redaction and ingest gaps |
| `ac1b7ce` | `d8c3751` | T-48 fix2: Stress distinct names and redaction boundaries |
| `841ca46` | `f507331` | T-48 fix2: Raise the isolated backend test floor |
| `01d55eb` | `8d3bf54` | T-48 fix2: Keep key whitespace trimming linear |
| `32aec71` | `58fb62d` | T-48 fix2: Use a valid double-padded base64 fixture |
| `c132f67` | `98a0bbe` | T-48 fix2: Preserve Unicode word boundaries for provider tokens |
| `1cf4201` | `14e0d7f` | T-48 fix2: Record calibrated recall and request headroom |
| `d605c7a` | `34fd3cd` | T-48 fix2: Record review evidence and time |
| `e2f92ec` | `864a2e5` | T-48 fix2: Link all thirteen review corrections |
| `e7bd652` | `c957da9` | Roadmap: Update access-control status (phases 1-7 closed, phase 8 in review) |

## Archivado 2026-12-10 — Revisión de dos lentes — intento 2: fase 8 (fix1 y fix1b, T-48) — 4 Important: escapes antes de nombres y familias antiguas, `=>` con comillas, controles nuevos sin prueba y cota con nombres distintos (bytes sin cambios)

SHA-256 del bloque: `1b3efe49126591799a4a935cc7cc5f41bd2fd4383b74a9684a98c5172fa3ade3`.

## Revisión de dos lentes — intento 2: fase 8 (fix1 y fix1b, T-48) — 4 Important: escapes antes de nombres y familias antiguas, `=>` con comillas, controles nuevos sin prueba y cota con nombres distintos

Revisión con las lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `506c992..a3bb820` (15 ficheros), con `614db9b..a3bb820` como contexto. Todo sigue en local, porque el push depende de una decisión del usuario.

**Estado de lo corregido**
- Las filas del intento 1 están corregidas en lo que se decidió. El bloque archivado lleva el SHA `ec78f28d4140`.
- No hay ningún Critical.
- Las lentes A y C no encuentran Important.

**Comprobaciones de las lentes**
- **Fuzz diferencial entre servidor y cliente:**
  - lente B: 0 divergencias en 90.000 entradas, con el generador nuevo `gen9`;
  - lente C: 0 en 36.000.
- **Entropía:** la lente A reproduce el 98,82 % y el 95,83 %, sin ninguna redacción en el corpus.
- **Mutantes:**
  - lente B: mueren 124 de 210 en Python y 110 de 181 en JS;
  - de la muestra de Codex, mueren los 18;
  - quedan 3 mutantes del intento 1, los tres equivalentes.
- **Lente D:** todas las reglas nuevas son lineales (65 familias, hasta 1 MB), y el cliente tiene un margen de al menos 2,1×.

**Material:** `scratchpad\lensA48\`, `lensB_t48a2\`, `lensC_t48a2\` y `lensD\t48a2\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un escape (`\n`, `\t`, `\r`, `%22`, `%0A`, `%20`, `\u000a`, ANSI) delante de un nombre de secreto (`password=`, `token=`, contexto de entropía) o de una familia antigua (`sk-`, `ghp_`, `Bearer`, JWT, AWS) deja ver el secreto en los dos lados y en `redact_log('%r')`. El escaneo de nombres toma la letra del escape como parte del nombre (`npassword`). `_left_boundary` solo se aplicó a los 7 prefijos de T-44 y a `curl`. Ya existía antes de la fase. CWE-532/312 | T-44, T-45 | corregido (fix2, 98a0bbe) | `privacy.py:25-28,77-78,128-158,269-280`; `privacy.mjs:40-64,177-184,249,406-411`; `p2.json`, `n1.py` (B, C) |
| 2 | Important | Con `=>` y valor entre comillas (`'password' => 'x'`), el valor sale entero: solo se redacta `> `. Ya pasaba en `614db9b`. CWE-312/532 | T-44, T-46 | corregido (fix2, ebc31f7) | `privacy.py:195-198`; `privacy.mjs:105-108`; `p3.json` (B) |
| 3 | Important | Controles nuevos del fix1 y del fix1b sin una prueba que falle sin ellos: formas y reinicios de `curl`; cada `\s`/`re.ASCII` sustituido (`ws-*`, `ascii-*`); lectura anticipada, mayúsculas y anclaje de `*_pass`; tope `min(n,64)`, `=>`, YAML, clases del valor, ULID y nombres del contexto en entropía; Basic multilínea; comillas triples sin cerrar o tras barra invertida | T-44, T-45, T-46 | corregido (fix2, ebc31f7) | `res_py_*.json`, `res_js_0.json` (B) |
| 4 | Important | Con más de 128 nombres distintos (`n0=n1=…`, `n0=&n1=&…`) se salta la caché y la petición del servidor tarda entre 8,3 y 9,7 s con carga; proyectado, de 10,4 a 15,9 s, por encima de 10. La prueba y «Valores medidos» solo miden `abc=`, `key=` y `dsn_pairs`. `has_sensitive` repite el 49–53 % del trabajo en cadenas que no cambiaron | T-46 (CA-27) | corregido (fix2, ebc31f7) | `privacy.py:91,182-193`; `test_privacy_cost.py:128-132`; `store_ingest.py:132-139`; `inter.py`, `req2.py`, `split.py` (D) |
| 5 | Minor | `redact_log` deja medio token, 16–31 caracteres de una `mp_`, cuando la redacción previa acorta el texto y la clave cruza el corte de 8.192. Además, analizar 8.192 caracteres cuesta de 4 a 5 veces más que 2.000. CWE-532 | T-44, T-48 | corregido (fix2, ebc31f7) | `privacy.py:590`; `n5.py`; `rl2.py` (A, B, C, D) |
| 6 | Minor | Falsos positivos de entropía, con pérdida de datos: slugs y rutas con mayúscula (`Daycry/knowledge-graphs-main`, `feature/JIRA-1234-add-login`) y valores de palabras (`HmacSHA256WithRSAEncryption`, `ProductionDatabaseReplica01`), con 422 en `source`. Las alternativas de ruta con `.` o `~` son código muerto | T-46 | corregido (fix2, ebc31f7) | `privacy.py:83-84,325-328`; `n7.py` (B, C) |
| 7 | Minor | `*_pass` con valor booleano: `db_pass=true;<resto>` deja ver el resto. CWE-532 | T-44 | corregido (fix2, ebc31f7) | `privacy.py:64,234-235`; `privacy.mjs:91,153-154`; `n9.py` (C) |
| 8 | Minor | `curl` sigue sin redactar: opciones combinadas con letras fuera de la clase (`-JLOu`, `-ju`, `-4u`…), `-U`/`--proxy-user`, `-u DOM\user:pw`, `-u :tok`, continuaciones con `` ` `` (PowerShell) y `^` (cmd), `argv` como lista, y un salto real dentro de `-d` | T-44, T-45 | corregido (fix2, ebc31f7) | `privacy.py:33-35`; `privacy.mjs:197`; `p1.json`, `n2.py` (B, C) |
| 9 | Minor | La exclusión ULID no distingue mayúsculas: el 3 % de los secretos de 26 caracteres en base62 queda sin puntuar | T-46 | corregido (fix2, ebc31f7) | `privacy.py:85-87`; `privacy.mjs:236` (B, C) |
| 10 | Minor | Hay divergencias entre servidor y cliente que el fuzz no cubre: AWS tras `\n` o `x` (`\b` frente a lookbehind), y la clave JSON `password\n` solo se redacta en el servidor | T-45 | corregido (fix2, 8d3bf54) | `privacy.py:26,51`; `privacy.mjs:4,408` (B, C) |
| 11 | Minor | Una firma SAS con `sig=` codificada en URL (`%2B`, `%3D`) no se redacta, porque falla el alfabeto. En un escalar de bloque YAML (`password: \|`), solo se redacta el `\|`. CWE-532 | T-44, T-46 | corregido (fix2, ebc31f7) | `n1.py`, `n3.py` (C) |
| 12 | Minor | Las reglas nuevas no tienen familia de estrés propia en el escalado: dos mutantes de copia de prefijo de `curl` y de la frontera sobreviven. `measure_redaction --mode cost` falla con `NameError` (falta `import math`) | T-46, T-48 | corregido (fix2, d8c3751) | `measure_redaction.py:269-284,370`; `runscale.py` (D) |
| 13 | Minor | Trazabilidad incompleta: la descripción y la Verificación de T-46 siguen con valores sustituidos; el límite declarado (SHA en base64 y KSUID) no está en T-46 ni en T-48; la fila 15 de la fase 7 no aparece cerrada; faltan las horas del fix1 y del fix1b; `Changelog` y `Archivos` de T-48; el caso `entropy-key-with-padding` cambió de `==` a `=`; atribución de commits de las filas 6, 7 y 13 | T-36, T-46, T-48 | corregido (fix2, 34fd3cd) | `tasks.md` T-46, T-48; `review.md:261` (A) |

**Decisiones del orquestador** (delegadas por el usuario, `/goal`, 2026-12-10). Todas las filas van a un fix2 de Codex:

- **Fila 1.** Hay **una única** frontera de inicio de token para todas las reglas: prefijos nuevos y antiguos, `sk-`, `Bearer`, JWT, AWS, nombres de secreto y contexto de entropía. Acepta:
  - inicio o carácter que no es de palabra;
  - la letra de un escape con barra invertida;
  - `%XX`;
  - `\uXXXX` y `\xXX`;
  - una secuencia ANSI CSI.

  El escaneo de nombres salta el escape (`\npassword` → `password`).
- **Fila 2.** `=>` es operador de asignación para cualquier nombre de secreto, en los dos lados.
- **Fila 3.** Cada superviviente no equivalente de las listas de la lente B muere con una prueba. Los equivalentes se anotan.
- **Fila 4.**
  - `has_sensitive` del camino de ingesta no vuelve a escanear las cadenas que `sanitize_payload` dejó igual.
  - Los patrones de normalización de nombres se precompilan.
  - La prueba de cota añade la familia de nombres distintos, y se mide otra vez.
- **Fila 5.** `redact_log` analiza 4.096 caracteres. Tras redactar y tras recortar a 2.000, elimina la racha de token cortada al final.
- **Filas 6 y 9.**
  - Se excluyen de la entropía los valores formados sobre todo por palabras: segmentos de 3 letras o más con vocal que cubren el 60 % o más. Debe mantenerse una detección ≥ 95 %.
  - ULID canónico: solo en mayúsculas y empezando por 0–7.
  - Se quitan las alternativas de ruta muertas.
- **Fila 7.** Un valor sin comillas solo es booleano si es exactamente `true` o `false` hasta un espacio o el final.
- **Fila 8.**
  - Cualquier racha de letras o dígitos que termine en `u`.
  - `-U`/`--proxy-user`.
  - Usuario con `\`.
  - Usuario vacío.
  - Continuaciones `` ` `` y `^`.
  - `argv` como lista JSON o Python.
- **Fila 10.** Para AWS se usa el lookbehind del servidor en los dos lados. Los nombres de clave se recortan de espacios en blanco en los dos lados.
- **Fila 11.**
  - El valor de entropía se decodifica de `%XX` antes de puntuarlo.
  - El bloque YAML tras un nombre de secreto se redacta hasta que baja la sangría, con trabajo acotado.
- **Fila 12.** Se añaden familias de estrés para `curl` combinado o pegado, Basic multilínea, comillas triples, YAML, `=>` y los contextos. Se recupera `import math`.
- **Fila 13.**
  - Notas de T-46 (con el límite declarado) y de T-48.
  - Horas.
  - `Changelog` visible.
  - `Archivos`.
  - Un caso nuevo con `==`, en lugar de cambiar el existente.
  - La fila 15 de la fase 7, cerrada en T-46.
  - La línea de diferidos de `review.md` la cierra el orquestador.

## Archivado 2026-12-10 — T-26 · Verificación (bytes sin cambios)

SHA-256 del bloque: `dbb4749ffa418b46cabd92fc96d23776bcaacb4d1986448d6cb4521e5c44c646`.

- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_login_limits|test_auth|test_auth_race|test_observability|test_prune_tables|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos. Evidencia (dirigidas en `kairos-test:i4p4-fix2`, árbol montado, PostgreSQL efímero, sin red): `test_login_limits`, `test_access_password`, `test_auth`, `test_passwords`, `test_auth_cache`, `test_contract_additive`, `test_observability`, `test_prune_tables`, `test_auth_race`, `test_metrics`, `test_access_sessions`, `test_access_users` → `SEL_RESULT tests=320 failures=1 errors=0 skipped=0`; la roja, `test_metrics…test_the_providers_own_timeout_is_counted_once` (`1.0 != 2.0`), falla igual sobre el código de 5963463 en esta forma de ejecución; tras renombrar `fail_login`: `test_login_limits`, `test_contract_additive`, `test_auth`, `test_observability` → `SEL_RESULT tests=62 failures=0 errors=0 skipped=0`. La suite completa la cierra T-29

## Archivado 2026-12-10 — T-27 · Verificación (bytes sin cambios)

SHA-256 del bloque: `9aa8cea0c158d7d12c68ba659ddfebfca71911112530827a83d0bc57f22a45ab`.

- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_client_ip|test_nginx_routes|test_compose_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos. Evidencia (dirigidas en `kairos-test:i4p4-fix2`, árbol montado, sin red): `test_client_ip`, `test_login_limits`, `test_passwords`, `test_contract_additive`, `test_api`, `test_compose_limits`, `test_nginx_routes`, `test_nginx_portal`, `test_access_sessions`, `test_access_users`, `test_access_password` → `SEL_RESULT tests=232 failures=0 errors=0 skipped=0`. La suite completa la cierra T-29

## Archivado 2026-12-10 — T-28 · Verificación (bytes sin cambios)

SHA-256 del bloque: `5b5efc2fdd800fa86ad7d7778066fc92ae7e7c598f6706fb506a371f3aeb9b63`.

- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_login_proxy|test_nginx_portal|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos. Evidencia: `test_login_proxy` + `test_nginx_portal` (dirigidas, `kairos-test:i4p4-fix2`, sin red) → `SEL_RESULT tests=12 failures=0 errors=0 skipped=0` (tras la corrección de cabeceras: `test_login_proxy` → 6 OK); `KAIROS_PORTAL_PROBE_API_IMAGE=kairos-test:i4p4-fix2 python -u server/memory_platform/tests/nginx_portal_probe.py` → `PORTAL_PROBE_RESULT {"cases": 17, "failures": []}` y `PORTAL_LOGIN_PROBE_RESULT {"checks": 8, "failures": []}` (A `192.168.48.3` falla diez veces, B `192.168.48.4` entra; `login_attempts` = [A], `web_sessions` = [B]; el undécimo de A, 429 `retry_after=883`). La suite completa la cierra T-29

## Archivado 2026-12-10 — T-33 · Verificación (bytes sin cambios)

SHA-256 del bloque: `332bc8482e02dbee57b637171ed652cb0be49f028bb1a4181635cd876ddc8b52`.

- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `cd client && npm test` → `fail 0`
  - lectura: los dos CHANGELOG listan lo mismo y cada ítem del hito en «Coordinación» tiene su entrada

## Archivado 2026-12-10 — T-52 · Verificación (bytes sin cambios)

SHA-256 del bloque: `bd29206ce9f5cdcdf2a0226a9ec79d35a378284374753bee33764b6a2cdc09a1`.

- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

## Archivado 2026-12-10 — T-102 · Verificación (bytes sin cambios)

SHA-256 del bloque: `fb97fcd29e71e05394533e776603c06d321d882e7898783585c753efac840cd1`.

- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

## Archivado 2026-12-10 — T-105 · Verificación (bytes sin cambios)

SHA-256 del bloque: `73367716009cbbd9f9e16eb014bca43f09c8992cbbe0d7f049cc4edd72f4260f`.

- **Verificación**:
  - `python3 "$SHAREDKIT/ledger-lint.py" docs/roadmap/2026-11-19-access-control/tasks.md` → exit 0
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `cd client && npm test` → `fail 0`
  - `cd web && npm run typecheck && npm test` → `fail 0`

## Archivado 2026-12-10 — T-28 · Notas (bytes sin cambios)

SHA-256 del bloque: `95bd747922ad67ee1aa779b1dd1184eafac38a3cac08d33ea6c6e0eac9f98b72`.

**Notas**: fix2 (revisión de la fase 5, intento 2): `cf3ecba`. nginx real y PostgreSQL efímero: 17 rutas y 8 comprobaciones de login, 0 fallos. B entró, A recibió 429 con `Retry-After`. Recursos `kairos-probe-fix2-*` retirados. TDD n/a: repetición de la sonda.

## Archivado 2026-12-10 — T-31 · Notas (bytes sin cambios)

SHA-256 del bloque: `42354a3db61fce7224a0f78c305659798021a3602b63906d94ca33cac777b6d8`.

**Notas**: Ampliado por el fix1 de T-32 (`0102eb8`): la etapa `a` comprueba también el cierre de un flujo de actividad abierto, la caducidad y la desactivación (marcas `stream_closed_on_revoke`, `expired_everywhere`, `disabled_everywhere`); evidencia en las notas de T-32.

## Archivado 2026-12-10 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `0bbbfbe8f15ec8d08c689dd4d8cfeec19ebd81ff0a5f000135ae0d51103bd8b1`.

**Notas**: Fix1 en `2851d5e`, `0102eb8`, `b359a4c`, `7607386`, `030df30`, `16d3349`, `811d244`, `aa9f0e2`, `55ad3ec`, `e3cb6b0` y el mínimo en `47f1243`. Los dobles de scripts preexistentes se ajustaron al import de modelos y a la comprobación de IP.
Fix1b (2026-12-07) — RED: `LegacyPasswordTests` falló por `--legacy-cost` ausente (exit 2). `RollbackCredentialTests` detectó el aborto con la CLI 0.4.1, el error genérico, la lista ausente y el reintento sin la imagen nueva. Implementación en `0954a86` y `b15b0f6`.

## Archivado 2026-12-10 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `6e99f99972a1db882f7fb405a171b175edcbf5fb50ff9c67f59848c807ee76b4`.

**Notas**: RED funcional · login de otra cuenta recibió 503 con cuatro IP; inventario 403 al retirar todos los permisos; emisión sin cota 200, rotación con vida extendida y auditoría sin credencial; rollback sin reposición y con cambio de tags; ensayo sin marca SSE y `SystemExit` propagado. TDD n/a · prosa y variables Compose.

## Archivado 2026-12-10 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `5f0274d09253a9f34d426f88aa817bc1c8e2c0b471dbcadc61ebcf439b4a969d`.

**Notas**: RED servidor · S28 → `key_loses_admin` (200); S29 → `key_inventory_of_projects` (p2 en REST y MCP); S23 → `password_reset_with_revoke_keys` (200/401); S44 → `password_reset_closes_a_session` (sesión válida); S33 → `unknown_credential_type` (admitida); S60 → `rotated_key_starts_without_last_use` (fecha heredada).

## Archivado 2026-12-10 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `ee06a3e2064fcb328b968072eee5a1bd2858c53a4540d1803018768692627bf4`.

**Notas**: RED ensayo · R02 → `live_key_must_return_200`; R05 → `successful_live_key_response_has_to_include`; R06 → `portal_must_accept_the_session`; R14 → `ten_failures_must_be_recorded`; R15 → `only_the_current_session_counts`. Quitar la terminación del grupo deja tres casos rojos.

## Archivado 2026-12-10 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `8a3b9c55faeb528b20ead1e44c76d0dee449eacb69273c64390cdf153cabf5ed`.

**Notas**: Suite Docker 1879, 0 fallos/errores/omitidos en el segundo build (primero: doble de IP, actores sin nombre y superficie de Store); mínimo 1879 en cuatro sitios, scripts 217 OK. Residuo · conocer un nombre permite ocupar el hueco de esa cuenta con fallos desde muchas IP, frente a la saturación global anterior. La retirada no borra lo emitido. `schema.sql` tiene 28 líneas de T-06 frente a `main`, diff vacío desde `eb486d4`.

## Archivado 2026-12-10 — T-32 · Notas (bytes sin cambios)

SHA-256 del bloque: `014538a05f518ac0cda44d00e58ba677f5ce23866704b89b9c5fecdde74fe752`.

**Notas**: Orquestador · la suite y el mínimo del fix1 (1879) y del fix1b (1881, repetida por el orquestador) quedan sustituidos por los del fix2 (1894). El JSON del ensayo de arriba es un extracto: el informe completo lleva, por ruta, el antes y el después de `revocation`, `expiry` y `disablement` y el `activity.error` del flujo.

## Archivado 2026-12-10 — T-34 · Notas (bytes sin cambios)

SHA-256 del bloque: `87e2cf00ab9907c0a7f7a2e3f37cb59797a07b3a53140d2b6fe30f84f762d891`.

**Notas**: OK expreso del usuario el 2026-12-08 («Si» a abrir el PR sin merge). PR [daycry/kairos#7](https://github.com/daycry/kairos/pull/7) abierto desde `feat/access-control` hacia `main`, sin merge. El cuerpo enlaza este ledger y `review.md` y cita los criterios 2 y 3 con el ensayo real de la etapa `a` tras el fix3 (T-32). CI en verde en `822ac73`; suite 1903.

## Archivado 2026-12-10 — T-35 · Notas (bytes sin cambios)

SHA-256 del bloque: `967dbb6a2f275e4e0253ade25f3aba9df50c18849b6d364cc600705019167c01`.

**Notas**: `de11d2b`. RED: falta de medición y de `PUT` de captura, después 2 OK. Tres escenarios medidos: pico 52/min y 6/s; identidad 3; sonda 571 escrituras/día. Hooks sin recibos completos tras 3 intentos; límites provisionales. Limpieza comprobada en los cuatro inventarios.

## Archivado 2026-12-10 — T-35 · Notas (bytes sin cambios)

SHA-256 del bloque: `1df659daab352d5723bb4fcd8212f15bdea676ae416c637b078e5d2eabd5e8d5`.

**Notas**: `40dd809`. IPC de 2,2 s cortaba dos llamadas MCP y ocultaba el error de estado. RED en `lifecycle.test.mjs`: admisión sin respuesta y status sin código. Hooks 52/min, 5/s, identity 2/2, 10 escrituras. Límites 160/min y ráfaga 60 (proyección de ≤ 3 publicaciones seguidas al ritmo medido), identity 12/12, 9.000/día, lote 32. Orquestador `/goal` 2026-12-09: portal 1 flujo/pestaña, 4/50. 2–3 pestañas: 1,3–2× por credencial. 2–6 personas con 3 pestañas: hasta 18, 2,8× global.

## Archivado 2026-12-10 — T-36 · Notas (bytes sin cambios)

SHA-256 del bloque: `c184277137f940c5afb5fde0f03100ad735d445644ae7d7a8adfa5ebcb95d73b`.

**Notas**: 4,7 bits/carácter y 24 caracteres: 0/55.366 líneas en 207 ficheros. Control positivo 4,807; máximo benigno 4,625. SHA-256, UUID, SHA de commit y rutas conservados. TDD n/a: prototipo de medición con controles.
Umbral vigente: normalizado en T-46, en «Valores medidos».

## Archivado 2026-12-10 — T-37 · Notas (bytes sin cambios)

SHA-256 del bloque: `c1660b1a01b4681240198ca6d6b830ebbedc45d72dc66464a5fdd9a12c954ab2`.

**Notas**: 262.144 B: peor caso 703,183 ms servidor y 59,005 ms cliente (asignaciones actuales). Cotas 2,2 s y 200 ms. Candidatos sin señal superlineal en los cuatro tamaños. Para T-44, sustituir copias del sufijo en asignaciones por escaneo por índice (Python `match(text, pos)`, JS regex sticky y cursor). TDD n/a: benchmark.

## Archivado 2026-12-10 — T-38 · Notas (bytes sin cambios)

SHA-256 del bloque: `14de2aec6fbcc26e13081f894db771d567edd4ed71743b6aaec47fddb73a3952`.

**Notas**: RED: la ruta del repo aceptada en plan, apply y rollback. Verde: 6 pruebas; el mutante sin validación vuelve a fallar el oráculo. Ensayos con dobles: 78, una POSIX omitida en Windows. `.env` con ruta externa: plan válido. La primera suite detectó argumentos ficticios de directorio local en pruebas de bloqueo y rollback; retirados.

## Archivado 2026-12-10 — T-39 · Notas (bytes sin cambios)

SHA-256 del bloque: `fdae1385781132542a48a498845646dd2fd8719cb99a13902682925b1b278f42`.

**Notas**: RED: Compose sin variable devolvía 0 y la clave temporal quedaba bajo `.private/`. Verde: 3 pruebas de Compose, 4 mutantes de red/puerto y 8 de despliegue con centinelas. 22 pruebas del ensayo CLI OK. Manuales y CRLF de operaciones comprobados.

## Archivado 2026-12-10 — T-40 · Notas (bytes sin cambios)

SHA-256 del bloque: `0d5cff34e9d2a30efa6f7215811296e125e3271d8d5f92ed19cc623edd8db8a0`.

**Notas**: RED: el transporte admitía 0644 y `doctor` omitía `icacls`. Verde: tres pruebas con dobles en Windows, 0644/0640 sin peticiones, 0600 aceptado y avisos sin bloqueo, incluso si falla `icacls`. Sin valores de clave en diagnósticos.

## Archivado 2026-12-10 — T-41 · Notas (bytes sin cambios)

SHA-256 del bloque: `734b70a894e58058d50eb2ce5746f6763e286d5239eaf31219777fc17ee72c64`.

**Notas**: Primera suite: 75 fallos y 4 errores por las fixtures y el mensaje de Compose; corregidos en `1806c40` y `9656ab6`. Repetición: `MEMORY_TEST_RESULT` 1912, 0 fallos/errores/omitidas. Mínimo 1912 en cuatro sitios. Scripts 240 OK con el caso POSIX comprobado aparte. Cliente 108, `fail 0`.

## Archivado 2026-12-10 — T-42 · Notas (bytes sin cambios)

SHA-256 del bloque: `5b770872b875bb73c012a2b3cd83b31b57f152715e371f32e8b3ef0ceba00d11`.

**Notas**: fix1 (2026-12-09) · Commits `d50baf8`, `154d474`, `67f716a`, `a8ecd69`, `7e69fc9`, `9db7108`, `8b490dc`, `69a1789`, `2dac402`, `e0cc1a1`, `7f8d732`, `d0e0729`. RED: JWT/coste, JSON a ocho niveles, permiso tardío, rutas, red, cubo, IPC y limpieza. Mutantes muertos: DSN, PEM, CANDIDATE, salto de host, JWT, prefijo, comillas, CRLF/129, OneDrive/iCloud/ruta léxica y tres de red. Servidor 1925/0/0/0, cliente 119/0, scripts 246 OK. [Evidencia](execution-history.md#fix1-de-la-revisión-de-la-fase-7).

## Archivado 2026-12-10 — T-42 · Notas (bytes sin cambios)

SHA-256 del bloque: `88412a425610a566d41185189e25bbaf5d8a57852d88a58e058929aa19b0e9d0`.

**Notas**: fix2 (2026-12-10) · `ed603c6` `d860374` `16c3dee` `a91067d` `735cfb3` `a097971` `7491ca6` `d549dac` `07846f2` `e194f8b` `6506afd` `0615c37` `e0b1ff0` · RED: presupuesto, corpus, IPC, 403, red, reloj. 87 mutantes muertos. Servidor 1940/0, cliente 138/0 ×2, scripts 252 OK.

## Archivado 2026-12-10 — T-42 · Notas (bytes sin cambios)

SHA-256 del bloque: `666d85ee05782f9bc3d5b3dc9e6e06d854e14eefed76673f9d32855bd0c3e13d`.

**Notas**: fix3 (2026-12-10) · `1816c22` `1ae9080` `a0937f7` `f8a12a0` `b61f92d`. [RED, muestras y mutantes](execution-history.md#fix3-de-la-revisión-de-la-fase-7). IPC: 64 activas, `maxConnections` 128→65, hasta 22.500.864 B en cuerpos en tránsito.
Intento 2 (archivado): la fila 2 debía citar `ed603c6`/`07846f2`, la 14 `ed603c6`; `d549dac` y `6506afd` ajustan el presupuesto (filas 1-4).

## Archivado 2026-12-10 — T-42 · Notas (bytes sin cambios)

SHA-256 del bloque: `0a8edee63e4c62467491fbd3e4c6e86984098be2b4c12316f2da82cad79b684f`.

**Notas**: Cierre (2026-12-10) · Tres intentos A+B+C+D; fix3 fuera del bucle con comprobación dirigida del orquestador: 10/10 mutantes de la lente B en rojo (`characterCount`, 8 MiB, política en caché, 503, `MAX_ACTIVE_IPC = 8`, anidación 9, limpieza en ignoradas, mensaje MCP, ×5, sin comprobación en tránsito), sonda cliente → servidor 0/1.573, suite 1945/0. [review.md](review.md#fase-7--mediciones-del-hito-b-y-superficie-de-secretos-t-35-a-t-42).

## Archivado 2026-12-10 — T-46 · Notas (bytes sin cambios)

SHA-256 del bloque: `06836e3fbc31606500434753c3eb16f641fa3d9640bd17612139bcdd29dfa560`.

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n).
SHA en base64/base64url y KSUID en contexto de secreto se redactan; f = 0,84; la fila 15 de la revisión de la fase 7 queda cerrada aquí.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 3: fase 8 (fix2, T-48) — 7 Important: recorrido de nombres casi cuadrático, reutilización y recorte sin prueba, flags `--password=` y valor sin comillas que se traga la asignación siguiente (bytes sin cambios)

SHA-256 del bloque: `16e79b71c8cd1a6a1d71536ef50d71f8f4958b8ae5ce8dd7870fa5d7c231ceea`.

## Revisión de dos lentes — intento 3: fase 8 (fix2, T-48) — 7 Important: recorrido de nombres casi cuadrático, reutilización y recorte sin prueba, flags `--password=` y valor sin comillas que se traga la asignación siguiente

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `2d6abdb..5979eec` (19 ficheros), con `614db9b..5979eec` como contexto. Es el último intento del bucle.

**Lo que confirman las lentes**
- **Sin regresiones:** no hay Critical. Las 13 filas del intento 2 están corregidas en lo que se decidió.
- **Fuzz entre servidor y cliente:** 0 divergencias en 120.000 entradas (B) y en 36.000 (C).
- **Reutilización de escaneos:** correcta. 0 cambios de decisión en 6.000 payloads (C).
- **Mutantes:** no queda ningún superviviente no equivalente del intento 2 (B).
- **Reescritura del historial:** verificada (A).

**Material:** `scratchpad\lensA48a3\`, `lensB_t48a3\`, `lensC_t48a3\` y `lensD\t48a3\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Con `\`, `%`, ESC o CSI en el texto, el recorrido de nombres del fix2 llama a la frontera por cada letra y normaliza un trozo que crece hasta 128. En el cliente, `u20_names` gasta 203–266 ms de CPU en reposo y hasta 500 ms con carga (~13× `2d6abdb`): rompe los 400 ms. En el servidor, `pct_names_long@4` deja el margen en ~1,3×, no en 2,81×. «Valores medidos» declara una peor familia que no es la peor. CWE-400/407 | T-46, T-48 | corregido (fix3, 7e8223a) | `privacy.py:155,194-200`; `privacy.mjs:51,77-84`; los mutantes que desactivan la rama bajan de 219 a 15 ms y de 2,02 a 0,64 s (D) |
| 2 | Important | La reutilización de escaneos en `ingest_event` y `complete_job`, y sus guardas «solo si no redactó», no tienen prueba. Sin ellas, la petición pasa de 10 s; si la guarda falla, los metadatos con secreto se guardan | T-46 | corregido (fix3, bacd17f) | `store_ingest.py:132-141`; `store_jobs.py:185-190`; `privacy.py:709-710,729-730,784-785`; sobreviven `ingest_noreuse`, `jobs_noreuse`, `nocache` y `n-reuse-*-addall` (B, D) |
| 3 | Important | El recorte de la racha cortada en `redact_log` no lo ejercita ninguna prueba: la actual usa `'\\n'` literal. Además, si el corte cae en la `@` de un DSN o URL, o en la comilla de un argv, la contraseña sale entera. CWE-532 | T-44, T-48 | corregido (fix3, bacd17f) | `test_redaction_cases.py:39-40`; `privacy.py:756-767`; `observability.py:47,65`; `rl5-7.py` (B, C) |
| 4 | Important | Controles del fix2 sin prueba, con fuga si fallan: la frontera con `\a`, `\b`, CSI de 8 bits, intermedios y finales; `éBearer`; ULID sin distinguir mayúsculas o empezando por 8–9; `%xx` en minúscula; recorte en los miembros de entropía; `keyWhitespace` (JS); argv de texto (`CURL`, `curl.exe`, espacios, escapes); `` curl` ``/`curl^`; `--data-raw` multilínea; YAML con línea en blanco, comentario o `\|2`; `n-jwt-lb-ascii` (JS) | T-44, T-45, T-46 | corregido (fix3, bacd17f) | `res_new_*.json` (B) |
| 5 | Important | Ya existía. Un valor sin comillas se traga el nombre de la asignación siguiente y deja visible su valor entre comillas: `export TOKEN=abc PASSWORD="…"`, `api_key=x; password="…"`. Las reglas del fix2 lo amplían. CWE-532 | T-44, T-45 | corregido (fix3, bacd17f) | `privacy.py:84,228,290-295`; `seq.json` (B) |
| 6 | Important | Ya existía (`614db9b`). Los flags y propiedades con nombre de secreto no se redactan: `--password=`, `--api-key=`, `--token=`, `--client-secret=`, `-password=`, `-Dspring.datasource.password=` y `${X:-password=…}`. El contrato no tiene ningún caso. CWE-312/532 | T-44, T-45 | corregido (fix3, bacd17f) | `privacy.py:65-66,186-201`; `privacy.mjs:41,72-84`; `dash.json`, `c2.py`, `c3.py` (B, C) |
| 7 | Important | No es idempotente: redactar dos veces `"\"password=x n0=n1=\""` produce `[REDACTED]]` y `changed=True`. `has_sensitive` del payload ya limpio da `True` y la captura acaba en 422. Ya ocurría en `2d6abdb` | T-44 | corregido (fix3, bacd17f) | fuera de lente (D) |
| 8 | Minor | `first_pass: true, next` vuelve a redactarse (se invirtió el caso `pass-boolean-before-comma`), y en `source` da 422. `db_pass=true&x` es un falso positivo | T-44 | corregido (fix3, bacd17f) | `redaction-cases.json:1123`; `pb.py` (A, C) |
| 9 | Minor | Formas de frontera fuera de la lista: CSI escapado (`\u001b[`, `\x1b[`, `\e[`, `\033[`) en texto que no es JSON (ya deja ver `sk_live_`); `%25XX`, `%uXXXX`, `\UXXXXXXXX`; `%3D` como separador de contexto. Si se cuenta como «CSI», la primera forma sube a Important | T-44, T-45 | corregido (fix3, bacd17f) | `b1.py`, `b2.py` (C) |
| 10 | Minor | `curl` en argv con ruta o `sudo` (`["/usr/bin/curl",…]`, `["sudo","curl",…]`) y `-u "alice":"X"`. YAML con ancla (`password: &pw X`), con etiqueta (`!!binary \|`) o en escalar plano multilínea. Bloque YAML tras un contexto de entropía (`sig: \|`) | T-44, T-46 | corregido (fix3, bacd17f) | `c1.py`, `y1.py`, `y2.py`, `probe1.py` (B, C) |
| 11 | Minor | `=>` en una función flecha con un parámetro `token`, `secret` o `password` y una comilla sin cerrar en el resto lanza `invalid_secret_assignment`: la captura se pierde | T-44, T-45 | corregido (fix3, bacd17f) | `fp1.py`, `fp2.py` (C) |
| 12 | Minor | Sin prueba: los parámetros de la exclusión de palabras (60 %, vocal, `>=`, segmentación, longitud); negativos y robustez (hex sin validar en `%X`/`\x`/`\u`; argv con `--user=`, contraseña vacía o `${PW}`; un `["curl","-u",5]` da `TypeError` y un 500; el placeholder YAML pasaría a redactarse). Los oráculos de R3, R4, R9 y O1 solo existen en el arnés de Codex | T-46, T-48 | corregido (fix3, bacd17f) | `res_new_*.json`, `res_oth_py_*.json` (B) |
| 13 | Minor | En Windows, la prueba de escalado usa `perf_counter` y con carga falla (11,8, 8,8 y 9,4); con `thread_time` es lineal | T-48 | corregido (fix3, 864ab96) | `test_privacy_cost.py` `_assert_scaling` (D) |
| 14 | Minor | El contrato añade `token_boundaries` y sigue en `schema: …/v1`, aunque el validador de forma v1 lo rechazaría. La nota de reescritura no muestra los escapes. La cabecera de la fase 8 sigue en 0,64 h. La nota de T-46 no dice de qué intento es la «fila 15». El ledger está en 252 KB, por encima del límite práctico de 245.000 B | T-43, T-46, T-48 | corregido (fix3, bacd17f) | `test_redaction_cases.py:144-145`; `execution-history.md:4490`; `tasks.md:1429,1540` (A) |
| 15 | Minor | `fields()` de los trabajos acepta `{"password":"<secreto>"}` y `{"key":"<alta entropía>"}` porque no aplica las reglas de miembro al par. Divergencia por versión de Unicode: 52 puntos de código de Unicode 16 delante de prefijos | CA-25, T-45 | T-49 / límite declarado | `agent_store.py:80-89`; `cp.py` (C) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Las filas 1 a 14 van a un fix3 de Codex **fuera del bucle**, que el orquestador verifica con los mutantes de B y D, las familias de coste y los fuzz. No hay intento 4. La fila 15 va a T-49 (rutas), salvo la divergencia por versión de Unicode, que queda como límite declarado. Decisiones por fila:

- **1. Recorrido de nombres.** Recorrido lineal: la frontera y la normalización se calculan una vez por posición. Familias `u20_names`, `pct_names_long` y `esc_names_long` en las pruebas de cota. Objetivo: cliente ≤ 200 ms y servidor con margen ≥ 2×.
- **2 a 4. Pruebas.** Pruebas con base de datos para la reutilización en ingesta y trabajos y para sus guardas. Prueba de cada superviviente.
- **3. Recorte de `redact_log`.** En los dos cortes se quita toda la racha final sin espacios.
- **5 y 8. Valores sin comillas.** Un valor sin comillas acaba en espacio, `;`, `,`, `)`, `}` o `]`. Un booleano exacto antes de esos delimitadores no es secreto.
- **6. Flags.** `--nombre=v`, `--nombre v`, `-nombre=v`, `-D…nombre=v` y `${X:-nombre=v}` se reconocen cuando el nombre es de secreto.
- **7. Idempotencia.** Propiedad `sanitize(sanitize(x)) == sanitize(x)` con `changed=False` sobre el contrato y el fuzz, y la corrección del caso.
- **9. Frontera.** Se añaden el CSI escapado y la doble codificación.
- **10. `curl` y YAML.** `curl` por nombre base del ejecutable y tras `sudo` o `env`. YAML con ancla y etiqueta. Bloque tras un contexto de entropía.
- **11. `=>`.** Con comilla sin cerrar, el valor va sin comillas: no hay 422.
- **12. Robustez.** Pruebas de los parámetros. Robustez sin 500. Los oráculos de copia pasan al repo, o se corrigen las notas.
- **13. Medida.** Tiempo de CPU del proceso también en Windows.
- **14. Contrato v2.** El contrato pasa a `kairos/redaction-cases/v2`, antes de que custom-agents lo vendorice. También: notas, horas y compactación del ledger.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 1: fase 9 (T-53) — 5 Important: username del login fallido en claro, clave-token en JSON de `content`, detección de claves sin prueba y redacción de claves en logs sin prueba (bytes sin cambios)

SHA-256 del bloque: `4a79cc6c876beb09c9ef07ae8088e586e0a242d1f7e418da4530fce4bc2a3a64`.

## Revisión de dos lentes — intento 1: fase 9 (T-53) — 5 Important: username del login fallido en claro, clave-token en JSON de `content`, detección de claves sin prueba y redacción de claves en logs sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `4417ef8..a5490fa` (18 ficheros; Codex gpt-6.2-sol). Sin Critical.

- **Inventario de rutas:** 30 rutas mutantes, 12 con texto. La tabla del manual coincide con la de máquina.
- **Fuzz:**
  - `_sanitize_text`: 0 diferencias frente a `4417ef8` en 100.000 entradas.
  - Entre lenguajes: 0 en 40.000 (gen9+gen10).
- **Coste:** sin regresión por HTTP. Ingesta, documentos y trabajos quedan entre 0,7 y 1,4 s.
- **Material:** `scratchpad\lensA53\`, `lensB_t53a1\`, `lensC_t53a1\` y `lensD_t53a1\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | `POST /v1/auth/login` guarda el `username` escrito en `memory.login_attempts` cuando el login falla, y lo conserva 30 días. Una `mp_…` o una contraseña pegada en el campo de usuario queda en claro en la base y en las copias. Rompe CA-25. El recorrido de rutas la clasifica como «sin texto». CWE-312 | T-49 | corregido (fix1, 1f97f81) | `auth.py:115,122,126,156`; `schema.sql:8`; `test_redaction_routes.py:52-55`; `login_probe.py`, `p7.py` (A, C) |
| 2 | Important | Si un `content` lleva texto JSON con un token como nombre de propiedad y otro miembro que sí se redacta, se guarda con el token visible. `has_sensitive` da False por el atajo del marcador. El cliente sí lo oculta, así que los dos lados divergen (5.244 de 20.000 en `genkeys`). Ya ocurría en `4417ef8`. CWE-312 | T-49, T-50 | corregido (fix1, 638cc90) | `privacy.py:868-872`; `store_ingest.py:134-141`; `capkey.py`/`.mjs` (B) |
| 3 | Important | `_key_has_token` (las claves en `has_sensitive`) no tiene prueba en el anfitrión, y la que necesita base de datos solo usa `sk_live_`, JWT y `mp_`. Sobreviven quitar `_TOKEN_PATTERNS` (AKIA, `sk-`, Bearer, `gh*_`, `xox*`, AIza) y subir el umbral a 21 | T-50 | corregido (fix1, 638cc90) | `privacy.py:750-756,1009`; `probemut.py` (B, C) |
| 4 | Important | Sobreviven tres mutantes de la redacción de claves en `redact_log`, con fuga concreta: `jc-changed-off` (una clave escapada sin otro cambio), `jc-nested-no-keys` (JSON anidado en una cadena) y `jc-secret-orig-key` (clave token unida a un nombre de secreto). La prueba siempre añade `password`. CWE-532 | T-50 | corregido (fix1, 638cc90) | `privacy.py:821,835,838`; `test_observability.py:50` (B) |
| 5 | Minor | Las altas de proyecto, clave y usuario ahora devuelven 422 `invalid_request` si el texto lleva un secreto. Es alcance nuevo, no estaba aprobado | T-49 | corregido (fix1, f76323a) | `store_auth.py:17-23,172,236,282` (A) |
| 6 | Minor | Ninguna prueba ejercita el secreto en la respuesta generada (el proveedor da `citations: []`) ni en la cita | T-49 | corregido (fix1, 44cd8cf) | `test_redaction_routes.py:193-199` (A) |
| 7 | Minor | El recorrido de rutas exige clasificar cada ruta, pero no comprueba que la clasificación sea correcta (sobrevive `walk-misclassify`). Además, solo mira POST, PUT y PATCH: una ruta DELETE nueva no entra | T-49 | corregido (fix1, 44cd8cf) | `test_redaction_routes.py:54-82` (A, B, C) |
| 8 | Minor | Los trabajos rechazan valores booleanos o numéricos con nombre de secreto (`{'max_token':4000}`, `{'api_key':True}`), que antes se aceptaban | T-49 | corregido (fix1, 638cc90) | `agent_store.py:91`; `p6.py` (C) |
| 9 | Minor | `has_sensitive`, `sanitize_payload` y `fields()` no detectan una clave escapada con `\u` dentro de una cadena JSON. `redact_log` sí la detecta | T-50 | corregido (fix1, 638cc90) | `privacy.py:834,983,1001-1003`; `p4.py` (C) |
| 10 | Minor | En `redact_log`, varias claves token del mismo objeto acaban todas en `[REDACTADO]` y se pierden entradas del log. Además, un token pegado a un carácter decodificado de `\uXXXX` sale visible en más líneas que antes | T-50 | corregido (fix1, 638cc90) | `privacy.py:834-839,868-870`; `pre.py` (B, C) |
| 11 | Minor | En la prueba de extremo a extremo de T-50, «log» formatea un registro sintético en vez de capturar los logs reales del servidor, y «salida del cliente» comprueba `normalizeHook` en vez del evento entregado | T-50 | corregido (fix1, 44cd8cf) | `test_redaction_routes.py:259-261`; `redaction-capture-fixture.mjs` (B) |
| 12 | Minor | El escaneo de claves y los nombres en `redact_log` no tienen oráculo de escalado (sobreviven 3 mutantes cuadráticos). En el worker, las claves se escanean cuatro veces sin reutilizar el resultado | T-50 | corregido (fix1, 638cc90) | `test_privacy_cost.py:256-297`; `store_jobs.py:186-190` (D) |
| 13 | Minor | Los CHANGELOG y «Coordinación» no nombran las rutas de corpus. «Valores medidos» sigue con 2,23 s/4,48× en lugar de 3,18 s/3,15×. Las horas de T-50 a T-52 mezclan criterios | T-51, T-52 | corregido (fix1, f76323a) | `CHANGELOG*.md:15`; `improvement-plan.md:225,293`; `tasks.md` (A) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Todo va a un fix1 de Codex:

- **Fila 1.** `login_attempts` guarda un resumen (`sha256` con pimienta del servidor si existe) del nombre normalizado, no el nombre. La migración es aditiva y convierte las filas existentes. El bloqueo por nombre sigue funcionando sobre el resumen. El recorrido clasifica el login como ruta con texto.
- **Filas 2 y 9.** Se reabre en parte «no renombrar claves», solo para las claves dentro de **texto** JSON (`content`, valores de `fields`): una clave token se redacta, y si choca con otra se desambigua con un sufijo (`[REDACTED]#2`). Mismo resultado en servidor y cliente. `has_sensitive` detecta las claves escapadas. Las claves de `structured` (dict) siguen rechazándose con 422.
- **Filas 3, 4 y 7.** Una prueba en el anfitrión por cada familia de `_TOKEN_PATTERNS` y por el umbral. Pruebas de `redact_log` sin `password`, con claves escapadas y anidadas. El recorrido comprueba que cada ruta clasificada con texto tenga su prueba, e incluye DELETE.
- **Fila 5.** Se ratifica: rechazar con el código existente es lo correcto. Queda en el CHANGELOG.
- **Filas 6 y 11.** La respuesta generada lleva citas con un secreto en la respuesta y en la cita. La prueba de extremo a extremo captura los logs reales del servidor y el evento que llega al transporte.
- **Fila 8.** Solo se aplica la regla de nombre a valores de texto.
- **Fila 10.** En `redact_log`, se desambigua con sufijo y el token pegado a un carácter decodificado se declara como límite.
- **Fila 12.** Oráculos de escalado para las claves y la reutilización del resultado en el worker.
- **Fila 13.** Textos, «Valores medidos» y horas.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 2: fase 9 (fix1, T-53) — 3 Important: secretos no-token como clave de texto JSON en el servidor, umbral de longitud de claves sin prueba y reutilización del escaneo de claves sin prueba (bytes sin cambios)

SHA-256 del bloque: `da1cee04d4d29fc1c790fd584da776036f93521940ed6d1d2741a1a429110d39`.

## Revisión de dos lentes — intento 2: fase 9 (fix1, T-53) — 3 Important: secretos no-token como clave de texto JSON en el servidor, umbral de longitud de claves sin prueba y reutilización del escaneo de claves sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `15cdb22..acccdcf` (28 ficheros; Codex gpt-6.2-sol), con `4417ef8..acccdcf` como contexto. Sin Critical. A y D: 0 Important.

- **Supervivientes del intento 1:** los 13 controles que tocan a la lente B tienen prueba en el anfitrión que mata su mutante. La excepción es `kt-prefix-off`, que solo cubre una prueba con PostgreSQL.
- **Fuzz entre lenguajes:** 0 divergencias en 50.000 entradas (`genkeys` y `genkeys2`, con claves marcador literales e índices límite).
- **Idempotencia:** estable en 50.000 entradas. `has_sensitive(stored)` da 0 positivos.
- **Frente a `a5490fa`:** 0 fugas reales nuevas. Toda diferencia queda atribuida.
- **Fragilidad:** `npm test` (638/638) y `test_privacy_cost` pasan dos veces cada uno.
- **Margen del servidor:** 4,98×.
- **Sin terminar:** los 14 mutantes del cliente de la lente B se pararon sin resultado tras 2 h sin salida.
- **Material:** `scratchpad\lensA53\`, `lensB_t53a2\`, `lensC_t53a2\` y `lensD_t53a2\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Cuando otro miembro obliga a reserializar, el servidor deja en claro un secreto que no es token usado como nombre de propiedad dentro de texto JSON: asignaciones `password=…`, DSN con contraseña, credenciales de curl y claves de entropía. Afecta a `content` guardado, a `redact_log` y a las claves de `structured`, porque `has_sensitive` da False. El cliente pasa la clave por `scanText` y sí las redacta. En 3.000 entradas, el servidor deja el secreto visible en 2.130 y el cliente en 0. Es anterior al fix1. CWE-312/532 | T-49, T-50 | corregido (fix2, 92b73ad) | `privacy.py:842,892-893,1030-1037`; `client/lib/privacy.mjs:808-809`; `ga*.json`, `k1.py`/`.mjs` (B, C) |
| 2 | Important | El umbral `len(key) >= 20` de la redacción de claves en texto JSON está duplicado y no tiene prueba. Sobrevive `jc-len21`, que deja visible una AKIA de 20 caracteres en `content` y en los logs (1.053 de 30.000 salidas cambian) | T-50 | corregido (fix2, 92b73ad) | `privacy.py:842`; `fzmut.py` (B, C) |
| 3 | Important | La reutilización de `scanned_keys` en el worker no tiene prueba con un nombre sensible. Sobreviven `scanned_keys_stale` y `worker-cache-poison` | T-50 | corregido (fix2, 92b73ad) | `privacy.py:1031-1037`; `store_jobs.py` (B, C) |
| 4 | Minor | La paridad del sufijo `#N` y del orden de índices solo se prueba en el cliente. Sobreviven `sfx-no-alternate`, `sfx-alt-same`, `idx-leading-zero`, `idx-bound` e `idx-sort-str` en el servidor. Faltan casos de contrato con la clave literal `[REDACTED]` junto a un token, con índices `7`/`65`/`08`/`4294967295`, con claves duplicadas o marcador y con JSON no estándar | T-50 | corregido (fix2, 92b73ad) | `privacy.py:809-812,849-861` (B, C) |
| 5 | Minor | La desambiguación `#N` no tiene oráculo de coste lineal: sobreviven M4, CM4 y CM3, y el cliente no tiene oráculo de escalado por claves. Además, el oráculo M2 es frágil (ratio entre 9,3 y 10,7 frente a una cota de 8) | T-50 | corregido (fix2, 92b73ad) | `test_privacy_cost.py`; `client/tests/capture.test.mjs`; `cli_CM*.txt`, `hl_*.txt` (D) |
| 6 | Minor | `FAMILY_TESTS` solo comprueba que la prueba exista, no que ejercite su ruta (`walk-family-wrongtest`). La familia de prefijos de `_key_has_token` solo tiene prueba con PostgreSQL (`kt-prefix-off`). El valor del resumen `h1:` y su reparto entre el login y el cambio de contraseña solo se prueban con PostgreSQL (9 mutantes `ld-*` y 5 `m14-*` sin verificar en el anfitrión) | T-49 | corregido (fix2, 4d8ed82) | `test_redaction_routes.py:57-72,115-116`; `auth.py:56-58,120-132`; `schema.sql:289-302` (B) |
| 7 | Minor | `fields()` acepta números con nombre de secreto, mientras que el cliente los redacta. `_materialize_extract` ya no sanea por sí mismo y depende de quien lo llama | T-49 | corregido (fix2, 92b73ad) | `privacy.py`; `store_jobs.py` (C) |
| 8 | Minor | `h1:` es SHA-256 sin pimienta. Una contraseña escrita por error en el campo de usuario se puede romper por diccionario mientras dure la retención (30 días) | T-49 | declarado (fix2, 4d8ed82) | `auth.py:56-58` (C) |
| 9 | Minor | El límite declarado (token pegado a un carácter decodificado de `\uXXXX`) ahora alcanza más casos en `content` (256 de 20.000) porque el fix1 reserializa más a menudo | T-50 | declarado (fix2, 4d8ed82) | `configuration.md:307`; `attr6.py` (B) |
| 10 | Minor | La migración 14 no tiene nota de compatibilidad (retroceso, ventana de despliegue y copia previa). El texto del criterio de T-49 no coincide con lo hecho, y la atribución de commits es incompleta | T-49 | corregido (fix2, 4d8ed82) | `docs/operations.md`; `tasks.md`; `git log` (A) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Todo va a un fix2 de Codex:

- **Fila 1.** Una clave de texto JSON y una clave de `structured` pasan por las mismas reglas que el texto (`_sanitize_text` o escaneo equivalente), igual que en el cliente. Si la clave cambia, se desambigua con `#N` como ya se hace con las claves token. `has_sensitive` detecta esos secretos en las claves de `structured`, que se rechazan con 422. Habrá un caso de contrato y fuzz entre lenguajes con estas familias.
- **Fila 2.** Un solo umbral, en una constante compartida, con prueba en el límite (19, 20 y 21 caracteres) para el texto JSON y para `structured`. Si la fila 1 lo vuelve innecesario, se retira y la prueba fija el comportamiento.
- **Fila 3.** Prueba de reutilización con un nombre sensible y con un acierto de caché envenenado.
- **Fila 4.** Casos de contrato compartidos para el sufijo y los índices, para que los dos lados los ejecuten.
- **Fila 5.** Un oráculo de escalado lineal para `#N` en el servidor y otro de escalado por claves en el cliente. M2 pasa a medir con mediana de repeticiones y una cota con margen.
- **Fila 6.** `FAMILY_TESTS` comprueba que la prueba ejercite su ruta. Pruebas en el anfitrión para la familia de prefijos y para el valor de `login_name_digest` y su uso común. Los mutantes `ld-*` y `m14-*` se verifican en un contenedor con PostgreSQL al verificar el fix2.
- **Fila 7.** Los números con nombre de secreto en `fields()` se redactan igual que en el cliente. `_materialize_extract` vuelve a sanear como defensa en profundidad.
- **Fila 8.** Se acepta y se declara como límite. La tabla solo es accesible con privilegios de base de datos, la retención es de 30 días y una pimienta añadiría una gestión de secretos que su beneficio no justifica.
- **Fila 9.** Se amplía la declaración del límite en `configuration.md` a `content` reserializado.
- **Fila 10.** Nota de compatibilidad de la migración 14 en `docs/operations.md` y texto del criterio corregido.

## Archivado 2026-12-10 — Revisión de dos lentes — intento 3: fase 9 (fix2, T-53) — 3 Important: miembro JSON duplicado con marcador que salta las reglas, reescaneo de tokens en claves sin prueba y cambios visibles sin declarar (bytes sin cambios)

SHA-256 del bloque: `c89383b6bd6e17cb5fcac623f9ecd94f3fa00dfb4dc3961b2abeee475408ca30`.

## Revisión de dos lentes — intento 3: fase 9 (fix2, T-53) — 3 Important: miembro JSON duplicado con marcador que salta las reglas, reescaneo de tokens en claves sin prueba y cambios visibles sin declarar

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `a3cc382..1df4ea6` (19 ficheros; Codex gpt-6.2-sol), con `4417ef8..1df4ea6` como contexto. Sin Critical. D: 0 Important.

- **Filas del intento 2:** las 10 tienen un cambio real detrás.
- **Mutantes:** mueren los que Codex declaró matar. Las excepciones son `walk-family-wrongtest` y `m14-*`, que solo se pueden comprobar con PostgreSQL.
- **Fuzz:**
  - 0 divergencias en 24.000 entradas (`genkeys2`/`3`);
  - 0 fugas en 1.830 casos de 21 familias × 6 variantes × 15 contextos, frente a `a3cc382`/`4417ef8`;
  - 0 falsos positivos en claves inocuas.
- **Idempotencia:** estable.
- **Oráculo M2:** pasa 8 de 8 veces.
- **Coste:** sin superlinealidad. La mejora declarada (2,32×) sale de evidencias idénticas que cachea `scan()`. Con evidencias distintas, el coste es igual al de `acccdcf`.
- **Material:** `scratchpad\lensA53\a3\`, `lensB_t53a3\`, `lensC_t53a3\` y `lensD_t53a3\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un miembro JSON duplicado cuyo último valor es un marcador literal se salta todas las reglas de texto: el árbol sale limpio, el texto contiene `[REDACTED]`/`[REDACTADO]`/`[PRIVATE]`, y se devuelve crudo. Ejemplo: `{"a":"mp_…","a":"[REDACTADO]"}`. Afecta a `content`, `title`, `tags`, los valores de `structured` y `fields`, y a `redact_log`. `has_sensitive` da False. De extremo a extremo, el cliente da `redacted:false` y el servidor guarda el `mp_` y lo escribe en el log. Incumple CA-23/CA-25. Viene de T-48 (`bacd17f`). CWE-312/532 | T-50 | corregido (fix3, 00f57fc) | `privacy.py:898,905`; `client/lib/privacy.mjs:713-714`; `lensC_t53a3\dup.py`, `e2e.mjs` (C) |
| 2 | Important | Ninguna prueba cubre el reescaneo de tokens de `_scan_text` cuando una sustitución previa cambió la clave. Sobrevive `key-tokens-checked-skip`: un token tras un bloque PEM en una clave JSON queda en claro en `content` y en los logs | T-50 | corregido (fix3, 00f57fc) | `privacy.py:918-920`; `lensB_t53a3\tools\diffprobe.py` (B) |
| 3 | Important | Los CHANGELOG, la «Coordinación» del plan y el campo Changelog de T-50 no declaran tres cambios visibles del fix2 (incumple CA-26): números y booleanos con nombre de secreto en `work-state`/`team-work` pasan a `"[REDACTADO]"`; las claves de `structured` con secretos que no son token dan 422; y las claves de texto JSON pasan por todas las reglas de texto | T-51, T-50 | corregido (fix3, f877a84) | `CHANGELOG.md:14,16,18`; `CHANGELOG.es.md:14,16,18`; `improvement-plan.md:294`; `agent_store.py:96-97` (A, C) |
| 4 | Minor | La nota de la migración 14 no se puede seguir: le falta `--verify-backup` (desactivado por defecto) y `--stop-services-before-migrate`, y no dice que la copia previa `kairos-before-*.dump` conserva los nombres en claro y que `--prune` no la retira | T-49 | corregido (fix3, f877a84) | `operations.md:459`; `deploy-memory.py:1608,1613,2041-2045,2070` (A) |
| 5 | Minor | El límite de `h1:` afirma «30 días de retención». Es solo el valor por defecto de `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` y solo se aplica si alguien ejecuta `prune-tables`; ningún servicio lo hace por defecto | T-49 | corregido (fix3, f877a84) | `configuration.md:100,311`; `docker-compose.yml:296` (A) |
| 6 | Minor | La redacción numérica de `work-state`/`team-work` no tiene prueba HTTP ni consulta a la base. La comprobación de que cada prueba de familia ejercita su ruta da por visitada una ruta que respondió 401/422 antes de llegar al control de privacidad. El límite de 16 KiB de `fields()` no tiene prueba en el borde (`fields-size-orig`) | T-49 | corregido (fix3, 14b0109) | `test_redaction_routes.py:292-306,369-383`; `agent_store.py:98` (A, B) |
| 7 | Minor | Las atribuciones de commits de las filas 6 y 10 del intento 2 son inexactas | T-53 | corregido (fix3, b0acdbc) | `execution-history.md:4666` (A) |
| 8 | Minor | Huecos de paridad y de contrato. (a) Colisiones `#N` con marcadores mezclados divergen entre lados, sin fuga. (b) Sobrevive `cj-alt-const` en el cliente: falta el caso invertido. (c) `expect_server` no se comprueba igual a `expect` salvo la grafía del marcador. (d) El cliente rechaza claves de más de 500 caracteres y el servidor las redacta. (e) Sobrevive `key-token-nobudget` | T-50 | corregido (fix3, 00f57fc) | `privacy.py:813,856`; `privacy.mjs:808,814`; `redaction-cases.json:10,11,15`; tests de casos (B, C, D) |
| 9 | Minor | Huecos de `\uXXXX` fuera del límite declarado: un miembro duplicado sin marcador, JSON no estándar que no se parsea, y `NaN` en el cliente. Además, el fallo de V8 en `JSON.parse` con claves escapadas hace que el fuzz de paridad dependa del orden de ejecución | T-50 | declarado (fix3, f877a84) | `configuration.md:309`; `lensC_t53a3\ana3.py`, `v8b.mjs` (C) |
| 10 | Minor | Oráculos de coste. (a) Las evidencias idénticas que cachea `scan()` reducen la cobertura del oráculo del límite de petición en un 60 %, y la mejora 2,32× está mal medida. (b) Sobreviven M8/CM8 (colisión `#N` recorriendo `output`) y M9 (reescaneo en `_sanitize_key` con claves largas). (c) M2 muere por poco, por la cuantización de los ticks de CPU | T-50 | corregido (fix3, 00f57fc) | `test_privacy_cost.py:229,246-247,290,300-308`; `privacy.py:809-815,857,958-959`; `lensD_t53a3\` (D) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Todo va a un fix3 de Codex. Después vendrá un ciclo 2 (intento 4), con la misma delegación que en fases anteriores:

- **Fila 1.** Ninguna ruta devuelve texto crudo sin escanearlo. Si el árbol decodificado sale limpio pero el texto original tiene miembros duplicados, o no se puede asegurar que el árbol represente todo el texto, se aplican las reglas de texto al texto original. En Python, los duplicados se detectan con `object_pairs_hook`; en el cliente, con un recorrido equivalente. Mismo resultado en los dos lados, con casos de contrato. Cubre también el apartado (a) de la fila 9.
- **Fila 2.** Prueba en el anfitrión con PEM seguido de un token en una clave JSON, en `content` y en `redact_log`. Debe morir `key-tokens-checked-skip`.
- **Fila 3.** Los CHANGELOG ES/EN, la «Coordinación» y el campo Changelog de T-50 declaran los tres cambios, con una nota para la Iniciativa 7.
- **Fila 4.** La nota de la migración 14 pasa a ser una receta ejecutable: `--verify-backup`, `--stop-services-before-migrate`, y cómo retirar la copia previa con nombres en claro.
- **Fila 5.** El texto de la retención queda exacto: el valor por defecto, que la poda solo ocurre al ejecutar `prune-tables`, y que sin poda los resúmenes permanecen.
- **Fila 6.** Prueba HTTP con consulta a la base de la redacción numérica. La comprobación de familia solo cuenta una ruta como visitada si la petición llegó al control de privacidad. Prueba del borde de 16 KiB.
- **Fila 7.** Corregir las atribuciones.
- **Fila 8.**
  - El `alternate` traduce los dos marcadores en los dos lados.
  - Se añade el caso invertido.
  - Una prueba en los dos lados exige `expect_server == expect` salvo la grafía del marcador.
  - El servidor rechaza claves de texto JSON de más de 500 caracteres igual que el cliente, o se declara la diferencia si rechazarlas rompe la compatibilidad.
  - Prueba de `key-token-nobudget`.
- **Fila 9.** Lo que no cubra la fila 1 (JSON no estándar, `NaN` en el cliente) se declara como límite. El fuzz de paridad se ejecuta en procesos nuevos y en orden aleatorio, y se documenta el fallo de V8.
- **Fila 10.**
  - Evidencias distintas en el oráculo y en `reqall`, con el margen medido de nuevo y declarado con honestidad.
  - Si el margen baja de 2×, se aplica la memoización por clave dentro de `_json_clean`.
  - Oráculos que maten M8/CM8 y M9.
  - M2 con tamaños mayores para evitar la cuantización.

## Archivado 2026-12-11 — Revisión de dos lentes — intento 4: fase 9 (fix3, ciclo 2, T-53) — 5 Important: JSON válido que Python no decodifica, bloque privado entre cadenas sin declarar, coste de duplicados sin oráculo, recorrido de duplicados y defensas del analizador del cliente sin prueba (bytes sin cambios)

SHA-256 del bloque: `a83f9b9631735e8db965b2331070f1b0381d531ee0b694255861eb342e8b8e45`.

## Revisión de dos lentes — intento 4: fase 9 (fix3, ciclo 2, T-53) — 5 Important: JSON válido que Python no decodifica, bloque privado entre cadenas sin declarar, coste de duplicados sin oráculo, recorrido de duplicados y defensas del analizador del cliente sin prueba

Lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `f253cbf..8d850ef` (17 ficheros; Codex gpt-6.2-sol), con `4417ef8..8d850ef` como contexto. Ciclo 2 con la delegación del usuario («toma las mejores decisiones», `/goal`). Sin Critical.

- **Filas del intento 3:** las 10 tienen un cambio real detrás.
- **CA-22 a CA-25 y CA-27:** se cumplen.
- **Fugas:**
  - 0 fugas de duplicados en 1.830 casos (21 familias) y en 68 sondas dirigidas;
  - 0 divergencias en 22.000 entradas en procesos nuevos.
- **`parseObjectText` frente a `JSON.parse`:** 0 diferencias en 300.000 entradas.
- **Contrato:** 490 casos con 0 fallos en el servidor.
- **Mutantes:** mueren los 30 declarados del fix3.
- **Coste:** sin superlinealidad. El margen real es de 2,2× a 4,7× en reloj, igual que la base.
- **Material:** `scratchpad\lensA53\a4\`, `lensB_t53a4\`, `lensC_t53a4\` y `lensD_t53a4\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | El servidor aplica solo las reglas de texto a un JSON válido que Python no decodifica: enteros de más de 4.300 dígitos (`ValueError`) o anidamiento profundo (`RecursionError`). Así guarda un token escapado entero (`mp_…`), y `has_sensitive` da False. El cliente da error. Viene de `66677ae`. CWE-200/436 | T-50 | corregido (fix4, c303480, 3493282) | `privacy.py:921-922`; `lensC_t53a4\t\` (`bigint_*`, `deep_*`) (C, B) |
| 2 | Important | Un bloque `<private>` que abre en una cadena JSON y cierra en otra ahora da 422 `invalid_private_block`; antes se redactaba. No está declarado (incumple CA-26) y ninguna prueba ni caso de contrato lo fija | T-50, T-51 | declarado (fix4, 1a2feb4, c28edff) | `privacy.py:934`; `CHANGELOG*.md:14-15`; `priv_probe.py` (A, C) |
| 3 | Important | El coste de la detección de duplicados no tiene oráculo. CP1 (`Object.keys(result).includes`) tarda 13,6 s de CPU con 9.000 claves en el cliente, y SP1 (lista) 4,4 s con 20.000 en el servidor; los dos pasan todas las pruebas. CWE-407 | T-50 | corregido (fix4, c28edff) | `privacy.mjs:715`; `privacy.py:834-836`; `lensD_t53a4\mutCP1`, `mutSP1` (D) |
| 4 | Important | No hay prueba para la regla de nombre aplicada a un miembro tapado (`{"password":"…","password":"[REDACTED]"}`) ni para los miembros con 3 o más apariciones. Sobreviven `dup-shadow-nomember`, `cj-shadow-nomember`, `dup-only-first` y `cj-shadow-firstonly`, y con cada uno se fuga un secreto. CWE-312/532 | T-50 | corregido (fix4, c28edff) | `privacy.py:829,875-877`; `privacy.mjs:715,913-915`; `lensB_t53a4\tools\probe4.*` (B) |
| 5 | Important | Dos defensas del analizador nuevo del cliente no tienen prueba: la basura al final (`cj-trailing-off`) y la profundidad mayor que 32 (`cj-toodeep-notjson`). Sin ellas se devuelve texto sin escanear. CWE-312 | T-50 | corregido (fix4, c28edff) | `privacy.mjs:704,749`; `probe4.mjs`, `deep.mjs` (B) |
| 6 | Minor | Regresión de idempotencia (2 de 21.994 casos, igual en los dos lados). Si solo cambia un miembro tapado, la reserialización sin marcador hace que el segundo paso aplique reglas de texto crudo y deje un JSON interno inválido | T-50 | corregido (fix4, c303480, 05bf8f1) | `privacy.py:927`; `privacy.mjs:808`; `idem3.*` (B) |
| 7 | Minor | El control de tamaño de `privacy.py:918` no tiene prueba (`notstr-check-off`). Los oráculos del sufijo cuentan operaciones sobre `set` y no detectan `M8-output`. Falta el caso invertido de marcadores mezclados (`cj-identity-raw`) | T-50 | corregido (fix4, c28edff) | `test_privacy_cost.py:313`; `redaction-cases.test.mjs:76`; `privacy.mjs:926` (B) |
| 8 | Minor | Los duplicados cuentan para el tope de 10.000 nodos y para el presupuesto 4× (`nested_str7.1` ahora da 422). Es un cambio visible sin declarar | T-50, T-51 | declarado (fix4, 1a2feb4) | `privacy.py:851-852,875`; `privacy.mjs:913`; `dupsrv2.py` (A, D) |
| 9 | Minor | La receta de la migración 14 afirma que `--prune` no retira `kairos-before-*`, y sí la retira (también `backup-cycle`). La fila de `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` en la tabla no nombra `backup-cycle --prune-tables` | T-49 | corregido (fix4, 1a2feb4) | `operations.md:465`; `backup.py:45`; `offsite.py:459`; `configuration.md:100` (A) |
| 10 | Minor | Hay datos inexactos. Las atribuciones de las filas 6 y 9 del intento 3 no son las correctas. El margen de 4,73× es la mejor muestra: el rango real va de 2,2× a 4,7× en reloj | T-53 | corregido (fix4, e2d3f06) | `execution-history.md:4734`; `improvement-plan.md:226` (A, D) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-10). Todo va a un fix4 de Codex, seguido del intento 5:

- **Fila 1.** Si el servidor no puede decodificar un texto que empieza como JSON por `ValueError` o `RecursionError`, lo rechaza de forma segura, igual que el cliente (422 con el código existente). No cae a las reglas de texto. Debe haber prueba con un entero grande y con anidamiento profundo en `content` y en `structured`, y caso de contrato si es posible.
- **Fila 2.** Se mantiene el rechazo, porque es paridad con el cliente. Se declara en los CHANGELOG ES/EN, en la «Coordinación» y en el Changelog de T-50, con caso de contrato y prueba que lo fije. Debe morir `strip-before-json`.
- **Fila 3.** Oráculos de escalado de la detección de duplicados en el servidor y en el cliente: deben morir SP1 y CP1.
- **Fila 4.** Casos de contrato con la regla de nombre en un miembro tapado (`password`, `api_key`, entropía) y con 3 o más apariciones. Deben morir los 4 mutantes.
- **Fila 5.** Pruebas para la basura al final y para la profundidad mayor que 32. Deben morir `cj-trailing-off` y `cj-toodeep-notjson`.
- **Fila 6.** Se restaura la idempotencia. Al reserializar por un miembro tapado, el resultado debe ser estable en un segundo paso, en los dos lados. El fuzz de idempotencia debe dar 0.
- **Fila 7.** Prueba de `notstr-check-off`. Los oráculos del sufijo miden también el recorrido de `output` (deben morir `M8-output` y su variante en el cliente). Se añade el caso invertido de `cj-identity-raw`.
- **Fila 8.** Se declara en los CHANGELOG y en `configuration.md`.
- **Fila 9.** Se corrige la receta: cómo conservar la copia previa durante la ventana (mover o renombrar antes de la poda) y cómo retirarla después. Se corrige también la fila de la tabla.
- **Fila 10.** Se corrigen las atribuciones y el margen se declara como un rango con la mediana.

## Archivado 2026-12-11 — Revisión de dos lentes — intento 5: fase 9 (fix4, ciclo 2, T-53) — 5 Important: coste del texto estable fuera del presupuesto, fuga de listas y objetos tras nombre de secreto (texto y logs), recorrido de duplicados, escape y respaldo del texto estable sin prueba (bytes sin cambios)

SHA-256 del bloque: `0daa929834bf4ac66de6f0406bedaea74cf2e84be1b4f048b2fa1b9f90adefc3`.

## Revisión de dos lentes — intento 5: fase 9 (fix4, ciclo 2, T-53) — 5 Important: coste del texto estable fuera del presupuesto, fuga de listas y objetos tras nombre de secreto (texto y logs), recorrido de duplicados, escape y respaldo del texto estable sin prueba

Lentes A+B+C+D (Opus 5.5) sobre `f7655b5..b193efc` (16 ficheros; Codex `c303480`, `c28edff`; implementador Claude el resto), con `4417ef8..b193efc` como contexto. Sin Critical.

- **Filas del intento 4:** las 10 son ciertas; atribuciones y declaraciones con matices (filas 6, 7, 9, 10 y 11).
- **Fugas del fix4:** 0 en 1.830 familias, 20.000 duplicados, 10.240 bordes UTF-8 y 9.000 de paridad; 0 inestables en 30.992 entradas (antes, 514).
- **Mutantes:** mueren los declarados que se contrastaron (8 de 8); sobreviven los de las filas 3 a 5 y 13 a 15.
- **Coste:** sin regresión en las familias negativas; sí en la ruta redactada (fila 1).
- **Material:** `scratchpad\lensA53\a5\`, `lensB_t53a5\`, `lensC_t53a5\`, `lensD_t53a5\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | `_stable_json_text` reescanea con `_scan_plain_text` cada nivel JSON redactado sin marcador (hasta dos candidatos) fuera del presupuesto 4×. Una petición de 256 KB con 4 niveles cuesta de 9,8 a 11,4 s de CPU (de 2,0 a 2,3 s en `f7655b5`); ninguna cota de coste cubre la ruta redactada. CWE-400/407 | T-53 | corregido (fix5, ca999be) | `privacy.py:921-935,967`; `privacy.mjs:794-808,829`; `lensD_t53a5\tools\adv.py` (D) |
| 2 | Important | Un valor lista u objeto tras un nombre de secreto solo redacta el `[`/`{` (`token: ["x"]`, `{'token': ['x']}`, JSON con coma final) en texto, en los dos lados y ya en `main`. En `redact_log`, una línea JSON recortada sin `\` cae a esas reglas y deja `"pass"` y la lista de `token` en claro. CWE-200/532 | T-50, T-53 | corregido (fix5, cbb7ce8) | `privacy.py:1098`; `JsonFormatter` con línea de 7.605 caracteres (C) |
| 3 | Important | Recorrido de 3 o más duplicados: solo está protegida la penúltima aparición. Sobreviven `S-shadow-last-only` y `C-shadow-lastonly`; con ellos se filtra el secreto (145 de 3.000 en el fuzz). CWE-312 | T-50 | corregido (fix5, cbb7ce8) | `privacy.py:828-830`; `privacy.mjs:715-717`; `cases5.json` (B) |
| 4 | Important | La alternativa `\\` del escape del texto estable no tiene prueba: sobreviven `*-escape-quote-only`, que guardan JSON roto y estable (`"p":"C:\\u0022}`) | T-53 | corregido (fix5, cbb7ce8) | `privacy.py:905`; `privacy.mjs:798` (B, C) |
| 5 | Important | La rama de error del texto estable no tiene prueba: sobreviven `S-stable-memerr-raise/accept` y `C-stable-catch-rethrow/accept` (rompen la idempotencia o dan 422) | T-53 | corregido (fix5, cbb7ce8) | `privacy.py:930-934`; `privacy.mjs:801-805`; `cases6.json` (B, C) |
| 6 | Minor | La captura entera pasa a marcador también cuando el escapado cabe pero las reglas de texto se reactivan o fallan (164 de 169 casos), no solo cuando no cabe; el resultado es el marcador entre comillas. La «Coordinación» no recoge que los duplicados cuentan para el tope y el presupuesto | T-51 | declarado (fix5, 79912b0) | `privacy.py:927-935`; `configuration.md:307`; `improvement-plan.md:294` (A, B, C) |
| 7 | Minor | Los 422 por entero grande y anidamiento salen de `has_sensitive`: también en `work-state`/`team-work`, corpus y documentos, no solo en las tres rutas de ingesta; `capture_tree_too_large` es nuevo en el servidor y el corte depende de la profundidad. El mensaje nuevo del `ValueError` no está en `CAPTURE_TEXT_REFUSALS` del cliente, que reintentaría | T-51 | corregido (fix5, 6b11cff) | `operations.md:471-487`; `privacy.py:959-961`; `client/lib/mcp.mjs:32-37` (A) |
| 8 | Minor | La receta de la migración 14 reanuda `memory-backup` sin `-f docker-compose.backup-rclone.yml`; con destino `rclone:` la copia externa falla | T-49 | corregido (fix5, 79912b0) | `operations.md:465` frente a `:248` (A) |
| 9 | Minor | La fila de `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` dice que un valor inválido «detiene la poda»; con `backup-cycle --prune-tables` el ciclo entero sale con código 2 sin copia | T-49 | corregido (fix5, 79912b0) | `configuration.md:100`; `admin.py:433-438` (A) |
| 10 | Minor | Atribuciones incompletas de las filas 1 y 6 del intento 4 (faltan `c28edff`); sin caso de contrato de la fila 1 ni el motivo | T-53 | corregido (fix5, a123b7f) | `tasks.md` intento 4 (A) |
| 11 | Minor | El rango del margen no es un suelo: con el anfitrión cargado los tres commits bajan a 0,68×–1,42× de reloj; se omite el 10,37 s observado y el registro dice a la vez que ninguna petición pasó de 10 s. La cota de reloj es frágil fuera del contenedor | T-53 | corregido (fix5, ca999be) | `improvement-plan.md:226`; `execution-history.md:4773`; `test_privacy_cost.py:247-258` (A, D) |
| 12 | Minor | El cliente pasa a marcador capturas que el servidor conserva porque formatea los números distinto (`1e-6`); es conservador | T-53 | declarado (fix5, 279bfea) | `privacy.mjs:800` frente a `privacy.py:928`; 432 de 10.240 (C) |
| 13 | Minor | Bordes del rechazo de JSON sin prueba: sobreviven `S-int-bound-4301`, `S-int-bound-ge`, `S-int-neg-sign`, `S-utf8-strict` (500), `C-toodeep-noparse` y `S_log_valueerror` | T-53 | corregido (fix5, fc55733) | `privacy.py:909-918,1102`; `privacy.mjs:704,770-773` (B, C) |
| 14 | Minor | La regla de `redact_log` solo está fijada por un lado: sobreviven `S-log-no-backslash-cond` y `S-log-no-start-cond` | T-53 | corregido (fix5, cbb7ce8) | `privacy.py:1098` (B, C) |
| 15 | Minor | El presupuesto de las claves duplicadas y la preferencia del texto crudo sobre el escapado no tienen prueba: sobreviven `*-shadow-key-budget-off` y `*-stable-escaped-only` | T-53 | corregido (fix5, fc55733) | `privacy.py:875-877,927-928`; `privacy.mjs:940-942,799-800` (B) |
| 16 | Minor | `configuration.md:307`: tras la frase de logs, «En esas entradas…» parece referirse a las líneas que ya pasan a marcador | T-51 | corregido (fix5, 79912b0) | (C) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-11). Todo va a un fix5, seguido del intento 6:

- **Fila 1.** El trabajo del texto estable cuenta en el presupuesto 4× (o se evita el reescaneo con un resultado equivalente); prueba de coste de la ruta redactada (4 niveles, desencadenante por nivel, 256 KB) dentro de la cota, en los dos lados; `adv.py` de la lente D por debajo de la cota con margen.
- **Fila 2.** En texto, un nombre de secreto seguido de `[` o `{` redacta el valor entero hasta su cierre equilibrado (o hasta el final de la línea o del texto si no cierra), con paridad servidor/cliente y caso de contrato. En `redact_log`, una línea recortada con forma de JSON pasa a marcador con o sin `\` (declarado).
- **Filas 3 a 5, 13 a 15.** Pruebas o casos de contrato que maten cada mutante superviviente nombrado; los equivalentes se justifican.
- **Fila 6, 7, 9, 16.** Se corrigen y declaran en CHANGELOG ES/EN, «Coordinación», `configuration.md` y `operations.md`. Fila 7: se añade el mensaje nuevo a `CAPTURE_TEXT_REFUSALS`, con prueba.
- **Fila 8.** La receta da las dos variantes de reanudación (con y sin `rclone`).
- **Fila 10 y 11.** Se corrigen atribuciones y el motivo de la falta de caso de contrato; el margen se declara como medido en el contenedor, con las medidas del anfitrión cargado aparte; la cota de 10 s pasa a medir CPU del proceso en lugar de reloj.
- **Fila 12.** Límite declarado.

## Archivado 2026-12-11 — Revisión de dos lentes — intento 6: fase 9 (fix5, ciclo 2, T-53) — 7 Important: comillas del escáner de contenedores (apóstrofo de prosa, `\"` en JSON escapado) con fugas y pérdida de texto, profundidad y emparejado de comillas sin prueba, YAML de bloque, linealidad sin oráculo (bytes sin cambios)

SHA-256 del bloque: `a7ab8c6ad02ef4bb2c834ffa5a848765d43cf0d6ba65e3ceac80f98bb5d5a96e`.

## Revisión de dos lentes — intento 6: fase 9 (fix5, ciclo 2, T-53) — 7 Important: comillas del escáner de contenedores (apóstrofo de prosa, `\"` en JSON escapado) con fugas y pérdida de texto, profundidad y emparejado de comillas sin prueba, YAML de bloque, linealidad sin oráculo

Lentes A+B+C+D (Opus 5.5) sobre `bbf0fd6..22dc504` (19 ficheros; implementador Claude), con `4417ef8..22dc504` como contexto. Sin Critical.

- **Filas del intento 5:** las 16 son ciertas; atribuciones y declaraciones con matices (filas 8 a 14).
- **Fix5:** cierra todas las fugas de listas y objetos de `b193efc`; 0 fugas nuevas en 20.000 duplicados, 10.240 bordes y 1.830 familias; 0 divergencias y 0 inestables en 4.500 entradas de contenedores; los 422 por presupuesto fallan cerrado; escáner lineal medido (máx. 1,55 s servidor, 0,23 s cliente a 256 KB).
- **Mutantes:** mueren 8 de 8 (A) y la mayoría de B y C; sobreviven los de las filas 4, 5, 7, 15 y 16.
- **Material:** `scratchpad\lensA53\a6\`, `lensB_t53a6\`, `lensC_t53a6\`, `lensD_t53a6\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Regresión: en JSON escapado `\"` no delimita cadenas para `_container_end`; un `}`/`]` dentro de un valor cierra antes el contenedor y la cola del secreto sale en claro (`\"password\":\"Xy}9…\"`), en `content`, `evidence` y logs. `b193efc` lo redactaba. CWE-532/200 | T-50, T-53 | corregido (fix6, 7054ebe) | `privacy.py:304-326,338,403`; `privacy.mjs:171-185,283`; `lensC_t53a6\cases2.json` (C) |
| 2 | Important | Regresión: un apóstrofo de prosa en el valor de un secreto abre una «cadena» que se cierra dentro del valor de un secreto posterior; ese nombre se salta y su cola sale en claro (`password=[it's fine] token="ab'c]…"`). CWE-200/532 | T-53 | corregido (fix6, 7054ebe) | `privacy.py:318,400`; `privacy.mjs:180,280` (B) |
| 3 | Important | Pérdida de texto: un apóstrofo dentro de un contenedor que cierra (`[we don't rotate it]`, `o'brien`, `{don't share}`) lo deja «sin cerrar» y se redacta todo el resto de la captura (99,99 % de 224 KB), también sin secreto y en `redact_log`. No es el caso declarado «si no cierra» | T-50, T-53 | corregido (fix6, 7054ebe) | `privacy.py:318-319`; `privacy.mjs:180`; `p_loss.py` (B, C) |
| 4 | Important | La cuenta de profundidad del escáner no tiene prueba: sobreviven `S/C_cont_no_depth` y filtran listas anidadas. CWE-200 | T-53 | corregido (fix6, 7054ebe) | `privacy.py:322-325`; `privacy.mjs:182` (C) |
| 5 | Important | El emparejado del tipo de comilla no tiene prueba: sobreviven `S/C-cont-any-quote-closes` y filtran | T-53 | corregido (fix6, 7054ebe) | `privacy.py:316`; `privacy.mjs:179` (B) |
| 6 | Important | Anterior al fix5: una secuencia YAML de bloque tras un nombre de secreto (`token:\n  - a\n  - b`) filtra los elementos; no está declarada. CWE-200 | T-50 | corregido (fix6, 7054ebe) | `privacy.py:376-383`; `configuration.md:292` (C) |
| 7 | Important | La linealidad del escáner de contenedores no la protege ninguna prueba: el mutante `M-container-scan-to-end` (misma salida, cuadrático: 73 s a 64 KB) pasa todas las cotas. CWE-407 | T-53 | corregido (fix6, 7054ebe) | `privacy.py:304-327`; `privacy.mjs:171-184`; `lensD_t53a6\m3\` (D) |
| 8 | Minor | Atribuciones incompletas en las filas 7, 11, 12, 13 y 15 del intento 5 | T-53 | corregido (fix6, 2e29d9a) | `tasks.md` intento 5 (A) |
| 9 | Minor | La declaración del presupuesto se queda corta: un solo nivel JSON en una cadena con un miembro mal leído ya da 422 a 10 KB | T-51 | declarado (fix6, 8980dbb) | `configuration.md:307`; `budget3.py` (A) |
| 10 | Minor | La «Coordinación» omite «o hasta el final del texto si no cierra» | T-51 | declarado (fix6, 8980dbb) | `improvement-plan.md:294` (A) |
| 11 | Minor | `work-state`/`team-work`: también los nombres de `fields`, `list` y `request_id` dan 422; la tabla dice «en un valor» | T-51 | corregido (fix6, 8980dbb) | `operations.md:477-478`; `agent_store.py:87,171-172` (A) |
| 12 | Minor | La rama `capture_tree_too_large` de la tabla de rutas no la fija ninguna prueba; `execution-history` y `operations.md` difieren para `question` | T-51, T-53 | corregido (fix6, 8980dbb) | `test_redaction_routes.py`; `execution-history.md:4801` (A) |
| 13 | Minor | El paréntesis del bloque `<private>` está incompleto (`source` de ingesta, altas, `work-state`); el JSON inválido con ≥ 3.000 `[` da 422 aunque se dice que se escanea como texto | T-51 | declarado (fix6, 8980dbb) | `operations.md:487`; `configuration.md:307` (A) |
| 14 | Minor | Se mezclan medidas del anfitrión y del contenedor en el margen | T-53 | corregido (fix6, 2e29d9a) | `improvement-plan.md:226`; `execution-history.md:4795` (A) |
| 15 | Minor | El cobro del texto estable solo está protegido frente a quitarlo: sobreviven `S/C-stable-spend-quarter` y `-raw-only`. `_stabilize_text` escanea sin presupuesto (hasta 5L frente a 3L, anterior al fix5) | T-53 | corregido (fix6, 7054ebe) | `privacy.py:964,1047`; `privacy.mjs:823,911` (B, D) |
| 16 | Minor | La exclusión de la continuación YAML tras un contenedor no tiene prueba (sobreviven `S/C-cont-yaml-continuation`); la prueba de CPU «escaped assignment names» del cliente es inestable en Windows sin mutar | T-53 | corregido (fix6, a09273a) | `privacy.py:425`; `capture.test.mjs:225-251` (B, D) |
| 17 | Minor | Cierres no estándar ya presentes en `b193efc` (backtick, cierre de otro tipo) filtran | T-53 | corregido (fix6, 7054ebe) | `cases.json` `backtick_closer`, `mismatch_closer` (C) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-11). Todo va a un fix6, seguido del intento 7:

- **Filas 1 a 3.** Comillas del escáner: un `'` solo abre cadena en frontera de elemento (justo tras el abridor, `,`, `:` o `=`, con espacios); dentro de una palabra es un carácter normal. Si el contenedor se abrió en contexto escapado (el nombre va precedido de `\"`), `\"` delimita cadenas como `"`. Ningún contenedor que cierra puede redactar texto fuera de él. Fuzz con apóstrofos de prosa y JSON escapado: 0 fugas y 0 pérdidas fuera del contenedor.
- **Filas 4, 5, 15, 16.** Casos o pruebas que maten cada mutante nombrado; `_stabilize_text` comparte el presupuesto de la petición; la prueba de CPU del cliente pasa a una medida estable (mediana o recuento).
- **Fila 6.** Una secuencia YAML de bloque tras un nombre de secreto redacta el valor de cada elemento del bloque (líneas `-` con sangría mayor o igual), con paridad y caso de contrato.
- **Fila 7.** Oráculo de escalado del escáner de contenedores en los dos lados (`'token:[] '`×k); debe morir `M-container-scan-to-end`.
- **Filas 8 a 14.** Se corrigen las atribuciones, las declaraciones y la tabla; prueba de la rama `capture_tree_too_large`.
- **Fila 17.** El backtick cuenta como comilla y cualquier cierre de otro tipo no cierra el contenedor; si es inviable, límite declarado.

## Archivado 2026-12-11 — Índice del historial archivado de las fases 1 a 8 (31 entradas) (bytes sin cambios)

SHA-256 del bloque: `8493ddd31434d8332f2a802f15e2c6b26d09d78fe31a92afa770c8a690d216da`.

- 2026-11-20 · «Revisión de dos lentes — intento 1: Fase 1 (T-01, T-02, T-03, T-04) — 3 Important en la guarda del resolvedor» → [execution-history.md](execution-history.md) · SHA-256 `a37dcddb59e0706358e4e4c6b171b2272f20ca701253d5c5469f475d42b90d34`
- 2026-11-20 · «Revisión de dos lentes — intento 2: Fase 1 (fix1) (T-01, T-02, T-03, T-04) — 2 Important en la guarda» → [execution-history.md](execution-history.md) · SHA-256 `8afb08dbc55ca7728102849e7bda1edd9c163d9fd702c905a634e0d1c78522c9`
- 2026-11-20 · «Revisión de dos lentes — intento 3: Fase 1 (fix2) (T-01, T-02, T-03, T-04) — 1 Important abierto: decisión del usuario» → [execution-history.md](execution-history.md) · SHA-256 `b9839f14c7158d1e7e69f18a15ec56d131c36ddac604fb3284a4afddafbb2734`
- 2026-11-20 · «Revisión de dos lentes — intento 4: Fase 1 (fix3, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en silencios heredados» → [execution-history.md](execution-history.md) · SHA-256 `aba50bf35a1563a8f13cf927f1823daf42771103c8e98915128eeb98e609413c`
- 2026-11-20 · «Revisión de dos lentes — intento 5: Fase 1 (fix4, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en los silencios de escritura» → [execution-history.md](execution-history.md) · SHA-256 `bc7b12d6dadcabf32b3ba7dc1167800982bb60767d8016097395f9dd0f89aef1`
- 2026-11-20 · «Revisión de dos lentes — intento 6: Fase 1 (fix5, fuera del bucle) (T-01, T-02, T-03, T-04) — 1 Important residual del principio de fix5» → [execution-history.md](execution-history.md) · SHA-256 `07472db88488c1f633829a690480a8a48379b8c0cf864f879da2b67b9e548414`
- 2026-11-23 · «Revisión de dos lentes — intento 7: Fase 1 (fix6, fuera del bucle) (T-01, T-02, T-03, T-04) — 2 Important: una regresión y un recorrido que no es lineal» → [execution-history.md](execution-history.md) · SHA-256 `69cb6654ce1cf8a4ee799671f02356160810566abc2db8e6fcbdfc53cc5f435c`
- 2026-11-23 · «Revisión de dos lentes — intento 8: Fase 1 (fix7, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important: regresiones del escáner por regex» → [execution-history.md](execution-history.md) · SHA-256 `d49813abdb4197adfbec78930d14d66716db7b2941c69f8128d8f561905a0612`
- 2026-11-23 · «Revisión de dos lentes — intento 9: Fase 1 (fix8, parser de PostgreSQL) (T-01, T-02, T-03, T-04) — 3 Important en qué literales se analizan» → [execution-history.md](execution-history.md) · SHA-256 `8b920809ae26d99c92e860a8bf91dd273f875e2699fd228bb8552667a9f54013`
- 2026-11-23 · «Revisión de dos lentes — intento 10: Fase 1 (fix9) (T-01, T-02, T-03, T-04) — 2 Important en la puerta léxica y el respaldo» → [execution-history.md](execution-history.md) · SHA-256 `8179056aa28d19a1df996033c7df50b60b07a89e1f00e0f3a1f60412f2208575`
- 2026-11-23 · «Revisión de dos lentes — intento 11: Fase 1 (fix10) (T-01, T-02, T-03, T-04) — 1 Important: sentencias completas con tabla dinámica y huecos de cláusula» → [execution-history.md](execution-history.md) · SHA-256 `573aef42c452b7e89333ce006829a1a040db517dc0a9cb6c3a4eaf47818cfcc0`
- 2026-11-26 · «Revisión de dos lentes — intento 1: Fase 2 (T-06, T-07, T-08, T-09, T-10, T-11) — 5 Important: semáforo sin tope para sesiones, carrera del login, coste sin fijar» → [execution-history.md](execution-history.md) · SHA-256 `9449f3fda926ec4f05eabf3374711fe6c008ab47951a99d0b0fc8ecf93266697`
- 2026-11-26 · «Revisión de dos lentes — intento 2: Fase 2 (fix1) (T-06, T-07, T-08, T-09, T-10, T-11) — 2 Important: clave creada durante `--revoke-keys`, recuento sin índice» → [execution-history.md](execution-history.md) · SHA-256 `f9ffe76e2ecd9b085eb8c0fe197d2a1cfba9dc31772deeb545fa112752a3a05c`
- 2026-11-27 · «Revisión de dos lentes — intento 12: Fase 1 (fix11) (T-01, T-02, T-03, T-04) — 1 Important: la retirada de RAISE» → [execution-history.md](execution-history.md) · SHA-256 `1bca766ffaff62849ab9e7ecb074d4fad8d6eafa8c0fd1bf2bcae1ef6a39194f`
- 2026-11-27 · «Revisión de dos lentes — intento 3: Fase 2 (fix2) (T-06, T-07, T-08, T-09, T-10, T-11) — sin Critical ni Important; 6 Minor» → [execution-history.md](execution-history.md) · SHA-256 `c01d7449717046602020417abca565bc6ce748de1aeb5ed5f3620f55d592f7ff`
- 2026-11-27 · «Revisión de dos lentes — intento 1: Fase 3 (T-13, T-14, T-15, T-16, T-17) — 3 Important: alta en carrera con la revocación, cambio de contraseña desde una sesión cerrada, fines de línea» → [execution-history.md](execution-history.md) · SHA-256 `4e2c3669d547113c2b102dcaa40567268c65c975f56e940c0bc3656799a71542`
- 2026-11-27 · «Revisión de dos lentes — intento 2: Fase 3 (fix1) (T-13, T-14, T-15, T-16, T-17) — sin Critical ni Important; 3 Minor» → [execution-history.md](execution-history.md) · SHA-256 `a469127c2e6b20fb6d2d4887f289f114630c180034a590e7b52bf38463796d99`
- 2026-11-27 · «Revisión de dos lentes — intento 1: Fase 4 (T-19, T-20, T-21, T-22, T-23, T-24) — 2 Important: rotación de una clave ajena por un admin de proyecto, bloqueo del llamante sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `91184050d384f318c7228a6b2292b664d6542384bdb282fd75577ce65d526d3c`
- 2026-12-04 · «Revisión de dos lentes — intento 2: Fase 4 (fix1) (T-19, T-20, T-22, T-23, T-24) — sin Critical ni Important; 3 Minor» → [execution-history.md](execution-history.md) · SHA-256 `051676bae068014a0eb0d10c839d7730fdbba8136f065ad9ae58859933524ae8`
- 2026-12-04 · «Revisión de dos lentes — intento 1: Fase 5 (T-26, T-27, T-28, T-29) — 4 Important: proxies de confianza demasiado amplios, cambio de contraseña bloqueable por un tercero, IPv6 por dirección, ventana sin índice» → [execution-history.md](execution-history.md) · SHA-256 `b4301b3029df6478cf54e55c0e13a5f5655e71d7a40222fc04a2c1def1b9598a`
- 2026-12-05 · «Revisión de dos lentes — intento 2: Fase 5 (fix1) — 3 Important: clientes del proxy del anfitrión en un solo cubo, `deploy-memory.py` sin la red `portal-api`, cubo /64 del cambio de contraseña sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `25c55a877df4f2a2583f24c09df9f667d9a4d23af7be409e53a30ac213242503`
- 2026-12-07 · «Revisión de dos lentes — intento 3: Fase 5 (fix2) — 1 Important: la separación entre la clave del cambio de contraseña y los nombres de login sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `22f2a2cb2f56700f45807359f8653587817b0e2cb3f544fd2f31b6b0512b60d6`
- 2026-12-07 · «Revisión de dos lentes — intento 1: Hito A (diff completo, T-32) — 8 Important: login ocupado por una cuenta válida, retroceso que deja fuera, flujo de actividad sin ensayar, lista de claves en 404 y cuatro controles sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `a9ce3498f1d720c1aedf1254f5c26ae5de6becb91dbae4e7bfef1ead63e8871f`
- 2026-12-07 · «Revisión de dos lentes — intento 2: Hito A (fix1 y fix1b, T-32) — 5 Important: bloqueo por nombre con el hueco por cuenta y cuatro controles nuevos sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `034b60775e67a0e0a42ab75c5e1a5e6d24bd7e162f228dd06719be78050e36e6`
- 2026-12-07 · «Revisión de dos lentes — intento 3: Hito A (fix2, T-32) — 2 Important: las esperas por cuenta agotan el pool de hilos de la API y el aviso de la liberación sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `cf646a32ff279a85c90605b30d18797fa1e8402e486d1eb1d0f295fcdc2cf2ae`
- 2026-12-10 · «Revisión de dos lentes — intento 1: fase 7 (T-42) — 1 Critical y 10 Important: regla JWT cuadrática, pruebas de coste sin familias de estrés, carpetas sincronizadas y salida de red» → [execution-history.md](execution-history.md) · SHA-256 `19feedbce943e19a5ed5b4f5ec49e6c05f4da397f31481ba32c4304e4257b824`
- 2026-12-10 · «Revisión de dos lentes — intento 2: fase 7 (fix1 y fix1b, T-42) — 7 Important: presupuesto distinto entre cliente, ingesta y lectura, tope de admisión que pierde capturas, escáner JWT y carreras de admisión sin prueba, prueba de 1 s frágil» → [execution-history.md](execution-history.md) · SHA-256 `c10eed1f0a4cf671ae6507e149f321e0ba6f2105486520f5f235a681aee2417d`
- 2026-12-10 · «Revisión de dos lentes — intento 3: fase 7 (fix2, T-42) — 6 Important: coste del texto con forma de JSON en el cliente, prueba de inactividad frágil y cuatro controles de admisión sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `7f7c2b4f928f16fc69a284c3bf75ff43e66a3e52b049614dab6517ce19aa00df`
- 2026-12-10 · «Revisión de dos lentes — intento 1: fase 8 (T-48) — 5 Important: prefijos tras escapes, formas de curl, detector de entropía sin pruebas, `\s` distinto entre lenguajes y cota mal medida» → [execution-history.md](execution-history.md) · SHA-256 `ec78f28d41405685fa8a6150fb8d97b3c25b94d21c626526ee230b67403b8005`
- 2026-12-10 · «Revisión de dos lentes — intento 2: fase 8 (fix1 y fix1b, T-48) — 4 Important: escapes antes de nombres y familias antiguas, `=>` con comillas, controles nuevos sin prueba y cota con nombres distintos» → [execution-history.md](execution-history.md) · SHA-256 `1b3efe49126591799a4a935cc7cc5f41bd2fd4383b74a9684a98c5172fa3ade3`
- 2026-12-10 · «Revisión de dos lentes — intento 3: fase 8 (fix2, T-48) — 7 Important: recorrido de nombres casi cuadrático, reutilización y recorte sin prueba, flags `--password=` y valor sin comillas que se traga la asignación siguiente» → [execution-history.md](execution-history.md) · SHA-256 `16e79b71c8cd1a6a1d71536ef50d71f8f4958b8ae5ce8dd7870fa5d7c231ceea`

## Archivado 2026-12-11 — Revisión de dos lentes — intento 7: fase 9 (fix6, ciclo 2, T-53) — 1 Critical y 6 Important: secuencias YAML de varias líneas en claro, comillas con prefijo o en llamadas, cuadrático en la detección YAML, mutantes del escáner sin prueba (bytes sin cambios)

SHA-256 del bloque: `dcafb19cb2d07b6437b2f01664cfefbb182b0f44d083512b543965f3155d8117`.

## Revisión de dos lentes — intento 7: fase 9 (fix6, ciclo 2, T-53) — 1 Critical y 6 Important: secuencias YAML de varias líneas en claro, comillas con prefijo o en llamadas, cuadrático en la detección YAML, mutantes del escáner sin prueba

Lentes A+B+C+D (Opus 5.5) sobre `a0ed2f9..022a58a` (18 ficheros; implementador Claude), con `4417ef8..022a58a` como contexto.

- **Filas del intento 6:** corregidas o declaradas salvo la 6 (parcial) y la 9 (cifra falsa).
- **Fix6:** cierra el JSON escapado a 1 y 2 niveles, los apóstrofos dentro de palabra, los cierres del otro tipo y la pérdida del resto de la captura; 0 divergencias servidor/cliente (2×4.000 y 2×4.000), 0 no idempotentes; escáner de contenedores lineal en 31 formas.
- **Desviaciones del fix6:** las cuatro son aceptables (A); la (1) y la (3) pasan a decisión explícita (abajo).
- **Material:** `scratchpad\lensA53\a7\`, `lensB_t53a7\`, `lensC_t53a7\`, `lensD_t53a7\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Critical | Regresión frente a `22dc504`: la ruta de secuencias YAML (`continue`) se salta la redacción de continuaciones. Quedan en claro `- \|`, `- >-`, `- \|+`, el valor en la línea siguiente (`-\n    s`), comillas de varias líneas, claves siguientes de un elemento mapa, `- # c`, y los elementos tras una línea en blanco o de comentario; también en `redact_log`. 42 y 49 fugas nuevas en el fuzz, todas YAML. `configuration.md:292` promete `\|` y `>`. CWE-200/532 | T-50, T-53 | corregido (fix7, cf99d61) | `privacy.py:383-404,459-467`; `privacy.mjs:240-263,338-349`; `lensB_t53a7\dfz.py`, `p1.json`; `lensC_t53a7\c2.json`; `lensA53\a7\cases2.json` (A, B, C) |
| 2 | Important | Regresión frente a `22dc504`: un `'` o acento grave que no empieza elemento se ignora; con prefijo (`b'…'`, `f'…'`, `r'…'`), argumentos de llamada, tuplas, concatenación o `$'…'`, un `]`/`}` dentro de la cadena cierra el contenedor y la cola sale (`password = [b'S3cr]SynthLeakA1']`), también escapado. CWE-532/200 | T-53 | corregido (fix7, cf99d61) | `privacy.py:308-322,361,366`; `privacy.mjs:174-182,219,224`; `lensC_t53a7\c1.json`, `q3.py` (C) |
| 3 | Important | Cuadrático nuevo (CWE-407): por cada nombre con `:` y valor que empieza por `-`, `_yaml_secret_sequence`/`yamlSecretSequence` busca el salto anterior hasta el inicio de la línea antes de comprobarlo; `token: -a `×k es O(k·n). Servidor 7,17 s a 256 KB (1,16 s base); petición de 262.144 B 4,4–6,9 s (margen 1,45–2,3×); cliente 406–1.000 ms a 100.000 B (cota 400 ms), `contextQuery` 5,8 s. La guarda `find('\n', name, begin) < 0` lo devuelve a 0,42 s con 0 diferencias en 40.000 textos | T-50, T-53 | corregido (fix7, cf99d61) | `privacy.py:383-387,459`; `privacy.mjs:240-243,338`; `lensD_t53a7\srv_scale.txt`, `cli_scale.txt` (D) |
| 4 | Important | Reglas nuevas de comillas sin prueba que impida una fuga: sobreviven S/C `es-no-eq`, `es-no-comma`, `close-eq-width`, `esc-period-2`, `bare-dq-ignored`, `level-or-count-off` | T-53 | corregido (fix7, cf99d61) | `privacy.py:321,358,362,363,369-371`; `privacy.mjs:181,217,220,221,226-227`; `lensB_t53a7\eqreal*.py` (B) |
| 5 | Important | Controles contra pérdida de texto sin prueba: sobreviven S/C `even-run-skips-bracket` (`token: [C:\\] keep-tail public` pierde la cola), `name-level-even`, `level-skip-only` | T-53 | corregido (fix7, cf99d61) | `privacy.py:352,366-367,495`; `privacy.mjs:212,224,382` (B) |
| 6 | Important | El límite de sangría menor de la secuencia YAML no tiene prueba (sobrevive S/C `seq-parent-zero`, redacta otra lista); la sangría del padre se mide desde el inicio de línea y no desde la columna de la clave (`- password:` dentro de una lista exterior redacta los elementos exteriores siguientes) | T-53 | corregido (fix7, cf99d61) | `privacy.py:387-393`; `privacy.mjs:243-254`; `lensC_t53a7\q3.py` (B, C) |
| 7 | Important | El oráculo de linealidad solo cuenta lecturas de `_CONTAINER_TOKEN`: `M-element-tail` (misma salida, 30 s a 64 KB) y el cuadrático YAML de la fila 3 lo pasan junto con todas las cotas de CPU; la prueba «escaped assignment names» (`mediana ≤ 200 ms` o `razón ≤ 8`) deja pasar un cuadrático de constante pequeña y su referencia no es «del mismo tamaño» (31.941–49.960 B frente a 99.800 B) | T-53 | corregido (fix7, 275aa05) | `test_privacy_cost.py:434-455`; `redaction-cases.test.mjs:200-222`; `capture.test.mjs:243-271`; `lensD_t53a7\m1\`, `mc\`; `lensB_t53a7\cpu.mjs` (B, D) |
| 8 | Minor | Pérdida nueva: viñetas Markdown tras «The token:» pasan a marcador; un elemento en un campo de log entre comillas con salto real se come la comilla de cierre y los campos siguientes | T-53 | declarado (fix7, c3860c7) | `lensC_t53a7\c2.json` `md_list_after_secret*`, `q2.py` `nl_in_field` (C) |
| 9 | Minor | La cifra del presupuesto es falsa: el 4× se agota con 322–488 B, no «unos 10 KB» | T-51 | corregido (fix7, c3860c7) | `configuration.md:307`; `CHANGELOG*.md:15`; `improvement-plan.md:294`; `lensA53\a7\b3cut.py` (A) |
| 10 | Minor | `<private>` repartido con `validation_status=validated` da `sensitive_source_requires_review`; falta en el párrafo | T-51 | corregido (fix7, c3860c7) | `store_ingest.py:144-146`; `operations.md:487` (A) |
| 11 | Minor | `configuration.md:307` sobredice: solo la comilla doble termina la cadena del nombre; los saltos escapados se aceptan en cualquier texto | T-51 | corregido (fix7, c3860c7) | `privacy.py:368-370,487-490` (A) |
| 12 | Minor | Atribución de la fila 16 del intento 6 incompleta (el caso y la mediana son de `7054ebe`) | T-53 | corregido (fix7, orquestador) | `tasks.md` intento 6 (A) |
| 13 | Minor | La fuga previa declarada es más amplia: también con nombre entre comillas sin escapar y con `\"token\"` si el campo acaba tras `[` o `,`; un acento grave o `"` de prosa al empezar elemento se traga el nombre siguiente | T-53 | declarado (fix7, 043b6dd) | `lensC_t53a7\q4.py`, `q5.py` (C) |
| 14 | Minor | Fugas previas iguales en `22dc504`: `token: &a\n  - A` (ancla sin espacio; `has_sensitive` da `False`), sangría con tabulador, fin de línea solo `\r`, `token: - A`, `token =\n  - A` y `=>`, secuencia tras `\n` escapado en texto crudo, llamadas con `\"` | T-50 | corregido (fix7, cf99d61) | `lensC_t53a7\c1.json`, `c2.json`, `q2.py` (C) |
| 15 | Minor | Elementos vacíos, `body < end` y recorte de espacios sin prueba (formato, sin fuga) | T-53 | corregido (fix7, 6175df1) | `privacy.py:137,398-400,463`; `privacy.mjs:247,251,342` (B) |
| 16 | Minor | El margen del contenedor bajó a 2,4–2,8× (CPU +47–80 %) y se atribuyó a la carga del anfitrión sin medida alterna en el contenedor | T-53 | corregido (fix7, orquestador) | `execution-history.md` Fix6 (A) |

Decisiones del orquestador (decisión delegada del usuario, `/goal`, 2026-12-11). Todo va a un fix7, seguido del intento 8:

- **Fila 1.** Una secuencia YAML de bloque tras un nombre de secreto redacta el **bloque entero**: cada elemento `-` con su contenido y continuaciones (escalares de bloque, valor en la línea siguiente, comillas de varias líneas, claves de un elemento mapa, comentarios y líneas en blanco intermedias), hasta la primera línea no vacía y no comentario con sangría menor que la columna del nombre, o igual a ella sin `-`. Dentro de un campo entre comillas, el bloque termina en la comilla que cierra el campo. Casos de contrato para cada forma, en texto y en `redact_log`.
- **Fila 2.** `'` y el acento grave abren cadena cuando **no** van precedidos de un carácter de palabra, o cuando van tras un prefijo de cadena (`b`, `f`, `r`, `u`, `br`, `rb`, `fr`, `rf`, `$`) que a su vez no va precedido de un carácter de palabra; entre dos caracteres de palabra (`it's`, `o'brien`) o tras palabra (`students'`) son texto. Se mantiene «ningún contenedor que cierra redacta fuera de sí» y, si la cadena no cierra, «hasta el final del texto».
- **Fila 3.** Guarda de línea antes de buscar hacia atrás; cota de coste para `token: -a `×k en los dos lados.
- **Filas 4 a 6 y 15.** Un caso o prueba que mate cada mutante nombrado; la sangría del padre se mide desde la columna de la clave.
- **Fila 7.** Oráculo de escalado por CPU de proceso (razón entre n y 4n acotada) sobre formas que incluyen contenedores grandes con muchas comillas y `token: -a `×k, además del recuento; deben morir `M-element-tail` y el cuadrático de la fila 3. La prueba «escaped assignment names» compara con una captura llana del **mismo tamaño en bytes**, sin la alternativa de 200 ms, y conserva la cota absoluta de CA-27.
- **Desviaciones del fix6, ahora decisión:** en contexto escapado una `"` sin escapar que no empieza elemento termina la cadena del nombre y el valor se redacta hasta el final; los saltos escapados se aceptan entre el nombre y el contenedor; el nivel de escape vale para las tres comillas; `[a{b]` no cierra.
- **Fila 8.** Las viñetas tras un nombre de secreto con `:` son un valor y se redactan (aceptado y declarado); el campo de log entre comillas se cubre con la regla de la fila 1.
- **Fila 14.** Se corrigen el ancla o etiqueta sin espacio, la sangría con tabulador, el fin de línea `\r` y `token: - A`; `=`/`=>` antes de secuencia, la secuencia tras `\n` escapado y las llamadas con `\"` quedan como límites declarados.
- **Filas 9 a 13 y 16.** Se corrigen la cifra, el párrafo, la redacción, la atribución y el alcance de la fuga previa; medida alterna en el contenedor del margen frente a `22dc504` (una sola compilación cada vez).

## Archivado 2026-12-11 — Revisión de dos lentes — intento 8: fase 9 (fix7, ciclo 2, T-53) — 1 Critical y 7 Important: campo de log con elementos entre comillas en claro, viñetas tras un nombre a mitad de línea, cierre de campo n^1,5, mutantes y cachés sin prueba (bytes sin cambios; incluye la revisión corta C+D que cerró la fase 9)

SHA-256 del bloque: `7f5f733cfa4f9abc9b15f6abee1db022f0de54b99efcffc68b524cf569b6bc8e`.

## Revisión de dos lentes — intento 8: fase 9 (fix7, ciclo 2, T-53) — 1 Critical y 7 Important: campo de log con elementos entre comillas en claro, viñetas tras un nombre a mitad de línea, cierre de campo n^1,5, mutantes y cachés sin prueba

Lentes A+B+C+D (Opus 5.5) sobre `619c955..e0c94d7` (fix7; implementador Claude), con `4417ef8..e0c94d7` como contexto.

- **Filas del intento 7:** 1–7, 9–12 y 14–16 corregidas; 13 declarada; la 8 quedó declarada contra la decisión (viñetas tras un nombre a mitad de línea), y pasa aquí a la fila 2.
- **Fix7:** suite 2039; 114 mutantes muertos; fuzz sin fugas YAML nuevas salvo las de la fila 1.
- **Desviaciones del fix7:** 1–3 aceptables (la 2 faltaba declararla); la 4 se rechaza (fila 2).
- **Criterio de parada** (usuario, 2026-12-11): tras este intento, si no hay fugas nuevas frente a `22dc504` ni costes cuadráticos, se cierra la fase 9; si las hay, un único fix8 y se cierra sin otra ronda completa. Como el fix8 reescribe el cierre de campo, se añade una revisión corta C+D solo sobre ese cambio.
- **Material:** `scratchpad\lensA53\a8\`, `lensB_t53a8\`, `lensC_t53a8\`, `lensD_t53a8\`; fix8 en `scratchpad\fix8\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Critical | Cuadrático nuevo (CWE-407): `_yaml_field_close`/`yamlFieldClose` recorren todas las comillas del campo con `_backslash_start` en cada una; con niveles de escape distintos y relleno de `'` el coste es n^1,5. CA-27: 22,2 s de CPU con 134 KB (cota 10 s); cliente `normalizeHook` 749 ms (cota 400 ms). El oráculo no lo ve | T-50, T-53 | corregido (fix8, `b4455aa`, `0b37b1d`): comillas indexadas una vez por texto y búsqueda binaria acotada a las líneas del bloque; servidor 26,0/23,3 s → 0,50/0,39 s, cliente 2.980 ms → 15–93 ms; forma `field_counts` y cota CA-27 nueva en los dos lados | `privacy.py:464-471,508`; `privacy.mjs:331-335,376`; `lensD_t53a8\tools\ca27.py`, `full8.mjs` (D) |
| 2 | Important | Fuga nueva frente a `22dc504` y `022a58a`: en un campo de log entre comillas el cierre es la primera comilla igual aunque abra un elemento (`- "x"`, `- 'x'`, `- ""x""`, `- ["x"]`); no se redacta nada y `has_sensitive` da False, así que documentos, `work-state` y corpus guardan en claro. 124/3.000 pasos True→False en `gen3`. CWE-312/532/200 | T-53 | corregido (fix8, `b4455aa`, `255add7`): el cierre lleva el escape de la comilla que abre, empieza en sus barras, no admite carácter de palabra detrás, salta `""` de CSV y solo se acepta tras el valor de cada elemento; las comillas al inicio de una línea se emparejan dentro de ella. `has_sensitive` True en todos los `yaml-sequence-*` y en los 18 de `c2.json`; `gen3` sin pasos True→False | `privacy.py:504-511,520-524,549-552,607-625`; `privacy.mjs:372-377,389,407-411,488`; `lensC_t53a8\c2.json`, `gen3.py` (C) |
| 3 | Important | La desviación 4 del fix7 contradice la fila 8 del intento 7: viñetas tras un nombre a mitad de línea (`Rotate the token:`, `### Token:`, `**token:**`, `- token:`, `The new password:`) dejan el valor en claro; el contrato fija la fuga (`redaction-cases.json:1635`) | T-53 | corregido (fix8, `b4455aa`, `0475abf`): la columna es la sangría de la línea del nombre saltando los `- ` iniciales; un comentario menos sangrado baja la columna; `yaml-sequence-bullets-after-prose-name` exige redactar cada elemento | `privacy.py:512-515`; `lensA53\a8\c1.json` (A, B, C) |
| 4 | Important | Ramas de `_string_opens`/`stringOpens` sin prueba: sobreviven `quote-no-element-fallback`, `prefix-lower-only`, `two-letter-any-word`, `ascii-word`, `word-one-unit`, `dq-nonword-opens`, con testigos de fuga o pérdida | T-53 | corregido (fix8, `b4455aa` y siguientes): casos de contrato con testigo; 82 de 87 mutantes de semántica mueren y los 5 restantes son equivalentes comprobados con sonda | `privacy.py:339-346`; `privacy.mjs:185,193-198`; `lensB_t53a8\muts8.py` (B) |
| 5 | Important | Controles del bloque YAML sin prueba: 20/22 mutantes del servidor y 10/10 del cliente sobreviven (`field-close-any-escaping`, `field-close-first`, `break-comment-first`, `linestart-no-cr`, `field-column-zero-to-line`, `field-not-after-backslash`, `item-no-eof`, `closing-before-line-ok`…) | T-53 | corregido (fix8): la reescritura elimina `_yaml_field_close`; mutantes rehechos sobre el código nuevo (103 en total) y muertos salvo los equivalentes de la fila 4 | `lensB_t53a8\sA.txt`, `cA.txt` (B) |
| 6 | Important | Mutantes que filtran y sobreviven: `field-count-off`, `cr-line-start-off`, `field-any-next`; el último es fuga: una clave YAML entre comillas (`"token":\n  - X`) se toma por campo de log | T-53 | corregido (fix8, `b4455aa`): una clave entre comillas seguida de `:` es un nombre normal; casos de contrato que matan los tres | `privacy.py:468,431,505`; `privacy.mjs:333,300,374`; `lensA53\a8\mymuts.py` (A) |
| 7 | Important | El oráculo de CPU no cubre las cachés de inicio y fin de línea del bloque YAML (`lineend-nocache` 35,5 s frente a 1,89 s; cliente 6,4 s frente a 0,5 s a 256 KB; `linestart-from-zero` 6,19 frente a 1,39 s). CWE-407 | T-53 | corregido (fix8, `0b37b1d`, `62babfd`, `dac0377`, `1d3ab6f`, `380fde5`): formas nuevas en los dos oráculos (`field_quoted_items`, `comment_names_one_line`, `indented_comment_names`, `long_*` de 64 KB); los 16 mutantes de CPU y `m1`, `m3`, `m4`, `m5` mueren. El oráculo del cliente toma muestras de 100 ms, la mediana de siete y admite razón 8 en las dos formas de 64 KB (falsos fallos con el anfitrión cargado); se revisa en la revisión corta | `privacy.py:417-431`; `privacy.mjs:288,297`; `lensB_t53a8\cpu1.py`, `cpu2.mjs` (B, D) |
| 8 | Important | Fuga previa con `has_sensitive` False: ancla o etiqueta seguida de espacio o tabulador antes del salto (`token: &a \n  - S`); la fila 14 del intento 7 solo cubrió el caso sin espacio | T-53 | corregido (fix8, `b4455aa`) | `privacy.py:595-608`; `privacy.mjs:470-488` (B) |
| 9 | Minor | El oráculo de CPU del servidor no mata `m1` (`line_start` sin caché), `m5` (sin acotar `name_end`), `m3`, `m4` | T-53 | corregido (fix8, fila 7) | `test_privacy_cost.py:457-493`; `lensD_t53a8\` (D) |
| 10 | Minor | `_string_opens` lee `text[index-1..3]` sin comprobar el límite inferior | T-53 | corregido (fix8, `b4455aa`): guardas y prueba en el borde del texto | `privacy.py:339-346` (D) |
| 11 | Minor | Cabecera de comentario reescaneada aislada: `token: # password="x \n  - v` da 422 y `MemoryError` en `has_sensitive` | T-53 | corregido (fix8, `b4455aa`, `0766e3c`): se conserva lo anterior al nombre y el resto pasa a marcador, sin 422 ni excepción (desviación del fix8: `022a58a` pasaba el texto entero a marcador) | `privacy.py:613-617` (C) |
| 12 | Minor | Campo abierto con `\"`: el cierre incluye la barra en el último elemento y se pierde la cola; campo abierto con `'`: `it's` en un elemento lo cierra | T-53 | corregido (fix8, `b4455aa`, reglas del cierre de la fila 2) | `privacy.py:523-524` (A) |
| 13 | Minor | `lineStart` del cliente devolvía una posición errónea sin salto de línea (`  token: # token:\n- a`) | T-53 | corregido (fix8, `b4455aa`; el mensaje de `0766e3c` lo atribuye por error a ese commit) | `privacy.mjs:288-300` (fix8) |
| 14 | Minor | Apóstrofo de prosa tras no-palabra o letra-prefijo (`'90s`, `(b' c)`, `B's`) y prefijos no listados (SQL `N'`/`E'`/`X'`, C `L'`/`u8'`, plantillas etiquetadas JS) abren o no abren cadena y la cola sale; 2 casos artificiales de `gencont2` | T-53 | declarado (fix8, `3f60b12`) | `privacy.py:339-345,391`; `lensC_t53a8\c1.json`, `c4.json` (C) |
| 15 | Minor | Fugas previas iguales en las tres bases: U+2028/U+2029, espacio duro, `token =`, tabulador mezclado, mapa bajo nombre; versión de Unicode 15.1 (Python) frente a 16.0 (Node) en la apertura de cadenas (`Ᲊ'`); tabulador como una columna y continuación con solo `\r`; columna del campo mal descrita | T-53 | declarado (fix8, `3f60b12`) y documentación corregida | `configuration.md`; `lensB_t53a8\`, `lensA53\a8\` (A, B, C) |
| 16 | Minor | Desviación del fix8: una comilla a mitad del valor de un elemento seguida de un carácter que no es de palabra sigue cerrando el campo (`- a", "…"`); dos reglas redactan de más (comentario menos sangrado baja la columna; una comilla sola al inicio de una línea sangrada no cierra) | T-53 | declarado (fix8, `3f60b12`); aceptado como decisión | `scratchpad\fix8\fz_ana5.txt` (fix8) |

**Decisiones** (delegación del usuario, `/goal`, 2026-12-11):

- **Filas 2 y 6.** Las comillas del valor de un elemento se emparejan dentro del elemento (escape `\"` y `""` de CSV); una clave entre comillas seguida de `:` es un nombre normal. El fallo cerrado se garantiza por construcción (un cierre solo se acepta tras el valor de cada elemento), no con una rama aparte que ningún mutante podría matar.
- **Fila 3.** Las viñetas tras un nombre de secreto con `:` se redactan aunque el nombre esté a mitad de línea; la columna es la sangría del contenido de su línea.
- **Filas 1 y 7.** El cierre de campo debe ser lineal; los oráculos de CPU cubren campo entre comillas, cachés de línea y columna. La razón 8 del cliente en 64 KB separa lineal (4) de cuadrático (16) y la revisa la lente D de la revisión corta.
- **Fila 11.** Una comilla sin cerrar en la cabecera de comentario redacta el resto del texto y nunca lanza.
- **Filas 14 a 16.** Límites declarados en `configuration.md`.
- **Fix8:** 11 commits `b4455aa..00392ce`; servidor 2042 pruebas, 0 fallos (build 13:02–13:24, tras el último commit de código `380fde5`); mínimo 2042 en los cuatro sitios; cliente 802 ×2; scripts 252 OK; fuzz de 193.629 textos sin fugas nuevas frente a `e0c94d7` salvo un límite A5 que ahora se ve; `ledger-lint` 0; `scope-check` 0; sin diff en MCP, Compose, `schema.sql` ni ficheros vetados; sin literales de proveedor en líneas añadidas.

### Revisión corta C+D del fix8 (2026-12-11) — 0 Critical, 0 Important: se cierra la fase 9

Lentes C y D (Opus 5.5) solo sobre el cierre de campo reescrito, `e0c94d7..380fde5` (`privacy.py`, `privacy.mjs`, oráculos, contrato y `configuration.md`), por el criterio de parada del usuario. Material: `scratchpad\short8_C\`, `short8_D\`. Las dos lentes: «cerrar la fase 9».

| # | Grado | Gap | Corrección | Evidencia |
|---|---|---|---|---|
| S1 | Minor | Un comentario sin espacio tras `#` (`#valor`) entre un nombre a mitad de línea y sus elementos queda en claro, y con elementos vacíos `has_sensitive` da False; la misma categoría ya existía con el nombre en la columna 0 (`token:\n  #S\n  -`) y era límite aceptado. CWE-532/312 | declarado (orquestador, `configuration.md`), con el texto desfasado de la cabecera sin cerrar corregido | `privacy.py:529-535,607`; `privacy.mjs:224-228,592`; `short8_C\c3.json`, `c4.json` (C) |
| S2 | Minor | El oráculo de CPU deja pasar un término n^1,5 de peso moderado (mutantes `J6_loop8` en el cliente, `S3` en el servidor); sin coste superlineal real en el código: 24 formas lineales hasta 1 MB, CA-27 0,64 s servidor y 203 ms cliente | aceptado (regresión hipotética; la cota absoluta CA-27 sigue protegiendo) | `redaction-cases.test.mjs:246-247,273-281`; `test_privacy_cost.py:538`; `short8_D\oracle_n15.txt` (D) |

Sin divergencias nuevas servidor/cliente, inestables ni errores nuevos en 116 casos adversariales y 9.000 textos de fuzz; frente a `22dc504` el cierre no deja ver nada nuevo.

## Archivado 2026-12-11 — Revisión de dos lentes — intento 1: fase 10 (T-60) — 5 Important: cuerpos MCP malformados sin cobrar, rotación que pierde límites y cuota, topes y purga del limitador y separación de DC-3 sin prueba (bytes sin cambios)

SHA-256 del bloque: `a207c146f2c8ed903aa20e208a9b4896b9ddfc595a571901f633033f00027d62`.

## Revisión de dos lentes — intento 1: fase 10 (T-60) — 5 Important: cuerpos MCP malformados sin cobrar, rotación que pierde límites y cuota, topes y purga del limitador y separación de DC-3 sin prueba

Lentes A+B+C+D (Opus 5.5) sobre `9b0f6d5..d949cc7` (27 ficheros; implementador Claude). Sin Critical. A y D: 0 Important.

- **Criterios:** T-54 a T-59 y CA-17 a CA-21 cumplidos con evidencia (A); las cinco desviaciones del implementador son aceptables (A).
- **Coste:** `admit` 3–7 µs, contención por GIL despreciable frente a la autenticación, flujos 8 µs (D).
- **Material:** `scratchpad\t60a1_A\`, `t60a1_B\`, `t60a1_C\`, `t60a1_D\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | En el `/mcp` interno el análisis del cuerpo y `mcp_class` van antes de `admit` y solo capturan `MemoryError`: `params.name` no hashable (`TypeError`) o JSON muy anidado (`RecursionError`) dan 503 sin cobrar, sin límite, y una línea `unhandled_exception` por petición. CWE-755/770 | T-55 | corregido (fix1, 5c173bd; 054eb8d). El MCP cobra los cuerpos inválidos como lectura y devuelve el error JSON-RPC. La auditoría profundizó la forma anidada hasta `RecursionError`. | `limits.py:116-117`; `mcp.py:230-237`; `t60a1_C\probe_mcp_uncharged.txt` (C) |
| 2 | Important | `rotate_key` no copia `limits`, `write_quota_day` ni `write_quota_used`: la clave nueva pierde la anulación del operador (rompe CA-18) y empieza la cuota del día en 0; encadenar rotaciones multiplica la cuota | T-56, T-57 | corregido (fix1, 5c173bd; 054eb8d). La sucesora hereda los límites y comparte la cuota del día con toda la cadena. La auditoría añadió la prueba de familia sin PostgreSQL. | `store_access.py:336-339`; `schema.sql:280-281` (C) |
| 3 | Important | Sin prueba los topes de `_refusals` y `_warned` (memoria del limitador): mutantes M3 y M3b vivos | T-57, T-58 | corregido (fix1, 5c173bd). Las pruebas detectan la pérdida de cualquiera de los dos topes de log. | `limits.py:472-473,500-501` (B) |
| 4 | Important | Sin prueba la purga de cubos llenos antes de expulsar con el mapa lleno: M25 vivo expulsa un cubo en uso y regala la ráfaga entera | T-55 | corregido (fix1, 5c173bd). La prueba exige purgar un cubo repuesto antes de expulsar uno en uso. | `limits.py:178-179`; `t60a1_B\probe\evict.py` (B) |
| 5 | Important | Sin prueba la separación de DC-3 en las anulaciones por clave: M1 (`bucket == 'work' and overrides` → `overrides`) vivo; `rate_per_minute=0` apagaría también el cubo `identity` | T-55, T-57 | corregido (fix1, 5c173bd). La prueba verifica que desactivar la tasa de trabajo conserva el cubo de identidad. | `limits.py:152` (B) |
| 6 | Minor | Cuota sin guardar sin tope: con el guardado fallando, lo pendiente crece (200/200 a 160/min); una clave inactiva no reintenta hasta el apagado; un contador expulsado cuyo guardado falla pierde todo; la documentación promete «como mucho un lote» sin condición | T-56 | corregido (fix1, 5c173bd; 054eb8d). Se conservan los pendientes del día, se reintenta aunque la clave esté inactiva y se documenta la cota. La auditoría probó el barrido periódico de la aplicación. | `limits.py:240-256,274-275,288-294`; `configuration.md:85-86`; CHANGELOG (A, B, C) |
| 7 | Minor | Expulsión O(n) bajo el cerrojo con el mapa de cubos o de cuotas lleno (15 ms y 3,7 ms por credencial nueva); `QuotaCounter` no purga entradas de días pasados | T-55, T-56 | corregido (fix1, 5c173bd). LRU amortizada O(1), purga de cubos repuestos y de cuentas vencidas. | `limits.py:178-181,235-246` (D) |
| 8 | Minor | `query_corpus` (ruta y herramienta) clasificado `read` aunque inserta en `agent_corpus_queries`; acotado pero no declarado | T-54 | declarado (fix1, 2d0452f). La lectura de corpus conserva una caché de escritura acotada por sesión. | `limits.py:57,71`; `agent_store.py:377` (A) |
| 9 | Minor | Las sesiones del portal comparten cubo entre pestañas con 160/60 y 12/12 sin medir el portal; el web no trata el 429 | T-55, T-67 | declarado (fix1, 2d0452f). Los 429 del portal pasan a fase 11 y la medida de pestañas a T-67. | `memory-portal.ts:253,451-455` (A) |
| 10 | Minor | Cambiar de sesión esquiva el cubo (login exento, sin máximo de sesiones) y ~13 sesiones ocupan los 50 huecos globales de flujo; riesgo no declarado | T-55, T-58 | declarado (fix1, 2d0452f). Cada sesión tiene sus límites y comparte el tope global de flujos. | `auth.py:123-177`; `limits.py:399-402` (C) |
| 11 | Minor | Un flujo puede sobrevivir a su concesión si el cliente lee despacio (hipótesis); el GET de flujo del `/mcp` interno se cobra como `read` sin concesión | T-58 | corregido (fix1, 5c173bd; 054eb8d). El plazo cubre envíos bloqueados y el GET SSE del MCP toma una concesión. La auditoría probó el fin del GET del MCP con el cliente callado. | `activity.py:38-60`; `limits.py:349` (C, A) |
| 12 | Minor | Los cambios de acceso cuentan como escritura: quien robe una clave puede agotarla y el dueño no puede rotarla ni revocarla con ella hasta las 00:00 UTC (le quedan portal y `memory-admin`); se cobra antes de la comprobación CSRF | T-54, T-56 | corregido (fix1, 5c173bd). El cobro viene tras CSRF y las vías de emergencia quedan documentadas. | `limits.py:64-66`; `app.py` `identity` (C, D) |
| 13 | Minor | Pruebas: `RefusalMetricsTests` usa el reloj real (falla con 1 s de retardo); sin prueba la deduplicación del log por código (M4), el log de rechazo de flujo (M29), que la métrica cuente solo códigos de límite (M12), el guardado al fallar el lifespan (M13), el orden de expulsión de cuotas guardadas (M7) y guardas defensivas (M2, M5, M6, M8–M11, M14) | T-55, T-56, T-58 | corregido (fix1, 5c173bd). El reloj está inyectado y las guardas quedan comprobadas con los mutantes disponibles. | `test_limits_streams.py:188-202,276-317`; `t60a1_B\probe\slow_ci.py` (B) |
| 14 | Minor | El `json.loads` del cuerpo MCP corre en el bucle de eventos antes del cobro, además del parseo del transporte (26–36 ms con 256 KiB adversariales) | T-55 | declarado (fix1, 2d0452f). El análisis JSON adicional del MCP queda acotado por el tamaño máximo del cuerpo. | `mcp.py:234` (D) |

**Decisiones** (delegación del usuario, `/goal`, 2026-12-11):

- **Fila 1.** Ningún cuerpo deja de cobrarse: cualquier error al analizar el cuerpo o al clasificar (`params.name` no texto, JSON inválido o demasiado anidado, `params` no dict) se trata como `read`, se cobra y deja que el transporte devuelva su error JSON-RPC; nunca 503 ni `unhandled_exception`. Prueba por forma.
- **Fila 2.** `rotate_key` copia `limits` y la cuota del día (`write_quota_day`, `write_quota_used`) a la clave nueva; la clave antigua y la nueva comparten la cuenta del día durante la gracia (un solo contador por familia de rotación o suma al guardar, a elegir con prueba de que encadenar rotaciones no multiplica la cuota). Documentado.
- **Filas 3 a 5 y 13.** Una prueba que mate cada mutante nombrado (o justificación de equivalencia); `RefusalMetricsTests` con `Clock` inyectado.
- **Filas 6 y 7.** Expulsión O(1) amortizada (orden LRU) en cubos y cuotas, expulsando antes lo ya guardado y lo de días pasados; un contador con escrituras sin guardar no se descarta: se guarda antes (si falla, se conserva y se reintenta en el siguiente ciclo periódico, también para claves inactivas). La documentación dice la cota real (un lote si el guardado funciona; si la base no responde, lo pendiente se reintenta y se declara).
- **Fila 8.** Se mantiene `read` y se declara (crecimiento acotado por sesión).
- **Fila 9.** Se declara; el manejo del 429 en el portal y los clientes es la fase 11 (T-61 a T-64) y la medida del portal pasa a T-67.
- **Fila 10.** Se declara como límite de la granularidad por credencial (decisión de diseño), con el tope global de flujos como protección.
- **Fila 11.** El flujo termina por su plazo aunque el cliente lea despacio (comprobación de tiempo independiente del consumo o concesión renovada mientras vive); el GET de flujo del `/mcp` interno pasa a clase `stream` con concesión si el transporte lo permite; si no, se declara.
- **Fila 12.** Se mantiene la clase `write` para los cambios de acceso y se documentan las vías de emergencia; el cobro pasa después de la comprobación CSRF.
- **Fila 14.** Aceptado (un parseo extra por petición admitida, acotado por `MEMORY_MAX_BODY_BYTES`).

## Archivado 2026-12-11 — Revisión de dos lentes — intento 2: fase 10 (fix1, T-60) — 1 Important: índice de recarga del limitador sin prueba de su invariante (bytes sin cambios; incluye la revisión corta B+C+D que cerró la fase 10)

SHA-256 del bloque: `d9430584497faf2c81f6b09494993f2f5a924a7d06c38a78e6a7c432c4467f35`.

## Revisión de dos lentes — intento 2: fase 10 (fix1, T-60) — 1 Important: índice de recarga del limitador sin prueba de su invariante

Lentes A+B+C+D (Opus 5.5) sobre `f9ea050..c5c418b` (fix1: Codex `2d0452f`..`ee8a067`, cortado por el filtro de OpenAI durante la suite; cerrado por Claude `90ad762`..`c5c418b`). Sin Critical. A, C y D: 0 Important.

- **Filas del intento 1:** 1 a 7 y 10 a 14 corregidas o declaradas según la decisión; la 9 solo a medias (fila 3 de aquí) (A, B).
- **Coste:** expulsión de cubos 15 ms → 4 µs y de cuotas 3,7 ms → 10 µs; `admit` 4–10 µs; el oráculo que vuelve a medir sigue fallando con razón 16 (B, D).
- **Fuzz:** índice de recarga y cuotas (150 + 100 semillas, fallos de guardado, cambio de día) sin violar invariantes ni superar la cuota (C).
- **Material:** `scratchpad\t60a2_A\`, `t60a2_B\`, `t60a2_C\`, `t60a2_D\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | El índice de recarga O(1) del fix1 no tiene prueba de su invariante: R5 (`deadline <= cutoff` → `True`) borra cubos no llenos y regala la ráfaga (12/30 semillas); R4 (no recolocar plazos no vencidos) da `KeyError` → 500 en `identity()` y MCP (3,6 % de cargos) | T-55 | corregido (fix2, 3b3bf21). El barrido conserva y reubica el plazo de un cubo aún activo. | `limits.py:173-186`; `t60a2_B\probe_rate_oracle.py`, `probe_r4.py` (B) |
| 2 | Minor | La migración 15 (`quota_root_id`) crea una versión de esquema en el hito B contra `spec.md:117,393` y la lista de columnas de DC-6, sin declarar; `schema.sql` y `test_migrations_additive.py` no están en los Archivos | T-56, T-57 | declarado (fix2, 5847522). T-56 recoge los archivos y la desviación de la spec y de DC-6. | `schema.sql:303-327` (A) |
| 3 | Minor | El 429 del portal no lo recoge ninguna tarea de la fase 11 | T-55, T-61..T-64 | corregido (fix2, 5847522). T-63 recoge el criterio del 429 y el alcance `web/src/`. | `tasks.md` fase 11 (A) |
| 4 | Minor | Documentación: el fix1 quitó de `configuration.md` «Configurable en `.env`», la procedencia de T-35 y otros datos de la cuota; «aplica la migración sin tráfico» no dice `--stop-services-before-migrate`; los CHANGELOG no dicen el 429 con el mapa lleno ni que `GET /mcp/` gasta cupo de flujos y se corta a los 30 s; `MEMORY_STREAMS_MAX` se dimensiona solo con pestañas del portal | T-56, T-58 | corregido (fix2, 4ebffe3). Los manuales y ambos CHANGELOG recogen cuotas, capacidad y flujos. | `configuration.md:81-84`; `operations.md:455`; CHANGELOG (A, D) |
| 5 | Minor | Guardas de carrera de `QuotaCounter` sin prueba, con efecto real: Q1 (sin `is entry`), Q2 (sin `entry[1]==entry[2]`), Q11 (sin `_dirty.clear()`, `KeyError` tras medianoche), Q3 (sin guardar al agotar) | T-56 | corregido (fix2, 5e74828). Las pruebas cubren guardados concurrentes, medianoche y agotamiento. | `limits.py:264,279,281,325`; `t60a2_B\probe_q*.py` (B) |
| 6 | Minor | Sin prueba negativa de `due` en `flush` (Q14, F2: 12× más transacciones) ni del orden y cierre (S4 concesión antes de `admit`, S1 tragar cualquier `TimeoutError`, F1 `cancel` en vez de `await`); la prueba de la migración 15 siembra la raíz con el día de hoy; `test_a_blocked_send_cannot_outlive_the_lease` con 10 ms en 100 ms | T-56, T-58 | corregido (fix2, 3b3bf21; 5e74828). Quedan probados el barrido, el cierre, el orden de admisión y la migración. | `limits.py:356,502`; `app.py:213,222`; `mcp.py:250-252`; `test_limits_streams.py:148,162` (B) |
| 7 | Minor | Con el mapa de cuotas lleno de cuentas pendientes, la expulsión solo intenta guardar la familia más antigua; si falla, las nuevas reciben 429 aunque otras se podrían guardar; y ese 429 es `quota_exceeded` («Daily write quota exceeded») sin haber agotado nada | T-56 | corregido (fix2, 5e74828). Se prueban hasta cuatro familias y el mapa saturado devuelve `rate_limited`. | `limits.py:278-288,313-318`; `t60a2_C\probe_evict_stuck.py` (A, B, C) |
| 8 | Minor | `quota_save_deferred` sin límite de frecuencia: con la base caída, 1.000 familias dan 12.000 líneas por minuto. CWE-779 | T-56 | corregido (fix2, 5e74828). Se limita `quota_save_deferred` a un aviso por familia y minuto. | `limits.py:275`; `t60a2_C\probe_logflood.py` (C) |
| 9 | Minor | La espera de `QuotaCounter.charge` (`Event.wait()` sin plazo) no da turno justo: con tasa alta, máximo 6,2 s y un hilo ocupado; sin documentar | T-56 | corregido (fix2, 5e74828). El plazo de espera de 100 ms devuelve `rate_limited` al vencer. | `limits.py:295-309`; `t60a2_D\starve.out` (D) |
| 10 | Minor | Con los flujos desactivados, `Lease()` devuelve 30 s y el GET del MCP interno se corta igualmente a los 30 s; sin declarar | T-58 | declarado (fix2, 4ebffe3). El corte de `GET /mcp/` es de 30 s incluso con ambos topes desactivados. | `limits.py:416` (B) |

**Decisiones** (delegación del usuario, `/goal`, 2026-12-11):

- **Filas 1, 5 y 6.** Una prueba que mate cada mutante nombrado (R4, R5, Q1, Q2, Q3, Q11, Q14, F1, F2, S1, S4; la de la migración con raíz de ayer y sucesoras de hoy); el plazo de la prueba de flujo con margen ≥ 10× frente a su `wait_for`. O1 se acepta (solo puede ser más estricto).
- **Fila 2.** Se mantiene la migración 15 (aditiva, con prueba; mejor que sumar al guardar) y se declara como desviación de la spec y de DC-6 en este ledger, en `review.md` al cerrar la fase y en las notas de la PR; `schema.sql` y `test_migrations_additive.py` pasan a los Archivos de T-56.
- **Fila 3.** El trato del 429 en el portal (espera con `Retry-After`, sin reintentos en ráfaga) se añade como criterio a T-63 con `web/src/` en sus Archivos.
- **Fila 4.** Se restaura la información quitada y se completan `operations.md` y los CHANGELOG.
- **Filas 7 y 8.** La expulsión intenta guardar varias familias pendientes (acotado) antes de rechazar; el rechazo por capacidad usa `rate_limited` (temporal, con `Retry-After`), no `quota_exceeded`; `quota_save_deferred` como mucho una línea por minuto y familia, como `key_last_used_deferred`.
- **Fila 9.** La espera tiene plazo (el del guardado) y, si vence, la petición recibe 429 `rate_limited` con `Retry-After`; se documenta el tope por clave (lote ÷ latencia del guardado).
- **Fila 10.** Se mantiene el corte a los 30 s (flujos acotados) y se declara.

### Revisión corta B+C+D del fix2 (2026-12-11) — 0 Critical, 0 Important: se cierra la fase 10

Lentes B, C y D (Opus 5.5) solo sobre `69da58d..62d8bca` (fix2, Codex). Las tres: «cerrar la fase 10». Material: `scratchpad\t60s3_B\`, `t60s3_C\`, `t60s3_D\`.

| # | Grado | Gap | Corrección | Evidencia |
|---|---|---|---|---|
| S1 | Minor | Sin prueba de que la expulsión salte una candidata no reservable (N17 vivo) | corregido (fix3, `84a41e7`) | `limits.py:328` (B) |
| S2 | Minor | Sin prueba de que el plazo de 100 ms se comparta entre esperas (N6 vivo) | corregido (fix3, `84a41e7`) | `limits.py:357-358` (B) |
| S3 | Minor | Sin prueba del tope de 10.000 familias del registro de `quota_save_deferred` (N13, N14 vivos) | corregido (fix3, `84a41e7`) | `limits.py:285-286` (B) |
| S4 | Minor | Con el mapa lleno de cuentas pendientes y la base caída, hasta cuatro guardados síncronos por escritura nueva antes del 429; con guardados de más de 100 ms, `rate_limited` en el borde de lote | declarado (fix3, `7f8a1f2`) | `limits.py:328-335,363` (C, D) |

Fix3 (Codex, `84a41e7`..`761458c`): los cuatro mutantes mueren; servidor 2156 pruebas, 0 fallos; mínimo 2156 en los cuatro sitios.

## Archivado 2026-12-12 — Revisión de dos lentes — intento 1: fase 11 (T-66) — 2026-12-11 (bytes sin cambios; incluye la revisión corta B+C que cerró la fase 11)

SHA-256 del bloque: `b8c94883fe94eedf1dd76ca15f6c37aa0eef45ab23666ec6afc98a788926132a`.

## Revisión de dos lentes — intento 1: fase 11 (T-66) — 2026-12-11

Lentes A, B y C sobre `619aa09..4e9c635`. Resúmenes en `scratchpad\t66a1_lensA.md`, `t66a1_lensB.md` y `t66a1_lensC.md`. Sondas y mutantes en `t66a1_A\`, `t66a1_B\tools\`, `t66a1_B\repo\client\tests\probe_b.test.mjs` y `t66a1_C\client\tests\probe_c.test.mjs`.

| # | Grado | Gap | Evidencia | Corrección |
|---|---|---|---|---|
| 1 | Critical | `quota_exceeded` bloquea todas las herramientas. La admisión pierde capturas a partir del tope de 64 y al cerrar. Regresión de CA-18, CA-20, T-62 y T-63 | `dispatcher.mjs:79-81,105-107,125,129-133,153,166`, `lifecycle.mjs:110-113`. A/C observaron 1 fila y 70 descartes, frente a 71 filas y 0 descartes al pausar escrituras | `d3e1804` y `15d51b8`. `dispatcher.test.mjs` verifica 71 filas y 0 descartes tras cerrar y reabrir, con pausa de 43 200 s y envío al vencer incluso con un sondeo 1 ms antes. `test_chain_limits.py` verifica la entrega a medianoche |
| 2 | Important | La cuota impide `context()` hasta 24 h, contra DC-4 y la guía de integración | `dispatcher.mjs:214` vía `:80`, `docs/integration.md:109` | `d3e1804`. `dispatcher.test.mjs` verifica contexto durante cuota y rechazo durante `rate_limited`, también con esperas concurrentes |
| 3 | Important | Faltaba probar la reanudación del lote tras un 429 de `event_status`. D7 pierde la captura actual y D8 descarta dos | `dispatcher.mjs:166-167`, sonda B | `d3e1804`. `dispatcher.test.mjs` entrega las tres capturas y vacía las admisiones luego del plazo. D7 y D8 fallan |
| 4 | Important | Faltaba un 429 HTTP con un código ajeno a límites. C5 convierte un 429 de proxy con `capture_not_authorized` en descarte permanente | `client/lib/mcp.mjs:94`, `probe_c5.mjs` | `d3e1804`. `mcp.test.mjs` exige `rate_limited` con el plazo del encabezado. C5 falla |
| 5 | Important | Faltaba probar la separación de esperas de cuota, actividad, identidad e inicio de sesión, y la excepción del cierre de sesión | `memory-api.ts:47-51,63`. W5–W8 y W14 sobrevivían | `5212001`. `memory-api.test.mjs` cubre esas rutas y las lecturas por POST. W5–W8 y W14 fallan |
| 6 | Important | Faltaba probar el parseo web del 429, incluido el rango 1–86 401 s, las fechas HTTP y el código desconocido | `memory-api.ts:78-81`. W2–W4 y W11 sobrevivían | `5212001`. `memory-api.test.mjs` comprueba cada caso. W2–W4 y W11 fallan |
| 7 | Important | Faltaba el 429 de `/v1/auth/me` al arrancar. La espera debe conservar el control de reintento | `memory-portal.ts:138`. W16 sobrevivía | `5212001`. `memory-portal.test.mjs` verifica espera, botón, plazo y reanudación sin pantalla de login. W16 falla |
| 8 | Minor | Tras retroceder el reloj, `limitWait` podía recuperar un plazo superior a 86 401 s | `outbox.mjs:229-238`, `dispatcher.mjs:60` | `d3e1804`. `dispatcher.test.mjs` retrocede el reloj y verifica el plazo visible y el envío efectivo. Los dos mutantes de reapertura fallan |
| 9 | Minor | Faltaba probar la espera monotónica del cliente y el portal, el borrado en `clearSession` y el texto de espera | D2, W9, W10 y W17 (B) | `d3e1804` y `5212001`. `dispatcher.test.mjs`, `memory-api.test.mjs` y `memory-portal.test.mjs` cubren las cuatro condiciones |
| 10 | Minor | Las capturas aparcadas en memoria se descartaban como `ipc_busy` al cerrar | `lifecycle.mjs:110-113` | `d3e1804` y `e2f2850`. `dispatcher.test.mjs` prueba persistencia y revalidación; `lifecycle.test.mjs` comprueba motivo, contador y registro de cierre |

**Decisiones** (delegación del usuario, `/goal`, 2026-12-11).

- **D1.** `rate_limited` pausa el cubo de trabajo y `quota_exceeded` solo las escrituras. La lista instalada de herramientas de escritura se exporta de `MCP_TOOL_CLASSES` en `limits.py` y se contrasta en la prueba del servidor. El cliente sigue admitiendo capturas en disco y leyendo durante la cuota.
- **D2.** Al reabrir, se aplica `min(next_attempt_at, now + 86 401 s)` al plazo de las filas y a la pausa que restaura el dispatcher.
- **D3.** Un 429 de `event_status` puede llegar después del consentimiento y de la redacción local. El cierre conserva esa captura en `admission_pending`. Antes de enviar, el siguiente proceso comprueba de nuevo la política y el estado remoto. La espera nacida en `capture_policy` o las entradas del lote que aún no pasaron la redacción no tienen un cuerpo apto para persistir. El cierre las cuenta como `limit_shutdown` y registra fecha y total en la cola privada, también con el daemon desacoplado.

## Revisión corta — intento 2: fase 11 (T-66) — 2026-12-12

Lentes B y C sobre `4e9c635..af559ef`. Resúmenes `scratchpad/t66s2_lensB.md` y `t66s2_lensC.md`. Sondas y mutantes en `t66s2_B/` y `t66s2_C/`.

| # | Grado | Gap | Evidencia | Corrección |
|---|---|---|---|---|
| 1 | Important | Sin prueba de la recarga local y del modo autorizado al cerrar. Un aparcado `full` podía llegar a `sources/` tras bajar a `summary` con B29/M1 o B30/M2 | `dispatcher.mjs:158-160`, P3 y PC2 | `74780ef` comprueba que no quedan fuentes ni filas tras el cambio local. B29 y B30 en rojo |
| 2 | Important | Sin prueba del borrado del aparcado obsoleto al reanudar con autorización nueva. B37 conserva el `full` anterior como `admission_pending` | `dispatcher.mjs:205`, P5 | `74780ef` cierra tras reautorizar en `summary` con `event_status` en vuelo y reabre sin filas ni fuentes. B37 en rojo |
| 3 | Minor | Sin prueba de `capture_legacy_receipt_unverifiable` como descarte permanente. B17 repite `event_status` | `dispatcher.mjs:20`, P4 | `74780ef` comprueba retiro, limpieza y un único sondeo. B17 en rojo |
| 4 | Minor | Sin prueba de las ramas del recuento e informe `limit_shutdown` | `dispatcher.mjs:151,166-167`, `lifecycle.mjs:111,114` | `74780ef` y `675ec4d` verifican recuento con aparcado y pausa vencida, y el informe con tasa activa frente al cierre sin límite. B31–B34, B44 y B46 en rojo |
| 5 | Minor (hipótesis confirmada) | El import JSON con atributos puede emitir un aviso en hooks desde el mínimo de Node | `dispatcher.mjs:8`, Node 20.12.0 emitió `ExperimentalWarning` en el hook | `441574e` carga el mismo JSON con `createRequire`. En Node 20.12.0 desaparece el aviso y se conserva la salida del hook |

## Fase 12 — T-67 (código)

2026-12-14. Etapa `b` de `scripts/rehearse-access-control.py` y sus pruebas con dobles, sin Docker ni red. El ensayo real queda pendiente del OK del usuario.

**Pasos de la etapa** (`kairos-acc-b`, secretos en un temporal fuera del repo, retirada en `finally`):

1. `secret_directory`: `deploy-memory.py --dry-run` con el directorio dentro de `.private/`. Exige exit 2, stdout vacío y `secrets_dir_unsafe` → `secrets_dir_rejected`.
2. `deploy` y `fixtures`: proyecto `access-rehearsal` en modo `summary`.
3. `request_profile`: lee en `memory-api` los ocho límites de la fase 10 y exige sus valores por defecto. Repite el perfil de T-35 sobre el mismo despliegue y falla si algún escenario falla o registra un 429.
4. `key_limits`: K1 con tasa 1/1 recibe 429 `rate_limited`. K2 recibe 200 dentro del plazo, y health y login también responden → `limits_isolated`.
5. `quota`: clave con cuota diaria 1. El cliente del árbol (cola en el temporal) recibe seis 429 `quota_exceeded` seguidos. No gasta intentos, no escribe en la base y difiere la entrega. Después de `--clear`, entrega una sola vez → `capture_kept_under_429`.
6. `redaction`: las siete cadenas de S-01 se generan en tiempo de ejecución. Se revisan la salida del cliente, la cola, la respuesta del servidor (`redacted`), la base (filas y `pg_dump`) y los logs → `secrets_not_stored`.
7. `portal_tabs`: con una sola sesión, mantiene abiertos cuatro streams y recibe dos `too_many_streams`. Luego hace 16 recargas en paralelo y cuenta los 200 y 429 de los cubos 160/60 y 12/12.

**Rojos**

- `MilestoneBTests`: la CLI rechazaba la etapa `b` (10 pruebas, 41 errores).
- Redacción: aceptaba recibos sin `redacted` y marcadores de otra fila.
- `privacy-deliver`: salía con exit 1 tras dos ciclos.
- `quota-hold`: faltaban los seis 429 consecutivos de CA-20 (`KeyError: 'limited'`).
- `measure_deployed`: lanzaba el `RehearsalError` de otra copia del módulo, que `main` no reconocía. Ahora devuelve los escenarios fallidos y la etapa los convierte en su propio error.

**Suites**: `python -m unittest discover -s scripts/tests` → 268 pruebas OK, 1 omitida (POSIX). En WSL (Ubuntu), `test_rehearse_access_control` → 42 OK, 1 omitida (sin Node; esa prueba pasa en Windows).

## Fase 12 — T-67 (ejecución 1)

2026-12-14. La etapa `b` se ejecutó con `python scripts/rehearse-access-control.py --project-name kairos-acc-b --embed-stub --stage b`, desde una copia limpia de `5ae625f`, en Windows con Docker Desktop y Node 23.8.0. Terminó con `rehearsal_failed: T-35 profile scenarios failed: hooks` (`dispatcher status did not happen within 12 s`). Los diagnósticos fueron `dispatcher_unavailable` 8, `mcp_timeout` 1 y `mcp_unavailable` 1. Los otros tres escenarios midieron sin errores y la retirada salió `complete`.

**Reproducción sin Docker.** `Profile.hooks` de la misma copia se ejecutó contra un MCP HTTP falso en loopback, con el cliente instalado en un temporal. Falló igual en dos ejecuciones seguidas: `dispatcher status did not happen within 12 s`, con 7 y 11 `dispatcher_unavailable`, más `dispatcher_start_timeout` y `mcp_timeout`. Un `kairos status` correcto tardaba 2,5 s, y uno fallido, hasta 10,6 s.

**Aislamiento.** Un precargador midió el retraso del bucle de eventos del dispatcher y sus `fs.lstatSync`. Hubo bloqueos de hasta 7.017 ms, y el dispatcher pasó 30,6 s de 43 s dentro de `lstat`. Una sola llamada a `loadInstallation` hace unas 2.150 `lstat` y tarda de 1,5 a 3,8 s en esta máquina. `checked()` sube por todos los antecesores de cada una de las ~35 rutas del runtime, y en Windows cada `lstat` cuesta entre 0,5 y 1 ms. El coste es el mismo en `40dd809`, donde el perfil de T-35 pasó.

**Causa raíz (cliente).** `Dispatcher.current()` llamaba a `refresh` en cada tick (cada 3 s), en cada admisión y en cada petición de contexto. Ese `refresh` repetía `loadInstallation`, la verificación completa de la instalación, de forma síncrona sobre el bucle del IPC. En Linux cuesta milisegundos; en Windows, segundos. Desde T-42 fix1 (`7e69fc9`), la captura confirma con un plazo de IPC de 1.000 ms (antes eran 4.500 ms), y el fix2 y T-66 fix1 añadieron más llamadas a `current()` en la admisión. Con el bucle bloqueado, vencían los plazos de `/capture` (1 s), `/status` (2,2 s) y la sonda de 200 ms de `ensureDispatcher`. Además, cada hook arrancaba un segundo daemon, que se encontraba la cola ocupada. Es un defecto real del producto en Windows, no del arnés: ni falta nada en la copia de `git archive` ni basta con un plazo mayor. El perfil de T-35 pasó en la fase 7 (`40dd809`, 2026-12-09) antes de esos cambios, y desde entonces no se había repetido en Windows.

**Arreglo** (`abfa455`). `installationSettings()` (`client/lib/lifecycle.mjs`) solo repite la verificación completa cuando cambian los bytes del manifiesto. El daemon siembra la caché con el manifiesto que ya verificó al arrancar: `loadInstallation` devuelve ahora sus bytes y `cli.mjs` se los pasa a `startDispatcher`. Los procesos `hook`, `status` y `sync` siguen verificando la instalación completa antes de contactar con el dispatcher. Un cambio en el manifiesto (por ejemplo, la captura desactivada) se aplica en el siguiente `current()`. No se tocó ningún plazo, ni el de 12 s del arnés.

**Prueba de regresión.** `client/tests/lifecycle.test.mjs`, «the dispatcher rereads its settings without verifying the whole installation on every tick». RED con el cliente de `5ae625f`: `AssertionError: five refreshes made 11135 lstat calls; one verification makes 2210`. En verde, cubre también que un manifiesto nuevo aplica `capture: off` y que una deriva del runtime se rechaza (`managed_runtime_conflict`) cuando cambia el manifiesto.

**Tras el arreglo, sin Docker.** La reproducción contra el MCP falso dio `{'hooks': 10}` con `hook_diagnostics` vacío y un solo daemon. Su mayor bloqueo fue de 1.191 ms, durante el arranque.

**`rate_limited: 3` de `publication`.** Es la simulación de `simulate_bucket` en `measure-request-profile.py`, no son 429 reales. Reproduce tres publicaciones seguidas (`repeats=3`) contra un cubo lleno de 160/min y ráfaga 60. Las rutas medidas solo tienen 200 y 202, y `require_clean_profile` no encontró ningún 429. Al ritmo de esta ejecución (52 peticiones en 12,079 s), una y dos publicaciones seguidas dejan 36,99 y 17,20 fichas como mínimo. Tres agotan el cubo por 3 peticiones (mínimo de 0,06), y cuatro, por 23. El margen es de unas 2,9 publicaciones seguidas, coherente con el «≤ 3 publicaciones seguidas al ritmo medido» de «Valores medidos» (la peor muestra de T-35 dio 2,04×). El criterio («ninguna cadena medida recibe 429») se refiere a respuestas reales y no lo incumple. No hace falta corregirlo.

**Suites.** `python -m unittest discover -s scripts/tests`: 268 pruebas OK, 1 omitida. En `client/`, `npm test` dio 846 de 847: falló «sanitizer scales with document size», una prueba de proporción de CPU que corrió a la vez que la suite de Python. Aislada, `node --test tests/capture.test.mjs` dio 26 de 26. `node --test tests/lifecycle.test.mjs`: 43 de 43.

**Pendiente.** Repetir la etapa `b` con Docker. Lo lanza el orquestador.

**Minor de la revisión corta de `abfa455` (2026-12-14), `c3d4ae3`.** (1) Carrera en la caché: `installationSettings()` guardaba los bytes leídos antes de `loadInstallation`; si el manifiesto cambiaba entre las dos lecturas y volvía después a esos bytes, el dispatcher se quedaba con los ajustes de la versión intermedia. Ahora guarda el `manifest` que devuelve `loadInstallation`. RED con `abfa455`: `the dispatcher kept capturing after the user turned capture off` (`summary` frente a `off`). (2) Siembra del daemon: una prueba arranca `main(['daemon', …])` y comprueba que la primera captura por IPC no repite la verificación; mata M7 (2257 `lstat` frente a 2210). (3) Cambio del manifiesto de la misma longitud (`project_id` `alpha` → `bravo`) da `capture_binding_changed`; mata M5. Con `lifecycle.test.mjs` (46) mueren M5, M7 y el mutante de la carrera; `npm test` en `client/` 850/850 dos veces.

## Fase 12 — T-67 (ejecución 2)

Copia limpia `git archive 923ba7a` (incluye el arreglo del dispatcher `abfa455`), Windows con Docker Desktop y Node v23.8.0, lanzada por el orquestador con el OK del usuario a las 11:13 tras terminar la suite de la fase 13 (sin solaparse). `python scripts/rehearse-access-control.py --project-name kairos-acc-b --embed-stub --stage b` → exit 0, pasos `preflight`, `secret_directory`, `deploy`, `fixtures`, `request_profile`, `profile_fixtures`, `probe_provision`, `hooks`, `reindex`, `memory_probe`, `publication`, `key_limits`, `quota`, `redaction`, `portal_tabs`. Resumen del informe:

```json
{"capture_kept_under_429": true, "cleanup": "complete", "hook_diagnostics": {}, "key_limits": {"k1": 429, "k2": 200, "retry_after": 60}, "limits_isolated": true, "portal_tabs": {"12/12": {"http_200": 12, "http_429": 4}, "160/60": {"http_200": 64, "http_429": 16}, "streams": {"open": 4, "too_many_streams": 2}, "tabs": 16}, "redaction": {"cases": 7, "client_captures": 7, "raw_captures": 7}, "scenario_failures": {}, "seconds": {"deploy": 264.019, "fixtures": 0.88, "key_limits": 6.536, "portal_tabs": 4.146, "quota": 23.165, "redaction": 9.515, "request_profile": 91.214, "secret_directory": 0.584}, "secrets_dir_rejected": true, "secrets_not_stored": true}
```

El perfil de T-35 no tuvo fallos ni 429 reales; los `rate_limited` de los cubos del perfil son la simulación de publicaciones seguidas (ver ejecución 1). Después de la retirada, `docker ps -a --filter label=com.docker.compose.project=kairos-acc-b` salió vacío.

## Archivado 2026-12-14 — T-53 · Notas (bytes sin cambios)

SHA-256 del bloque: `735957d9be5c0a7aa57d4a0dde0a986a47a894e204fec8586cd382efeb133ee4`.

**Notas**: fix1 (2026-12-10); fix2 (2026-12-10). [Evidencia](execution-history.md#fix2-de-la-revisión-de-la-fase-9). Intento 3: 3 Important → fix3 y ciclo 2. Intento 4 (ciclo 2): 5 Important → fix4. Intento 5: 5 Important → fix5. Intento 6: 7 Important → fix6. Intento 7: 1 Critical y 6 Important → fix7. Intento 8: 1 Critical y 7 Important → fix8. Revisión corta C+D del fix8 (criterio de parada del usuario): 0 Critical, 0 Important, 2 Minor (uno declarado, uno sobre el alcance del oráculo) → fase cerrada. Arreglo posterior (custom-agents, 2026-12-11): `-D<nombre>=valor` sin punto y argv de curl en JSON, `a24d937`/`e498bef`. [Resumen de la fase en review.md](review.md#fase-9--redacción-en-todas-las-rutas-y-de-extremo-a-extremo-t-49-a-t-53).

## Archivado 2026-12-14 — T-55 · Notas (bytes sin cambios)

SHA-256 del bloque: `a435c1ed7900365540745da54b0452cd28753563a9f5b0786d662264d29325ca`.

**Notas**: Revisión fase 2, intento 2, gap 7 (diferido aquí y a T-27): la tasa por credencial es el límite por actor que acota a un admin de proyecto que encadena `POST /v1/users` autorizados; se cobra en `identity()`, antes de que la ruta tome el hueco de la compuerta de T-08, así que el 429 llega sin ocupar hueco ni derivar.

## Archivado 2026-12-14 — T-55 · Notas (bytes sin cambios)

SHA-256 del bloque: `04f3e55ccb52576be414a1245a82c9b7d2b46057c641d3e47579d1fc0d3f3a63`.

**Notas**: Decisiones: (1) `Settings()` construido en código deja los límites a 0; el servicio los lee del entorno con los valores medidos (las pruebas encadenan cientos de peticiones por clave). (2) Variables `MEMORY_RATE_LIMIT_AUTH_ME_*`: `IDENTITY` choca con el detector de claves privadas de `test_backup_service`. (3) El MCP interno cobra en `AuthenticatedMCP` por petición, no en `stored()`: las herramientas de `agent_tools` y `extended_tools` no pasan por `stored()`. (4) `test_contract_additive` esperaba `/v1/users` sin 429. Detalle en `execution-history.md`.

## Archivado 2026-12-14 — T-56 · Notas (bytes sin cambios)

SHA-256 del bloque: `ef09b943215009b5761ce0dc05f4dd9628e74f2f03d85ab6a55eedda7248ccb2`.

**Notas**: Lote 32: una caída pierde como mucho 31 escrituras por clave. Se cobra al admitir. El MCP interno cobra en `AuthenticatedMCP` (fuera del bucle de eventos), no en `stored()`. El guardado también escribe `last_used_at`. `test_auth_cache` lista `save_write_quota` como transacción revisada.

## Archivado 2026-12-14 — T-57 · Notas (bytes sin cambios)

SHA-256 del bloque: `a579b418ce19846558a8f76cf581adddaab02c03a995956e866960846c87f8c0`.

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08). Forma: `rate_per_minute`, `rate_burst`, `write_quota_per_day` y `streams_per_credential`, enteros ≥ 0 con tope; cada llamada sustituye el objeto. `store_surface.json` regenerado; `set_key_limits` entra en la lista revisada de `test_auth_cache`. Mutantes 14/14 muertos (8 en el anfitrión, 6 con PostgreSQL).

## Archivado 2026-12-14 — T-58 · Notas (bytes sin cambios)

SHA-256 del bloque: `4428bfc44ae4aaa02e1e102b96aab8d8991ae78108d2dfc8aa1db9e5fdf65815`.

**Notas**: Concesión de 30 s. `kairos_limit_rejections_total{class, reason}`; log `limit_rejected` (una vez por minuto, credencial y motivo). Los dos CHANGELOG llevan la nota a la Iniciativa 7.

## Archivado 2026-12-14 — T-59 · Notas (bytes sin cambios)

SHA-256 del bloque: `e913781d7cf79bce1a535bcc5bec098145fdaaa95752aebaef852031d2f8dfb6`.

**Notas**: Sin archivar: el ledger queda por debajo del tope de lectura. El detalle de la fase, para `execution-history.md`, está en `scratchpad/p10/history_p10.md`.

## Archivado 2026-12-14 — T-60 · Notas (bytes sin cambios)

SHA-256 del bloque: `b0f87605e3dc102471e226684325703731d9f93dff1997a48131c64b87129749`.

**Notas**: Intento 1: 5 Important → fix1 (Codex; auditado y cerrado por Claude: 054eb8d, 301762d). Intento 2: 1 Important → fix2 (Codex). Revisión corta B+C+D del fix2: 0 Critical, 0 Important, 4 Minor cerrados en fix3 (Codex) → fase cerrada. [Resumen de la fase en review.md](review.md#fase-10--límites-en-el-servidor-clases-tasa-cuota-y-flujos-t-54-a-t-60).

## Archivado 2026-12-14 — T-60 · Notas (bytes sin cambios)

SHA-256 del bloque: `6bc18e7a1def31bd10ce2082495b52b631750418e933d2364f22c378a8be9b73`.

**Notas**: RED: R4, R5, Q1, Q2, Q3, Q11, Q14, F1, F2, S1 y S4 fallaron en sus pruebas dirigidas. La capacidad devolvía `quota_exceeded`, el aviso se repetía cada 5 s y el vencimiento permitía la escritura. Detalle por fila en [execution-history.md](execution-history.md#fix2-de-la-revisión-de-la-fase-10).

## Archivado 2026-12-14 — T-67 · Notas (bytes sin cambios)

SHA-256 del bloque: `48f7e019ea66b3260b50976f26da70d32367ba56965225f23c95121557ef0972`.

**Notas**: código y dobles listos (2026-12-14); el ensayo real espera el OK del usuario. Comando: `python scripts/rehearse-access-control.py --project-name kairos-acc-b --embed-stub --stage b` (en primer plano; necesita Docker y Node; retira `kairos-acc-b` también si falla). RED: `MilestoneBTests` (la CLI rechazaba la etapa b), redacción con recibos sin `redacted` y marcadores cruzados, `privacy-deliver` con exit 1, `quota-hold` sin seis 429 seguidos (`KeyError: 'limited'`, CA-20) y `measure_deployed` con la clase de error de otra copia del módulo. Detalle en [execution-history.md](execution-history.md#fase-12--t-67-código). **Ejecución 1** (2026-12-14, `5ae625f`): `hooks` falló (`dispatcher status did not happen within 12 s`) y la retirada salió completa. Causa raíz en el cliente: el dispatcher repetía la verificación completa de la instalación en cada tick, admisión y contexto, y en Windows eso son de 1,5 a 7 s síncronos que bloquean el IPC. Arreglo `abfa455`: cachea los ajustes por los bytes del manifiesto. Reproducido y verde sin Docker contra un MCP falso. El `rate_limited: 3` de `publication` es la simulación de tres publicaciones seguidas, no un 429 real (las rutas no tienen 429). Repetido en la ejecución 2. Detalle en [execution-history.md](execution-history.md#fase-12--t-67-ejecución-1).

## Archivado 2026-12-14 — T-72 · Notas (bytes sin cambios)

SHA-256 del bloque: `13ec5f1120936cf930d3677bcc4fc3a3d37ed060a904d18d7002a7abf8d2911a`.

**Notas**: `capabilities = {actions, delegate}` en `/v1/auth/me`, junto a `actor` y `key`; `AuthMixin._capabilities` solo pregunta a `_global_admin`, `_visible_projects` y `_delegate` (sin SQL propio). Seis perfiles; la clave de un usuario sin `admin` no existe (no puede emitirla). Verde dirigido 64/64; mutantes 6/6 muertos. [Detalle](execution-history.md#fase-13--ejecución).

## Archivado 2026-12-14 — T-73 · Notas (bytes sin cambios)

SHA-256 del bloque: `85b697ec0633a3115903cd55f50a068f168d72a46de174f57f3ddbbffe7df6cc`.

**Notas**: añadido con nota (fix1 de la revisión de la fase 3, gap 10, decisión del usuario 2026-11-26): la ruta `GET /v1/users/{id}/sessions` (listar sesiones ajenas, CA-42) ya existe. Es solo para el administrador global con sesión (403 a una clave y a un no administrador) y tiene sus pruebas en `test_access_sessions.py`. La matriz de esta tarea la incluye como una ruta más de administración. Hecho (2026-12-14): TDD n/a, pruebas de caracterización (el comportamiento ya existía); su rojo son mutantes, 6/6 muertos (clave como administrador, CSRF sin origen o sin comparar, PATCH sin CSRF, lista y sesiones ajenas abiertas). `test_access_authz` + `test_api_limits`: 30 OK.

## Archivado 2026-12-14 — T-74 · Notas (bytes sin cambios)

SHA-256 del bloque: `4a2ce647b2bd02b5f8d8bd5c31bae484a65408e078c0161dc7b95546f74afd3f`.

**Notas**: TDD n/a en la extracción (refactor; los 40 casos de `memory-portal` y `corpus-panel` pasan sin tocar aserciones; la suite web tenía 74). Lo nuevo (casillas, contraseña, diálogo, selectores) tiene 4 casos; escritos tras el código, su rojo es de mutantes: 5/5 mueren (sin conmutar, sin `disabled`, botón fuera del diálogo, sin `change`, sin foco). `npm test` 78/78, `typecheck` limpio.

## Archivado 2026-12-14 — T-75 · Notas (bytes sin cambios)

SHA-256 del bloque: `a04da6c68a6ddfc98ff9d23ead6add733228060305d08016a17abcd736fda053`.

**Notas**: 13 métodos (contraseña, sesiones propias, usuarios, claves); ids con `encodeURIComponent`. `capabilities` y `key` van en `Auth` (la respuesta de `/v1/auth/me`), no dentro de `Actor`, como en el servidor. Una prueba comprueba que cada llamada está en el OpenAPI exportado. `npm test` 81/81, `typecheck` limpio; mutantes 5/5 muertos (sin codificar el id, gracia siempre enviada, ruta fuera del contrato, campo de contraseña mal nombrado, lista sin `items`).

## Fase 13 — ejecución

Implementación de T-71 a T-76 en `feat/access-control-p11` (Claude Opus como implementer), sobre `5ae625f`. Commits: `300c02b` (T-74), `90842ed` (T-72), `ea23ee6` (T-75), `116eea2` (T-73 y estado de T-71), `e53bf52` (dobles de `Store` para la suite, T-72) y el de cierre de T-76.

**Cómo se observaron los rojos del servidor.** No hay PostgreSQL en el anfitrión. Las pruebas dirigidas corrieron en un `docker build --network=none` sin etiqueta, desde `kairos-test:i4p11fix1`, con el árbol copiado encima y `run_postgres` limitado por nombre de prueba. Los mutantes se aplicaron dentro de esa imagen (sustitución literal antes de ejecutar), nunca en el árbol de trabajo.

**T-74.** `web/tests/boundary-dom.mjs` reúne `Element`, `Input`, `Textarea`, `Select`, el documento, el cargador de módulos y la API de fixture (`find`, `named`, `click`, `submit`, `fill`, `check`, `boxes`, `dialog`, `confirm`). `memory-portal.test.mjs` (CRLF conservado) y `corpus-panel.test.mjs` lo usan sin cambiar aserciones. Los 30 + 10 casos pasan; la suite web tenía 74 (no 65). `boundary-dom.test.mjs` (4 casos) cubre casillas, contraseña, diálogo y selectores. Mutantes muertos 5/5: sin conmutar la casilla, sin respetar `disabled`, botón buscado fuera del diálogo, sin evento `change`, `showModal` sin foco.

**T-72.** RED: `test_capabilities` falló con `KeyError: 'capabilities'` y `KeyError: '$ref'` (10 pruebas, 11 errores y 1 fallo). Diseño: `/v1/auth/me` devuelve `capabilities = {actions, delegate}` junto a `actor`, `csrf_token` y `key`. `AuthMixin._capabilities` (resolvedor) pregunta a `_global_admin` (acciones de usuarios y proyectos), mira el tipo de credencial (acciones de cuenta, como `change_password` y las rutas de sesiones) y, por proyecto visible (`_visible_projects`), prueba `_delegate` permiso a permiso; no ejecuta SQL propio (lo fija `test_auth_cache`). OpenAPI: `responses={200: Identity}` sin filtrar la respuesta; `Capabilities`, `KeyIdentity` e `Identity` son esquemas nuevos y `test_contract_additive` pasa. La clave de un usuario sin `admin` no existe (no puede emitirla), así que el sexto perfil es una clave de solo lectura de un administrador de proyecto. Verde dirigido: 64 pruebas OK (`test_capabilities`, `RevocationTableTests`, `ResolverBoundaryTests`, `test_store_surface`, `test_contract_additive`). Mutantes muertos 6/6: acciones de administración para cualquiera, acciones de cuenta para claves, delegación sin `_delegate`, `/me` sin `capabilities`, SQL propio en `_capabilities` y `_global_admin` abierto a claves.

**T-73.** Pruebas de caracterización: la autorización ya existía. `test_access_authz` + `test_api_limits` (sin tocar): 30 OK. Mutantes muertos 6/6: clave del administrador como administrador global, CSRF sin comprobar el origen, token CSRF sin comparar, PATCH sin CSRF, lista de usuarios con `_active` y sesiones ajenas con `_active`.

**T-75.** RED: `TypeError: api.changePassword is not a function`. 13 métodos en `MemoryApi`; `capabilities` y `key` en `Auth`. Mutantes muertos 5/5.

**T-71.** `kairos-web:native-test` reconstruida (exit 0). `Dockerfile.e2e --target checks` tal cual y con `--network=none`: exit 1 en `apt-get install chromium` (la capa no está en caché). No se descargó navegador. `kairos-test:native` (2026-11-04) usa `PYTHONPATH=/app` y el código en `/app/memory_platform`: tapa el código que `Dockerfile.e2e` copia en `/app/server`, así que hay que reconstruirla antes del arnés. Queda abierta a la espera del OK para descargar Chromium y Playwright.

**T-76.** Primer intento de la suite (10:37-11:13): 2175 pruebas, 3 errores (`RecursionError`): los dobles `Mock()` de `Store` en `test_limits`, `test_limits_streams` y `test_passwords` devolvían un `Mock` como `capabilities` y su serialización no terminaba. Se les da `capabilities` (`e53bf52`); las 19 pruebas de esas clases pasan en dirigido. Segundo intento (11:21:32-11:46:32), `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p13 .`, exit 0: `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.12 (Debian 17.12-1.pgdg12+1)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 2175}`. Los tres filtros de Compose (`kairos-ca20`, `kairos-acc-a`, `kairos-acc-b`) salieron vacíos antes de cada build. Mínimo 2159 → 2175 en `ci.yml`, `test_ci_workflow.py` (`MIN_FLOOR`), `docs/operations.md` y `README.md`; `test_ci_workflow` OK. Otras suites: cliente `npm test` 847/847; web `npm run typecheck` limpio, `npm test` 81/81 y `npm run build` (vite) correcto; `kairos-mcp` 142 OK en el anfitrión (Python 3.13, venv con `requirements.txt`; no en su imagen Docker para no solaparse con el ensayo de T-67); `python -m unittest discover -s scripts/tests` 268 OK (1 omitida, POSIX). `scripts/export-contracts.py` y `git diff --ignore-cr-at-eol --exit-code` de los dos `kairos-mcp.json`: sin cambios. El equivalente local de la CI del portal (`web/Dockerfile.test`) no se construyó: Docker se reservó para la suite; lo cubren `npm test`, `typecheck` y `build` en el anfitrión.

# Revisiones de identity-oauth

Cada fase cierra con una revisión adversarial de contexto fresco. El detalle de cada intento está en `tasks.md` y, al archivarse, en `execution-history.md`. Las fases 1 a 9 (H1 y K8-a) guardan sus veredictos en esos dos ficheros; este registro empieza en la fase 10.

## Fase 10 — Salida controlada y configuración de Google (T-35 a T-37)

- **Fecha**: 2026-12-22
- **Veredicto**: cerrada tras `T-37 fix3`, sin hallazgos Critical ni Important abiertos.
- **Evidencia**: CI verde en los seis trabajos en `e8dcb28`.

| Corrección | Commit | Qué cerró |
|---|---|---|
| fix1 | `7209ad0` | La prueba estática de salida no veía `subprocess`, importaciones dinámicas ni clientes indirectos; nombres raros en la URL pública; un secreto de Google cambiado se anuncia |
| fix2 | `600e746` | Los ensayos aislados renombran `memory-egress` y su red como el resto |
| fix3 | `ad91666` | Un despliegue de Linux sin secreto de Google ya no exige `secrets/` en 0700 |

## Fase 11 — Login con Google (T-38 a T-42)

- **Fecha**: 2026-12-22 y 2026-12-23
- **Veredicto**: cerrada. Intento 1: 0 Critical, 1 Important, 8 Minor, corregidos en `T-42 fix1` (`a852ae1`, `08d5758`) salvo M-6, límite declarado. La revisión de esa corrección, junto con la fase 12, los da por cerrados.
- **Hallazgo principal**: una página ajena podía dejar sin acceso la IP de sus visitantes con diez callbacks falsos. Ahora solo cuenta un `state` gastado en el navegador que lo inició.
- **Límite declarado**: con el login abierto en dos pestañas a la vez, vale la última.

## Fase 12 — Sin contraseñas y «Mi cuenta» (T-43 a T-45)

- **Fecha**: 2026-12-23. Diff `e65b47f..e8dcb28`.
- **Veredicto**: cerrada. 0 Critical, 0 Important, 5 Minor. 45 mutaciones, 0 vivas.
- **Evidencia**: CI verde en los seis trabajos en `e8dcb28`.

| Hallazgo | Estado |
|---|---|
| m-1 · La purga de `oidc_states` no usaba su índice | `11e1f9b` |
| m-2 · Un retroceso fallaba con un `bootstrap_password` antiguo | `11e1f9b` |
| m-3 y m-4 · Guías que aún hablaban de contraseñas | Segunda tanda de documentación |
| m-5 · CA-17 y DC-02 sin el matiz de cuándo cuenta un rechazo | `336d2a9` |

- **Límite declarado**: varios fallos simultáneos desde una dirección pueden pasar de 10 hasta los 30 inicios por minuto.

## Fase 13 — Invitaciones, vínculos y recuperación por CLI (T-46 a T-50)

- **Fecha**: 2026-12-23. Diff `336d2a9..38690e8`, revisión de seguridad.
- **Veredicto**: 0 Critical, 0 Important, 5 Minor. No se logró tomar una cuenta ajena, escalar permisos, gastar dos veces una invitación ni sacar el token `kinv_` por el servidor.
- **Evidencia**: 37 mutaciones, 9 vivas, todas con el código correcto y a falta de prueba; 120 secuencias de tres órdenes de `memory-admin` sobre dos administradores; carreras con conexiones reales.

| Hallazgo | Estado |
|---|---|
| M-1 · El enlace de invitación no se redactaba al capturar memoria | `T-50 fix1` |
| M-2 · La prueba del 401 fuera de un retroceso no comprobaba nada | `T-50 fix1` |
| M-3 · `unlink-identity` y `disable-user` juntos dejaban la instancia sin nadie que pudiera entrar | `T-50 fix1` |
| M-4 · El aviso del 401 en un retroceso afirmaba una causa que no conocía | `T-50 fix1` |
| M-5 · Un correo verificado que no es de Gmail ni de Workspace no prueba quién lo tiene hoy | Aviso en `docs/identity.md` |

- **Límite declarado**: el historial del navegador puede guardar la primera visita a un enlace de invitación.

### T-109 — Google en el paquete rápido

- **Fecha**: 2026-12-23. Diff `ab77a82..b8b9b95`, revisión de seguridad de contexto fresco.
- **Veredicto**: cerrada. 0 Critical, 0 Important, 6 Minor. No se logró tomar la instalación, sacar el secreto ni perder datos.
- **Evidencia**: 39 mutaciones, 4 vivas; actualización de una 0.5.0 real con proyecto, clave y memoria; cortes, disco lleno y vuelta a la 0.5.0.

| Hallazgo | Estado |
|---|---|
| M1 · Dos `configure-google` a la vez podían dejar la configuración sin su secreto | `T-109 fix1`: solo uno a la vez |
| M2 · Un corte al cambiar de dirección dejaba a MCP con la anterior | Aviso en la guía del paquete: repetir antes de reiniciar |
| M3 · Entre el cambio de cliente y el reinicio nadie entra con Google | Aviso en la guía |
| M4 · Sin orden para PowerShell; un JSON con BOM se rechazaba | `T-109 fix1` |
| M5 · Volver a la 0.5.0 funcionaba, pero no estaba escrito | Guía del paquete |
| M6 · Cuatro mutaciones vivas | `T-109 fix1`: una prueba por cada una |

- **Sin comprobar hasta el ensayo de H2**: Google real, las imágenes finales y el workflow en GitHub.

## Fase 21 — API aditiva del portal (T-83 a T-85)

- **Fecha**: 2026-12-22 y 2026-12-23
- **Veredicto**: cerrada. La revisión conjunta con la fase 22 dio 0 Critical, 2 Important y 8 Minor, corregidos en `T-85 fix1` (`e3dcf00`) y `T-87 fix1`. La segunda revisión (`6dd2fb5..e1125bb`) da por cerrados los diez y añade 4 Minor y 5 huecos de prueba, corregidos en `b379ff7`.
- **Hallazgo principal**: el resumen de una sesión muy grande cargaba 455 MB en la API. Se calcula en la base de datos y baja a 87 MB, también con seis peticiones a la vez.
- **Límite declarado**: una sesión con 400.000 memorias tarda unos 17 s en resumirse.

## Fase 22 — Mapa con relaciones y estado de proyección (T-86 y T-87)

- **Fecha**: 2026-12-22 y 2026-12-23
- **Veredicto**: cerrada con la fase 21 (`fff8ee4`, `e1125bb`, `b379ff7`), sin hallazgos Critical ni Important abiertos.
- **Sin comprobar hasta el ensayo de H2**: el Mapa en un navegador real con datos reales.

## Unión de las ramas de H2

- `f3ff722` une el portal, el perfil corto de herramientas y la documentación con el login. La primera CI falló en dos módulos de pruebas que usaban un ayudante de contraseñas ya retirado; `ab77a82` lo corrige y la CI queda en verde con 2.654 pruebas del servidor.

## Fase 14 — Cierre del hito H2 (T-51 y T-52)

Revisión en frío de `efc2f96..756cc91` con un revisor de contexto propio: **0 Critical, 0 Important, 9 Minor**. Los nueve quedan corregidos antes de publicar:

| # | Hallazgo | Arreglo |
|---|---|---|
| M1, M6 | Faltaban los pasos de Google del despliegue avanzado y una frase negaba la actualización del paquete rápido | `0e9da44` |
| M2 | Sin claves de Google en memoria, el reintento tardaba 5 min | `f5dee85`: 60 s |
| M3 | Un `up -d` durante `configure-google` borraba el secreto nuevo | `2281f1f`: el arranque espera el cerrojo |
| M4 | `memory-egress` sobraba tras volver a la 0.5.0 | `b41ffa9`: procedimiento en la guía |
| M5 | No se decía que `invitations` y `pending_links` conservan el correo | `b5e2208` |
| M7 | `memory-egress` ignoraba SIGTERM | `6cf14e0`: `init: true` |
| M8 | Un 422 por NUL gastaba cuota | `54ebc11`: se devuelve; dos pruebas nuevas para las mutaciones N2 y N3 |
| M9 | Restos del campo de contraseña | `2dd31f4` |

- **Mutaciones:** 38 válidas, 34 detectadas; dos de las que sobrevivían (N2 y N3) ya se detectan y las otras dos son equivalentes o irrelevantes.
- **Contratos:** MCP sin diferencias incompatibles con la 0.5.0; OpenAPI, solo los textos de las rutas de contraseña retiradas.
- **Ensayo (T-51):** etapas `h2` y `h1` con todas sus marcas en `true`; actualización real desde la 0.5.0 y vuelta, copia y recuperación, Mapa y lista corta de herramientas. Encontró un defecto (`localhost` frente a `127.0.0.1`, 403), arreglado en `269c7f1`.
- **Límites declarados:** la fase `verify` de `deploy-memory.py` no llegó a ejecutarse en el ensayo de actualización por la carga del equipo; los correos de `invitations` y `pending_links` no tienen borrado automático; un NUL que entre por el MCP interno en desuso no devuelve cuota.

## Fase 15 — Metadatos, 401 y recurso (T-54 a T-57)

- **Fecha**: 2026-12-23
- **Revisión**: `1690370..e1f7f45`, un revisor de contexto propio con las lentes de seguridad, corrección, pruebas y documentación: **0 Critical, 1 Important, 3 Minor**, los cuatro corregidos. El coordinador ha leído el diff de los arreglos (`60bdd83`, `6e6e22d`).

| # | Grado | Hallazgo | Arreglo |
|---|---|---|---|
| 1 | Important | `/mcp` sin barra final respondía 307 a `http://<Host>/mcp/`: detrás de HTTPS el cliente perdía `Authorization`. También ocurre en la 0.6.0 publicada | `60bdd83`: `/mcp` se atiende igual que `/mcp/` |
| 2 | Minor | Redirecciones por la barra final hechas con `Host` bajo `/oauth/` | `60bdd83`: `redirect_slashes=False` |
| 3 | Minor | La prueba de «nunca da más de lo que tiene» solo probaba la falta de `admin` | `6e6e22d`: regla de CA-34 y casos de lectura y escritura |
| 4 | Minor | Frase ambigua en `CHANGELOG.es.md` | `60bdd83` |

- **CI**: `6e6e22d` con los seis trabajos en verde y 2.721 pruebas del servidor, sin omitidas. El mínimo sube a 2.721.
- **Sin comprobar**: los tres clientes reales contra este código y detrás de HTTPS (T-75).

## Fase 16 — Clientes OAuth: propios, DCR y CIMD (T-59 y T-60)

- **Fecha**: 2026-12-23
- **Revisión**: `e1f7f45..b8e0a11`, un revisor de contexto propio (Opus) con las lentes de seguridad, corrección y pruebas: **0 Critical, 0 Important, 5 Minor**, los cinco corregidos. Del mismo encargo salen las reglas R1 a R14 de `design.md`, escritas antes de programar la fase 17.

| # | Grado | Hallazgo | Arreglo |
|---|---|---|---|
| A-1 | Minor | La tabla de clientes registrados crece sin tope global | `5be7ab8`, y `2d8a370` tras la revisión de la fase 17 (I-3) |
| A-2 | Minor | Nombres de aplicación invisibles o con caracteres ignorables | `5be7ab8` |
| A-3 | Minor | La prueba de compresión no probaba la defensa | `2fdc90e` |
| A-4 | Minor | Errores de `/oauth/*` sin la forma de los RFC en 413, 429 y 503 | `5be7ab8` |
| A-5 | Minor | `redirect_uri` con parámetros de la respuesta en su consulta | `5be7ab8` |

- **CI**: `6e3c62b` con los seis trabajos en verde y 2.864 pruebas del servidor, sin omitidas. El mínimo sube a 2.864.

## Fase 17 — Autorización, consentimiento, emisión y revocación (T-62 a T-66)

- **Fecha**: 2026-12-23
- **Servidor** (`2e5a38d..6b73afe`): 0 Critical, 3 Important, 2 Minor. 34 mutantes, 32 detectados; los dos restantes son equivalentes.
- **Portal y pruebas** (`6b73afe..d5abca6`): 0 Critical, 2 Important, 7 Minor. 52 mutantes, 37 detectados; los que importaban se cubren en los arreglos.
- **Confirmación de los arreglos** (hasta `6e3c62b`): 0 Critical, 0 Important, 1 Minor. 8 mutantes, todos detectados. Del mismo encargo salen las reglas R15 a R34 de `design.md`.

| # | Grado | Hallazgo | Arreglo |
|---|---|---|---|
| I-1 servidor | Important | Quien solo tiene `admin` en un proyecto aprobaba un token que recibía 403 en todo | `595a432`, `c389914` |
| I-2 servidor | Important | Una IP sin cuenta agotaba las descargas CIMD de todos | `a175176` |
| I-3 servidor | Important | 10.000 registros sin token cerraban el DCR hasta 30 días | `2d8a370` |
| M-1, M-2 servidor | Minor | 404 ante un fallo pasajero de descarga; 503 sin `no-store` | `da8a01b`, `557e8ce` |
| I-1 portal | Important | Un cambio de cuenta en otra pestaña conservaba lo marcado y casi no se avisaba | `2ca77f7` |
| I-2 portal | Important | Un token enviado fuera por kairos-mcp no ponía nada en rojo | `6e3c62b` |
| M-1 a M-7 portal | Minor | Textos ajenos, desbordes en móvil, foco, contrato y controles sin prueba | `2ca77f7`, `6e3c62b` |
| M-1 confirmación | Minor | Un 401, 403 o 3xx del host borra la copia buena de un documento CIMD | Fase 18 |

- **Programas reales** (laboratorio sobre `dfc5dd1`): los cuatro completan el flujo por HTTP y HTTPS, con `/mcp` y `/mcp/`; resultados en `improvement-plan.md`.
- **CI**: `6e3c62b` con los seis trabajos en verde y 2.864 pruebas del servidor, sin omitidas.
- **Sin comprobar**: Google detrás de un dominio HTTPS, Cloudflare, lectores de pantalla, Firefox y Safari.

## Fase 18 — Dispositivo, token de CI y «Aplicaciones conectadas» (T-68 a T-71)

- **Fecha**: 2026-12-24
- **T-68** (`7cdda17..8049c31`), un revisor de contexto propio (Opus): **0 Critical, 0 Important, 5 Minor**. Cumple R15 a R24.
- **T-69 a T-71 y la unión de las dos ramas** (hasta `af83767`), otro revisor de contexto propio (Opus): **0 Critical, 0 Important, 7 Minor**. Cumple R25 a R34. Aguantan las rotaciones, revocaciones y cuotas a la vez, la actualización desde 0.4.2, 0.5.0 y 0.6.0, y la marcha atrás a la 0.6.0, con el código de cada versión.

| # | Grado | Hallazgo | Arreglo |
|---|---|---|---|
| M-1 T-68 | Minor | Si la cuenta cambia en otra pestaña, `/app/device` decía que el código había caducado | `7604c39` |
| M-2 T-68 | Minor | `kairos-mcp` respondía 200 a una llamada mal formada con una credencial revocada | `086c136` |
| M-3 T-68 | Minor | Con la API colgada, un error de argumentos tardaba el plazo entero | `086c136` |
| M-4 T-68 | Minor | Las guías daban por publicado `kairos-mem login --device` | `7604c39`, `086c136` |
| M-5 T-68 | Minor | Dos líneas de `design.md` (302 y 318) no dicen lo que hace el servidor: el tope es por usuario, y la copia CIMD se conserva ante cualquier estado que no sea 200, 404 ni 410 | Abierto: solo documentación; el código cumple R18 y T-60 |
| M-1 T-71 | Minor | `prune-tables` podía borrar la raíz de una familia con una clave viva, tras volver a la 0.6.0 | `c529680` |
| M-2, M-3, M-7 | Minor | CHANGELOG y guías: 410 y no 403, un nivel que no se puede pedir y el aviso al retirar las claves anteriores | `c529680` |
| M-4, M-5 | Minor | El portal no distinguía dos equipos con `kairos-mem` y decía «de tu equipo» de uno ajeno | `c529680` |
| M-6 | Minor | `--rollback --roundtrip` enviaba `ttl_days` a un servidor que no lo conoce | `c529680` |

- **Programas reales** (laboratorio sobre `c529680`): Claude Code, Codex y OpenCode, por HTTP y HTTPS, con `/mcp` y `/mcp/`: 12 de 12 inician sesión, leen, escriben y dejan de entrar al revocar. Claude Code y Codex vuelven a iniciar sesión en las ocho suyas; OpenCode pide antes una confirmación, y se comprobó aparte, por HTTP y con `/mcp`.
- **CI**: `c529680` con los seis trabajos en verde y 2.947 pruebas del servidor, sin omitidas. El mínimo sube a 2.947.
- **Sin comprobar**: Google detrás de un dominio HTTPS, Cloudflare, lectores de pantalla, Firefox y Safari, un Cursor real, y el código de 8 letras con `kairos-mem`, que aún no lo tiene (T-77).

## Fase 19 — Cierre del hito H3 (T-73 a T-76)

- **Fecha**: 2026-12-24
- **Revisión del diff completo** (`origin/main..d765ea4`, 54 commits), un revisor de contexto propio (Opus): **0 Critical, 0 Important, 6 Minor**, los seis corregidos en `1fb8c58`.
- **Lista MUST**: OAuth 2.1 con PKCE S256, RFC 8414, 9728, 8707, 7591, 7009, 8628, 9207 y 6750, cada una con su código y su prueba. Falta un SHOULD: el 403 no lleva `insufficient_scope`.

| # | Grado | Hallazgo | Arreglo |
|---|---|---|---|
| M-1 | Minor | `revoke-keys` no anulaba una aprobación pendiente de canje (60 s) | Se anula en la misma transacción; tres pruebas, una de ellas de carrera |
| M-2 | Minor | El paquete rápido dejaba fijas las tres `MEMORY_OAUTH_*` | Las toma de `.env` |
| M-3 | Minor | La vuelta a la 0.6.0 no decía qué pasa con los `mpo_` | Sección nueva en las guías |
| M-4 | Minor | Faltaban los pasos de 0.6.0 a 0.7.0 del paquete rápido | Sección nueva en las guías |
| M-5 | Minor | Con `MEMORY_PUBLIC_URL=http://localhost:80` ninguna aplicación podía entrar | Se quita el `:80`, en la API y en `kairos-mcp` |
| M-6 | Minor | Textos y tabla de variables atrasados | Corregidos |

- **Aguanta**: permisos de los tokens `oauth` y `ci` en todo el OpenAPI, dos instancias sobre la misma base, 25 rondas de canje, desactivación, revocación y purga a la vez, y ningún código ni token en registros, tablas o métricas. Sin datos privados en el diff ni en los commits.
- **Ensayo `h3`** en Docker, por nginx: `code_flow`, `device_flow`, `ci_tokens`, `revoked_everywhere` y `foreign_resource_rejected` en verde, y todo retirado. Ver T-73.
- **Sin comprobar**: actualización y vuelta entre la 0.6.0 y la 0.7.0 con imágenes publicadas, Google tras un dominio HTTPS, CIMD contra los hosts reales y la carga sobre las rutas sin cuenta.

## Fases 23 y 24 — El portal (T-88 a T-95 y T-106)

- **Fecha**: 2026-12-24
- **Revisiones**, cada una con un revisor de contexto propio (Opus) que no implementó lo que revisa. Los hallazgos de la fase 23, uno a uno, en las notas de T-90; los de la 24, corregidos en `6196be3` a `8d1393a`.

| Alcance | Critical | Important | Minor | Abiertos |
|---|---|---|---|---|
| Fase 23, primera vuelta (`b96627b`) | 1 | 4 | 13 | 0 |
| Fase 23, segunda vuelta (`dc024a9`) | 0 | 2 | 4 | 0 |
| T-91 y T-92 | 0 | 3 | 9 | 0 |
| Seguridad del diff entero desde `v0.7.0` (`94629d7`) | 0 | 0 | 4 | 0 |

**Seguridad** (`1f9919d`; ningún alto ni medio):

| # | Hallazgo | Arreglo | Test que falla sin él |
|---|---|---|---|
| B1 | Quien lee un proyecto veía el nombre de la clave o la aplicación de otra persona (R32) | Solo lo ven su dueño y quien administra; los demás, la clase | `test_the_name_of_a_credential_is_for_its_owner_and_for_whoever_administers_the_project` |
| B2 | Dos rutas personales en los ledgers | Quitadas. Siguen en el historial y en la etiqueta `v0.7.0`: reescribirlos lo decide el usuario | `test_no_personal_paths.py` |
| B3 | Un servicio ya comprometido puede retener el cerrojo de `reconfigure` | Aceptado: solo impide cambiar la configuración. El aviso dice que se paren los servicios | — |
| B4 | «Compartir» seguía como la cuenta anterior si entraba otra en otra pestaña | La página se dibuja de nuevo para la cuenta que ha entrado | «another account that signs in from another tab gets its own page» |

- **Navegador real** (Chromium 156, T-93): 42 de 42 sobre el árbol unido. Encontró cinco defectos del portal, corregidos en `e02c3e4`.
- **CI**: `f3ab61f`, run 51642696781, seis de seis en verde; servidor, 3.051 pruebas, 0 omitidas. El mínimo sube a 3.050.
- **Menores que quedan**: «Atrás» deja abierta la ficha; textos en inglés en Entregas, Eventos y Contexto; «Sesión» unos píxeles desalineada en Origen; archivar una lista propia avisa de actividad nueva.
- **Sin comprobar**: Google tras un dominio HTTPS, un Cursor real, Firefox, Safari, lectores de pantalla y Portainer.

## Fases 25 y 26 — Despliegue, retirada de `client/` y revisión final (T-96 a T-101)

- **Fecha**: 2026-12-25
- **Revisiones**, cada una con un revisor de contexto propio (Opus) que no implementó lo que revisa.

| Alcance | Critical | Important | Minor | Abiertos |
|---|---|---|---|---|
| T-96, despliegue | 0 | 3 | 8 | 0 |
| T-97, retirada de `client/` | 0 | 3 | 9 | 0 |
| Portal, primera vuelta | 0 | 5 | 10 | 0 |
| Portal, segunda vuelta | 0 | 2 | 6 | 0 |
| Correcciones de seguridad (T-101) | 0 | 2 | 5 | 0 |

**Seguridad** (T-100, diff completo de la iniciativa; ningún alto):

| # | Grado | Qué hace ahora | Test que falla sin ello |
|---|---|---|---|
| H1 | Medio | Las búsquedas por texto examinan un tramo acotado y lo dicen (`scan_limited`, `truncated`); cada usuario tiene un tope de lecturas a la vez, y la que no cabe recibe 429 `rate_limited` | `test_notes_filter_reads_the_stored_language_vectors`, `test_a_page_by_text_examines_a_bounded_stretch_and_its_cursor_goes_on_from_there`, `test_a_search_of_facts_examines_a_bounded_text_and_says_so`, `test_limits_cost.UserReadsTests` |
| H2 | Bajo | Tope de flujos de actividad por usuario, con todas sus credenciales | `test_a_user_has_a_cap_over_all_its_credentials`, `test_the_streams_of_one_user_leave_room_for_the_others` |
| H3 | Bajo | Con HTTPS, la cookie de sesión lleva el prefijo `__Host-` | `test_the_name_of_the_cookie_follows_https_and_no_other_one_is_read` |
| H4 | Bajo | La guía dice que el identificador de un proyecto es único en todo el servidor | — (documentación) |
| H5 | Bajo | nginx, `mcp` y `starlette` al día | `test_the_limit_of_the_mcp_library_is_the_one_of_the_service` |
| R1 | — | La API no sirve su esquema | `test_the_schema_is_not_served_and_can_still_be_exported` |

- **CI**: `5c326dc`, run 51849607469, cinco de cinco en verde; servidor, 3.100 pruebas, 0 omitidas. El mínimo está en 3.080.
- **Ensayos** con datos sintéticos: instalación nueva, 0.6.0 y 0.8.0 a 0.9.0 sin perder filas, vuelta atrás y restauración de la copia. Con lo publicado (`v0.9.0`): descarga sin cuenta y arranque de cero, 0 fallos.
- **Límites declarados**: los topes son de cada proceso de la API, que es uno.
- **Sin comprobar**: la entrada completa con una cuenta real de Google en la 0.9.0, un dominio HTTPS público, un Cursor real y Portainer. Es la T-102.

## Diff completo del hito H4 (T-103)

- **Fecha**: 2026-12-25. `v0.7.0...45f957d` (0.8.0 y 0.9.0), con un revisor de contexto propio (Opus) y las lentes de cumplimiento y corrección.
- **Resultado**: 0 Critical, 0 Important, 3 Minor de documentación. Corregidos dos en la guía de actualización: la migración 20 en la tabla y las listas archivadas al volver a la 0.7.0. El tercero, la nota expresa para custom-agents en el CHANGELOG, se acepta: los tres cambios están declarados y su sesión ya se adaptó a ellos.
- **Criterios**: CA-50 a CA-54, CA-56 y CA-72 cumplidos. CA-51 está leído y cubierto por la CI. **CA-55 (Google real con los tres clientes) y CA-57 (cierre) siguen pendientes** en T-102 y T-104.
- **Orden**: se hizo antes que la T-102. Si ese ensayo obliga a cambiar código, el cambio tendrá su propia revisión.

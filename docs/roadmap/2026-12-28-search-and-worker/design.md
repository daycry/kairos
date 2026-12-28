# Buscar mejor en el portal y tener antes lo nuevo — diseño

| | |
|---|---|
| **Estado** | completado |
| **Fecha** | 2026-12-28 |
| **Plan** | [`improvement-plan.md`](./improvement-plan.md) |

Este documento manda sobre el plan donde digan cosas distintas. `mp/` es `server/memory_platform/`.

**Decisiones del usuario (2026-12-28):** los documentos quedan fuera al filtrar por fechas, con aviso, y los dos carriles vienen encendidos.

## Qué gana `POST /v1/search`

| Campo de la petición | Tipo | Sin él |
|---|---|---|
| `occurred_from`, `occurred_to` | Fecha con zona horaria. Los dos extremos entran | No se filtra |
| `highlight` | `true` o `false` | La respuesta es la de hoy, sin ningún campo nuevo |

- Una fecha sin zona, o `occurred_from` posterior a `occurred_to`, da 422.
- `POST /v1/graph` usa el mismo modelo y **no atiende** a los tres. Lo dice su descripción, como ya pasa con `include_archived`.
- `POST /v1/context` y las herramientas MCP no los tienen.
- `features.search_dates` y `features.search_highlight` de `/v1/auth/me` dicen que el servidor los admite.

Con `highlight: true`, cada resultado puede traer:

| Campo del resultado | Qué es |
|---|---|
| `occurred_at` | La fecha de la memoria. Un documento no la tiene |
| `highlight.title` | El título en trozos: `[{"text": "Lote de "}, {"text": "facturas", "match": true}]` |
| `highlight.text` | Lo mismo con el texto alrededor de la coincidencia, unos 300 caracteres |
| `highlight.before`, `highlight.after` | `true` si hay más texto por delante o por detrás |

**Trozos y no posiciones** (cambia D-03 del plan). Python cuenta caracteres y el navegador cuenta unidades UTF-16: con un emoji delante, una posición marcaría otra cosa. Los trozos, unidos, dan el texto tal como está guardado.

## Cómo se filtra por fechas

Una función, `within(alias, between)`, junto a `unarchived` en `mp/store_common.py`, da la condición sobre `occurred_at`. La usan todas las lecturas de una búsqueda:

| Ruta | Dónde |
|---|---|
| Texto y títulos parecidos | `search_items`, `trigram_items` |
| Vector de la memoria y de sus fragmentos, exacta y con índice | `current_resource`, que comparten `rank_ann`, `rank_exact`, `rank_chunks_ann` y `chunk_exact_rows` |
| Si hay algo indexado, y qué falta por fragmentar | `has_vectors` y el sondeo de `search_vectors` |
| La lectura final de lo elegido | `_vector_candidates` |
| Hechos | `search_native_facts` |

- **Los valores van escritos en la consulta**, no como parámetros. Salen de `datetime.isoformat()` de una fecha ya validada, así que solo llevan cifras y `-:T+.`. Con parámetros habría que mover los de ocho consultas con orden propio, y un orden cambiado no siempre falla.
- **Los documentos no se consultan** con fechas. La capa responde `{"status": "off", "count": 0, "reason": "no_dates"}`. No cuenta como respuesta parcial: es lo que se ha pedido.
- **La abstención** sigue funcionando: una capa con `no_dates` cuenta como completa, porque no hay nada suyo que buscar.
- **El plazo estrecho.** El índice vectorial recorre un máximo de filas y puede quedarse corto. Ya hay una segunda pasada exacta cuando faltan resultados; las fechas entran también en ella.

## Cómo se elige el trozo y qué se marca

`mp/highlight.py` trabaja solo con los resultados finales, sobre el texto que la búsqueda ya ha leído. No guarda nada.

1. **Palabras de la consulta**, 64 como mucho. Se quitan las vacías («de», «la») si queda alguna otra.
2. **Candidatas en el texto:** palabras que empiezan como la raíz de una de ellas, sin distinguir mayúsculas ni acentos.
3. **Confirmación:** PostgreSQL da la raíz de las candidatas con los mismos diccionarios de la búsqueda (`spanish_stem` y `english_stem`). Se marca si coincide la palabra o la raíz. Así «casa» no marca «castillo».
4. **Ventana:** la que reúne más palabras distintas de la consulta; a igualdad, la primera.

- Se mira el texto hasta 100.000 caracteres, el máximo de una memoria. Un documento puede ser más largo: se miran los primeros 100.000.
- Un resultado que sale solo por significado trae el fragmento que respondió, sin marcas.
- Un hecho marca sobre su cita.
- El marcado tiene 500 ms, y buscar las palabras, el 60 % de ellos. Los resultados a los que no llega salen sin él: siempre los últimos. Nunca hace fallar una búsqueda.
- Hay dos marcados a la vez como mucho en cada proceso. Con la base de datos muy lenta, una búsqueda con `highlight` puede tardar hasta 1 segundo más.
- Entre todos los resultados se mira 1.000.000 de caracteres. Los textos cortos se miran enteros, y los largos se reparten el resto.

## Cómo se reparten los trabajos

| Carril | Coge |
|---|---|
| `extract` | Las extracciones |
| `index` | Todo lo demás: embeddings y los destinos retirados, que se cierran como hoy |

- `claim(store, worker_id, lease_seconds, lane=None)` es una función del módulo `mp/store_jobs.py`. `claim_job` la llama sin carril, así que su firma y lo que hace no cambian.
- Dentro del carril, el orden es el de hoy.
- **Dos `Worker` en el mismo proceso**, uno por carril, con identificadores distintos. Comparten el almacén y los proveedores. Cada uno lleva su cuenta de fallos y su espera.
- **Un solo latido.** Un objeto común guarda el plazo de cada carril y escribe el menor en `/tmp/kairos-worker-heartbeat`. Un carril parado deja de mover el suyo, y el fichero caduca. El `healthcheck` del Compose no cambia.
- **Si un carril termina con un error que no esperaba**, el proceso entero para y Docker lo levanta. Nunca queda uno solo trabajando sin que se note.
- **Al parar**, los dos reciben el aviso a la vez y tienen 35 segundos. Lo que no acaba se suelta: vuelve a la cola cuando caduca su turno, y gasta un intento. Así el proceso cierra sus conexiones y sale bien antes de los 45 segundos en que Docker lo mata. El límite sirve también cuando un carril falla: el otro no retiene el proceso. Con un solo carril no se aplica.
- **Con la base caída**, cada carril registra sus propios avisos, con su `lane`.
- **`MEMORY_WORKER_LANES`**: `2` por defecto. Con `1` hay un único `Worker` sin carril, como en la 0.12.1. Cualquier otro valor impide arrancar y nombra la variable.
- Los registros de los trabajos ganan `lane`. Las métricas no cambian de nombre ni de etiquetas.

**Extracción e indexación de la misma memoria a la vez.** Ya puede pasar hoy con dos contenedores. Aquí será lo normal, así que se prueba en PostgreSQL con muchas repeticiones.

**Sin índice nuevo ni migración.** Con 10.000 extracciones por delante, la consulta tarda 3,5 ms en la base, por debajo de los 10 ms que se pusieron como límite. Con un índice serían 0,2 ms: no compensa parar los servicios para migrar.

## «Ver más» y la elección de proyectos

- La primera petición pide 20. «Ver más» repite la misma con `limit: 100` y añade los que no estaban, en su orden. Lo que ya se veía no se mueve.
- La petición de «Ver más» es la de los resultados que hay en pantalla, no la de un formulario que se ha cambiado después.
- El día elegido se convierte en hora local: desde las 00:00:00 del primero hasta el final del último.
- `web/src/project-scope.ts` guarda la elección en memoria, no en el navegador: desaparece al recargar o al cambiar de cuenta. Marca de entrada los 20 proyectos con actividad más reciente en los últimos 90 días, según `/v1/overview`. La primera búsqueda y el primer Mapa la esperan, 1,5 segundos como mucho. Sin ella van los 20 primeros de la lista, y una respuesta tardía ya no los cambia: la página dice siempre dónde se ha buscado.

## Qué queda como límite

- Un documento muy largo sigue reteniendo su carril.
- **Lo que cuesta `highlight`: unos 31 ms por búsqueda** de 20 resultados. Con el paquete completo son 707 → 742 ms de mediana (+5 %), y el p95 no sube (134 pares). El equipo iba lento: en uno rápido, los mismos 31 ms son un porcentaje mayor. Solo con la capa de texto fue un +17 %. Lo paga quien lo pide: el portal.
- El carril sin trabajo recorre cada segundo la cola del otro. Con 100.000 trabajos esperando son 59 ms, un 6 % de un núcleo. No retrasa a nadie.
- La actividad de 90 días cuesta en el servidor alrededor de 1 segundo con 60 proyectos muy activos. Se pide una vez por página, y solo con más de 20 proyectos. Si no llega a tiempo, van los 20 primeros.
- Con un solo Ollama para las dos cosas, trabajar a la vez puede alargar cada una.
- En un mismo texto se miran 500 palabras parecidas por cada una de la consulta, y 2.000 en total. Una coincidencia posterior no se marca.
- Quien pide `highlight` sin parar puede ocupar los dos turnos del marcado: las búsquedas de los demás salen entonces sin marcas, hasta 1 segundo más tarde.
- Con `highlight`, los textos de los candidatos se guardan hasta el final de la búsqueda. En el peor caso, unos 120 MB (calculado).
- Un plazo sin ninguna memoria recorre los vectores de los proyectos pedidos para saberlo. Lo corta el plazo de la base, 15 segundos.
- «Ver más» puede enseñar, entre los nuevos, alguno que en una búsqueda de 100 habría salido más arriba.

[English](EMBEDDINGS.md) · **Español**

# Selección del modelo local

Para el paquete de instalación rápida se eligió **Multilingual E5 Small** cuantizado en ONNX. En la prueba local con CPU y dos hilos, E5 encontró una fuente válida en primera posición en una consulta menos que Nomic. Los tres modelos recuperaron la fuente entre las primeras cinco en todas las consultas positivas. Los pesos y el tokenizador de E5 suman 135 MB y cada vector tiene 384 componentes.

| Modelo | Dimensiones | Primero | Entre 5 | MRR | AUC | Indexación | Consulta mediana | p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [E5 Small](https://huggingface.co/intfloat/multilingual-e5-small) | 384 | 70/72 | 72/72 | 0,9861 | 0,9421 | 26,20 s | 17,26 ms | 74,52 ms |
| [Nomic Embed Text v2 MoE](https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe-GGUF) | 768 | 71/72 | 72/72 | 0,9931 | 0,9427 | 382,40 s | 193,50 ms | 310,96 ms |
| [Qwen3 Embedding 0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF) | 1024 | 67/72 | 72/72 | 0,9653 | 0,9520 | 1137,24 s | 1607,28 ms | 4953,14 ms |

En esta prueba E5 indexa y responde mucho más rápido que los otros dos, con una ordenación cercana a la de Nomic.

## Método y alcance

Prueba del 16 de diciembre de 2026 con el conjunto sintético `server/memory_platform/tests/retrieval_eval/dataset-v1*.jsonl`. Se dividieron 72 registros en 217 fragmentos de hasta 750 caracteres con solapamiento de 110. Para cada consulta, se ordenaron los registros por la similitud coseno máxima de sus fragmentos. MRR promedia el inverso de la posición del primer resultado válido. AUC compara las puntuaciones máximas de las 72 preguntas con respuesta y las 24 sin ella. La latencia corresponde a generar el vector de consulta, con el modelo ya en memoria.

La medición se limita al ranking semántico. La búsqueda híbrida, los permisos, el umbral de abstención y el tiempo total de respuesta del servidor requieren otras pruebas. Los tiempos orientan la elección en este equipo Windows con carga variable durante la construcción de Docker. El motor y la cuantización difieren entre modelos.

## Repetición

Desde la raíz, ejecuta `python packaging/standalone/compare.py e5` con los pesos descargados por el empaquetador y las dependencias de `requirements-inference.txt` en el entorno de Python. Para las alternativas usa el argumento `nomic` o `qwen` con llama.cpp para CPU en `.cache/kairos-models/cpu/llama-server.exe` y los siguientes ficheros en `.cache/kairos-models/`. El script guarda los agregados en ese directorio. Las sumas SHA-256 de los dos ficheros de E5 figuran en `bundle.py`.

| Fichero | SHA-256 |
|---|---|
| nomic.gguf | `06e7a7e594a26985523c18383aba4aad39fe6e14f08ffc6ab5b554e1ccdc3cff` |
| qwen.gguf | `06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439` |

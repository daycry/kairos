**English** · [Español](EMBEDDINGS.es.md)

# Choice of the local model

The quick install package uses **Multilingual E5 Small**, quantized in ONNX. In the local test, on CPU with two threads, E5 put a valid source first in one query fewer than Nomic. The three models found the source among the first five in every positive query. The weights and the tokenizer of E5 take 135 MB, and each vector has 384 components.

| Model | Dimensions | First | In the first 5 | MRR | AUC | Indexing | Median query | p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [E5 Small](https://huggingface.co/intfloat/multilingual-e5-small) | 384 | 70/72 | 72/72 | 0.9861 | 0.9421 | 26.20 s | 17.26 ms | 74.52 ms |
| [Nomic Embed Text v2 MoE](https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe-GGUF) | 768 | 71/72 | 72/72 | 0.9931 | 0.9427 | 382.40 s | 193.50 ms | 310.96 ms |
| [Qwen3 Embedding 0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF) | 1024 | 67/72 | 72/72 | 0.9653 | 0.9520 | 1137.24 s | 1607.28 ms | 4953.14 ms |

In this test E5 indexes and answers much faster than the other two, with a ranking close to Nomic.

## Method and scope

Test of 16 December 2026 with the synthetic set `server/memory_platform/tests/retrieval_eval/dataset-v1*.jsonl`. Its 72 records were split into 217 fragments of up to 750 characters, with an overlap of 110. For each query, the records were ordered by the highest cosine similarity of their fragments. MRR averages the inverse of the position of the first valid result. AUC compares the highest scores of the 72 questions with an answer and the 24 without one. The latency is the time to produce the vector of the query, with the model already in memory.

The measurement covers only the semantic ranking. Hybrid search, permissions, the abstention threshold and the total response time of the server need other tests. The times guided the choice on this Windows machine, whose load varied while Docker was building. The engine and the quantization differ between models.

## Repeat the test

From the root, run `python packaging/standalone/compare.py e5`, with the weights that the bundler downloads and the dependencies of `requirements-inference.txt` in your Python environment. For the alternatives, use the argument `nomic` or `qwen`, with llama.cpp for CPU in `.cache/kairos-models/cpu/llama-server.exe` and the following files in `.cache/kairos-models/`. The script saves the totals in that directory. The SHA-256 sums of the two E5 files are in `bundle.py`.

| File | SHA-256 |
|---|---|
| nomic.gguf | `06e7a7e594a26985523c18383aba4aad39fe6e14f08ffc6ab5b554e1ccdc3cff` |
| qwen.gguf | `06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439` |

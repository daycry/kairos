**English** · [Español](cli-parser-research.es.md)

# Local parser decision

Why the [local source navigation](code-analysis.md) of the client uses Tree-sitter in WebAssembly. The decision was made on 2026-11-06.

## Requirement

The client had to navigate the source of a project without running its code or uploading the repository. The installed copy had to work without the temporary dependencies of npx. And it had to use a real grammar: a list of definitions obtained with text patterns cannot be presented as a syntax tree.

## Options

| Candidate | Evidence | Decision |
|---|---|---|
| Native Tree-sitter bindings | They need a binary for each platform or a build chain, which complicates a copy that works by itself | Rejected |
| Web Tree-sitter with chosen WASM grammars | It works with standalone JS and WASM. Microsoft publishes the JavaScript, TypeScript, Python and PHP grammars in a package with the MIT licence | **Adopted**: runtime 0.25.10 and grammars 0.3.1 |
| A small text scanner of our own | No dependencies, but it recognises the grammar only in part and ambiguous syntax badly | Rejected. It is not kept as a silent fallback either |

Sources read on 2026-11-06:

- [Tree-sitter v0.25.10 web binding documentation](https://github.com/tree-sitter/tree-sitter/blob/v0.25.10/lib/binding_web/README.md).
- [Microsoft WASM package manifest](https://github.com/microsoft/vscode-tree-sitter-wasm/blob/main/package.json), version 0.3.1, MIT.
- [Microsoft build repository](https://github.com/microsoft/vscode-tree-sitter-wasm).

## Where the files come from

The packages were downloaded anonymously from the npm registry, and their SHA-512 integrity was checked. None of their scripts ran. Only the official JS and WASM runtime, five grammars and their MIT notices were extracted, from an explicit list.

`client/lib/vendor/tree-sitter/provenance.json` records the packages, their integrity and the SHA-256 of each file. Microsoft uses version ranges for the grammars, so the exact source revision of each one is not known.

## How it is used

- The installer copies all these files with the runtime (`RUNTIME_FILES`) and checks their hashes.
- The parsing runs in a separate worker, with a limit of time and memory.
- The tests parse all the supported languages, and also TSX and Python from an installed copy without `node_modules`.

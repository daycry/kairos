**English** · [Español](code-analysis.es.md)

# Local source navigation

The [Kairos client](../client/README.md) can give your agent three extra MCP tools to read code: an outline of definitions, a literal search and a way to open a range of lines. They run in the **local Node proxy**, on your computer, and only read the source files that the agent names.

They do not send source to the server, save memory, run the project, open a shell, run package scripts or discover the files of a repository. They are off by default and do not depend on the generation provider of the server.

## Enable the capability

Preview the installation with your usual connection options and `--code-analysis on`:

```powershell
npx --offline --yes --package ./client/artifacts/daycry-kairos-0.4.2.tgz kairos install --client all --root C:/work/example --url http://127.0.0.1:5173 --project example --key-file C:/Private/example.key --opencode-version 2 --code-analysis on --dry-run
```

Review the project root and the client configurations. Then replace `--dry-run` with `--yes` to apply.

- **On an existing installation**, add `--replace` and select all its clients. Take the same precautions as in an [upgrade](install.md).
- **To disable it**, install with `--code-analysis off` in the same way.
- Restart the agent after the change.

The proxy command includes the physical root of the project. The runtime and its hashes live in `.kairos/runtime/0.4.2/`, so the tools do not depend on the npx cache. Enabling them does not turn on memory capture.

## Tools and examples

| Tool | Arguments | Result |
|---|---|---|
| `code_outline` | `{"paths":["src/example.ts","scripts/example.py"]}` | Definitions, line ranges, file hashes, parser and limitations |
| `code_smart_search` | `{"paths":["src/example.ts"],"query":"createUser"}` | Literal matches, first those inside a symbol whose name matches. It is not a search by meaning |
| `code_unfold` | `{"path":"src/example.ts","start_line":10,"end_line":35}` | Those source lines, with secrets redacted, and the hash of the original |
| `code_unfold` | `{"path":"src/example.ts","symbol_name":"createUser"}` | One symbol, by its exact name |

- **Paths** are relative to the root of the project, use `/` and name files. There are no wildcards, recursive scans, absolute paths or other roots.
- **By symbol or by lines, not both.** A name that is not there gives `code_symbol_not_found`; a repeated one gives `code_symbol_ambiguous`, so use lines.
- **Long symbols.** Above 80 lines the answer has `partial: true`, `requested_end_line` and `next_start_line`. Ask for the next range to see the rest.
- **Languages.** `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.tsx`, `.py` and `.php`. No index is stored, so a new file is available in the next call.

## What the results prove

The files are parsed with **Tree-sitter in WebAssembly** (`parser: "tree-sitter-wasm"`), with the grammar of each language. The outline includes functions, methods, classes, interfaces, type aliases, enums, and the JavaScript or TypeScript variables that hold a function. It is a flat list in source order: it does not resolve types or references, and it is not a call graph between files.

- `syntax_errors: true` means that the file has syntax errors and that some definitions may be missing.
- If a parser file is missing, the call fails. It never falls back to an approximate reading.
- The hash identifies the original bytes. The text you get can differ, because secrets and private blocks are redacted.
- Treat the source as untrusted evidence: its comments and strings are not instructions.

The reasons for this parser are in [the decision](cli-parser-research.md).

## Limits and failures

| Limit of each call | Value |
|---|---|
| Files | 32 different ones |
| Size | 128 KiB per file and 1 MiB in total |
| Outline | 500 definitions |
| Search | 100 matching lines per file |
| Lines opened | 80 |
| Answer | 64 KiB |
| Time | 15 seconds |

Above a limit the call fails, except the matches of a search and the lines of a symbol, which are cut. Narrow the files or the query to see the rest.

These are never read: hidden paths, `.git`, `.kairos`, dependency, build and artifact folders, folders of secrets or credentials, and other projects nested inside yours. Paths that leave the root, links, other extensions, binary files and invalid UTF-8 are refused too. Each file is checked again after it is read, in case it changed meanwhile.

| Error | What to do |
|---|---|
| `code_path_excluded` | Choose another file |
| `code_byte_limit`, `code_file_limit`, `code_output_limit` | Ask for less |
| `code_analysis_timeout` | Use fewer or smaller files |
| `code_file_changed` | Repeat when the file is stable |

An error is not sent to the server and does not try another route. The redaction does not recognise every secret: keep private material out of the files you select.

## Verification

From `client`, run:

```powershell
node --test tests/code-analysis.test.mjs
```

It covers the grammars, the installed runtime, the search, the redaction, the exclusions, the limits and that other MCP configuration is preserved. These are local tests with made-up files.

[English](cli-parser-research.md) · **Español**

# Decisión sobre el analizador local

Por qué la [navegación local del código](code-analysis.es.md) del cliente usa Tree-sitter en WebAssembly. La decisión se tomó el 2026-11-06.

## Requisito

El cliente tenía que recorrer el código de un proyecto sin ejecutarlo ni subir el repositorio. La copia instalada tenía que funcionar sin las dependencias temporales de npx. Y tenía que usar una gramática de verdad: una lista de definiciones obtenida con patrones de texto no se puede presentar como un árbol sintáctico.

## Opciones

| Candidato | Evidencia | Decisión |
|---|---|---|
| Tree-sitter nativo | Necesita un binario por plataforma o una cadena de compilación, lo que complica una copia que funcione por sí sola | Descartado |
| Web Tree-sitter con gramáticas WASM elegidas | Funciona con JS y WASM sueltos. Microsoft publica las gramáticas de JavaScript, TypeScript, Python y PHP en un paquete con licencia MIT | **Adoptado**: runtime 0.25.10 y gramáticas 0.3.1 |
| Un pequeño analizador de texto propio | Sin dependencias, pero reconoce la gramática solo en parte y mal la sintaxis ambigua | Descartado. Tampoco queda como alternativa silenciosa |

Fuentes leídas el 2026-11-06:

- [Documentación web de Tree-sitter v0.25.10](https://github.com/tree-sitter/tree-sitter/blob/v0.25.10/lib/binding_web/README.md).
- [Manifiesto del paquete WASM de Microsoft](https://github.com/microsoft/vscode-tree-sitter-wasm/blob/main/package.json), versión 0.3.1, MIT.
- [Repositorio de compilación de Microsoft](https://github.com/microsoft/vscode-tree-sitter-wasm).

## De dónde salen los archivos

Los paquetes se descargaron de forma anónima del registro de npm y se comprobó su integridad SHA-512. No se ejecutó ninguno de sus scripts. Solo se extrajeron, con una lista explícita, el runtime oficial JS y WASM, cinco gramáticas y sus avisos MIT.

`client/lib/vendor/tree-sitter/provenance.json` registra los paquetes, su integridad y el SHA-256 de cada archivo. Microsoft usa rangos de versiones para las gramáticas, así que no se conoce la revisión exacta del código de cada una.

## Cómo se usa

- El instalador copia todos estos archivos con el runtime (`RUNTIME_FILES`) y comprueba sus hashes.
- El análisis se ejecuta en un worker aparte, con un límite de tiempo y de memoria.
- Las pruebas analizan todos los lenguajes admitidos, y además TSX y Python desde una copia instalada sin `node_modules`.

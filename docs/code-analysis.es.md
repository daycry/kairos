[English](code-analysis.md) · **Español**

# Navegación local del código

El [cliente de Kairos](../client/README.es.md) puede dar a tu agente tres herramientas MCP más para leer código: un esquema de definiciones, una búsqueda literal y una forma de abrir un rango de líneas. Funcionan en el **proxy local de Node**, en tu equipo, y solo leen los archivos que el agente nombra.

No envían código al servidor, no guardan memoria, no ejecutan el proyecto, no abren una consola, no ejecutan scripts de paquetes ni descubren los archivos de un repositorio. Están apagadas por defecto y no dependen del proveedor de generación del servidor.

## Activar las herramientas

Previsualiza la instalación con tus opciones de conexión habituales y `--code-analysis on`:

```powershell
npx --offline --yes --package ./client/artifacts/daycry-kairos-0.4.2.tgz kairos install --client all --root C:/work/example --url http://127.0.0.1:5173 --project example --key-file C:/Private/example.key --opencode-version 2 --code-analysis on --dry-run
```

Revisa la raíz del proyecto y la configuración de los clientes. Después cambia `--dry-run` por `--yes` para aplicar.

- **En una instalación existente**, añade `--replace` y selecciona todos sus clientes. Toma las mismas precauciones que en una [actualización](install.es.md).
- **Para apagarlas**, instala con `--code-analysis off` de la misma forma.
- Reinicia el agente después del cambio.

La orden del proxy incluye la raíz física del proyecto. El runtime y sus hashes están en `.kairos/runtime/0.4.2/`, así que las herramientas no dependen de la caché de npx. Activarlas no activa la captura de memoria.

## Herramientas y ejemplos

| Herramienta | Argumentos | Resultado |
|---|---|---|
| `code_outline` | `{"paths":["src/example.ts","scripts/example.py"]}` | Definiciones, rangos de líneas, hashes de los archivos, analizador y limitaciones |
| `code_smart_search` | `{"paths":["src/example.ts"],"query":"createUser"}` | Coincidencias literales, primero las que están en un símbolo cuyo nombre coincide. No es una búsqueda por significado |
| `code_unfold` | `{"path":"src/example.ts","start_line":10,"end_line":35}` | Esas líneas, con los secretos ocultos, y el hash del original |
| `code_unfold` | `{"path":"src/example.ts","symbol_name":"createUser"}` | Un símbolo, por su nombre exacto |

- **Las rutas** son relativas a la raíz del proyecto, usan `/` y nombran archivos. No hay comodines, recorridos recursivos, rutas absolutas ni otras raíces.
- **Por símbolo o por líneas, no las dos cosas.** Un nombre que no está da `code_symbol_not_found`; uno repetido da `code_symbol_ambiguous`: usa entonces las líneas.
- **Símbolos largos.** Por encima de 80 líneas la respuesta lleva `partial: true`, `requested_end_line` y `next_start_line`. Pide el rango siguiente para ver el resto.
- **Lenguajes.** `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.tsx`, `.py` y `.php`. No se guarda ningún índice: un archivo nuevo está disponible en la siguiente llamada.

## Qué demuestran los resultados

Los archivos se analizan con **Tree-sitter en WebAssembly** (`parser: "tree-sitter-wasm"`), con la gramática de cada lenguaje. El esquema incluye funciones, métodos, clases, interfaces, alias de tipos, enumeraciones y las variables de JavaScript o TypeScript que contienen una función. Es una lista plana en el orden del código: no resuelve tipos ni referencias, ni es un grafo de llamadas entre archivos.

- `syntax_errors: true` significa que el archivo tiene errores de sintaxis y que pueden faltar definiciones.
- Si falta un archivo del analizador, la llamada falla. Nunca recurre a una lectura aproximada.
- El hash identifica los bytes originales. El texto que recibes puede ser distinto, porque los secretos y los bloques privados se ocultan.
- Trata el código como evidencia no fiable: sus comentarios y cadenas no son instrucciones.

Los motivos para elegir este analizador están en [la decisión](cli-parser-research.es.md).

## Límites y fallos

| Límite de cada llamada | Valor |
|---|---|
| Archivos | 32 distintos |
| Tamaño | 128 KiB por archivo y 1 MiB en total |
| Esquema | 500 definiciones |
| Búsqueda | 100 líneas coincidentes por archivo |
| Líneas abiertas | 80 |
| Respuesta | 64 KiB |
| Tiempo | 15 segundos |

Por encima de un límite la llamada falla, salvo las coincidencias de una búsqueda y las líneas de un símbolo, que se recortan. Acota los archivos o la consulta para ver el resto.

Nunca se leen las rutas ocultas, `.git`, `.kairos`, las carpetas de dependencias, compilación y artefactos, las de secretos o credenciales, ni otros proyectos dentro del tuyo. También se rechazan las rutas que salen de la raíz, los enlaces, otras extensiones, los archivos binarios y el UTF-8 inválido. Cada archivo se comprueba otra vez después de leerlo, por si cambió mientras tanto.

| Error | Qué hacer |
|---|---|
| `code_path_excluded` | Elige otro archivo |
| `code_byte_limit`, `code_file_limit`, `code_output_limit` | Pide menos |
| `code_analysis_timeout` | Usa menos archivos o más pequeños |
| `code_file_changed` | Repite cuando el archivo esté estable |

Un error no se envía al servidor ni prueba otra vía. La ocultación no reconoce todos los secretos: deja el material privado fuera de los archivos que selecciones.

## Verificación

Desde `client`, ejecuta:

```powershell
node --test tests/code-analysis.test.mjs
```

Cubre las gramáticas, el runtime instalado, la búsqueda, la ocultación, las exclusiones, los límites y que se conserve el resto de la configuración MCP. Son pruebas locales con archivos inventados.

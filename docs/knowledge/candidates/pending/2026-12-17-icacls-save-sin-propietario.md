---
content_origin: agent
proposed_by: retro
category: gotcha
evidencia: Dos lentes (B y C) de la revisión del fix3 de T-100 de access-control comprobaron en Windows que `icacls <fichero> /save` escribe solo la DACL (`D:...`), sin `O:` ni `G:`; el aviso por propietario amplio no se activaba nunca y las pruebas pasaban porque usaban SDDL sintéticas con `O:`.
fuentes:
  - docs/roadmap/2026-11-19-access-control/review.md
  - docs/roadmap/2026-11-19-access-control/execution-history.md
  - client/lib/files.mjs
tags:
  - area:cliente
  - plataforma:windows
  - iniciativa:access-control
---

# `icacls /save` no devuelve el propietario del fichero

La próxima vez que una comprobación de permisos en Windows necesite el propietario (`O:`) de un fichero y lo lea de `icacls /save`, sabrás que nunca lo obtendrá.

- **Síntoma:** un aviso basado en el propietario (p. ej. propietario `BU`/`DU` sin restricción `OW`) no salta nunca en máquinas reales, aunque sus pruebas unitarias pasen.
- **Causa raíz:** `icacls <ruta> /save <fichero>` solo guarda la DACL (`D:AI(...)`). El SDDL con propietario y grupo (`O:...G:...D:...`) solo lo da `(Get-Acl -LiteralPath <ruta>).Sddl`.
- **Qué hacer:** leer el propietario con `Get-Acl` (ruta pasada por variable de entorno, `-NoProfile -NonInteractive`, ruta absoluta de `powershell.exe`, tiempo máximo) y avisar `key_file_acl_unknown` si no se puede leer. Lanzarlo solo cuando la DACL no haya avisado ya, porque cuesta 1,5-4 s.
- **Test de regresión:** pruebas con la **forma real** de las dos salidas: DACL de `/save` sin `O:` y SDDL de `Get-Acl` con `O:`/`G:` (`client/tests/mcp.test.mjs`, «Windows doctor reads the owner from the SDDL of Get-Acl…»). Compara nombres de ejecutables con `path.win32.basename`: en la CI de Linux, `path.basename` no separa rutas de Windows.

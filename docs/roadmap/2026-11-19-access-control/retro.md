---
retro: access-control
fecha: 2026-12-17
---

# Retro — access-control

Iniciativa 4 (control de acceso y privacidad), cerrada el 2026-12-17 con la PR [daycry/kairos#14](https://github.com/daycry/kairos/pull/14) (`a86e61e`): 106 de 106 tareas, spec `implementada`.

## Estimado frente a real

| Medida | Estimado | Real | Desviación |
|---|---|---|---|
| Horas IA de ejecución (tareas con medida) | 69,0 h en el ledger (82,8 h en el plan) | 50,5 h en 67 de 106 tareas | −27 % frente al ledger (cota inferior: 39 tareas sin horas registradas, entre ellas las fases 14 a 16 que implementó Codex y la mayoría de revisiones y arreglos del cierre) |
| Horas humanas | 616,2 h | sin registrar | — |
| Tokens | 20,7 M | sin medición por tarea | — |
| Generación de artefactos (spec, evaluación, diseño y plan) | — | 1,76 M tokens facturables medidos; 5,9 h IA derivadas con el ratio por defecto (300 000 tokens/hora), no medidas | — |

La cifra real es una **cota inferior**: el registro de horas cubre bien los hitos A y B, pero no las fases 14 a 16 ni el cierre del 16 y 17 de diciembre (rondas R1 y R2, T-99 a T-105), que fueron la parte más cara.

## Qué pasó en el cierre

- Los PR #9 a #13 se fusionaron en `main` antes de cerrar sus revisiones de fase. Las revisiones se hicieron después en `feat/access-control-close`: ronda R1 (lentes A, B y C), R2 (B y C), la revisión de seguridad independiente (T-99: 0 altos y 0 medios) y **cinco rondas de arreglos de T-100** (fix1 a fix5), cada una revisada con lentes B y C.
- Las fases 14 a 16 las implementó Codex y la revisión y los arreglos los hizo Opus, por indicación del usuario a mitad de la iniciativa.
- El paquete standalone y su sellado entraron por los PR #11 a #13, fuera del plan, y concentraron la mayoría de las rondas de T-100: volumen de estado sin sellar, sellado a medias, descriptores abiertos antes del sellado, entradas plantadas, tamaño sin tope.
- El aviso de permisos del fichero de clave en Windows necesitó tres rondas: nombres localizados de `icacls`, SID por grupo y, al final, el propietario, que `icacls /save` no devuelve y solo da `Get-Acl`. Las pruebas con SDDL sintéticas no lo detectaron; lo encontraron dos lentes sobre la salida real.
- Una prueba que pasaba en Windows falló en la CI de Linux (`path.basename` con rutas de Windows).

## Causas (respuestas del usuario)

- **Causa principal:** «Rondas de revisión». Cada arreglo destapaba hallazgos nuevos (cinco rondas en T-100); la revisión fue la partida mayor.
- **Incógnita más cara:** «Sellado del paquete». No estaba en el plan y costó cuatro rondas.
- **Qué se haría distinto:** «No fusionar sin revisión», «Lentes antes de implementar», «Un solo implementador», «Plataforma real en pruebas».

## Aprendizajes

1. **No fusionar en `main` sin cerrar la revisión de su fase.** Revisar después obliga a una rama de cierre, a repetir lentes sobre código ya publicado y a registrar desviaciones (G1 a G7 de la ronda R1).
2. **Pasar la lente de seguridad sobre el diseño de las piezas nuevas antes de codificar.** El sellado y el aviso de ACL se diseñaron implementando; cada revisión encontró una ventana nueva.
3. **Un solo implementador por iniciativa.** El relevo Codex → Opus duplicó la lectura del contexto y las convenciones.
4. **Probar con la salida real de la plataforma.** Los datos sintéticos (`O:` en SDDL, rutas Windows en Linux) dieron verdes falsos; la sonda real los habría evitado desde la primera ronda.
5. **Registrar horas también en el cierre y en las fases de otro implementador.** Sin ellas la retro solo da una cota.

## Ajuste sugerido

Para piezas de seguridad nuevas que entran fuera del plan, presupuestar al menos tres rondas de revisión y arreglo (≈ +60 % sobre la estimación de implementación) y una sonda con la herramienta real de la plataforma antes de la primera revisión.

## Propuestas de memoria

- Gotcha propuesto a `knowledge-curator`, **pendiente de curación**: `docs/knowledge/candidates/pending/2026-12-17-icacls-save-sin-propietario.md` (SHA-256 `0d1fcd2a…fdc4`), «`icacls /save` no devuelve el propietario del fichero». Los números de calibración van en `docs/roadmap/CALIBRATION.md`, no en la propuesta.
- El journal no dio candidatas repetidas para esta iniciativa (`journal.py candidatas`, salida vacía).

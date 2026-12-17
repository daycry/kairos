---
spec: team-workspace
descripcion: Espacio de equipo — el Mapa como cerebro de equipo sobre los proyectos compartidos, resúmenes y relevos de equipo, «lo que probó un compañero», estado de sincronización por máquina e importación desde claude-mem
estado: borrador          # borrador | aprobada | implementada | obsoleta
creado: 2026-12-17
actualizado: 2026-12-17
evaluacion: n/a
design: n/a
plan: n/a
dependencias: identity-oauth (proyectos compartidos, permisos por proyecto, Mapa con relaciones CA-69 a CA-71, H4); memory-learning (envejecimiento, contradicciones en el Mapa)
generacion:
  inicio: 2026-12-17T00:00:00Z
  fin: 2026-12-17T00:00:00Z
  fuente: estimado        # nota de idea; sin discovery todavía
  tokens_reales: null
  eur: null
  horas_ia: null
  duracion: null
  ratio_usado: null
---

# Espacio de equipo (iniciativa team-workspace)

> **Estado:** borrador de idea, sin discovery. Se ejecuta **después** de identity-oauth y de memory-learning. Antes de evaluar necesita una spec completa (discovery con el usuario).
> **Origen:** la revisión de claude-mem y cmem.ai de [memory-learning](../2026-12-17-memory-learning/spec.md) (sección «Ideas de claude-mem y cmem.ai por valorar» y segunda tabla de paridad), y la conversación del 2026-12-17 sobre TeamBrain de cmem.ai: «Lo del Teambrain es interesante, además podría ayudar al canva de la bolitas, tener un super cerebro no?» y «sí, apúntalo en team-workspace».

## Idea central: el Mapa como cerebro de equipo

Lo que TeamBrain promete en cmem.ai (memoria compartida entre los miembros de un equipo, sin grafo visible), Kairos lo puede dar con grafo, permisos y curación:

- **Un grafo de todo lo compartido.** Las memorias de todos los miembros, de todos los proyectos a los que la persona tiene acceso, en un mismo Mapa. Cada nodo sabe quién lo aportó y de qué proyecto viene.
- **Las relaciones unen el trabajo de distintas personas.** Ficheros, tareas y decisiones comunes conectan memorias de miembros distintos. De ahí salen los **puntos calientes**: lo que más gente toca y donde más se aprende o más se rompe.
- **«Lo que probó un compañero».** Antes de abordar un problema, se ve quién estuvo cerca, qué decidió y si funcionó, con cita a la fuente.
- **Contradicciones entre personas.** La arista de contradicción de memory-learning, entre miembros distintos, se ve en el Mapa y entra en la cola de revisión.
- **Lo validado como núcleo.** Lo curado del equipo se distingue de lo solo observado.

**Condiciones de partida:**

- **Permisos:** cada persona solo ve los nodos de los proyectos a los que tiene acceso; el cerebro es distinto para cada una.
- **Ruido:** filtros por persona, proyecto, periodo y validación, y el envejecimiento de memory-learning para apagar lo viejo y no usado.
- **Escala:** hoy el Mapa limita a 100 enlaces (`store_graph.py`). Hace falta agrupar (por proyecto o tema) y desplegar bajo demanda.

## Otras piezas que vienen de memory-learning (destino «Aparte»)

- Resumen y briefs de equipo, y relevos entre personas.
- Vista «Ahora» del trabajo en curso.
- Estado de sincronización por máquina, distinguiendo «subido» de «recibido» (cmem.ai avisa de que «cero pendientes no prueba paridad»).
- Consumo de generación por proyecto.
- Consultas de grafo.
- Exportar e importar, incluida la importación desde claude-mem.
- Conectores (p. ej. Linear, Slack), solo si se usan.
- Ensayo con Cursor.

## Pendiente antes de evaluar

- Discovery con el usuario: alcance de la 1.ª versión, prioridades entre las piezas y criterios de aceptación verificables.
- Verificar el estado real de TeamBrain en cmem.ai (la revisión del 2026-12-17 lo deja «a verificar»).

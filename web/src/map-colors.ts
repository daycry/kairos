export interface CategoryGroup { key: string; project: string; category: string }

export const groupKey = (project: string, category: string): string => JSON.stringify([project, category]);

function hash(value: string): number {
  let result = 2166136261;
  for (const character of value) result = Math.imul(result ^ character.charCodeAt(0), 16777619);
  return result >>> 0;
}

/** Stable colors with perceptual separation between categories in one project. */
export function categoryColors(groups: CategoryGroup[]): Map<string, string> {
  const colors = new Map<string, string>();
  const projects = [...new Set(groups.map(group => group.project))].sort();
  for (const project of projects) {
    const categories = groups.filter(group => group.project === project).sort((a, b) => a.key.localeCompare(b.key));
    const used: number[] = [];
    const separation = Math.min(35, Math.floor(300 / Math.max(1, categories.length)));
    for (const group of categories) {
      let hue = hash(group.key) % 360;
      const distance = (candidate: number) => used.length ? Math.min(...used.map(other => Math.min(Math.abs(candidate - other), 360 - Math.abs(candidate - other)))) : 360;
      if (distance(hue) < separation) {
        let best = hue;
        for (let candidate = 0; candidate < 360; candidate++) if (distance(candidate) > distance(best)) best = candidate;
        hue = best;
      }
      used.push(hue);
      colors.set(group.key, `hsl(${hue}, 70%, 68%)`);
    }
  }
  return colors;
}

export interface LinkStyle { label: string; color: string; width: number }

/** One style per kind of relation of `/v1/graph`; `structural` are the facts with a predicate of the closed list (what the work is made of). The order is the one of the filter. */
export const linkStyles: Record<string, LinkStyle> = {
  supersedes: { label: 'Sustituye a', color: '#f59e8b', width: 2 },
  evidence: { label: 'Se apoya en un documento', color: '#8fd694', width: 1.6 },
  mentions: { label: 'Menciona', color: '#7cc4f0', width: .9 },
  structural: { label: 'Trabajo: tareas, artefactos y ficheros', color: '#f2cf63', width: 1.6 },
  fact: { label: 'Hechos', color: '#91a8b8', width: .9 },
  session: { label: 'Sesión', color: '#8291cf', width: .6 },
  initiative: { label: 'Iniciativa', color: '#c9a2f2', width: .9 },
  artifact: { label: 'Artefacto', color: '#ec9fcb', width: .9 },
  other: { label: 'Otras relaciones', color: '#d5dce4', width: .7 },
};

/** The renderer draws the lines at .2 by itself: on the dark background they were hardly seen. */
export const linkOpacity = .75;

/** The nodes that only exist to join memories have the colour of their relation, not one of a category. */
export const anchorColors: Record<string, string> = { session: '#8295ad', initiative: '#c9a2f2', artifact: '#ec9fcb' };

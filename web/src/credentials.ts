import type { ApiKey, Scope, ShareLevel } from './memory-types.ts';
import { el, isolated } from './portal-ui.ts';

/** What the permissions of each level are in the server (`SHARE_LEVELS`): it accepts a new token only with exactly one of these. */
export const levelScopes: Record<ShareLevel, Scope[]> = {
  read: ['read'], write: ['publish', 'validate', 'write'], read_write: ['publish', 'read', 'validate', 'write'],
};
export const levelNames: [ShareLevel, string][] = [['read', 'Lectura'], ['write', 'Escritura'], ['read_write', 'Lectura y escritura']];
export const levelName = (level: ShareLevel) => levelNames.find(([id]) => id === level)![1];
/** What a person with this level can do, in plain words. */
export const levelHelp: Record<ShareLevel, string> = {
  read: 'Busca y lee la memoria, los documentos y las sesiones. No guarda nada.',
  write: 'Guarda memoria, la valida y publica documentos, pero no lee lo que hay. Es para un proceso que solo envía.',
  read_write: 'Busca, lee y guarda. Es lo habitual en un equipo.',
};
export const adminHelp = 'Además de leer y escribir, puede elegir qué se guarda y decidir quién entra.';
/** How many days a token may be valid; the first is the usual one. */
export const tokenDays: [string, string][] = [['90', '90 días'], ['180', '180 días'], ['365', '365 días']];
export const scopeNames: Record<Scope, string> = {
  read: 'Consultar', write: 'Capturar memoria', publish: 'Publicar documentos', validate: 'Validar aprendizajes', admin: 'Administrar',
};

/** The name of the level, or the permissions one by one when they are none: a key of before, or one the server knows and this page does not. */
export function permissionNames(scopes: Scope[]): string {
  const same = (level: Scope[]) => level.length === scopes.length && level.every(scope => scopes.includes(scope));
  return levelNames.find(([level]) => same(levelScopes[level]))?.[1] ?? scopes.map(scope => scopeNames[scope] ?? scope).join(', ');
}

const kinds: Record<string, string> = { oauth: 'Aplicación', ci: 'Token para una automatización', legacy: 'Clave heredada', service: 'Clave de un servicio de Kairos' };
export const keyKind = ({ kind }: ApiKey): string => kinds[kind ?? 'legacy'] ?? 'Otro tipo de credencial';

/** What is known of the application of a token, next to the name, which only it says; none is verified. Nothing for a key without an application. */
export function keyOrigin({ kind, client_id }: ApiKey): HTMLElement[] {
  if (kind !== 'oauth') return kind === 'legacy' ? [el('p', 'hint', 'De una versión anterior. Sigue funcionando; ya no se crean más de este tipo.')] : [];
  const hint = el('p', 'hint');
  if (client_id === 'kairos-mem') hint.append(el('span', '', 'Dice ser la aplicación de Kairos. Cualquier programa puede presentarse así, en tu equipo o en otro.'));
  else if (client_id?.startsWith('https://') && URL.canParse(client_id)) hint.append(el('span', '', 'Identificada por su dominio: '), isolated(new URL(client_id).host), el('span', '', '. El nombre lo dice la aplicación.'));
  else hint.append(el('span', '', 'Nombre que dice la aplicación, sin verificar.'));
  return [hint];
}

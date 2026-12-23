import type { Scope, ShareLevel } from './memory-types.ts';

/** What the permissions of each level are in the server (`SHARE_LEVELS`): it accepts a new token only with exactly one of these. */
export const levelScopes: Record<ShareLevel, Scope[]> = {
  read: ['read'], write: ['publish', 'validate', 'write'], read_write: ['publish', 'read', 'validate', 'write'],
};
export const levelNames: [ShareLevel, string][] = [['read', 'Lectura'], ['write', 'Escritura'], ['read_write', 'Lectura y escritura']];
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

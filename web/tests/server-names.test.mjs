// The names that the server uses inside, against the ones the portal has for them: a new one in the server fails here instead of being read in English.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { contextWarning, destinationName, errorCause, eventName, relationName } from '../src/server-names.ts';

const server = new URL('../../server/memory_platform/', import.meta.url);
const read = name => readFileSync(new URL(name, server), 'utf8');
const words = text => [...text.matchAll(/'([a-z_]+)'/g)].map(([, word]) => word);
const translated = (name, value) => assert.notEqual(name(value), value, `${value} has no name in web/src/server-names.ts`);

test('every kind of event, destination, relation and error of a job of the server has its name', () => {
  const events = words(/event_type: Literal\[([^\]]+)\]/.exec(read('models.py'))[1]); assert.ok(events.length > 6); for (const type of events) translated(eventName, type);
  const relations = words(/^STRUCTURAL_PREDICATES=\(([^)]+)\)/m.exec(read('store_graph.py'))[1]); assert.ok(relations.length > 5); for (const relation of relations.filter(word => word.includes('_'))) translated(relationName, relation);
  for (const destination of ['embed', 'extract']) { assert.ok(read('store_jobs.py').includes(`'${destination}'`)); translated(destinationName, destination); }
  const codes = new Set(); for (const file of readdirSync(server).filter(name => name.endsWith('.py'))) for (const [, code] of read(file).matchAll(/ProviderError\('([a-z_]+)'/g)) codes.add(code);
  for (const [, code] of read('store_jobs.py').matchAll(/error_code='([a-z_]+)'/g)) codes.add(code);
  assert.ok(codes.size > 15); for (const code of codes) translated(errorCause, code);
});
test('every warning of the context has its sentence', () => {
  const context = read('retrieval.py'); const warnings = [/warnings = \['([^']+)'\]/.exec(context)[1], ...[...context.matchAll(/warnings\.append\('([^']+)'\+/g)].map(([, start]) => start + 'ref')];
  assert.equal(warnings.length, 3); for (const warning of warnings) assert.notEqual(contextWarning(warning).said, warning, warning);
});
test('a word that every object has is not the name of an error', () => { for (const word of ['constructor', 'toString', '__proto__']) assert.equal(errorCause(word), word); });

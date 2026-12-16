// Enumerate requests from the TypeScript syntax tree, including literal unions such as
// the list-view endpoint. Reject unknown expressions instead of silently missing a route.
import ts from 'typescript';
import { fileURLToPath } from 'node:url';

const src = fileURLToPath(new URL('../src/', import.meta.url));
const files = ts.sys.readDirectory(src, ['.ts']);
const program = ts.createProgram(files, { target: ts.ScriptTarget.ESNext, noEmit: true, noResolve: true, types: [], lib: ['lib.es5.d.ts'] });
const checker = program.getTypeChecker();
const operations = new Set();

function choices(expr) {
  if (ts.isStringLiteralLike(expr)) return [expr.text];
  if (ts.isConditionalExpression(expr)) return [...choices(expr.whenTrue), ...choices(expr.whenFalse)];
  if (ts.isCallExpression(expr) && expr.expression.getText() === 'encodeURIComponent') return ['{}'];
  if (ts.isTemplateExpression(expr)) {
    let paths = [expr.head.text];
    for (const { expression, literal } of expr.templateSpans) {
      if (paths.every(path => path.includes('?'))) break;
      const parts = choices(expression);
      paths = paths.flatMap(path => parts.map(part => path + part + literal.text));
    }
    return paths;
  }
  const type = checker.getTypeAtLocation(expr);
  const variants = type.isUnion() ? type.types : [type];
  if (variants.every(t => t.isStringLiteral())) return variants.map(t => t.value);
  const declaration = checker.getSymbolAtLocation(expr)?.valueDeclaration;
  if (declaration && ts.isVariableDeclaration(declaration) && declaration.initializer) {
    return choices(declaration.initializer);
  }
  // The work board freezes the path and body together before a possible retry.
  if (ts.isPropertyAccessExpression(expr) && expr.name.text === 'path') {
    const symbol = checker.getSymbolAtLocation(expr.expression);
    const paths = [];
    function collect(node) {
      if (ts.isBinaryExpression(node) && checker.getSymbolAtLocation(node.left) === symbol
          && ts.isObjectLiteralExpression(node.right)) {
        for (const property of node.right.properties) {
          if (ts.isPropertyAssignment(property) && property.name.getText() === 'path') paths.push(...choices(property.initializer));
        }
      }
      ts.forEachChild(node, collect);
    }
    collect(expr.getSourceFile());
    if (paths.length) return paths;
  }
  throw Error('Cannot resolve portal operation in ' + expr.getSourceFile().fileName + ': ' + expr.getText());
}

function record(path, method) {
  // Authentication chooses the path and verb with the same condition.
  if (ts.isConditionalExpression(path) && method && ts.isConditionalExpression(method)
      && path.condition.getText() === method.condition.getText()) {
    record(path.whenTrue, method.whenTrue);
    record(path.whenFalse, method.whenFalse);
    return;
  }
  for (const route of choices(path)) {
    for (const verb of method ? choices(method) : ['GET']) operations.add(verb + ' ' + route.split('?')[0]);
  }
}

function visit(node) {
  if (ts.isCallExpression(node)) {
    const call = node.expression;
    const [path, method] = node.arguments;
    if (ts.isPropertyAccessExpression(call) && ['request', 'send'].includes(call.name.text)) {
      // The generic request wrapper forwards its two parameters unchanged.
      const forward = call.getText() === 'this.send' && path.getText() === 'path' && method?.getText() === 'method';
      if (!forward) record(path, method);
    }
    if (['fetch', 'globalThis.fetch', 'window.fetch'].includes(call.getText())) {
      const verb = method?.properties?.find(p => p.name?.getText() === 'method');
      if (method && (!ts.isObjectLiteralExpression(method) || method.properties.some(ts.isSpreadAssignment))) {
        throw Error('Cannot determine fetch options: ' + method.getText());
      }
      record(path, verb?.initializer);
    }
  }
  ts.forEachChild(node, visit);
}

for (const file of files) visit(program.getSourceFile(file));
console.log(JSON.stringify([...operations].sort()));

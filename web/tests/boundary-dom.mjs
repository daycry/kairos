// The boundary DOM shared by the portal tests (design.md O2 «Portal en módulos»; DC-9). It is NOT a browser:
// it executes the real portal modules against a small tree of elements and lets a test read the tree, fill
// fields, tick boxes, click buttons, submit forms and answer a confirmation dialog. Layout, focus order and the
// keyboard are checked in a real Chromium (server/memory_platform/tests/e2e_portal.py), not here.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import vm from 'node:vm';

export const all = node => [node, ...(node.children ?? []).flatMap(all)];
export const tick = async (turns = 8) => { for (let i = 0; i < turns; i++) await new Promise(resolve => setImmediate(resolve)); };

// The selectors the portal modules use: `#id`, `.class`, `[data-x]`, `[name="x"]` and a bare tag name.
export function matches(node, selector) {
  if (selector.startsWith('#')) return node.id === selector.slice(1);
  if (selector.startsWith('.')) return String(node.className ?? '').split(' ').includes(selector.slice(1));
  const named = /^\[name="(.*)"\]$/.exec(selector);
  if (named) return node.name === named[1];
  const data = /^\[data-([a-z-]+)\]$/.exec(selector);
  if (data) return !!node.dataset?.[data[1].replace(/-([a-z])/g, (_, c) => c.toUpperCase())];
  return node.tagName === selector;
}

/** A document with `body` and the element classes the modules create (`HTMLElement`, `HTMLInputElement`, …). Captured text can only become text: `innerHTML` throws. */
export function createDom() {
  const document = new EventTarget(); let active;
  // An element that leaves the page, or is disabled or hidden, does not keep the focus: it is on `body`, where a person with a keyboard starts again.
  const focusable = node => { if (!node.isConnected || node.disabled) return false; for (let at = node; at; at = at.parent) if (at.hidden || at.tagName === 'dialog' && !at.open) return false; return true; };
  Object.defineProperty(document, 'activeElement', { get: () => active && focusable(active) ? active : document.body });
  // What is taken off the page loses the focus, also when it is put back at once, as a browser does (`replaceChildren` of the same rows).
  const off = gone => { for (let at = active; at; at = at.parent) if (at === gone) { active = undefined; return; } };
  class Element extends EventTarget {
    #disabled = false;
    constructor(tag = 'div') {
      super(); this.tagName = tag; this.children = []; this.dataset = {}; this.style = {}; this.attributes = {}; this.value = ''; this.text = ''; this.checked = false;
      this.className = ''; this.disabled = false; this.hidden = false;
      this.classList = {
        toggle: name => { const parts = new Set(this.className.split(' ')); const active = !parts.has(name); if (active) parts.add(name); else parts.delete(name); this.className = [...parts].join(' '); return active; },
        remove: name => { this.className = this.className.split(' ').filter(p => p !== name).join(' '); },
        add: name => { if (!this.className.split(' ').includes(name)) this.className = [this.className, name].filter(Boolean).join(' '); },
        contains: name => this.className.split(' ').includes(name),
      };
    }
    set innerHTML(_) { throw new Error('Captured HTML must never be inserted'); }
    set textContent(value) { this.children.forEach(n => n.parent = undefined); this.text = String(value); this.children = []; }
    get textContent() { return this.text + this.children.map(c => c.textContent).join(' '); }
    get childNodes() { return this.children; }
    get firstElementChild() { return this.children[0]; }
    get isConnected() { return this === document.body || !!this.parent?.isConnected; }
    append(...nodes) { nodes.forEach(n => { n.parent = this; this.children.push(n); if (this.tagName === 'select' && this.children.length === 1) this.value = n.value; }); }
    prepend(...nodes) { nodes.forEach(n => n.parent = this); this.children.unshift(...nodes); }
    insertBefore(node, reference) { node.parent = this; const index = this.children.indexOf(reference); if (index < 0) this.children.push(node); else this.children.splice(index, 0, node); }
    replaceChildren(...nodes) { this.children.forEach(off); this.children.forEach(n => n.parent = undefined); this.children = []; this.text = ''; if (this.tagName === 'select') this.value = ''; this.append(...nodes); }
    setAttribute(name, value) { this.attributes[name] = value; }
    getAttribute(name) { return this.attributes[name]; }
    removeAttribute(name) { delete this.attributes[name]; }
    // Disabling what has the focus loses it, and enabling it again does not give it back.
    get disabled() { return this.#disabled; }
    set disabled(value) { this.#disabled = !!value; if (value && active === this) active = undefined; }
    focus(options) { if (!focusable(this)) return; this.focused = true; this.focusOptions = options; active = this; }
    blur() { this.focused = false; if (active === this) active = undefined; }
    select() { this.focus(); }
    scrollIntoView(options) { this.scrolled = true; this.scrollOptions = options; }
    // As in a browser: `close()` gives the focus back at once to what had it before, and says `close` LATER, when the code that closed it has gone on.
    showModal() { this.before = document.activeElement; this.open = true; this.focus(); }
    close(value) { if (!this.open) return; if (value !== undefined) this.returnValue = value; this.open = false; this.before?.focus(); setImmediate(() => this.dispatchEvent(new Event('close'))); }
    remove() { off(this); if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); this.parent = undefined; }
    reportValidity() { return true; }
    requestSubmit() { this.dispatchEvent(new Event('submit', { cancelable: true })); }
    closest(selector) { let node = this; while (node && !matches(node, selector)) node = node.parent; return node ?? null; }
    querySelector(selector) { return all(this).slice(1).find(node => matches(node, selector)) ?? null; }
    querySelectorAll(selector) { return all(this).slice(1).filter(node => matches(node, selector)); }
  }
  // A checkbox toggles on click and says so with `input` and `change`, as in a browser; a disabled one does nothing.
  class Input extends Element {
    constructor() { super('input'); }
    click() { if (this.disabled) return; if (this.type === 'checkbox' || this.type === 'radio') { this.checked = this.type === 'radio' ? true : !this.checked; this.dispatchEvent(new Event('input')); this.dispatchEvent(new Event('change')); } this.dispatchEvent(new Event('click')); }
  }
  class Textarea extends Element { constructor() { super('textarea'); } }
  class Select extends Element { constructor() { super('select'); } }
  const body = new Element('body');
  Object.assign(document, {
    body,
    createElement: tag => tag === 'input' ? new Input() : tag === 'textarea' ? new Textarea() : tag === 'select' ? new Select() : new Element(tag),
    querySelector: selector => body.querySelector(selector),
    querySelectorAll: selector => body.querySelectorAll(selector),
  });
  return { document, body, Element, Input, Textarea, Select, globals: { HTMLElement: Element, HTMLInputElement: Input, HTMLTextAreaElement: Textarea, HTMLSelectElement: Select } };
}

/** Loads a TypeScript module of `web/src` (types stripped; CSS imports are empty) and everything it imports into `context`. */
export function moduleLoader(context) {
  const cache = new Map();
  const linked = new Map();
  const pending = new Set();
  function made(url) {
    if (cache.has(String(url))) return cache.get(String(url));
    // One of each: the entry point and the shared UI both import memory-api, and instanceof must see a single MemoryApiError.
    const code = String(url).endsWith('.css') ? '' : stripTypeScriptTypes(readFileSync(url, 'utf8'), { mode: 'strip' });
    const mod = new vm.SourceTextModule(code, { context, identifier: String(url),
      importModuleDynamically(specifier) {
        if (!specifier.startsWith('.')) throw new Error(`${specifier} needs a browser`); // the 3D graph: the map goes on with its list
        const ready = load(new URL(specifier, url)).then(async dep => { await dep.evaluate(); return dep; });
        pending.add(ready);
        return ready;
      },
    }); cache.set(String(url), mod);
    return mod;
  }
  // Only the first module is linked here: that links what it imports. One that two others share cannot be linked by both at once.
  async function load(url) {
    const mod = made(url);
    if (mod.status === 'unlinked') linked.set(mod, mod.link((specifier, from) => made(new URL(specifier, from.identifier))));
    await linked.get(mod); return mod;
  }
  load.settle = async () => {
    await tick();
    while (pending.size) {
      const imports = [...pending]; pending.clear();
      await Promise.all(imports); await tick();
    }
  };
  return load;
}

/** What a test does to the tree under `root`. `settle` is awaited after each action (the asynchronous work a click or a submit starts). */
export function fixtureApi(root, { settle = () => tick() } = {}) {
  const find = predicate => all(root).find(predicate);
  const named = name => find(node => node.name === name);
  const formOf = node => { let form = node; while (form && form.tagName !== 'form') form = form.parent; return form; };
  const button = (label, scope = root) => all(scope).find(n => n.tagName === 'button' && n.textContent === label);
  const click = async label => {
    const b = button(label); assert.ok(b, `missing button ${label}`);
    b.dispatchEvent(new Event('click'));
    if (b.type === 'submit') formOf(b.parent)?.dispatchEvent(new Event('submit', { cancelable: true }));
    await settle(); return b;
  };
  const submit = async fieldName => { const input = named(fieldName); assert.ok(input, `missing field ${fieldName}`); const form = formOf(input.parent); assert.ok(form, `no form around ${fieldName}`); form.dispatchEvent(new Event('submit', { cancelable: true })); await settle(); };
  // Typing: the value and the `input` event a browser sends (a password field is an `input` of type `password`).
  const fill = async (fieldName, value) => { const input = named(fieldName); assert.ok(input, `missing field ${fieldName}`); input.value = value; input.dispatchEvent(new Event('input')); await settle(); return input; };
  // The check boxes (one per permission): read them and tick or untick one by its name and value.
  const boxes = (scope = root) => all(scope).filter(n => n.tagName === 'input' && n.type === 'checkbox');
  const check = async (fieldName, value, checked = true) => {
    const box = boxes().find(n => n.name === fieldName && (value === undefined || n.value === value)); assert.ok(box, `missing check box ${fieldName}${value === undefined ? '' : '=' + value}`);
    if (box.checked !== checked) box.click(); await settle(); return box;
  };
  // A confirmation dialog: the open one, and the answer by the label of its button (only a button INSIDE the dialog counts).
  const dialog = () => all(root).find(n => n.tagName === 'dialog' && n.open);
  const confirm = async label => {
    const open = dialog(); assert.ok(open, 'no open dialog'); const b = button(label, open); assert.ok(b, `missing button ${label} in the dialog`);
    b.dispatchEvent(new Event('click'));
    if (b.type === 'submit') formOf(b.parent)?.dispatchEvent(new Event('submit', { cancelable: true }));
    await settle(); return b;
  };
  return { find, named, click, submit, fill, boxes, check, dialog, confirm };
}

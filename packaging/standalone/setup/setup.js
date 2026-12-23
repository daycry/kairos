'use strict';
const byId = id => document.getElementById(id);
const form = byId('wizard');
const fields = form.elements;
const pages = Array.from(form.querySelectorAll('section'));
const steps = [...document.querySelectorAll('nav li')];
let index = 0;
const error = byId('error');
const next = byId('next');
const back = byId('back');
const provider = fields.namedItem('provider');
form.noValidate = true;
const last = pages.length - 1;
const memory = pages.indexOf(byId('generation').closest('section'));
const redirect = byId('redirect');
byId('origin').textContent = location.origin;
redirect.textContent = location.origin + '/oauth/google/callback';
// The server decides (first_run.public_origin). This only says it before anybody goes to Google.
const loopback = ['localhost', '127.0.0.1'].includes(location.hostname);
const usable = location.protocol === (loopback ? 'http:' : 'https:') && (loopback || !/^(\[.*|.*\.)?(\d+|0x[\da-f]*)?\]?$/.test(location.hostname));
byId('address').hidden = usable;
byId('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(redirect.textContent);
    byId('copy').textContent = 'Copiada';
  } catch {
    getSelection().selectAllChildren(redirect);
    byId('copy').textContent = 'Pulsa Ctrl+C';
  }
};
function go(to) {
  index = to;
  error.textContent = '';
  pages.forEach((s, i) => {
    s.hidden = i !== index;
    if (i === index) steps[i].setAttribute('aria-current', 'step');
    else steps[i].removeAttribute('aria-current');
  });
  back.hidden = index === 0;
  next.textContent = index === last ? 'Instalar Kairos' : 'Continuar';
  byId('account').textContent = 'admin · ' + fields.namedItem('email').value.trim();
  byId('chosen').textContent = provider.selectedOptions[0].textContent +
    (provider.value === 'off' ? '' : ' · ' + fields.namedItem('model').value);
  pages[index].querySelector('h1').focus();
}
function chooseProvider() {
  const local = provider.value === 'local';
  const off = provider.value === 'off';
  byId('generation').hidden = byId('generation').disabled = off;
  byId('endpoint').hidden = !local;
  fields.namedItem('endpoint').required = local;
  fields.namedItem('endpoint').disabled = !local;
  fields.namedItem('key').required = !local && !off;
  fields.namedItem('key').value = '';
  const model = fields.namedItem('model');
  model.value = '';
  const cloud = provider.value === 'opencode';
  byId('opencode').hidden = !cloud;
  if (cloud) model.setAttribute('list', 'chat-models');
  else model.removeAttribute('list');
  model.placeholder = cloud ? 'ID de modelo, por ejemplo kimi-k3' : '';
}
provider.addEventListener('change', chooseProvider);
chooseProvider();
back.onclick = () => go(index - 1);
async function waitReady() {
  form.reset();
  form.hidden = document.querySelector('nav').hidden = true;
  byId('done').hidden = false;
  for (let i = 0; i < 60; i++) {
    await new Promise(resolve => setTimeout(resolve, 1500));
    try {
      const response = await fetch('/health/ready', {cache: 'no-store', signal: AbortSignal.timeout(4000)});
      if (response.ok && (await response.json()).status === 'ready') {
        location.replace('/app/');
        return;
      }
    } catch { /* The API restarts once after configuration. */ }
  }
  byId('done').querySelector('h1').textContent = 'El portal tarda en responder';
  byId('done').querySelector('a').hidden = false;
}
form.onsubmit = async event => {
  event.preventDefault();
  if (next.disabled) return;
  error.textContent = '';
  for (const field of pages[index].querySelectorAll('input,select')) if (!field.reportValidity()) return;
  const data = Object.fromEntries(new FormData(form));
  if (!usable) { error.textContent = byId('address').textContent; return; }
  if (index === memory && data.provider === 'opencode' && (data.model.trim().endsWith('-free') || data.model.includes('/'))) {
    error.textContent = 'Usa el ID de un modelo de pago sin prefijo de proveedor.'; return;
  }
  if (index === memory && data.provider !== 'off' && !data.answers && !data.extract) {
    error.textContent = 'Selecciona al menos una función o desactiva la generación.'; return;
  }
  if (index < last) { go(index+1); return; }
  next.disabled = back.disabled = true;
  try {
    const result = await fetch('/setup/finish', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
    if (result.ok) { await waitReady(); return; }
    error.textContent = (await result.json()).error || 'Vuelve a abrir el portal para comprobar el estado.';
  } catch {
    error.textContent = 'No se pudo confirmar la instalación. Vuelve a abrir el portal para comprobar el estado.';
  }
  next.disabled = back.disabled = false;
};

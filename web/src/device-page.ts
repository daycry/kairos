import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { connectEntry, devicePage } from './connect-page.ts';
import { googleEntry } from './entry-pages.ts';
import { button, el, field, fieldError, formatError, formError, submitButton } from './portal-ui.ts';

/** A code as the program shows it (`XXXX-XXXX`), from what somebody wrote or an address brings, or '' when it cannot be one. The rule of `typed_user_code` in the server, which decides. */
function deviceCode(text: string): string {
  const letters = text.toUpperCase().replace(/[-\s]/g, '');
  return /^[BCDFGHJKLMNPQRSTVWXZ]{8}$/.test(letters) ? letters.slice(0, 4) + '-' + letters.slice(4) : '';
}

/** The address keeps the code and nothing else, so it comes back from Google; '' takes it out. */
function keepInAddress(code: string): void {
  const address = devicePage + (code ? '?user_code=' + code : '');
  if (location.pathname + location.search !== address) history.replaceState(null, '', address);
}

/**
 * The user writes the code that a program without a browser shows (CA-40), and then answers it as any other application. Whoever wants to deceive the user sends the link with the code
 * already in it, so opening the page only fills the field: nothing is sent until the user does it (R21).
 */
export function deviceEntry(api: MemoryApi): HTMLElement {
  const box = el('div', 'connect-page');

  function show(title: string, ...content: HTMLElement[]): void {
    const heading = el('h2', '', title); heading.tabIndex = -1;
    box.replaceChildren(heading, ...content); heading.focus(); heading.scrollIntoView({ block: 'start' }); // with its warning
  }
  function signIn(code: string): void {
    keepInAddress(code);
    show('Conectar un equipo sin navegador', el('p', 'muted', 'Entra con tu cuenta de Google para escribir el código que muestra el programa. Después volverás a esta página.'), googleEntry(api));
  }
  function again(): void { keepInAddress(''); void open(''); }

  async function open(code: string, notice = ''): Promise<void> {
    show('Conectar un equipo sin navegador', el('p', 'muted', 'Comprobando tu sesión…'));
    try { ask(code, (await api.authenticate()).actor.username ?? '', notice); }
    catch (error) {
      if (error instanceof MemoryApiError && error.status === 401) signIn(code);
      else show('No se puede comprobar tu sesión', el('p', 'field-error', formatError(error)), button('Volver a intentar', () => void open(code, notice), 'button secondary'));
    }
  }

  function ask(filled: string, username: string, notice: string): void {
    const form = el('form'); form.noValidate = true;
    const input = field(form, 'Código', { name: 'user_code', value: filled, hint: 'Son 8 letras. Da igual escribirlas en mayúsculas o minúsculas, con guion o sin él.' }) as HTMLInputElement;
    input.className = 'device-code'; input.autocomplete = 'off'; input.spellcheck = false; input.setAttribute('autocapitalize', 'characters');
    const wrong = el('p', 'field-error'); form.firstElementChild!.append(wrong);
    const report = fieldError(input, wrong);
    input.addEventListener('input', () => report());
    const send = submitButton(form, 'Continuar');
    const status = formError(form); status.textContent = notice;
    const account = el('p', 'muted'); account.append(el('span', '', 'Le darás acceso con tu cuenta: '), el('bdi', '', username));
    form.addEventListener('submit', event => { event.preventDefault(); void verify(); });
    show('Conectar un equipo sin navegador', el('p', 'connect-warning', 'Escribe solo un código que te haya dado un programa que acabas de iniciar tú. Si alguien te ha enviado este enlace o un código, cierra esta página.'), account, form);

    async function verify(): Promise<void> {
      if (send.disabled) return;
      status.textContent = '';
      const code = deviceCode(input.value);
      if (!code) { report('El código tiene 8 letras, sin vocales. Cópialo tal como lo muestra el programa.'); return; }
      report(); input.value = code; input.disabled = send.disabled = true; status.textContent = 'Comprobando el código…';
      try {
        const requestId = await api.verifyDeviceCode(code);
        keepInAddress(code);
        box.replaceChildren(connectEntry(api, requestId, { code, account: username, over: () => keepInAddress(''), again, changed: () => void open(code, 'Ahora estás con otra cuenta. Comprueba cuál es y vuelve a continuar.') }));
      } catch (error) {
        const failure = error instanceof MemoryApiError ? error : undefined;
        if (failure?.status === 401) { signIn(code); return; }
        // Another tab entered again: the code was not looked for.
        if (failure?.status === 403) { await open(code, 'Tu sesión ha cambiado. Comprueba la cuenta y vuelve a continuar.'); return; }
        input.disabled = send.disabled = false; status.textContent = '';
        if (failure?.status === 404) { report('Este código no sirve: puede estar mal escrito, haber caducado o haberse respondido ya. Compruébalo o pide otro en el programa.'); return; }
        const minutes = Math.ceil(((failure?.retryAt ?? 0) - Date.now()) / 60_000);
        status.textContent = failure?.code === 'too_many_codes' ? `${failure.message} Podrás volver a intentarlo en ${minutes === 1 ? '1 minuto' : `${minutes} minutos`}.` : formatError(error);
        send.focus(); status.scrollIntoView({ block: 'nearest' });
      }
    }
  }

  const code = deviceCode(new URLSearchParams(location.search).get('user_code') ?? '');
  keepInAddress(code);
  void open(code);
  return box;
}

import type { MemoryApi } from './memory-api.ts';
import { button, el, formatError } from './portal-ui.ts';

/** What `/login?error=` may say. The code comes from the URL, so only a known one gets its text; nothing of the URL is shown. */
const loginErrors: Record<string, string> = {
  access_denied: 'No se pudo entrar con esa cuenta de Google. Pide acceso al administrador.',
  email_unverified: 'Google no ha verificado el correo de esa cuenta. Verifícalo y vuelve a intentarlo.',
  google_unavailable: 'Google no responde. Espera un momento y vuelve a intentarlo.',
  oidc_not_configured: 'El acceso con Google no está configurado en este servidor.',
  rate_limited: 'Demasiados intentos fallidos. Espera unos minutos antes de volver a intentarlo.',
};

/** The error the callback of Google left in the address, once: the address is cleaned, so a reload does not repeat it. */
export function takeLoginError(): string {
  if (location.pathname !== '/login') return '';
  const code = new URLSearchParams(location.search).get('error');
  if (code === null) return '';
  history.replaceState(null, '', '/login');
  return Object.hasOwn(loginErrors, code) ? loginErrors[code] : 'No se pudo completar el acceso con Google. Vuelve a intentarlo.';
}

const maxReturnTo = 512; // MAX_RETURN_TO of the server, which goes to /app for a longer one

/** «Entrar con Google»: the server gives the address of Google and the browser goes there (never a link: DC-02). */
export function googleEntry(api: MemoryApi, error = ''): HTMLElement {
  const box = el('div', 'google-entry');
  const status = el('p', 'form-status', error); status.setAttribute('role', 'status');
  const enter = button('Entrar con Google', () => void start(), 'button secondary');
  async function start(): Promise<void> {
    enter.disabled = true; status.textContent = 'Abriendo Google…';
    try {
      const inPortal = location.pathname === '/app' || location.pathname.startsWith('/app/');
      const page = location.pathname + location.search;
      const target = new URL(await api.googleStart(inPortal && page.length <= maxReturnTo ? page : '/app'));
      if (target.origin !== 'https://accounts.google.com') throw new Error('No se pudo abrir Google. Vuelve a intentarlo.');
      location.assign(target.href);
    } catch (failure) { status.textContent = formatError(failure); enter.disabled = false; }
  }
  box.append(enter, status);
  return box;
}

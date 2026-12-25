import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { button, el, formatError } from './portal-ui.ts';

/** What `/login?error=` may say. The code comes from the URL, so only a known one gets its text; nothing of the URL is shown. */
const loginErrors: Record<string, string> = {
  access_denied: 'No se pudo entrar con esa cuenta de Google. Pide acceso al administrador.',
  already_registered: 'Esa cuenta de Google ya tiene un usuario en Kairos. Entra con ella; la invitación sigue sin usarse.',
  email_unverified: 'Google no ha verificado el correo de esa cuenta. Verifícalo y vuelve a intentarlo.',
  google_unavailable: 'Google no responde. Espera un momento y vuelve a intentarlo.',
  invitation_invalid: 'La invitación ya no sirve: puede estar usada, revocada o caducada. Pide otra al administrador.',
  invitation_other_account: 'La invitación es para otra cuenta de Google. Vuelve a abrir el enlace y elige la cuenta del correo invitado.',
  oidc_not_configured: 'El acceso con Google no está configurado en este servidor.',
  rate_limited: 'Demasiados intentos fallidos. Espera unos minutos antes de volver a intentarlo.',
};

/** The error the callback of Google left in the address, once: the address is cleaned, so a reload does not repeat it. */
export function takeLoginError(): string {
  if (location.pathname !== '/login') return '';
  const code = new URLSearchParams(location.search).get('error');
  if (code === null) return '';
  history.replaceState(history.state, '', '/login'); // with the place that the portal wrote in this step
  return Object.hasOwn(loginErrors, code) ? loginErrors[code] : 'No se pudo completar el acceso con Google. Vuelve a intentarlo.';
}

const invitePage = '/app/invite';

/** Whether this page is the one of an invitation, and its token when the link is whole. The fragment never reaches the server; it is taken out of the address (and of the history of the tab)
 * before anything else runs, and the token stays in the memory of the page: a reload needs the link again. */
export function takeInvitation(): { token: string } | undefined {
  if (location.pathname !== invitePage) return undefined;
  const token = location.hash.slice(1);
  if (token || location.search) history.replaceState(history.state, '', invitePage);
  return { token: /^kinv_[A-Za-z0-9_-]{43}$/.test(token) ? token : '' };
}

const maxReturnTo = 512; // MAX_RETURN_TO of the server, which goes to /app for a longer one

/** «Entrar con Google»: the server gives the address of Google and the browser goes there (never a link: DC-02). */
export function googleEntry(api: MemoryApi, error = '', invitation = ''): HTMLElement {
  const box = el('div', 'google-entry');
  const status = el('p', 'form-status', error); status.setAttribute('role', 'status');
  const enter = button(invitation ? 'Aceptar con Google' : 'Entrar con Google', () => void start());
  async function start(): Promise<void> {
    enter.disabled = true; status.textContent = 'Abriendo Google…';
    const inPortal = location.pathname === '/app' || location.pathname.startsWith('/app/');
    const page = location.pathname + location.search;
    const returnTo = !invitation && inPortal && page.length <= maxReturnTo ? page : '/app';
    try {
      const target = new URL(await api.googleStart(returnTo, invitation));
      if (target.origin !== 'https://accounts.google.com') throw new Error('No se pudo abrir Google. Vuelve a intentarlo.');
      location.assign(target.href);
    } catch (failure) {
      if (failure instanceof MemoryApiError && failure.publicUrl) {
        // This host is not the one Google returns to. The token of an invitation goes in the fragment, as in its link: it reaches no server and no log, and that page takes it out of the address.
        status.textContent = 'Abriendo la dirección pública de Kairos. Pulsa allí otra vez el botón…';
        location.assign(failure.publicUrl + (invitation ? invitePage + '#' + invitation : returnTo));
        return;
      }
      status.textContent = formatError(failure); enter.disabled = false;
    }
  }
  // «Back» from Google may bring this same page, frozen when it left.
  const back = (event: PageTransitionEvent): void => {
    if (!enter.isConnected) window.removeEventListener('pageshow', back);
    else if (event.persisted && enter.disabled) { enter.disabled = false; status.textContent = ''; }
  };
  window.addEventListener('pageshow', back);
  box.append(enter, status);
  return box;
}

/** The page of an invitation (DC-03). Accepting it is a login with Google that carries the token in the body of its first request. */
export function inviteEntry(api: MemoryApi, token: string): HTMLElement[] {
  if (!token) return [el('h2', '', 'Abre otra vez el enlace'), el('p', 'muted', 'Falta el código de la invitación. Vuelve a abrir el enlace completo que te enviaron; si no lo tienes, pide otro al administrador.')];
  return [el('h2', '', 'Te han invitado a Kairos'), el('p', 'muted', 'Acepta con tu cuenta de Google. Se creará tu usuario con el correo de esa cuenta y un proyecto personal.'), googleEntry(api, '', token)];
}

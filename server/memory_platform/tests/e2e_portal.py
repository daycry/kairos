"""Real browser E2E within a build-owned local PostgreSQL/HTTP environment.

QA_BLOB stdout records export evidence without Docker daemon volume access.
No sleeps/networkidle in browser assertions; selectors use accessible names.
M-01 / T-89 shares the four access cases. Starting at login, Tab reaches the
controls, Enter activates buttons and Space toggles checkboxes. Snapshots show
the focus ring and redact the one-time key. Visual review remains a manual step.
`.github/workflows/e2e.yml` runs it every night, on demand and in the pull requests that change it.
"""
import base64
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import traceback
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit
import uuid
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright, expect
from memory_platform import config
from memory_platform.tests import e2e_fixture
from memory_platform.tests.e2e_fixture import start, BASE

OUT=Path('/qa')
results=[]
running='start'  # the case in course: whose are the messages of the console
console=[]
# The portal is tried with the limits of a default installation (`config.LIMIT_SETTINGS`). Only the two that count per minute refill faster, because this harness loads in two seconds the
# pages that a person loads in a minute: with the real pace, `/v1/auth/me` (12 a minute) refuses it. The size of each burst, the streams, the quota and the reads at once are the real ones.
PACE = 30
PER_MINUTE = ('rate_limit_per_minute', 'rate_limit_identity_per_minute')
PATIENCE = 20_000  # ms an assertion waits: entering with Google takes more than the 5 s of Playwright on a loaded machine
GOOGLE = None  # the simulated provider of the fixture (`oidc_stub.GoogleStub`), set by `main`

# What a form says. The search of a memory inside it has a message of its own.
SAID = '.form-status:not(.memory-picker *)'


def only_the_visits(page):
    """The browser keeps nothing but two dates for each account: when it was last here, and when the visit before ended (T-08)."""
    kept = page.evaluate('Object.entries(localStorage)')
    assert all(re.fullmatch(r'kairos:visit:[0-9a-f-]{36}', key) for key, _ in kept), kept
    assert all(set(value) <= {'seen', 'before'} and all(type(date) is int for date in value.values()) for value in (json.loads(text) for _, text in kept)), kept


def harness_limits():
    return {name: value * PACE if name in PER_MINUTE else value for name, value in config.limit_settings({}).items()}


# What no picture shows, because the pictures are published with the run: the one-time token, the invitation link and the code of a device. The first two are in a modal dialog, over which the
# mask of Playwright is not drawn: the style takes the colour of their text away.
UNREAD = 'textarea[name=new-key], textarea[name=invite-link], .device-code { color: transparent !important; }'


def picture(page, **options):
    """The only way to a picture of a page."""
    return page.screenshot(style=UNREAD, **options)


def snapshot(page, name):
    path = OUT / (name + '.jpg')
    picture(page, path=str(path), type='jpeg', quality=25, full_page=False)
    if path.stat().st_size > 25000:
        picture(page, path=str(path), type='jpeg', quality=10, full_page=False)
    return path.name


def capture(page, name, full_page=True):
    """A screen that a person reads afterwards, on a computer and at 375 px, and that does not scroll sideways in either. The run has no network and only the data of the test."""
    size = page.viewport_size
    for suffix, viewport in (('', {'width': 1280, 'height': 900}), ('-phone', {'width': 375, 'height': 812})):
        page.set_viewport_size(viewport)
        fits(page)
        for asked in page.locator('.memory-ask:visible').all():
            asked.scroll_into_view_if_needed()
        if full_page:
            page.evaluate('scrollTo(0, 0)')  # of a page left half way down, the whole picture draws the fixed header and the skip link over its middle
        picture(page, path=str(OUT / (name + suffix + '.jpg')), type='jpeg', quality=70, full_page=full_page)
    page.set_viewport_size(size)


def watched(context):
    """A context whose pages keep what the browser says: an error of a script, or a line of the console that is an error or a warning."""
    def said(kind, text, url=''):
        console.append({'case': running, 'kind': kind, 'text': text[:600], 'url': url})
    context.on('weberror', lambda failure: said('pageerror', str(failure.error)))
    context.on('console', lambda message: said(message.type, message.text, (message.location or {}).get('url', '')) if message.type in ('error', 'warning') else None)
    return context


def check(name, function, page):
    global running
    running = name
    try:
        function()
        result={'title':name,'status':'passed'}
    except Exception as exc:
        result={'title':name,'status':'failed','error':str(exc)[:1600]}
        ours=[line for frame in traceback.extract_tb(exc.__traceback__) if frame.filename==__file__ for line in (f'{frame.name}:{frame.lineno}: {frame.line}',)]
        print('QA_FAILED '+name+'\n'+'\n'.join(ours)+'\n'+str(exc)[:2400],flush=True)
    if page:
        result['screenshot'] = snapshot(page, name)
    results.append(result)
    print('QA_CASE '+json.dumps({k:v for k,v in result.items() if k!='error'},ensure_ascii=False),flush=True)

def at_google(page, user):
    """The page of Google never loads: the browser that goes there is sent back as `user`."""
    page.unroute('https://accounts.google.com/**')
    page.route('https://accounts.google.com/**', lambda route: route.fulfill(status=302, headers={'Location': GOOGLE.sign_in_as(user, route.request.url)}))


def login(page,user='alice', *, keyboard=False):
    at_google(page, user)
    page.goto(BASE+'/app/?project=project-a')
    submit = button(page, 'Entrar con Google')
    if keyboard:
        activate(submit)
    else:
        submit.click()
    expect(page.get_by_role('button',name='Salir',exact=True)).to_be_visible()

def run_browser(store,admin):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        context=watched(browser.new_context(viewport={'width':1280,'height':900},locale='es-ES',timezone_id='Europe/Madrid'))
        context.tracing.start(screenshots=True,snapshots=True,sources=True)
        page=context.new_page()
        requests=[]
        page.on('request',lambda r:requests.append(r.url))
        def public_site():
            page.goto(BASE+'/')
            expect(page.locator('h1')).to_contain_text('El contexto adecuado.')
            assert page.locator('#memory-app').count()==0
            assert 'Kairos' in page.locator('body').inner_text()
            assert not any('/memory-api/' in url or 'memory-map-' in url for url in requests)
            page.get_by_role('navigation',name='Navegación principal',exact=True).get_by_role('link',name='Documentación',exact=True).click()
            expect(page).to_have_url(BASE+'/docs/')
            expect(page.locator('h1')).to_contain_text('Todo lo necesario')
            for href in page.locator('.docs-navigation a').evaluate_all('(links)=>links.map(a=>a.getAttribute("href"))'):
                assert page.locator(href).count()==1
            assert not any('/memory-api/' in url for url in requests)
            for asset in ('kairos-logo.png', 'kairos-logo-dark.png', 'kairos-symbol.png'):
                response=context.request.get(BASE+'/brand/'+asset)
                assert response.status==200 and response.body().startswith(b'\x89PNG\r\n\x1a\n')
            page.goto(BASE+'/')
            page.keyboard.press('Tab')
            expect(page.get_by_role('link',name='Ir al contenido',exact=True)).to_be_focused()
            page.keyboard.press('Enter')
            expect(page).to_have_url(BASE+'/#contenido')
        check('E2E-08-public-home-docs-private-boundary',public_site,page)
        def public_mobile():
            page.set_viewport_size({'width':375,'height':812})
            page.goto(BASE+'/')
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            summary=page.locator('.mobile-navigation > summary')
            summary.click()
            mobile=page.get_by_role('navigation',name='Navegación móvil',exact=True)
            expect(mobile.get_by_role('link',name='Documentación',exact=True)).to_be_visible()
            summary.press('Escape')
            expect(mobile).not_to_be_visible()
            expect(summary).to_be_focused()
            summary.click()
            mobile.get_by_role('link',name='Documentación',exact=True).click()
            expect(page.locator('h1')).to_contain_text('Todo lo necesario')
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            page.goto(BASE+'/')
        check('E2E-09-public-mobile-menu-keyboard',public_mobile,page)
        page.set_viewport_size({'width':1280,'height':900})
        def public_login():
            page.goto(BASE+'/')
            page.get_by_role('link',name='Iniciar sesión',exact=False).first.click()
            expect(page).to_have_url(BASE+'/app/')
            expect(page.locator('input[type=password]')).to_have_count(0)
            at_google(page, 'alice')
            page.get_by_role('button',name='Entrar con Google',exact=True).click()
            expect(page.get_by_role('heading',name='Inicio',exact=True)).to_be_visible()
            page.get_by_role('button',name='Salir',exact=True).click()
        check('E2E-10-home-login-home-default',public_login,page)
        root=watched(browser.new_context(viewport={'width':1280,'height':900},locale='es-ES',timezone_id='Europe/Madrid')).new_page()
        def as_admin(view):
            """«Diagnóstico» of the global administrator, in its own browser."""
            if root.url=='about:blank':
                login(root,'fixture-admin')
            root.goto(BASE+'/portal.html?project=project-a&view='+view)
            return root
        def auth():
            login(page)
            assert all('SECRETO B' not in x for x in [page.locator('body').inner_text()])
            assert context.cookies()[0]['httpOnly']
            only_the_visits(page)
            assert not any('memory-map-' in url or '3d-force' in url for url in requests)
            assert context.request.post(BASE+'/memory-api/v1/search',data={'project_ids':['project-a'],'q':''}).status==403
            me=context.request.get(BASE+'/memory-api/v1/auth/me').json()
            headers={'Origin':'http://invalid.local','X-CSRF-Token':me['csrf_token']}
            assert context.request.post(BASE+'/memory-api/v1/search',data={'project_ids':['project-a'],'q':''},headers=headers).status==403
            headers['Origin']=BASE
            assert context.request.post(BASE+'/memory-api/v1/search',data={'project_ids':['project-b'],'q':''},headers=headers).status==404
            page.reload()
            expect(page.get_by_role('button',name='Salir',exact=True)).to_be_visible()
        check('E2E-01-auth-acl-reload',auth,page)
        def portal_menu():
            menu=lambda target,names:expect(target.locator('.navigation .nav-item span:last-child')).to_have_text(names)
            shown=lambda target,view,tab=None:expect(target.locator('[data-tab][aria-current=page]' if tab else f'[data-view={view}][aria-current=page]')).to_have_attribute('data-tab' if tab else 'data-view',tab or view)
            entries=['Inicio','Buscar','Memoria','Trabajo','Sesiones','Proyecto']
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            shown(page,'memory')
            menu(page,entries)
            for old,view,tab in [('observations','memory','memories'),('memory','memory','memories'),('rules','memory','rules'),('history','memory','memories'),('activity','sessions',None),
                                 ('corpora','search','ask'),('map','search','map'),('settings','project','capture'),('account','account',None),('operations','home',None)]:
                page.goto(BASE+f'/portal.html?view={old}&project=project-a#main')
                shown(page,view)
                if tab:
                    shown(page,view,tab)
                assert page.url.endswith('#main') and 'project=project-a' in page.url, page.url
            expect(page.get_by_text('Diagnóstico es solo para quien administra Kairos.',exact=True)).to_be_visible()
            # Back and forward, with the focus on what opens.
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            page.locator('[data-tab=rules]').click()
            expect(page.locator('[data-tab=rules]')).to_be_focused()
            page.locator('[data-view=sessions]').click()
            expect(page.locator('#main')).to_be_focused()
            expect(page).to_have_title('Sesiones · Kairos')
            page.go_back()
            shown(page,'memory','rules')
            expect(page).to_have_title('Reglas · Memoria · Kairos')
            page.go_forward()
            shown(page,'sessions')
            # On a phone: every view of the administrator fits, and the menu closes when one opens.
            as_admin('home')
            menu(root,[*entries[:3],'Revisión',*entries[3:],'Diagnóstico'])  # the administrator may validate; alice may not
            root.set_viewport_size({'width':375,'height':812})
            for view in ('home','search','memory','review','work','sessions','project','diagnostics'):
                button(root,'Menú').click()
                root.locator(f'[data-view={view}]').click()
                shown(root,view)
                expect(button(root,'Menú')).to_have_attribute('aria-expanded','false')
                for index in range(root.locator('[data-tab]').count()):
                    root.locator('[data-tab]').nth(index).click()
                    assert root.evaluate('document.documentElement.scrollWidth <= innerWidth'),(view,index)
                assert root.evaluate('document.documentElement.scrollWidth <= innerWidth'),view
            root.locator('[data-tab=operations]').click()
            snapshot(root,'E2E-08-diagnostics-phone')
            root.set_viewport_size({'width':1280,'height':900})
            as_admin('diagnostics&tab=health')
            expect(root.get_by_role('heading',name='Trabajos por estado',exact=True)).to_be_visible()
        check('E2E-08-seven-entries-redirects',portal_menu,page)
        def work_board():
            from memory_platform.agent_store import AgentStore
            with store.transaction() as c:
                alice = c.execute("SELECT id FROM memory.actors WHERE username='alice'").fetchone()
            service = AgentStore(store)
            service.work_write({'id': alice['id'], 'credential_type': 'bootstrap'}, 'project-a', 'Entrega: "\u00c1rbol" \U0001f333',
                               {'task': 'Conservar nota:uno,dos', 'status': 'doing'}, 'qa-work-1', 0)
            page.goto(BASE+'/portal.html?project=project-a&view=work')
            expect(page.locator('[data-tab=team]')).to_have_attribute('aria-current', 'page')
            page.locator('[data-tab=mine]').click()
            expect(page.get_by_role('heading', name='Trabajo', exact=True)).to_be_visible()
            expect(page.get_by_role('heading', name='Entrega: "\u00c1rbol" \U0001f333', exact=True)).to_be_visible()
            search = page.get_by_role('searchbox', name='Buscar trabajo', exact=True)
            search.fill('arbol')
            expect(page.get_by_text('Conservar nota:uno,dos', exact=True)).to_be_visible()
            search.fill('')
            page.get_by_text('Ver tareas y detalles', exact=True).click()
            expect(page.get_by_text('Conservar nota:uno,dos', exact=True)).to_be_visible()
            page.get_by_role('button', name='Completar', exact=True).click()
            expect(page.get_by_text('1 de 1 tareas finalizadas', exact=True)).to_be_visible()
            page.reload()
            expect(page.get_by_text('1 de 1 tareas finalizadas', exact=True)).to_be_visible()
            page.get_by_role('combobox', name='Estado del trabajo', exact=True).select_option('doing')
            expect(page.get_by_role('heading', name='Sin coincidencias', exact=True)).to_be_visible()
            page.get_by_role('combobox', name='Estado del trabajo', exact=True).select_option('done')
            expect(page.get_by_role('heading', name='Entrega: "\u00c1rbol" \U0001f333', exact=True)).to_be_visible()
            page.locator('[data-view=memory]').click()
        check('E2E-11-work-mcp-domain-ui-persistence',work_board,page)
        def note():
            page.get_by_role('button',name='Nueva memoria',exact=False).click()
            d=page.get_by_role('dialog')
            # Inspect the real rendered controls before interacting.
            assert d.get_by_label('Proyecto',exact=True).evaluate('(s)=>s.tagName')=='SELECT'
            d.get_by_label('Título',exact=True).fill('Prueba <b>literal</b> ñ, memoria')
            d.get_by_label('Contenido y contexto aplicable',exact=True).fill('Evidencia sintética sin secretos. Persistencia después de recarga.')
            unfold_advanced(d)
            d.get_by_label('Sesión de origen',exact=True).fill('qa-session')
            d.get_by_label('Etiquetas',exact=True).fill('coma, conservada\nUnicode ñ')
            d.get_by_label('Categoría',exact=True).fill('Arquitectura')
            d.get_by_role('button',name='Guardar memoria',exact=True).click()
            expect(d.locator(SAID)).to_contain_text('Recibido')
            page.keyboard.press('Escape')
            expect(d).not_to_be_visible()
            page.locator('[data-view=memory]').click()
            expect(page.get_by_text('Prueba <b>literal</b> ñ, memoria',exact=True)).to_be_visible()
            page.reload()
            expect(page.get_by_text('Prueba <b>literal</b> ñ, memoria',exact=True)).to_be_visible()
            assert page.locator('b').count()==0
        check('E2E-02-note-persistence-unicode',note,page)
        def capture_off():
            page.goto(BASE+'/portal.html?project=capture-off&view=memory')
            page.get_by_role('button',name='Nueva memoria',exact=False).click()
            d=page.get_by_role('dialog')
            expect(d).to_contain_text('Captura desactivada')
            d.get_by_label('Título',exact=True).fill('Nota que no debe transmitirse')
            d.get_by_label('Contenido y contexto aplicable',exact=True).fill('No guardar con captura off')
            unfold_advanced(d)
            d.get_by_label('Sesión de origen',exact=True).fill('off-session')
            submitted=[]
            listener=lambda request:submitted.append(request.url) if request.url.endswith('/v1/events') else None
            page.on('request',listener)
            d.get_by_role('button',name='Guardar memoria',exact=True).click()
            expect(d.locator(SAID)).to_contain_text('captura está desactivada')
            assert submitted==[]
            page.remove_listener('request',listener)
            page.keyboard.press('Escape')
        check('E2E-02-capture-off-no-transmission',capture_off,page)
        def correction_delete():
            from memory_platform.tests.test_store import event
            import uuid
            original=event('project-a',generate=False,payload={'title':'Aprendizaje anterior QA','content':'Regla antigua sintética'})
            store.ingest_event(admin,original)
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            page.get_by_role('button',name='Nueva memoria',exact=False).click()
            d=page.get_by_role('dialog')
            d.get_by_label('Título',exact=True).fill('Corrección vigente QA')
            d.get_by_label('Contenido y contexto aplicable',exact=True).fill('La regla vigente usa leases.')
            unfold_advanced(d)
            d.get_by_label('Tipo de memoria',exact=True).select_option('correction')
            d.get_by_label('Sesión de origen',exact=True).fill('qa-correction')
            d.get_by_label('Problema observado',exact=True).fill('Regla antigua incompleta')
            d.get_by_label('Corrección o decisión',exact=True).fill('Usar leases')
            d.get_by_label('Evidencia',exact=True).fill('fixture://correction')
            d.get_by_label('Memoria que corrige (opcional)',exact=True).fill('Aprendizaje anterior QA')
            d.get_by_role('button',name='Buscar memoria',exact=True).click()
            d.get_by_role('button',name='Aprendizaje anterior QA',exact=True).click()
            assert d.locator('input[name=supersedes]').input_value()==original['item_id']
            assert 'validated' not in d.get_by_label('Estado de validación',exact=True).evaluate('(s)=>Array.from(s.options).map(o=>o.value)')
            d.get_by_role('button',name='Guardar memoria',exact=True).click()
            expect(d.locator(SAID)).to_contain_text('Recibido')
            page.keyboard.press('Escape')
            page.reload()
            current=page.get_by_role('article').filter(has=page.get_by_role('heading',name='Corrección vigente QA',exact=True))
            expect(page.get_by_role('heading',name='Aprendizaje anterior QA',exact=True)).to_have_count(0)
            corrected=next(row for row in store.list_notes(admin,'project-a',100) if row['title']=='Corrección vigente QA')
            current.get_by_role('button',name='Corrección vigente QA',exact=True).click()
            d=page.get_by_role('dialog')
            expect(d.locator('.memory-chain')).to_contain_text('Sustituye a')
            expect(d.get_by_role('button',name='Aprendizaje anterior QA',exact=True)).to_be_visible()
            d.get_by_role('button',name='Retirar',exact=True).click()
            d.get_by_role('button',name='Confirmar retirada',exact=True).click()
            expect(d.get_by_role('status')).to_contain_text('Retirada recibida')
            page.keyboard.press('Escape')
            page.reload()
            expect(page.get_by_role('heading',name='Corrección vigente QA',exact=True)).to_have_count(0)
            # Retry the original event cannot make its superseded version current.
            store.ingest_event(admin,original)
            assert not any(n['item_id']==original['item_id'] for n in store.search_items(admin,['project-a']))
            from memory_platform.errors import Conflict
            try:
                store.ingest_event(admin,event('project-a',item_id=corrected['item_id'],version=3,generate=False))
            except Conflict:
                pass
            else:
                raise AssertionError('Tombstone unexpectedly resurrected')
            # What was retired is still in the log of events, closed until it is asked for. Its row says it is gone, without title or link (T-14).
            as_admin('diagnostics&tab=events')
            root.get_by_label('Filtrar elementos cargados',exact=True).fill('Corrección vigente QA')
            logged=root.get_by_role('article').first
            expect(logged.get_by_role('heading',name='Memoria retirada o borrada',exact=True)).to_be_visible()
            expect(logged.locator('.title-button')).to_have_count(0)
            expect(logged.get_by_role('heading',name='Corrección vigente QA',exact=True)).not_to_be_visible()
            logged.get_by_text('Ver contenido',exact=True).click()
            expect(logged.get_by_role('heading',name='Corrección vigente QA',exact=True)).to_be_visible()
            expect(logged).to_contain_text('La memoria está retirada: este es el texto que llegó entonces.')
        check('E2E-03-correction-authority-tombstone',correction_delete,page)
        def search_context():
            page.goto(BASE+'/portal.html?project=project-a&view=search')
            page.get_by_label('¿Qué necesitas resolver?',exact=True).fill('fencing')
            page.locator('.search-panel').get_by_role('button',name='Buscar',exact=True).click()
            expect(page.get_by_role('heading',name='Fuentes recuperadas',exact=True)).to_be_visible()
            episodic=page.get_by_role('article').filter(has=page.get_by_text('Memoria',exact=True))
            source=episodic.get_by_role('button',name='Decisión de origen',exact=True)
            expect(source).to_be_visible()
            source.click()
            expect(page.get_by_role('dialog')).to_contain_text('fixture://source-a')
            page.keyboard.press('Escape')
            page.locator('[data-tab=context]').click()
            expect(page.get_by_label('¿Qué necesitas resolver?',exact=True)).to_have_value('fencing')
            page.get_by_role('button',name='Preparar contexto para la tarea',exact=True).click()
            expect(page.get_by_role('heading',name='Contexto para tu tarea',exact=True)).to_be_visible()
            expect(page.get_by_text('Comprueba la evidencia antes de aplicar un aprendizaje',exact=True)).to_be_visible()
            assert 'SECRETO B' not in page.locator('body').inner_text()
        check('E2E-04-real-search-context-source',search_context,page)
        def fault_retry():
            page.route('**/memory-api/v1/notes?*',lambda route:route.abort('failed'))
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            expect(page.get_by_role('button',name='Reintentar carga',exact=True)).to_be_visible()
            page.unroute('**/memory-api/v1/notes?*')
            page.get_by_role('button',name='Reintentar carga',exact=True).click()
            expect(page.get_by_text('Decisión de origen',exact=True)).to_be_visible()
        check('E2E-04-injected-network-error-real-retry',fault_retry,page)
        def sessions_history():
            page.goto(BASE+'/portal.html?project=project-a&view=sessions')
            expect(page.get_by_role('heading',name='Sesiones',exact=True)).to_be_visible()
            expect(page.get_by_text('synthetic-session',exact=True)).to_be_visible()
            page.get_by_role('button',name='Ver memoria de esta sesión',exact=True).first.click()
            expect(page.get_by_role('dialog')).to_be_visible()
            page.keyboard.press('Escape')
            page.get_by_role('button',name='Ver resumen',exact=True).first.click()
            expect(page.get_by_role('dialog')).to_contain_text('memorias guardadas')
            page.keyboard.press('Escape')
            as_admin('diagnostics&tab=events')
            expect(root.locator('.timeline-card').first).to_be_visible()
        check('E2E-03-sessions-history-provenance',sessions_history,page)
        def mapa():
            page.goto(BASE+'/portal.html?project=project-a&view=map')
            expect(page.get_by_role('button',name='Decisión de origen',exact=True)).to_be_visible()
            expect(page.locator('canvas')).to_be_visible(timeout=20000)
            assert 'SECRETO B' not in page.locator('body').inner_text()
            page.get_by_role('button',name='Decisión de origen',exact=True).click()
            expect(page.get_by_role('dialog')).to_contain_text('La proyección requiere fencing.')
            page.keyboard.press('Escape')
            expect(page.get_by_role('dialog')).not_to_be_visible()
        check('E2E-04-native-map-webgl-details',mapa,page)
        def mobile():
            page.set_viewport_size({'width':375,'height':812})
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            expect(page.get_by_role('button',name='Menú',exact=True)).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.get_by_role('button',name='Menú',exact=True).click()
            expect(page.get_by_label('Filtrar proyectos',exact=True)).to_be_visible()
            page.get_by_label('Filtrar proyectos',exact=True).fill('inexistente')
            expect(page.get_by_role('complementary').get_by_text('Proyecto Alfa',exact=True)).not_to_be_visible()
        check('M-01-mobile-bounds-menu-filter',mobile,page)
        def operations():
            page.set_viewport_size({'width':1280,'height':900})
            as_admin('operations')
            failed=root.locator('.job-card').filter(has_text='Fallido')
            expect(failed.first).to_be_visible()
            state=root.get_by_role('combobox',name='Estado de las operaciones',exact=True)
            state.select_option('succeeded')
            expect(failed).to_have_count(0)
            state.select_option('failed')
            expect(failed.first).to_be_visible()
            expect(root.get_by_role('button',name='Reintentar',exact=True).first).to_be_visible()
        check('E2E-05-real-pg-failed-job',operations,root)
        def visitor(user,view='home'):
            """Another person, in a browser of their own."""
            target=watched(browser.new_context(viewport={'width':1280,'height':900},locale='es-ES',timezone_id='Europe/Madrid')).new_page()
            login(target,user)
            target.goto(BASE+'/portal.html?project=project-a&view='+view)
            return target
        def home():
            # Who may write retries from the notice itself; the operations are only for the administrator.
            page.goto(BASE+'/app/?project=project-a')
            expect(page.get_by_role('heading',name='Inicio',exact=True)).to_be_visible()
            notices=page.locator('.home-notices')
            expect(notices).to_contain_text('fallido')
            expect(notices.get_by_text('Reintentar',exact=True)).to_be_visible()
            notices.get_by_text('Ver la causa',exact=True).first.click()
            expect(notices.locator('.home-causes li').first).to_be_visible()
            expect(notices.get_by_text('Revisar',exact=True)).to_have_count(0)
            for name in ('Pendiente de ti','Desde tu última visita','Trabajo en curso','Accesos rápidos'):
                expect(page.get_by_role('heading',name=name,exact=True)).to_be_visible()
            # Who only reads has nothing to do about it, and no notice.
            reading=visitor('reader')
            expect(reading.get_by_role('heading',name='Pendiente de ti',exact=True)).to_be_visible()
            expect(reading.locator('.home-notices')).to_have_count(0)
            reading.context.close()
            # The administrator is taken to the operations that failed, and is asked before the capture is turned on.
            as_admin('home')
            root.locator('.home-notices').get_by_text('Revisar',exact=True).click()
            expect(root.get_by_role('combobox',name='Estado de las operaciones',exact=True)).to_have_value('retryable')
            root.goto(BASE+'/app/')
            row=root.locator('.home-notices li').filter(has_text='Captura apagada')
            row.get_by_text('Activar',exact=True).click()
            expect(root.get_by_role('dialog')).to_contain_text('Captura apagada')
            root.keyboard.press('Escape')
            expect(row.get_by_role('button')).to_be_focused()
            assert store.get_policy(admin,'capture-off')['capture_mode']=='off'
            # Nothing of a project one cannot read, and the question goes to Buscar without being written in the address.
            page.goto(BASE+'/app/')
            expect(page.get_by_role('heading',name='Pendiente de ti',exact=True)).to_be_visible()
            assert 'Privado Beta' not in page.locator('body').inner_text()
            only_the_visits(page)
            page.get_by_label('¿Qué necesitas saber?',exact=True).fill('fencing')
            page.keyboard.press('Enter')
            expect(page.get_by_label('¿Qué necesitas resolver?',exact=True)).to_have_value('fencing')
            assert 'fencing' not in page.url
            # The keyboard alone retries; without notices there is no block.
            page.goto(BASE+'/app/?project=project-a')
            page.locator('.home-notices').get_by_role('button').first.focus()
            page.keyboard.press('Enter')
            confirm=page.get_by_role('dialog').get_by_role('button',name='Confirmar',exact=True)
            confirm.focus()
            page.keyboard.press('Enter')
            expect(page.locator('.home-status')).to_contain_text('En marcha otra vez')
            expect(page.locator('.home-status')).to_be_focused()
            expect(page.locator('.home-notices')).to_have_count(0)
            page.set_viewport_size({'width':375,'height':812})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            snapshot(page,'E2E-07-home-phone')
            page.set_viewport_size({'width':1280,'height':900})
        check('E2E-07-home-notices',home,page)
        def retry_batch():
            # T-07 of ready-for-vps: the notice retries what failed with one write, whatever the number of jobs.
            made=[str(uuid.uuid4()) for _ in range(3)]
            with store.transaction() as c:
                before=[row['id'] for row in c.execute("SELECT id FROM memory.jobs WHERE project_id='project-a' AND state='failed'").fetchall()]
                for job in made:
                    c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state,error_code) "
                              "VALUES(%s,'project-a',%s,1,'synthetic','item','e2e-batch','upsert','failed','synthetic_unavailable')",(job,str(uuid.uuid4())))
            page.goto(BASE+'/app/?project=project-a')
            asked=[]
            listen=lambda request: asked.append((request.method,request.url.split('/memory-api')[-1])) if '/v1/jobs' in request.url else None
            page.on('request',listen)
            page.locator('.home-notices').get_by_text('Reintentar',exact=True).click()
            page.get_by_role('dialog').get_by_role('button',name='Confirmar',exact=True).click()
            expect(page.locator('.home-status')).to_contain_text('En marcha otra vez')
            page.remove_listener('request',listen)
            assert asked==[('POST','/v1/jobs/retry')],asked
            with store.transaction() as c:
                states={row['state'] for row in c.execute('SELECT state FROM memory.jobs WHERE id=ANY(%s)',(made,)).fetchall()}
                assert states=={'pending'},states
                # As it was: other checks need the job that failed in this project.
                c.execute('DELETE FROM memory.jobs WHERE id=ANY(%s)',(made,))
                c.execute("UPDATE memory.jobs SET state='failed' WHERE id=ANY(%s)",(before,))
        check('E2E-07-home-retry-in-one-request',retry_batch,page)
        def written_before():
            """What the cases wrote until now was there before the next page opens: it is not new for whoever opens it."""
            with store.transaction() as c:
                c.execute("UPDATE memory.events SET created_at=created_at-interval '1 minute' WHERE project_id='project-a'")
        def pagination():
            from memory_platform.tests.test_store import event
            for index in range(55):
                store.ingest_event(admin,event('project-a',generate=False,payload={'title':f'Página sintética {index:02d}','content':'Contenido sintético para cursor real'}))
            written_before()
            expected=len(store.list_notes(admin,'project-a',100))
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            activity=page.get_by_role('region',name='Actividad en vivo',exact=True)
            expect(activity.get_by_text('Actividad en vivo conectada',exact=True)).to_be_visible(timeout=10000)
            expect(page.get_by_role('article')).to_have_count(50)
            more=page.get_by_role('button',name='Cargar más',exact=True)
            expect(more).to_be_visible()
            more.click()
            expect(page.get_by_role('article')).to_have_count(expected)
            expect(more).not_to_be_visible()
            titles=page.get_by_role('article').get_by_role('heading',level=3).all_text_contents()
            assert len(titles)==len(set(titles))
        check('E2E-06-real-pg-pagination',pagination,page)
        def activity_live():
            from memory_platform.tests.test_store import event
            written_before()
            reads=[]
            page.on('request',lambda r:reads.append(r.url) if '/v1/notes?' in r.url else None)
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            activity=page.get_by_role('region',name='Actividad en vivo',exact=True)
            expect(activity.get_by_text('Actividad en vivo conectada',exact=True)).to_be_visible(timeout=10000)
            expect(page.get_by_role('heading',name='Nueva memoria recibida por SSE',exact=True)).to_have_count(0)
            # The newest first: a later date, not the identifier, puts it on the first real 50-row page.
            store.ingest_event(admin,event('project-a',occurred_at='2026-11-05T10:00:00Z',generate=False,payload={'title':'Nueva memoria recibida por SSE','content':'Actualización automática desde PostgreSQL real'}))
            expect(page.get_by_role('heading',name='Nueva memoria recibida por SSE',exact=True)).to_be_visible(timeout=15000)
            expect(activity.get_by_text('Memoria actualizada con la actividad recibida',exact=True)).to_be_visible()
            # The connection starts with the whole history of the project, which the list already had: only what was written later reads it again.
            assert len(reads)==2,reads
            # Inicio waits for the person, and says that there is something new only when there is.
            written_before()
            page.goto(BASE+'/portal.html?project=project-a&view=home')
            expect(activity.get_by_text('Actividad en vivo conectada',exact=True)).to_be_visible(timeout=10000)
            expect(page.get_by_role('heading',name='Pendiente de ti',exact=True)).to_be_visible()
            expect(activity.get_by_role('button',name='Actualizar vista',exact=True)).not_to_be_visible()
            store.ingest_event(admin,event('project-a',occurred_at='2026-11-05T11:00:00Z',generate=False,payload={'title':'Otra recibida por SSE','content':'Aviso en Inicio'}))
            expect(activity.get_by_text('Hay actividad nueva',exact=True)).to_be_visible(timeout=15000)
            activity.get_by_role('button',name='Actualizar vista',exact=True).click()
            expect(activity.get_by_text('Hay actividad nueva',exact=True)).to_have_count(0)
        check('E2E-07-real-sse-memory-refresh',activity_live,page)
        def one_card():
            from memory_platform.tests.test_store import event
            title='Ficha única QA'
            # The newest of the project, the ones written in the portal today included: the review starts with it.
            now=datetime.now(timezone.utc)
            written=[event('project-a',generate=False,session_id='qa-ficha',event_type='learning',occurred_at=(now-timedelta(seconds=3-version)).isoformat(),
                           payload={'title':title,'content':f'Texto de la versión {version} <b>literal</b>','evidence':['fixture://ficha'],'validation_status':'unverified'}) for version in (1,2,3)]
            for version,value in enumerate(written,1):
                store.ingest_event(admin,{**value,'item_id':written[0]['item_id'],'version':version})
            def opened(target,name=title):
                target.get_by_role('button',name=name,exact=True).first.click()
                card=target.get_by_role('dialog').locator('.memory-card')
                expect(card.locator('.memory-versions button')).to_have_text(['v3','v2','v1'])
                return card
            seen=[]
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            card=opened(page)
            for said in ('Sin validar','Versión 3','fixture','qa-ficha','fixture://ficha'):
                expect(card).to_contain_text(said)
            assert card.locator('b, a').count()==0
            expect(card.get_by_role('button',name='Validar',exact=True)).to_have_count(0)
            expect(card.get_by_role('button',name='Corregir',exact=True)).to_be_visible()
            seen.append(card.inner_text())
            card.get_by_role('button',name='v1',exact=True).click()
            expect(card).to_contain_text('Texto de la versión 1')
            expect(card.get_by_role('button',name='Corregir',exact=True)).not_to_be_visible()
            card.get_by_role('button',name='qa-ficha',exact=True).click()
            expect(page.get_by_role('heading',name='Sesiones',exact=True)).to_be_visible()
            page.get_by_role('button',name='Ver memoria de esta sesión',exact=True).click()
            page.get_by_role('dialog').get_by_role('button',name=title,exact=True).click()
            card=page.locator('.memory-card')
            expect(card.locator('.memory-versions button')).to_have_text(['v3','v2','v1'])
            seen.append(card.inner_text())
            page.goto(BASE+'/portal.html?project=project-a&view=search')
            page.get_by_label('¿Qué necesitas resolver?',exact=True).fill(title)
            page.locator('.search-panel').get_by_role('button',name='Buscar',exact=True).click()
            seen.append(opened(page).inner_text())
            assert len(set(seen))==1, seen
            reading=visitor('reader','memory')
            card=opened(reading)
            for name in ('Validar','Corregir','Retirar'):
                expect(card.get_by_role('button',name=name,exact=True)).to_have_count(0)
            reading.context.close()
            # From Inicio, by who may validate: the next version, without the whole form.
            validating=visitor('connect-user')
            validating.get_by_text('Revisar una a una',exact=True).click()
            d=validating.get_by_role('dialog')
            expect(d.get_by_role('heading',name=title,exact=True)).to_be_visible()
            d.get_by_role('button',name='Validar',exact=True).click()
            expect(d.get_by_label('Título',exact=True)).to_have_count(0)
            d.get_by_role('button',name='Confirmar validación',exact=True).click()
            # The next one, or the end: this one is not offered again.
            expect(d.get_by_text('Ahora es la versión 4')).to_be_visible()
            expect(d.get_by_role('heading',name=title,exact=True)).to_have_count(0)
            d.get_by_role('button',name='Cerrar',exact=True).click()
            validating.goto(BASE+'/portal.html?project=project-a&view=memory')
            validating.get_by_role('button',name=title,exact=True).first.click()
            expect(d.locator('.memory-versions button')).to_have_text(['v4','v3','v2','v1'])
            current=next(row for row in store.list_notes(admin,'project-a',100) if row['item_id']==written[0]['item_id'])
            assert (current['version'],current['validation_status'],current['content'])==(4,'validated','Texto de la versión 3 <b>literal</b>'),current
            validating.set_viewport_size({'width':375,'height':812})
            assert d.evaluate('(node)=>node.scrollWidth<=node.clientWidth')
            snapshot(validating,'E2E-09-card-phone')
            validating.context.close()
        check('E2E-09-one-memory-card',one_card,page)
        def logout():
            page.goto(BASE+'/app/')
            page.get_by_role('button',name='Salir',exact=True).click()
            expect(page.get_by_role('button',name='Entrar con Google',exact=True)).to_be_visible()
            page.reload()
            expect(page.get_by_role('button',name='Entrar con Google',exact=True)).to_be_visible()
            assert context.request.get(BASE+'/memory-api/v1/auth/me').status==401
            login(page,'reader')
            expect(page.get_by_role('button',name='Nueva memoria',exact=False)).to_have_count(0)
            me=context.request.get(BASE+'/memory-api/v1/auth/me').json()
            headers={'Origin':BASE,'X-CSRF-Token':me['csrf_token']}
            from memory_platform.tests.test_store import event
            assert context.request.post(BASE+'/memory-api/v1/events',data=event('project-a',generate=False),headers=headers).status==403
        check('E2E-01-logout-readonly-ui',logout,page)
        def diagnosis_titles():
            """E2E-06 of memory-learning: a failed job is recognised by the name of its memory, without reading an identifier."""
            from memory_platform.tests.test_store import event
            alive=event('project-a',generate=False,payload={'title':'Memoria viva del diagnóstico','content':'Texto sintético de la memoria viva.'})
            gone=event('project-a',generate=False,payload={'title':'Memoria que se retira del diagnóstico','content':'Texto sintético de la retirada.'})
            for value in (alive,gone):
                store.ingest_event(admin,value)
            store.ingest_event(admin,event('project-a',item_id=gone['item_id'],version=2,event_type='delete',generate=False))
            jobs={}
            with store.transaction() as c:
                for value in (alive,gone):
                    jobs[value['item_id']]=str(uuid.uuid4())
                    c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state,error_code) "
                              "VALUES(%s,'project-a',%s,1,'synthetic','item','e2e','upsert','failed','synthetic_unavailable')",(jobs[value['item_id']],value['item_id']))
            root.set_viewport_size({'width':1280,'height':900})
            root.context.grant_permissions(['clipboard-read','clipboard-write'])
            as_admin('diagnostics')
            root.get_by_role('combobox',name='Estado de las operaciones',exact=True).select_option('failed')
            card=root.locator(f'.job-card[data-row="project-a:{jobs[alive["item_id"]]}"]')
            removed=root.locator(f'.job-card[data-row="project-a:{jobs[gone["item_id"]]}"]')
            expect(removed.get_by_role('heading',name='Memoria retirada o borrada',exact=True)).to_be_visible()
            expect(removed.locator('.title-button')).to_have_count(0)
            assert 'Memoria que se retira' not in root.locator('.list-area').text_content()
            link=card.get_by_role('button',name='Memoria viva del diagnóstico',exact=True)
            expect(card.get_by_text(alive['item_id'])).not_to_be_visible()
            link.focus()
            place=root.evaluate('scrollY')
            root.keyboard.press('Enter')
            expect(root.get_by_role('dialog')).to_contain_text('Texto sintético de la memoria viva.')
            root.keyboard.press('Escape')
            expect(link).to_be_focused()
            assert root.evaluate('scrollY')==place
            card.get_by_text('Datos técnicos',exact=True).focus()
            root.keyboard.press('Enter')
            expect(card.get_by_text(alive['item_id'])).to_be_visible()
            card.get_by_role('button',name=f'Copiar elemento: {alive["item_id"]}',exact=True).press('Enter')
            expect(card.get_by_role('status').filter(has_text='Copiado.')).to_have_count(1)
            assert root.evaluate('navigator.clipboard.readText()')==alive['item_id']
            card.scroll_into_view_if_needed()
            snapshot(root,'E2E-06-diagnosis-desktop')
            root.set_viewport_size({'width':375,'height':812})
            card.scroll_into_view_if_needed()
            assert root.evaluate('document.documentElement.scrollWidth <= innerWidth')
            snapshot(root,'E2E-06-diagnosis-phone')
            removed.scroll_into_view_if_needed()
            snapshot(root,'E2E-06-diagnosis-phone-removed')
            link.click()
            expect(root.get_by_role('dialog')).to_contain_text('Texto sintético de la memoria viva.')
            assert root.evaluate('document.documentElement.scrollWidth <= innerWidth')
            root.keyboard.press('Escape')
            for tab,kind in (('events','.timeline-card'),('deliveries','.activity-card')):
                root.locator(f'[data-tab={tab}]').click()
                expect(root.locator(kind).filter(has=root.get_by_role('button',name='Memoria viva del diagnóstico',exact=True)).first).to_be_visible()
                assert root.evaluate('document.documentElement.scrollWidth <= innerWidth'),tab
                snapshot(root,f'E2E-06-diagnosis-{tab}-phone')
            root.set_viewport_size({'width':1280,'height':900})
            # A live reading neither moves the page to the row that has the focus nor changes the control that has it.
            root.locator('[data-tab=deliveries]').click()
            expect(root.get_by_text('Actividad en vivo conectada',exact=True)).to_be_visible()
            far=root.locator('.activity-card').nth(6)
            far.get_by_text('Datos técnicos',exact=True).click()
            copy=far.get_by_role('button',name=re.compile('^Copiar referencia: '))
            copy.focus()
            label=copy.get_attribute('aria-label')
            root.evaluate('scrollTo(0,0)')
            store.ingest_event(admin,event('project-a',generate=False,payload={'title':'Entrega que llega mientras se mira','content':'Texto sintético.'}))
            expect(root.get_by_role('button',name='Entrega que llega mientras se mira',exact=True)).to_be_visible()
            expect(root.get_by_role('button',name=label,exact=True)).to_be_focused()
            assert root.evaluate('scrollY')==0
            # The text of an event of something retired, and of an earlier version: folded, and said for what it is.
            then=event('project-a',generate=False,payload={'title':'Versiones del diagnóstico: la primera','content':'Lo que decía la primera versión.'})
            store.ingest_event(admin,then)
            store.ingest_event(admin,event('project-a',item_id=then['item_id'],version=2,generate=False,payload={'title':'Versiones del diagnóstico: la de ahora','content':'Lo que dice hoy.'}))
            root.locator('[data-tab=events]').click()
            for name,needle,note in (('retired','Memoria que se retira del diagnóstico','La memoria está retirada: este es el texto que llegó entonces.'),
                                     ('earlier','Versiones del diagnóstico','Este es el texto que llegó entonces, no el de hoy.')):
                root.get_by_label('Filtrar elementos cargados',exact=True).fill(needle)
                card=root.locator('.timeline-card').filter(has_text=note)
                expect(card).to_have_count(1)
                expect(card.get_by_text(note,exact=True)).not_to_be_visible()
                card.get_by_text('Ver contenido',exact=True).click()
                expect(card.get_by_text(note,exact=True)).to_be_visible()
                capture(root,'E2E-06-content-'+name)
        check('E2E-06-diagnosis-titles',diagnosis_titles,root)
        context.tracing.stop(path=str(OUT/'trace.zip'))
        browser.close()

def run_feature_views(store, admin):
    """Real browser/API/PG; only the provider reply is a synthetic fixture."""
    from memory_platform.tests.test_store import event
    source = event('project-a', generate=False, payload={
        'title': 'Asterion: "Árbol" 🌳', 'content': 'Asterion preserves quoted evidence before projection.',
        'category': 'Asterion / API', 'tags': ['nota:uno,dos', 'dijo:"sí"'], 'source': {'uri': 'fixture://asterion'}})
    store.ingest_event(admin, source)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox', '--disable-dev-shm-usage'])
        context = watched(browser.new_context(viewport={'width': 1280, 'height': 900}, locale='es-ES'))
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page(); login(page)

        def corpus():
            page.goto(BASE+'/portal.html?project=project-a&view=corpora')
            if page.locator('.corpus-builder').get_attribute('open') is None:
                page.get_by_text('Crear una selección de memorias', exact=True).click()
            page.get_by_label('Nombre de la selección', exact=True).fill('Asterion QA')
            page.get_by_label('Palabras de las memorias (opcional)', exact=True).fill('Asterion')
            page.get_by_role('button', name='Crear selección', exact=True).click()
            expect(page.get_by_text('Selección guardada. Prepárala antes de preguntar.', exact=True)).to_be_visible()
            page.get_by_role('button', name='Preparar corpus', exact=True).click()
            expect(page.get_by_text('Generación preparada. Puedes enviar una pregunta.', exact=True)).to_be_visible()
            page.get_by_label('Pregunta sobre este corpus', exact=True).fill('Asterion')
            page.get_by_role('button', name='Enviar al modelo', exact=True).click()
            expect(page.get_by_role('heading', name='Respuesta generada · Sin validar', exact=True)).to_be_visible()
            expect(page.locator('.corpus-answers article').last).to_be_focused()
            assert page.locator('.corpus-builder').get_attribute('open') is None
            expect(page.locator('blockquote')).to_contain_text('Asterion preserves quoted evidence')
            page.get_by_label('Pregunta sobre este corpus', exact=True).fill('Why?')
            page.get_by_role('button', name='Enviar al modelo', exact=True).click()
            expect(page.locator('.corpus-answers article')).to_have_count(2)
            revised = {**source, 'event_id': str(uuid.uuid4()), 'version': 2,
                       'payload': {**source['payload'], 'content': 'Asterion preserves revised evidence before projection.'}}
            store.ingest_event(admin, revised)
            page.get_by_role('button', name='Actualizar selección de fuentes', exact=True).click()
            expect(page.get_by_role('button', name='Enviar al modelo', exact=True)).to_be_disabled()
            expect(page.locator('.corpus-controls')).to_contain_text('Generación 2')
            page.get_by_role('button', name='Preparar corpus', exact=True).click()
            expect(page.get_by_role('button', name='Enviar al modelo', exact=True)).to_be_enabled()
        check('A06-corpus-grounded-followup-refresh', corpus, page)

        def rules():
            page.goto(BASE+'/portal.html?project=project-a&view=rules')
            page.get_by_role('button', name='Nueva regla', exact=True).click()
            page.get_by_label('Título', exact=True).fill('Asterion rule: "sí", árbol 🌳')
            page.get_by_label('Contenido y contexto aplicable', exact=True).fill('Text <script>must stay text</script>')
            unfold_advanced(page.locator('.memory-form'))
            page.get_by_label('Sesión de origen', exact=True).fill('asterion-rules')
            page.get_by_role('button', name='Guardar memoria', exact=True).click()
            # The receipt stays in the dialog; the announcement gives way to the one of the list, read again behind it.
            expect(page.get_by_role('dialog').locator(SAID)).to_contain_text('Recibido · Versión 1')
            page.get_by_role('button', name='Cerrar', exact=True).click()
            page.get_by_role('button', name='Actualizar', exact=True).click()
            expect(page.get_by_role('heading', name='Asterion rule: "sí", árbol 🌳', exact=True)).to_be_visible()
            expect(page.locator('.list-area script')).to_have_count(0)
            page.goto(BASE+'/portal.html?project=project-a&view=observations&category=Asterion%20%2F%20API')
            expect(page.get_by_role('heading', name='Asterion: "Árbol" 🌳', exact=True)).to_be_visible()
            page.goto(BASE+'/portal.html?project=project-a&view=activity')
            page.get_by_role('button', name='Ver entregas', exact=True).first.click()
            expect(page.get_by_role('dialog').locator('.activity-card').first).to_be_visible()
        check('A06-rules-observations-category-activity', rules, page)

        def team():
            page.goto(BASE+'/portal.html?project=project-a&view=work')
            page.get_by_text('Guardar una tarea', exact=True).click()
            page.get_by_label('Lista', exact=True).fill('Asterion team')
            page.get_by_label('Tarea', exact=True).fill('Conservar: "sí", árbol 🌳')
            page.get_by_label('Responsable (referencia de texto, opcional)', exact=True).fill('Inés')
            page.get_by_role('button', name='Guardar tarea', exact=True).click()
            expect(page.get_by_role('heading', name='Asterion team', exact=True)).to_be_visible()
            page.reload()
            expect(page.get_by_role('heading', name='Asterion team', exact=True)).to_be_visible()
            page.get_by_text('Ver tareas y detalles', exact=True).last.click()
            expect(page.get_by_text('Responsable: Inés', exact=True)).to_be_visible()
        check('A06-manual-team-work-persistence', team, page)
        context.tracing.stop(path=str(OUT/'A06-feature-trace.zip')); browser.close()


API = BASE + '/memory-api/v1'


def button(scope, name):
    return scope.get_by_role('button', name=name, exact=True)


def tab_to(target):
    """Reach a control by actual sequential navigation, including inside native dialogs."""
    expect(target).to_be_visible()
    expect(target).to_be_enabled()
    # Allow wrapping past the fixture directory and the native datetime segments.
    # Locator.press() would move focus itself and hide an unreachable control.
    for _ in range(100):
        if target.evaluate('element => element === document.activeElement'):
            expect(target).to_be_focused()
            assert target.evaluate("""element => {
                const style = getComputedStyle(element);
                return element.matches(':focus-visible') && parseFloat(style.outlineWidth) > 0
                    && !['none', 'hidden'].includes(style.outlineStyle);
            }"""), f'Missing keyboard focus indicator on {target}'
            if target.evaluate("el => el.matches('input, textarea, select')"):
                assert target.evaluate('el => [...el.labels].some(label => label.textContent.trim())'), f'Unlabelled {target}'
            return
        target.page.keyboard.press('Tab')
    raise AssertionError(f'Could not reach {target} with Tab')


def activate(control):
    tab_to(control)
    control.page.keyboard.press('Enter')


def type_field(field, value):
    tab_to(field)
    field.page.keyboard.press('Control+a')
    field.page.keyboard.type(value)


def unfold_advanced(form):
    """The technical fields of a new memory are folded, with a value each."""
    advanced = form.locator('.form-advanced')
    expect(advanced).not_to_have_attribute('open', '')
    activate(advanced.locator('summary'))
    expect(advanced).to_have_attribute('open', '')


def toggle(field):
    tab_to(field)
    field.page.keyboard.press('Space')


def access_row(page, name):
    return page.locator('.access-row').filter(has=page.get_by_role('heading', name=name, exact=True))


def select_projects(form, projects):
    for field in form.locator('input[name=project_ids]').all():
        tab_to(field)
        if field.is_checked() != (field.get_attribute('value') in projects):
            field.page.keyboard.press('Space')
    for value in projects:
        expect(form.locator(f'input[name=project_ids][value="{value}"]')).to_be_checked()


def choose(field, label):
    """An option of a native list, by its text and with the keyboard."""
    tab_to(field)
    field.page.keyboard.press('Home')
    for _ in range(field.locator('option').all_inner_texts().index(label)):
        field.page.keyboard.press('ArrowDown')
    expect(field.locator('option:checked')).to_have_text(label)


def open_tab(page, view, tab):
    activate(page.locator(f'[data-view={view}]'))
    activate(page.locator(f'[data-tab={tab}]'))


def confirm(page):
    dialog = page.get_by_role('dialog')
    expect(dialog).to_be_visible()
    activate(button(dialog, 'Confirmar'))
    expect(dialog).not_to_be_visible()


def account_flow(page, other, _client):
    login(page, 'account-user', keyboard=True)
    login(other, 'account-user', keyboard=True)
    activate(page.locator('[data-view=account]'))
    sessions = page.locator('.session-row')
    expect(sessions).to_have_count(2)
    expect(sessions.filter(has_text='Sesión actual')).to_have_count(1)
    identities = page.locator('.identity-row')
    expect(identities).to_have_count(1)
    expect(identities).to_contain_text('account-user@example.invalid')
    expect(page.locator('input[type=password]')).to_have_count(0)
    snapshot(page, 'E2E-02-identities')
    activate(button(page, 'Cerrar las demás sesiones'))
    expect(page.get_by_role('dialog')).to_be_visible()
    assert other.request.get(API + '/auth/me').status == 200
    confirm(page)
    expect(sessions).to_have_count(1)
    expect(sessions).to_contain_text('Sesión actual')
    assert other.request.get(API + '/auth/me').status == 401
    assert page.request.get(API + '/auth/me').status == 200


def close_key_notice(page):
    notice = page.locator('textarea[name=new-key]')
    expect(notice).to_have_count(1)
    expect(notice).to_be_visible()
    token = notice.input_value()
    assert token
    tab_to(notice)
    tab_to(button(page.get_by_role('dialog'), 'Copiar token'))
    activate(button(page.get_by_role('dialog'), 'Cerrar'))
    expect(notice).to_have_count(0)
    assert token not in page.content()
    return token


def key_status(client, token):
    # No browser cookies in this API context. Only the fixture key can authorize this read.
    return client.get(API + '/projects', headers={'Authorization': 'Bearer ' + token}).status


def keys_flow(page, _other, client):
    login(page, 'project-manager', keyboard=True)
    open_tab(page, 'project', 'connect')
    activate(page.locator('summary', has_text='Otro programa, o una automatización'))
    endpoint = page.locator('input[name=agent-endpoint]')
    tab_to(endpoint)
    expect(endpoint).to_have_value(BASE)
    tab_to(button(page, 'Copiar dirección'))
    activate(page.locator('[data-tab=keys]'))
    expect(access_row(page, 'fixture-read')).to_be_visible()
    form = page.locator('#create-key')
    expect(form.locator('input[name=expires_at], input[name=scopes]')).to_have_count(0)
    type_field(form.locator('input[name=name]'), 'selection-check')
    select_projects(form, [])
    activate(button(form, 'Crear token'))
    invalid = form.get_by_role('group', name='Proyectos permitidos', exact=True)
    expect(invalid).to_have_attribute('aria-invalid', 'true')
    expect(invalid).to_be_focused()
    tokens = {}
    for name, level, days in [('permanent', 'Lectura y escritura', '90 días'), ('temporary', 'Lectura', '365 días')]:
        type_field(form.locator('input[name=name]'), name)
        select_projects(form, ['project-a'])
        choose(form.locator('select[name=level]'), level)
        choose(form.locator('select[name=ttl_days]'), days)
        activate(button(form, 'Crear token'))
        tokens[name] = close_key_notice(page)
        assert tokens[name].startswith('mpo_')
        row = access_row(page, name)
        expect(row).to_contain_text('Permisos: ' + level)
        expect(row).not_to_contain_text('Sin caducidad')
        expect(row).to_contain_text('Sin uso registrado')
    original = tokens['permanent']
    assert key_status(client, original) == 200
    activate(button(page, 'Actualizar lista'))
    permanent = access_row(page, 'permanent')
    expect(permanent).to_contain_text('Último uso')
    expect(permanent).not_to_contain_text('Sin uso registrado')
    expect(permanent.locator('input[name=grace_seconds]')).to_have_value('86400')
    tab_to(permanent.locator('input[name=grace_seconds]'))
    snapshot(page, 'E2E-03-expiry-and-last-use')
    activate(button(permanent, 'Cambiar por un token nuevo'))
    expect(page.locator('textarea[name=new-key]')).to_be_visible()
    snapshot(page, 'E2E-03-one-time-notice')
    replacement = close_key_notice(page)
    assert replacement != original
    assert key_status(client, original) == key_status(client, replacement) == 200
    expect(access_row(page, 'permanent')).to_have_count(2)
    temporary = access_row(page, 'temporary')
    type_field(temporary.locator('input[name=grace_seconds]'), '0')
    activate(button(temporary, 'Cambiar por un token nuevo'))
    expect(page.get_by_role('dialog')).to_be_visible()
    assert key_status(client, tokens['temporary']) == 200
    activate(button(page.get_by_role('dialog'), 'Confirmar'))
    immediate = close_key_notice(page)
    assert key_status(client, tokens['temporary']) == 401
    assert key_status(client, immediate) == 200
    activate(button(access_row(page, 'fixture-read'), 'Revocar'))
    confirm(page)
    activate(page.locator('summary', has_text='Revocados'))
    expect(access_row(page, 'fixture-read')).to_contain_text('Revocada')
    expect(page.locator('textarea[name=new-key]')).to_have_count(0)


def sharing_flow(page, other, _client):
    """E2E-06 of the identity-oauth test plan (CA-10, CA-11, CA-12, CA-66): a project of one's own is shared, and handed on, without giving more than the level says."""
    everything = ['publish', 'read', 'validate', 'write']

    def access(person):
        return person.request.get(API + '/auth/me').json()['capabilities']['projects'].get('shared-e2e')

    login(page, 'share-owner', keyboard=True)
    activate(page.locator('[data-view=project]'))
    expect(page.locator('[data-tab=share]')).to_have_count(0)  # nothing to administer yet
    type_field(page.locator('input[name=id]'), 'No válido')
    assert not page.locator('input[name=id]').evaluate('field => field.validity.valid'), 'the browser checks it before it is sent'
    type_field(page.locator('input[name=id]'), 'shared-e2e')
    type_field(page.locator('input[name=title]'), 'Compartido')
    activate(button(page, 'Crear proyecto'))
    expect(page.locator('body')).to_contain_text('Proyecto creado')
    activate(page.locator('[data-tab=share]'))
    expect(access_row(page, 'share-owner')).to_contain_text('Propietario')
    expect(access_row(page, 'share-owner').get_by_role('button')).to_have_count(0)

    login(other, 'share-member', keyboard=True)
    assert access(other) is None
    who = page.locator('input[name=member]')
    type_field(who, 'share-member@example.invalid')
    choose(page.locator('form', has=who).locator('select[name=member-level]'), 'Lectura')
    activate(button(page, 'Dar acceso'))
    row = access_row(page, 'share-member')
    expect(row).to_contain_text('Lectura')
    assert access(other)['permissions'] == ['read'] and not access(other).get('share')
    snapshot(page, 'E2E-06-shared')

    choose(row.locator('select[name=member-level]'), 'Lectura y escritura')
    activate(button(row, 'Cambiar nivel'))
    expect(row).to_contain_text('Lectura y escritura. ')
    assert sorted(access(other)['permissions']) == everything and not access(other).get('share'), 'a level never gives admin'

    activate(button(row, 'Quitar acceso'))
    expect(page.get_by_role('dialog')).to_contain_text('en su próxima petición')
    assert access(other) is not None
    confirm(page)
    expect(row).to_have_count(0)
    assert access(other) is None

    type_field(who, 'share-member@example.invalid')
    activate(button(page, 'Dar acceso'))
    expect(row).to_be_visible()
    activate(button(page, 'Ofrecer el proyecto'))
    confirm(page)
    expect(button(page, 'Retirar la oferta')).to_be_visible()
    assert access(page).get('owner') and not access(other).get('owner'), 'nothing changes until it is accepted'
    snapshot(page, 'E2E-06-offered')

    other.goto(BASE + '/app/')
    activate(button(other, 'Ver la oferta'))
    activate(button(other, 'Aceptar el proyecto'))
    expect(other.locator('body')).to_contain_text('ya es tuyo')
    expect(access_row(other, 'share-member')).to_contain_text('Propietario')
    assert access(other)['owner'] and access(other)['share']
    snapshot(other, 'E2E-06-accepted')

    # The former owner still administers, and cannot remove the new one: no button, and the API refuses it.
    activate(button(page, 'Actualizar la lista'))
    expect(row).to_contain_text('Propietario')
    expect(row.get_by_role('button')).to_have_count(0)
    me = page.request.get(API + '/auth/me').json()
    owner = page.request.get(API + '/users/lookup?q=share-member').json()['actor_id']
    refused = page.request.delete(API + '/projects/shared-e2e/members/' + owner, headers={'Origin': BASE, 'X-CSRF-Token': me['csrf_token']})
    assert (refused.status, refused.json()['error']['code']) == (409, 'project_owner')

    # Both work in it: what one saves, the other one reads. The reads above renewed the CSRF token of this session: the page asks for the new one.
    activate(page.locator('[data-tab=capture]'))
    mode = page.locator('select[name=capture_mode]')
    choose(mode, 'Resúmenes y aprendizajes')
    activate(button(page, 'Guardar política'))
    expect(page.locator('main')).to_contain_text('Política guardada.')
    other.goto(BASE + '/portal.html?project=shared-e2e&view=memory')
    activate(other.get_by_role('button', name='Nueva memoria'))
    form = other.locator('.memory-form')
    type_field(form.get_by_label('Título', exact=True), 'Acuerdo del equipo')
    type_field(form.get_by_label('Contenido y contexto aplicable', exact=True), 'Lo que decide el nuevo propietario')
    unfold_advanced(form)
    type_field(form.get_by_label('Sesión de origen', exact=True), 'qa-shared')
    activate(button(form, 'Guardar memoria'))
    expect(other.get_by_role('dialog').locator(SAID)).to_contain_text('Recibido')
    activate(button(other.get_by_role('dialog'), 'Cerrar'))
    activate(page.locator('[data-view=memory]'))
    expect(page.get_by_role('button', name='Acuerdo del equipo', exact=True)).to_be_visible()

    # Offered back and refused: it stays where it was.
    open_tab(other, 'project', 'share')
    activate(button(other, 'Ofrecer el proyecto'))
    confirm(other)
    expect(button(other, 'Retirar la oferta')).to_be_visible()
    page.set_viewport_size({'width': 375, 'height': 812})
    page.goto(BASE + '/app/')
    activate(button(page, 'Ver la oferta'))
    decline = button(page, 'Rechazar')
    expect(decline).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    snapshot(page, 'E2E-06-offered-back-phone')
    activate(decline)
    expect(page.locator('main')).to_contain_text('Oferta rechazada.')
    expect(page.locator('main :focus')).to_have_count(1)
    assert access(other)['owner'] and not access(page).get('owner')
    page.set_viewport_size({'width': 1280, 'height': 900})

    # The new owner takes the former one out, who has the project open: the next thing it does says so, and the project is gone.
    page.goto(BASE + '/portal.html?project=shared-e2e&view=project&tab=share')
    expect(access_row(page, 'share-owner')).to_contain_text('Tú')
    activate(button(other, 'Actualizar la lista'))
    expect(other.locator('main')).to_contain_text('Lista actualizada.')  # the list is painted again: a key pressed before would be lost
    former = access_row(other, 'share-owner')
    expect(former).to_contain_text('Administra')
    activate(button(former, 'Quitar acceso'))
    confirm(other)
    expect(former).to_have_count(0)
    expect(other.locator('main')).to_contain_text('Acceso quitado a «share-owner».')
    assert access(page) is None
    activate(button(page, 'Actualizar la lista'))
    expect(page.locator('.project-list')).not_to_contain_text('Compartido')
    expect(page.locator('[data-tab=share]')).to_have_count(0)
    assert page.request.get(API + '/notes?project_id=shared-e2e').status == 404
    snapshot(page, 'E2E-06-taken-out')


def connect_agent_flow(page, _other, _client):
    """E2E-11 of the identity-oauth test plan, the part of T-91 (CA-08): connecting an agent never asks for a key."""
    login(page, 'alice', keyboard=True)
    open_tab(page, 'project', 'connect')
    program = page.locator('select[name=connect-client]')
    orders = page.locator('.command code')
    for name, first in (('Claude Code', f'claude mcp add --transport http kairos {BASE}/mcp'), ('Codex', f'codex mcp add kairos --url {BASE}/mcp'),
                        ('OpenCode 2', 'npm i -g '), ('OpenCode 1', '{"mcp": '), ('Cursor', 'npm i -g ')):
        choose(program, name)
        expect(orders.first).to_contain_text(first)
        assert not re.search(r'mpo?_|KAIROS_MEM_TOKEN|Bearer', page.locator('main').inner_text())
    expect(page.locator('main')).to_contain_text('Sin probar en un Cursor real')
    choose(program, 'Claude Code')
    expect(orders.filter(has_text=f'kairos-mem setup --url {BASE} --project project-a --yes')).to_have_count(1)
    snapshot(page, 'E2E-11-connect-agent')
    toggle(page.locator('input[name=connect-device]'))
    expect(orders.filter(has_text='kairos-mem login --device')).to_have_count(1)
    expect(page.get_by_role('link', name='Escribir el código', exact=True)).to_have_attribute('href', '/app/device')


def portal_details_flow(page, other, _client):
    """E2E-11 of the identity-oauth test plan, the part of T-92 (CA-08): rules imported after a look, a list archived without losing a row, sessions and edits that a person recognises."""
    login(page, 'alice', keyboard=True)

    def write():
        return {'Origin': BASE, 'X-CSRF-Token': page.request.get(API + '/auth/me').json()['csrf_token']}  # read each time: every page that opens renews it

    def rules():
        return page.request.get(API + '/rules?project_id=project-a&limit=100').json()['items']

    page.goto(BASE + '/app/?project=project-a&view=memory&tab=rules')
    before = len(rules())
    activate(button(page, 'Importar reglas'))
    notice = page.get_by_role('dialog')
    notice.locator('input[name=file]').set_input_files({'name': 'CLAUDE.md', 'mimeType': 'text/markdown', 'buffer': '# Normas\n\n- Regla importada <b>uno</b>.\n- Regla importada dos.\n'.encode()})
    activate(button(notice, 'Ver las reglas'))
    expect(notice).to_contain_text('2 reglas para')
    assert len(rules()) == before, 'nothing is saved by looking'
    snapshot(page, 'E2E-11-import-preview')
    toggle(notice.locator('input[type=checkbox]').last)
    activate(button(notice, 'Guardar 1 regla'))
    expect(notice.get_by_role('status')).to_contain_text('1 regla guardada, sin validar.')
    assert len(rules()) == before + 1
    activate(button(notice, 'Terminar'))
    expect(page.get_by_role('heading', name='Regla importada <b>uno</b>.', exact=True)).to_be_visible()

    saved = page.request.post(API + '/projects/project-a/team-work', headers=write(), data={'list': 'Lista por archivar', 'fields': {'task': 'Tarea que se conserva', 'status': 'doing'}, 'request_id': 'e2e-t92', 'expected_version': 0})
    assert saved.ok, saved.text()
    page.goto(BASE + '/app/?project=project-a&view=work')
    card = page.locator('.work-card').filter(has=page.get_by_role('heading', name='Lista por archivar', exact=True))
    expect(card).to_contain_text('Última edición: alice, desde el portal')
    activate(button(card, 'Archivar'))
    expect(card).to_have_count(0)
    page.get_by_role('combobox', name='Estado del trabajo', exact=True).select_option('archived')
    expect(card).to_contain_text('Tarea que se conserva')
    snapshot(page, 'E2E-11-archived-list')
    activate(button(card, 'Recuperar'))
    page.get_by_role('combobox', name='Estado del trabajo', exact=True).select_option('all')
    expect(card).to_be_visible()

    event = {'event_id': str(uuid.uuid4()), 'item_id': str(uuid.uuid4()), 'version': 1, 'project_id': 'project-a', 'session_id': 'e2e-t92-session', 'agent_id': 'codex', 'event_type': 'note', 'occurred_at': '2026-12-24T10:00:00Z',
             'payload': {'title': 'Cierre de la fase 9', 'content': 'Sintético', 'tags': ['iniciativa:identity-oauth']}}
    stored = page.request.post(API + '/events', headers=write(), data=event)
    assert stored.ok, stored.text()
    page.goto(BASE + '/app/?project=project-a&view=sessions')
    session = page.locator('.result-card').filter(has=page.get_by_role('heading', name='Cierre de la fase 9', exact=True))
    expect(session).to_contain_text('Iniciativa: identity-oauth')
    expect(session).to_contain_text('Agente: codex')
    snapshot(page, 'E2E-11-sessions')

    login(other, 'project-manager', keyboard=True)
    open_tab(other, 'project', 'capture')
    consent = other.locator('label', has_text='consentimiento explícito')
    expect(other.locator('select[name=capture_mode]')).to_be_visible()
    expect(consent).to_have_count(0)
    other.locator('select[name=capture_mode]').select_option('full')
    expect(consent).to_be_visible()


def member_exit_flow(page, other, _client):
    """E2E-06 of the identity-oauth test plan, the part of T-92: who receives an offer sees who makes it, and who does not administer may leave, which withdraws the offer."""
    login(other, 'share-member', keyboard=True)  # an address finds a person once they have entered
    login(page, 'share-owner', keyboard=True)
    owner = page.request.get(API + '/auth/me').json()
    created = page.request.post(API + '/projects', headers={'Origin': BASE, 'X-CSRF-Token': owner['csrf_token']}, data={'id': 'exit-e2e', 'title': 'De salida'})
    assert created.ok, created.text()
    page.goto(BASE + '/app/?project=exit-e2e&view=project&tab=share')
    who = page.locator('input[name=member]')
    type_field(who, 'share-member@example.invalid')
    activate(button(page, 'Dar acceso'))
    expect(access_row(page, 'share-member')).to_be_visible()
    activate(button(page, 'Ofrecer el proyecto'))
    confirm(page)
    expect(button(page, 'Retirar la oferta')).to_be_visible()

    other.goto(BASE + '/app/')
    expect(other.locator('main')).to_contain_text('«share-owner» te ofrece el proyecto «De salida»')
    other.goto(BASE + '/app/?project=exit-e2e&view=project&tab=capture')
    activate(button(other, 'Salir del proyecto'))
    confirm(other)
    expect(other.locator('body')).to_contain_text('Has salido')
    mine = other.request.get(API + '/auth/me').json()
    assert 'exit-e2e' not in mine['capabilities']['projects']
    late = other.request.post(API + '/projects/exit-e2e/owner/accept', headers={'Origin': BASE, 'X-CSRF-Token': mine['csrf_token']})
    assert (late.status, late.json()['error']['code']) == (409, 'invalid_owner_offer'), 'the offer went away with the access: ' + late.text()


def applications_flow(page, other, client):
    """E2E-05 of the identity-oauth test plan (CA-42, CA-43): what enters as the user is in «Mi cuenta», and ends there. On a computer, on a phone and with the zoom at 200 %."""
    login(page, 'apps-user', keyboard=True)
    open_tab(page, 'project', 'keys')
    form = page.locator('#create-key')
    type_field(form.locator('input[name=name]'), 'nightly-build')
    select_projects(form, ['project-a'])
    choose(form.locator('select[name=level]'), 'Lectura')
    activate(button(form, 'Crear token'))
    for name, size in WINDOWS.items():  # the only time the token is shown: what to do with it is seen, and the notice closes, on any screen
        page.set_viewport_size(dict(zip(('width', 'height'), size)))
        notice = page.get_by_role('dialog')
        tab_to(button(notice, 'Cerrar'))
        in_view(notice.get_by_role('heading', name='Guarda el token ahora', exact=True))
        snapshot(page, 'E2E-05-token-' + name)
        tab_to(button(notice, 'Copiar token'))
        in_view(button(notice, 'Copiar token'))
        page.keyboard.press('Enter')
        copied = notice.locator('.form-status', has_text='Token ')
        in_view(copied)
        snapshot(page, 'E2E-05-copied-' + name)
    page.set_viewport_size({'width': 1280, 'height': 900})
    token = close_key_notice(page)
    assert key_status(client, token) == 200

    activate(page.locator('[data-view=account]'))
    row = page.locator('.app-row').filter(has=page.get_by_role('heading', name='nightly-build', exact=True))
    for text in ('Token para una automatización', 'Empieza por', token[:10], 'project-a', 'Lectura', 'Creación', 'Caducidad', 'Activa'):
        expect(row).to_contain_text(text)
    expect(row).not_to_contain_text('Sin uso registrado')  # the read above
    application = page.locator('.app-row').filter(has=page.get_by_role('heading', name='Example Editor', exact=True))
    for text in ('Aplicación', 'Nombre que dice la aplicación, sin verificar.', 'Empieza por', 'mpo_', 'project-a', 'Lectura'):
        expect(application).to_contain_text(text)
    expect(page.locator('.app-row').filter(has_text='Clave heredada')).to_contain_text('old-script')
    expect(page.locator('.app-row')).to_have_count(3)
    expect(page.locator('body')).not_to_contain_text('fixture-read')  # of project-manager, who administers the same project
    expect(page.locator('body')).to_contain_text('Quien administra un proyecto no ve los de los demás miembros')

    login(other, 'fixture-admin', keyboard=True)
    open_tab(other, 'project', 'keys')
    expect(access_row(other, 'nightly-build')).to_contain_text('Usuario: apps-user')
    activate(other.locator('[data-view=account]'))
    expect(other.get_by_text('Ninguna aplicación usa tu cuenta.', exact=True)).to_be_visible()

    ended = 'Acceso revocado.'
    status = page.locator('.form-status', has_text=ended)
    for name, size in WINDOWS.items():
        page.set_viewport_size(dict(zip(('width', 'height'), size)))
        tab_to(button(page, 'Actualizar aplicaciones'))  # a new size does not scroll to the focus: it moves, as a person does
        tab_to(button(application, 'Revocar'))
        in_view(button(application, 'Revocar'))
        snapshot(page, 'E2E-05-applications-' + name)
        page.keyboard.press('Enter')
        question = page.get_by_role('dialog')
        expect(question).to_contain_text(re.compile(r'«Example Editor» \(empieza por mpo_\S{6}\) perderá el acceso en su próxima petición\.'))
        in_view(button(question, 'Confirmar'))
        snapshot(page, 'E2E-05-confirm-' + name)
        activate(button(question, 'Cerrar'))
        expect(question).not_to_be_visible()
        expect(button(application, 'Revocar')).to_be_focused()
    assert key_status(client, token) == 200, 'closing the question ends nothing'
    page.set_viewport_size({'width': 375, 'height': 812})
    activate(button(row, 'Revocar'))
    confirm(page)
    expect(status).to_be_focused()
    in_view(status)
    snapshot(page, 'E2E-05-revoked-phone')
    expect(page.locator('.app-row')).to_have_count(2)
    assert key_status(client, token) == 401
    page.set_viewport_size({'width': 320, 'height': 400})
    activate(button(application, 'Revocar'))
    confirm(page)
    expect(status).to_be_focused()
    in_view(status)
    snapshot(page, 'E2E-05-revoked-narrow-200')


def global_users_flow(page, other, client):
    login(page, 'fixture-admin', keyboard=True)
    open_tab(page, 'diagnostics', 'users')
    expect(page.locator('#create-user')).to_have_count(0)
    row = access_row(page, 'managed-person')
    expect(row).to_contain_text('Activo')
    expect(row).to_contain_text('project-b')
    tab_to(button(row, 'Editar permisos'))
    snapshot(page, 'E2E-01-users')
    login(other, 'managed-person', keyboard=True)
    csrf = other.request.get(API + '/auth/me').json()['csrf_token']
    issued = other.request.post(API + '/keys', headers={'Origin': BASE, 'X-CSRF-Token': csrf},
                                data={'name': 'managed-read', 'project_ids': ['project-a'], 'scopes': ['read'], 'ttl_days': 90})
    assert issued.status == 200
    token = issued.json()['token']
    assert key_status(client, token) == 200
    retired = API + '/projects/project-b/policy'
    assert other.request.get(retired).status == 200
    activate(button(row, 'Editar permisos'))
    editor = page.get_by_role('dialog')
    expect(editor).to_be_visible()
    snapshot(page, 'E2E-01-grants')
    for scope in ('admin', 'read'):
        field = editor.locator(f'input[name=project-b][value={scope}]')
        expect(field).to_be_checked()
        toggle(field)
        expect(field).not_to_be_checked()
    activate(button(editor, 'Guardar permisos'))
    expect(editor).not_to_be_visible()
    expect(row).not_to_contain_text('project-b')
    assert other.request.get(retired).status == 404
    activate(button(row, 'Deshabilitar'))
    expect(page.get_by_role('dialog')).to_be_visible()
    snapshot(page, 'E2E-01-confirm-disable')
    assert other.request.get(API + '/auth/me').status == 200
    confirm(page)
    expect(row).to_contain_text('Deshabilitado')
    snapshot(page, 'E2E-01-disabled')
    assert other.request.get(API + '/auth/me').status == 401
    assert key_status(client, token) == 401
    activate(button(row, 'Rehabilitar'))
    expect(row).to_contain_text('Activo')
    assert key_status(client, token) == 200
    assert other.request.get(API + '/auth/me').status == 401
    login(other, 'managed-person', keyboard=True)
    activate(button(row, 'Ver sesiones'))
    sessions = page.get_by_role('dialog')
    expect(sessions.locator('.session-row')).to_have_count(1)
    activate(button(sessions, 'Cerrar'))
    expect(sessions).not_to_be_visible()
    activate(button(row, 'Cerrar sesiones'))
    expect(page.get_by_role('dialog')).to_be_visible()
    assert other.request.get(API + '/auth/me').status == 200
    confirm(page)
    expect(page.locator('body')).to_contain_text('Sesiones cerradas: 1')
    assert other.request.get(API + '/auth/me').status == 401


def delegation_flow(page, other, _client):
    directory_reads = []
    # The portal reads the directory at /users/directory (T-85); the legacy list stays watched too.
    page.on('request', lambda r: directory_reads.append(r.url) if r.url.partition('?')[0] in (API + '/users', API + '/users/directory') and r.method == 'GET' else None)
    login(page, 'project-manager', keyboard=True)
    activate(page.locator('[data-view=project]'))
    expect(page.locator('[data-tab=keys]')).to_be_visible()
    expect(page.locator('[data-view=diagnostics]')).to_have_count(0)
    snapshot(page, 'E2E-04-project-manager')
    assert not directory_reads
    # Exercise the documented role contract with this project's own fixture member.
    user_id = page.request.get(API + '/users/lookup?q=delegated-person').json()['actor_id']
    member = API + '/users/' + user_id
    csrf = page.request.get(API + '/auth/me').json()['csrf_token']
    headers = {'Origin': BASE, 'X-CSRF-Token': csrf}
    assert page.request.get(API + '/users', headers=headers).status == 403
    assert page.request.get(API + '/users/directory', headers=headers).status == 403
    assert page.request.get(member + '/sessions', headers=headers).status == 403
    assert page.request.patch(member, data={'disabled': True}, headers=headers).status == 403
    grants = {'grants': [{'project_id': 'project-a', 'permissions': ['read']}]}
    assert page.request.put(member + '/grants', data=grants, headers=headers).status == 403
    # Both refusals are a 403: the message tells the authorization one (valid CSRF) from the CSRF one, which also stops an action the role may do.
    def refusal(response):
        assert response.status == 403, response.status
        return response.json()['error']['message']
    assert refusal(page.request.post(member + '/sessions/revoke', headers=headers)) == 'Operation not permitted'
    for forged in ({'Origin': BASE}, {'Origin': BASE, 'X-CSRF-Token': 'synthetic-wrong-csrf'}):
        assert refusal(page.request.post(member + '/sessions/revoke', headers=forged)) == 'Invalid origin or CSRF token'
        blocked = {'username': 'csrf-blocked', 'password': 'x', 'project_ids': ['project-a'], 'scopes': ['read']}
        assert refusal(page.request.post(API + '/users', data=blocked, headers=forged)) == 'Invalid origin or CSRF token'
    login(other, 'delegated-person', keyboard=True)
    activate(other.locator('[data-view=project]'))
    expect(button(other, 'Salir')).to_be_visible()
    # Any session creates its own projects (T-14); a reader manages no policy and issues no key.
    expect(button(other, 'Crear proyecto')).to_be_visible()
    expect(other.locator('[data-tab]')).to_have_text(['Captura', 'Claves', 'Conectar agente'])
    expect(other.locator('select[name=policy-project]')).to_have_count(0)
    inventory = other.locator('[data-tab=keys]')
    expect(other.locator('#create-user, #create-key')).to_have_count(0)
    activate(inventory)
    expect(other.get_by_text('Sin tokens ni claves.', exact=True)).to_be_visible()
    expect(other.locator('#create-user, #create-key')).to_have_count(0)
    snapshot(other, 'E2E-04-non-admin')


def invitation_flow(page, other, _client):
    login(page, 'fixture-admin', keyboard=True)
    open_tab(page, 'diagnostics', 'users')
    type_field(page.get_by_label('Correo de Google', exact=True), 'invited-person@example.invalid')
    page.locator('#create-invitation').get_by_label('Proyecto Alfa (project-a)', exact=True).select_option('read')
    activate(button(page, 'Crear invitación'))
    dialog = page.get_by_role('dialog')
    link = dialog.get_by_label('Enlace de la invitación', exact=True).input_value()
    token = link.partition('#')[2]
    assert link.startswith(BASE + '/app/invite#kinv_'), 'the link of the fixture'
    activate(button(dialog, 'Cerrar'))
    expect(page.locator('body')).not_to_contain_text('kinv_')
    row = access_row(page, 'invited-person@example.invalid')
    expect(row).to_contain_text('Pendiente')
    snapshot(page, 'E2E-05-invitations')
    # The invited browser: the token travels once, in the body of the start, and no address keeps it.
    asked, visited = [], []
    other.on('request', lambda r: asked.append((r.url, r.post_data or '')))
    other.on('framenavigated', lambda frame: visited.append(frame.url))
    other.goto(link)
    accept = button(other, 'Aceptar con Google')
    expect(accept).to_be_visible()
    assert other.evaluate('location.href') == BASE + '/app/invite'
    snapshot(other, 'E2E-05-invite')
    at_google(other, 'invited-person')
    activate(accept)
    expect(button(other, 'Salir')).to_be_visible()
    assert not [url for url, _ in asked if token in url], 'no request has the token in its address'
    assert [url for url, body in asked if token in body] == [API + '/auth/google/start']
    assert token not in visited[-1]
    expect(other.locator('body')).to_contain_text('Personal de invited-person')
    other.go_back()
    expect(other.get_by_role('heading', name='Abre otra vez el enlace', exact=True)).to_be_visible()
    assert token not in other.url
    activate(button(page, 'Actualizar invitaciones'))
    expect(access_row(page, 'invited-person@example.invalid').first).to_contain_text('Aceptada')


def connect_flow(page, other, client):
    """E2E-03 of the identity-oauth test plan (CA-32, CA-34): an application that registered itself with our name asks, and the user answers."""
    back, verifier, state = 'http://127.0.0.1:53682/callback', 'synthetic-verifier-' + 'v' * 40, 'synthetic state&1'
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    registered = client.post(BASE + '/oauth/register', data={'client_name': 'Kairos Mem', 'redirect_uris': ['http://127.0.0.1/callback'], 'token_endpoint_auth_method': 'none'})
    assert registered.status == 201, registered.text()
    page.route('http://127.0.0.1:53682/**', lambda route: route.fulfill(content_type='text/html', body='<h1>The program has the answer</h1>'))

    def ask(client_id):
        page.goto(BASE + '/oauth/authorize?' + urlencode({'response_type': 'code', 'client_id': client_id, 'redirect_uri': back, 'code_challenge': challenge, 'code_challenge_method': 'S256',
                                                         'state': state, 'scope': 'read write', 'resource': BASE}))
        assert page.url.startswith(BASE + '/app/connect?request='), page.url
        return page.url

    def answered():
        expect(page.get_by_role('heading', name='The program has the answer', exact=True)).to_be_visible()
        assert page.url.startswith(back + '?'), page.url
        found = dict(parse_qsl(urlsplit(page.url).query))
        assert (found.pop('state'), found.pop('iss')) == (state, BASE)
        return found

    def heading(name):
        return page.get_by_role('heading', name=name, exact=True)

    address = ask(registered.json()['client_id'])
    expect(heading('Una aplicación quiere conectarse a Kairos')).to_be_visible()
    snapshot(page, 'E2E-03-connect-sign-in')
    at_google(page, 'connect-user')
    activate(button(page, 'Entrar con Google'))
    expect(heading('Una aplicación sin verificar pide acceso a tu memoria')).to_be_focused()
    assert page.url == address, 'the login comes back to the same request'
    body = page.locator('body')
    for text in ('Kairos Mem', 'Nombre que dice la aplicación, sin verificar', '127.0.0.1:53682 (este equipo)', back, 'connect-user', 'solo si acabas de iniciar tú esta conexión'):
        expect(body).to_contain_text(text)
    level, days = page.get_by_label('Nivel de acceso', exact=True), page.get_by_label('Duración del acceso', exact=True)
    alfa, beta = page.get_by_label('Proyecto Alfa (project-a)', exact=True), page.get_by_label('Privado Beta (project-b)', exact=True)
    expect(level).to_have_value('read_write')
    expect(days).to_have_value('90')
    expect(alfa).not_to_be_checked()
    expect(beta).to_have_count(0)
    snapshot(page, 'E2E-03-connect-consent')
    activate(button(page, 'Permitir acceso'))
    projects = page.get_by_role('group', name='Proyectos', exact=True)
    expect(projects).to_be_focused()
    expect(projects).to_have_attribute('aria-invalid', 'true')
    expect(projects).to_have_accessible_description('Elige al menos un proyecto.')
    tab_to(level)
    page.keyboard.press('Home')  # the first one: `read`
    expect(level).to_have_value('read')
    toggle(alfa)
    expect(projects).not_to_have_attribute('aria-invalid', 'true')
    toggle(beta)
    tab_to(level)
    page.keyboard.press('ArrowDown')
    expect(level).to_have_value('write')
    expect(beta).to_have_count(0)
    expect(alfa).to_be_checked()
    expect(page.get_by_role('status')).to_contain_text('1 proyecto')
    tab_to(days)
    page.keyboard.press('ArrowDown')
    expect(days).to_have_value('180')
    page.set_viewport_size({'width': 375, 'height': 812})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    level.scroll_into_view_if_needed()
    snapshot(page, 'E2E-03-connect-mobile')
    page.set_viewport_size({'width': 1280, 'height': 900})
    activate(button(page, 'Permitir acceso'))
    code = answered().pop('code')
    exchange = {'grant_type': 'authorization_code', 'code': code, 'client_id': registered.json()['client_id'], 'redirect_uri': back, 'code_verifier': verifier}
    issued = client.post(BASE + '/oauth/token', form=exchange)
    assert issued.status == 200, issued.text()
    token = issued.json()
    assert (token['scope'], token['expires_in']) == ('write', 180 * 86400)
    key = client.get(API + '/auth/me', headers={'Authorization': 'Bearer ' + token['access_token']}).json()['key']
    assert (key['project_ids'], sorted(key['scopes']), key['kind']) == (['project-a'], ['publish', 'validate', 'write'], 'oauth'), key

    page.goto(address)
    expect(heading('Esta petición ya no sirve')).to_be_visible()
    snapshot(page, 'E2E-03-connect-gone')
    ask('kairos-mem')
    expect(heading('Kairos Mem pide acceso a tu memoria')).to_be_focused()
    expect(body).to_contain_text('Aplicación de Kairos')
    snapshot(page, 'E2E-03-connect-own')
    # Another page of the same session renews its CSRF token: the answer is refused once, and what was chosen stays.
    page.evaluate("fetch('/memory-api/v1/auth/me').then(answer => answer.json())")
    toggle(alfa)
    activate(button(page, 'Permitir acceso'))
    expect(page.get_by_role('status')).to_contain_text('Revisa los proyectos y vuelve a responder')
    expect(alfa).to_be_checked()
    activate(button(page, 'Rechazar'))
    assert answered()['error'] == 'access_denied'


def in_view(target):
    """Whole, inside the window and with nothing on top, without scrolling: where the user looks."""
    expect(target).to_be_visible()
    found = target.evaluate("""async element => {
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const {left, top, right, bottom} = element.getBoundingClientRect();
        // 5 px inside: the corners of a dialog are round
        const free = [[left + 5, top + 5], [(left + right) / 2, (top + bottom) / 2], [left + 5, bottom - 5]].every(point => element.contains(document.elementFromPoint(...point)));
        return {left, top, right, bottom, free, width: innerWidth, height: innerHeight, document: document.documentElement.scrollWidth};
    }""")
    print('QA_BOX ' + json.dumps({'text': target.inner_text()[:60], **{name: round(value) for name, value in found.items()}}, ensure_ascii=False), flush=True)
    assert found['free'] and found['top'] >= 0 and found['left'] >= 0 and found['bottom'] <= found['height'] and found['right'] <= found['width'], found
    assert found['document'] <= found['width'], found


# In CSS pixels: a computer and a phone, and with the zoom at 200 %, which halves them, the computer and one of 640 x 800.
WINDOWS = {'computer': (1280, 900), 'phone': (375, 812), 'computer-200': (640, 450), 'narrow-200': (320, 400)}


def connect_accounts_flow(page, _other, client):
    """E2E-03, with two tabs of one browser (CA-34): the other one renews the session or enters with another account. Whatever goes wrong is said where it is seen, on any screen."""
    tab = page.context.new_page()
    tab.set_default_timeout(7000)
    registered = client.post(BASE + '/oauth/register', data={'client_name': 'Agente', 'redirect_uris': ['http://127.0.0.1/callback'], 'token_endpoint_auth_method': 'none'})
    alfa, allow = page.get_by_label('Proyecto Alfa (project-a)', exact=True), button(page, 'Permitir acceso')
    notice = page.locator('.connect-notice')

    def ask():
        page.goto(BASE + '/oauth/authorize?' + urlencode({'response_type': 'code', 'client_id': registered.json()['client_id'], 'redirect_uri': 'http://127.0.0.1:53682/callback', 'code_challenge': 'c' * 43,
                                                         'code_challenge_method': 'S256', 'state': 's', 'scope': 'read', 'resource': BASE}))

    def answer(url, status, code):
        page.route(url, lambda route: route.fulfill(status=status, json={'error': {'code': code, 'message': 'x'}}))

    page.bring_to_front()
    page.set_viewport_size({'width': 375, 'height': 812})
    ask()
    answer('**/v1/auth/google/start', 503, 'google_unavailable')
    activate(button(page, 'Entrar con Google'))
    in_view(page.get_by_text('Google no responde'))
    page.unroute('**/v1/auth/google/start')
    at_google(page, 'connect-user')
    activate(button(page, 'Entrar con Google'))
    expect(alfa).to_be_visible()
    for screen, (width, height) in WINDOWS.items():
        page.set_viewport_size({'width': width, 'height': height})
        ask()
        activate(allow)
        in_view(page.get_by_text('Elige al menos un proyecto.', exact=True))
        toggle(alfa)
        answer('**/decision', 503, 'temporarily_unavailable')
        activate(allow)
        expect(allow).to_be_focused()
        in_view(page.get_by_role('status'))
        in_view(allow)
        page.unroute('**/decision')
        tab.goto(BASE + '/app/')  # each page of the portal renews the CSRF token
        expect(button(tab, 'Salir')).to_be_visible()
        page.bring_to_front()
        activate(allow)
        expect(notice).to_contain_text('Revisa los proyectos y vuelve a responder')
        expect(notice).to_be_focused()
        in_view(notice)
        snapshot(page, 'E2E-03-connect-notice-' + screen)
        expect(alfa).to_be_checked()
        tab.reload()
        expect(button(tab, 'Salir')).to_be_visible()
        page.bring_to_front()
        answer('**/v1/oauth/requests/*', 503, 'temporarily_unavailable')
        activate(allow)
        in_view(page.locator('.connect-page .field-error'))
        in_view(button(page, 'Volver a intentar'))
        page.unroute('**/v1/oauth/requests/*')
        activate(button(page, 'Volver a intentar'))
        in_view(notice)

    for screen, (width, height), before, after in zip(WINDOWS, WINDOWS.values(), ('connect-user', 'fixture-admin') * 2, ('fixture-admin', 'connect-user') * 2):
        page.set_viewport_size({'width': width, 'height': height})
        ask()
        expect(page.locator('.key-dates')).to_contain_text(before)
        toggle(alfa)
        tab.goto(BASE + '/app/')
        button(tab, 'Salir').click()
        at_google(tab, after)
        button(tab, 'Entrar con Google').click()
        expect(button(tab, 'Salir')).to_be_visible()
        page.bring_to_front()
        activate(allow)
        expect(notice).to_have_text(f'Ahora estás con la cuenta {after}. Revisa la petición antes de responder.')
        expect(notice).to_be_focused()
        in_view(notice)
        snapshot(page, 'E2E-03-connect-other-account-' + screen)
        expect(page.locator('.key-dates')).to_contain_text(after)
        expect(alfa).not_to_be_checked()
        activate(allow)
        in_view(page.get_by_text('Elige al menos un proyecto.', exact=True))
        assert page.url.startswith(BASE + '/app/connect?request='), 'nothing was approved with an account nobody chose'

    # What other people write neither widens the page nor covers or turns what Kairos says of it.
    marks = 'Kai' + '\u0488\u20dd' * 58
    asked = {'client': {'name': marks, 'kind': 'dcr', 'host': None}, 'projects': [
        {'id': 'project-a', 'title': 'Notas \u202e)enim(', 'levels': ['read']}, {'id': 'project-b', 'title': 'Beta ' + '\u0488\u20dd' * 100, 'levels': ['read']}]}

    def changed(route):
        response = route.fetch()
        route.fulfill(response=response, json={**response.json(), **asked})
    page.route('**/v1/oauth/requests/*', changed)
    for width, height in WINDOWS.values():
        page.set_viewport_size({'width': width, 'height': height})
        ask()
        said = page.get_by_text('Nombre que dice la aplicación, sin verificar')
        said.scroll_into_view_if_needed()
        in_view(said)
        name = page.locator('.connect-name').bounding_box()
        assert name['y'] + name['height'] <= said.bounding_box()['y'] + 1, 'the name ends before what Kairos says of it'
        # The id is drawn from left to right after its title: its first letter is at the left of its last one.
        drawn = page.locator('.connect-projects bdi').nth(1).evaluate("""element => {
            const at = index => { const range = document.createRange(); range.setStart(element.firstChild, index); range.setEnd(element.firstChild, index + 1); return range.getBoundingClientRect().left; };
            return [element.textContent, at(0) < at(element.textContent.length - 1)];
        }""")
        assert drawn == ['project-a', True], drawn
        assert page.locator('.connect-projects').evaluate('list => list.scrollWidth <= list.clientWidth'), 'nor the list'
    page.set_viewport_size({'width': 375, 'height': 812})
    ask()
    page.locator('.connect-warning').scroll_into_view_if_needed()
    snapshot(page, 'E2E-03-connect-foreign-text')
    page.locator('.connect-projects').scroll_into_view_if_needed()
    snapshot(page, 'E2E-03-connect-foreign-projects')
    asked['client'] = {'name': 'Agente', 'kind': 'cimd', 'host': 'a' * 60 + '.' + 'b' * 60 + '.example.com'}
    ask()
    in_view(page.get_by_role('heading', name='Una aplicación de ' + asked['client']['host'], exact=False))
    snapshot(page, 'E2E-03-connect-long-host')


def device_flow(page, other, client):
    """E2E-04 of the identity-oauth test plan (CA-40, CA-41): a program without a browser shows a code, and the user writes it here and answers. The warnings are in view on any screen."""
    grant = {'grant_type': 'urn:ietf:params:oauth:grant-type:device_code', 'client_id': 'kairos-mem'}
    warned = page.get_by_text('Lo pide un programa que dice ser Kairos Mem, quizá en otro equipo. Si alguien te ha enviado este enlace o este código, recházalo.', exact=True)
    own = page.get_by_text('Escribe solo un código que te haya dado un programa que acabas de iniciar tú.', exact=False)
    field, follow = page.get_by_label('Código', exact=True), button(page, 'Continuar')
    asked = heading_of(page, 'Un programa que dice ser Kairos Mem pide acceso a tu memoria')
    sent = []
    page.on('request', lambda request: sent.append(urlsplit(request.url).path) if request.method == 'POST' else None)

    def start():
        answer = client.post(BASE + '/oauth/device_authorization', form={'client_id': 'kairos-mem', 'scope': 'read write', 'resource': BASE})
        assert answer.status == 200, answer.text()
        return answer.json()

    def poll(device):
        answer = client.post(BASE + '/oauth/token', form={**grant, 'device_code': device['device_code']})
        return answer.json().get('error') or answer.json()

    # The link with the code already in it: without a session only Google, and at the return the code is there and nothing was sent.
    device = start()
    assert poll(device) == 'authorization_pending'
    page.goto(device['verification_uri_complete'])
    expect(button(page, 'Entrar con Google')).to_be_visible()
    expect(field).to_have_count(0)
    snapshot(page, 'E2E-04-device-sign-in')
    at_google(page, 'connect-user')
    activate(button(page, 'Entrar con Google'))
    expect(field).to_have_value(device['user_code'])
    assert page.url == device['verification_uri_complete'], page.url
    sent.clear()
    for screen, (width, height) in WINDOWS.items():
        page.set_viewport_size({'width': width, 'height': height})
        page.reload()
        expect(heading_of(page, 'Conectar un equipo sin navegador')).to_be_focused()
        expect(field).to_have_value(device['user_code'])
        in_view(own)
        snapshot(page, 'E2E-04-device-code-' + screen)
        assert not sent, sent
        activate(follow)
        expect(asked).to_be_focused()
        in_view(asked)
        in_view(warned)
        snapshot(page, 'E2E-04-device-consent-' + screen)
        expect(page.locator('.key-dates')).to_contain_text(device['user_code'])
        expect(page.locator('body')).not_to_contain_text('Cualquier programa de tu equipo puede presentarse así')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        sent.clear()
    page.set_viewport_size({'width': 1280, 'height': 900})

    # Another user has no way to it, not even with its identifier; at the address of the applications it is not shown to its own user either.
    login(other, 'fixture-admin', keyboard=True)
    headers = {'Origin': BASE, 'X-CSRF-Token': page.request.get(API + '/auth/me').json()['csrf_token']}
    request_id = page.request.post(API + '/oauth/device/verify', data={'user_code': device['user_code']}, headers=headers).json()['request_id']
    assert other.request.get(API + '/oauth/requests/' + request_id).status == 404
    page.goto(BASE + '/app/connect?request=' + request_id)
    expect(heading_of(page, 'Falta el código del programa')).to_be_visible()
    expect(button(page, 'Permitir acceso')).to_have_count(0)
    activate(page.get_by_role('link', name='Escribir el código', exact=True))
    type_field(field, device['user_code'].lower().replace('-', ' '))
    page.keyboard.press('Enter')
    expect(asked).to_be_focused()
    toggle(page.get_by_label('Proyecto Alfa (project-a)', exact=True))
    activate(button(page, 'Permitir acceso'))
    expect(heading_of(page, 'Acceso permitido')).to_be_visible()
    assert page.url == BASE + '/app/device', 'the code is not in the address any more'
    snapshot(page, 'E2E-04-device-approved')
    issued = poll(device)
    assert (issued['token_type'], issued['scope']) == ('Bearer', 'read write'), 'the next question has the token'
    bearer = {'Authorization': 'Bearer ' + issued['access_token']}
    assert client.get(API + '/auth/me', headers=bearer).json()['key']['project_ids'] == ['project-a']

    # Refused.
    device = start()
    page.goto(device['verification_uri_complete'])
    activate(follow)
    expect(asked).to_be_focused()
    activate(button(page, 'Rechazar'))
    expect(heading_of(page, 'Acceso rechazado')).to_be_visible()
    assert poll(device) == 'access_denied'

    # Five wrong codes: the sixth is not looked for, also if it is good, and the rest of the portal goes on.
    device = start()
    page.goto(device['verification_uri'])
    for letter in 'BCDFG':
        type_field(field, letter * 8)
        page.keyboard.press('Enter')
        expect(field).to_have_accessible_description(re.compile('Este código no sirve'))
    snapshot(page, 'E2E-04-device-wrong')
    type_field(field, device['user_code'])
    page.keyboard.press('Enter')
    page.set_viewport_size({'width': 375, 'height': 812})
    expect(page.get_by_role('status')).to_contain_text('Has escrito demasiados códigos que no sirven. Podrás volver a intentarlo en 15 minutos.')
    page.get_by_role('status').scroll_into_view_if_needed()
    snapshot(page, 'E2E-04-device-too-many')
    page.goto(BASE + '/app/')
    expect(button(page, 'Salir')).to_be_visible()
    assert poll(device) == 'authorization_pending'


def heading_of(page, name):
    return page.get_by_role('heading', name=name, exact=True)


# ---- two people who review the memory of a project (T-93): each case has a project of its own ----

REVIEWERS = ('reviewer-one', 'reviewer-two')


def review_project(store, admin, pid, title):
    """A project that captures, where both reviewers may read, write and validate."""
    from memory_platform.tests.accounts import link
    store.create_project(admin, {'id': pid, 'title': title})
    store.set_policy(admin, pid, {'capture_mode': 'summary', 'temporal_projection': True})
    with store.transaction() as c:
        known = {row['username']: row['id'] for row in c.execute('SELECT id,username FROM memory.actors WHERE username=ANY(%s)', (list(REVIEWERS),)).fetchall()}
    for username in REVIEWERS:
        if username not in known:
            known[username] = store.create_user(admin, {'username': username, 'project_ids': [pid], 'scopes': ['read', 'write', 'publish', 'validate']})['id']
            link(store, username)
        else:
            with store.transaction() as c:
                for permission in ('read', 'write', 'publish', 'validate'):
                    c.execute('INSERT INTO memory.project_grants VALUES(%s,%s,%s) ON CONFLICT DO NOTHING', (known[username], pid, permission))


def kept(store, admin, pid, item):
    """The memory as the server has it, or nothing when it was withdrawn."""
    from memory_platform.errors import NotFound
    try:
        return store.get_item(admin, pid, item)
    except NotFound:
        return None


def open_memory(page, title):
    """Its card, from the list of the view, with the keyboard."""
    activate(page.get_by_role('button', name=title, exact=True))
    card = page.get_by_role('dialog')
    expect(card.locator('.memory-actions')).to_be_visible()
    return card


def focus_is_inside(dialog):
    """Nothing that is pressed may leave the keyboard outside of what is open: the next Tab would start again from the top of the page."""
    expect(dialog.locator(':focus')).to_have_count(1)


def fits(page):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'the page is wider than the window'
    for dialog in page.get_by_role('dialog').all():
        assert dialog.evaluate('node => node.scrollWidth <= node.clientWidth'), 'the dialog is wider than its box'


def extracted_flow(page, _other, store, admin):
    """CA-61: validating a memory keeps what Kairos extracted from it, and says nothing of it; another text withdraws it, and says so before."""
    from memory_platform.tests.test_store import event, extraction_receipt
    pid = 'extracted-e2e'
    review_project(store, admin, pid, 'Con extraídas')
    parent = event(pid, session_id='qa-extracted', payload={'title': 'Bloqueo de la proyección', 'content': 'Use fencing before projection', 'validation_status': 'unverified'})
    store.extraction_enabled = True
    try:
        job = store.ingest_event(admin, parent)['jobs'][0]
    finally:
        store.extraction_enabled = False
    with store.transaction() as c:
        c.execute("UPDATE memory.jobs SET state='running',fence=7,lease_until=clock_timestamp()+interval '1 minute' WHERE id=%s", (job,))
    assert store.complete_job(job, 7, extraction_receipt())
    with store.transaction() as c:
        child = c.execute('SELECT id FROM memory.memory_items WHERE project_id=%s AND parent_item_id=%s', (pid, parent['item_id'])).fetchone()['id']
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    card = open_memory(page, 'Bloqueo de la proyección')
    focus_is_inside(card)
    activate(button(card, 'Validar'))
    asked = card.locator('.memory-ask')
    expect(asked).to_contain_text('Se guarda como versión 2, validada con tu nombre. El texto no cambia.')
    expect(asked).not_to_contain_text('se retira')
    expect(asked.locator('textarea')).to_be_focused()
    activate(button(card, 'Confirmar validación'))
    expect(card.get_by_text('Indica en qué te basas para validarla.')).to_be_visible()  # it has no evidence yet
    assert kept(store, admin, pid, parent['item_id'])['version'] == 1
    type_field(asked.locator('textarea'), 'fixture://prueba-93')
    activate(button(card, 'Confirmar validación'))
    expect(card.get_by_text('Validada. Ahora es la versión 2.')).to_be_visible()
    expect(card.locator('.memory-versions button')).to_have_text(['v2', 'v1'])
    focus_is_inside(card)
    assert kept(store, admin, pid, child), 'what was extracted survives the validation'
    snapshot(page, 'E2E-09-extracted-kept')

    activate(button(card, 'Corregir'))
    form = page.locator('.memory-form')
    notice = form.locator('.text-change')
    expect(notice).to_have_text('')
    expect(button(form, 'Guardar siguiente versión')).to_be_visible()
    type_field(form.get_by_label('Contenido y contexto aplicable', exact=True), 'La proyección usa leases')
    expect(notice).to_contain_text('Al cambiar el texto se retira la memoria que Kairos extrajo de ella.')
    snapshot(page, 'E2E-09-extracted-notice')
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)
    page.set_viewport_size({'width': 1280, 'height': 900})
    activate(button(form, 'Guardar y retirar lo extraído'))
    expect(form).to_have_count(0)
    expect(card.locator('.memory-versions button')).to_have_text(['v3', 'v2', 'v1'])
    expect(card.locator('.memory-text')).to_contain_text('La proyección usa leases')
    focus_is_inside(card)
    assert kept(store, admin, pid, child) is None, 'and it goes with the text it was taken from'
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).to_have_count(0)
    expect(page.get_by_role('button', name='Structured learning', exact=True)).to_have_count(0)
    expect(page.locator('#main :focus, #main:focus')).to_have_count(1)


def conflict_flow(page, other, store, admin):
    """Two people correct the same memory at once: the second one is told, loses nothing of its own and undoes nothing of the other's."""
    from memory_platform.tests.test_store import event
    pid, title = 'conflict-e2e', 'Tamaño de la tanda'
    review_project(store, admin, pid, 'A la vez')
    memory = event(pid, generate=False, session_id='qa-conflict', payload={'title': title, 'content': 'Tandas de 10', 'category': 'Datos', 'tags': ['cola'], 'evidence': ['fixture://medida'], 'validation_status': 'unverified'})
    store.ingest_event(admin, memory)
    login(page, 'reviewer-one', keyboard=True)
    login(other, 'reviewer-two', keyboard=True)
    cards, forms = [], []
    for person in (page, other):
        person.goto(BASE + f'/portal.html?project={pid}&view=memory')
        cards.append(open_memory(person, title))
        activate(button(cards[-1], 'Corregir'))
        forms.append(person.locator('.memory-form'))
        expect(forms[-1]).to_be_visible()
    mine, theirs = forms
    type_field(theirs.get_by_label('Contenido y contexto aplicable', exact=True), 'Tandas de 50')
    type_field(theirs.get_by_label('Categoría', exact=True), 'Operación')
    activate(button(theirs, 'Guardar siguiente versión'))
    expect(theirs).to_have_count(0)
    expect(other.locator('.memory-versions button')).to_have_text(['v2', 'v1'])

    type_field(mine.get_by_label('Título', exact=True), 'Tamaño de cada tanda')
    type_field(mine.get_by_label('Categoría', exact=True), 'Rendimiento')
    activate(button(mine, 'Guardar siguiente versión'))
    said = page.get_by_role('dialog').last.locator(SAID)
    for text in ('Se guardó la versión 2 mientras escribías', 'si guardas, será la 3', 'Lo que no habías tocado se ha puesto al día: Contenido', 'mira los campos que cambiasteis los dos'):
        expect(said).to_contain_text(text)
    expect(mine.get_by_label('Contenido y contexto aplicable', exact=True)).to_have_value('Tandas de 50')
    expect(mine.get_by_label('Título', exact=True)).to_have_value('Tamaño de cada tanda')
    expect(mine.get_by_label('Categoría', exact=True)).to_have_value('Rendimiento')
    expect(mine.locator('.their-values')).to_have_text('CategoríaOperación')
    see = button(mine, 'Ver la versión nueva')
    expect(see).to_be_focused()
    assert kept(store, admin, pid, memory['item_id'])['version'] == 2, 'nothing is saved over the other one without asking'
    snapshot(page, 'E2E-09-conflict')
    page.keyboard.press('Enter')
    expect(mine.locator('.memory-theirs')).to_contain_text('Tandas de 50')
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)
    snapshot(page, 'E2E-09-conflict-phone')
    page.set_viewport_size({'width': 1280, 'height': 900})
    activate(button(mine, 'Guardar siguiente versión'))
    expect(mine).to_have_count(0)
    expect(page.locator('.memory-versions button')).to_have_text(['v3', 'v2', 'v1'])
    focus_is_inside(cards[0])
    now = kept(store, admin, pid, memory['item_id'])
    assert [now[key] for key in ('version', 'title', 'content', 'category', 'tags')] == [3, 'Tamaño de cada tanda', 'Tandas de 50', 'Rendimiento', ['cola']], now

    # The other one still has version 2 open, and validates it: what it wrote as evidence is not lost.
    card = cards[1]
    activate(button(card, 'Validar'))
    type_field(card.locator('.memory-ask textarea'), 'fixture://revisado')
    activate(button(card, 'Confirmar validación'))
    expect(card).to_contain_text('Alguien cambió esta memoria mientras la tenías abierta. No se ha guardado nada.')
    expect(button(card, 'Ver la versión nueva')).to_be_focused()
    other.keyboard.press('Enter')
    expect(card.locator('.memory-versions button')).to_have_text(['v3', 'v2', 'v1'])
    focus_is_inside(card)
    activate(button(card, 'Validar'))
    expect(card.locator('.memory-ask textarea')).to_have_value('fixture://revisado')
    activate(button(card, 'Confirmar validación'))
    expect(card.get_by_text('Validada. Ahora es la versión 4.')).to_be_visible()
    now = kept(store, admin, pid, memory['item_id'])
    assert (now['title'], now['validation_status'], now['evidence']) == ('Tamaño de cada tanda', 'validated', ['fixture://medida', 'fixture://revisado']), now


def budget_flow(page, _other, store, admin):
    """E2E-01 of the memory-learning test plan: a context within 1000 tokens, copied as it is seen, with the keyboard and on a phone."""
    from memory_platform.tests.test_store import event
    pid = 'budget-e2e'
    review_project(store, admin, pid, 'Con presupuesto')
    for number in range(1, 31):
        store.ingest_event(admin, event(pid, generate=False, session_id='qa-budget', occurred_at=f'2026-11-{number:02d}T10:00:00Z', payload={
            'title': f'Decisión {number} <b>sin marcado</b>', 'content': f'Los leases «{number}» usan fencing. ' * 12,
            **({'evidence': ['fixture://budget'], 'validation_status': 'validated'} if number <= 10 else {})}))
    page.context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=BASE)
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=search&tab=context')
    type_field(page.get_by_label('¿Qué necesitas resolver?', exact=True), 'fencing')
    choose(page.get_by_label('Cuánto puede ocupar', exact=True), 'Hasta 1000 tokens')
    activate(button(page, 'Preparar contexto para la tarea'))
    box = page.locator('.context-text')
    expect(box).to_contain_text('de los 1000 que has elegido')
    taken, text = map(int, re.search(r'ocupa unos (\d+) tokens de los 1000 que has elegido\. Lo que copias aquí son unos (\d+)', box.inner_text()).groups())
    assert 0 < text < taken <= 1000, (text, taken)
    for group in ('Reciente', 'Validado', 'Relevante para tu tarea'):
        expect(box.get_by_role('listitem').filter(has_text=group)).to_have_text(re.compile(r': \d+ \(unos \d+ tokens\)$'))
    expect(box).to_contain_text('No ha cabido todo.')
    activate(box.get_by_role('button', name='Copiar el contexto', exact=True))
    expect(box.get_by_role('status')).to_have_text('Contexto copiado.')
    shown = box.locator('pre').evaluate('node => node.textContent')
    assert shown.count(f'[episodic:{pid}:') >= 3 and '<b>sin marcado</b>' in shown, shown
    assert page.evaluate('navigator.clipboard.readText()').replace('\r\n', '\n') == shown
    snapshot(page, 'E2E-01-context-budget')
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)
    box.scroll_into_view_if_needed()
    snapshot(page, 'E2E-01-context-budget-phone')


def usage_flow(page, other, store, admin):
    """E2E-02 of the memory-learning test plan: the counts of a memory in its card and of a project in its page, which opening the card does not change."""
    from memory_platform.tests.test_store import event
    pid = 'usage-e2e'
    review_project(store, admin, pid, 'Con uso')
    used, unmeasured = (event(pid, generate=False, session_id='qa-usage', payload={'title': title, 'content': 'Sintética'}) for title in ('Con cuentas', 'Sin medir'))
    for value in (used, unmeasured):
        store.ingest_event(admin, value)
    with store.transaction() as c:
        c.execute("INSERT INTO memory.item_usage(project_id,item_id,day,injected,cited,opened) VALUES(%s,%s,(clock_timestamp() AT TIME ZONE 'UTC')::date,12,3,2)", (pid, used['item_id']))
    login(page, 'reviewer-one', keyboard=True)

    def use(title):
        page.goto(BASE + f'/portal.html?project={pid}&view=memory')
        card = open_memory(page, title)
        section = card.locator('section').filter(has=heading_of(page, 'Uso'))
        expect(section).not_to_contain_text('Cargando el uso')
        return section
    for _ in range(2):  # and again after a whole load of the page
        section = use('Con cuentas')
        for said in ('Entregada 12 veces.', 'Citada 3 veces.', 'Es un mínimo', 'Abierta 2 veces.', 'Se mide desde el'):
            expect(section).to_contain_text(said)
        store.usage.flush(force=True)  # what was opened waits in the server up to 30 seconds
    section.scroll_into_view_if_needed()
    snapshot(page, 'E2E-02-card-usage')
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)
    snapshot(page, 'E2E-02-card-usage-phone')
    page.set_viewport_size({'width': 1280, 'height': 900})
    # The use arrives when the buttons are already there, and moves none of them.
    held = []
    page.route('**/v1/notes/*/usage?*', lambda route: held.append(route))
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    with page.expect_request('**/v1/notes/*/usage?*'):
        card = open_memory(page, 'Con cuentas')
    expect(card).to_contain_text('Cargando el uso')
    before = button(card, 'Validar').bounding_box()
    held.pop().continue_()
    expect(card).to_contain_text('Citada 3 veces.')
    page.unroute('**/v1/notes/*/usage?*')
    assert button(card, 'Validar').bounding_box() == before, before
    section = use('Sin medir')
    expect(section).to_contain_text('Aún sin medir')
    expect(section).not_to_contain_text('Citada')
    store.usage.flush(force=True)
    with store.transaction() as c:
        rows = [(row['item_id'], row['opened']) for row in c.execute('SELECT item_id,opened FROM memory.item_usage WHERE project_id=%s', (pid,)).fetchall()]
    assert rows == [(used['item_id'], 2)], rows

    page.goto(BASE + f'/portal.html?project={pid}&view=project')
    panel = page.locator('.panel').filter(has=heading_of(page, 'Uso de la memoria'))
    for said in ('Citadas: 25 %.', 'no una nota', '1 memoria en uso.'):
        expect(panel).to_contain_text(said)
    snapshot(page, 'E2E-02-project-usage')
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)

    # When the use cannot be read, the rest of the card is there.
    other.route('**/v1/notes/*/usage?*', lambda route: route.abort('failed'))
    login(other, 'reviewer-one', keyboard=True)
    other.goto(BASE + f'/portal.html?project={pid}&view=memory')
    card = open_memory(other, 'Con cuentas')
    expect(card).to_contain_text('El uso no se ha podido cargar.')
    expect(card.locator('.memory-text')).to_contain_text('Sintética')
    expect(button(card, 'Validar')).to_be_visible()


def chained_review_flow(page, _other, store, admin):
    """«Revisar una a una»: validate, correct, withdraw and pass, with the keyboard, on a computer and on a phone, while somebody else withdraws one."""
    from memory_platform.tests.test_store import event
    pid = 'queue-e2e'
    review_project(store, admin, pid, 'Por revisar')
    waiting = [event(pid, generate=False, session_id='qa-queue', occurred_at=f'2026-11-10T10:0{9 - number}:00Z',
                     payload={'title': f'Pendiente {number}', 'content': f'Decisión {number}', 'evidence': [f'fixture://{number}'], 'validation_status': 'unverified'}) for number in range(1, 7)]
    for value in waiting:
        store.ingest_event(admin, value)
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/app/?project={pid}')
    block = page.locator('.panel').filter(has=heading_of(page, 'Pendiente de ti'))
    expect(block).to_contain_text('6 memorias sin validar en Por revisar.')
    activate(block.get_by_text('Revisar una a una', exact=True))
    card = page.get_by_role('dialog')
    queue = card.locator('.memory-queue')

    def at(number, left):
        expect(card.get_by_role('heading', name=f'Pendiente {number}', exact=True)).to_be_visible()
        expect(queue).to_contain_text(left)
        expect(card.locator('.memory-actions')).to_be_visible()
        focus_is_inside(card)
        fits(page)
    at(1, 'Quedan 5 después de esta.')
    snapshot(page, 'E2E-07-review')
    activate(button(card, 'Validar'))
    expect(queue).not_to_be_visible()  # one question at a time
    activate(button(card, 'Confirmar validación'))
    at(2, 'Quedan 4 después de esta.')
    expect(card).to_contain_text('Validada. Ahora es la versión 2.')
    activate(button(card, 'Corregir'))
    form = page.locator('.memory-form')
    type_field(form.get_by_label('Título', exact=True), 'Pendiente 2, corregida')
    activate(button(form, 'Guardar siguiente versión'))
    expect(form).to_have_count(0)
    at(3, 'Quedan 3 después de esta.')
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)
    snapshot(page, 'E2E-07-review-phone')
    activate(button(card, 'Retirar'))
    activate(button(card, 'Confirmar retirada'))
    at(4, 'Quedan 2 después de esta.')
    store.ingest_event(admin, event(pid, item_id=waiting[4]['item_id'], version=2, event_type='delete', generate=False, payload={'title': 'Pendiente 5', 'content': ''}))
    activate(button(card, 'Siguiente'))
    at(6, 'Es la última.')
    activate(button(card, 'Terminar'))
    expect(card.get_by_role('heading', name='Revisión terminada', exact=True)).to_be_focused()
    expect(card).to_contain_text('Has pasado 2 sin cambiarlas.')
    activate(button(card, 'Cerrar'))
    expect(card).to_have_count(0)
    page.set_viewport_size({'width': 1280, 'height': 900})
    found = [kept(store, admin, pid, value['item_id']) for value in waiting]
    assert [row and (row['title'], row['validation_status']) for row in found] == [('Pendiente 1', 'validated'), ('Pendiente 2, corregida', 'unverified'), None, ('Pendiente 4', 'unverified'), None, ('Pendiente 6', 'unverified')], found


def drawn_size(page, canvas):
    """What the map takes of its place, in pixels, and the short side of the place. The page reads the picture itself: there is no library of images here."""
    import base64
    drawn = base64.b64encode(picture(page, clip=canvas.bounding_box(), timeout=60000)).decode()  # a slow machine is always drawing it: `canvas.screenshot` would wait for it to be still
    width, height, side = page.evaluate("""async data => {
        const image = new Image(); image.src = 'data:image/png;base64,' + data; await image.decode();
        const sheet = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height }).getContext('2d'); sheet.drawImage(image, 0, 0);
        const { data: dots } = sheet.getImageData(0, 0, image.width, image.height); let [left, top, right, bottom] = [image.width, image.height, 0, 0];
        for (let y = 4; y < image.height - 4; y++) for (let x = 4; x < image.width - 4; x++) { const at = 4 * (y * image.width + x);
            if (Math.abs(dots[at] - 8) + Math.abs(dots[at + 1] - 12) + Math.abs(dots[at + 2] - 20) > 60) { left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); bottom = Math.max(bottom, y); } }
        return [right - left, bottom - top, Math.min(image.width, image.height)]; }""", drawn)
    return (width, height), side


def map_flow(page, _other, store, admin):
    """E2E-10 of the identity-oauth test plan (CA-69, CA-71): the map draws how the memories are related, one kind can be turned off, and Inicio says when the facts are not drawn."""
    from memory_platform.tests.test_store import event
    pid = 'map-e2e'
    review_project(store, admin, pid, 'Con relaciones')

    def save(title, **more):
        payload = {'title': title, 'content': title, **more.pop('payload', {})}
        payload['content'] = ' '.join([title, *(fact['evidence_quote'] for fact in payload.get('facts', []))])
        value = event(pid, generate=False, occurred_at='2026-11-10T10:00:00Z', payload=payload, **more)
        store.ingest_event(admin, value)
        return value['item_id']
    fact = lambda subject, predicate, target: {'subject': subject, 'predicate': predicate, 'object': target, 'evidence_quote': f'{subject} {predicate} {target}'}
    old = save('Reintentar sin límite', session_id='qa-map-1')
    save('Reintentar tres veces', session_id='qa-map-2', event_type='correction', payload={'supersedes': old})
    save('La cola tiene un aviso', session_id='qa-map-2', payload={'facts': [fact('La cola', 'avisa a', 'guardia'), fact('T-30', 'toca', 'cola.py')]})

    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=search&tab=map')
    kinds = page.get_by_role('group', name='Relaciones que se muestran', exact=True)
    expect(kinds).to_be_visible()
    expect(page.locator('canvas')).to_be_visible(timeout=20000)
    rows = page.locator('.map-edge-row')
    drawn = lambda: [row.split(' → ') for row in rows.locator('p:first-child').all_inner_texts()]
    before = drawn()
    # It opens framed, once it has settled (at most in fifteen seconds), and «Centrar mapa» gives the same frame.
    canvas = page.locator('.memory-map-canvas')
    canvas.scroll_into_view_if_needed()
    page.wait_for_timeout(18000)
    opened, side = drawn_size(page, canvas)
    snapshot(page, 'E2E-09-map-framed')
    assert .5 * side < max(opened) <= side, f'the map fills its place, and fits in it from any side: {opened} of {side}'
    activate(button(page, 'Centrar mapa'))
    canvas.scroll_into_view_if_needed()
    page.wait_for_timeout(1500)
    centred, _ = drawn_size(page, canvas)
    assert all(abs(one - two) <= .02 * side for one, two in zip(opened, centred)), (opened, centred)
    assert ['Reintentar tres veces', 'sustituye a', 'Reintentar sin límite'] in before and ['T-30', 'toca', 'cola.py'] in before, before
    ends = {end for source, _label, target in before for end in (source, target)}
    assert {'Reintentar sin límite', 'Reintentar tres veces', 'La cola tiene un aviso'} <= ends, 'a memory with a relation is never alone'
    colors = kinds.locator('.map-swatch').evaluate_all('marks => marks.map(mark => mark.style.backgroundColor)')
    assert len(colors) == kinds.get_by_role('checkbox').count() == len(set(colors)) >= 4, colors
    structural = kinds.get_by_role('checkbox', name=re.compile('^Trabajo: '))
    expect(structural).to_be_checked()
    toggle(structural)
    expect(rows.filter(has_text='T-30 → toca → cola.py')).to_have_count(0)
    expect(rows.filter(has_text='La cola → avisa a → guardia')).to_have_count(1)
    expect(page.locator('.map-status')).to_contain_text(f'de {len(before)} relaciones.')
    expect(structural).to_be_focused()
    snapshot(page, 'E2E-10-kinds')
    toggle(structural)
    expect(rows).to_have_count(len(before))
    page.set_viewport_size({'width': 375, 'height': 812})
    fits(page)
    page.set_viewport_size({'width': 1280, 'height': 900})

    said = page.locator('.home-projection')
    home = BASE + f'/app/?project={pid}'
    page.goto(home)
    expect(heading_of(page, 'Pendiente de ti')).to_be_visible()
    expect(said).to_have_count(0)
    store.set_policy(admin, pid, {'capture_mode': 'summary', 'temporal_projection': False})
    page.goto(home)
    expect(said).to_contain_text('los hechos se guardan, pero no se dibujan en el mapa.')


def two_pages_flow(page, other, store, admin):
    """The same person has Kairos open twice: each page works, with what was being written, until another account enters in one of them."""
    pid = 'pages-e2e'
    review_project(store, admin, pid, 'En dos pestañas')
    home = BASE + f'/portal.html?project={pid}&view=memory'

    def write(tab, title):
        activate(tab.get_by_role('button', name='Nueva memoria'))
        form = tab.locator('.memory-form')
        unfold_advanced(form)
        for label, value in (('Título', title), ('Contenido y contexto aplicable', 'Escrito en una de las dos'), ('Sesión de origen', 'qa-pages')):
            type_field(form.get_by_label(label, exact=True), value)
        return form

    def written():
        with store.transaction() as c:
            return sorted(row['title'] for row in c.execute("SELECT body->'payload'->>'title' AS title FROM memory.events WHERE project_id=%s", (pid,)).fetchall())

    login(page, 'reviewer-one', keyboard=True)
    page.goto(home)
    form = write(page, 'Desde la primera')
    second = page.context.new_page()
    try:
        second.goto(home)
        expect(second.get_by_role('button', name='Nueva memoria')).to_be_visible()
        status = page.get_by_role('dialog').locator(SAID)
        activate(button(form, 'Guardar memoria'))
        expect(status).to_contain_text('Recibido')
        form = write(second, 'Desde la segunda')
        activate(button(form, 'Guardar memoria'))
        expect(second.get_by_role('dialog').locator(SAID)).to_contain_text('Recibido')
    finally:
        second.close()  # a page behind another one cannot be photographed
    assert written() == ['Desde la primera', 'Desde la segunda'], 'each one once'

    # Another account enters in the second page: what the first one shows is not saved in its name, and stays written.
    activate(button(page.get_by_role('dialog'), 'Cerrar'))
    form = write(page, 'De la primera persona')
    login(other, 'reviewer-two')
    page.context.add_cookies([cookie for cookie in other.context.cookies() if cookie['name'] == 'memory_session'])
    activate(button(form, 'Guardar memoria'))
    expect(status).to_contain_text('Tu acceso no permite esta acción.')
    expect(form.get_by_label('Título', exact=True)).to_have_value('De la primera persona')
    assert len(written()) == 2


def back_flow(page, _other, store, admin):
    """The buttons of the browser close what is open on top of the view they leave, unless something written there would be lost."""
    from memory_platform.tests.test_store import event
    pid, title = 'back-e2e', 'La cola usa leases'
    review_project(store, admin, pid, 'De ida y vuelta')
    store.ingest_event(admin, event(pid, generate=False, session_id='qa-back', payload={'title': title, 'content': 'Texto de la cola', 'source': {'uri': 'fixture://cola'}}))
    login(page, 'reviewer-one', keyboard=True)
    dialogs = page.get_by_role('dialog')
    at = lambda view: page.locator(f'[data-view={view}][aria-current=page]')
    page.goto(BASE + f'/portal.html?project={pid}&view=search')
    for view in ('memory', 'work'):
        activate(page.locator(f'[data-view={view}]'))
        expect(at(view)).to_be_visible()
    page.evaluate('history.back()')
    expect(at('memory')).to_be_visible()

    card = open_memory(page, title)
    rows = card.locator('.key-dates').evaluate("""list => [...list.querySelectorAll('dt')].map(name => [name, name.nextElementSibling].map(node => {
        const text = document.createRange(); text.selectNodeContents(document.createTreeWalker(node, NodeFilter.SHOW_TEXT).nextNode());  // the words, not the box of a button
        return text.getBoundingClientRect().bottom; }))""")
    assert len(rows) >= 4 and all(abs(name - value) < 1.5 for name, value in rows), f'each name of Origen is on the line of its value: {rows}'
    snapshot(page, 'E2E-08-card-origin')
    page.evaluate('history.forward()')
    expect(at('work')).to_be_visible()
    expect(dialogs).to_have_count(0)
    page.evaluate('history.back()')
    expect(at('memory')).to_be_visible()
    open_memory(page, title)
    page.evaluate('history.back()')
    expect(at('search')).to_be_visible()
    expect(dialogs).to_have_count(0)
    expect(page.locator('#main')).to_be_focused()

    page.evaluate('history.forward()')
    expect(at('memory')).to_be_visible()
    activate(button(open_memory(page, title), 'Corregir'))
    text = page.locator('.memory-form').get_by_label('Contenido y contexto aplicable', exact=True)
    type_field(text, 'Texto que no quiero perder')
    page.evaluate('history.back()')
    expect(dialogs.last.locator(SAID)).to_contain_text('Tienes algo sin guardar')
    expect(text).to_have_value('Texto que no quiero perder')
    expect(at('memory')).to_have_count(1)
    expect(page).to_have_url(re.compile(r'[?&]view=memory\b'))  # the portal puts it back a moment later
    fits(page)
    snapshot(page, 'E2E-08-back-keeps-what-is-written')
    activate(button(dialogs.last, 'Cerrar'))  # said by the person: it is discarded
    expect(dialogs).to_have_count(1)
    page.evaluate('history.back()')
    expect(dialogs).to_have_count(0)


def held_history_flow(page, _other, store, admin):
    """A step of the browser that is held leaves its history as it was: the pages before and after are still there."""
    pid = 'steps-e2e'
    review_project(store, admin, pid, 'Paso a paso')
    login(page, 'reviewer-one', keyboard=True)
    at = lambda view: page.locator(f'[data-view={view}][aria-current=page]')
    page.goto(BASE + f'/portal.html?project={pid}&view=home')
    expect(at('home')).to_be_visible()
    for view in ('search', 'memory', 'work'):
        activate(page.locator(f'[data-view={view}]'))
        expect(at(view)).to_be_visible()
    page.evaluate('history.back()')
    expect(at('memory')).to_be_visible()
    place = lambda: page.evaluate('[history.length, history.state?.step, location.search]')
    here = place()
    activate(page.get_by_role('button', name='Nueva memoria'))
    title = page.locator('.memory-form').get_by_label('Título', exact=True)
    type_field(title, 'A medias')
    for steps in ('history.go(-1)', 'history.go(1)', 'history.go(-2)', 'history.back(); history.back()', 'history.forward()'):
        page.evaluate(steps)
        expect(page.get_by_role('dialog').locator(SAID)).to_contain_text('Tienes algo sin guardar')
        page.wait_for_timeout(700)
        assert place() == here, (steps, place(), here)
        expect(title).to_have_value('A medias')
        expect(at('memory')).to_have_count(1)
    activate(button(page.get_by_role('dialog'), 'Cerrar'))
    for steps, view in ((1, 'work'), (-3, 'home'), (1, 'search'), (1, 'memory'), (1, 'work'), (-2, 'search')):
        page.evaluate(f'history.go({steps})')
        expect(at(view)).to_be_visible()
    assert place()[0] == here[0], place()


def lost_answers_flow(page, _other, store, admin):
    """The server did it and its answer was lost: the portal finds out what there is, and says that."""
    pid = 'lost-e2e'
    review_project(store, admin, pid, 'Con respuestas perdidas')
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    bar = page.get_by_role('region', name='Actividad en vivo', exact=True)
    expect(bar).to_contain_text('Actividad en vivo conectada')

    def done_and_lost(route):
        if route.request.method in ('POST', 'PUT'):
            route.fetch()
            route.abort()
        else:
            route.fallback()

    page.route('**/memory-api/v1/events', done_and_lost)
    activate(page.get_by_role('button', name='Nueva memoria'))
    form = page.locator('.memory-form')
    unfold_advanced(form)
    for label, value in (('Título', 'Guardada sin respuesta'), ('Contenido y contexto aplicable', 'Sintética'), ('Sesión de origen', 'qa-lost')):
        type_field(form.get_by_label(label, exact=True), value)
    activate(button(form, 'Guardar memoria'))
    said = page.get_by_role('dialog').locator(SAID)
    expect(said).to_contain_text('Memoria guardada, aunque su respuesta no llegó', timeout=15000)
    snapshot(page, 'E2E-11-lost-answer')
    activate(button(page.get_by_role('dialog'), 'Cerrar'))
    expect(page.locator('.memory-row').filter(has_text='Guardada sin respuesta')).to_have_count(1)
    page.wait_for_timeout(5000)
    expect(bar.locator('.activity-news')).to_have_text('')
    page.unroute('**/memory-api/v1/events')

    def make(name):
        page.goto(BASE + '/portal.html?view=project&tab=capture')
        create = page.locator('form').filter(has=page.locator('input[name=id]'))
        type_field(create.locator('input[name=id]'), name)
        type_field(create.locator('input[name=title]'), 'Proyecto ' + name)
        create.locator('select[name=new-capture]').select_option('summary')
        activate(button(create, 'Crear proyecto'))
        expect(page.locator('.live-status')).to_contain_text('Proyecto creado')
        return page.locator('.live-status').inner_text(), page.locator('select[name=capture_mode]')

    policy = '**/memory-api/v1/projects/*/policy'
    page.route(policy, done_and_lost)
    text, mode = make('lost-put-e2e')
    assert 'Los agentes ya pueden guardar en él' in text and 'desactivada' not in text, text
    expect(mode).to_have_value('summary')
    snapshot(page, 'E2E-08-lost-capture')
    page.unroute(policy)
    page.route(policy, lambda route: route.abort() if route.request.method == 'PUT' else route.fallback())
    text, mode = make('never-put-e2e')
    assert 'la captura sigue desactivada' in text, text
    expect(mode).to_have_value('off')
    page.unroute(policy)
    page.route('**/memory-api/v1/projects', done_and_lost)
    text, mode = make('lost-post-e2e')
    assert 'Los agentes ya pueden guardar en él' in text, text
    expect(mode).to_have_value('summary')
    page.unroute('**/memory-api/v1/projects')


def own_change_flow(page, _other, store, admin):
    """What a person has just done is not news for that person; what somebody else does is."""
    from memory_platform.tests.test_store import event
    pid = 'own-e2e'
    review_project(store, admin, pid, 'Con cambios propios')
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    bar = page.get_by_role('region', name='Actividad en vivo', exact=True)
    news = bar.locator('.activity-news')
    expect(bar).to_contain_text('Actividad en vivo conectada')
    activate(page.get_by_role('button', name='Nueva memoria'))
    form = page.locator('.memory-form')
    unfold_advanced(form)
    for label, value in (('Título', 'Escrita por mí'), ('Contenido y contexto aplicable', 'Sintética'), ('Sesión de origen', 'qa-own')):
        type_field(form.get_by_label(label, exact=True), value)
    activate(button(form, 'Guardar memoria'))
    expect(page.get_by_role('dialog').locator(SAID)).to_contain_text('Recibido')
    activate(button(page.get_by_role('dialog'), 'Cerrar'))
    page.wait_for_timeout(6000)  # the server looks for what is new every two seconds
    expect(news).to_have_text('')
    activate(page.locator('[data-view=work]'))
    expect(bar).to_contain_text('Actividad en vivo conectada')
    activate(page.locator('.work-create summary'))
    type_field(page.locator('input[name=work-list]'), 'Lista de prueba')
    type_field(page.locator('input[name=work-task]'), 'Tarea de prueba')
    activate(button(page, 'Guardar tarea'))
    card = page.locator('.work-card').filter(has=heading_of(page, 'Lista de prueba'))
    activate(button(card, 'Archivar'))
    expect(card).to_have_count(0)
    page.wait_for_timeout(6000)
    expect(news).to_have_text('')
    snapshot(page, 'E2E-11-own-change')
    store.ingest_event(admin, event(pid, generate=False, payload={'title': 'De otra persona', 'content': 'Sintética'}))
    expect(news).to_contain_text('Hay actividad nueva', timeout=15000)


def new_project_flow(page, _other, store, admin):
    """A new project says what the capture is, and an agent can save in it at once if that is what was chosen."""
    from memory_platform.tests.test_store import event
    review_project(store, admin, 'first-e2e', 'Primero')

    def make(pid, mode, consent=False):
        page.goto(BASE + '/portal.html?view=project&tab=capture')
        form = page.locator('form').filter(has=page.locator('input[name=id]'))
        expect(form.locator('select[name=new-capture]')).to_have_value('off')
        type_field(form.locator('input[name=id]'), pid)
        type_field(form.locator('input[name=title]'), 'Proyecto ' + pid)
        form.locator('select[name=new-capture]').select_option(mode)
        fits(page)
        snapshot(page, f'E2E-08-new-project-{mode}')
        activate(button(form, 'Crear proyecto'))
        if consent:
            expect(form.get_by_role('status')).to_contain_text('Confirma la revisión del consentimiento')
            toggle(form.get_by_role('checkbox'))
            activate(button(form, 'Crear proyecto'))
        expect(page.locator('select[name=capture_mode]')).to_have_value(mode)

    def saves(pid):
        headers = {'Origin': BASE, 'X-CSRF-Token': page.request.get(API + '/auth/me').json()['csrf_token']}
        return page.request.post(API + '/events', headers=headers, data=event(pid, generate=False, payload={'title': 'Primer uso', 'content': 'Sintético'})).status

    login(page, 'reviewer-one', keyboard=True)
    make('new-off-e2e', 'off')
    expect(page.locator('body')).to_contain_text('los agentes no podrán guardar nada hasta que la actives aquí')
    assert saves('new-off-e2e') == 403
    make('new-summary-e2e', 'summary')
    expect(page.locator('body')).to_contain_text('Los agentes ya pueden guardar en él')
    assert saves('new-summary-e2e') in (200, 202)
    make('new-full-e2e', 'full', consent=True)
    assert store.capture_policy(admin, 'new-full-e2e')['capture_mode'] == 'full'

    # It ends when the person is already in another view: it is in the menu, and what they write stays.
    held = []
    asks = lambda: page.evaluate("!dispatchEvent(new Event('beforeunload', { cancelable: true }))")
    page.goto(BASE + '/portal.html?view=project&tab=capture')
    form = page.locator('form').filter(has=page.locator('input[name=id]'))
    type_field(form.locator('input[name=id]'), 'new-late-e2e')
    type_field(form.locator('input[name=title]'), 'Proyecto que tarda')
    assert not asks()
    page.route('**/v1/projects', lambda route: held.append(route) if route.request.method == 'POST' else route.continue_())
    activate(button(form, 'Crear proyecto'))
    page.wait_for_timeout(300)
    assert len(held) == 1 and asks()
    activate(page.locator('[data-view=search]'))
    question = page.locator('#main input[name=q], #main textarea[name=q]')
    type_field(question, 'A medio escribir')
    assert asks()
    held.pop().continue_()
    expect(page.locator('.live-status')).to_contain_text('Proyecto que tarda')
    expect(page.locator('.project-tree summary').filter(has_text='Proyecto que tarda')).to_have_count(1)
    expect(question).to_have_value('A medio escribir')
    expect(question).to_be_focused()
    assert not asks()
    snapshot(page, 'E2E-08-new-project-elsewhere')
    page.unroute('**/v1/projects')


def search_shows(page, pid, title, shown):
    """«Buscar» of the portal, from a whole load: whether the memory comes back."""
    page.goto(BASE + f'/portal.html?project={pid}&view=search')
    page.get_by_label('¿Qué necesitas resolver?', exact=True).fill(title)
    page.locator('.search-panel').get_by_role('button', name='Buscar', exact=True).click()
    expect(page.locator('.results-heading')).to_be_visible()
    expect(page.get_by_role('button', name=title, exact=True)).to_have_count(1 if shown else 0)


def proposals_flow(page, other, store, admin):
    """E2E-03 of the memory-learning test plan: accept, snooze and reject from «Revisión», and whoever may not validate gets an explanation."""
    from memory_platform import review
    from memory_platform.tests.test_store import event
    pid = 'review-e2e'
    review_project(store, admin, pid, 'Con revisión')
    titles = ('Antigua que sobra <b>sin marcado</b>', 'Antigua para después', 'Antigua que se queda')
    old = [event(pid, generate=False, session_id='qa-review', payload={'title': title, 'content': f'Contenido de la memoria {number}'}) for number, title in enumerate(titles)]
    witness = event(pid, generate=False, session_id='qa-review', payload={'title': 'Reciente y en uso', 'content': 'Sintética'})
    valid = event(pid, generate=False, session_id='qa-review', payload={'title': 'Antigua ya validada', 'content': 'Contenido validado', 'evidence': ['fixture://review'], 'validation_status': 'validated'})
    for value in (*old, valid, witness):
        store.ingest_event(admin, value)
    with store.transaction() as c:
        for value in (*old, valid):
            c.execute("UPDATE memory.memory_items SET occurred_at=now()-interval '200 days' WHERE project_id=%s AND id=%s", (pid, value['item_id']))
            c.execute("UPDATE memory.events SET created_at=now()-interval '200 days' WHERE project_id=%s AND body->>'item_id'=%s", (pid, value['item_id']))
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=home')
    activate(page.locator('[data-view=review]'))
    # Nobody measures the project yet: nothing is proposed, and the page says so.
    expect(page.get_by_role('heading', name='Este proyecto aún no se mide', exact=True)).to_be_visible()
    expect(page.locator('.state.empty')).to_contain_text('más de 180 días')  # the term that the server says
    capture(page, 'E2E-03-review-not-measured')

    def measure(days):
        with store.transaction() as c:
            c.execute("""INSERT INTO memory.item_usage(project_id,item_id,day,injected,cited,opened) SELECT %s,%s,(now() AT TIME ZONE 'UTC')::date-ago,1,0,0 FROM unnest(%s::int[]) ago""",
                      (pid, witness['item_id'], list(days)))
    measure(range(10))
    page.reload()
    expect(page.locator('.state.empty')).to_contain_text('La primera propuesta no puede llegar antes del')
    capture(page, 'E2E-03-review-measuring')
    measure([185, *range(10, 40)])
    review.Maintenance(store, 180).run()
    page.reload()
    rows = page.locator('.review-item')
    expect(rows).to_have_count(4)
    expect(rows.filter(has_text='pero no se borra')).to_have_count(3)
    expect(rows.filter(has_text='si confirmas que sigue valiendo')).to_have_count(1)
    expect(page.locator('.review-item b')).to_have_count(0)
    capture(page, 'E2E-03-review-queue')

    # A refusal far from the top of the list is said in its own card.
    page.route(re.compile(r'/review/[^/?]+$'), lambda route: route.fulfill(status=403, json={'error': {'code': 'forbidden', 'message': 'Operation not permitted'}}))
    fourth = rows.nth(3)
    activate(fourth.get_by_role('button', name=re.compile('^Posponer')))
    expect(fourth.get_by_role('status')).to_contain_text('Tu acceso no permite esta acción')
    expect(page.locator('.review-status')).to_have_text('')
    capture(page, 'E2E-03-review-refusal')
    page.unroute(re.compile(r'/review/[^/?]+$'))

    # With the term at 0 nothing is snoozed. The server of this run has a term: only that field of its answer is changed on the way.
    def switched_off(route):
        answer = route.fetch()
        route.fulfill(response=answer, json={**answer.json(), 'archive_after_days': 0})
    page.route(re.compile(r'/review\?'), switched_off)
    page.reload()
    expect(page.get_by_text('Las propuestas automáticas están desactivadas en este servidor.', exact=False)).to_be_visible()
    expect(rows).to_have_count(4)
    expect(page.get_by_role('button', name=re.compile('^Posponer'))).to_have_count(0)
    capture(page, 'E2E-03-review-term-off')
    page.unroute(re.compile(r'/review\?'))
    page.reload()
    expect(rows).to_have_count(4)
    expect(rows.first.get_by_role('button', name=re.compile('^Leer la memoria'))).to_be_visible()
    said = page.locator('.review-status')
    for label, title, result in (('Archivar', titles[0], 'archivada. No se ha borrado'), ('Posponer 30 días', titles[1], 'pospuesta 30 días'), ('No archivar', titles[2], 'Propuesta descartada'),
                                 ('Sigue valiendo', 'Antigua ya validada', 'sigue valiendo')):
        activate(button(page, f'{label}: {title}'))
        expect(said).to_contain_text(result)
        expect(page.get_by_role('button', name=title, exact=True)).to_have_count(0)
        if rows.count():
            expect(page.locator('.review-item :focus')).to_have_count(1)  # the keyboard goes on in the list
    expect(page.get_by_role('heading', name='No hay nada que decidir', exact=True)).to_be_visible()
    expect(said).to_be_focused()
    with store.transaction() as c:
        states = {row['item_id']: row['status'] for row in c.execute('SELECT item_id,status FROM memory.review_queue WHERE project_id=%s', (pid,)).fetchall()}
    assert states == {old[0]['item_id']: 'accepted', old[1]['item_id']: 'snoozed', old[2]['item_id']: 'rejected', valid['item_id']: 'accepted'}, states
    for title, shown in zip((*titles, 'Antigua ya validada'), (False, True, True, True)):
        search_shows(page, pid, title, shown)
    # Without `validate`: no entry, and the address explains why.
    login(other, 'reader')
    other.goto(BASE + '/portal.html?project=project-a&view=review')
    expect(other.get_by_role('heading', name='En este proyecto no puedes revisar', exact=True)).to_be_visible()
    expect(other.locator('[data-view=review]')).to_have_count(0)
    expect(other.locator('.review-item')).to_have_count(0)
    snapshot(other, 'E2E-03-review-no-permission')


def archive_flow(page, _other, store, admin):
    """E2E-04 of the memory-learning test plan: archived from its card and taken out from «Revisión», a memory comes back with the same text and versions."""
    from memory_platform.tests.test_store import event
    pid = 'archive-e2e'
    title = 'Memoria de dos versiones'
    review_project(store, admin, pid, 'Con archivo')
    first = event(pid, generate=False, session_id='qa-archive', payload={'title': title, 'content': 'Primer texto'})
    store.ingest_event(admin, first)
    store.ingest_event(admin, {**first, 'event_id': str(uuid.uuid4()), 'version': 2, 'payload': {**first['payload'], 'content': 'Segundo texto <b>literal</b>'}})

    def stored():
        with store.transaction() as c:
            return c.execute('SELECT version,canonical_hash,payload,archived_at IS NOT NULL AS archived FROM memory.memory_items WHERE project_id=%s AND id=%s', (pid, first['item_id'])).fetchone()
    before = stored()
    login(page, 'reviewer-one', keyboard=True)
    search_shows(page, pid, title, True)
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    card = open_memory(page, title)
    activate(button(card, 'Archivar'))
    expect(card.locator('.memory-ask')).to_contain_text('No se borra')
    capture(page, 'E2E-04-archive-confirm', full_page=False)
    activate(button(card, 'Confirmar archivado'))
    expect(card).to_contain_text('Está archivada')
    expect(button(card, 'Desarchivar')).to_be_visible()
    focus_is_inside(card)
    snapshot(page, 'E2E-04-archived-card')
    assert stored()['archived']
    search_shows(page, pid, title, False)
    page.goto(BASE + f'/portal.html?project={pid}&view=review&tab=archived')
    expect(page.get_by_role('button', name=title, exact=True)).to_be_visible()
    capture(page, 'E2E-04-archived-list')
    activate(button(page, f'Desarchivar: {title}'))
    expect(page.locator('.review-status')).to_contain_text('desarchivada')
    expect(page.locator('.review-status')).to_be_focused()
    expect(page.get_by_role('heading', name='No hay nada archivado', exact=True)).to_be_visible()
    search_shows(page, pid, title, True)
    card = open_memory(page, title)
    expect(card.locator('.memory-versions button')).to_have_text(['v2', 'v1'])
    expect(card).to_contain_text('Segundo texto <b>literal</b>')
    assert stored() == before, stored()


def trash_flow(page, other, store, admin):
    """E2E-05 of the memory-learning test plan: what was withdrawn comes back from «Papelera» and is found again; what was erased for good is nowhere."""
    from memory_platform import erasure, trash
    from memory_platform.tests.test_store import event, extraction_receipt
    pid = 'trash-e2e'
    review_project(store, admin, pid, 'Con papelera')
    review_project(store, admin, 'trash-empty-e2e', 'Sin retiradas')
    titles = {'ui': 'Retirada a mano <b>sin marcado</b>', 'child': 'Con algo extraído', 'asked': 'Con la extracción pendiente', 'raced': 'La recupera otra persona',
              'refused': 'Con la captura apagada', 'erased': 'Borrada para siempre'}

    def saved(title, extract=False):
        value = event(pid, generate=extract, session_id='qa-trash', payload={'title': title, 'content': f'Use fencing before projection ({title})', 'validation_status': 'unverified'})
        store.extraction_enabled = extract
        try:
            receipt = store.ingest_event(admin, value)
        finally:
            store.extraction_enabled = False
        return value, receipt

    def withdraw(value):
        store.ingest_event(admin, {**value, 'event_id': str(uuid.uuid4()), 'version': 2, 'event_type': 'delete', 'generate': False, 'payload': {'title': 'Retirada', 'content': ''}})

    def row_of(key):
        with store.transaction() as c:
            return c.execute('SELECT version,deleted,payload FROM memory.memory_items WHERE project_id=%s AND id=%s', (pid, values[key]['item_id'])).fetchone()

    values = {'ui': saved(titles['ui'])[0]}
    values['child'], receipt = saved(titles['child'], extract=True)
    job = receipt['jobs'][0]
    with store.transaction() as c:
        c.execute("UPDATE memory.jobs SET state='running',fence=7,lease_until=clock_timestamp()+interval '1 minute' WHERE id=%s", (job,))
    assert store.complete_job(job, 7, extraction_receipt())
    values['asked'] = saved(titles['asked'], extract=True)[0]
    for key in ('raced', 'refused', 'erased'):
        values[key] = saved(titles[key])[0]
    for key in ('child', 'asked', 'raced', 'refused', 'erased'):
        withdraw(values[key])
    erasure.erase(store, {'kind': 'memory', 'project_id': pid, 'id': values['erased']['item_id'], 'version': None}, admin, 'synthetic erasure of the browser test')

    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    card = open_memory(page, titles['ui'])
    activate(button(card, 'Retirar'))
    expect(card.locator('.memory-ask')).to_contain_text('su texto no se borra')
    expect(card.locator('.memory-ask')).to_contain_text('puede recuperarla desde la papelera')
    capture(page, 'E2E-05-withdraw-confirm', full_page=False)
    activate(button(card, 'Confirmar retirada'))
    expect(card).to_contain_text('La puedes recuperar en «Memoria», pestaña «Papelera».')
    assert row_of('ui')['payload']['title'] == 'Retirada en el portal', row_of('ui')['payload']
    page.keyboard.press('Escape')

    activate(page.locator('[data-tab=trash]'))
    rows = page.locator('.trash-item')
    expect(rows).to_have_count(5)
    expect(page.locator('[data-tab=trash]')).to_have_attribute('aria-current', 'page')
    expect(page.locator('.trash-item b')).to_have_count(0)
    expect(page.locator('#main')).not_to_contain_text(titles['erased'])
    expect(page.locator('.view-content')).to_contain_text('Lo retirado se guarda sin plazo.')
    capture(page, 'E2E-05-trash-list')

    def entry(key):
        return rows.filter(has_text=titles[key])

    def ask(key):
        activate(button(page, f'Recuperar: {titles[key]}'))
        expect(entry(key).locator('.trash-ask')).to_contain_text('Vuelve como versión nueva, con el texto que tenía al retirarla.')
        expect(entry(key).locator('.trash-ask p').first).to_be_focused()

    def confirm_it(key):
        activate(button(page, f'Confirmar recuperación: {titles[key]}'))

    ask('child')
    expect(entry('child')).to_contain_text('Vuelve también lo que Kairos extrajo de ella.')
    expect(entry('child').get_by_role('checkbox')).to_have_count(0)
    capture(page, 'E2E-05-confirm')
    activate(button(page, f'Cancelar: {titles["child"]}'))
    expect(button(page, f'Recuperar: {titles["child"]}')).to_be_focused()

    ask('asked')
    box = page.get_by_role('checkbox', name=f'Volver a extraer: {titles["asked"]}', exact=True)
    expect(box).not_to_be_checked()
    capture(page, 'E2E-05-confirm-extract')

    # A refusal of the server: the project stopped capturing while the page was open.
    store.set_policy(admin, pid, {'capture_mode': 'off', 'temporal_projection': True})
    ask('refused')
    confirm_it('refused')
    expect(entry('refused').locator('.trash-said')).to_have_text('Este proyecto tiene la captura desactivada. Actívala para recuperar memorias.')
    expect(page.locator('.trash-status')).to_have_text('')
    assert row_of('refused')['deleted']
    capture(page, 'E2E-05-refusal')
    store.set_policy(admin, pid, {'capture_mode': 'summary', 'temporal_projection': True})
    activate(button(page, f'Cancelar: {titles["refused"]}'))

    ask('ui')
    confirm_it('ui')
    done = page.locator('.trash-note').filter(has_text=titles['ui'])
    expect(done).to_contain_text('recuperada.')
    expect(rows).to_have_count(4)
    expect(page.locator('.trash-item :focus')).to_have_count(1)  # the keyboard goes on in the list
    expect(page.locator('.view-content')).to_contain_text('4 memorias retiradas cargadas')

    # The simple race: somebody else recovered it while this page showed it. The same answer, and no other version.
    trash.restore(store, admin, pid, values['raced']['item_id'], 2)
    ask('raced')
    confirm_it('raced')
    expect(page.locator('.trash-note').filter(has_text=titles['raced'])).to_contain_text('recuperada.')
    assert row_of('raced')['version'] == 3, row_of('raced')

    ask('child')
    confirm_it('child')
    expect(page.locator('.trash-note').filter(has_text=titles['child'])).to_contain_text('También ha vuelto lo que Kairos extrajo de ella.')
    box.check()
    confirm_it('asked')  # its confirmation was still open
    expect(page.locator('.trash-note').filter(has_text=titles['asked'])).to_contain_text('la extracción está apagada en este servidor')
    capture(page, 'E2E-05-recovered')

    # A 404 reads the list again, to know that there is still access: what was said of the other rows stays, and so does the keyboard, which a browser takes from a node that is put back.
    restores = re.compile(r'/trash/[^/?]+/restore$')
    page.route(restores, lambda route: route.fulfill(status=404, json={'error': {'code': 'not_found', 'message': 'Not found'}}))
    ask('refused')
    with page.expect_response(re.compile(r'/trash\?')):
        confirm_it('refused')
    nothing_left = page.locator('.state.empty')
    expect(nothing_left).to_contain_text('No hay memorias retiradas.')
    expect(page.locator('.trash-note')).to_have_count(5)
    gone = page.locator('.trash-note').filter(has_text=titles['refused']).locator('.trash-said')
    expect(gone).to_contain_text('Ya no está en la papelera.')
    expect(gone).to_be_focused()
    capture(page, 'E2E-05-gone')
    page.unroute(restores)

    activate(button(page, f'Abrir su ficha: {titles["ui"]}'))
    card = page.get_by_role('dialog')
    expect(card).to_contain_text('Recuperada de la versión 1.')
    capture(page, 'E2E-05-recovered-card', full_page=False)
    page.keyboard.press('Escape')
    search_shows(page, pid, titles['ui'], True)
    search_shows(page, pid, titles['erased'], False)

    # Retiring with the capture off promises no recovery.
    store.set_policy(admin, pid, {'capture_mode': 'off', 'temporal_projection': True})
    page.goto(BASE + f'/portal.html?project={pid}&view=memory')
    card = open_memory(page, titles['ui'])
    activate(button(card, 'Retirar'))
    activate(button(card, 'Confirmar retirada'))
    # The confirmation says the same of the capture: what is awaited is the sentence of after.
    expect(card).to_contain_text('Está en «Memoria», pestaña «Papelera». Mientras la captura siga desactivada en este proyecto, no se podrá recuperar.')
    expect(card.locator('.memory-ask:visible')).to_have_count(0)
    expect(card).not_to_contain_text('La puedes recuperar')
    capture(page, 'E2E-05-withdrawn-capture-off', full_page=False)
    page.keyboard.press('Escape')
    store.set_policy(admin, pid, {'capture_mode': 'summary', 'temporal_projection': True})

    # The session ends between the list and the press: no title stays.
    page.goto(BASE + f'/portal.html?project={pid}&view=memory&tab=trash')
    expect(rows).to_have_count(2)
    page.route(restores, lambda route: route.fulfill(status=401, json={'error': {'code': 'unauthorized', 'message': 'Unauthorized'}}))
    ask('ui')
    confirm_it('ui')
    expect(rows).to_have_count(0)
    expect(page.locator('.trash-status')).to_have_text('No se ha recuperado. La sesión ha caducado. Vuelve a entrar.')
    expect(page.locator('.trash-status')).to_be_focused()
    expect(page.locator('.view-content')).not_to_contain_text(titles['refused'])
    capture(page, 'E2E-05-session-ended')
    page.unroute(restores)

    page.goto(BASE + '/portal.html?project=trash-empty-e2e&view=memory&tab=trash')
    expect(page.locator('.state.empty')).to_contain_text('No hay memorias retiradas.')
    capture(page, 'E2E-05-empty')
    # Without `write`: no tab, and the address explains why.
    login(other, 'reader')
    other.goto(BASE + '/portal.html?project=project-a&view=memory&tab=trash')
    expect(other.get_by_role('heading', name='En este proyecto no puedes ver la papelera', exact=True)).to_be_visible()
    expect(other.locator('[data-tab=trash]')).to_have_count(0)
    expect(other.locator('.trash-item')).to_have_count(0)
    snapshot(other, 'E2E-05-no-permission')


def search_flow(page, _other, store, admin):
    """T-04 of search-and-worker: the text that matched, two dates and more results, with the keyboard and on a phone."""
    from memory_platform.tests.test_store import event
    pid = 'search-e2e'
    review_project(store, admin, pid, 'Con mucho que buscar')
    for number in range(1, 31):
        store.ingest_event(admin, event(pid, generate=False, session_id='qa-search', occurred_at=f'2026-02-{number:02d}T23:30:00Z' if number <= 28 else f'2026-01-{number:02d}T23:30:00Z', payload={
            'title': f'Cierre {number} <b>sin marcado</b>', 'content': 'Relleno largo. ' * 60 + f'La factura «{number}» 🎉 se paga el viernes. ' + 'Resto. ' * 60}))
    login(page, 'reviewer-one', keyboard=True)
    page.goto(BASE + f'/portal.html?project={pid}&view=search')
    ask, results = lambda: activate(page.locator('.search-panel').get_by_role('button', name='Buscar', exact=True)), page.locator('.result-card')
    type_field(page.get_by_label('¿Qué necesitas resolver?', exact=True), 'facturas')
    ask()
    expect(results).to_have_count(20)
    first = results.first
    expect(first.locator('mark')).to_have_text(['factura'])
    expect(first.locator('.excerpt')).to_contain_text('🎉 se paga el viernes')
    expect(first).to_contain_text('2026')
    assert results.locator('b').count() == 0, 'a title with tags is text'
    seen = results.locator('h3').all_inner_texts()
    capture(page, 'search-marked')
    activate(button(page, 'Ver más'))
    expect(results).to_have_count(30)
    assert results.locator('h3').all_inner_texts()[:20] == seen, 'what was seen does not move'
    expect(page.locator('.results-more')).to_contain_text('10 resultados más')
    expect(results.nth(20).locator('.title-button')).to_be_focused()

    # 23:30 in UTC on the 8th is already the 9th in Madrid: with days of UTC it would bring the 9th and the 10th.
    page.get_by_label('Desde', exact=True).fill('2026-02-09')
    page.get_by_label('Hasta', exact=True).fill('2026-02-10')
    expect(page.locator('.search-dates')).to_contain_text('Los documentos no tienen fecha')
    ask()
    expect(results).to_have_count(2)
    assert sorted(re.search(r'Cierre (\d+)', text)[1] for text in results.locator('h3').all_inner_texts()) == ['8', '9']
    capture(page, 'search-dates')
    card = page.get_by_role('dialog')
    activate(results.first.locator('.title-button'))
    expect(card.locator('.memory-actions')).to_be_visible()
    page.keyboard.press('Escape')
    expect(results).to_have_count(2)
    expect(page.get_by_label('Desde', exact=True)).to_have_value('2026-02-09')
    activate(button(page, 'Limpiar filtros'))
    expect(page.get_by_label('Desde', exact=True)).to_have_value('')


def crowded_flow(page, _other, store, admin):
    """T-05 of search-and-worker: with more projects than a search takes, it looks in 20 and lets choose. The last one: it gives a person many projects, and takes them back."""
    from memory_platform.tests.test_store import event
    names = [f'crowd-{number:02d}' for number in range(25)]
    for name in names:
        review_project(store, admin, name, f'Del montón {name[-2:]}')
    store.ingest_event(admin, event(names[24], generate=False, session_id='qa-crowd', payload={'title': 'En el último proyecto', 'content': 'Una cisterna sintética'}))
    try:
        login(page, 'reviewer-one', keyboard=True)
        page.goto(BASE + '/portal.html?view=search')
        chooser = page.locator('.project-scope')
        expect(chooser.locator('summary')).to_have_text(re.compile(r'^Buscas en 20 de \d+ proyectos$'))
        type_field(page.get_by_label('¿Qué necesitas resolver?', exact=True), 'cisterna')
        activate(page.locator('.search-panel').get_by_role('button', name='Buscar', exact=True))
        expect(page.get_by_role('button', name='En el último proyecto', exact=True)).to_be_visible()  # the one with the newest activity is among the 20
        activate(chooser.locator('summary'))
        expect(chooser.locator('input:disabled')).not_to_have_count(0)
        capture(page, 'search-projects')
        activate(button(chooser, 'Quitar todos'))
        expect(chooser.get_by_role('checkbox').first).to_be_focused()
        go = page.locator('.search-panel').get_by_role('button', name='Buscar', exact=True)
        go.click()  # from here it is more than the 100 steps of `tab_to` away: one for each project
        expect(page.locator('.results')).to_contain_text('Elige al menos un proyecto')
        chooser.get_by_label('Del montón 03', exact=True).check()
        expect(chooser.locator('summary')).to_contain_text('Buscas en 1 de')
        go.click()
        expect(page.get_by_role('heading', name='No hay coincidencias', exact=True)).to_be_visible()
        with page.expect_response(lambda answer: answer.url.endswith('/v1/graph')) as drawn:  # before the projects are taken back
            page.locator('[data-tab=map]').click()
        assert drawn.value.request.post_data_json['project_ids'] == [names[3]]
        expect(page.locator('.project-scope summary')).to_contain_text('Buscas en 1 de')
    finally:
        with store.transaction() as c:
            c.execute('DELETE FROM memory.project_grants WHERE project_id=ANY(%s)', (names,))


PEOPLE = (('E2E-03-review-decide', proposals_flow), ('E2E-04-archive-and-back', archive_flow), ('E2E-05-trash', trash_flow), ('E2E-08-back-and-forward', back_flow), ('E2E-08-held-steps', held_history_flow), ('E2E-11-lost-answers', lost_answers_flow), ('E2E-11-own-change-is-not-news', own_change_flow), ('E2E-08-new-project-capture', new_project_flow), ('E2E-09-validate-keeps-extracted', extracted_flow), ('E2E-09-correct-at-once', conflict_flow), ('E2E-07-review-one-by-one', chained_review_flow), ('E2E-10-map-relations', map_flow), ('E2E-01-two-pages', two_pages_flow), ('E2E-01-context-budget', budget_flow), ('E2E-02-usage', usage_flow), ('search-marks-dates-more', search_flow), ('search-in-many-projects', crowded_flow))


# What each case makes the server or the network refuse on purpose: the browser writes a line for each one.
PROVOKED = {
    'E2E-04-injected-network-error-real-retry': ('net::ERR_FAILED',),
    'E2E-01-global-users': ('401',),  # its sessions are closed, and the account disabled
    'E2E-02-my-account': ('401',),
    'E2E-06-sharing': ('403', '404'),  # the reads of the test renew the token of the page, which asks for the new one; and a project opened by somebody who was removed
    'E2E-03-connect-application': ('403', '404'),
    'E2E-03-connect-accounts': ('403', '503'),
    'E2E-04-device-code': ('404', '429'),
    'E2E-09-correct-at-once': ('409',),
    'E2E-01-two-pages': ('403',),
    'E2E-11-lost-answers': ('net::ERR_FAILED',),
    'E2E-02-usage': ('net::ERR_FAILED',),
    'E2E-03-review-decide': ('403',),
    'E2E-05-trash': ('403', '404', '401'),
}


def console_is_clean():
    """No page broke, and nothing was refused but what a case refuses on purpose. A browser without a session asks who it is, and is told 401."""
    def expected(line):
        refused = re.match(r'Failed to load resource: (?:the server responded with a status of (\d+)|(net::\w+))', line['text'])
        return bool(refused) and ((refused[1], urlsplit(line['url']).path) == ('401', '/memory-api/v1/auth/me') or (refused[1] or refused[2]) in PROVOKED.get(line['case'], ()))
    unexpected = [line for line in console if not expected(line)]
    assert not unexpected, json.dumps(unexpected, ensure_ascii=False)


def run_people_views(store, admin):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox', '--disable-dev-shm-usage', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])  # the map draws in 3D
        for name, flow in PEOPLE:
            page, other = (watched(browser.new_context(viewport={'width': 1280, 'height': 900}, locale='es-ES', timezone_id='Europe/Madrid')).new_page() for _ in range(2))
            try:
                page.set_default_timeout(7000)
                other.set_default_timeout(7000)
                check(name, lambda: flow(page, other, store, admin), page)
            finally:
                other.context.close()
                page.context.close()
        browser.close()


def run_access_views():
    # Keep one-time key displays out of traces, and never share cookies between actors.
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox', '--disable-dev-shm-usage'])
        for name, flow in (('E2E-01-global-users', global_users_flow), ('E2E-02-my-account', account_flow),
                           ('E2E-03-agent-keys', keys_flow), ('E2E-04-delegated-users', delegation_flow), ('E2E-05-invitation', invitation_flow), ('E2E-05-applications', applications_flow), ('E2E-06-sharing', sharing_flow), ('E2E-06-member-exit', member_exit_flow), ('E2E-11-portal-details', portal_details_flow), ('E2E-11-connect-agent', connect_agent_flow), ('E2E-03-connect-application', connect_flow), ('E2E-03-connect-accounts', connect_accounts_flow), ('E2E-04-device-code', device_flow)):
            page = watched(browser.new_context(locale='es-ES', timezone_id='Europe/Madrid')).new_page()  # its own context, where a flow may open another tab
            other = watched(browser.new_context(locale='es-ES', timezone_id='Europe/Madrid')).new_page()
            client = pw.request.new_context()
            try:
                page.set_default_timeout(7000)
                other.set_default_timeout(7000)
                check(name, lambda: flow(page, other, client), page)
            finally:
                client.dispose()
                other.context.close()
                page.context.close()
        browser.close()


def main():
    assert os.geteuid()!=0
    root=Path(tempfile.mkdtemp(prefix='memory-e2e-pg-'))
    subprocess.run(['initdb','-D',str(root/'data'),'-A','trust','--encoding=UTF8','--no-locale'],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(['pg_ctl','-D',str(root/'data'),'-l',str(root/'pg.log'),'-o',f'-h 127.0.0.1 -p 55432 -k {root}','-w','start'],check=True,stdout=subprocess.DEVNULL)
    try:
        subprocess.run(['createdb','-h','127.0.0.1','-p','55432','-U','postgres','memory_test'],check=True)
        global GOOGLE
        expect.set_options(timeout=PATIENCE)
        with patch.object(e2e_fixture,'Settings',functools.partial(config.Settings,**harness_limits())):
            store,admin,server=start('postgresql://postgres@127.0.0.1:55432/memory_test')
        GOOGLE=server.fixture_google
        if os.environ.get('KAIROS_FOCUSED_BROWSER') not in ('1', 'people'):
            run_browser(store,admin)
        if os.environ.get('KAIROS_FOCUSED_BROWSER') != 'people':
            run_feature_views(store,admin)
            run_access_views()
        run_people_views(store,admin)
        (OUT/'browser-errors.json').write_text(json.dumps(console,ensure_ascii=False,indent=1))
        check('browser-console-clean',console_is_clean,None)
        report={'environment':'isolated real Chromium + PostgreSQL + FastAPI, synthetic data','generation_provider':'synthetic_fixture_no_external_calls','browser':subprocess.check_output(['chromium','--version'],text=True).strip(),'results':results,'passed':sum(r['status']=='passed' for r in results),'failed':sum(r['status']=='failed' for r in results)}
        # Preserve individual real assertion outcomes in the JSON reporter shape.
        report['stats']={'expected':report['passed'],'unexpected':report['failed'],'flaky':0,'skipped':0}
        report['suites']=[{'title':'Real Chromium portal','specs':[{'title':r['title'],'file':'memory_platform/tests/e2e_portal.py','tests':[{'expectedStatus':'passed','results':[{'status':r['status'],**({'error':{'message':r['error']}} if 'error' in r else {})}]}]} for r in results]}]
        (OUT/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print('QA_RESULT '+json.dumps({k:report[k] for k in ('browser','environment','passed','failed')},ensure_ascii=False),flush=True)
        exported={'E2E-04-native-map-webgl-details.jpg','M-01-mobile-bounds-menu-filter.jpg','E2E-04-real-search-context-source.jpg','E2E-08-public-home-docs-private-boundary.jpg','E2E-09-public-mobile-menu-keyboard.jpg','results.json','browser-errors.json'}
        for path in sorted(OUT.glob('*')):
            if path.name in exported and os.environ.get('KAIROS_QA_EXPORT') == '1':
                encoded=base64.b64encode(path.read_bytes()).decode()
                chunks=[encoded[i:i+4000] for i in range(0,len(encoded),4000)]
                for index,chunk in enumerate(chunks):
                    print('QA_BLOB '+json.dumps({'file':path.name,'part':index,'total':len(chunks),'data':chunk}),flush=True)
                    # Transport pacing only: never a browser assertion or wait.
                    time.sleep(1)
        if report['failed']:
            raise SystemExit(1)
    finally:
        if 'server' in locals():
            server.should_exit = True
            for replaced in server.fixture_patches:
                replaced.stop()
        subprocess.run(['pg_ctl','-D',str(root/'data'),'-m','fast','-w','stop'],check=True,stdout=subprocess.DEVNULL)
        assert root.parent==Path(tempfile.gettempdir()) and root.name.startswith('memory-e2e-pg-')
        shutil.rmtree(root)

if __name__=='__main__':
    main()

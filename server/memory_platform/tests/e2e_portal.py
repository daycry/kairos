"""Real browser E2E within a build-owned local PostgreSQL/HTTP environment.

QA_BLOB stdout records export evidence without Docker daemon volume access.
No sleeps/networkidle in browser assertions; selectors use accessible names.
M-01 / T-89 shares the four access cases. Starting at login, Tab reaches the
controls, Enter activates buttons and Space toggles checkboxes. Snapshots show
the focus ring and redact the one-time key. Visual review remains a manual step.
"""
import base64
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
from urllib.parse import parse_qsl, urlencode, urlsplit
import uuid
from playwright.sync_api import sync_playwright, expect
from memory_platform.tests.e2e_fixture import start, BASE

OUT=Path('/qa')
results=[]
GOOGLE = None  # the simulated provider of the fixture (`oidc_stub.GoogleStub`), set by `main`

def snapshot(page, name):
    path = OUT / (name + '.jpg')
    # Access flows may stop at the one-time notice even if an assertion fails.
    hidden = [page.locator('textarea[name=new-key]')]
    page.screenshot(path=str(path), type='jpeg', quality=25, full_page=False, mask=hidden)
    if path.stat().st_size > 25000:
        page.screenshot(path=str(path), type='jpeg', quality=10, full_page=False, mask=hidden)
    return path.name


def check(name, function, page):
    try:
        function()
        result={'title':name,'status':'passed'}
    except Exception as exc:
        result={'title':name,'status':'failed','error':str(exc)[:1600]}
        print(traceback.format_exc()[:1800],flush=True)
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
        context=browser.new_context(viewport={'width':1280,'height':900},locale='es-ES',timezone_id='Europe/Madrid')
        context.tracing.start(screenshots=True,snapshots=True,sources=True)
        page=context.new_page()
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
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
        root=browser.new_context(viewport={'width':1280,'height':900},locale='es-ES',timezone_id='Europe/Madrid').new_page()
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
            assert page.evaluate('Object.keys(localStorage)') == []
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
            menu=lambda target:target.locator('.navigation .nav-item span:last-child').all_inner_texts()
            shown=lambda target,view,tab=None:expect(target.locator('[data-tab][aria-current=page]' if tab else f'[data-view={view}][aria-current=page]')).to_have_attribute('data-tab' if tab else 'data-view',tab or view)
            entries=['Inicio','Buscar','Memoria','Trabajo','Sesiones','Proyecto']
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            shown(page,'memory')
            assert menu(page)==entries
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
            assert menu(root)==entries+['Diagnóstico']
            root.set_viewport_size({'width':375,'height':812})
            for view in ('home','search','memory','work','sessions','project','diagnostics'):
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
            d.get_by_label('Sesión de origen',exact=True).fill('qa-session')
            d.get_by_label('Etiquetas',exact=True).fill('coma, conservada\nUnicode ñ')
            d.get_by_label('Categoría',exact=True).fill('Arquitectura')
            d.get_by_role('button',name='Guardar memoria',exact=True).click()
            expect(d.get_by_role('status')).to_contain_text('Recibido')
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
            d.get_by_label('Sesión de origen',exact=True).fill('off-session')
            submitted=[]
            listener=lambda request:submitted.append(request.url) if request.url.endswith('/v1/events') else None
            page.on('request',listener)
            d.get_by_role('button',name='Guardar memoria',exact=True).click()
            expect(d.get_by_role('status')).to_contain_text('captura está desactivada')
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
            d.get_by_label('Tipo de memoria',exact=True).select_option('correction')
            d.get_by_label('Título',exact=True).fill('Corrección vigente QA')
            d.get_by_label('Contenido y contexto aplicable',exact=True).fill('La regla vigente usa leases.')
            d.get_by_label('Sesión de origen',exact=True).fill('qa-correction')
            d.get_by_label('Problema observado',exact=True).fill('Regla antigua incompleta')
            d.get_by_label('Corrección o decisión',exact=True).fill('Usar leases')
            d.get_by_label('Evidencia',exact=True).fill('fixture://correction')
            d.get_by_label('Elemento que corrige (opcional)',exact=True).fill(original['item_id'])
            assert 'validated' not in d.get_by_label('Estado de validación',exact=True).evaluate('(s)=>Array.from(s.options).map(o=>o.value)')
            d.get_by_role('button',name='Guardar memoria',exact=True).click()
            expect(d.get_by_role('status')).to_contain_text('Recibido')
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
            # What was retired is still in the log of events, closed until it is asked for.
            as_admin('diagnostics&tab=events')
            root.get_by_label('Filtrar elementos cargados',exact=True).fill('Corrección vigente QA')
            logged=root.get_by_role('article').first
            expect(logged.get_by_role('heading',name='Corrección vigente QA',exact=True)).not_to_be_visible()
            logged.get_by_text('Ver contenido',exact=True).click()
            expect(logged.get_by_role('heading',name='Corrección vigente QA',exact=True)).to_be_visible()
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
            expect(root.get_by_role('button',name='Reintentar pendientes',exact=True).first).to_be_visible()
        check('E2E-05-real-pg-failed-job',operations,root)
        def visitor(user,view='home'):
            """Another person, in a browser of their own."""
            target=browser.new_context(viewport={'width':1280,'height':900},locale='es-ES',timezone_id='Europe/Madrid').new_page()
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
            assert page.evaluate('Object.keys(localStorage)') == []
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
        def pagination():
            from memory_platform.tests.test_store import event
            for index in range(55):
                store.ingest_event(admin,event('project-a',generate=False,payload={'title':f'Página sintética {index:02d}','content':'Contenido sintético para cursor real'}))
            expected=len(store.list_notes(admin,'project-a',100))
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            activity=page.get_by_role('region',name='Actividad en vivo',exact=True)
            # Let initial durable SSE history finish its automatic refresh.
            expect(activity.get_by_text('Memoria actualizada con la actividad recibida',exact=True)).to_be_visible(timeout=15000)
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
            page.goto(BASE+'/portal.html?project=project-a&view=memory')
            activity=page.get_by_role('region',name='Actividad en vivo',exact=True)
            expect(activity.get_by_text('Actividad en vivo conectada',exact=True)).to_be_visible(timeout=10000)
            expect(page.get_by_role('heading',name='Nueva memoria recibida por SSE',exact=True)).to_have_count(0)
            # The newest first: a later date, not the identifier, puts it on the first real 50-row page.
            store.ingest_event(admin,event('project-a',occurred_at='2026-11-05T10:00:00Z',generate=False,payload={'title':'Nueva memoria recibida por SSE','content':'Actualización automática desde PostgreSQL real'}))
            expect(page.get_by_role('heading',name='Nueva memoria recibida por SSE',exact=True)).to_be_visible(timeout=15000)
            expect(activity.get_by_text('Memoria actualizada con la actividad recibida',exact=True)).to_be_visible()
        check('E2E-07-real-sse-memory-refresh',activity_live,page)
        def one_card():
            from memory_platform.tests.test_store import event
            title='Ficha única QA'
            written=[event('project-a',generate=False,session_id='qa-ficha',event_type='learning',occurred_at=f'2026-11-0{5+version}T10:00:00Z',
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
        (OUT/'browser-errors.json').write_text(json.dumps(errors,ensure_ascii=False))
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
        context = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='es-ES')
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
            page.get_by_role('button', name='＋ Nueva regla', exact=True).click()
            page.get_by_label('Título', exact=True).fill('Asterion rule: "sí", árbol 🌳')
            page.get_by_label('Contenido y contexto aplicable', exact=True).fill('Text <script>must stay text</script>')
            page.get_by_label('Sesión de origen', exact=True).fill('asterion-rules')
            page.get_by_role('button', name='Guardar memoria', exact=True).click()
            expect(page.get_by_text('Memoria recibida. Las proyecciones se verifican por separado.', exact=True)).to_be_visible()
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
            expect(page.get_by_text('assignee: Inés', exact=True)).to_be_visible()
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
    me = page.request.get(API + '/auth/me').json()
    write = {'Origin': BASE, 'X-CSRF-Token': me['csrf_token']}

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

    saved = page.request.post(API + '/projects/project-a/team-work', headers=write, data={'list': 'Lista por archivar', 'fields': {'task': 'Tarea que se conserva', 'status': 'doing'}, 'request_id': 'e2e-t92', 'expected_version': 0})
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
    stored = page.request.post(API + '/events', headers=write, data=event)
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

    login(other, 'share-member', keyboard=True)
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


def run_access_views():
    # Keep one-time key displays out of traces, and never share cookies between actors.
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox', '--disable-dev-shm-usage'])
        for name, flow in (('E2E-01-global-users', global_users_flow), ('E2E-02-my-account', account_flow),
                           ('E2E-03-agent-keys', keys_flow), ('E2E-04-delegated-users', delegation_flow), ('E2E-05-invitation', invitation_flow), ('E2E-05-applications', applications_flow), ('E2E-06-sharing', sharing_flow), ('E2E-06-member-exit', member_exit_flow), ('E2E-11-portal-details', portal_details_flow), ('E2E-11-connect-agent', connect_agent_flow), ('E2E-03-connect-application', connect_flow), ('E2E-03-connect-accounts', connect_accounts_flow), ('E2E-04-device-code', device_flow)):
            page = browser.new_context(locale='es-ES', timezone_id='Europe/Madrid').new_page()  # its own context, where a flow may open another tab
            other = browser.new_page(locale='es-ES', timezone_id='Europe/Madrid')
            client = pw.request.new_context()
            try:
                page.set_default_timeout(7000)
                other.set_default_timeout(7000)
                check(name, lambda: flow(page, other, client), page)
            finally:
                client.dispose()
                other.close()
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
        store,admin,server=start('postgresql://postgres@127.0.0.1:55432/memory_test')
        GOOGLE=server.fixture_google
        if os.environ.get('KAIROS_FOCUSED_BROWSER') != '1':
            run_browser(store,admin)
        run_feature_views(store,admin)
        run_access_views()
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

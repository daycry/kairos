"""The three pictures of the README (`docs/assets/screenshots`), taken again when the portal changes.

`python -m memory_platform.tests.readme_screens` in the image of `Dockerfile.e2e`, without network: PostgreSQL, the API, the portal and Google are those of the browser tests, and every name and memory
is made up. It leaves the files in `/qa`; look at them before you copy them.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

from playwright.sync_api import expect, sync_playwright

from memory_platform.tests import e2e_portal
from memory_platform.tests.accounts import link
from memory_platform.tests.e2e_fixture import BASE, start
from memory_platform.tests.test_store import event

PROJECT, USER = 'tienda-demo', 'ana-ejemplo'
OUT = Path('/qa')


def ident(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'kairos-readme/' + name))


DOCUMENTS = [
    ('pasarela', 'Guía de integración de la pasarela', 'Pagos', 'Guía de la pasarela de ejemplo: el pago se confirma con un webhook firmado y se reintenta tres veces.'),
    ('envios', 'Plantillas de correo', 'Correo', 'Cada correo tiene una plantilla con asunto, texto y versión sin imágenes.'),
]
# name, title, category, session, agent, validation, text, documents it rests on, initiative, facts
MEMORIES = [
    ('banco', 'El pago se confirma al volver del banco', 'Pagos', 'pagos-1', 'claude-code', 'unverified', 'La vuelta del navegador confirma el pago.', [], 'pagos', []),
    ('webhook-3', 'El webhook se reintenta tres veces', 'Pagos', 'pagos-1', 'claude-code', 'unverified',
     'Si la tienda no contesta en diez segundos, la pasarela repite el webhook del pago. El webhook se reintenta tres veces.', ['pasarela'], 'pagos', [('pasarela', 'repite', 'webhook')]),
    ('tarjetas', 'No se guardan tarjetas', 'Pagos', 'pagos-1', 'claude-code', 'validated', 'Solo la referencia que da la pasarela.', ['pasarela'], 'pagos', [('pasarela', 'da', 'referencia')]),
    ('stock', 'El stock se reserva al pagar', 'Catálogo', 'catalogo-1', 'codex', 'validated', 'Se reserva cuando el pago empieza y se libera a los quince minutos si no termina.', [], 'pagos',
     [('pago', 'reserva', 'stock')]),
    ('fotos', 'Las fotos se sirven en dos tamaños', 'Catálogo', 'catalogo-1', 'codex', 'observed', 'Lista y ficha. El original no se publica.', [], '', [('ficha', 'enseña', 'fotos')]),
    ('correo', 'El correo sale por una cola', 'Correo', 'correo-1', 'opencode', 'unverified', 'Un correo que falla no detiene el pedido: se reintenta desde la cola.', ['envios'], 'correo',
     [('pedido', 'envía', 'correo')]),
    ('asunto', 'El asunto lleva el número de pedido', 'Correo', 'correo-1', 'opencode', 'validated', 'Así el cliente lo encuentra y soporte también.', ['envios'], 'correo', [('correo', 'nombra', 'pedido')]),
    ('pago', 'El pago se confirma por webhook, no al volver del banco', 'Pagos', 'pagos-2', 'claude-code', 'validated',
     'El pedido cambia de estado solo cuando llega el webhook firmado. La vuelta del navegador solo enseña «Estamos confirmando tu pago». El webhook confirma el pago.',
     ['pasarela'], 'pagos', [('webhook', 'confirma', 'pago'), ('pago', 'cambia', 'pedido')]),
]


def seed(store, admin):
    store.create_project(admin, {'id': PROJECT, 'title': 'Tienda de ejemplo'})
    store.set_policy(admin, PROJECT, {'capture_mode': 'summary', 'temporal_projection': True})
    store.create_user(admin, {'username': USER, 'project_ids': [PROJECT], 'scopes': ['read', 'write', 'publish', 'validate']})
    link(store, USER)
    for name, title, category, text in DOCUMENTS:
        store.publish_document(admin, PROJECT, {
            'document_id': ident(name), 'version': 1, 'title': title, 'content': text, 'category': category, 'tags': ['guía'],
            'source': {'uri': f'https://example.com/{name}', 'sha256': hashlib.sha256(text.encode()).hexdigest()},
            'validation': {'status': 'validated', 'evidence': [f'https://example.com/{name}'], 'validated_by': USER}})
    for hour, (name, title, category, session, agent, state, text, evidence, initiative, facts) in enumerate(MEMORIES, 8):
        store.ingest_event(admin, event(
            PROJECT, generate=False, item_id=ident(name), session_id=session, agent_id=agent, event_type='correction' if name == 'pago' else 'learning', occurred_at=f'2026-12-29T{hour:02}:10:00Z',
            payload={'title': title, 'content': text, 'category': category, 'evidence': [f'documental:{PROJECT}:{ident(item)}:1' for item in evidence] or ['https://example.com/nota'], 'validation_status': state,
                     'source': {'uri': 'https://example.com/' + session}, 'tags': ['iniciativa:' + initiative] if initiative else [],
                     **({'supersedes': ident('banco')} if name == 'pago' else {}),
                     'facts': [{'subject': a, 'predicate': b, 'object': c, 'evidence_quote': text.split('.')[0] + '.'} for a, b, c in facts]}))


def shoot(page, name):
    e2e_portal.picture(page, path=str(OUT / (name + '.jpg')), type='jpeg', quality=80)


def pictures(page):
    e2e_portal.at_google(page, USER)
    page.goto(f'{BASE}/app/?project={PROJECT}')
    e2e_portal.button(page, 'Entrar con Google').click()
    expect(e2e_portal.button(page, 'Salir')).to_be_visible()
    page.goto(f'{BASE}/app/?project={PROJECT}&view=memory')
    expect(page.get_by_text(MEMORIES[-1][1], exact=True).first).to_be_visible()
    shoot(page, 'memoria')
    page.goto(f'{BASE}/app/?project={PROJECT}&view=search&tab=context')
    page.get_by_label('¿Qué necesitas resolver?', exact=True).fill('pasarela')
    page.get_by_label('Hechos y relaciones', exact=True).uncheck()
    e2e_portal.button(page, 'Preparar contexto para la tarea').click()
    title = page.get_by_role('heading', name='Contexto para tu tarea', exact=True)
    expect(title).to_be_visible()
    title.evaluate('node => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 440)')
    shoot(page, 'buscar-contexto')
    page.goto(f'{BASE}/app/?project={PROJECT}&view=search&tab=map')
    canvas = page.locator('canvas')
    expect(canvas).to_be_visible()
    page.wait_for_timeout(8000)  # the drawing settles by itself: there is nothing to wait for
    canvas.evaluate('node => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 150)')
    shoot(page, 'mapa')


def main():
    root = Path(tempfile.mkdtemp(prefix='memory-readme-pg-'))
    subprocess.run(['initdb', '-D', str(root / 'data'), '-A', 'trust', '--encoding=UTF8', '--no-locale'], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['pg_ctl', '-D', str(root / 'data'), '-l', str(root / 'pg.log'), '-o', f'-h 127.0.0.1 -p 55432 -k {root}', '-w', 'start'], check=True, stdout=subprocess.DEVNULL)
    try:
        subprocess.run(['createdb', '-h', '127.0.0.1', '-p', '55432', '-U', 'postgres', 'memory_test'], check=True)
        expect.set_options(timeout=e2e_portal.PATIENCE)
        store, admin, server = start('postgresql://postgres@127.0.0.1:55432/memory_test')
        e2e_portal.GOOGLE = server.fixture_google
        seed(store, admin)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox', '--disable-dev-shm-usage', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            page = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='es-ES', timezone_id='Europe/Madrid').new_page()
            try:
                pictures(page)
            except BaseException:
                shoot(page, 'fallo')
                raise
        server.should_exit = True
    finally:
        subprocess.run(['pg_ctl', '-D', str(root / 'data'), '-m', 'fast', '-w', 'stop'], check=True, stdout=subprocess.DEVNULL)


if __name__ == '__main__':
    assert os.geteuid() != 0
    main()

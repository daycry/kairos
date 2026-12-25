"""CA-53 (T-96): each point of the documentation of identities is where the criterion asks for it, in both languages, and it names what the server really has: the tables of the schema and the
routes of the authorization server. The parity table of the portal, `/v1` and `memory-admin` has its own test, `test_portal_parity.py`."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / 'server/memory_platform'
IDENTITY_TABLES = {'actor_identities', 'pending_links', 'invitations', 'oauth_clients', 'oauth_grants'}


def page(name, language):
    return (ROOT / 'docs' / (name + language)).read_text(encoding='utf-8')


def heading(text, title):
    """The section of a heading of level 2 or 3, up to the next one of its level or above."""
    match = re.search(rf'^(#{{2,3}}) {re.escape(title)}$', text, re.MULTILINE)
    if not match:
        raise AssertionError(f'no heading: {title}')
    return re.split(rf'^#{{1,{len(match[1])}}} ', text[match.end():], maxsplit=1, flags=re.MULTILINE)[0]


class IdentityGuideTests(unittest.TestCase):
    def test_the_architecture_explains_the_identities_and_the_authorization_server(self):
        schema = (SERVER / 'schema.sql').read_text(encoding='utf-8')
        code = (SERVER / 'oauth_routes.py').read_text(encoding='utf-8')
        paths = set(re.findall(r"'(/\.well-known/[a-z-]+|/app/[a-z]+)'", code))
        names = re.search(r"PREFIX \+ name for name in \(([^)]*)\)", code)[1]
        paths |= {'/oauth/' + name for name in re.findall(r"'(\w+)'", names)}
        self.assertEqual(len(paths), 9, paths)
        for language, titles in (('.md', ('Who is who: identities', 'The authorization server', 'Three components: server, kairos-mcp and client')),
                                 ('.es.md', ('Quién es quién: identidades', 'El servidor de autorización', 'Tres componentes: servidor, kairos-mcp y cliente'))):
            with self.subTest(language=language):
                text = page('architecture', language)
                who, authorization, components = (heading(text, title) for title in titles)
                for table in IDENTITY_TABLES:
                    self.assertIn(f'memory.{table}', schema)
                    self.assertIn(f'`{table}`', who + authorization)
                for path in paths:
                    self.assertIn(f'`{path}`', authorization)
                self.assertIn('`KAIROS_API_URL`', components, 'the hop of kairos-mcp to /v1')

    def test_the_architecture_says_that_an_old_account_keeps_the_hash_of_its_password(self):
        """No migration writes `password_hash` again, so an installation from 0.5.0 or earlier still has them, and so have its copies."""
        self.assertNotRegex((SERVER / 'schema.sql').read_text(encoding='utf-8'), r'(?i)update memory\.actors set[^;]*password_hash')
        for language, copies in (('.md', 'copies of the database'), ('.es.md', 'copias de la base')):
            lines = [line for line in page('architecture', language).splitlines() if '`password_hash`' in line]
            self.assertEqual(len(lines), 2)
            for line in lines:
                self.assertIn('0.5.0', line)
            self.assertIn(copies, lines[0])

    def test_the_identity_guide_covers_each_task(self):
        for language, titles in (('.md', ('2. Add a person', '3. Own and shared project', '5. Add an integration', '6. Rotation', '9. Recovery of the administrator')),
                                 ('.es.md', ('2. Alta de persona', '3. Proyecto propio y compartido', '5. Alta de integración', '6. Rotación', '9. Recuperación del administrador'))):
            with self.subTest(language=language):
                invite, share, connect, rotate, recover = (heading(page('identity', language), title) for title in titles)
                for section, text in ((invite, '/v1/invitations'), (share, '/members/'), (connect, 'OAuth'), (rotate, 'CI'), (recover, 'link-identity')):
                    self.assertIn(text, section)

    def test_the_index_of_operations_leads_to_google_the_public_address_the_way_out_and_cloudflare(self):
        for language in ('.md', '.es.md'):
            with self.subTest(language=language):
                index, configuration = page('operations', language), page('configuration', language)
                for target in (f'configuration{language}#', f'operations-access{language}#', f'server-install{language}#cloudflare'):
                    self.assertIn(f']({target}', index)
                for name in ('MEMORY_PUBLIC_URL', 'MEMORY_OIDC_GOOGLE_CLIENT_ID', 'memory-egress'):
                    self.assertIn(name, configuration)


if __name__ == '__main__':
    unittest.main()

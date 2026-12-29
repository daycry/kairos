"""T-96: the recovery of the guides leaves nothing out of what Compose really has. They are followed by hand on the worst day, so a service that keeps writing, a copy that never starts again or a volume
that is missing from a list is found here and not there."""
from pathlib import Path
import re
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging/standalone'))
import stack  # noqa: E402

GUIDES = {'docs/operations-backup.md': ('### Put the restored database into service', '## Copy the quick package'),
          'docs/operations-backup.es.md': ('### Poner en servicio la base restaurada', '## Copiar el paquete rápido')}


def section(text, heading):
    """From the heading to the next one of its level or above."""
    level = len(heading.split()[0])
    body = text.split(heading + '\n', 1)[1]
    return re.split(rf'^#{{1,{level}}} ', body, maxsplit=1, flags=re.MULTILINE)[0]


def blocks(text):
    """The lines that somebody can paste."""
    return [line for body in re.findall(r'(?ms)^ *```\w*\n(.*?)^ *```', text) for line in body.splitlines()]


class RestoreGuideTests(unittest.TestCase):
    def each(self):
        return [tuple(section((ROOT / name).read_text(encoding='utf-8'), heading) for heading in headings) for name, headings in GUIDES.items()]

    def test_the_swap_stops_every_service_of_the_database_and_starts_again_the_optional_ones(self):
        services = yaml.safe_load((ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))['services']
        running = {name: service for name, service in services.items() if 'memory_dsn' in service.get('secrets', ()) and service.get('restart') not in (None, 'no')}
        optional = {name: service['profiles'][0] for name, service in running.items() if 'memory' not in service['profiles']}
        self.assertEqual(set(optional), {'memory-backup', 'memory-probe', 'memory-alerts'})
        for restore, _ in self.each():
            stop = next(line for line in restore.splitlines() if ' stop ' in line)
            self.assertLessEqual(set(running), set(stop.split()))
            for name, profile in optional.items():
                self.assertIn(f'--profile {profile} ', stop, 'without its profile Compose does not know the service')
                self.assertIn(f'docker compose --profile {profile} up -d {name}', restore, 'a deployment does not start what was stopped (refresh_operator_services)')

    def test_the_folder_of_the_restore_is_one_and_is_made_before_it_is_used(self):
        """With a copy that is still in the volume, nobody goes through the steps that make the folder."""
        for name, (restore, _) in zip(GUIDES, self.each()):
            with self.subTest(guide=name):
                made = re.search(r'mkdir -m 700 (\S+) && cd (\S+)\n', (ROOT / name).read_text(encoding='utf-8'))
                self.assertEqual(made[1], made[2])
                self.assertRegex(restore, rf'\n +RESTORE=/\S+/{re.escape(made[1])}/restore\n')
                self.assertLess(restore.index('mkdir -p "$RESTORE"'), restore.index('> "$RESTORE/target.dsn"'))

    def test_the_lists_of_volumes_are_the_ones_of_the_package(self):
        volumes = set(stack.stack('model', 384)['volumes'])
        for _, copy in self.each():
            lists = [set(line.split(' in ', 1)[1].split(';')[0].split()) for line in copy.splitlines() if line.strip().startswith('for v in ')]
            lists += [set(re.findall(r"'([a-z-]+)'", line)) for line in copy.splitlines() if line.strip().startswith('foreach ')]
            self.assertEqual(lists, [volumes] * 4, 'copy and restore, for a shell and for PowerShell')

    def test_the_quick_package_can_be_restored_next_to_damaged_volumes_and_without_a_connection(self):
        for _, copy in self.each():
            self.assertIn('\ndocker compose -p NAME down\n', copy, 'pasted as it is, it finds no project')
            self.assertEqual(copy.count('-v "kairos2_${v}:/target"'), 2, 'by hand too, it goes next to the damaged volumes')
            self.assertNotRegex(copy, r'(?m)^\s*docker compose .*down (-v|--volumes)')
            self.assertIn('--user 0 --entrypoint sh kairos-local/api:', copy)

    def test_the_guides_give_the_commands_of_the_backup_scripts(self):
        for name, (_, copy) in zip(GUIDES, self.each()):
            package = (ROOT / 'packaging/standalone' / ('README.es.md' if name.endswith('.es.md') else 'README.md')).read_text(encoding='utf-8')
            for text in (copy, package):
                for order in ('-File kairos-backup.ps1 copy', '-File kairos-backup.ps1 restore', 'sh kairos-backup.sh copy', 'sh kairos-backup.sh restore',
                              'releases/latest/download/kairos-backup.ps1', 'releases/latest/download/kairos-backup.sh'):
                    with self.subTest(guide=name, order=order):
                        self.assertIn(order, text)

    def test_a_copy_by_hand_never_writes_over_another(self):
        for _, copy in self.each():
            self.assertRegex(copy, r'\nmkdir -m 700 \S+ &&\nfor v in ', 'without a new folder there is no loop')
            self.assertRegex(copy, r'\nif \(New-Item -ItemType Directory \S+\) \{\n +foreach ')

    def test_a_restore_is_discarded_by_the_full_names_of_its_volumes(self):
        """Who lives in kairos2, after a restore, and pastes the blocks as they are must lose nothing: Docker keeps the volumes of what has containers, so no `down` comes first."""
        volumes = [f'kairos-test_{name}' for name in stack.stack('model', 384)['volumes']]
        for name, heading in (('docs/operations-backup.md', '### Discard a restore'), ('docs/operations-backup.es.md', '### Descartar una restauración')):
            with self.subTest(guide=name):
                text = section((ROOT / name).read_text(encoding='utf-8'), heading)
                look, delete = (line.split() for line in blocks(text))
                self.assertEqual(look, ['docker', 'compose', 'ls'])
                self.assertEqual((delete[:3], sorted(delete[3:])), (['docker', 'volume', 'rm'], sorted(volumes)))
                steps = [text.index(step) for step in ('`restore`', 'docker compose ls\n', 'docker volume rm kairos-test_')]
                self.assertEqual(steps, sorted(steps), 'go back, look, delete')
                self.assertRegex(text, r'cannot be undone|no se puede deshacer')
                self.assertLess(re.search('good copy|copia buena', text).start(), steps[1])
                self.assertIn('--project kairos-test', text)

    def test_no_block_removes_a_kairos_by_a_name_that_somebody_uses(self):
        guides = [path for path in (ROOT / 'docs').glob('*.md')] + [ROOT / name for name in ('README.md', 'README.es.md', 'packaging/standalone/README.md', 'packaging/standalone/README.es.md')]
        for path in guides:
            for line in blocks(path.read_text(encoding='utf-8')):
                if re.search(r'\bdown\b|volume (rm|prune)|system prune|--volumes', line):
                    with self.subTest(guide=path.name, line=line):
                        self.assertNotRegex(line, r'-p kairos2?(?![\w-])|\bkairos2?_|--project-name kairos|prune|down.* (-v|--volumes)')

    def test_who_updates_or_stops_looks_at_the_name_of_the_project_first(self):
        """After a restore Kairos is called kairos2, and the commands of the guides say `-p kairos`."""
        for name in ('docs/server-install', 'packaging/standalone/README', 'docs/operations', 'docs/operations-backup'):
            for end, headings in (('.md', r'## Update(?: from .*)?|## Operate the quick package|### By hand, without the script'), ('.es.md', r'## Actualizar(?: desde .*)?|## Operar el paquete rápido|### A mano, sin el guion')):
                text = (ROOT / (name + end)).read_text(encoding='utf-8')
                found = re.findall(rf'(?m)^(?:{headings})$', text)
                self.assertTrue(found, name + end)
                for heading in found:
                    with self.subTest(guide=name + end, heading=heading):
                        body = section(text, heading)
                        self.assertIn('`docker compose ls`', body)
                        self.assertLess(body.index('`docker compose ls`'), body.find('```') % (len(body) + 1), 'before the first block')

    def test_the_message_and_the_mark_say_whether_a_copy_is_valid(self):
        """With code 1, a copy can be good: Kairos did not start again."""
        for _, copy in self.each():
            verdict = next(line for line in copy.splitlines() if '`The copy is valid`' in line)
            self.assertRegex(verdict, r'`INVALID\.txt`.*(even if the code is not 0|aunque el código no sea 0)')

    def test_an_update_stops_kairos_before_the_copy(self):
        for name in ('docs/server-install.md', 'docs/server-install.es.md', 'packaging/standalone/README.md', 'packaging/standalone/README.es.md'):
            with self.subTest(guide=name):
                self.assertIn('   docker compose -p kairos stop\n   sh kairos-backup.sh copy --compose kairos-compose-previous.yaml\n', (ROOT / name).read_text(encoding='utf-8'))

    def test_the_copy_of_the_quick_package_is_compared_with_its_volume(self):
        for _, copy in self.each():
            self.assertEqual(copy.count("alpine sh -c 'tar -C /source -cpf /copy/$V.tar . && tar -C /source -cpf - . | cmp - /copy/$V.tar'"), 2, 'in sh and in PowerShell')


if __name__ == '__main__':
    unittest.main()

"""Markdown summary of the reports of OSV-Scanner that `.github/workflows/dependency-audit.yml` leaves in a folder: `python audit_summary.py <folder>`.

First what has a fix, which is what somebody can act on; of the rest, only the count. The whole detail is in the artifact.
"""
import json
from pathlib import Path
import re
import sys

MOST = 40  # rows of a table


def text(value):
    """The value as plain text. It comes from outside: what is not printable is a space, and what could be Markdown or HTML is an entity, which is only a character."""
    printable = ''.join(character if character.isprintable() else ' ' for character in str(value))
    return re.sub(r'[^\w .,/+-]|_', lambda match: f'&#{ord(match[0])};', printable)


def same(name):
    return str(name).lower().replace('_', '-').replace('.', '-')  # PyPI does not tell PyJWT from pyjwt


def fixes(package, vulnerabilities):
    """The versions of the package that fix something, in the order of the advisories."""
    found = []
    for vulnerability in vulnerabilities:
        for affected in vulnerability.get('affected') or []:
            named = affected.get('package') or {}
            if (same(named.get('name')), named.get('ecosystem')) != (same(package.get('name')), package.get('ecosystem')):
                continue
            for span in affected.get('ranges') or []:
                found += [event['fixed'] for event in span.get('events') or [] if event.get('fixed') and span.get('type') != 'GIT']
    return list(dict.fromkeys(found))


def major(version):
    return re.match(r'(?:\d+:)?v?(\d*)', version)[1]  # without the epoch of a Debian package


def nearest(version, versions):
    """Three of the versions, first the ones of the same major version, which are the easy step; and how many are left out."""
    first = sorted(versions, key=lambda fixed: major(fixed) != major(version))
    return text(', '.join(first[:3])) + (f' and {len(first) - 3} more' if len(first) > 3 else '')


def severity(group):
    try:
        return float(group.get('max_severity') or 0)
    except ValueError:
        return 0.0


def rows(report):
    """(highest severity, package, version, advisories, versions with a fix) of each vulnerable package, the most severe first."""
    found = {}
    for result in report.get('results') or []:
        for entry in result.get('packages') or []:
            groups = entry.get('groups') or []
            if groups:
                package = entry['package']
                found[package['name'], package.get('version', '')] = (max(map(severity, groups)), package['name'], package.get('version', ''), [group['ids'][0] for group in groups],
                                                                     fixes(package, entry.get('vulnerabilities') or []))
    return sorted(found.values(), key=lambda row: (-row[0], row[1], row[2]))


def summary(folder):
    lines = ['## Known vulnerabilities', '', 'It blocks nothing. The detail is in the `dependency-audit` artifact.', '']
    missing = Path(folder) / 'not-scanned.txt'
    if missing.is_file():
        lines += ['**Not scanned, so this report is not complete:** ' + text(', '.join(missing.read_text(encoding='utf-8').splitlines())), '']
    reports = sorted(Path(folder).glob('*.json'))
    if not reports:
        lines += ['**There is no report:** the scan did not run.', '']
    for file in reports:
        found = rows(json.loads(file.read_text(encoding='utf-8')))
        fixable = [row for row in found if row[4]]
        lines += [f'### {text(file.stem)}', '', f'{len(found)} vulnerable packages, {len(fixable)} with a fix.' if found else 'Nothing known.', '']
        if fixable:
            lines += ['| Package | Version | Fixed in | CVSS | Advisories |', '|---|---|---|---|---|']
            for level, name, version, ids, versions in fixable[:MOST]:
                more = f' and {len(ids) - 3} more' if len(ids) > 3 else ''
                lines.append(f'| {text(name)} | {text(version)} | {nearest(version, versions)} | {level or "—"} | {text(", ".join(ids[:3]))}{more} |')
            if len(fixable) > MOST:
                lines.append(f'\n{len(fixable) - MOST} more in the artifact.')
            lines.append('')
    return '\n'.join(lines)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    print(summary(sys.argv[1]))

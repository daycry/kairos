"""The oracles of `5e49eab` (T-107 fix 8, before the shell words): they say what that version did, so that the later ones cannot do less
of it (the variants of ShellWordPropertyTests) nor more of it (the Markdown sections of the repository).

    python shell_word_oracle.py PATH_TO_THE_SERVER_DIR_OF_5e49eab                      > shell_word_oracle.txt
    python shell_word_oracle.py markdown PATH_TO_THE_SERVER_DIR_OF_5e49eab REPO_ROOT   > markdown_oracle.json.gz

Put this file and test_privacy_cost.py / measure_redaction.py over `server/memory_platform/tests/` of a checkout of 5e49eab, run it
there, and keep its output.

shell_word_oracle.txt: each line is the first ten hexadecimal digits of the SHA-1 of the text of a variant for which that version left
no piece of the secret (a refusal leaves nothing). The test fails if the code under test leaves a piece of one of them in clear.

markdown_oracle.json.gz: the sections (paragraphs, split at a blank line, without repetitions) of every .md file of the repository, with
what that version did to each: a list of `[section]` (it left it as it was) and `[section, output]` (it changed it; `[refused]` if it
refused it). The test is self-contained: it does not read the .md files (a test image does not have them, and the documents change). It
fails if the code under test loses a character that 5e49eab kept, except the improvements that the test lists with their reason.
"""
import gzip
import hashlib
import json
import logging
import subprocess
import sys
from pathlib import Path


def digest(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:10]


def redacted_by(sanitize, pieces, text):
    try:
        output = sanitize(text)[0]
    except Exception:  # a refusal leaves nothing
        return True
    return not any(piece in output for piece in pieces)


def markdown_sections(root):
    """The sections of every .md file that git tracks under root (`git ls-files`), in the order of their paths. Never the files that
    are not tracked: a folder of private notes (docs/knowledge/journal/) would end in a committed oracle. Without git, it stops."""
    try:
        listing = subprocess.run(['git', '-C', str(root), 'ls-files', '-z', '--', '*.md'], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit('the Markdown oracle is made from the files that git tracks, and git failed: %s' % type(error).__name__)
    for name in sorted(item for item in listing.decode('utf-8').split('\0') if item):
        path = Path(root) / name
        parts = Path(name).parts
        if any(part.startswith('.') or part == 'node_modules' for part in parts):
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            continue
        for section in text.split('\n\n'):
            yield section


def main(server, markdown=None):
    sys.path.insert(0, server)
    logging.disable(logging.WARNING)
    from memory_platform.privacy import _sanitize_text
    if markdown:
        seen, entries = set(), []
        for section in markdown_sections(markdown):
            if section in seen:
                continue
            seen.add(section)
            try:
                output = _sanitize_text(section)[0]
            except Exception:
                output = '[refused]'
            entries.append([section] if output == section else [section, output])
        data = json.dumps(entries, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        sys.stdout.buffer.write(gzip.compress(data, 9, mtime=0))
        return
    from memory_platform.tests.test_privacy_cost import ShellWordPropertyTests
    lines = sorted({digest(text) for _, pieces, text in ShellWordPropertyTests('test_no_piece_of_a_secret_that_the_shell_glues_is_left').variants(declared=True)
                    if redacted_by(_sanitize_text, pieces, text)})
    sys.stdout.buffer.write(('\n'.join(lines) + '\n').encode('ascii'))


if __name__ == '__main__':
    if sys.argv[1] == 'markdown':
        main(sys.argv[2], sys.argv[3])
    else:
        main(sys.argv[1])

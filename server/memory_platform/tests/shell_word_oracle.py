"""The oracles of `5e49eab` (T-107 fix 8, before the shell words): they say what that version did, so that the later ones cannot do less
of it (the variants of ShellWordPropertyTests) nor more of it (the Markdown of the repository).

    python shell_word_oracle.py PATH_TO_THE_SERVER_DIR_OF_5e49eab                      > shell_word_oracle.txt
    python shell_word_oracle.py markdown PATH_TO_THE_SERVER_DIR_OF_5e49eab REPO_ROOT   > markdown_oracle.txt

Put this file and test_privacy_cost.py / measure_redaction.py over `server/memory_platform/tests/` of a checkout of 5e49eab, run it
there, and keep its output.

shell_word_oracle.txt: each line is the first ten hexadecimal digits of the SHA-1 of the text of a variant for which that version left
no piece of the secret (a refusal leaves nothing). The test fails if the code under test leaves a piece of one of them in clear.

markdown_oracle.txt: the sections (paragraphs, split at a blank line) of every .md file of the repository. Each line is the ten digits
of the SHA-1 of a section, and, if that version changed it, the ten digits of its output and the length of its output. The test fails
if a section that it left as it was is changed now, or a section that it changed now loses more text, except the improvements that
the test lists with their reason.
"""
import hashlib
import logging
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
    """The sections of every .md file under root (not in a hidden directory or node_modules), in the order of their paths."""
    for path in sorted(Path(root).rglob('*.md')):
        parts = path.relative_to(root).parts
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
        lines = {}
        for section in markdown_sections(markdown):
            try:
                output = _sanitize_text(section)[0]
            except Exception:
                output = '[refused]'
            lines[digest(section)] = digest(section) if output == section else '%s %s %d' % (digest(section), digest(output), len(output))
        sys.stdout.write('\n'.join(sorted(lines.values())) + '\n')
        return
    from memory_platform.tests.test_privacy_cost import ShellWordPropertyTests
    lines = sorted({digest(text) for _, pieces, text in ShellWordPropertyTests('test_no_piece_of_a_secret_that_the_shell_glues_is_left').variants(declared=True)
                    if redacted_by(_sanitize_text, pieces, text)})
    sys.stdout.write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    if sys.argv[1] == 'markdown':
        main(sys.argv[2], sys.argv[3])
    else:
        main(sys.argv[1])

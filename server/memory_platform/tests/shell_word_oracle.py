"""The oracle of ShellWordPropertyTests: which variants of the generator `5e49eab` (T-107 fix 8, before the shell words) redacted.

    python shell_word_oracle.py PATH_TO_THE_SERVER_DIR_OF_5e49eab   > shell_word_oracle.txt

Put this file and test_privacy_cost.py / measure_redaction.py over `server/memory_platform/tests/` of a checkout of 5e49eab,
run it there, and keep its output. Each line is the first ten hexadecimal digits of the SHA-1 of the text of a variant for which
that version left no piece of the secret (a refusal leaves nothing). The test fails if the code under test leaves a piece of one of
them in clear, except for the exemptions that it lists: the Markdown notes (the generator makes none) and the declared limits.
"""
import hashlib
import logging
import sys


def digest(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:10]


def redacted_by(sanitize, pieces, text):
    try:
        output = sanitize(text)[0]
    except Exception:  # a refusal leaves nothing
        return True
    return not any(piece in output for piece in pieces)


def main(server):
    sys.path.insert(0, server)
    logging.disable(logging.WARNING)
    from memory_platform.privacy import _sanitize_text
    from memory_platform.tests.test_privacy_cost import ShellWordPropertyTests
    lines = sorted({digest(text) for _, pieces, text in ShellWordPropertyTests('test_no_piece_of_a_secret_that_the_shell_glues_is_left').variants(declared=True)
                    if redacted_by(_sanitize_text, pieces, text)})
    print('\n'.join(lines))


if __name__ == '__main__':
    main(sys.argv[1])

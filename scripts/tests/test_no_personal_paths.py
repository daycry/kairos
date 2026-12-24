"""The repository is public: a path of the home folder of a person carries the name of their account. Write `~` or `<user>` instead."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = re.compile(rb'(?<![A-Za-z])[A-Za-z]:(?:\\\\|[\\/])Users(?:\\\\|[\\/])([\w.-]+)', re.IGNORECASE)
INVENTED = {b'alice', b'fixture'}  # the names of the tests


def names(text):
    return {found.lower() for found in HOME.findall(text)} - INVENTED


class NoPersonalPathTests(unittest.TestCase):
    def test_no_tracked_file_names_the_home_folder_of_a_person(self):
        listing = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '-z'], capture_output=True, check=True).stdout.decode('utf-8')
        found = [name for name in listing.split('\0') if name and name != 'scripts/tests/test_no_personal_paths.py' and (ROOT / name).is_file() and names((ROOT / name).read_bytes())]
        self.assertEqual(found, [], 'the file only: its line would publish the name again in the log')

    def test_it_knows_the_ways_a_path_is_written(self):
        for text in (rb'C:\Users\someone\x', rb'C:\\Users\\someone', b'c:/users/someone/x'):
            with self.subTest(text=text):
                self.assertEqual(names(text), {b'someone'})
        for text in (b'C:/Users/alice/x', rb'C:\Users\<user>\x', b'~/x', b'https://kairos.example.com/Users/x'):
            with self.subTest(text=text):
                self.assertEqual(names(text), set())


if __name__ == '__main__':
    unittest.main()

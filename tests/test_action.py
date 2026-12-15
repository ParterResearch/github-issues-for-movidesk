import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The input names under "inputs:", indented two spaces.
DECLARED = re.compile(r"^  ([a-z][a-z-]*):$", re.MULTILINE)
# The input names the code reads: the first string after env in read(),
# number(), flag() and required() calls.
READ = re.compile(r'\(\s*env,\s*"([a-z][a-z-]*)"')


def declared_inputs():
    text = (ROOT / "action.yml").read_text(encoding="utf-8")
    inputs = text.split("\ninputs:\n", 1)[1].split("\nruns:", 1)[0]
    return set(DECLARED.findall(inputs))


def read_inputs():
    names = set()
    for path in (ROOT / "src" / "movidesk_mirror").glob("*.py"):
        names.update(READ.findall(path.read_text(encoding="utf-8")))
    return names


class ActionTest(unittest.TestCase):
    def test_action_declares_every_input_the_code_reads(self):
        self.assertEqual(declared_inputs(), read_inputs())

    def test_action_runs_the_dockerfile(self):
        text = (ROOT / "action.yml").read_text(encoding="utf-8")

        self.assertIn("  using: docker\n  image: Dockerfile\n", text)


if __name__ == "__main__":
    unittest.main()

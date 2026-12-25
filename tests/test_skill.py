"""The skill and the method hold to what the command does, so neither sends a person to a dead end."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from health_export import __main__ as command, reader
from tests import invented_export

REPOSITORY = Path(__file__).resolve().parent.parent
SOURCE = REPOSITORY / "skills" / "apple-health-export" / "SKILL.md"
LINKS = (".claude/skills/apple-health-export", ".codex/skills/apple-health-export")
LIMITS = SOURCE.parent / "references" / "upload-limits.md"
PAGES = ["checking", "days-and-time-zones", "developing", "export-from-iphone", "run", "tables", "the-preview",
         "when-it-stops"]
WRITTEN = [SOURCE, LIMITS, REPOSITORY / "METHOD.md", REPOSITORY / "README.md", REPOSITORY / "AGENTS.md"]
WRITTEN += [REPOSITORY / "docs" / (name + ".md") for name in PAGES]
WRITTEN.append(REPOSITORY / "docs" / "agent-getting-started.md")


class SkillTest(unittest.TestCase):
    def setUp(self):
        self.skill = SOURCE.read_text(encoding="utf-8")
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def commands(self):
        return re.findall(r"^    (python3 (?!--version).*)$", self.skill, re.MULTILINE)

    def test_it_has_one_source_with_its_name_and_description(self):
        self.assertEqual(sorted(path for path in (REPOSITORY / "skills").rglob("*") if path.is_file()),
                         [SOURCE, LIMITS])
        head = self.skill.split("\n---\n")[0].splitlines()
        self.assertEqual(head[:2], ["---", "name: " + SOURCE.parent.name])
        self.assertTrue(head[2].startswith("description: "))

    def test_each_agents_folder_links_to_it(self):
        for link in LINKS:
            path = REPOSITORY / link
            self.assertTrue(path.is_symlink(), link)
            self.assertFalse(os.path.isabs(os.readlink(path)), link)
            self.assertEqual(path.resolve(), SOURCE.parent, link)

    def test_every_command_it_gives_runs_in_order(self):
        # The person's own zip is stood in for by the invented one; everything else is as written.
        (self.folder / "health-data" / "sources").mkdir(parents=True)
        invented_export.write(self.folder / "health-data" / "sources" / "export.zip")
        given = self.commands()
        self.assertEqual(len(given), 5)
        for line in given:
            done = subprocess.run(["sh", "-c", line], cwd=REPOSITORY, capture_output=True, text=True,
                                  env=dict(os.environ, HOME=str(self.folder), PYTHONDONTWRITEBYTECODE="1"))
            self.assertEqual(done.returncode, 0, line + "\n" + done.stderr)
            if "try/run --time" in line:
                self.assertIn("117 records read, 3 skipped", self.skill)
                self.assertIn("117 records read, 3 skipped", done.stdout)
        made = self.folder / "health-data" / "try" / "preview.md"
        self.assertEqual(made.read_bytes(), (REPOSITORY / "docs" / "example-preview.md").read_bytes())

    def test_every_file_and_field_it_names_is_real(self):
        totals = reader.Totals(reader.time_zone("UTC"))
        command.write(self.folder / "out", totals)
        real = set(command.OUTPUTS) | set((self.folder / "out" / "summary.json").read_text().split('"'))
        for name in re.findall(r"`(\w+\.(?:csv|json)|(?:records|utc|not|workouts)_\w+)`", self.skill):
            self.assertIn(name, real)

    def test_links_between_the_documents_lead_somewhere(self):
        for path in WRITTEN:
            for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", path.read_text(encoding="utf-8")):
                self.assertTrue((path.parent / target).exists(), "%s: %s" % (path.name, target))

    def test_the_figures_in_its_example_are_the_invented_ones(self):
        example = self.skill.split("Example, from the invented export:")[1].split("Look further")[0]
        preview = (REPOSITORY / "docs" / "example-preview.md").read_text(encoding="utf-8")
        table = [line.split(" | ") for line in preview.splitlines() if line.startswith("| 1901-03-")]
        counted = [row[1] for row in table[:7]]
        self.assertEqual((min(counted), max(counted)), ("1,111", "5,555"))
        self.assertIn("1,111 to 5,555", example)
        self.assertEqual([row[0] for row in table[:7] if row[3] == "none"], ["| 1901-03-08"])
        self.assertIn("no heart\nrate for March 8", example)

    def test_the_invented_export_is_never_written_over_a_file(self):
        path = self.folder / "mine.zip"
        path.write_text("mine")
        with self.assertRaises(FileExistsError):
            invented_export.write(path)
        self.assertEqual(path.read_text(), "mine")


if __name__ == "__main__":
    unittest.main()

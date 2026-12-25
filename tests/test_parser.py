"""The command, run as a user runs it, on invented exports written into a temporary folder."""

import csv
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from health_export import __main__ as command, reader

REPOSITORY = Path(__file__).resolve().parent.parent
PHONE = "FAKE Phone of Testy McFixture"
WATCH = "FAKE Watch of Testy McFixture"
FILES = ["categories.csv", "daily.csv", "summary.json", "types.csv", "workouts.csv"]


def record(kind, value, source=PHONE, unit="count", start="1901-01-01 08:00:00 -0800", end=None):
    unit = ' unit="%s"' % unit if unit else ""
    return ('<Record type="%s" sourceName="%s"%s startDate="%s" endDate="%s" value="%s"/>'
            % (kind, source, unit, start, end or start, value))


def steps(value, **more):
    return record("HKQuantityTypeIdentifierStepCount", value, **more)


def mass(value, unit):
    return record("HKQuantityTypeIdentifierBodyMass", value, unit=unit)


def export(*body, dtd="<!-- an <!ENTITY in a comment is not one -->\n"
                      " <!ELEMENT HealthData ANY>\n <!ATTLIST HealthData locale CDATA #REQUIRED>"):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE HealthData [\n %s\n]>\n'
            '<HealthData locale="en_US">\n<ExportDate value="1901-01-04 00:00:00 +0000"/>\n%s\n'
            '</HealthData>\n' % (dtd, "\n".join(body)))


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def source(self, text, name="export.xml"):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_command(self, path, out):
        return subprocess.run(
            [sys.executable, "-B", "-m", "health_export", str(path), "--out", str(out)],
            cwd=REPOSITORY, capture_output=True, text=True)

    def summarise(self, *body):
        out = self.folder / "made" / "out"
        done = self.run_command(self.source(export(*body)), out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return out

    def rows(self, out, name):
        with open(out / name, encoding="utf-8", newline="") as handle:
            return list(csv.reader(handle))[1:]

    def assert_refused(self, done, words):
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn(words, done.stderr)

    def test_two_sources_are_summed_apart(self):
        out = self.summarise(steps(10), steps(30), steps(7, source=WATCH))
        kind = "HKQuantityTypeIdentifierStepCount"
        self.assertEqual(self.rows(out, "daily.csv"), [
            ["1901-01-01", kind, PHONE, "count", "2", "40", "10", "30", "20"],
            ["1901-01-01", kind, WATCH, "count", "1", "7", "7", "7", "7"]])
        self.assertEqual(self.rows(out, "types.csv"), [[kind, "3", "1901-01-01", "1901-01-01"]])
        self.assertEqual(sorted(path.name for path in out.iterdir()), FILES)
        for path in out.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)

    def test_a_unit_change_is_two_rows(self):
        out = self.summarise(mass(100, "lb"), mass(45, "kg"))
        self.assertEqual([row[3:6] for row in self.rows(out, "daily.csv")],
                         [["kg", "1", "45"], ["lb", "1", "100"]])

    def test_bad_values_and_dates_are_counted(self):
        out = self.summarise(steps(5), steps("FAKEWORD"), steps("nan"),
                             steps(1, start="FAKEDAY"),
                             '<Workout workoutActivityType="FAKEActivity" duration="FAKEWORD" '
                             'startDate="1901-01-01 08:00:00 -0800" '
                             'endDate="1901-01-01 09:00:00 -0800"/>')
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_read"], 4)
        self.assertEqual(summary["records_skipped"], {"bad value": 2, "bad date": 1})
        self.assertEqual(summary["workouts_skipped"], {"bad value": 1})
        self.assertEqual(self.rows(out, "daily.csv")[0][4:6], ["1", "5"])

    def test_categories_workouts_and_correlations(self):
        sleep = dict(kind="HKCategoryTypeIdentifierSleepAnalysis", value="FAKEAsleep", unit=None,
                     start="1901-01-01 23:30:00 -0800", end="1901-01-02 01:00:00 -0800")
        pressure = record("HKQuantityTypeIdentifierBloodPressureSystolic", 1, unit="mmHg")
        out = self.summarise(
            record(**sleep), pressure,
            '<Correlation type="HKCorrelationTypeIdentifierBloodPressure">%s</Correlation>' % pressure,
            '<Workout workoutActivityType="HKWorkoutActivityTypeWalking" duration="30.5" '
            'durationUnit="min" sourceName="%s" startDate="1901-01-01 08:00:00 -0800" '
            'endDate="1901-01-01 08:30:30 -0800"><WorkoutEvent/></Workout>' % WATCH)
        self.assertEqual(self.rows(out, "categories.csv"), [
            ["1901-01-01", sleep["kind"], PHONE, "FAKEAsleep", "1", "90"]])
        self.assertEqual(self.rows(out, "workouts.csv"), [
            ["1901-01-01 08:00:00 -0800", "1901-01-01 08:30:30 -0800",
             "HKWorkoutActivityTypeWalking", WATCH, "30.5", "min"]])
        self.assertEqual([row[4] for row in self.rows(out, "daily.csv")], ["1"])
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_skipped"], {"repeated inside a correlation": 1})

    def test_formula_text_is_quoted_and_negative_numbers_are_not(self):
        out = self.summarise(*[steps(-2, source=mark + "FAKE") for mark in "=+-@"])
        rows = self.rows(out, "daily.csv")
        self.assertEqual(sorted(row[2] for row in rows),
                         sorted("'" + mark + "FAKE" for mark in "=+-@"))
        self.assertEqual({row[5] for row in rows}, {"-2"})

    def test_zip_and_xml_give_the_same_output(self):
        plain = self.source(export(steps(10), steps(7, source=WATCH), mass(100, "lb")))
        zipped = self.folder / "export.zip"
        with zipfile.ZipFile(zipped, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(plain, "apple_health_export/export.xml")
        for path, name in ((plain, "from-xml"), (zipped, "from-zip")):
            self.assertEqual(self.run_command(path, self.folder / name).returncode, 0)
        for name in FILES:
            self.assertEqual((self.folder / "from-zip" / name).read_bytes(),
                             (self.folder / "from-xml" / name).read_bytes(), name)
        self.assertFalse((self.folder / "apple_health_export").exists())

    def test_a_declared_entity_is_refused(self):
        for dtd in ('<!ENTITY fake "FAKEWORD">', '<!ENTITY % fake "FAKEWORD">',
                    '%unknown; <!ENTITY fake "FAKEWORD">'):
            out = self.folder / "out"
            done = self.run_command(self.source(export(steps(1), dtd=dtd)), out)
            self.assert_refused(done, "declares an XML entity")
            self.assertFalse(out.exists(), dtd)

    def test_an_existing_output_is_left_alone(self):
        out = self.folder / "out"
        out.mkdir()
        (out / "types.csv").write_text("FAKE earlier run\n")
        done = self.run_command(self.source(export(steps(1))), out)
        self.assert_refused(done, "not overwriting: types.csv")
        self.assertEqual((out / "types.csv").read_text(), "FAKE earlier run\n")
        self.assertEqual([path.name for path in out.iterdir()], ["types.csv"])

    def test_a_file_that_appears_before_the_write_is_neither_overwritten_nor_removed(self):
        out = self.folder / "out"
        out.mkdir()
        (out / "types.csv").write_text("FAKE earlier run\n")
        totals = reader.read(str(self.source(export(steps(1)))))
        with self.assertRaises(FileExistsError):
            command.write(str(out), totals)  # past the early check, as a second run would be
        self.assertEqual([path.name for path in out.iterdir()], ["types.csv"])
        self.assertEqual((out / "types.csv").read_text(), "FAKE earlier run\n")

    def test_output_inside_the_repository_is_refused(self):
        inside = REPOSITORY / "made-by-the-test"
        self.addCleanup(shutil.rmtree, inside, True)
        link = self.folder / "link"
        link.symlink_to(REPOSITORY)
        source = self.source(export(steps(1)))
        for out in (inside, link / inside.name):
            self.assert_refused(self.run_command(source, out), "inside this repository")
            self.assertFalse(inside.exists())

    def test_errors_do_not_repeat_the_file(self):
        out = self.folder / "out"
        for text in (export(steps("&FAKEWORD;")), export(steps(1)).replace("</HealthData>", "")):
            done = self.run_command(self.source(text), out)
            self.assert_refused(done, "not well-formed XML")
            self.assertNotIn("FAKEWORD", done.stderr)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()

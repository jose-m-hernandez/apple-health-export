"""The command, run as a user runs it, on invented exports written into a temporary folder."""

import codecs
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
FIXTURE = REPOSITORY / "tests" / "fixtures" / "invented-export.xml"
WRITTEN = "Etc/GMT+8"  # UTC-08:00 all year, as most dates here are written
PHONE = "FAKE Phone of Testy McFixture"
WATCH = "FAKE Watch of Testy McFixture"
FILES = ["activity.csv", "categories.csv", "daily.csv", "summary.json", "types.csv", "workouts.csv"]
TABLES = [name for name in FILES if name != "summary.json"]


def record(kind, value, source=PHONE, unit="count", start="1901-01-01 08:00:00 -0800", end=None):
    unit = ' unit="%s"' % unit if unit else ""
    return ('<Record type="%s" sourceName="%s"%s startDate="%s" endDate="%s" value="%s"/>'
            % (kind, source, unit, start, end or start, value))


def steps(value, **more):
    return record("HKQuantityTypeIdentifierStepCount", value, **more)


def mass(value, unit):
    return record("HKQuantityTypeIdentifierBodyMass", value, unit=unit)


def workout(body="", duration="1"):
    return ('<Workout workoutActivityType="FAKEActivity" duration="%s" '
            'startDate="1901-01-01 08:00:00 -0800" endDate="1901-01-01 09:00:00 -0800">%s</Workout>'
            % (duration, body))


def activity(date="1901-01-01", **figures):
    attributes = dict({} if date is None else {"dateComponents": date}, **figures)
    return "<ActivitySummary %s/>" % " ".join('%s="%s"' % pair for pair in attributes.items())


def outside(doctype, declaration='<?xml version="1.0"?>'):
    """An export with its own DOCTYPE, holding a reference that nothing in it defines."""
    return "%s\n%s\n<HealthData>%s</HealthData>\n" % (declaration, doctype, steps("1&FAKE;2"))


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

    def run_command(self, path, out, zone=WRITTEN):
        return subprocess.run(
            [sys.executable, "-B", "-m", "health_export", str(path), "--out", str(out),
             "--time-zone", zone],
            cwd=REPOSITORY, capture_output=True, text=True)

    def summarise(self, *body):
        out = self.folder / "made" / "out"
        done = self.run_command(self.source(export(*body)), out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return out

    def rows(self, out, name):
        with open(out / name, encoding="utf-8-sig", newline="") as handle:
            return list(csv.reader(handle))[1:]

    def assert_refused(self, done, words):
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn(words, done.stderr)

    def test_two_sources_are_summed_apart(self):
        out = self.summarise(steps(10), steps(30), steps(7, source=WATCH))
        kind = "HKQuantityTypeIdentifierStepCount"
        self.assertEqual(self.rows(out, "daily.csv"), [
            ["1901-01-01", kind, PHONE, "count", "2", "40", "10", "30", "20", ""],
            ["1901-01-01", kind, WATCH, "count", "1", "7", "7", "7", "7", ""]])
        self.assertEqual(self.rows(out, "types.csv"), [[kind, "3", "1901-01-01", "1901-01-01"]])
        self.assertEqual(sorted(path.name for path in out.iterdir()), FILES)
        for path in out.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)

    def test_each_table_starts_with_one_byte_order_mark_and_the_json_with_none(self):
        name = "FAKE Tel\u00e9fono de Testy"
        out = self.summarise(steps(5, source=name))
        for table in TABLES:
            written = (out / table).read_bytes()
            self.assertTrue(written.startswith(codecs.BOM_UTF8), table)
            self.assertEqual(written.count(codecs.BOM_UTF8), 1, table)
        self.assertFalse((out / "summary.json").read_bytes().startswith(codecs.BOM_UTF8))
        self.assertEqual(self.rows(out, "daily.csv")[0][2], name)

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
            ["1901-01-01", sleep["kind"], PHONE, "FAKEAsleep", "1", "90", ""]])
        self.assertEqual(self.rows(out, "workouts.csv"), [
            ["1901-01-01 08:00:00 -0800", "1901-01-01 08:30:30 -0800",
             "HKWorkoutActivityTypeWalking", WATCH, "30.5", "min", ""]])
        self.assertEqual([row[4] for row in self.rows(out, "daily.csv")], ["1"])
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_skipped"], {"repeated inside a correlation": 1})

    def test_formula_text_is_quoted_and_negative_numbers_are_not(self):
        out = self.summarise(*[steps(-2, source=mark + "FAKE") for mark in "=+-@"])
        rows = self.rows(out, "daily.csv")
        self.assertEqual(sorted(row[2] for row in rows),
                         sorted("'" + mark + "FAKE" for mark in "=+-@"))
        self.assertEqual({row[5] for row in rows}, {"-2"})

    def test_text_that_starts_with_a_tab_or_a_line_break_is_quoted(self):
        out = self.summarise(*[steps(1, source="&#%d;=FAKE" % code) for code in (9, 10, 13)])
        self.assertEqual(sorted(row[2] for row in self.rows(out, "daily.csv")),
                         ["'\t=FAKE", "'\n=FAKE", "'\r=FAKE"])

    def test_a_record_with_no_value_has_its_own_reason(self):
        out = self.summarise(
            steps(1), steps(1).replace(' value="1"', ""),
            record("HKCategoryTypeIdentifierMindfulSession", "", unit=None).replace(' value=""', ""))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_skipped"], {"no value": 2})

    def test_git_ignores_exports_and_outputs_under_any_name(self):
        names = ["export.zip", "exportar.xml", "Export.xml", "\u5bfc\u51fa.xml", "summary.json", "daily.csv"]
        if not (REPOSITORY / ".git").exists() or not shutil.which("git"):
            self.skipTest("not a git checkout")
        done = subprocess.run(["git", "-c", "core.quotepath=off", "check-ignore", *names],
                              cwd=REPOSITORY, capture_output=True, encoding="utf-8")
        self.assertEqual(done.stdout.split(), names)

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

    def zipped(self, *members):
        path = self.folder / "export.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, text in members:
                archive.writestr("apple_health_export/" + name, text)
        return path

    def test_an_export_named_in_another_language_is_read(self):
        for number, name in enumerate(("exportar.xml", "Export.xml", "exportaci\u00f3n.xml",
                                       "exportacio\u0301n.xml", "\u5bfc\u51fa.xml")):
            path = self.zipped(("export_cda.xml", "<ClinicalDocument/>"), (name, export(steps(5))),
                               (name.replace(".xml", "_cda.xml"), "<ClinicalDocument/>"),
                               ("workout-routes/route.xml", "<gpx/>"))
            out = self.folder / ("out%d" % number)
            done = self.run_command(path, out)
            self.assertEqual((done.returncode, done.stderr), (0, ""), name)
            self.assertEqual(self.rows(out, "daily.csv")[0][4:6], ["1", "5"])

    def test_a_zip_with_two_exports_or_none_is_refused(self):
        out = self.folder / "out"
        two = self.zipped(("export.xml", export(steps(1))), ("exportar.xml", export(steps(9))))
        self.assert_refused(self.run_command(two, out), "more than one export")
        none = self.zipped(("export_cda.xml", "<ClinicalDocument/>"))
        self.assert_refused(self.run_command(none, out), "holds no export.xml")
        self.assertFalse(out.exists())

    def test_an_unzipped_folder_is_refused_with_what_to_give_instead(self):
        done = self.run_command(self.folder, self.folder / "out")
        self.assert_refused(done, "give the export.zip, or the export.xml inside the folder")

    def test_exports_broken_by_ios_16_are_refused_with_what_to_do(self):
        out = self.folder / "out"
        start = 'startDate="1901-01-01 08:00:00 -0800"'
        padding = "<!-- %s -->" % ("FAKE " * 20000)  # past the part the DTD check reads
        for before in ("", padding):
            twice = export(steps(1), before, workout("<WorkoutStatistics %s %s/>" % (start, start)))
            done = self.run_command(self.source(twice), out)
            self.assert_refused(done, "the same attribute twice")
            self.assertIn("update the iPhone", done.stderr)
        # The shape of Apple's broken DTD is not published; this one is invented.
        broken = export(steps(1), dtd="<!ATTLIST FAKE\n CDATA #IMPLIED\n>")
        done = self.run_command(self.source(broken), out)
        self.assert_refused(done, "the DTD at the top of the file is broken")
        self.assertIn("update the iPhone", done.stderr)
        self.assertFalse(out.exists())

    def test_a_file_that_is_not_xml_is_not_blamed_on_the_dtd(self):
        for text in ("", "FAKE", "<!DOCTYPE HealthData [\n<!ELEMENT HealthData ANY>\n"):
            done = self.run_command(self.source(text), self.folder / "out")
            self.assert_refused(done, "not well-formed XML")

    def test_a_declared_entity_is_refused(self):
        for dtd in ('<!ENTITY fake "FAKEWORD">', '<!ENTITY % fake "FAKEWORD">',
                    '%unknown; <!ENTITY fake "FAKEWORD">'):
            out = self.folder / "out"
            done = self.run_command(self.source(export(steps(1), dtd=dtd)), out)
            self.assert_refused(done, "declares an XML entity")
            self.assertFalse(out.exists(), dtd)

    def test_a_dtd_that_relies_on_something_outside_is_refused(self):
        out = self.folder / "out"
        for doctype in ('<!DOCTYPE HealthData SYSTEM "fake.dtd">',
                        '<!DOCTYPE HealthData PUBLIC "-//FAKE//FAKE" "fake.dtd">',
                        '<!DOCTYPE HealthData SYSTEM "fake.dtd" [ <!ELEMENT HealthData ANY> ]>',
                        '<!DOCTYPE HealthData [ %fake; ]>'):
            done = self.run_command(self.source(outside(doctype)), out)
            self.assert_refused(done, "relies on something outside the file")
            self.assertFalse(out.exists(), doctype)

    def test_a_standalone_file_with_an_unknown_reference_is_refused(self):
        # The parser does not call such a file incomplete; the reference itself is the error.
        text = outside('<!DOCTYPE HealthData SYSTEM "fake.dtd">',
                       '<?xml version="1.0" standalone="yes"?>')
        out = self.folder / "out"
        self.assert_refused(self.run_command(self.source(text), out), "not well-formed XML")
        self.assertFalse(out.exists())

    def test_a_dtd_default_for_a_counted_attribute_is_refused(self):
        out = self.folder / "out"
        for name in ("type", "value", "unit", "sourceName", "startDate", "endDate", "duration",
                     "durationUnit", "workoutActivityType", "dateComponents", "activeEnergyBurned",
                     "activeEnergyBurnedGoal", "activeEnergyBurnedUnit", "appleMoveTime",
                     "appleMoveTimeGoal", "appleExerciseTime", "appleExerciseTimeGoal",
                     "appleStandHours", "appleStandHoursGoal"):
            for given in ('"999999"', '#FIXED "999999"', '""'):
                dtd = "<!ATTLIST Record %s CDATA %s>" % (name, given)
                done = self.run_command(self.source(export(steps(1), dtd=dtd)), out)
                self.assert_refused(done, "gives %s a default value" % name)
                self.assertFalse(out.exists(), dtd)

    def test_a_dtd_with_no_counted_default_is_accepted(self):
        dtd = ("<!ELEMENT HealthData (ExportDate,Record*)>\n"
               "<!ATTLIST HealthData locale CDATA #REQUIRED>\n"
               "<!ELEMENT ExportDate EMPTY>\n"
               "<!ATTLIST ExportDate value CDATA #REQUIRED>\n"
               "<!ELEMENT Record EMPTY>\n"
               "<!ATTLIST Record type CDATA #REQUIRED sourceName CDATA #REQUIRED\n"
               " unit CDATA #IMPLIED startDate CDATA #REQUIRED endDate CDATA #REQUIRED\n"
               ' value CDATA #IMPLIED sourceVersion CDATA "1">')
        out = self.folder / "out"
        done = self.run_command(self.source(export(steps(5), dtd=dtd)), out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.rows(out, "daily.csv")[0][4:6], ["1", "5"])

    def test_a_top_element_in_a_namespace_is_refused(self):
        text = export(steps(1)).replace("<HealthData locale", '<HealthData xmlns="urn:fake" locale')
        done = self.run_command(self.source(text), self.folder / "out")
        self.assert_refused(done, "the top element is not HealthData")

    def test_records_and_workouts_that_are_not_read_are_counted(self):
        out = self.summarise(
            steps(100),
            "<Wrapper>%s%s</Wrapper>" % (steps(900), workout()),
            workout(body=steps(900)),
            '<Correlation type="FAKE"><Wrapper>%s</Wrapper>%s</Correlation>'
            % (steps(900), workout()),
            steps(900).replace("<Record", "<record"),
            steps(900).replace("<Record", '<Record xmlns="urn:fake"'),
            workout().replace("Workout ", "WORKOUT ").replace("</Workout>", "</WORKOUT>"))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_read"], 6)
        self.assertEqual(summary["records_skipped"], {
            "at the top level, not named exactly Record": 2,
            "inside a workout, with no copy at the top level": 1,
            "inside another element": 1,
            "inside a correlation, with no copy at the top level": 1})
        self.assertEqual(summary["workouts_read"], 4)
        self.assertEqual(summary["workouts_skipped"], {
            "at the top level, not named exactly Workout": 1, "inside a correlation": 1,
            "inside another element": 1})
        self.assertEqual(self.rows(out, "daily.csv")[0][4:6], ["1", "100"])
        self.assertEqual(len(self.rows(out, "workouts.csv")), 1)

    def test_every_element_that_is_not_read_is_counted_by_name(self):
        out = self.summarise(
            steps(5).replace("/>", '><MetadataEntry key="FAKE" value="FAKE"/></Record>'),
            "<Recrod/>", "<FAKENewElement><FAKEPart/><FAKEPart/><ActivitySummary/></FAKENewElement>",
            '<ActivitySummary activeEnergyBurned="900"/>',
            workout("<WorkoutStatistics/>").replace(
                "<Workout ", '<Workout totalDistance="7" totalDistanceUnit="km" totalEnergyBurned="9" '))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["not_counted"], {
            "MetadataEntry": 1, "Recrod": 1, "FAKENewElement": 1, "FAKEPart": 2,
            "ActivitySummary": 1, "WorkoutStatistics": 1,
            "totalDistance of a Workout": 1, "totalEnergyBurned of a Workout": 1})
        self.assertEqual((summary["records_skipped"], summary["workouts_skipped"]), ({}, {}))
        # The one at the top is read, and has no date; the one inside another element is not.
        self.assertEqual((summary["activity_days_read"], summary["activity_days_skipped"]),
                         (1, {"bad date": 1}))

    def test_a_skip_says_which_type_it_was(self):
        out = self.folder / "out"
        done = self.run_command(self.source(export(
            steps(1), steps("FAKEWORD"), mass("FAKEWORD", "lb"), mass("FAKEWORD", "lb"),
            steps(1).replace("type=", "kind="), workout(duration="FAKEWORD"))), out)
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_skipped_by_type"], {
            "HKQuantityTypeIdentifierStepCount": {"bad value": 1},
            "HKQuantityTypeIdentifierBodyMass": {"bad value": 2},
            "(no type)": {"no type": 1}})
        self.assertEqual(summary["workouts_skipped_by_type"], {"FAKEActivity": {"bad value": 1}})
        self.assertIn("records skipped: bad value: 3, no type: 1", done.stdout)
        self.assertNotIn("HKQuantity", done.stdout)

    def test_a_run_that_counts_nothing_is_an_error(self):
        out = self.folder / "out"
        bad = steps(1, start="1901-01-01 8:00:00 AM -0800")
        for body, words in (((bad, bad, bad), "all 3 records were skipped, so nothing was written (bad date: 3)"),
                            ((bad, workout()), "all 1 records were skipped"),
                            ((workout(duration="FAKEWORD"),), "all 1 workouts were skipped"),
                            (("<Recrod/>",), "no record and no workout"),
                            ((activity(),), "no record and no workout")):
            self.assert_refused(self.run_command(self.source(export(*body)), out), words)
            self.assertFalse(out.exists())

    def test_an_export_of_workouts_alone_is_read(self):
        self.assertEqual(len(self.rows(self.summarise(workout()), "workouts.csv")), 1)

    def test_a_time_zone_puts_a_record_on_the_same_day_whenever_it_was_exported(self):
        # One winter moment and one workout, as a winter export and a summer export write them.
        winter = steps(5, start="1970-01-01 23:30:00 -0500"), workout()
        summer = steps(5, start="1970-01-02 00:30:00 -0400"), workout().replace(
            "08:00:00 -0800", "12:00:00 -0400").replace("09:00:00 -0800", "13:00:00 -0400")
        days, rides = [], []
        for number, body in enumerate((winter, summer)):
            out = self.folder / ("out%d" % number)
            done = self.run_command(self.source(export(*body)), out, "America/New_York")
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            days.append([row[0] for row in self.rows(out, "daily.csv")])
            rides.append([row[:2] for row in self.rows(out, "workouts.csv")])
            self.assertEqual([row[2:] for row in self.rows(out, "types.csv")], [days[-1] * 2])
            self.assertEqual(json.loads((out / "summary.json").read_text())["time_zone"],
                             "America/New_York")
        self.assertEqual(days, [["1970-01-01"], ["1970-01-01"]])
        self.assertEqual(rides, [[["1901-01-01 11:00:00 -0500", "1901-01-01 12:00:00 -0500"]]] * 2)

    def test_minutes_are_right_across_a_clock_change(self):
        # The clocks in New York went back on 25 October 1970: 00:30 to 01:30 was two hours.
        night = record("HKCategoryTypeIdentifierSleepAnalysis", "FAKEAsleep", unit=None,
                       start="1970-10-24 23:30:00 -0500", end="1970-10-25 01:30:00 -0500")
        out = self.folder / "out"
        self.run_command(self.source(export(night)), out, "America/New_York")
        row = self.rows(out, "categories.csv")[0]
        self.assertEqual((row[0], row[5]), ("1970-10-25", "120"))

    def test_a_run_with_no_time_zone_stops_and_says_what_to_type(self):
        out = self.folder / "out"
        done = subprocess.run(
            [sys.executable, "-B", "-m", "health_export", str(self.source(export(steps(1)))),
             "--out", str(out)], cwd=REPOSITORY, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("for example --time-zone America/New_York", done.stderr)
        self.assertIn("usage: python3 -m health_export EXPORT --out DIR --time-zone NAME", done.stderr)
        self.assertFalse(out.exists())

    def test_the_offsets_written_in_the_export_are_listed(self):
        out = self.summarise(steps(5), steps(5, start="1901-07-01 00:30:00 +0530"), workout())
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["utc_offsets_written"], {"UTC-08:00": 2, "UTC+05:30": 1})
        self.assertEqual([row[0] for row in self.rows(out, "daily.csv")], ["1901-01-01", "1901-06-30"])

    def test_a_time_zone_that_is_not_one_is_refused(self):
        out = self.folder / "out"
        for name in ("FAKE/Zone", "America", "", "../FAKE", "/etc/passwd", "PST8PDT\n"):
            done = self.run_command(self.source(export(steps(1))), out, name)
            self.assert_refused(done, "no such time zone")
            self.assertFalse(out.exists(), name)

    def test_a_date_that_no_zone_can_hold_is_counted(self):
        out = self.folder / "out"
        self.run_command(self.source(export(
            steps(1), steps(1, start="0001-01-01 00:00:00 +0000"))), out, "America/New_York")
        self.assertEqual(json.loads((out / "summary.json").read_text())["records_skipped"], {"bad date": 1})

    def test_two_devices_with_one_name_are_kept_apart(self):
        def device(address, model):
            return (' device="&lt;&lt;HKDevice: 0x%d&gt;, name:FAKE, manufacturer:FAKE, model:FAKE, '
                    'hardware:%s, software:1.0&gt;"' % (address, model))
        asleep = record("HKCategoryTypeIdentifierSleepAnalysis", "FAKEAsleep", source=WATCH, unit=None)
        ride = workout().replace("<Workout", '<Workout sourceName="%s"' % WATCH)
        body = []
        for address, model in ((1, "FAKE7,3"), (2, "FAKE7,3"), (3, "FAKE9,1")):
            for number, text in enumerate((steps(100, source=WATCH), asleep, ride)):
                start = "1901-01-01 0%d:0%d:00" % (address, number)
                text = text.replace("1901-01-01 08:00:00", start)
                body.append(text.replace(" sourceName", device(address, model) + " sourceName"))
        out = self.summarise(*body)
        # One device's address changes from record to record; its model does not.
        self.assertEqual([[row[4], row[5], row[9]] for row in self.rows(out, "daily.csv")],
                         [["2", "200", "FAKE7,3"], ["1", "100", "FAKE9,1"]])
        self.assertEqual([[row[4], row[6]] for row in self.rows(out, "categories.csv")],
                         [["2", "FAKE7,3"], ["1", "FAKE9,1"]])
        self.assertEqual([row[6] for row in self.rows(out, "workouts.csv")],
                         ["FAKE7,3", "FAKE7,3", "FAKE9,1"])

    def test_the_model_is_read_from_the_device_text(self):
        for text, model in (("<<HKDevice: 0x1>, name:FAKE, hardware:FAKE7,3, software:1>", "FAKE7,3"),
                            ("<<HKDevice: 0x1>, name:FAKE, hardware:FAKE7,3>", "FAKE7,3"),
                            ("<<HKDevice: 0x1>, hardware:FAKE7,3, creation date:1901-01-01 00:00:00 +0000>",
                             "FAKE7,3"),
                            ("<<HKDevice: 0x1>, name:FAKE, hardware:, software:1>", ""),
                            ("<<HKDevice: 0x1>, name:FAKE, model:0x7>", ""), ("FAKE", ""),
                            ("<<HKDevice: 0x1>, hardware:FAKE7,3, software:10.1>", "FAKE7,3"),
                            ("<<HKDevice: 0x1>, hardware:Sensor:A, firmware:1>", "Sensor:A"),
                            ("<<HKDevice: 0x1>, hardware:Sensor:B, localIdentifier:FAKE>", "Sensor:B"),
                            ("<<HKDevice: 0x1>, hardware:Band, rev: A, UDIDeviceIdentifier:FAKE>",
                             "Band, rev: A"),
                            ("<<HKDevice: 0x1>, hardware:Band, rev: B>", "Band, rev: B"),
                            ("<<HKDevice: 0x1>, hardware:X, sw-2:y>", "X, sw-2:y")):
            self.assertEqual(reader.hardware({"device": text}), model, text)
        self.assertEqual(reader.hardware({}), "")

    def test_a_model_holding_a_colon_keeps_two_devices_apart(self):
        def from_device(text, value):
            return steps(value, source=WATCH).replace(
                " sourceName", ' device="&lt;&lt;HKDevice: 0x1&gt;, %s&gt;" sourceName' % text)
        out = self.summarise(
            from_device("hardware:Sensor:A, software:1.0", 1),
            from_device("hardware:Sensor:B, software:1.0", 2),
            from_device("hardware:Band, rev: A", 3), from_device("hardware:Band, rev: B", 4),
            # One device, updated: its software and the date the text was made are not its model.
            from_device("hardware:FAKE7,3, software:10.1", 5),
            from_device("hardware:FAKE7,3, software:11.0", 6),
            from_device("hardware:FAKE7,3, creation date:1901-01-01 00:00:00 +0000", 7))
        self.assertEqual([[row[5], row[9]] for row in self.rows(out, "daily.csv")],
                         [["3", "Band, rev: A"], ["4", "Band, rev: B"], ["18", "FAKE7,3"],
                          ["1", "Sensor:A"], ["2", "Sensor:B"]])

    def test_a_unit_puts_a_record_in_the_daily_table_whatever_its_name(self):
        kind = "FAKETypeIdentifierThing"
        out = self.summarise(record(kind, 5, unit="FAKEunit"))
        self.assertEqual(self.rows(out, "daily.csv"), [
            ["1901-01-01", kind, PHONE, "FAKEunit", "1", "5", "5", "5", "5", ""]])
        self.assertEqual(self.rows(out, "categories.csv"), [])

    def test_activity_summaries_become_a_table_sorted_by_date(self):
        every = dict(activeEnergyBurned="111.5", activeEnergyBurnedGoal="222",
                     activeEnergyBurnedUnit="=FAKE", appleMoveTime="11", appleMoveTimeGoal="22",
                     appleExerciseTime="33", appleExerciseTimeGoal="44", appleStandHours="5",
                     appleStandHoursGoal="-6")
        out = self.folder / "out"
        done = self.run_command(self.source(export(
            steps(1), activity("1901-01-03", **every), activity("1901-01-02", appleStandHours="7"),
            activity("1901-01-03", FAKEGoal="9"))), out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("; 3 activity summaries read, 0 skipped", done.stdout)
        with open(out / "activity.csv", encoding="utf-8-sig", newline="") as handle:
            self.assertEqual(list(csv.reader(handle)), [
                ["date", "active_energy", "active_energy_goal", "active_energy_unit", "move_time",
                 "move_time_goal", "exercise_time", "exercise_time_goal", "stand_hours",
                 "stand_hours_goal"],
                ["1901-01-02", "", "", "", "", "", "", "", "7", ""],
                ["1901-01-03", "111.5", "222", "'=FAKE", "11", "22", "33", "44", "5", "-6"],
                ["1901-01-03"] + [""] * 9])
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["format_version"], 1)
        self.assertEqual((summary["activity_days_read"], summary["activity_days_skipped"]), (3, {}))
        self.assertEqual(summary["not_counted"], {"FAKEGoal of an ActivitySummary": 1})

    def test_a_bad_activity_summary_is_skipped_by_reason(self):
        out = self.folder / "out"
        done = self.run_command(self.source(export(
            steps(1), activity(None), activity("1901-02-30"), activity("1901-1-5"), activity("19010105"),
            activity("1901-01-05T00:00:00"), activity(appleStandHours="FAKEWORD"),
            activity(activeEnergyBurnedGoal=""), activity())), out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("; 8 activity summaries read, 7 skipped", done.stdout)
        self.assertIn("activity summaries skipped: bad date: 5, bad value: 2", done.stdout)
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["activity_days_skipped"], {"bad date": 5, "bad value": 2})
        self.assertEqual([row[0] for row in self.rows(out, "activity.csv")], ["1901-01-01"])

    def test_only_an_activity_summary_at_the_top_and_spelled_so_is_read(self):
        out = self.summarise(
            steps(1), "<Wrapper>%s</Wrapper>" % activity(), workout(body=activity()),
            activity().replace("ActivitySummary", "activitysummary"),
            activity().replace("<ActivitySummary", '<ActivitySummary xmlns="urn:fake"'))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["activity_days_read"], 0)
        self.assertEqual(summary["not_counted"], {
            "Wrapper": 1, "ActivitySummary": 2, "activitysummary": 1, "{urn:fake}ActivitySummary": 1})
        self.assertEqual(self.rows(out, "activity.csv"), [])

    def test_an_exact_repeat_is_reported_and_stays_in_the_total(self):
        out = self.folder / "out"
        done = self.run_command(self.source(export(
            steps(5), mass(9, "lb"), steps(5), steps(5), steps(6), steps(5, source=WATCH),
            steps(5, end="1901-01-01 09:00:00 -0800"))), out)
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_repeated"], {"HKQuantityTypeIdentifierStepCount": 2})
        self.assertIn("warning: 2 records repeat another record exactly", done.stdout)
        self.assertEqual(self.rows(out, "daily.csv")[1][4:6], ["5", "26"])

    def test_an_inner_record_is_called_repeated_only_when_its_copy_is_there(self):
        out = self.summarise(
            steps(1), steps(2),
            '<Correlation type="FAKE">%s%s</Correlation>' % (steps(1), steps(8)),
            workout(body=steps(2) + steps(9)))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_skipped"], {
            "repeated inside a correlation": 1, "repeated inside a workout": 1,
            "inside a correlation, with no copy at the top level": 1,
            "inside a workout, with no copy at the top level": 1})
        self.assertEqual(summary["records_repeated"], {})
        self.assertEqual(self.rows(out, "daily.csv")[0][4:6], ["2", "3"])

    def test_a_zip_holding_the_export_twice_is_refused(self):
        zipped = self.folder / "export.zip"
        with zipfile.ZipFile(zipped, "w") as archive:
            archive.writestr("apple_health_export/export.xml", export(steps(100)))
            with self.assertWarns(UserWarning):  # zipfile warns about the repeated name
                archive.writestr("apple_health_export/export.xml", export(steps(900)))
        out = self.folder / "out"
        self.assert_refused(self.run_command(zipped, out), "more than one export")
        self.assertFalse(out.exists())

    def test_only_a_plain_number_up_to_the_limit_is_counted(self):
        good = ("12", "+5", "-2.5e3", "1e+3", "2e3", "1e15")
        odd = ("1_000", "\u0661\u0662", " 12", "12 ", ".5", "5.", "1E3", "1e999", "1e308",
               "-2e15")
        out = self.summarise(*[steps(value) for value in good + odd],
                             workout(duration="1_000"))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["records_skipped"], {"bad value": len(odd)})
        self.assertEqual(summary["workouts_skipped"], {"bad value": 1})
        row = self.rows(out, "daily.csv")[0]
        self.assertEqual([row[4], row[6], row[7]], [str(len(good)), "-2500", "1e+15"])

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
        totals = reader.read(str(self.source(export(steps(1)))), reader.time_zone(WRITTEN))
        with self.assertRaises(FileExistsError):
            command.write(str(out), totals)  # past the early check, as a second run would be
        self.assertEqual([path.name for path in out.iterdir()], ["types.csv"])
        self.assertEqual((out / "types.csv").read_text(), "FAKE earlier run\n")

    def test_a_run_stopped_while_it_writes_leaves_nothing_and_shows_no_traceback(self):
        # Sends itself the signal just before the third file, with two already written.
        code = ("import os, signal, sys\n"
                "from health_export import __main__ as command\n"
                "real = command.create\n"
                "def create(path, made):\n"
                "    if path.endswith('workouts.csv'):\n"
                "        os.kill(os.getpid(), getattr(signal, sys.argv[1]))\n"
                "    return real(path, made)\n"
                "command.create = create\n"
                "sys.exit(command.main(sys.argv[2:]))\n")
        source, out = self.source(export(steps(1))), self.folder / "out"
        for name in ("SIGTERM", "SIGHUP", "SIGINT"):
            done = subprocess.run([sys.executable, "-B", "-c", code, name, str(source), "--out", str(out),
                                   "--time-zone", WRITTEN],
                                  cwd=REPOSITORY, capture_output=True, text=True)
            self.assert_refused(done, "stopped before it finished")
            self.assertNotIn("Traceback", done.stderr)
            self.assertEqual(list(out.iterdir()), [], name)

    def test_the_readme_matches_the_output(self):
        readme = (REPOSITORY / "README.md").read_text(encoding="utf-8")
        tables = (REPOSITORY / "docs" / "tables.md").read_text(encoding="utf-8")
        checking = (REPOSITORY / "docs" / "checking.md").read_text(encoding="utf-8")
        out = self.folder / "out"
        done = self.run_command(FIXTURE, out, "UTC")
        for name in TABLES:
            header = (out / name).read_text(encoding="utf-8-sig").splitlines()[0]
            self.assertIn("| %s |" % header.replace(",", ", "), tables, name)
        for field in json.loads((out / "summary.json").read_text()):
            self.assertIn("`%s`" % field, checking)
        self.assertIn(done.stdout.strip().partition(": ")[2], readme)
        for line in (out / "daily.csv").read_text(encoding="utf-8-sig").splitlines()[:2]:
            self.assertIn("    " + line + "\n", tables)

    def test_the_agent_page_matches_the_output(self):
        page = (REPOSITORY / "docs" / "agent-getting-started.md").read_text(encoding="utf-8")
        out = self.folder / "out"
        done = self.run_command(FIXTURE, out, "UTC")
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in TABLES:
            header = (out / name).read_text(encoding="utf-8-sig").splitlines()[0].split(",")
            section = page.split("### `%s`" % name)[1].split("\n### ")[0]
            columns = [cell.strip(" `") for line in section.splitlines() if line.startswith("| `")
                       for cell in line.split("|")[1].split(",")]
            self.assertEqual(columns, header, name)
        section = page.split("### `summary.json`")[1].split("\n### ")[0]
        block = section.split("```json\n")[1].split("```")[0]
        self.assertEqual(sorted(json.loads(block)),
                         sorted(json.loads((out / "summary.json").read_text())))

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

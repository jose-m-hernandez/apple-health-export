"""The preview, made as a user makes it, from invented exports in a temporary folder."""

import codecs
import json
import stat
import subprocess
import sys
import tempfile
import shutil
import unittest
from pathlib import Path

from tests import invented_export
from tests.test_parser import PHONE, WATCH, activity, export, record, steps, workout

REPOSITORY = Path(__file__).resolve().parent.parent
EXAMPLE = REPOSITORY / "docs" / "example-preview.md"
STEPS = "HKQuantityTypeIdentifierStepCount"


def on(day, month="1901-01"):
    return "%s-%02d 08:00:00 -0800" % (month, day)


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.run_folder = self.folder / "run"
        self.out = self.folder / "preview.md"

    def command(self, *words):
        return subprocess.run([sys.executable, "-B", "-m", "health_export", *map(str, words)],
                              cwd=REPOSITORY, capture_output=True, text=True, encoding="utf-8")

    def summarise(self, *body, path=None, zone="Etc/GMT+8"):
        if path is None:
            path = self.folder / "export.xml"
            path.write_text(export(*body), encoding="utf-8")
        done = self.command(path, "--out", self.run_folder, "--time-zone", zone)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def preview(self, *body, **more):
        self.summarise(*body, **more)
        done = self.command("preview", self.run_folder, "--out", self.out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return self.out.read_text(encoding="utf-8")

    def assert_refused(self, words, out=None):
        done = self.command("preview", self.run_folder, "--out", out or self.out)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn(words, done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertFalse(self.out.exists())

    def test_the_example_is_what_the_invented_export_gives(self):
        path = self.folder / "invented-export.zip"
        invented_export.write(path)
        words = self.preview(path=path, zone="America/Los_Angeles")
        self.assertEqual(words, EXAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o600)

    def test_one_source_is_shown_and_never_added_to_another(self):
        words = self.preview(steps(500, start=on(1)), steps(600, start=on(2)),
                             steps(70, start=on(2), source=WATCH))
        self.assertIn("| 1901-01-01 | 500 |", words)
        self.assertIn("| 1901-01-02 | 600 |", words)
        self.assertIn("from %s. Also there, not shown: %s. They are never added together." % (PHONE, WATCH), words)
        self.assertIn("600 from %s; 70 from %s" % (PHONE, WATCH), words)
        self.assertIn("not above 670, which is all of them together", words)
        self.assertEqual(words.count("670"), 1)

    def test_the_source_with_the_most_recent_days_wins_over_an_old_one(self):
        old = [steps(9, start=on(day, "1900-12")) for day in range(1, 20)]
        new = [steps(8, start=on(day, "1900-12"), source=WATCH) for day in range(25, 28)]
        words = self.preview(*old, *new)
        self.assertIn("the day's total from " + WATCH, words)

    def test_a_device_replaced_in_the_week_leaves_no_gap(self):
        def model(name, day, value):
            return steps(value, start=on(day, "1900-12"), source=WATCH).replace(
                " unit=", ' device="&lt;&lt;HKDevice: 0x1&gt;, name:FAKE, hardware:%s&gt;" unit=' % name)
        words = self.preview(*(model("FAKE6,1", day, 600 + day) for day in range(9, 13)),
                             *(model("FAKE7,3", day, 700 + day) for day in (12, 13, 15)))
        self.assertIn("| 1900-12-12 | 612 |\n| 1900-12-13 | 713 (2) |\n| 1900-12-14 | none |\n"
                      "| 1900-12-15 | 715 (2) |", words)
        self.assertIn("(FAKE6,1). Where that has nothing: (2) %s (FAKE7,3)." % WATCH, words)

    def test_a_unit_changed_in_the_week_leaves_no_gap(self):
        def mass(day, value, unit):
            return record("HKQuantityTypeIdentifierBodyMass", value, unit=unit, start=on(day))
        words = self.preview(record("HKQuantityTypeIdentifierBodyMass", 111, unit="lb", start=on(30, "1900-12")),
                             mass(1, 111, "lb"), mass(2, 55, "kg"))
        self.assertIn("| Day | Weight (lb) |", words)
        self.assertIn("| 1901-01-02 | 55 kg (2) |", words)

    def test_sleep_from_two_devices_leaves_no_cell_empty_that_has_a_reading(self):
        def piece(value, source, day):
            return record("HKCategoryTypeIdentifierSleepAnalysis", "HKCategoryValueSleepAnalysis" + value,
                          source=source, unit=None, start=on(day), end=on(day).replace("08:", "09:"))
        words = self.preview(piece("AsleepCore", WATCH, 1), piece("AsleepCore", WATCH, 2),
                             piece("InBed", PHONE, 1), piece("AsleepCore", PHONE, 1))
        self.assertIn("| Day | In Bed | Asleep Core |", words)
        self.assertIn("| 1901-01-01 | 1 h 00 min (2) | 1 h 00 min |\n| 1901-01-02 | none | 1 h 00 min |", words)
        self.assertIn("two sources can cover the same hours", words)

    def test_a_measure_with_nothing_in_the_week_says_when_it_was_last_seen(self):
        words = self.preview(record("HKQuantityTypeIdentifierBodyMass", 99, unit="lb", start=on(1, "1900-11")),
                             steps(5))
        self.assertIn("- Weight: nothing in these days. The latest is from 1900-11-01.", words)

    def test_a_day_with_no_row_is_none_and_not_zero(self):
        words = self.preview(steps(500, start=on(30, "1900-12")), steps(0, start=on(1)))
        self.assertIn("| --- | --- |\n| 1900-12-30 | 500 |\n| 1900-12-31 | none |\n| 1901-01-01 | 0 |", words)

    def test_steps_are_a_sum_heart_rate_an_average_and_a_percent_is_converted(self):
        rate, oxygen = "HKQuantityTypeIdentifierHeartRate", "HKQuantityTypeIdentifierOxygenSaturation"
        words = self.preview(steps(5), steps(6), record(rate, 10, unit="count/min"),
                             record(rate, 20, unit="count/min"), record(oxygen, "0.97", unit="%"))
        self.assertIn("| Day | Steps | Heart rate (beats a minute) | Blood oxygen |", words)
        self.assertIn("| 1901-01-01 | 11 | 15 | 97% |", words)

    def test_a_percent_above_one_is_not_converted(self):
        words = self.preview(record("HKQuantityTypeIdentifierOxygenSaturation", 97, unit="%"))
        self.assertIn("| 1901-01-01 | 97 as written |", words)

    def test_the_day_of_the_export_is_left_out_unless_it_is_the_only_one(self):
        # The invented export is dated 1901-01-04 00:00 UTC, which is still the 3rd at UTC-08:00.
        words = self.preview(steps(500, start=on(2)), steps(600, start=on(3)))
        self.assertIn("| 1901-01-02 | 500 |", words)
        self.assertNotIn("| 1901-01-03 | 600", words)
        shutil.rmtree(self.run_folder)
        self.out.unlink()
        words = self.preview(steps(600, start=on(3)))
        self.assertIn("| 1901-01-03 | 600 |", words)
        self.assertIn("There is no full day of steps here to compare", words)

    def test_without_an_export_date_the_last_day_is_taken_as_part_of_a_day(self):
        path = self.folder / "undated.xml"
        path.write_text("<HealthData>%s%s</HealthData>" % (steps(500, start=on(1)), steps(600, start=on(2))))
        words = self.preview(path=path)
        self.assertIn("Exported: the date is not given or can't be read, so the last day with data is taken as that day.", words)
        self.assertIn("For steps on 1901-01-01, the export has 500", words)
        self.assertNotIn("| 1901-01-02 | 600", words)

    def test_what_is_missing_is_said_first(self):
        inner = '<Correlation type="FAKE">%s</Correlation>' % steps(9)
        words = self.preview(steps(5), steps(5), steps("FAKEWORD"), inner, workout(), "<FAKERing/>")
        self.assertIn("Records read: 4 = 2 in the tables + 2 skipped: bad value, 1 (Step Count); inside a "
                      "correlation, with no copy at the top level, 1 (Step Count).", words)
        self.assertIn("1 record repeats another one exactly", words)
        self.assertIn("no copy where one was expected: 1.", words)
        self.assertIn("FAKERing (1)", words)
        self.assertLess(words.index("Before you rely on it"), words.index("Is anything missing?"))
        self.assertLess(words.index("Is anything missing?"), words.index("What it holds"))
        for word in ("not medical advice", "tested on invented data", "no comparison with the Health app"):
            self.assertIn(word, words)

    def test_two_names_the_tables_guard_alike_keep_both_figures(self):
        words = self.preview(steps(111, source="=FAKE"), steps(222, source="'=FAKEB"))
        self.assertIn("222 from `=FAKEB`; 111 from `=FAKE`", words)

    def test_two_sources_the_tables_write_alike_are_two_sources(self):
        words = self.preview(steps(111, source="=FAKE"), steps(222, source="'=FAKE"))
        self.assertIn("222 from `=FAKE`; 111 from `=FAKE`", words)
        self.assertIn("not above 333, which is all of them together", words)
        self.assertIn("Also there, not shown: `=FAKE`.", words)

    def test_two_sources_written_alike_keep_both_nights(self):
        def piece(source, hour):
            return record("HKCategoryTypeIdentifierSleepAnalysis", "HKCategoryValueSleepAnalysisInBed",
                          source=source, unit=None, start=on(1),
                          end=on(1).replace("08:", "%02d:" % hour))
        words = self.preview(piece("=FAKE", 9), piece("'=FAKE", 10))
        # The first row's two hours, not the second row's one written over it.
        self.assertIn("| 1901-01-01 | 2 h 00 min |", words)
        self.assertIn("Also there, not shown: `=FAKE`.", words)

    def test_a_source_with_nothing_in_the_days_is_not_called_not_shown(self):
        words = self.preview(steps(5, start=on(1, "1900-11"), source=WATCH), steps(6))
        self.assertIn("from %s. With nothing in these days: %s. They are never added together."
                      % (PHONE, WATCH), words)
        self.assertNotIn("Also there, not shown", words)

    def test_an_export_date_before_every_record_does_not_hide_the_days_and_say_so(self):
        path = self.folder / "early.xml"
        path.write_text('<HealthData><ExportDate value="1954-01-01 08:00:00 -0800"/>%s</HealthData>'
                        % "".join(steps(500, start=on(day, "1955-06")) for day in range(8, 15)))
        words = self.preview(path=path)
        self.assertIn("| 1955-06-14 | 500 |", words)
        self.assertNotIn("They are in the tables, and not here.", words)
        self.assertIn("Some records are dated after the export, and such days are shown here.", words)

    def test_activity_summaries_are_counted_and_no_figure_of_theirs_is_shown(self):
        words = self.preview(steps(5), activity(activeEnergyBurned="777"), activity("FAKEDAY"))
        self.assertIn("Activity summaries read: 2 = 1 in the tables + 1 skipped: bad date, 1.", words)
        self.assertNotIn("777", words)
        path = self.run_folder / "summary.json"
        summary = json.loads(path.read_text())
        path.write_text(json.dumps(dict(summary, activity_days_read=1)))
        self.out.unlink()
        self.assert_refused("different activity summaries")

    def test_a_run_of_another_format_version_is_refused(self):
        self.summarise(steps(5))
        path = self.run_folder / "summary.json"
        summary = json.loads(path.read_text())
        for other in (dict(summary, format_version=2), dict(summary, format_version=0),
                      {key: value for key, value in summary.items() if key != "format_version"}):
            path.write_text(json.dumps(other))
            self.assert_refused("an earlier or a later version of the tool wrote that run")

    def test_names_and_nights_are_warned_about(self):
        words = self.preview(record("HKCategoryTypeIdentifierSleepAnalysis",
                                    "HKCategoryValueSleepAnalysisInBed", unit=None))
        self.assertIn("which can hold a person's name. Look before you share it.", words)
        before, sleep = words.split("### Sleep")
        for part in (before, sleep):
            self.assertIn("The Health app is reported to show a night under the day it ends.", part)

    def test_the_export_date_is_shown_in_the_zone_the_days_follow(self):
        path = self.folder / "travel.xml"
        path.write_text('<HealthData><ExportDate value="1901-01-05 05:00:00 +0900"/>%s%s</HealthData>' % (
            steps(500, start=on(3)), steps(600, start=on(4))))
        words = self.preview(path=path)
        self.assertIn("Exported: 1901-01-04.", words)
        self.assertNotIn("| 1901-01-04 | 600", words)

    def test_records_from_the_future_do_not_hide_the_real_days(self):
        path = self.folder / "future.xml"
        path.write_text("<HealthData>%s%s%s</HealthData>" % (steps(500, start=on(1)), steps(
            600, start=on(2)), steps(7, start="2999-01-01 08:00:00 +0000")))
        words = self.preview(path=path)
        self.assertIn("| 1901-01-01 | 500 |", words)
        self.assertIn("Some records are dated after the export.", words)

    def test_a_reading_with_no_unit_says_so(self):
        words = self.preview(
            record("HKQuantityTypeIdentifierBodyMass", 70, unit="kg", start=on(31, "1900-12")),
            record("HKQuantityTypeIdentifierBodyMass", 70, unit="kg"),
            record("HKQuantityTypeIdentifierBodyMass", 155, unit=None, start=on(2)))
        self.assertIn("| 1901-01-02 | 155 no unit given (2) |", words)

    def test_old_sleep_and_a_very_long_name_are_not_lost(self):
        words = self.preview(record("HKCategoryTypeIdentifierSleepAnalysis", "FAKE", unit=None,
                                    start=on(1, "1900-11")), steps(5, source="FAKE" * 40000))
        self.assertIn("Sleep: nothing in these days. The latest is from 1900-11-01.", words)
        self.assertIn("FAKEF...", words)

    def test_every_kind_of_record_is_named(self):
        words = self.preview(*(record("HKQuantityTypeIdentifierFAKE%s" % letter, 5)
                               for letter in "ABCDEFGHIJKL"))
        self.assertIn("| FAKEJ | 1 |", words)
        self.assertIn("Also, in `types.csv`: FAKEK, FAKEL.", words)

    def test_two_utc_offsets_are_pointed_out(self):
        words = self.preview(steps(5), steps(6, start="1901-01-01 08:00:00 +0000"))
        self.assertIn("written in 2 UTC offsets", words)

    def test_words_from_the_export_cannot_become_markup(self):
        name = "FAKE | [x](http://fake.example) &lt;b&gt; `code` www.fake.example *y* _z_&#10;# title"
        words = self.preview(steps(5, source=name))
        line = next(line for line in words.splitlines() if line.startswith("- Steps"))
        # Nothing in a code span acts, so all of it must be inside one pair of backticks.
        self.assertRegex(line, r"^- Steps: the day's total from `FAKE ¦ \[x\][^`|]*`\.$")
        self.assertNotIn("\n# title", words)

    def test_an_app_name_with_a_dot_reads_as_it_is_written(self):
        words = self.preview(steps(5, source="FAKESleep.app"))
        self.assertIn("from `FAKESleep.app`.", words)
        self.assertNotIn("&#", words)

    def test_unseen_characters_in_a_name_cannot_turn_the_line_round(self):
        words = self.preview(steps(5, source="FAKE\u202eab\u200bc"), steps(4, source="\u05d0\u05d1"))
        self.assertIn("FAKEabc", words)
        self.assertIn("\u2068\u05d0\u05d1\u2069", words)
        for letter in "\u202e\u200b":
            self.assertNotIn(letter, words)

    def test_every_other_source_is_named(self):
        words = self.preview(*(steps(5, source="FAKE %d" % number) for number in range(1, 9)))
        for number in range(1, 9):
            self.assertEqual(words.count("FAKE %d" % number), 2, number)  # the note and the check

    def test_a_guarded_cell_is_shown_without_its_quote(self):
        self.assertIn("from -FAKE", self.preview(steps(5, source="-FAKE")))

    def test_an_export_of_workouts_alone_and_one_with_no_everyday_type(self):
        self.assertIn("| 1901-01-01 08:00 | FAKEActivity | 1 | a source with no name |",
                      self.preview(workout()))
        shutil.rmtree(self.run_folder)
        self.out.unlink()
        words = self.preview(record("HKQuantityTypeIdentifierFAKEThing", 5))
        self.assertIn("| FAKEThing | 1 | 1901-01-01 | 1901-01-01 |", words)
        self.assertNotIn("The last days", words)

    def test_tables_saved_without_the_mark_give_the_same_preview(self):
        words = self.preview(steps(5, source="FAKE Tel\u00e9fono"), workout())
        for path in self.run_folder.glob("*.csv"):
            written = path.read_bytes()
            self.assertTrue(written.startswith(codecs.BOM_UTF8), path.name)
            path.write_bytes(written[len(codecs.BOM_UTF8):])
        self.out.unlink()
        done = self.command("preview", self.run_folder, "--out", self.out)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.out.read_text(encoding="utf-8"), words)
        self.assertIn("FAKE Tel\u00e9fono", words)

    def test_files_that_do_not_add_up_are_refused(self):
        self.summarise(steps(5), steps(6))
        path = self.run_folder / "summary.json"
        summary = json.loads(path.read_text())
        path.write_text(json.dumps(dict(summary, records_read=3)))
        self.assert_refused("not from one run")

    def test_a_folder_that_is_not_a_finished_run_is_refused(self):
        self.summarise(steps(5))
        types = self.run_folder / "types.csv"
        kept = types.read_text(encoding="utf-8")
        types.write_text("type,records\n")
        self.assert_refused("types.csv is not a table this tool wrote")
        types.write_text(kept.replace(",1,", ",FAKEWORD,"), encoding="utf-8")
        self.assert_refused("the summaries cannot be read (ValueError)")
        types.write_text(kept + "one,cell,too,many,here\n", encoding="utf-8")
        self.assert_refused("wrong number of cells")
        (self.run_folder / "summary.json").unlink()
        self.assert_refused("no summary.json there")

    def test_an_existing_file_and_a_place_in_the_repository_are_refused(self):
        self.summarise(steps(5))
        there = self.folder / "there.md"
        there.write_text("mine")
        self.assert_refused("not overwriting", there)
        self.assertEqual(there.read_text(), "mine")
        inside = REPOSITORY / "made-by-the-test.md"
        self.addCleanup(lambda: inside.exists() and inside.unlink())
        self.assert_refused("the output file is inside this repository", inside)
        self.assertFalse(inside.exists())


if __name__ == "__main__":
    unittest.main()

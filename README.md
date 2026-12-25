# apple-health-export

Turns the export from the iPhone's Health app into a few small tables: totals per day, sleep and
other categories, workouts, and a list of what the export holds. It runs on your own computer and
sends nothing anywhere.

It was built and tested on invented data, and one real export is reported to have been read. See
[Status](#status).

- **To have an AI agent guide you** from the iPhone to first results, open it in this folder and ask
  it to follow [the skill](skills/apple-health-export/SKILL.md).
- **To see how the data is read and structured, and why,** read [METHOD.md](METHOD.md).

## Use

You need Python 3.9 or later (`python3 --version`) and nothing else.

**1. Get this code.** The rest of the commands run from its folder.

    git clone https://github.com/jose-m-hernandez/apple-health-export
    cd apple-health-export

**2. Try it on the invented example.** No health data needed.

    python3 -m health_export tests/fixtures/invented-export.xml --out ~/health-try --time-zone UTC

It prints one line, and `~/health-try` holds five files:

    wrote 5 files to /Users/you/health-try: 3 records read, 0 skipped; 0 workouts read, 0 skipped

The start of `daily.csv` in there:

    date,type,source,unit,count,sum,min,max,average,device
    1901-01-01,HKQuantityTypeIdentifierStepCount,FAKE Phone of Testy McFixture,count,1,111,111,111,111,

**3. Export from the iPhone.** These taps come from published guides. Open Health, tap your picture, then Export All Health Data. It can
take several minutes. Send the zip to your Mac with AirDrop, or save it to Files on a USB drive. Saving
it to iCloud Drive or another synced folder puts a copy of all your health data with that company, and
so does a synced folder on the computer. In the next step, `~/health-data` is such a folder only if
you have set it up to sync.

**4. Run it on your export**, with the time zone where you live:

    python3 -m health_export ~/Downloads/export.zip --out ~/health-data/runs/2026-12-25-01 --time-zone America/New_York

The output folder is made for you. Use a new one for each run, because nothing is overwritten.

- **The file:** the zip, under any name, or the XML file inside it. An iPhone names that file in its
  own language, such as `exportar.xml`. If your browser unzipped the download, give the `export.xml`
  in the `apple_health_export` folder, not the folder. The zip is never unpacked to disk.
- **The time zone:** always needed, because without it some records would land on the wrong day.
  [Days and time zones](#days-and-time-zones) says why. On a Mac, `readlink /etc/localtime` ends with
  the name of yours.

**5. Get a short preview**, in Markdown, of what the files hold:

    python3 -m health_export preview ~/health-data/runs/2026-12-25-01 --out ~/health-data/runs/2026-12-25-01/preview.md

[Here is one made from invented data](docs/example-preview.md).

## What it writes

| File | One row per | Columns |
|---|---|---|
| `daily.csv` | day, type, source, unit and device, for numbers | date, type, source, unit, count, sum, min, max, average, device |
| `categories.csv` | day, type, source, value and device, for things like sleep and stand hours | date, type, source, value, count, minutes, device |
| `workouts.csv` | workout | start, end, activity_type, source, duration, duration_unit, device |
| `types.csv` | record type | type, records, first_date, last_date |
| `summary.json` | the whole run | see [Check the run](#check-the-run) |

How to read the numbers:

- **`sum`, or `average`:** use `sum` for things that add up, like steps. For readings, like heart
  rate, use `average`, `min` and `max`. The average is a plain one: each record counts once, however
  long it lasted.
- **`%` means a fraction.** Apple documents its percent as running from 0 to 1, so 97% should read
  `0.97` with the unit `%`. These files keep what the export says. Multiply by 100, after a look at
  one of yours.
- **Sources are never merged.** A phone and a watch both count steps, so adding their rows together
  counts some steps twice. Pick one source.
- **Units are never mixed.** If a unit changed, you get a row for each. A record with no unit has a
  row with a blank one.
- **`device` is the model**, such as `Watch7,3`, where the export gives it. An old and a new watch can
  have the same name, and their rows stay apart. Two with the same name and the same model, or with
  no model given, can't be told apart and are added together.
- **Sleep rows overlap.** Time in bed can cover the time asleep, so don't add the two.
- **In a script, open the four tables as `utf-8-sig`** in Python. They start with a byte order mark, so
  that Excel shows accented names. Plain `utf-8` leaves the mark on the first column's name, and
  `row["date"]` is then not found. `utf-8-sig` also reads a table with no mark. `summary.json` has none.
- **Long numbers are rounded** to 12 significant digits.
- A cell that starts with `=`, `+`, `-`, `@`, a tab or a line break, and is not a number, gets a
  leading `'`, so a spreadsheet does not run it.

## The preview

`preview` reads the five files and nothing else, and writes one Markdown file: what to know before you
rely on it, whether anything is missing, what kinds of record there are, the last seven days of the
everyday ones, sleep and the latest workouts.

- Each figure comes from one source, the one with the most of those days. Where that has nothing, the
  next one is used, and its figure is marked `(2)` and so on, with the name below. Sources are never
  added together, and the ones not shown are named.
- A day says `none` only when no source has a reading.
- It shows `%` values as percentages, unless one is above 1, and rounds the numbers.
- A name from the export that could act as Markdown is shown as `code`, and unseen characters in it
  are left out.
- It stops if the files don't add up to what `summary.json` says was read, because then they are not
  from one run.
- It names the kinds of record in the export, so look before you share it.

## Days and time zones

By two separate accounts of real exports, an iPhone writes every date in its own UTC offset at the
moment of export. Apple doesn't document it. An export
made in July writes January's records with July's offset, an hour out, so whatever happened after
23:00 in January is written as the next day. An export made while travelling is further out.

So the tool asks for `--time-zone` on every run, and stops without it. Each moment is put back on the
calendar of that place, clock changes included.
The same history then gives the same days whenever it was exported. Workout times are shown in that
zone too.

- It is one zone for the whole export. Days spent elsewhere are still counted by the zone you give.
- `utc_offsets_written` in `summary.json` lists the offsets the export was written in.
- A record that crosses midnight counts, whole, on the day it starts. That includes sleep.

## Check the run

Nothing is meant to go missing without a trace. Look at `summary.json` before you trust a table:

| Field | What it tells you |
|---|---|
| `export_date`, `time_zone`, `utc_offsets_written` | when it was exported, the zone you gave, and the offsets in the file |
| `records_read`, `workouts_read` | every record and workout in the file, skipped ones included |
| `records_skipped`, `workouts_skipped` | how many were skipped, by reason |
| `records_skipped_by_type`, `workouts_skipped_by_type` | the same, for each type |
| `records_repeated` | records that repeat another one exactly, by type |
| `not_counted` | everything else in the file, by name and how many |

Reasons for a skip:

- **bad value, no value, bad date, no type:** the record can't be used. A number must be a plain one,
  such as `72`, `-2.5` or `1.2e+3`, no larger than 1e15 either side of zero. `1_000`, a space, digits
  from another script and `inf` are bad values. A date is bad if its end is before its start.
- **repeated inside a correlation, repeated inside a workout:** expected. Apple writes such a record,
  a blood pressure pair say, a second time on its own, and that one is counted.
- **the same, "with no copy at the top level":** the other one was not found, so this reading is in
  no table. Worth a look.
- **inside another element, or not named exactly `Record` or `Workout`:** not Apple's usual layout.

**Repeated records** are in the totals, every copy. The run warns you, because the total may be too
high.

**Not read**, and listed in `not_counted` when the export has them:

- a workout's distance, energy, heart rate zones, events and route
- activity ring summaries
- metadata, and the single beats behind heart rate variability
- clinical records, audiograms and vision prescriptions
- your profile (birth date and so on)

ECG and route files sit beside the XML file in the zip, and are not opened or listed.

## When it stops

It writes nothing unless it can write all five files. They are readable only by you. `summary.json`
is written last, so a folder without it is from a run that was cut off.

| Message | What to do |
|---|---|
| `that is a folder` | give the zip, or the XML file in the folder |
| `not overwriting` | give a new folder to `--out`, or a new file for `preview` |
| `the output folder is a file` | give another name to `--out` |
| `stopped before it finished` | run it again |
| `one piece of the file is too large to read`, `the export cannot be read` | the file is damaged, or not like any this tool knows. Send it from the iPhone again, and report it, without the file, if that doesn't help |
| `the output folder is inside this repository`, `the output file is inside this repository` | give one somewhere else, so no health data is committed |
| `add --time-zone` | add it with the name of your zone, such as `--time-zone America/New_York` |
| `no such time zone` | use a name such as `America/New_York` |
| `the same attribute twice`, `the DTD at the top of the file is broken` | some iOS 16 versions wrote exports like this: update the iPhone and export again |
| `the zip holds no export.xml`, `not a Health export` | that is another file, or the clinical copy that ends in `_cda.xml`: give the zip from the Health app |
| `the file is not well-formed XML` | the file is cut off or was changed: send it from the iPhone again |
| `the zip is damaged` | send it from the iPhone again |
| `the zip holds more than one export` | give the XML file you want |
| `all ... were skipped`, `no record and no workout` | nothing could be used; any reason is in the message |
| `no summary.json there` | give `preview` the folder that a finished run wrote |
| `not from one run`, `not a table this tool wrote`, `the summaries cannot be read` | the files were changed or mixed: run the parser again into a new folder |

It also refuses an export that could hide or change a number:

- a top element other than `HealthData`, or one in an XML namespace
- an XML entity
- a DTD that relies on something outside the file (an outside DTD, or a `%name;` reference), because
  a reference could then vanish from a value without an error. A file that declares
  `standalone="yes"` is read, and a reference it cannot resolve is an error
- a DTD that gives a default, even an empty one, to `type`, `value`, `unit`, `sourceName`,
  `startDate`, `endDate`, `duration`, `durationUnit` or `workoutActivityType`

Exit codes: 0 done, 1 refused or unreadable, 2 wrong usage.

## Status

Written from the export format and tested on invented data. One real export is reported to have been
read, on 2026-12-25, with nothing skipped. No comparison with the Health app is on record. A published
copy of Apple's version 17 DTD is accepted. An export of 1,000,000 invented records (344 MB of XML)
used about 75 MB of memory; more days, types and sources use more.

## Rules for the parser (so it stays modular)

- One command-line entry point. `preview` is part of it.
- Python, standard library only.
- No import from any harness repository.
- The caller passes the input path, the output path and the time zone; the tool assumes none of them.
- It sends nothing anywhere.

## Data

Never put a real export or a summary in this folder, not even to try it. See `AGENTS.md`. The file
in `tests/fixtures/` is invented, and so is the export that `tests/invented_export.py` writes.

## Test

From this folder:

    python3 -B -m unittest discover -s tests

## License

MIT. See `LICENSE`.

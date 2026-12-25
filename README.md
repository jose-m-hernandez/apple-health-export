# apple-health-export

Turns an Apple Health export from your iPhone into summaries for the Medical domain.

## Use

On the iPhone, open Health, tap your picture, then Export All Health Data. On the Mac, from this
folder:

    python3 -m health_export ~/Downloads/export.zip --out ~/health-summaries

The input is `export.zip`, or the `export.xml` inside it. The zip is read where it is and never
unpacked to disk. It needs Python 3.9 or later and nothing else.

## What it writes

| File | One row per | Columns |
|---|---|---|
| `daily.csv` | day, type, source and unit, for numbers | date, type, source, unit, count, sum, min, max, average |
| `categories.csv` | day, type, source and value, for things like sleep and stand hours | date, type, source, value, count, minutes |
| `workouts.csv` | workout | start, end, activity_type, source, duration, duration_unit |
| `types.csv` | record type | type, records, first_date, last_date |
| `summary.json` | the whole run | export date; records and workouts read, and those skipped, by reason |

**Sources are never merged.** A phone and a watch both count steps, so adding their rows together
counts some steps twice. Units are never mixed either: if a unit changed, you get a row for each.

- The date is the local date written in the record's `startDate`. Nothing is converted to another
  time zone. A sleep segment that starts before midnight counts, whole, on that day.
- `sum` is there for every number. For readings such as heart rate, use `average`, `min` and `max`.
- A record with a bad value or date is counted in `summary.json`, not dropped silently.
- Where a number is wanted (a value that goes into `daily.csv`, or a workout's duration), it must
  be a plain one such as `72`, `-2.5` or `1.2e+3`, no larger than 1e15 either side of zero.
  Anything else (`1_000`, a space, digits from another script, `inf`) is a bad value.
- A record inside a correlation (a blood pressure pair, say) also appears on its own in the
  export. It is counted once, and the inner copy is listed as skipped. The tool does not check
  that the copy on its own is there.
- Only a `Record` or `Workout` directly under `HealthData`, spelled exactly so and in no XML
  namespace, is read. Any other, in any letter case, is counted as skipped, and the reason says
  where it was: in a correlation, in a workout, in another element, or at the top level under
  another spelling.
- A cell that starts with `=`, `+`, `-` or `@` and is not a number gets a leading `'`, so a
  spreadsheet does not run it.

Not read: activity ring summaries, clinical records, audiograms, vision prescriptions, workout
routes, ECG files, and your profile (birth date and so on).

## What it refuses

The files are readable only by you. Nothing is overwritten: if any of the five is already in the
output folder, the run stops and names it. An output folder inside this repository is refused.

So is an export that:

- has a top element other than `HealthData`, or one in an XML namespace;
- declares an XML entity;
- has a DTD that relies on something outside the file (an outside DTD, or a `%name;` reference),
  because a reference could then vanish from a value without an error. A file that declares
  `standalone="yes"` is read, and a reference it cannot resolve is an error;
- has a DTD that gives a default to `type`, `value`, `unit`, `sourceName`, `startDate`,
  `endDate`, `duration`, `durationUnit` or `workoutActivityType`;
- is a zip holding `apple_health_export/export.xml` more than once.

Exit codes: 0 done, 1 refused or unreadable, 2 wrong usage.

## Status

Written from the export format and tested on invented data only. It has not been run on a real
export.

## Rules for the parser (so it stays modular)

- One command-line entry point.
- Python, standard library only.
- No import from any harness repository.
- The caller passes the input path and the output path; the tool assumes neither.
- It sends nothing anywhere.

## Data

Never put a real export or a summary in this folder, not even to try it. See `AGENTS.md`. The file
in `tests/fixtures/` is invented.

## Test

From this folder:

    python3 -B -m unittest discover -s tests

## License

MIT. See `LICENSE`.

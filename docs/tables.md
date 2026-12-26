# The tables

A run writes five files.

| File | One row per | Columns |
|---|---|---|
| `daily.csv` | day, type, source, unit and device, for numbers | date, type, source, unit, count, sum, min, max, average, device |
| `categories.csv` | day, type, source, value and device, for things like sleep and stand hours | date, type, source, value, count, minutes, device |
| `workouts.csv` | workout | start, end, activity_type, source, duration, duration_unit, device |
| `types.csv` | record type | type, records, first_date, last_date |
| `summary.json` | the whole run | see [Check a run](checking.md) |

The start of `daily.csv` from the invented three-record example used in the README's [Try it](../README.md#try-it-on-invented-data):

    date,type,source,unit,count,sum,min,max,average,device
    1901-01-01,HKQuantityTypeIdentifierStepCount,FAKE Phone of Testy McFixture,count,1,111,111,111,111,

## How to read the numbers

- **`sum`, or `average`:** use `sum` for things that add up, like steps. For readings, like heart
  rate, use `average`, `min` and `max`. The average is a plain one: each record counts once, however
  long it lasted.
- **`%` means a fraction.** Apple documents the range 0 to 1 for its programming interface, so 97% should read
  `0.97` with the unit `%`. It doesn't say so for the export file. These files keep what the export
  says. Multiply by 100, after a look at one of yours.
- **Sources are never merged.** A phone and a watch both count steps, so adding their rows together
  counts some steps twice. Pick one source.
- **Units are never mixed.** If a unit changed, you get a row for each. A record with no unit has a
  row with a blank one.
- **`device` is the model**, such as `Watch7,3`, where the export gives it. An old and a new watch can
  have the same name, and their rows stay apart. Two with the same name and the same model, or with
  no model given, can't be told apart and are added together. A model name that holds `:` is lost or cut short, so two such devices can also be added together.
- **Sleep rows overlap.** Time in bed can cover the time asleep, so don't add the two.
- **In a script, open the four tables as `utf-8-sig`** in Python. They start with a byte order mark, so
  that Excel shows accented names. Plain `utf-8` leaves the mark on the first column's name, and
  `row["date"]` is then not found. `utf-8-sig` also reads a table with no mark. `summary.json` has none.
- **Long numbers are rounded** to 12 significant digits.
- A cell that starts with `=`, `+`, `-`, `@`, a tab, a carriage return or a line feed, and is not a number, gets a
  leading `'`, so a spreadsheet does not run it.

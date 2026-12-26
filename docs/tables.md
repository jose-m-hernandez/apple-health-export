# The tables

A run writes six files.

| File | One row per | Columns |
|---|---|---|
| `daily.csv` | day, type, source, unit and device, for numbers | date, type, source, unit, count, sum, min, max, average, device |
| `categories.csv` | day, type, source, value and device, for things like sleep and stand hours | date, type, source, value, count, minutes, device |
| `workouts.csv` | workout | start, end, activity_type, source, duration, duration_unit, device |
| `types.csv` | record type | type, records, first_date, last_date |
| `activity.csv` | activity summary, which Apple writes for a day | date, active_energy, active_energy_goal, active_energy_unit, move_time, move_time_goal, exercise_time, exercise_time_goal, stand_hours, stand_hours_goal |
| `summary.json` | the whole run | see [Check a run](checking.md) |

**The format version.** `summary.json` holds `format_version`, which is 1. It goes up whenever a file or
a column is added, renamed, removed or changes meaning. `preview` reads only the version it was made
for.

The start of `daily.csv` from the invented three-record example used in the README's [Try it](../README.md#try-it-on-invented-data):

    date,type,source,unit,count,sum,min,max,average,device
    1901-01-01,HKQuantityTypeIdentifierStepCount,FAKE Phone of Testy McFixture,count,1,111,111,111,111,

## How to read the numbers

- **Which table a record goes to.** A named state, such as a sleep stage, goes to `categories.csv`. A
  record that is not a category and carries a unit goes to `daily.csv` with that unit, even when its
  name does not begin `HKQuantity`.
- **`activity.csv` is Apple's own summary of a day.** `date` is the calendar date as the export writes
  it, with no time zone conversion. Rows are sorted by date, and a date given twice appears twice. A
  figure the export does not give is a blank cell. It has no source or device.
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
  no model given, can't be told apart and are added together. The model's text ends where `software`,
  `firmware`, `localIdentifier`, `UDIDeviceIdentifier` or `creation date` begins, so a name that holds
  `:` or a comma is kept whole.
- **Sleep rows overlap.** Time in bed can cover the time asleep, so don't add the two.
- **Each piece of sleep is on the day it began,** so a night that crosses midnight can sit on two days.
  The Health app is reported to show a night under the day it ends.
- **In a script, open the five tables as `utf-8-sig`** in Python. They start with a byte order mark, so
  that Excel shows accented names. Plain `utf-8` leaves the mark on the first column's name, and
  `row["date"]` is then not found. `utf-8-sig` also reads a table with no mark. `summary.json` has none.
- **Long numbers are rounded** to 12 significant digits.
- A cell that starts with `=`, `+`, `-`, `@`, a tab, a carriage return or a line feed, and is not a number, gets a
  leading `'`, so a spreadsheet does not run it.

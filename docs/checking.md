# Check a run

Nothing is meant to go missing without a trace. Look at `summary.json` before you trust a table (an AI agent asks first):

| Field | What it tells you |
|---|---|
| `format_version` | the version of the files the run wrote: see [the tables](tables.md) |
| `export_date`, `time_zone`, `utc_offsets_written` | when it was exported, the zone you gave, and the offsets in the file |
| `records_read`, `workouts_read` | every record and workout in the file, skipped ones included |
| `records_skipped`, `workouts_skipped` | how many were skipped, by reason |
| `activity_days_read`, `activity_days_skipped` | every activity summary at the top level, skipped ones included, and how many were skipped, by reason |
| `records_skipped_by_type`, `workouts_skipped_by_type` | the same, for each type |
| `records_repeated` | records that repeat another one exactly (the creation date and app version are not compared), by type |
| `not_counted` | everything else in the file, by name and how many |

## Reasons for a skip

- **bad value, no value, bad date, no type:** the record can't be used. A number must be a plain one,
  such as `72`, `-2.5` or `1.2e+3`, no larger than 1e15 either side of zero. `1_000`, a space, digits
  from another script and `inf` are bad values. A date is bad if its end is before its start. An
  activity summary is skipped as a whole: for a `bad date` if `dateComponents` is missing or is not a
  real `YYYY-MM-DD` date, and for a `bad value` if a number in it is not a plain one.
- **repeated inside a correlation, repeated inside a workout:** expected. Apple writes such a record,
  a blood pressure pair say, a second time on its own, and that one is counted.
- **the same, "with no copy at the top level":** the other one was not found, so this reading is in
  no table. Worth a look.
- **inside another element, or not named exactly `Record` or `Workout`:** not Apple's usual layout.

**Repeated records** are in the totals, every copy. The run warns you, because the total may be too
high.

## Not read

These are listed in `not_counted` when the export has them:

- a workout's distance, energy, heart rate zones, events and route
- anything in an activity summary that has no column in `activity.csv`
- metadata, and the single beats behind heart rate variability
- clinical records, audiograms and vision prescriptions
- your profile (birth date and so on)

ECG and route files sit beside the XML file in the zip, and are not opened or listed.

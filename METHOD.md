# Method: how the export is read, and how the data is kept

For anyone, person or agent, who picks this up. The first half says how the parser reads an export
and why. The second says how data and ledgers are structured here, and where each rule comes from.

To use the tool, start with [README.md](README.md). To guide someone through it, follow
[the skill](skills/apple-health-export/SKILL.md).

## Part 1. How the export is read

### The aim

A number in a table is right, or its absence is on record. Where the parser can't tell, it stops or
counts what it left out. It never guesses.

### The path of a record

1. **Open.** The XML is read straight from the zip and never unpacked to disk. It is found by its
   folder, because an iPhone names the file in its own language.
2. **Refuse a file that could hide a number.** An XML entity, an outside DTD or a default value in the
   DTD can change or drop a value with no error. The check runs before the parser sees each chunk.
3. **Stream.** One element is held at a time, and only running totals are kept, because an export can
   be gigabytes.
4. **Place it on a day.** By two accounts, an iPhone writes every date in its UTC offset at the moment
   of export, so January's records in a July export are an hour out. Each moment is put back on the
   calendar of the zone given with `--time-zone`. A record counts, whole, on the day it starts, so a
   night that crosses midnight can sit on two days. The Health app is reported to show a night under
   the day it ends. An activity summary names a date and no time, and is kept as written.
5. **Sort it into a table.** A number goes to `daily.csv`, and a named state, such as a sleep stage,
   to `categories.csv`. Workouts and activity summaries keep one row each.
6. **Keep apart what differs.** Rows are split by source, unit and device model. A phone and a watch
   both count steps, so adding them would count some twice.
7. **Count what is left.** Every skip has a type and a reason, and every element that is not read is
   listed by name.
8. **Write all six files or none.** `summary.json` is last, so a folder without it is from a run that
   was cut off.

### The sum that must balance

    records_read = the records column of types.csv + everything in records_skipped

`preview` checks this, and the same for workouts and activity summaries, and refuses files that don't balance. It shows that
no record was lost on the way. It doesn't show that the parser understood Apple's format.

### What the preview does

[`preview`](docs/example-preview.md) is made from the six files alone, so it can hold nothing they
don't. It shows no figure from `activity.csv`. Each figure comes from one source: the one with the most days in the last stretch or, on a
day it has nothing, the next one, marked with its number. So a watch replaced or a unit changed in
the week leaves no false gap, and "none" means that no source has a reading. Sources are never added
together, and every other one is named, those with nothing in the days shown apart from the rest. Steps, distance and active energy show the day's sum, and heart
rate, blood oxygen and weight the average, because Apple's documentation calls the first
[cumulative](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/stepcount)
and the others
[discrete](https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/heartrate).
Sleep is shown by stage. Every other type is only named, with a count and dates for the ten biggest.

### What is known about Apple's format, and what is not

Everything here was built and tested on invented data. On 2026-12-25 José's side reported, in
[pull request 2](https://github.com/jose-m-hernandez/apple-health-export/pull/2), that one real export
had been read with nothing skipped. That was before `activity.csv` was added. No comparison with the
Health app is on record. What is still open:

| Point | How sure | What settles it |
|---|---|---|
| Percent values run from 0 to 1 | [Apple documents it](https://developer.apple.com/documentation/healthkit/hkunit/percent()) for its programming interface, not for the export file. `preview` converts nothing above 1 | a blood oxygen row in a real `daily.csv` |
| How the Health app's daily total relates to each source's | a guess: near the largest or above it, and not above the sum | one day compared, with two sources |
| Sleep stages overlap time in bed, and not each other | [Apple documents it](https://developer.apple.com/documentation/healthkit/hkcategoryvaluesleepanalysis) for one set of samples in its programming interface | two devices at once can still overlap |
| All dates share one UTC offset | two separate accounts of real exports; Apple doesn't document it | `utc_offsets_written` has one entry |
| A record in a correlation or workout is also written on its own | a published copy of Apple's version 17 DTD says so | no skip reason ends "with no copy at the top level" |
| Whether an exact repeat is an error | unknown. The one real export held a few. They are counted and reported | a repeat looked up in the Health app |
| Whether a category record can have no value | the DTD allows it; published samples all have one | "no value" in `records_skipped` |
| The exact shape of the broken exports from iOS 16 | unknown. The test uses an invented one | one such file |
| The names of the two move-time figures in an activity summary, `appleMoveTime` and `appleMoveTimeGoal` | they follow Apple's programming interface and have not been seen in an export. The other names in `activity.csv` were seen in a public sample export | one export that has them. A wrong name shows in `not_counted`, "of an ActivitySummary" |

When a real run settles a row, change it here, in the README and in the skill together, and in the pages under `docs/`.

## Part 2. How data and ledgers are structured

### Rules José has already set

Each was found written down. The ones from
[career-track-record](https://github.com/jose-m-hernandez/career-track-record) ("CTR") were written
for career records, and this is how they apply here.

| Rule | Where it is stated | Here |
|---|---|---|
| Never overwrite. A correction is a new row that points at the old one and says why | CTR `METHOD.md`, rule 1; `docs/record-model.md`, "Append-only with corrections" | A run never replaces a file |
| Don't force one answer when sources disagree | CTR `METHOD.md`, rule 2 | Sources, units and devices keep their own rows |
| Point every claim to its source | CTR `METHOD.md`, rule 5 | A row in `daily.csv`, `categories.csv` or `workouts.csv` names its source, and its device where the export does. A figure you quote names its day, source and unit |
| Keep two clocks: what is true now, and what the record said on a date | CTR `METHOD.md`, rule 4 | One folder a run, so an earlier answer can be looked up |
| Test before you trust, with a case that must be caught | CTR `METHOD.md`, rule 6 | Invented exports with planted faults |
| The person's originals are kept and never changed | CTR `docs/specs/storage.md`, section 2 | The zip is only read |
| Tables are CSV with a header, one row a line, and no cell a spreadsheet would run | CTR `docs/specs/storage.md`, section 4 | The five tables, with the differences below |
| A missing feed is never a zero, and a refusal never shows a guess | [career-desk](https://github.com/jose-m-hernandez/career-desk) `README.md` | A gap in the preview says "none" |
| Invented data only, with obviously fake names and values | `AGENTS.md` here | Fixtures, examples and tests |
| Standard library only, one command, and the caller gives every path | `docs/developing.md` here, "Rules for the parser" | `preview` is part of the same command |
| A skill has one source file, linked into each agent's folder | [family-law-toolkit](https://github.com/jose-m-hernandez/family-law-toolkit) `docs/decisions/2026-11-19-the-calculator-skill-has-one-source-file.md` | `skills/`, linked from `.claude/` and `.codex/` |

The tables also start with a byte order mark, as CTR's do, so that Excel shows accented names. A script
should open them as `utf-8-sig`. José chose this on 2026-12-25.

**Two of CTR's rules are left out for now,** decided the same day:

- CTR guards a cell that starts with apostrophes and then `=`, so it always reads back exactly. Here,
  a source named `'=x` is written as it is, and `preview` shows it as `=x`. A source named `=x` is then
  written the same way, so where there are two rows for one day, and for sleep one stage, `preview`
  keeps them apart, as two sources.
- CTR grades every source (rule 3). Nothing here is graded.

### The shape of a ledger

A ledger is a table that only grows: what was done or said, when, by whom and on what evidence. CTR's
signed spec, `docs/specs/decision-trail.md`, sets this shape for its trail:

- **Columns:** `id`, `when`, `actor`, `kind`, `what`, `why`, `evidence`, `sha256`, `from`, `to`,
  `refs`, `corrects`, `confirmed`.
- **Rows are only added,** at the end. None is changed or removed, and an id is never used again.
- **A correction** is a new row whose `corrects` names the earlier one.
- **`when`** is UTC to the second. That is the clock for the ledger. A health day stays the person's
  own calendar day, so don't mix the two.
- **`evidence`** is a file and `sha256` its fingerprint, so a later reader can tell if it changed.
- **Someone's own words** wait as `pending-confirm` until that person confirms them.
- **A damaged line is refused,** never skipped.

### Where a person's health data goes

José settled both of these on 2026-12-25.

**One folder for a person's health data,** outside any repository. It follows CTR's layout, with
`sources/` for originals and a dated folder for each piece of work. The skill uses it:

```text
health-data/
    try/                  the trial on invented data
    sources/              each export zip, as it came, never changed
    runs/2026-12-25-01/   the six files and preview.md from one run
    built/                images, dashboards and apps made from a run
    ledger.csv            once there is something to record
```

**One ledger beside the runs,** in the shape above, for what the tables can't hold: which export a run
came from, and what the person says about a day. The format is settled. **Nothing writes it, and nothing
should be built to, until there is something to record.** An invented example, with the empty columns
left out:

```text
id,when,actor,kind,what,why,evidence,corrects,confirmed
T0001,1901-03-12T17:00:00Z,agent,source,"Ran the parser, America/Los_Angeles",,runs/1901-03-12-01/summary.json,,yes
T0002,1901-03-12T17:05:00Z,person,fact-given,"1901-03-08: the watch was off all day",,,,yes
T0003,1901-03-13T09:00:00Z,person,correction,"1901-03-08: the watch was off until noon",I misremembered,,T0002,yes
```

A note about a day goes in the ledger and never into `daily.csv`, which must stay exactly what the
export gave. A page that shows both reads both.

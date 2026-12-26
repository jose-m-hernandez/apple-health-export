# apple-health-export

Turns the export from your iPhone's Health app into a few small tables: totals per day, sleep and other categories,
workouts, daily activity, and a list of what the export holds. It is for anyone who wants to read, chart or build on
their own health data, alone or with an AI agent. It is not medical advice.

## Your data, your choice

The parser runs on your own computer and sends nothing anywhere. Once your data is extracted, it is
in your hands, and your agent's if you use one. **Sending any of it to an AI model for analysis is
your choice**, and you can use the tables and the preview without one. An agent or chat app that
reads a file sends what it reads to its model's provider, so decide before it reads.

```mermaid
flowchart TD
    phone["iPhone Health app"] -->|Export All Health Data| zip["export.zip<br/>private health data"]
    zip --> parser["parser, on your computer"]
    parser --> tables["5 tables (CSV) and summary.json"]
    tables --> preview["preview.md<br/>a short summary"]
    tables --> you["You: read, chart, build"]
    preview --> you
    tables -.->|your choice| agent["AI agent or chat app<br/>what it reads goes to its provider"]
    preview -.->|your choice| agent
    zip -.->|your choice: the whole export| agent
```

## Before you export

The export holds everything in your Health app, with your birth date and, where you have them,
workout routes, ECGs and clinical records. **Choose where it will go before you move it.** A cloud
drive or a synced folder puts a copy of all your health data with that company. Never put a real export, or anything made
from it, in this repository's folder.

## Try it on invented data

You need Python 3.9 or later, git, and macOS or Linux. There are no packages to install.

    git clone https://github.com/jose-m-hernandez/apple-health-export
    cd apple-health-export
    python3 -m health_export tests/fixtures/invented-export.xml --out ~/health-try --time-zone UTC
    python3 -m health_export preview ~/health-try --out ~/health-try/preview.md

The parser prints this line, and then `~/health-try` holds the tables and the preview:

    wrote 6 files to /Users/you/health-try: 3 records read, 0 skipped; 0 workouts read, 0 skipped; 0 activity summaries read, 0 skipped

Nothing is overwritten, so to run it again, use a new folder.

## Use it on your own export

- **With an AI agent** that can run commands on your computer: open it in this folder and ask it to
  follow [the skill](skills/apple-health-export/SKILL.md). The skill tells it to ask before it reads
  your data. [The agent's page](docs/agent-getting-started.md) has the setup, the rules for private
  data and the shape of every file.
- **By hand:** [export from the iPhone](docs/export-from-iphone.md), then
  [run the parser](docs/run.md).

## What has not been tested

- It was written from the export format and tested on invented data. One real export is reported to
  have been read, on 2026-12-25, with nothing skipped. That was before `activity.csv` was added.
- No comparison with the Health app is on record.
- The tables have not been tried in Excel.
- The iPhone steps come from published guides and have not been checked on a phone.
- It has not been run on Windows; there, use WSL.

## More

| Page | What is in it |
|---|---|
| [The tables](docs/tables.md) | each file, its columns, and how to read the numbers |
| [The preview](docs/the-preview.md) | what it shows; [an example from invented data](docs/example-preview.md) |
| [Check a run](docs/checking.md) | what was skipped or not read |
| [When it stops](docs/when-it-stops.md) | each message and what to do |
| [Days and time zones](docs/days-and-time-zones.md) | why it asks for `--time-zone` |
| [Method](METHOD.md) | how the data is read and structured, and why |
| [Working on the parser](docs/developing.md) | its rules and its tests |

## License

MIT. See `LICENSE`.

# apple-health-export

Parses an Apple Health export, made by the owner on their phone, into summaries for the Medical
domain.

## Status

There is no parser here yet. The code arrives after the data owner says yes. Until then this
repository holds its rules, its ignore list, and one invented fixture with a test that reads it.

## How it stays modular

- One command-line entry point.
- Python, standard library only.
- No import from any harness repository.
- The caller passes the input path and the output path; the tool assumes neither.
- Nothing is sent anywhere.

## Data

No real health data is kept here. See `AGENTS.md`. The file in `tests/fixtures/` is made up.

## Test

    python3 -B -m unittest discover -s tests

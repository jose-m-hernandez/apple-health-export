# Working on the parser

## Rules for the parser (so it stays modular)

- One command-line entry point. `preview` is part of it.
- Python, standard library only.
- No import from any harness repository.
- The caller passes the input path, the output path and the time zone; the tool assumes none of them.
- It sends nothing anywhere.

## Data

Never put a real export or a summary in this folder, not even to try it. See [AGENTS.md](../AGENTS.md).
The file in `tests/fixtures/` is invented, and so is the export that `tests/invented_export.py` writes.

## Test

From the folder of this code:

    python3 -B -m unittest discover -s tests

## Checked so far

A published copy of Apple's version 17 DTD is accepted. [Method](../METHOD.md) lists what is known
about Apple's format and what is not.

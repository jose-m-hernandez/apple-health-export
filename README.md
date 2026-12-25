# apple-health-export

Will turn an Apple Health export from your iPhone into summaries for the Medical domain. No parser
here yet.

## Status

The parser still lives with Medical. It moves here only if the Medical side agrees. Until then this
repository holds its rules, its ignore list, and one invented export with a test that reads it.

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

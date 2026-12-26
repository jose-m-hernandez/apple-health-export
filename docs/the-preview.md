# The preview

`preview` reads the five files and nothing else, and writes one Markdown file: what to know before you
rely on it, whether anything is missing, what kinds of record there are, the last seven days of the
everyday ones, sleep and the latest workouts.
[Here is one made from invented data](example-preview.md).

- Each figure comes from one source, the one with the most of those days. Where that has nothing, the
  next one is used, and its figure is marked `(2)` and so on, with the name below. Sources are never
  added together, and the ones not shown are named. Two names that differ only by a leading apostrophe can hide one of them.
- A day says `none` only when no source has a reading.
- It shows `%` values as percentages, unless one is above 1, and rounds the numbers.
- A name from the export that could act as Markdown is shown as `code`, and unseen characters in it
  are left out.
- It stops if the files don't add up to what `summary.json` says was read, because then they are not
  from one run.
- It holds your figures, the names of your sources, which can hold your name, and the kinds of record in the export, so look before you share it.

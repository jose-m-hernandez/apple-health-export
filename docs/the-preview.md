# The preview

`preview` reads the six files and nothing else, and writes one Markdown file: what to know before you
rely on it, whether anything is missing, what kinds of record there are, the last seven days of the
everyday ones, sleep and the latest workouts.
[Here is one made from invented data](example-preview.md).

- Each figure comes from one source, the one with the most of those days. Where that has nothing, the
  next one is used, and its figure is marked `(2)` and so on, with the name below. Sources are never
  added together. The others with a reading in those days are named as not shown, and those with
  nothing in them are named apart.
- Two sources named `=x` and `'=x` are written alike in the tables. So are other names that differ
  only by a leading apostrophe, where what follows it starts with `=`, `+`, `-`, `@`, a tab or a line
  break and is not a number. With the same device and unit: where both have a row for one day, and for
  sleep the same stage, they are two sources under one name, and where only one has, the table can't
  say which it was, so it counts with the first.
- A day says `none` only when no source has a reading.
- It shows no figure from `activity.csv`. It only checks that its rows and the skipped summaries add
  up.
- Each piece of sleep is on the day it began. The Health app is reported to show a night under the day
  it ends, so compare with that in mind.
- It shows `%` values as percentages, unless one is above 1, and rounds the numbers.
- A name from the export that could act as Markdown is shown as `code`, and unseen characters in it
  are left out.
- It stops if the files don't add up to what `summary.json` says was read, because then they are not
  from one run.
- It holds your figures, the names of your sources, which can hold your name, and the kinds of record in the export, so look before you share it.

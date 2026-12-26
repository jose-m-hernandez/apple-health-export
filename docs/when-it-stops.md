# When it stops

It writes nothing unless it can write all six files. They are readable only by you. `summary.json`
is written last, so a folder without it is from a run that was cut off.

| Message | What to do |
|---|---|
| `that is a folder` | give the zip, or the XML file in the folder |
| `No such file or directory` | check the path and the zip's real name |
| `not overwriting` | give a new folder to `--out`, or a new file for `preview` |
| `the output folder is a file` | give another name to `--out` |
| `stopped before it finished` | run it again |
| `one piece of the file is too large to read`, `the export cannot be read` | the file is damaged, or not like any this tool knows. Send it from the iPhone again, and report it, without the file, if that doesn't help |
| `the output folder is inside this repository`, `the output file is inside this repository` | give one somewhere else, so no health data is committed |
| `add --time-zone` | add it with the name of your zone, such as `--time-zone America/New_York` |
| `no such time zone` | use a name such as `America/New_York` |
| `the same attribute twice`, `the DTD at the top of the file is broken` | some iOS 16 versions wrote exports like this: update the iPhone and export again |
| `the zip holds no export.xml`, `not a Health export` | that is another file, or the clinical copy that ends in `_cda.xml`: give the zip from the Health app |
| `the file is not well-formed XML` | the file is cut off or was changed: send it from the iPhone again |
| `the zip is damaged` | send it from the iPhone again |
| `the zip holds more than one export` | give the XML file you want |
| `all ... were skipped`, `no record and no workout` | nothing could be used; any reason is in the message |
| `no summary.json there` | give `preview` the folder that a finished run wrote |
| `an earlier or a later version of the tool wrote that run` | run the parser again into a new folder, then give `preview` that one |
| `not from one run`, `not a table this tool wrote`, `the summaries cannot be read`, `has a row with the wrong number of cells` | the files were changed or mixed: run the parser again into a new folder |

It also refuses an export that could hide or change a number:

- a top element other than `HealthData`, or one in an XML namespace
- an XML entity
- a DTD that relies on something outside the file (an outside DTD, or a `%name;` reference), because
  a reference could then vanish from a value without an error. A file that declares
  `standalone="yes"` is read, and a reference it cannot resolve is an error
- a DTD that gives a default, even an empty one, to `type`, `value`, `unit`, `sourceName`,
  `startDate`, `endDate`, `duration`, `durationUnit`, `workoutActivityType`, or an attribute of an
  activity summary that has a column in `activity.csv`, such as `dateComponents`

Exit codes: 0 done, 1 refused or unreadable, 2 wrong usage.

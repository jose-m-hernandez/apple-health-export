# Days and time zones

By two separate accounts of real exports, an iPhone writes every date in its own UTC offset at the
moment of export. Apple doesn't document it. An export made in July writes January's records with
July's offset, an hour out, so whatever happened after 23:00 in January is written as the next day. An
export made while travelling is further out.

So the tool asks for `--time-zone` on every run, and stops without it. Each moment is put back on the
calendar of that place, clock changes included. The same history then gives the same days whenever it
was exported. Workout times are shown in that zone too.

- It is one zone for the whole export. Days spent elsewhere are still counted by the zone you give.
- `utc_offsets_written` in `summary.json` lists the offsets the export was written in.
- A record that crosses midnight counts, whole, on the day it starts. That includes sleep, and the
  Health app is reported to show a night under the day it ends.
- An activity summary names a date and no time, so `activity.csv` keeps it as written.

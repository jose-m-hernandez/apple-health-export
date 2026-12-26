"""A short Markdown preview of the files a run wrote. Nothing here writes a file or reads an export."""

import csv
import json
import os
import re
import unicodedata
from collections import Counter
from datetime import date, datetime

from .reader import FORMAT_VERSION, WHEN, Refused, time_zone

DAYS = 7
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
# The everyday types shown, and the column to read for each. HealthKit's own pages call the first
# three cumulative, so a day is their sum, and the rest discrete, so a day is their average.
MEASURES = (("HKQuantityTypeIdentifierStepCount", "Steps", "sum"),
            ("HKQuantityTypeIdentifierDistanceWalkingRunning", "Walking and running", "sum"),
            ("HKQuantityTypeIdentifierActiveEnergyBurned", "Active energy", "sum"),
            ("HKQuantityTypeIdentifierHeartRate", "Heart rate", "average"),
            ("HKQuantityTypeIdentifierRestingHeartRate", "Resting heart rate", "average"),
            ("HKQuantityTypeIdentifierOxygenSaturation", "Blood oxygen", "average"),
            ("HKQuantityTypeIdentifierBodyMass", "Weight", "average"))
SLEEP_ORDER = ("InBed", "AsleepCore", "AsleepDeep", "AsleepREM", "AsleepUnspecified", "Asleep", "Awake")
NEEDED = {"daily.csv": ("date", "type", "source", "unit", "sum", "average", "device"),
          "categories.csv": ("date", "type", "source", "value", "minutes", "device"),
          "workouts.csv": ("start", "activity_type", "source", "duration", "duration_unit"),
          "types.csv": ("type", "records", "first_date", "last_date"),
          "activity.csv": ("date",)}  # no figure of it is shown: its rows are only counted
PREFIX = re.compile(r"HK(QuantityTypeIdentifier|CategoryTypeIdentifier|CategoryValueSleepAnalysis"
                    r"|WorkoutActivityType|DataTypeIdentifier|DataType)")
# What is not read, in words a person knows. Anything else goes by the name the export gives it.
NOT_READ = {"Me": "your profile", "ActivitySummary": "activity rings",
            "WorkoutStatistics": "distance, energy and the like of a workout",
            "WorkoutEvent": "pauses and laps of a workout", "WorkoutRoute": "workout routes",
            "MetadataEntry": "details an app attached",
            "Correlation": "groups such as a blood pressure pair"}
NO_CHECK = "There is no full day of steps here to compare with the Health app. Compare another figure."
# Said wherever the preview asks for a comparison or shows sleep, or a right night looks wrong.
APP_NIGHT = "The Health app is reported to show a night under the day it ends."
NIGHT = "Here each piece of sleep is on the day it began. " + APP_NIGHT
UNSEEN = ("Cc", "Cf", "Cs", "Cn")
GUARDED = re.compile(r"'[=+\-@\t\r\n]")


def text(value, limit=60):
    """Words from the export, made safe to show: they can hold no Markdown, HTML, link or new line.

    A name with anything but letters, digits and plain punctuation goes in a code span, which reads
    the same as plain text and lets nothing in it act.
    """
    value = str(value)
    if GUARDED.match(value):  # the writer puts one ' in front of a cell that a spreadsheet would run
        value = value[1:]
    given = " ".join(value.split())
    # Unseen characters go: one of them, U+202E, shows the rest of a line backwards.
    value = "".join(letter for letter in given if unicodedata.category(letter) not in UNSEEN).strip()
    if given and not value:
        return "(a name with nothing to see)"
    if len(value) > limit:
        value = value[:limit - 3] + "..."
    if any(unicodedata.bidirectional(letter) in ("R", "AL", "AN") for letter in value):
        value = "\u2068%s\u2069" % value  # a right-to-left name moves nothing beside it
    if re.search(r"[^\w \-',’()/%·.\u2068\u2069:]|_|(?<!\d):|:(?!\d)|\.(?=\S)(?!\.)", value):
        return "`%s`" % value.replace("`", "'").replace("|", "¦")
    return value


def plain(name):
    """HKQuantityTypeIdentifierStepCount as "Step Count"."""
    return text(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", PREFIX.sub("", name, count=1)) or name)


def shown(value, unit=""):
    if unit == "%":  # Apple's percent runs from 0 to 1. A larger one is not converted on a guess.
        return shown(value * 100) + "%" if abs(value) <= 1 else shown(value) + " as written"
    return format(value, ",.0f") if abs(value) >= 100 else format(value, ".3g")


def many(count, one, more):
    return "%s %s" % (format(count, ","), one if count == 1 else more)


def some(names):
    return ", ".join(names[:5]) + (" and %d more" % (len(names) - 5) if len(names) > 5 else "")


def length(minutes):
    whole = round(minutes)
    return "%d h %02d min" % divmod(whole, 60) if whole >= 60 else "%s min" % shown(minutes)


def rows(folder, name):
    # utf-8-sig reads a table with the byte order mark, and one saved again without it.
    with open(os.path.join(folder, name), encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if not set(NEEDED[name]) <= set(reader.fieldnames or ()):
            raise Refused("%s is not a table this tool wrote" % name)
        for row in reader:
            if None in row or None in row.values():
                raise Refused("%s has a row with the wrong number of cells" % name)
            yield row  # as written: text() takes off the writer's quote, so no two names become one


def table(head, body):
    lines = ["| %s |" % " | ".join(cells) for cells in (head, ["---"] * len(head), *body)]
    return "\n".join(lines)


def ranked(groups, window):
    """The sources, first the one with the most days in the window, then the most days of all."""
    return sorted(groups, key=lambda key: (-len(groups[key].keys() & window), -len(groups[key]), key))


def fill(groups, order, window, show):
    """One cell a day, each from one source: the first in the order that has the day.

    Sources are never added together, because a phone and a watch count the same steps. But a day
    says "none" only when no source has it: a watch may be replaced, or a unit changed, in the week.
    """
    cells, used = [], set()
    for day in window:
        key = next((key for key in order if day in groups.get(key, ())), None)
        if key is None:
            cells.append("none")
            continue
        used.add(key)
        place = order.index(key)
        cells.append(show(groups[key][day], key) + (" (%d)" % (place + 1) if place else ""))
    return cells, used


def named(source, device):
    source = text(source) or "a source with no name"
    return "%s (%s)" % (source, text(device)) if device else source


def days_of(groups, key, taken):
    """The days of the source a row belongs to. The tables write two names alike in one case
    ('=x and =x), so a second row for what is already held is another source, not a newer figure.
    """
    number = 0
    while taken(groups.get((*key, number), {})):
        number += 1
    return groups.setdefault((*key, number), {})


def sources(order, used, here, unit_of=None):
    """Where the cells come from, and every other source by name, so that an odd name is seen.

    here holds the sources with a reading in the days shown. The others are named apart, because
    "not shown" would say that they have something there.
    """
    def told(key):  # a key ends in the device, then the number days_of() gave it
        unit = unit_of(key) if unit_of else ""
        return named(key[0], key[-2]) + (", in %s" % unit if unit else "")
    words = told(order[0])
    others = ["(%d) %s" % (place, told(key)) for place, key in enumerate(order[1:], 2) if key in used]
    if others:
        words += ". Where that has nothing: " + "; ".join(others)
    unused = [told(key) for key in order[1:] if key not in used and key in here]
    if unused:
        words += ". Also there, not shown: " + "; ".join(unused)
    idle = [told(key) for key in order[1:] if key not in here]
    if idle:
        words += ". With nothing in these days: " + "; ".join(idle)
    return words + (". They are never added together." if len(order) > 1 else ".")


def day_of_export(export_date, zone):
    """The day the export was made, in the zone the days follow, or None if the export gives none."""
    try:
        return datetime.strptime(export_date or "", WHEN).astimezone(zone).date().isoformat()
    except (ValueError, OverflowError):
        return None


def last_likely(dates):
    """In place of a day of export: the last day there is, but not one that is still to come."""
    today = datetime.now().date().isoformat()
    return max([day for day in dates if day <= today] or dates)


def last_days(dates, exported):
    """The last days with data, ending before the day of the export where there is an earlier one."""
    end = date.fromisoformat(max([day for day in dates if day < exported] or dates))
    first = max(end.toordinal() - DAYS + 1, date.fromisoformat(min(dates)).toordinal())
    return [date.fromordinal(day).isoformat() for day in range(first, end.toordinal() + 1)]


def accounted(summary, counted, workouts, activity):
    """The sentences that say what was read, skipped and not read. Refuses files that disagree."""
    lines = []
    for name, found in (("records", counted), ("workouts", workouts)):
        read, skipped = summary[name + "_read"], summary[name + "_skipped"]
        if read != found + sum(skipped.values()):
            raise Refused("summary.json and the tables count different %s, so they are not from "
                          "one run" % name)
        line = "%s read: %s = %s in the tables + %s skipped" % (
            name.title(), *(format(count, ",") for count in (read, found, sum(skipped.values()))))
        by_type = summary[name + "_skipped_by_type"]
        reasons = "; ".join("%s, %s (%s)" % (text(why), format(count, ","), some([
            plain(kind) for kind in sorted(by_type) if why in by_type[kind]]))
            for why, count in sorted(skipped.items()))
        lines.append(line + (": %s." % reasons if skipped else "."))
    read, skipped = summary["activity_days_read"], summary["activity_days_skipped"]
    if read != activity + sum(skipped.values()):
        raise Refused("summary.json and the tables count different activity summaries, so they are "
                      "not from one run")
    line = "Activity summaries read: %s = %s in the tables + %s skipped" % tuple(
        format(count, ",") for count in (read, activity, sum(skipped.values())))
    reasons = "; ".join("%s, %s" % (text(why), format(count, ","))
                        for why, count in sorted(skipped.items()))
    lines.append(line + (": %s." % reasons if skipped else "."))
    alone = sum(count for why, count in summary["records_skipped"].items() if "no copy" in why)
    if alone:
        lines.append("**Readings with no copy where one was expected: %s.** They are in no table."
                     % format(alone, ","))
    repeats = sum(summary["records_repeated"].values())
    if repeats:
        kinds = sorted(summary["records_repeated"])
        lines.append("**%s.** Every copy is in the totals, so these may be too high: %s." % (
            many(repeats, "record repeats another one exactly", "records repeat another one exactly"),
            some([plain(kind) for kind in kinds])))
    if len(summary["utc_offsets_written"]) > 1:
        lines.append("**The export was written in %d UTC offsets.** One was expected, so check a "
                     "few days against the Health app. %s"
                     % (len(summary["utc_offsets_written"]), NIGHT))
    not_read = Counter(summary["not_counted"])
    if not_read:
        lines.append("In the export but not read: %s." % some([
            "%s (%s)" % (NOT_READ.get(name) or text(name), format(count, ","))
            for name, count in sorted(not_read.items(), key=lambda pair: (-pair[1], pair[0]))]))
    return lines


def build(folder):
    """The preview of the files in folder, as Markdown."""
    if not os.path.exists(os.path.join(folder, "summary.json")):
        raise Refused("no summary.json there: give the folder a finished run wrote")
    with open(os.path.join(folder, "summary.json"), encoding="utf-8") as handle:
        summary = json.load(handle)
    # Before any table is opened: a run of another version may lack one, or mean something else.
    if summary.get("format_version") != FORMAT_VERSION:
        raise Refused("an earlier or a later version of the tool wrote that run: run the parser "
                      "again, into a new folder")
    exported = day_of_export(summary["export_date"], time_zone(summary["time_zone"]))
    csv.field_size_limit(2 ** 31 - 1)  # the parser takes a name of any length
    kinds = [(row["type"], int(row["records"]), row["first_date"], row["last_date"])
             for row in rows(folder, "types.csv")]
    workouts = list(rows(folder, "workouts.csv"))
    activity = sum(1 for _ in rows(folder, "activity.csv"))
    checks = accounted(summary, sum(kind[1] for kind in kinds), len(workouts), activity)

    # type -> (source, unit, device, number) -> date -> value
    daily = {kind: {} for kind, _, _ in MEASURES}
    column = {kind: name for kind, _, name in MEASURES}
    for row in rows(folder, "daily.csv"):
        kind = row["type"]
        if kind in daily:
            days = days_of(daily[kind], (row["source"], row["unit"], row["device"]),
                           lambda held: row["date"] in held)
            days[row["date"]] = float(row[column[kind]])
    sleep = {}  # (source, device, number) -> date -> value -> minutes
    for row in rows(folder, "categories.csv"):
        if row["type"] == SLEEP:
            days = days_of(sleep, (row["source"], row["device"]),
                           lambda held: row["value"] in held.get(row["date"], ()))
            days.setdefault(row["date"], {})[row["value"]] = float(row["minutes"])

    parts = ["# Preview of an Apple Health export",
             "Exported: %s. Days follow the time zone %s." % (
                 exported or
                 "the date is not given or can't be read, so the last day with data is taken as that day",
                 summary["time_zone"]),
             "This describes what the export holds. It is not medical advice, and it does not say "
             "whether a number is good or bad.",
             "## Before you rely on it", "",  # filled in once the days are known
             "## Is anything missing?", "\n".join("- " + line for line in checks),
             "## What it holds"]
    kinds.sort(key=lambda kind: (-kind[1], kind[0]))
    if not kinds:
        parts.append("No records, only workouts.")
    else:
        parts.append(table(("What", "Records", "First day", "Last day"), [
            (plain(kind), format(count, ","), text(first), text(last))
            for kind, count, first, last in kinds[:10]]))
    if len(kinds) > 10:
        parts.append("Also, in `types.csv`: %s." % ", ".join(plain(kind[0]) for kind in kinds[10:]))

    check = NO_CHECK
    dates = {day for groups in (*daily.values(), sleep) for days in groups.values() for day in days}
    if dates:
        exported = exported or last_likely(dates)
        window = last_days(dates, exported)
        parts += recent(daily, sleep, window)
        if max(dates) > exported:
            # The days shown stop before the export's, unless there is no earlier day to show. Then
            # they are the latest there are, and "not here" would be false.
            parts.append("Some records are dated after the export. They are in the tables, and not here."
                         if window[-1] < exported else
                         "Some records are dated after the export, and such days are shown here.")
        check = one_day(daily[MEASURES[0][0]], [day for day in window if day < exported])
    if workouts:
        parts += ["## Workouts", "%s in all. The latest:" % format(len(workouts), ","),
                  table(("Start", "What", "How long", "Source"), [
                      (text(row["start"][:16]).replace("&#58;", ":"), plain(row["activity_type"]),
                       ("%s %s" % (shown(float(row["duration"])), text(row["duration_unit"]))).strip()
                       if row["duration"] else "not given", named(row["source"], ""))
                      for row in workouts[:-6:-1]])]
    parts[parts.index("## Before you rely on it") + 1] = "\n".join("- " + line for line in (
        "This tool was built and tested on invented data. One real export is reported to have been "
        "read, with nothing skipped, but no comparison with the Health app is on record. Yours may "
        "hold something it misreads.", "%s %s" % (check, NIGHT),
        "Every day follows %s, days spent elsewhere included." % summary["time_zone"],
        "Numbers here are rounded. The tables have the full ones.",
        "This names your sources, which can hold a person's name. Look before you share it."))
    return "\n\n".join(parts) + "\n"


def one_day(groups, days):
    """What to compare with the Health app: the last full day with steps, as each source counted it."""
    day = max((day for found in groups.values() for day in found if day in days), default=None)
    if day is None:
        return NO_CHECK
    found = sorted(((days[day], named(source, device))
                    for (source, _, device, _), days in groups.items() if day in days), reverse=True)
    words = "Compare a day with the Health app. For steps on %s, the export has %s." % (
        day, "; ".join("%s from %s" % (shown(total), name) for total, name in found))
    if len(found) == 1:
        return words
    return words + (" How the app merges them is not confirmed. Its total is likely to be near the largest "
                    "or above it, and not above %s, which is all of them together." % shown(
                        sum(total for total, _ in found)))


def recent(daily, sleep, window):
    """The last days, one row a day. A day with no row says so: a gap is not a zero."""
    parts, inside = ["## The last days of everyday data, %s to %s" % (window[0], window[-1]),
                     "The day of the export is only part of a day, so it is left out where there is an "
                     "earlier one. A number such as (2) after a figure says that it comes from another "
                     "source or unit, named below."], set(window)
    head, columns, notes = ["Day"], [], []
    for kind, label, column in MEASURES:
        groups = daily[kind]
        if not groups:
            continue
        if not any(days.keys() & inside for days in groups.values()):
            notes.append("- %s: nothing in these days. The latest is from %s." % (
                label, max(day for days in groups.values() for day in days)))
            continue
        order = ranked(groups, inside)
        unit = order[0][1]

        def units(key):
            return "beats a minute" if key[1] == "count/min" else text(key[1]) or "no unit given"

        def show(value, key):
            other = units(key) if key[1] not in (unit, "%") else ""
            return shown(value, key[1]) + (" " + other if other else "")

        cells, used = fill(groups, order, window, show)
        head.append(label if unit in ("", "%", "count") else "%s (%s)" % (label, units(order[0])))
        columns.append(cells)
        notes.append("- %s: the day's %s from %s" % (
            label, "total" if column == "sum" else "average",
            sources(order, used, {key for key, days in groups.items() if days.keys() & inside},
                    units if len({key[1] for key in order}) > 1 else None)))
    if columns:
        parts.append(table(head, zip(window, *columns)))
    if notes:
        parts.append("\n".join(notes))
    if any(days.keys() & inside for days in sleep.values()):
        parts += nights(sleep, window)
    elif sleep:
        parts.append("Sleep: nothing in these days. The latest is from %s." % max(
            day for days in sleep.values() for day in days))
    return parts


def nights(sleep, window):
    """Sleep has a cell for each day and stage, because one device may write only the time in bed."""
    order, used, columns = ranked(sleep, set(window)), set(), []
    here = {key for key, days in sleep.items() if days.keys() & set(window)}
    places = {"HKCategoryValueSleepAnalysis" + name: place for place, name in enumerate(SLEEP_ORDER)}
    values = sorted({value for days in sleep.values() for day in window for value in days.get(day, ())},
                    key=lambda value: (places.get(value, len(places)), value))
    for value in values:
        groups = {key: {day: found[value] for day, found in days.items() if value in found}
                  for key, days in sleep.items()}
        cells, seen = fill(groups, order, window, lambda minutes, _: length(minutes))
        columns.append(cells)
        used |= seen
    return ["### Sleep, by the day each piece began",
            table(["Day", *map(plain, values)], zip(window, *columns)),
            "- From %s\n- One night is split over two days here: what began before midnight is on the "
            "first. %s\n- Don't add the cells of a day. Time in bed can cover the time asleep, and two "
            "sources can cover the same hours." % (sources(order, used, here), APP_NIGHT)]

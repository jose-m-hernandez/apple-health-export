"""A short Markdown preview of the files a run wrote. Nothing here writes a file or reads an export."""

import csv
import json
import os
import re
from collections import Counter
from datetime import date, datetime

from .reader import WHEN, Refused, time_zone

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
          "types.csv": ("type", "records", "first_date", "last_date")}
PREFIX = re.compile(r"HK(QuantityTypeIdentifier|CategoryTypeIdentifier|CategoryValueSleepAnalysis"
                    r"|WorkoutActivityType|DataTypeIdentifier|DataType)")
# What is not read, in words a person knows. Anything else goes by the name the export gives it.
NOT_READ = {"Me": "your profile", "ActivitySummary": "activity rings",
            "WorkoutStatistics": "distance, energy and the like of a workout",
            "WorkoutEvent": "pauses and laps of a workout", "WorkoutRoute": "workout routes",
            "MetadataEntry": "details an app attached",
            "Correlation": "groups such as a blood pressure pair"}
GUARDED = re.compile(r"'[=+\-@\t\r\n]")


def text(value, limit=60):
    """Words from the export, made safe to show: they can hold no Markdown, HTML, link or new line."""
    value = " ".join(str(value).split())
    if len(value) > limit:
        value = value[:limit - 3] + "..."
    # A full stop stays only at the end of a word, or "www.x.y" would turn into a link.
    return re.sub(r"[^\w \-',’()/%·.]|_|\.(?=\S)", lambda found: "&#%d;" % ord(found[0]), value)


def plain(name):
    """HKQuantityTypeIdentifierStepCount as "Step Count"."""
    return text(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", PREFIX.sub("", name, count=1)) or name)


def shown(value, unit=""):
    if unit == "%":  # Apple writes 97% as 0.97
        return shown(value * 100) + "%"
    return format(value, ",.0f") if abs(value) >= 100 else format(value, ".3g")


def many(count, one, more):
    return "%s %s" % (format(count, ","), one if count == 1 else more)


def some(names):
    return ", ".join(names[:5]) + (" and %d more" % (len(names) - 5) if len(names) > 5 else "")


def length(minutes):
    whole = round(minutes)
    return "%d h %02d min" % divmod(whole, 60) if whole >= 60 else "%s min" % shown(minutes)


def rows(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if not set(NEEDED[name]) <= set(reader.fieldnames or ()):
            raise Refused("%s is not a table this tool wrote" % name)
        for row in reader:
            if None in row or None in row.values():
                raise Refused("%s has a row with the wrong number of cells" % name)
            # The writer puts one ' in front of a cell that a spreadsheet would run.
            yield {key: cell[1:] if GUARDED.match(cell) else cell for key, cell in row.items()}


def table(head, body):
    lines = ["| %s |" % " | ".join(cells) for cells in (head, ["---"] * len(head), *body)]
    return "\n".join(lines)


def busiest(groups, window):
    """The one source to show: the most days in the window, then the most days of all.

    Sources are never added together, because a phone and a watch count the same steps.
    """
    return max(sorted(groups), key=lambda key: (len(groups[key].keys() & window), len(groups[key])))


def named(source, device):
    source = text(source) or "a source with no name"
    return "%s (%s)" % (source, text(device)) if device else source


def left_out(groups, chosen):
    """The other sources by name, so that an odd name is seen; two units of one source are two."""
    others = [", ".join(filter(None, (named(key[0], key[-1]), *map(text, key[1:-1]))))
              for key in sorted(groups) if key != chosen]
    return "" if not others else ". Left out, never added in: " + some(others)


def last_days(dates, export_date, zone):
    """The last days with data, ending before the day of the export, which is only part of a day."""
    try:
        exported = datetime.strptime(export_date or "", WHEN).astimezone(zone).date().isoformat()
    except (ValueError, OverflowError):
        exported = None
    end = date.fromisoformat(max([day for day in dates if exported and day < exported] or dates))
    first = max(end.toordinal() - DAYS + 1, date.fromisoformat(min(dates)).toordinal())
    return [date.fromordinal(day).isoformat() for day in range(first, end.toordinal() + 1)]


def accounted(summary, counted, workouts):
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
                     "few days against the Health app." % len(summary["utc_offsets_written"]))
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
    zone = time_zone(summary["time_zone"])
    kinds = [(row["type"], int(row["records"]), row["first_date"], row["last_date"])
             for row in rows(folder, "types.csv")]
    workouts = list(rows(folder, "workouts.csv"))
    checks = accounted(summary, sum(kind[1] for kind in kinds), len(workouts))

    daily = {kind: {} for kind, _, _ in MEASURES}  # type -> (source, unit, device) -> date -> value
    column = {kind: name for kind, _, name in MEASURES}
    for row in rows(folder, "daily.csv"):
        kind = row["type"]
        if kind in daily:
            days = daily[kind].setdefault((row["source"], row["unit"], row["device"]), {})
            days[row["date"]] = float(row[column[kind]])
    sleep = {}  # (source, device) -> date -> value -> minutes
    for row in rows(folder, "categories.csv"):
        if row["type"] == SLEEP:
            days = sleep.setdefault((row["source"], row["device"]), {})
            days.setdefault(row["date"], {})[row["value"]] = float(row["minutes"])

    parts = ["# Preview of an Apple Health export",
             "Exported: %s. Days follow the time zone %s." % (
                 text((summary["export_date"] or "date not given")[:10]), summary["time_zone"]),
             "This describes what the export holds. It is not medical advice, and it does not say "
             "whether a number is good or bad.",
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

    check = "Compare a day or two with the Health app."
    dates = {day for groups in (*daily.values(), sleep) for days in groups.values() for day in days}
    if dates:
        window = last_days(dates, summary["export_date"], zone)
        parts += recent(daily, sleep, window)
        check = one_day(daily[MEASURES[0][0]], window)
    if workouts:
        parts += ["## Workouts", "%s in all. The latest:" % format(len(workouts), ","),
                  table(("Start", "What", "How long", "Source"), [
                      (text(row["start"][:16]).replace("&#58;", ":"), plain(row["activity_type"]),
                       ("%s %s" % (shown(float(row["duration"])), text(row["duration_unit"]))).strip()
                       if row["duration"] else "not given", named(row["source"], ""))
                      for row in workouts[:-6:-1]])]
    parts += ["## Before you rely on it", "\n".join("- " + line for line in (
        "This tool has been tested on invented data only, so a real export may hold something it "
        "misreads.", check,
        "Every day follows %s, days spent elsewhere included." % summary["time_zone"],
        "Numbers here are rounded. The tables have the full ones."))]
    return "\n\n".join(parts) + "\n"


def one_day(groups, window):
    """What to compare with the Health app: the last day with steps, as each source counted it."""
    day = max((day for days in groups.values() for day in days if day in window), default=None)
    if day is None:
        return "Compare a day or two with the Health app."
    found = sorted(((days[day], named(source, device)) for (source, _, device), days in groups.items()
                    if day in days), reverse=True)
    told = some(["%s from %s" % (shown(total), name) for total, name in found])
    if len(found) == 1:
        return "Compare a day with the Health app. For steps on %s, the export has %s." % (day, told)
    return ("Compare a day with the Health app. For steps on %s, the export has %s. The app merges them "
            "in its own way, so expect a total near the largest or above it, and not above %s, which is "
            "all of them together." % (day, told, shown(sum(total for total, _ in found))))


def recent(daily, sleep, window):
    """The last days, one row a day. A day with no row says so: a gap is not a zero."""
    parts, inside = ["## The last days with data, %s to %s" % (window[0], window[-1]),
                     "The day of the export is left out where there is an earlier one, because it is "
                     "only part of a day."], set(window)
    head, columns, notes = ["Day"], [], []
    for kind, label, column in MEASURES:
        groups = daily[kind]
        if not any(days.keys() & inside for days in groups.values()):
            continue
        source, unit, device = chosen = busiest(groups, inside)
        unit_shown = "beats a minute" if unit == "count/min" else text(unit)
        head.append(label if unit in ("", "%", "count") else "%s (%s)" % (label, unit_shown))
        columns.append([shown(groups[chosen][day], unit) if day in groups[chosen] else "none"
                        for day in window])
        notes.append("- %s: the day's %s from %s%s." % (
            label, "total" if column == "sum" else "average", named(source, device),
            left_out(groups, chosen)))
    if columns:
        parts += [table(head, zip(window, *columns)), "\n".join(notes)]
    if any(days.keys() & inside for days in sleep.values()):
        chosen = busiest(sleep, inside)
        found = {value for day in window for value in sleep[chosen].get(day, ())}
        order = {"HKCategoryValueSleepAnalysis" + name: place for place, name in enumerate(SLEEP_ORDER)}
        found = sorted(found, key=lambda value: (order.get(value, len(order)), value))
        parts += ["### Sleep, by the day each piece began", table(
            ["Day", *map(plain, found[:8])],
            [(day, *(length(sleep[chosen][day][value]) if value in sleep[chosen].get(day, ()) else "none"
                     for value in found[:8])) for day in window]),
            "- From %s%s.\n- One night is split over two days here: what began before midnight is on "
            "the first.%s" % (named(*chosen), left_out(sleep, chosen), "\n- Time in bed covers the time asleep, "
                              "so don't add the two." if any("InBed" in value for value in found) else "")]
    return parts

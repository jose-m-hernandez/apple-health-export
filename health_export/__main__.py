"""The command line: check where the output goes, read the export, write the files.

"preview" as the first word writes a short Markdown preview of the files an earlier run wrote.
"""

import argparse
import csv
import json
import os
import re
import signal
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from xml.parsers import expat

from .preview import build
from .reader import (ACTIVITY, FORMAT_VERSION, Refused, by_reason, in_words, malformed, read,
                     refuse_an_empty_result, time_zone)

REPOSITORY = Path(__file__).resolve().parent.parent
# In the order written. summary.json is last: a folder without it is from a run that was cut off.
OUTPUTS = ("daily.csv", "categories.csv", "workouts.csv", "types.csv", "activity.csv",
           "summary.json")
NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")


def refuse_inside_the_repository(path, what):
    # samefile, not a string match: the Mac's disk ignores case.
    if any(part.exists() and os.path.samefile(part, REPOSITORY) for part in (path, *path.parents)):
        raise Refused("the output %s is inside this repository" % what)


def check_destination(out):
    path = Path(out)
    refuse_inside_the_repository(path, "folder")
    if path.exists() and not path.is_dir():
        raise Refused("the output folder is a file")
    there = [name for name in OUTPUTS if os.path.lexists(path / name)]
    if there:
        raise Refused("not overwriting: %s already in %s" % (", ".join(there), out))


def decimal(value):
    return "" if value is None else format(value, ".12g")


def cell(value):
    """Text a spreadsheet would run as a formula gets a leading quote; numbers stay as they are."""
    text = str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) and not NUMBER.fullmatch(text):
        return "'" + text
    return text


def tables(totals):
    yield "daily.csv", ("date", "type", "source", "unit", "count", "sum", "min", "max", "average",
                        "device"), [
        (*key, count, decimal(total), decimal(low), decimal(high), decimal(total / count), device)
        for (*key, device), (count, total, low, high) in sorted(totals.daily.items())]
    yield "categories.csv", ("date", "type", "source", "value", "count", "minutes", "device"), [
        (*key, count, decimal(seconds / 60), device)
        for (*key, device), (count, seconds) in sorted(totals.categories.items())]
    yield "workouts.csv", ("start", "end", "activity_type", "source", "duration",
                           "duration_unit", "device"), [
        (start, end, activity, source, decimal(duration), unit, device)
        for _, start, end, activity, source, device, duration, unit
        in sorted(totals.workouts, key=lambda row: row[:6])]
    yield "types.csv", ("type", "records", "first_date", "last_date"), [
        (kind, *seen) for kind, seen in sorted(totals.types.items())]
    # By date alone: two summaries of one day keep the order the export has them in.
    yield "activity.csv", tuple(column for column, _ in ACTIVITY), [
        [value if isinstance(value, str) else decimal(value) for value in row]
        for row in sorted(totals.activity, key=lambda row: row[0])]


def create(path, made):
    """A new file only its owner can read. An existing one is never opened."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    made.append(path)
    os.fchmod(descriptor, 0o600)
    return open(descriptor, "w", encoding="utf-8", newline="")


def nested(skipped):
    tree = {}
    for (kind, why), count in skipped.items():
        tree.setdefault(kind, {})[why] = count
    return tree


def write(out, totals):
    os.makedirs(out, exist_ok=True)
    made = []
    try:
        for name, header, rows in tables(totals):
            with create(os.path.join(out, name), made) as handle:
                handle.write("\ufeff")  # a byte order mark, or Excel garbles an accented name
                writer = csv.writer(handle)
                writer.writerow(header)
                writer.writerows([cell(value) for value in row] for row in rows)
        with create(os.path.join(out, "summary.json"), made) as handle:
            json.dump({"format_version": FORMAT_VERSION,
                       "export_date": totals.export_date,
                       "time_zone": str(totals.zone),
                       "utc_offsets_written": totals.offsets,
                       "records_read": totals.records_read,
                       "records_repeated": totals.repeats,
                       "records_skipped": by_reason(totals.records_skipped),
                       "records_skipped_by_type": nested(totals.records_skipped),
                       "workouts_read": totals.workouts_read,
                       "workouts_skipped": by_reason(totals.workouts_skipped),
                       "workouts_skipped_by_type": nested(totals.workouts_skipped),
                       "activity_days_read": totals.activity_read,
                       "activity_days_skipped": totals.activity_skipped,
                       "not_counted": totals.not_counted},
                      handle, indent=2, sort_keys=True)
            handle.write("\n")
    except BaseException:
        for path in made:  # only what this run made: half a set would look complete
            os.unlink(path)
        raise


def stopped(*_):
    raise KeyboardInterrupt


def stop_like_ctrl_c():
    """A plain kill or a closed terminal ends Python on the spot, with half a set left behind."""
    for name in ("SIGTERM", "SIGHUP"):
        number = getattr(signal, name, None)
        if number and signal.getsignal(number) is signal.SIG_DFL:  # nohup's choice stands
            signal.signal(number, stopped)


def preview(argv):
    parser = argparse.ArgumentParser(prog="python3 -m health_export preview",
                                     usage="%(prog)s SUMMARIES --out FILE",
                                     description="A short Markdown preview of a run's summaries.")
    parser.add_argument("summaries", metavar="SUMMARIES", help="the folder an earlier run wrote")
    parser.add_argument("--out", required=True, metavar="FILE", help="the Markdown file to write")
    args = parser.parse_args(argv)
    try:
        out = Path(os.path.realpath(args.out))
        refuse_inside_the_repository(out, "file")
        if os.path.lexists(args.out):
            raise Refused("not overwriting: %s" % args.out)
        words = build(args.summaries)
        made = []
        try:
            with create(out, made) as handle:
                handle.write(words)
        except BaseException:
            for path in made:
                os.unlink(path)
            raise
    except Refused as why:
        problem = str(why)
    except OSError as why:
        problem = "%s: %s" % (why.filename or "file error", why.strerror or type(why).__name__)
    except Exception as why:  # its own message can quote a cell
        problem = "the summaries cannot be read (%s)" % type(why).__name__
    else:
        print("wrote %s" % out)
        return 0
    print("health_export: " + problem, file=sys.stderr)
    return 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["preview"]:
        return preview(argv[1:])
    parser = argparse.ArgumentParser(prog="python3 -m health_export",
                                     usage="%(prog)s EXPORT --out DIR --time-zone NAME",
                                     description="Summaries from an Apple Health export: daily, "
                                                 "categories, workouts, types and activity "
                                                 "tables (CSV), and summary.json.",
                                     epilog="Then: python3 -m health_export preview DIR --out FILE "
                                            "writes a short Markdown preview of them.")
    parser.add_argument("export", metavar="EXPORT", help="export.zip or export.xml")
    parser.add_argument("--out", required=True, metavar="DIR", help="folder for the summaries")
    parser.add_argument("--time-zone", metavar="NAME",
                        help="the time zone where you live, such as America/New_York")
    args = parser.parse_args(argv)
    if args.time_zone is None:  # not required=True: argparse's own message gives no example
        parser.error("add --time-zone and the name of the time zone where you live, for example "
                     "--time-zone America/New_York. Without it, records can land on the wrong day")
    # An XML or decoding error can quote the file, so none of their own messages is printed.
    try:
        stop_like_ctrl_c()
        out = os.path.realpath(args.out)
        check_destination(out)
        totals = read(args.export, time_zone(args.time_zone))
        refuse_an_empty_result(totals)
        write(out, totals)
    except Refused as why:
        problem = str(why)
    except (ET.ParseError, expat.ExpatError) as why:
        problem = malformed(why)
    except (zipfile.BadZipFile, zlib.error, EOFError):
        problem = "the zip is damaged"
    except OSError as why:
        problem = "%s: %s" % (why.filename or "file error", why.strerror or type(why).__name__)
    except KeyboardInterrupt:
        problem = "stopped before it finished; no summary was left behind"
    except Exception as why:
        problem = "the export cannot be read (%s)" % type(why).__name__
    else:
        print("wrote %d files to %s: %d records read, %d skipped; %d workouts read, %d skipped; "
              "%d activity summaries read, %d skipped" % (
                  len(OUTPUTS), out,
                  totals.records_read, sum(totals.records_skipped.values()),
                  totals.workouts_read, sum(totals.workouts_skipped.values()),
                  totals.activity_read, sum(totals.activity_skipped.values())))
        for name, skipped in (("records", by_reason(totals.records_skipped)),
                              ("workouts", by_reason(totals.workouts_skipped)),
                              ("activity summaries", totals.activity_skipped)):
            if skipped:
                print("%s skipped: %s" % (name, in_words(skipped)))
        if totals.repeats:
            print("warning: %d records repeat another record exactly, and every copy is in the "
                  "totals; summary.json lists their types" % sum(totals.repeats.values()))

        return 0
    print("health_export: " + problem, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

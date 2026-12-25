"""Stream an Apple Health export into per-day totals. Nothing here writes a file."""

import math
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from xml.parsers import expat

MEMBER = "apple_health_export/export.xml"


class Refused(Exception):
    """The input or the output cannot be used. The message never holds a record's value."""


class Skip(Exception):
    """One record or workout cannot be counted. The message is the reason it is counted under."""


class NoEntities:
    """Hands the XML parser each chunk only after checking it for an entity declaration."""

    def __init__(self, stream):
        self.stream = stream
        self.before_root = True
        self.check = expat.ParserCreate()
        # Tokens, not a text search: "<!ENTITY" inside a comment is not a declaration.
        self.check.DefaultHandler = self.token
        self.check.StartElementHandler = self.root_reached

    def token(self, text):
        if self.before_root and text == "<!ENTITY":
            raise Refused("the file declares an XML entity")

    def root_reached(self, name, attributes):
        self.before_root = False

    def read(self, size=-1):
        chunk = self.stream.read(size)
        if self.before_root:
            self.check.Parse(chunk, not chunk)
        return chunk


@contextmanager
def xml_stream(path):
    """The export.xml bytes, read straight out of the zip when the input is one."""
    with open(path, "rb") as head:
        zipped = head.read(4) == b"PK\x03\x04"
    if not zipped:
        with open(path, "rb") as stream:
            yield stream
        return
    with zipfile.ZipFile(path) as archive:
        if MEMBER not in archive.namelist():
            raise Refused("the zip holds no " + MEMBER)
        with archive.open(MEMBER) as stream:
            yield stream


def instant(text):
    try:
        return datetime.strptime(text or "", "%Y-%m-%d %H:%M:%S %z")
    except ValueError:
        raise Skip("bad date")


def span(attributes):
    start = instant(attributes.get("startDate"))
    end = instant(attributes.get("endDate"))
    if end < start:
        raise Skip("bad date")
    return start, end


def number(text):
    try:
        value = float(text or "")
    except ValueError:
        raise Skip("bad value")
    if not math.isfinite(value):
        raise Skip("bad value")
    return value


class Totals:
    def __init__(self):
        self.export_date = None
        self.records_read = 0
        self.records_skipped = Counter()
        self.workouts_read = 0
        self.workouts_skipped = Counter()
        self.daily = {}  # (date, type, source, unit) -> [count, sum, min, max]
        self.categories = {}  # (date, type, source, value) -> [count, seconds]
        self.types = {}  # type -> [records, first date, last date]
        self.workouts = []  # (start instant, start, end, type, source, duration, unit)

    def record(self, attributes):
        self.records_read += 1
        try:
            kind = attributes.get("type")
            if not kind:
                raise Skip("no type")
            start, end = span(attributes)
            date = start.date().isoformat()  # the local date as written, not converted
            source = attributes.get("sourceName", "")
            unit = attributes.get("unit")
            if kind.startswith("HKCategory") or (unit is None and not kind.startswith("HKQuantity")):
                value = attributes.get("value")
                if not value:
                    raise Skip("bad value")
                row = self.categories.setdefault((date, kind, source, value), [0, 0.0])
                row[0] += 1
                row[1] += (end - start).total_seconds()
            else:
                value = number(attributes.get("value"))
                row = self.daily.setdefault((date, kind, source, unit or ""), [0, 0.0, value, value])
                row[0] += 1
                row[1] += value
                row[2] = min(row[2], value)
                row[3] = max(row[3], value)
            seen = self.types.setdefault(kind, [0, date, date])
            seen[0] += 1
            seen[1] = min(seen[1], date)
            seen[2] = max(seen[2], date)
        except Skip as why:
            self.records_skipped[str(why)] += 1

    def correlation(self, element):
        # Apple writes each of these a second time at the top level; counting both doubles them.
        repeats = len(element.findall("Record"))
        if repeats:
            self.records_read += repeats
            self.records_skipped["repeated inside a correlation"] += repeats

    def workout(self, attributes):
        self.workouts_read += 1
        try:
            activity = attributes.get("workoutActivityType")
            if not activity:
                raise Skip("no type")
            start, _ = span(attributes)
            duration = attributes.get("duration")
            if duration is not None:
                duration = number(duration)
            self.workouts.append((start, attributes["startDate"], attributes["endDate"], activity,
                                  attributes.get("sourceName", ""), duration,
                                  attributes.get("durationUnit", "")))
        except Skip as why:
            self.workouts_skipped[str(why)] += 1


def read(path):
    totals = Totals()
    with xml_stream(path) as stream:
        root, depth = None, 0
        for event, element in ET.iterparse(NoEntities(stream), events=("start", "end")):
            if event == "start":
                if root is None:
                    if element.tag != "HealthData":
                        raise Refused("not a Health export: the top element is not HealthData")
                    root = element
                depth += 1
                continue
            depth -= 1
            if depth != 1:
                continue
            if element.tag == "Record":
                totals.record(element.attrib)
            elif element.tag == "Correlation":
                totals.correlation(element)
            elif element.tag == "Workout":
                totals.workout(element.attrib)
            elif element.tag == "ExportDate":
                totals.export_date = element.get("value")
            root.clear()  # a real export is gigabytes: keep nothing already counted
    return totals

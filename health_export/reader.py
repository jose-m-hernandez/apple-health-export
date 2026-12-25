"""Stream an Apple Health export into per-day totals. Nothing here writes a file."""

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from xml.parsers import expat

FOLDER = "apple_health_export"  # the folder inside the zip, the same in every language
# The attributes this tool reads. A DTD default would give one to a record that has none.
ATTRIBUTES_USED = frozenset(("type", "value", "unit", "sourceName", "startDate", "endDate",
                             "duration", "durationUnit", "workoutActivityType"))
# ASCII only: float() alone also takes "1_000", spaces and the digits of other scripts.
NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?(e[+-]?[0-9]+)?")
LIMIT = 1e15
NO_TYPE = "(no type)"


class Refused(Exception):
    """The input or the output cannot be used. The message never holds a record's value."""


def malformed(why):
    """What to say about XML the parser refused. Its own message can quote the file."""
    line = why.position[0] if isinstance(why, ET.ParseError) else why.lineno
    name = expat.ErrorString(why.code)
    if name == expat.errors.XML_ERROR_DUPLICATE_ATTRIBUTE:
        return ("an element has the same attribute twice (line %d). iOS 16.0 wrote exports like "
                "this: update the iPhone and export again" % line)
    if name == expat.errors.XML_ERROR_NO_MEMORY:
        return "one piece of the file is too large to read (line %d)" % line
    return "the file is not well-formed XML (line %d)" % line


class Skip(Exception):
    """One record or workout cannot be counted. The message is the reason it is counted under."""


class CheckedProlog:
    """Hands the XML parser each chunk only after checking what its DTD declares."""

    def __init__(self, stream):
        self.stream = stream
        self.before_root = True
        self.relies_outside = False
        self.in_doctype = False
        self.check = expat.ParserCreate()
        # Tokens, not a text search: "<!ENTITY" inside a comment is not a declaration.
        self.check.DefaultHandler = self.token
        self.check.AttlistDeclHandler = self.attribute_declared
        self.check.StartDoctypeDeclHandler = self.doctype_started
        self.check.EndDoctypeDeclHandler = self.doctype_ended
        self.check.NotStandaloneHandler = self.not_standalone
        self.check.StartElementHandler = self.root_reached

    def token(self, text):
        if self.before_root and text == "<!ENTITY":
            raise Refused("the file declares an XML entity")

    def attribute_declared(self, element, name, kind, default, required):
        if default is not None and name in ATTRIBUTES_USED:  # "" is a default too
            raise Refused("the file's DTD gives %s a default value" % name)

    def doctype_started(self, name, system, public, has_internal):
        self.in_doctype = True

    def doctype_ended(self):
        self.in_doctype = False

    def not_standalone(self):
        # From here the parser drops a reference it cannot resolve. Refused at the top element,
        # so that an entity declared further down the DTD is still the reason given.
        self.relies_outside = True
        return 1

    def root_reached(self, name, attributes):
        self.before_root = False
        if self.relies_outside:
            raise Refused("the file's DTD relies on something outside the file")

    def read(self, size=-1):
        chunk = self.stream.read(size)
        if self.before_root:
            try:
                self.check.Parse(chunk, not chunk)
            except expat.ExpatError as why:
                if not (self.in_doctype and chunk):
                    raise
                raise Refused("the DTD at the top of the file is broken (line %d). Some iOS 16 "
                              "versions wrote exports like this: update the iPhone and export "
                              "again" % why.lineno)
        return chunk


def is_export(name):
    """Whether a zip member is the export. An iPhone names it in its own language: exportar.xml.

    The clinical copy beside it ends in _cda.xml in every language, and is not read.
    """
    folder, _, file = name.rpartition("/")
    file = file.lower()
    return folder == FOLDER and file.endswith(".xml") and not file.endswith("_cda.xml")


@contextmanager
def xml_stream(path):
    """The export's bytes, read straight out of the zip when the input is one."""
    if os.path.isdir(path):
        raise Refused("that is a folder: give the export.zip, or the export.xml inside the folder")
    with open(path, "rb") as head:
        zipped = head.read(4) == b"PK\x03\x04"
    if not zipped:
        with open(path, "rb") as stream:
            yield stream
        return
    with zipfile.ZipFile(path) as archive:
        exports = [member for member in archive.infolist() if is_export(member.filename)]
        if not exports:
            raise Refused("the zip holds no export.xml, under any name, in " + FOLDER)
        if len(exports) > 1:  # one of them would be read and the other never mentioned
            raise Refused("the zip holds more than one export in " + FOLDER)
        with archive.open(exports[0]) as stream:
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
    if text is None:
        raise Skip("no value")
    if not NUMBER.fullmatch(text):
        raise Skip("bad value")
    value = float(text)
    if not abs(value) <= LIMIT:  # infinity too: "1e999" matches the pattern
        raise Skip("bad value")
    return value


class Totals:
    def __init__(self):
        self.export_date = None
        self.records_read = 0
        self.records_skipped = Counter()  # (type, reason) -> how many
        self.workouts_read = 0
        self.workouts_skipped = Counter()
        self.not_counted = Counter()  # what this tool does not read, by name -> how many
        self.daily = {}  # (date, type, source, unit) -> [count, sum, min, max]
        self.categories = {}  # (date, type, source, value) -> [count, seconds]
        self.types = {}  # type -> [records, first date, last date]
        self.workouts = []  # (start instant, start, end, type, source, duration, unit)

    def record(self, attributes):
        self.records_read += 1
        kind = attributes.get("type")
        try:
            if not kind:
                raise Skip("no type")
            start, end = span(attributes)
            date = start.date().isoformat()  # the local date as written, not converted
            source = attributes.get("sourceName", "")
            unit = attributes.get("unit")
            if kind.startswith("HKCategory") or (unit is None and not kind.startswith("HKQuantity")):
                value = attributes.get("value")
                if value is None:  # Apple's DTD makes it optional
                    raise Skip("no value")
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
            self.records_skipped[kind or NO_TYPE, str(why)] += 1

    def not_read(self, name, attributes, above):
        """Count a record or workout that is below the top level or spelled another way.

        name is "record" or "workout"; above holds the elements around it, inside HealthData.
        The reason is fixed text: nothing from the file goes into it.
        """
        if "Correlation" in above:
            # Apple writes each record a second time at the top level; counting both doubles it.
            why = "repeated inside a correlation" if name == "record" else "inside a correlation"
        elif "Workout" in above:
            why = "inside a workout"
        elif above:
            why = "inside another element"
        else:
            why = "at the top level, not named exactly " + name.title()
        if name == "record":
            self.records_read += 1
            self.records_skipped[attributes.get("type") or NO_TYPE, why] += 1
        else:
            self.workouts_read += 1
            self.workouts_skipped[attributes.get("workoutActivityType") or NO_TYPE, why] += 1

    def workout(self, attributes):
        self.workouts_read += 1
        # Distance and energy: attributes here in older exports, WorkoutStatistics in newer ones.
        self.not_counted.update(name + " of a Workout" for name in attributes
                                if name.startswith("total") and not name.endswith("Unit"))
        activity = attributes.get("workoutActivityType")
        try:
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
            self.workouts_skipped[activity or NO_TYPE, str(why)] += 1


def by_reason(skipped):
    """Skips by reason alone: fixed text, so it can be shown on the screen."""
    reasons = Counter()
    for (_, why), count in skipped.items():
        reasons[why] += count
    return reasons


def refuse_an_empty_result(totals):
    """A run that counted nothing has not worked, however well it was accounted for."""
    if not totals.records_read and not totals.workouts_read:
        raise Refused("the export holds no record and no workout")
    reasons = by_reason(totals.records_skipped)
    if totals.records_read and sum(reasons.values()) == totals.records_read:
        raise Refused("all %d records were skipped, so nothing was written (%s)" % (
            totals.records_read, in_words(reasons)))


def in_words(counts):
    return ", ".join("%s: %d" % pair for pair in sorted(counts.items()))


def read(path):
    totals = Totals()
    with xml_stream(path) as stream:
        root, open_tags = None, []
        for event, element in ET.iterparse(CheckedProlog(stream), events=("start", "end")):
            if event == "start":
                if root is None:
                    if element.tag != "HealthData":  # a namespace makes it "{...}HealthData"
                        raise Refused("not a Health export: the top element is not HealthData")
                    root = element
                else:
                    name = element.tag.rpartition("}")[2].lower()  # without any namespace
                    as_read = len(open_tags) == 1 and element.tag in ("Record", "Workout")
                    if name not in ("record", "workout"):
                        if not (len(open_tags) == 1 and element.tag == "ExportDate"):
                            totals.not_counted[element.tag] += 1
                    elif not as_read:
                        totals.not_read(name, element.attrib, open_tags[1:])
                open_tags.append(element.tag)
                continue
            open_tags.pop()
            if len(open_tags) != 1:
                continue
            if element.tag == "Record":
                totals.record(element.attrib)
            elif element.tag == "Workout":
                totals.workout(element.attrib)
            elif element.tag == "ExportDate":
                totals.export_date = element.get("value")
            root.clear()  # a real export is gigabytes: keep nothing already counted
    return totals

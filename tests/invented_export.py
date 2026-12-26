"""Writes an invented export, a zip in the shape an iPhone writes, to try the whole path on.

No value here came from a person or a device. Run it from the repository folder:

    python3 tests/invented_export.py ~/health-try/invented-export.zip
"""

import sys
import zipfile
from pathlib import Path

PHONE = 'sourceName="FAKE Phone of Testy McFixture" device="&lt;&lt;HKDevice: 0x1&gt;, name:FAKE, hardware:FAKEPhone1,1&gt;"'
WATCH = 'sourceName="FAKE Watch of Testy McFixture" device="&lt;&lt;HKDevice: 0x2&gt;, name:FAKE, hardware:FAKEWatch2,2&gt;"'
QUANTITY, CATEGORY = "HKQuantityTypeIdentifier", "HKCategoryTypeIdentifier"


def record(kind, value, source, start, end=None, unit=None):
    return ' <Record type="%s" %s%s startDate="%s -0800" endDate="%s -0800" value="%s"/>' % (
        kind, source, ' unit="%s"' % unit if unit else "", start, end or start, value)


def day_of(day):
    """One invented day. The numbers are repeated digits, so nobody takes them for real ones."""
    date = "1901-03-%02d" % day
    before = "1901-03-%02d" % (day - 1)
    yield record(QUANTITY + "StepCount", 1111 * (day % 5 + 1), PHONE, date + " 08:00:00", date + " 09:00:00", "count")
    if day == 8:
        return  # the watch stayed on its charger, so this day has gaps
    yield record(QUANTITY + "StepCount", 1111 * (day % 5 + 2), WATCH, date + " 08:00:00", date + " 09:00:00", "count")
    yield record(QUANTITY + "DistanceWalkingRunning", "1.11", WATCH, date + " 08:00:00", date + " 09:00:00", "km")
    for hour, rate in ((7, 11), (12, 22), (18, 33)):
        moment = "%s %02d:00:00" % (date, hour)
        yield record(QUANTITY + "HeartRate", rate + day, WATCH, moment, unit="count/min")
    yield record(QUANTITY + "OxygenSaturation", "0.%d" % (10 + day), WATCH, date + " 03:00:00", unit="%")
    yield record(CATEGORY + "SleepAnalysis", "HKCategoryValueSleepAnalysisInBed", PHONE,
                 before + " 23:00:00", date + " 07:00:00")
    for stage, start, end in (("AsleepCore", before + " 23:11:00", date + " 01:11:00"),
                              ("AsleepDeep", date + " 01:11:00", date + " 02:22:00"),
                              ("Awake", date + " 02:22:00", date + " 02:33:00"),
                              ("AsleepREM", date + " 02:33:00", date + " 06:44:00")):
        yield record(CATEGORY + "SleepAnalysis", "HKCategoryValueSleepAnalysis" + stage, WATCH, start, end)


def export():
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             "<!-- INVENTED: no value here came from a person or a device. -->",
             '<HealthData locale="en_US">', ' <ExportDate value="1901-03-11 09:00:00 -0800"/>',
             ' <Me HKCharacteristicTypeIdentifierDateOfBirth="1900-01-01"/>']
    for day in range(2, 12):
        lines += day_of(day)
    pressure = [record(QUANTITY + "BloodPressure" + name, value, PHONE, "1901-03-05 10:00:00", unit="mmHg")
                for name, value in (("Systolic", 22), ("Diastolic", 11))]
    lines += pressure  # Apple writes both readings on their own, and again inside the pair
    lines += [' <Correlation type="HKCorrelationTypeIdentifierBloodPressure" %s startDate="1901-03-05 '
              '10:00:00 -0800" endDate="1901-03-05 10:00:00 -0800">' % PHONE, *pressure, " </Correlation>"]
    again = record(QUANTITY + "StepCount", 7, PHONE, "1901-03-06 20:00:00", unit="count")
    lines += [again, again]  # the same record twice
    lines += [record(QUANTITY + "BodyMass", "FAKEWORD", PHONE, "1901-03-06 07:00:00", unit="lb"),
              record(QUANTITY + "BodyMass", 9999, PHONE, "1901-03-07 07:00:00", unit="lb")]
    for day, activity in ((4, "Yoga"), (9, "Running")):
        lines.append(' <Workout workoutActivityType="HKWorkoutActivityType%s" duration="33.3" durationUnit="min" '
                     '%s startDate="1901-03-%02d 17:00:00 -0800" endDate="1901-03-%02d 17:33:18 -0800">\n'
                     '  <WorkoutStatistics type="%sDistanceWalkingRunning" sum="1.11" unit="km"/>\n </Workout>'
                     % (activity, WATCH, day, day, QUANTITY))
    lines += [' <ActivitySummary dateComponents="1901-03-09" activeEnergyBurned="111" '
              'activeEnergyBurnedGoal="222" activeEnergyBurnedUnit="kcal" appleMoveTime="11" '
              'appleMoveTimeGoal="22" appleExerciseTime="33" appleExerciseTimeGoal="44" '
              'appleStandHours="5" appleStandHoursGoal="11"/>', "</HealthData>", ""]
    return "\n".join(lines)


def write(path):
    """A new zip at path. An existing file is never replaced."""
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("apple_health_export/export.xml", export())
        archive.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument/>")
        archive.writestr("apple_health_export/workout-routes/route_1901-03-09_5.33pm.gpx", "<gpx/>")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("give the path of the zip to write")
    target = Path(sys.argv[1]).expanduser().resolve()
    if Path(__file__).resolve().parent.parent in target.parents:
        sys.exit("give a path outside this repository")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        write(target)
    except FileExistsError:
        sys.exit("not overwriting: %s is there from an earlier try, so go on or give another path" % target)
    print("wrote %s" % target)

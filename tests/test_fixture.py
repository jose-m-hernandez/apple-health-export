"""The invented fixture parses, and holds the records a parser will be written against."""

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "invented-export.xml"


class FixtureTest(unittest.TestCase):
    def test_record_count(self):
        root = ET.parse(FIXTURE).getroot()
        self.assertEqual(root.tag, "HealthData")
        self.assertEqual(len(root.findall("Record")), 3)


if __name__ == "__main__":
    unittest.main()

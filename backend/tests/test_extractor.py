import unittest
from datetime import datetime

from memorymesh.nlp.extractor import RuleExtractor
from tests.support import REF


class ExtractorTests(unittest.TestCase):
    def ex(self, text):
        claims, un = RuleExtractor().extract(text, REF)
        return claims

    def test_version_slot(self):
        c = self.ex("Server A uses Python 3.10.")[0]
        self.assertEqual((c.subject, c.attribute, c.value), ("Server A", "python_version", "3.10"))

    def test_change_with_date(self):
        c = self.ex("Server A was upgraded to Python 3.12 in March 2024.")[0]
        self.assertEqual(c.marker, "change")
        self.assertEqual(c.valid_from, datetime(2024, 3, 1))

    def test_from_to(self):
        c = self.ex("Server A upgraded from Python 3.10 to 3.12.")[0]
        self.assertEqual((c.attribute, c.value, c.prior_value), ("python_version", "3.12", "3.10"))

    def test_negation_strips_anymore(self):
        c = self.ex("Server A doesn't use Python 2.7 anymore.")[0]
        self.assertTrue(c.negated)
        self.assertEqual((c.attribute, c.value), ("python_version", "2.7"))

    def test_past_interval(self):
        c = self.ex("In 2022, Server A used Python 3.6.")[0]
        self.assertEqual((c.valid_from, c.valid_to), (datetime(2022, 1, 1), datetime(2023, 1, 1)))

    def test_context_and_because(self):
        c = self.ex("The deploy script uses Python 3.10 because Server A uses Python 3.10.")[0]
        self.assertIsNotNone(c.premise)
        self.assertEqual(c.premise.subject, "Server A")
        self.assertEqual(self.ex("In staging, Server A uses Python 3.13.")[0].context, ["staging"])

    def test_unparseable_reported(self):
        claims, un = RuleExtractor().extract("Hello there, nice weather.", REF)
        self.assertEqual(claims, [])
        self.assertEqual(len(un), 1)

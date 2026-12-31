import unittest

from echoqa.cases import generate_cases
from echoqa.evaluate import compare


class EvaluationTest(unittest.TestCase):
    def test_status_misses_silent_side_effects(self):
        cases = generate_cases()
        matrix = compare(cases)
        self.assertEqual(cases, generate_cases())
        self.assertEqual(matrix["status"], matrix["status+attempts"])
        for fault in ("double_apply", "offline_write"):
            self.assertEqual(matrix["status"][fault], 0)
            self.assertGreater(matrix["full"][fault], 0)

import json
import re
import unittest

from echoqa.report import render


class ReportTests(unittest.TestCase):
    def test_untrusted_model_text_is_inert_and_round_trips(self):
        title = '</script><script>alert("你好")</script><!--'
        data = {"runs": [{"profile": "baseline", "results": [{"title": title}]}]}
        html = render(data)
        self.assertNotIn(title, html)
        payload = re.search(r'id="payload">(.*?)</script>', html, re.S).group(1)
        self.assertEqual(json.loads(payload), data)
        self.assertNotIn("innerHTML", html)

    def test_empty_run_is_reproducible(self):
        data = {"runs": [{"profile": "baseline", "results": []}]}
        self.assertEqual(render(data), render(data))
        self.assertNotIn("__PAYLOAD__", render(data))

    def test_non_json_floats_rejected(self):
        with self.assertRaises(ValueError):
            render({"runs": [float("nan")]})

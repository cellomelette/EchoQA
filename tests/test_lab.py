import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from echoqa.lab import investigate, scenario
from echoqa.studio import create_server


class StudioTests(unittest.TestCase):
    def test_shrink_and_retest(self):
        plan = ["up", "ac_on", "bed_on", "ac_off", "tv_on"]
        failure = investigate(plan, "ac_off_noop")
        self.assertEqual(failure["minimal"], ["ac_on", "ac_off"])
        self.assertTrue(investigate(failure["minimal"], "")["passed"])
        self.assertEqual(investigate(["up_retry"], "double_apply")["actual"]["state"]["volume"], 70)

    def test_reject_invalid_plans(self):
        for plan in ([], ["up"] * 13, ["unknown-action"], [None]):
            with self.assertRaises(ValueError):
                scenario(plan)

    def test_api_and_matrix(self):
        with tempfile.TemporaryDirectory() as folder:
            with create_server(path=Path(folder)/"test.db") as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    def request(path, body=None, origin=None):
                        client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                        headers = {"Content-Type": "application/json"}
                        if origin:
                            headers["Origin"] = origin
                        client.request("POST" if body else "GET", path,
                                       json.dumps(body) if body else None, headers)
                        response = client.getresponse()
                        raw = response.read()
                        client.close()
                        return response.status, json.loads(raw)
                    body = {"plan": ["ac_on", "ac_off"], "fault": "ac_off_noop"}
                    self.assertEqual(request("/api/run", body, "https://example.org")[0], 403)
                    self.assertEqual(request("/api/run", {"plan": []})[0], 400)
                    self.assertFalse(request("/api/run", body)[1]["passed"])
                    meta = request("/api/meta")[1]
                    self.assertEqual(len(meta["history"]), 1)
                    matrix = meta["benchmark"]["rows"]
                    self.assertEqual(sum(bool(row["legacy"]) for row in matrix), 4)
                    self.assertEqual(sum(bool(row["pairs"]) for row in matrix), 12)
                    for row in matrix:
                        self.assertFalse(investigate(row["witness"], row["fault"])["passed"])
                finally:
                    server.shutdown()
                    worker.join()

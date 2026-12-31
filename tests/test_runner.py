import unittest
from copy import deepcopy

from echoqa.cases import generate_cases
from echoqa.runner import campaign, failures, run
from echoqa.replay import collect


class CampaignTest(unittest.TestCase):
    def setUp(self):
        self.cases = generate_cases()

    def test_detect_and_retest(self):
        data = campaign(self.cases)
        self.assertTrue(data["verified"])
        self.assertIn("ONCE-UP_RETRY", data["kills"]["double_apply"])
        self.assertIn("VOL-VOLUME_101", data["kills"]["volume_overflow"])
        self.assertIn("NET-AC_OFFLINE", data["kills"]["offline_write"])
        self.assertIn("ROUTE-WHICH_ON", data["kills"]["wrong_room"])
        queue = collect(data)
        self.assertEqual(failures(run(queue, "repeat", "all")), failures(data["runs"][1]))
        self.assertFalse(failures(run(queue, "control")))

    def test_no_false_green(self):
        with self.assertRaises(ValueError):
            campaign([])
        with self.assertRaises(ValueError):
            campaign(self.cases * 2)
        self.assertFalse(campaign(self.cases[:1])["verified"])
        broken = deepcopy(self.cases)
        broken[0]["steps"][0]["expect"]["status"] = "impossible"
        data = campaign(broken)
        self.assertFalse(data["verified"])
        self.assertTrue(all(broken[0]["id"] not in ids for ids in data["kills"].values()))

    def test_order_independence(self):
        self.assertEqual(campaign(self.cases)["kills"], campaign(self.cases[::-1])["kills"])

    def test_empty_replay_rejected(self):
        with self.assertRaises(ValueError):
            collect({"runs": [run(self.cases, "clean")]})

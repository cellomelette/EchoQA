import unittest

from echoqa.device import Device, FAULTS


class DeviceTest(unittest.TestCase):
    def test_numeric_domains(self):
        for template, key, lo, hi in [
            ("音量调到{}", "volume", 0, 100),
            ("空调调到{}度", "temperature", 16, 30),
        ]:
            device = Device()
            for n in range(lo - 2, hi + 3):
                with self.subTest(key=key, value=n):
                    expected = device.state
                    actual = device.send(template.format(n))
                    if lo <= n <= hi:
                        expected[key] = n
                        self.assertEqual(actual["status"], "ok")
                    else:
                        self.assertEqual(actual["status"], "out_of_range")
                    self.assertEqual(actual["state"], expected)

    def test_no_partial_match_or_guess(self):
        device = Device()
        for text in ("", "不要打开客厅灯", "打开卧室灯并关闭客厅灯", "音量调到10.5", "播放音乐"):
            self.assertEqual(device.send(text)["status"], "unsupported")
        self.assertEqual(device.send("打开灯")["status"], "ambiguous")
        self.assertEqual(device.state, Device().state)

    def test_normalization(self):
        device = Device()
        for text in ("小爱同学， 音量调到 五十一！", "音量调到５１％", "音量调到51"):
            result = device.send(text)
            self.assertEqual((result["status"], result["state"]["volume"]), ("ok", 51))
        self.assertEqual(device.send("空调调到十六度")["state"]["temperature"], 16)

    def test_replay_does_not_restore_stale_state(self):
        device = Device()
        step = device.send("音量调高", request_id="a", network="lost_ack")
        self.assertEqual((step["attempts"], step["state"]["volume"]), (2, 60))
        device.send("音量调高", request_id="b")
        replay = device.send("小爱同学，音量调高", request_id="a")
        self.assertEqual((replay["attempts"], replay["state"]["volume"]), (1, 70))
        self.assertEqual(step["state"]["volume"], 60)
        replay["state"]["volume"] = 0
        self.assertEqual(device.state["volume"], 70)
        self.assertEqual(device.send("音量调低", request_id="a")["status"], "conflict")
        self.assertEqual(device.state["volume"], 70)

    def test_transport_failures_do_not_consume_id(self):
        device = Device()
        for network, attempts in (("offline", 0), ("timeout", 3)):
            result = device.send("打开客厅灯", network=network, request_id="x")
            self.assertEqual((result["status"], result["attempts"]), (network, attempts))
            self.assertEqual(result["state"], Device().state)
        self.assertTrue(device.send("打开卧室灯", request_id="x")["state"]["卧室灯"])

    def test_each_mutant_is_isolated(self):
        probes = {
            "volume_overflow": ("音量调到101", "ok", "volume", 101),
            "double_apply": ("音量调低", "lost_ack", "volume", 30),
            "wrong_room": ("打开灯", "ok", "客厅灯", True),
            "offline_write": ("打开空调", "offline", "空调", True),
        }
        self.assertEqual(set(FAULTS), set(probes))
        for active in (*FAULTS, "all", None):
            for target, (text, network, key, bad_value) in probes.items():
                with self.subTest(active=active, target=target):
                    result = Device(active).send(text, network=network)
                    self.assertEqual(result["state"][key] == bad_value, active in (target, "all"))

    def test_reject_configuration_errors(self):
        with self.assertRaises(ValueError):
            Device("typo")
        with self.assertRaises(ValueError):
            Device().send("打开灯", network="typo")
        with self.assertRaises(ValueError):
            Device().send("打开灯", request_id=" ")

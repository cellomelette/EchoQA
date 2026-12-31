import unittest

from echoqa.device import Device, EXTRA_FAULTS, FAULTS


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

    def test_media_switches_are_independent(self):
        home = Device()
        for target in ("耳机降噪", "电视"):
            result = home.send("打开" + target, network="jitter")
            self.assertEqual((result["attempts"], result["status"]), (2, "ok"))
            self.assertIs(result["state"][target], True)
        home.send("关闭电视")
        self.assertEqual(home.state, {**Device().state, "耳机降噪": True})
        home.send("关闭耳机降噪")
        self.assertEqual(home.state, Device().state)
        self.assertIs(home.send("开启耳机降噪")["state"]["耳机降噪"], True)

    def test_jitter_before_delivery_is_distinct_from_ack_loss(self):
        home = Device("double_apply")
        result = home.send("音量调高", network="jitter", request_id="x")
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(result["state"]["volume"], 60)
        self.assertEqual(home.send("音量调高", request_id="x")["state"]["volume"], 60)
        replay = home.send("音量调高", request_id="x", network="jitter")
        self.assertEqual(replay["state"]["volume"], 60)

    def test_stateful_faults_require_history_and_have_distinct_probes(self):
        probes = {
            "ac_off_noop": ("打开空调", "ok", "关闭空调", "空调", True),
            "preset_reset": ("空调调到16度", "ok", "打开空调", "temperature", 26),
            "mute_stuck": ("音量调到0", "ok", "音量调高", "volume", 0),
            "stereo_crosstalk": ("打开卧室灯", "ok", "关闭客厅灯", "卧室灯", False),
            "stale_timeout": ("音量调高", "timeout", "音量调低", "volume", 50),
            "offline_flush": ("打开空调", "offline", "打开卧室灯", "空调", True),
            "limit_wrap": ("音量调到100", "ok", "音量调高", "volume", 0),
            "sticky_room": ("打开客厅灯", "ok", "关闭灯", "客厅灯", False),
        }
        self.assertEqual(set(EXTRA_FAULTS), set(probes))
        for target, (first, network, second, field, bad_value) in probes.items():
            reference = Device()
            prefix = reference.send(first, network=network)
            expected = reference.send(second)
            self.assertNotEqual(expected["state"][field], bad_value)
            self.assertEqual(Device(target).send(second), Device().send(second))
            for active in EXTRA_FAULTS:
                with self.subTest(active=active, target=target):
                    home = Device(active)
                    self.assertEqual(home.send(first, network=network), prefix)
                    result = home.send(second)
                    if active == target:
                        self.assertEqual(result["state"][field], bad_value)
                    else:
                        self.assertEqual(result, expected)

    def test_stale_write_is_consumed_once_and_direct_retry_cancels_it(self):
        home = Device("stale_timeout")
        home.send("音量调高", network="timeout")
        home.send("音量调低")
        self.assertEqual(home.send("音量调低")["state"]["volume"], 40)
        home.send("音量调高", network="timeout")
        home.send("音量调高")
        self.assertEqual(home.send("音量调低")["state"]["volume"], 40)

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

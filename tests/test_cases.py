import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from echoqa.cases import (
    ACTIONS, ORIGINAL_ACTIONS, RULES, SPEC, _compile, compile_plans, extended_cases,
    generate_cases, generate_llm_cases, retrieve_knowledge,
)
from echoqa.device import Device

ENV = {"ECHOQA_API_KEY": "mock-only", "ECHOQA_MODEL": "test",
       "ECHOQA_BASE_URL": "https://example.invalid/v1"}


class GenerationTests(unittest.TestCase):
    def test_traceability(self):
        cases = generate_cases() + extended_cases()
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        self.assertEqual(set(RULES), {c["requirement"] for c in cases})
        self.assertEqual(set(SPEC["defects"]), {c["defect"] for c in cases if c["defect"]})
        for case in cases:
            if case["defect"]:
                self.assertEqual(SPEC["defects"][case["defect"]]["requirement"], case["requirement"])
        cases[0]["steps"][0]["expect"]["state"].clear()
        self.assertTrue(generate_cases()[0]["steps"][0]["expect"]["state"])

    def test_historical_benchmark_excludes_followups(self):
        self.assertEqual(len(ORIGINAL_ACTIONS), 35)
        self.assertEqual(len(generate_cases()), 45)
        self.assertEqual(len(extended_cases()), 16)
        for case in extended_cases():
            if not case["defect"]:
                continue
            device = Device(fault=case["defect"])
            observations = [device.send(**step["request"]) for step in case["steps"]]
            self.assertTrue(any(
                any(actual[k] != v for k, v in step["expect"].items())
                for actual, step in zip(observations, case["steps"])
            ), case["id"])

    def test_lexical_search(self):
        self.assertEqual(retrieve_knowledge("耳机降噪")[0]["id"], "ANC")
        self.assertEqual(retrieve_knowledge("ＭＵＴＥ＿ＳＴＵＣＫ")[0]["id"], "mute_stuck")
        self.assertEqual(len(retrieve_knowledge("音量", limit=2)), 2)
        self.assertEqual(retrieve_knowledge("火山喷发"), [])
        with self.assertRaises(ValueError):
            retrieve_knowledge("电视", limit=0)

    @patch.dict(os.environ, ENV)
    @patch("echoqa.cases.build_opener")
    def test_retrieval_limits_prompt_and_does_not_send_raw_query(self, builder):
        with self.assertRaises(ValueError):
            generate_llm_cases("火山喷发")
        builder.assert_not_called()
        payload = {"plans": [["anc_on", "tv_jitter", "anc_off"]]}
        response = {"choices": [{"message": {"content": json.dumps(payload)}}]}
        opener = builder.return_value
        opener.open.return_value = io.BytesIO(json.dumps(response).encode())
        case, = generate_llm_cases("耳机降噪 private-token")
        request = json.loads(opener.open.call_args.args[0].data)
        context = json.loads(request["messages"][1]["content"])
        self.assertNotIn("private-token", json.dumps(context))
        self.assertNotIn("defects", context["spec"])
        self.assertEqual(case["retrieved_ids"], [m["id"] for m in context["spec"]["matches"]])
        self.assertIn("ANC", case["retrieved_ids"])

    def test_examples(self):
        file = Path(__file__).resolve().parents[1] / "examples/plans.json"
        plans = json.loads(file.read_text("utf-8-sig"))
        cases = compile_plans(plans)
        self.assertEqual([c["plan"] for c in cases], plans["plans"])
        self.assertEqual(cases, compile_plans(plans))
        self.assertEqual({c["source"] for c in cases}, {"plan"})

    def test_reject_untrusted_or_duplicate_plans(self):
        for bad in [
            [], {}, {"plans": [], "code": "import os"}, {"plans": [[]]},
            {"plans": [["up", {}]]}, {"plans": [["up", "delete"]]},
            {"plans": [["up", "down"]] * 2}, {"plans": [["up"] * 7]},
            {"plans": [["volume_99", "up"]]},
            {"plans": [["ac_on", "ac_off"]]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_plans(bad)

    def test_pairwise_state_transitions(self):
        # Exercise every ordered action pair, including repeated actions.
        for first in ACTIONS:
            for second in ACTIONS:
                device = Device()
                case = _compile("pair", "pair", [first, second])
                for step in case["steps"]:
                    actual = device.send(**step["request"])
                    self.assertEqual(step["expect"], {k: actual[k] for k in step["expect"]},
                                     (first, second))

    @patch.dict(os.environ, ENV)
    @patch("echoqa.cases.build_opener")
    def test_mock_chat_completions_and_offline_replay(self, builder):
        payload = {"plans": [["up", "up_retry", "down"]]}
        response = {"choices": [{"message": {"content": json.dumps(payload)}}]}
        opener = builder.return_value
        opener.open.return_value = io.BytesIO(json.dumps(response).encode())
        case, = generate_llm_cases()
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.invalid/v1/chat/completions")
        self.assertNotIn(b"mock-only", request.data)
        self.assertEqual(case["source"], "llm")
        self.assertEqual(case["steps"], compile_plans(payload)[0]["steps"])
        self.assertEqual([s["expect"]["state"]["volume"] for s in case["steps"]], [60, 70, 60])

    @patch.dict(os.environ, ENV)
    @patch("echoqa.cases.build_opener")
    def test_no_fallback_or_key_in_errors(self, builder):
        builder.return_value.open.side_effect = OSError("mock-only")
        with self.assertRaises(ValueError) as error:
            generate_llm_cases()
        self.assertNotIn("mock-only", str(error.exception))
        builder.return_value.open.side_effect = None
        builder.return_value.open.return_value = io.BytesIO(b'{"choices":[]}')
        with self.assertRaises(ValueError):
            generate_llm_cases()

    @patch.dict(os.environ, {**ENV, "ECHOQA_BASE_URL": "http://example.invalid"})
    def test_reject_insecure_remote(self):
        with self.assertRaises(ValueError):
            generate_llm_cases()

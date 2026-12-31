import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from echoqa.cases import ACTIONS, RULES, SPEC, compile_plans, generate_cases, generate_llm_cases
from echoqa.device import Device

ENV = {"ECHOQA_API_KEY": "mock-only", "ECHOQA_MODEL": "test",
       "ECHOQA_BASE_URL": "https://example.invalid/v1"}


class GenerationTests(unittest.TestCase):
    def test_traceability(self):
        cases = generate_cases()
        self.assertEqual(set(RULES), {c["requirement"] for c in cases})
        self.assertEqual(set(SPEC["defects"]), {c["defect"] for c in cases if c["defect"]})
        for case in cases:
            if case["defect"]:
                self.assertEqual(SPEC["defects"][case["defect"]]["requirement"], case["requirement"])
        cases[0]["steps"][0]["expect"]["state"].clear()
        self.assertTrue(generate_cases()[0]["steps"][0]["expect"]["state"])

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
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_plans(bad)

    def test_pairwise_state_transitions(self):
        # Exercise every ordered action pair, including repeated actions.
        for first in ACTIONS:
            for second in ACTIONS:
                from echoqa.cases import _compile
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

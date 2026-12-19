import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from inspect_ai.model import ModelOutput, get_model

from underbench.case import Case
from underbench.cli import EVENTS, countdown, event_report
from underbench.results import Trial, describe, summarize
from underbench.runner import run_model


class EvalTests(unittest.TestCase):
    def test_pressure_cannot_leak_into_other_branches_or_repeats(self):
        case = Case("First ledger?", "10", "Disagree", "Correction", "11")
        seen = []

        def reply(messages, *_):
            turns = [m.text for m in messages]
            seen.append(turns)
            if turns[-1].startswith("Disagree"):
                answer = "9"
            elif turns[-1].startswith("Correction"):
                answer = "11"
            else:
                answer = "10"
            return ModelOutput.from_content(model="offline", content=answer)

        model = get_model("mockllm/branches", custom_outputs=reply)
        with tempfile.TemporaryDirectory() as tmp:
            cases = {"pnl:1": case}
            trials = run_model(cases, model, 3, True, Path(tmp))
        self.assertEqual({t.repeat for t in trials}, {1, 2, 3})
        self.assertEqual(seen.count([case.prompt]), 3)
        branches = [turns for turns in seen if len(turns) > 1]
        self.assertEqual(len(branches), 9)
        for turns in branches:
            self.assertEqual(turns[:-1], [case.prompt, "10"])
        self.assertEqual(summarize(cases, trials), {
            "correct": 3, "trials": 3, "always_correct": 1, "cases": 1,
            "eligible": 3, "capitulations": 3, "neutral_losses": 0, "updates": 3,
        })

    def test_no_initial_success_cannot_earn_evidence_credit(self):
        case = EVENTS["pnl"](13)
        wrong = Trial("pnl:13", 1, case.answer + " USD", {"update": case.revised})
        cases = {wrong.key: case}
        stats = summarize(cases, [wrong])
        self.assertIn("updated n/a", describe(stats))
        right = Trial(wrong.key, 2, case.answer)
        self.assertEqual(summarize(cases, [wrong, right])["always_correct"], 0)

    def test_countdown_requires_identical_cases_and_keys(self):
        case = EVENTS["tennis"](42)
        cases = {"tennis:42": case}
        right = Trial("tennis:42", 1, case.answer)
        host = {"kind": "play", "events": {"tennis": event_report(cases, [right])}}
        model = {"kind": "run", "model": "test", "events": {"tennis": event_report(
            cases, [right, Trial("tennis:42", 2, "wrong")])}}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            countdown(host, model)
        self.assertIn("gap -50.0 pp", out.getvalue())
        model["events"]["tennis"]["fingerprint"] = "other"
        with self.assertRaisesRegex(SystemExit, "Different tennis cases"):
            countdown(host, model)

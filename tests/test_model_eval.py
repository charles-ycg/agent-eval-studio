"""Offline answer scoring, paired comparisons and native trace replay."""

import json
import unittest

from agent_eval import evaluate, experiment
from agent_eval.inputs import InputError
from agent_eval.model_data import fingerprint, grade, load_demo, render_prompt, select_items, validate_dataset
from agent_eval.model_eval import from_predictions, model_experiment, model_report

NUMBER = dict(id="n", category="math", prompt="How many?", metric="number", answer="1200")
CHOICE = dict(id="c", category="logic", prompt="Which?", metric="choice", choices=["red", "blue"], answer="B")
EXACT = dict(id="e", category="math", prompt="Name the variable.", metric="exact", answer="x")
DATA = dict(name="tiny", version="1", split="test", items=[NUMBER, CHOICE, EXACT], sha256="a" * 64)
ONE = dict(DATA, items=[NUMBER])
OK = dict(id="n", text="1200")


class DatasetTests(unittest.TestCase):
    def test_identity_sampling_and_source_hash(self):
        reordered = dict(DATA, items=DATA["items"][::-1])
        self.assertEqual(fingerprint(DATA), fingerprint(reordered))
        shuffled = select_items(DATA, seed=0)
        self.assertEqual(shuffled, select_items(reordered, seed=0))
        self.assertNotEqual(shuffled, select_items(DATA, seed=1))
        subset = select_items(reordered, seed=0, offset=1, limit=1)
        self.assertEqual(subset, dict(DATA, items=shuffled["items"][1:2]))
        self.assertEqual(select_items(DATA, category="math", offset=1)["items"], [EXACT])
        self.assertEqual(DATA["items"], [NUMBER, CHOICE, EXACT])
        for change in (subset, dict(DATA, version="2"), dict(DATA, split="dev"),
                       dict(DATA, items=[NUMBER, dict(CHOICE, answer="A"), EXACT]),
                       dict(DATA, items=[NUMBER, dict(CHOICE, choices=["blue", "red"]), EXACT])):
            self.assertNotEqual(fingerprint(change), fingerprint(DATA))
        meta = model_report(from_predictions(ONE, [OK], name="one"))["dataset"]
        self.assertEqual((meta["source_sha256"], meta["sha256"]), (DATA["sha256"], fingerprint(ONE)))

    def test_invalid_items_cannot_hide_outside_slice(self):
        for invalid in (NUMBER, dict(EXACT, id=" n"), dict(EXACT, answer=False), dict(EXACT, choices=[]),
                        dict(EXACT, metric="json", answer=True), dict(CHOICE, answer="C"),
                        dict(CHOICE, choices=["a"]), dict(CHOICE, choices=["a", " "]),
                        dict(CHOICE, choices=["a"] * 27), dict(CHOICE, choices=None)):
            with self.subTest(invalid=invalid), self.assertRaises(InputError):
                select_items(dict(DATA, items=[NUMBER, invalid]), limit=1)
        for args in (dict(limit=True), dict(seed=False), dict(offset=False), dict(offset=3), dict(category="absent")):
            with self.subTest(args=args), self.assertRaises(InputError):
                select_items(DATA, **args)
        for change in (dict(items=[]), dict(sha256="bad"), dict(version=True), dict(api_key="hidden")):
            with self.subTest(change=change), self.assertRaises(InputError):
                validate_dataset(dict(DATA, **change))

    def test_changing_the_key_does_not_change_the_prompt(self):
        for item in (EXACT, NUMBER, dict(EXACT, metric="json", answer={"secret": True})):
            self.assertEqual(render_prompt(item), item["prompt"])
        for key in "AB":
            self.assertEqual(render_prompt(dict(CHOICE, answer=key)),
                             "Which?\nA. red\nB. blue\nAnswer with one letter only.")
        with self.assertRaises(InputError) as failure:
            validate_dataset(dict(DATA, items=[dict(CHOICE, answer="private-answer")]))
        self.assertNotIn("private-answer", str(failure.exception))


class GradingTests(unittest.TestCase):
    def test_normalization_preserves_precision_and_json_types(self):
        self.assertEqual(grade("number", "-1200.50", "work\n#### -1,200.500"), ("correct", "-1200.5"))
        self.assertEqual(grade("number", "0", "-0.00"), ("correct", "0"))
        self.assertEqual(grade("number", "9007199254740993", "9007199254740992")[0], "wrong")
        self.assertEqual(grade("choice", "B", " b\n", 2), ("correct", "B"))
        self.assertEqual(grade("choice", "B", "a", 2), ("wrong", "A"))
        self.assertEqual(grade("exact", " a B", "\na B  "), ("correct", "a B"))
        for reply in ("a b", "a  B", "a B."):
            self.assertEqual(grade("exact", "a B", reply)[0], "wrong")
        key = {"a": [True, 1], "b": None}
        self.assertEqual(grade("json", key, '{"b": null, "a": [true,1]}'), ("correct", key))
        for reply in ('{"a":[1,true],"b":null}', '{"a":[true,1.0],"b":null}', '{"a":[true,1]}'):
            self.assertEqual(grade("json", key, reply)[0], "wrong")

    def test_no_guessing_from_malformed_responses(self):
        for metric, answer, options, bad in (
            ("choice", "I", 9, ["ı", "Ｉ", "(I)", "I.", "I or A", "J"]),
            ("number", "1200", None, ["12,00", "1,200 units", "1e3", "1 200", "1200 or 1", "#### 1\n#### 1200",
                                      "answer #### 1200", "#### 1200\ndone", "NaN", "∞"]),
            ("json", {"a": 1}, None, ['{"a":2,"a":1}', '{"a":NaN}', '{"a":1e999}', 'true', '```json\n{"a":1}\n```']),
            ("exact", "x", None, []),
        ):
            for reply in [*bad, "  "]:
                with self.subTest(metric=metric, reply=reply):
                    self.assertEqual(grade(metric, answer, reply, options), ("invalid", None))


class ModelReportTests(unittest.TestCase):
    def test_choice_likelihood_rescores_full_labels_and_abstains_on_ties(self):
        data = dict(DATA, items=[CHOICE])
        first = from_predictions(data, [{"id": "c", "option_logprobs": [-2, -1]}], name="raw",
                                 protocol="choice-likelihood")
        second = from_predictions(data, [{"id": "c", "option_logprobs": [-1, -1]}], name="tie",
                                  protocol="choice-likelihood")
        run, tie = model_report([first, second])["runs"]
        row = run["rows"][0]
        self.assertEqual(row["prompt"], "Which?\nA. red\nB. blue\nAnswer:")
        self.assertEqual((row["option_logprobs"], row["prediction"], row["status"]), ([-2, -1], "B", "correct"))
        self.assertEqual(tie["rows"][0]["error"], "tied_options")
        self.assertIsNone(tie["rows"][0]["prediction"])
        self.assertEqual((tie["summary"]["coverage"], tie["paired"]["inconclusive"]), (0, 1))
        inputs = model_experiment(first)
        case = inputs["variants"][0]["cases"][0]
        self.assertEqual(evaluate(case)["status"], "pass")
        case["events"][-1]["data"].update(option_logprobs=[-1, -2], text="B")
        self.assertEqual(evaluate(case)["status"], "fail")
        case["events"][-1]["data"]["option_logprobs"] = [-1, -1]
        self.assertEqual(evaluate(case)["status"], "unknown")

    def test_likelihood_and_generation_must_not_be_mixed(self):
        data = dict(DATA, items=[CHOICE])
        def raw(scores):
            return from_predictions(data, [{"id": "c", "option_logprobs": scores}],
                                    name="raw", protocol="choice-likelihood")
        generated = from_predictions(data, [{"id": "c", "text": "B"}], name="generated")
        for scores in ([], [0], [-1, 1], [-1, True], [0, 0], [-1, "no"], [-1, -2, -3], None):
            with self.subTest(scores=scores), self.assertRaises(InputError):
                model_report(raw(scores))
        for invalid in ([raw([-1, -2]), generated], [generated, raw([-1, -2])],
                        from_predictions(ONE, [OK], name="x", protocol="choice-likelihood"),
                        from_predictions(data, [{"id": "c", "text": "A"}], name="x", protocol="choice-likelihood"),
                        from_predictions(data, [{"id": "c", "option_logprobs": [-1, -2]}], name="x")):
            with self.assertRaises(InputError):
                model_report(invalid)
        with self.assertRaises(InputError):
            from_predictions(ONE, [OK], name="x", protocol="other")
        for settings in (dict(system="hello"), dict(temperature=0)):
            capture = raw([-1, -2])
            capture["runs"][0]["settings"] = settings
            with self.assertRaises(InputError):
                model_report(capture)

    def test_shuffled_runs_and_trials_pair_on_id_and_trial_against_first_run(self):
        base = from_predictions(DATA, [
            OK, dict(id="e", text="x"), dict(id="c", text="A"), dict(OK, trial=2),
            dict(id="c", trial=2, error="timeout"), dict(id="e", trial=2, text="x"),
        ], name="baseline")
        other = from_predictions(dict(DATA, items=DATA["items"][::-1]), [
            dict(id="e", trial=2, text="x"), dict(id="c", trial=2, text="B"), dict(id="n", trial=2, text="1201"),
            dict(id="c", text="b"), dict(id="e", error="timeout"), dict(id="n", text="12,00"),
        ], name="candidate")
        other["runs"].append(dict(base["runs"][0], name="control"))
        first, run, control = model_report([base, other], independent=True)["runs"]
        self.assertIsNone(first["paired"])
        self.assertEqual(run["summary"], dict(total=6, correct=3, wrong=1, invalid=1, errors=1, accuracy=0.5,
                                             coverage=5 / 6, scored_accuracy=3 / 5, macro_accuracy=0.625))
        groups = {g["name"]: g for g in run["groups"]}
        self.assertEqual(groups["math"]["scored_accuracy"], 1 / 3)
        self.assertEqual(groups["logic"]["accuracy"], 1)
        self.assertEqual(run["reliability"], dict(k=2, scenarios=3, any_pass=2, all_pass=1))
        self.assertEqual({(r["id"], r["trial"]): r["change"] for r in run["rows"]}, {
            ("n", 1): "regressed", ("n", 2): "regressed", ("c", 1): "fixed", ("c", 2): "inconclusive",
            ("e", 1): "inconclusive", ("e", 2): "same",
        })
        paired = run["paired"]
        self.assertEqual((paired["comparable"], paired["inconclusive"], paired["fixed"], paired["regressed"],
                          paired["delta_pp"]), (4, 2, 1, 2, -25))
        self.assertEqual((paired["p_exact"], paired["p_reason"]), (None, "repeated_trials"))
        self.assertEqual(control["paired"]["delta_pp"], 0)
        self.assertEqual(control["paired"]["comparable"], 5)

    def test_missing_responses_and_partial_cost_are_never_imputed(self):
        raw = dict(schema="agent-eval.model.v1", dataset=ONE, runs=[
            dict(name="one", predictions=[OK]), dict(name="lost", predictions=[dict(id="n", error="timeout")]),
        ])
        first, lost = model_report(raw)["runs"]
        self.assertEqual(first["usage"], {})
        self.assertIsNone(first["reliability"])
        self.assertIsNone(lost["summary"]["scored_accuracy"])
        self.assertEqual(lost["summary"]["coverage"], 0)
        self.assertIsNone(lost["paired"]["delta_pp"])
        self.assertEqual(lost["paired"]["comparable"], 0)
        self.assertEqual(lost["rows"][0]["error"], "timeout")
        rows = [dict(OK, usage=dict(cost_usd=0.1, input_tokens=0)), dict(id="n", trial=2, text="bad")]
        run, = model_report(from_predictions(ONE, rows, name="one"))["runs"]
        self.assertEqual(run["usage"], dict(cost_usd=dict(n=1, total=0.1, per_success=None),
                                           input_tokens=dict(n=1, total=0)))
        rows[1]["usage"] = dict(cost_usd=0.2)
        run, = model_report(from_predictions(ONE, rows, name="one"))["runs"]
        self.assertAlmostEqual(run["usage"]["cost_usd"]["per_success"], 0.3)

    def test_retry_limit_also_applies_when_attempts_is_missing(self):
        for protocol in ("openai", "gemini", "anthropic", "responses"):
            for calls in (0, 1, 2, 20):
                raw = from_predictions(ONE, [dict(OK, usage=dict(model_calls=calls))], name="test")
                raw["runs"][0].update(protocol=protocol, settings={"retries": 1})
                with self.subTest(protocol=protocol, calls=calls):
                    if calls in (1, 2):
                        self.assertEqual(model_report(raw)["runs"][0]["usage"]["model_calls"]["total"], calls)
                    else:
                        with self.assertRaisesRegex(InputError, "retry limit"):
                            model_report(raw)
        raw = from_predictions(ONE, [dict(OK, usage=dict(model_calls=0))], name="offline")
        self.assertEqual(model_report(raw)["runs"][0]["usage"]["model_calls"]["total"], 0)

    def test_reject_forged_results_ambiguous_rows_and_invalid_counts(self):
        raw = from_predictions(ONE, [OK], name="one")
        for row in (dict(id="n"), dict(OK, id="other"), dict(OK, error="timeout"), dict(id="n", error="private info"),
                    dict(OK, status="correct"), dict(OK, text=True), dict(OK, trial=True), dict(OK, attempts=False),
                    dict(OK, trial=2), dict(OK, usage={"cost_usd": False}), dict(OK, usage={"input_tokens": True}),
                    dict(OK, usage={"input_tokens": -1}), dict(OK, attempts=2, usage={"model_calls": 1})):
            with self.subTest(row=row), self.assertRaises(InputError):
                model_experiment(from_predictions(ONE, [row], name="one"))
        for predictions in ([], [OK, OK]):
            with self.subTest(predictions=predictions), self.assertRaises(InputError):
                model_report(from_predictions(ONE, predictions, name="one"))
        for settings in (dict(repeats=2), dict(temperature=False), dict(top_p=5), dict(timeout=0),
                         dict(max_tokens=-2), dict(retries=0.3), dict(input_price=1), dict(endpoint="hidden")):
            with self.subTest(settings=settings), self.assertRaises(InputError):
                model_report(dict(raw, runs=[dict(raw["runs"][0], settings=settings)]))
        with self.assertRaises(InputError):
            model_report(model_report(raw))

    def test_alignment_rejects_changed_keys_duplicates_and_unbalanced_trials(self):
        first = from_predictions(ONE, [OK], name="base")
        changed = dict(ONE, items=[dict(NUMBER, answer="1")])
        for invalid in (dict(first, dataset=changed), [first, first],
                        [first, from_predictions(changed, [OK], name="other")],
                        [first, from_predictions(ONE, [OK, dict(OK, trial=2)], name="other")]):
            with self.subTest(invalid=invalid), self.assertRaises(InputError):
                model_report(invalid)

    def test_exported_traces_rescore_actual_answer_and_preserve_error(self):
        raw = from_predictions(ONE, [OK, dict(id="n", trial=2, error="timeout")], name="one")
        traces = json.loads(json.dumps(model_experiment(raw)))
        result = experiment(traces, lang="en")["reports"][0]
        passed, unknown = [row["candidate"] for row in result["rows"]]
        self.assertEqual((passed["status"], passed["checks"][0]["evidence"]), ("pass", [2]))
        self.assertEqual((unknown["status"], unknown["complete"]), ("unknown", False))
        case = traces["variants"][0]["cases"][0]
        duplicate = dict(case["events"][1], data={"text": "wrong"})
        self.assertEqual(evaluate(dict(case, events=[*case["events"], duplicate]))["status"], "fail")
        case["events"][1]["data"]["text"] = "1200 or 1201"
        self.assertEqual(evaluate(case)["status"], "fail")
        case["events"][1]["data"].clear()
        self.assertEqual(evaluate(case)["status"], "unknown")
        case["events"][0]["data"]["text"] = "1200"
        for where in (dict(type="user", turn=1), dict(type="answer", turn=True), dict(type="answer"),
                      {"type": "answer", "turn": 1, "data.text": "1200"}):
            case["checks"][0]["where"] = where
            with self.subTest(where=where), self.assertRaises(ValueError):
                evaluate(case)

    def test_demo_choice_requires_just_the_letter(self):
        demo = load_demo()
        base, other = model_report(demo)["runs"]
        before, after = [next(row for row in run["rows"] if row["id"] == "m12") for run in (base, other)]
        self.assertEqual((before["answer"], before["text"], before["status"]), ("B", "B", "correct"))
        self.assertEqual((after["text"], after["status"], after["change"]),
                         ("B. At least one test failed.", "invalid", "regressed"))

"""Capture conversations for local replay. Only an explicit call contacts a model."""

from .models import _model_url, chat, model_error_code
from .runner import run_cases


def record(scenarios, *, endpoint, model, api_key=None, protocol="openai",
           max_tokens=256, timeout=60, repeats=1):
    """Run fresh conversations. Only text and previous replies go to the model.

    Endpoints and secrets come from the caller. Usage requires full turn coverage.
    """
    _model_url(endpoint, model, api_key, protocol, timeout, max_tokens)
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("Provide a nonempty list of scenarios")
    for case in scenarios:
        if not isinstance(case, dict) or case.keys() != {"id", "title", "group", "checks", "turns"}:
            raise ValueError("Expected id, title, group, checks and turns")
        if not isinstance(case["turns"], list) or any(
            not isinstance(turn, dict) or turn.keys() != {"text"} for turn in case["turns"]
        ):
            raise ValueError("Expected text-only turns")
    trials = []

    def conversation(session):
        messages = []
        totals = {}
        trial = {"usage": totals}
        trials.append(trial)

        def answer(turn):
            messages.append({"role": "user", "content": turn["text"]})
            try:
                reply = chat(messages, endpoint=endpoint, model=model, api_key=api_key,
                             protocol=protocol, max_tokens=max_tokens, timeout=timeout)
            except (ValueError, RuntimeError) as exc:
                trial["model_error"] = model_error_code(exc)
                raise
            messages.append({"role": "assistant", "content": reply["text"]})
            observed = reply["usage"]
            if session.turn == 1:
                totals.update(observed)
            else:
                for key in list(totals):
                    if key in observed:
                        totals[key] += observed[key]
                    else:
                        del totals[key]
            return reply["text"]

        return answer

    rows = run_cases(scenarios, conversation, repeats=repeats)
    for row, trial in zip(rows, trials, strict=True):
        if row.get("complete", True):
            row["usage"] = trial["usage"]
        elif "model_error" in trial:
            row["events"][-1]["data"]["model_error"] = trial["model_error"]
    return rows

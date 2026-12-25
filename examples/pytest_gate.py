"""Optional pytest adapter. Run explicitly with pytest examples/pytest_gate.py."""
import os
from pathlib import Path

import pytest

from agent_eval import experiment
from agent_eval.reporting import candidates
from agent_eval.inputs import loads

path = Path(os.getenv("EVAL_DATASET", str(Path(__file__).with_name("messages.json"))))
result = experiment(loads(path.read_bytes()))
cases = []
for config, run in candidates(result):
    name = config["name"]
    for row in run["rows"]:
        label = f"{name}/{row['id']}" if len(result["reports"]) > 1 else row["id"]
        cases.append(pytest.param(row, id=label))


@pytest.mark.parametrize("row", cases)
def test_agent_case(row):
    verdict = row["candidate"]
    if verdict["status"] != "pass":
        issues = [c["id"] + " " + c["status"] + " " + str(c["evidence"])
                  for c in verdict["checks"] if c["status"] != "pass"]
        pytest.fail(verdict["status"] + " | " + " | ".join(issues), pytrace=False)

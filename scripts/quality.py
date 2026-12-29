"""Run from a checkout with Node 24+ and a non-editable test install.

python -m pip install '.[test]' coverage==7.13.4 ruff==0.17.8
python -m pip install --require-hashes -r docs/requirements-site.txt
python scripts/quality.py
python -I scripts/quality.py --installed  # Only check an installed wheel.
"""

import json
import os
import re
import subprocess
import sys
import sysconfig
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REPORTS = Path("reports/quality")


def check_install(folder):
    """Run the installed entry point outside the checkout, including both gate outcomes."""
    executable = Path(sysconfig.get_path("scripts")) / (
        "agent-eval.exe" if os.name == "nt" else "agent-eval"
    )
    package = Path(sysconfig.get_path("purelib")) / "agent_eval"
    source = ROOT / "agent_eval"
    assets = {
        "ui/" + path.name
        for path in (source / "ui").iterdir()
        if path.suffix in {".js", ".css", ".svg"}
    }
    references = set()
    for page in ("ui/index.html", "ui/models.html"):
        html = (package / page).read_text(encoding="utf-8")
        assert html == (source / page).read_text(encoding="utf-8"), page
        for name in re.findall(r'(?:href|src)="(/[^"]+\.(?:css|js|svg))"', html):
            references.add("ui" + name)
    assert assets == references, assets ^ references
    for asset in (
        *sorted(assets),
        "model_demo.json",
        "language_demo.json",
        "team.json",
        "datasets/cli-regression.json",
        "datasets/creative-prompts.json",
    ):
        assert (package / asset).read_bytes() == (source / asset).read_bytes(), asset

    def cli(*args, code=0):
        result = subprocess.run(
            [executable, *args],
            cwd=folder,
            env={**os.environ, "PYTHONPATH": ""},
            capture_output=True,
            encoding="utf-8",
        )
        if result.returncode != code:
            raise SystemExit(
                f"{args} expected exit {code}, got {result.returncode}\n{result.stderr}"
            )
        return result.stdout

    assert json.loads(cli("score"))["summary"]["pass"] == 5
    assert "environment (fail) #2" in cli("score", "--summary")
    cli("score", ROOT / "examples/messages.json", "--gate")
    handoff = cli(
        "score", "--example", "handoff", "--lang", "en", "--summary", "--gate", code=1
    )
    assert "| HO-01 | fail | 90.91 | regressed | binding (fail) #2 #4 |" in handoff
    invalid = folder / "invalid.json"
    invalid.write_text("[]", encoding="utf-8")
    cli("score", invalid, "--gate", code=2)

    order = json.loads(cli("compare", "--example", "order"))
    assert [r["summary"]["pass"] for r in order["reports"]] == [9, 4, 12, 13]
    pair = json.loads(
        cli(
            "analyze",
            "--example",
            "order",
            "--lang",
            "en",
            "--baseline",
            "ORDER-03",
            "--candidate",
            "ORDER-04",
        )
    )["paired"]
    assert (pair["fixed"], pair["regressed"]) == (4, 3)
    assert "| SWARM-08 | 7/8 |" in cli("compare", package / "swarm.json", "--summary")
    assert len(json.loads(cli("compare", package / "swarm.json"))["reports"]) == 8

    team = json.loads(
        cli(
            "analyze",
            "--example",
            "team",
            "--baseline",
            "single",
            "--candidate",
            "parallel",
        )
    )
    value = team["team_value"]
    assert value["paired"]["gained"] == value["paired"]["lost"] == 1
    assert value["usage"]["input_tokens"]["delta"] == 1938
    assert (
        json.loads(cli("score", ROOT / "examples/recorded.json", "--gate"))["summary"][
            "pass"
        ]
        == 2
    )
    cli("record", "--help")
    model_file = folder / "model.json"
    cli("model", "demo", "--output", model_file)
    result = json.loads(cli("model", "score", model_file))
    assert result["dataset"]["count"] == 12 and len(result["runs"]) == 2
    ppl = json.loads(cli("model", "ppl"))
    assert ppl["model"].startswith("SmolLM2-135M@") and ppl["tokens"] == 111
    choices = json.loads(cli("model", "score", ROOT / "examples/smollm2-options.json"))
    assert choices["runs"][0]["summary"]["coverage"] == 0.5

    retry = folder / "retry.json"
    retry.write_bytes(
        subprocess.check_output(
            [sys.executable, "-I", "-m", "agent_eval.retry"], cwd=folder
        )
    )
    summary = cli("compare", retry, "--summary", "--gate", code=1)
    assert "| 先查再重试 | 3/3 |" in summary and "BLOCK (2/3 blocked" in summary


def check_source():
    os.chdir(ROOT)
    REPORTS.mkdir(parents=True, exist_ok=True)
    os.environ["COVERAGE_FILE"] = str(REPORTS / ".coverage")
    os.environ["EVAL_DATASET"] = str(ROOT / "examples/messages.json")
    python = [sys.executable, "-m"]
    coverage = [*python, "coverage"]
    subprocess.run(
        [
            *python,
            "ruff",
            "check",
            "--isolated",
            "--target-version",
            "py310",
            "--select",
            "E4,E7,E9,F",
            "agent_eval",
            "benchmarks",
            "examples",
            "integrations",
            "scripts",
            "tests",
        ],
        check=True,
    )
    for script in sorted(Path("agent_eval/ui").glob("*.js")):
        subprocess.run(["node", "--check", script], check=True)
    tests = sorted(Path("tests").glob("*.test.cjs"))
    if not tests:
        raise SystemExit("No workbench tests found")
    subprocess.run(["node", "--test", *tests], check=True)
    # Keep the order of set iteration stable when comparing branch reports.
    subprocess.run(
        [
            *coverage,
            "run",
            "--branch",
            "--source=agent_eval",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-v",
        ],
        env={**os.environ, "PYTHONHASHSEED": "1"},
        check=True,
    )
    subprocess.run([*coverage, "report", "--show-missing"], check=True)
    subprocess.run([*coverage, "xml", "-o", REPORTS / "coverage.xml"], check=True)
    subprocess.run([*coverage, "html", "-d", REPORTS / "html"], check=True)
    subprocess.run(
        [
            *python,
            "pytest",
            "examples/pytest_gate.py",
            f"--junitxml={REPORTS}/results.xml",
        ],
        check=True,
    )
    print(f"Source checks passed. Reports in {REPORTS}")


def main():
    if not sys.argv[1:]:
        check_source()
    elif sys.argv[1:] != ["--installed"]:
        raise SystemExit("Usage: python scripts/quality.py [--installed]")
    with TemporaryDirectory() as folder:
        check_install(Path(folder))
    print("Installed CLI and workbench assets passed.")


if __name__ == "__main__":
    main()

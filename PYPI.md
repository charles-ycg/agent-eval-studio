# Agent Eval Studio

Compare models, individual agents and teams on the same tasks. Open a failed
case to see which tool ran, what it returned and whether the next agent used
the right result. Replay saved runs locally without an API key.

**This is the Python distribution of [charles-ycg/agent-eval-studio](https://github.com/charles-ycg/agent-eval-studio).**
Its package name is `agent-eval-workbench`. The separate `agent-eval-studio`
project on PyPI uses the same `agent_eval` import and `agent-eval` command.
Install in a fresh environment to keep the two projects separate.

## Try a simulated handoff

Use Python 3.10 or newer. Download `agent_eval_workbench-0.6.0-py3-none-any.whl` from the
[GitHub release](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0). On macOS or Linux, run these commands
in the directory containing the downloaded file.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./agent_eval_workbench-0.6.0-py3-none-any.whl
.venv/bin/agent-eval score --example handoff --summary --lang en
.venv/bin/agent-eval serve --db :memory: --lang en
```

On Windows, use `py -3`, `.venv\Scripts\python.exe` and `.venv\Scripts\agent-eval.exe`.
Open the printed local address and choose **Parallel pickups** in **Examples**.
In the candidate run for `HO-01`, step 2 requests `R-17` but its receipt at
step 4 names `R-42`. In `HO-02`, the receipts arrive out of order and still
match their requests. Stop the server with Ctrl+C. The in-memory session
discards saved runs on exit.

## Compare agents and models

```sh
.venv/bin/agent-eval compare --example team --summary --lang en
.venv/bin/agent-eval model score --summary --lang en
```

The core package includes the `agent_eval` Python SDK,
CLI, local workbench and recorded examples. Optional framework integrations,
benchmark scripts and their dependencies live in the source repository.

[English guide](https://github.com/charles-ycg/agent-eval-studio/blob/main/README.en.md)
· [中文指南](https://github.com/charles-ycg/agent-eval-studio/blob/main/README_CN.md)
· [Report an issue](https://github.com/charles-ycg/agent-eval-studio/issues)
· [MIT license](https://github.com/charles-ycg/agent-eval-studio/blob/main/LICENSE)

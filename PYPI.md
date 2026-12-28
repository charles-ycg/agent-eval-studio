# Agent Eval Studio

Agent workflow reliability evaluation and regression testing with a visual
workbench. Compare single-agent, sequential and parallel runs; verify actual
outcomes, match tool requests with receipts by call ID, and replay the evidence
behind regressions.

**This distribution belongs to [charles-ycg/agent-eval-studio](https://github.com/charles-ycg/agent-eval-studio).**
The PyPI project named agent-eval-studio is a different distribution.

[Try the public interactive demo](https://agent-eval-studio-demo.tut65069.chatgpt.site)
· [English guide](https://github.com/charles-ycg/agent-eval-studio/blob/main/README.en.md)
· [中文指南](https://github.com/charles-ycg/agent-eval-studio/blob/main/README_CN.md)

## Install in an isolated Python environment

Python 3.10+. Use a fresh environment because other distributions may expose
the same agent-eval command or agent_eval import.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install agent-eval-workbench==0.5.1
.venv/bin/agent-eval score --example handoff --lang en --summary
.venv/bin/agent-eval serve --db :memory: --lang en
```

On Windows use `.venv\Scripts\python.exe` and `.venv\Scripts\agent-eval.exe`.
Open the printed loopback URL. HO-01 deliberately fails on a crossed receipt;
HO-02 passes despite a different arrival order; HO-03 has missing evidence.
No API key or model is required to replay the bundled examples. The SDK import
remains `agent_eval`.

[Repository and issue tracker](https://github.com/charles-ycg/agent-eval-studio/issues)
· [MIT license](https://github.com/charles-ycg/agent-eval-studio/blob/main/LICENSE)

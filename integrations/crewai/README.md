# CrewAI · Same answer, different study

Can a reviewer give the right percentage from the wrong study? In [CR-01](sample.json), the user asks for the recall in **R-17**. Both synthetic studies have 80% recall. Changing just the review task’s [context](https://docs.crewai.com/en/concepts/tasks) makes a final-answer check miss the regression.

| Event | Baseline | Candidate |
| --- | --- | --- |
| #2 · Researcher transcribes R-17 | 8/10 | 8/10 |
| #3 · Archivist transcribes R-42 | 16/20 | 16/20 |
| #4 · Reviewer receives | **R-17 · 8/10** | **R-42 · 16/20** |
| #5 · Reviewer answers | 80% | 80% |
| Checks passed | 5/5 | 4/5 |

## Replay offline · 离线重评

From the source root, use Python 3.10+ and the standard library. 在源码根目录运行，无需安装 CrewAI。

```sh
python3 -m agent_eval compare integrations/crewai/sample.json --lang en --summary
python3 -m agent_eval score integrations/crewai/sample.json --lang en --summary
python3 -m unittest tests.test_crewai -v
```

Expect one regression, `handoff (fail) #2 #4`. Add `--gate` to either CLI command for exit code **1**. For a visual comparison, open the recording with **Import JSON** in the [workbench](../../docs/format.en.md#import-an-existing-trace).

两组都答对了 80%。候选版把归档研究 R-42 传给了汇总者，只有交接检查失败。在 `score` 命令中去掉 `--lang en --summary` 可查看中文判定理由。在工作台用「导入 JSON」打开样本，对比第 2 和第 4 个事件。试着在副本中删除第 4 个事件的 `data.text`，交接会变成 `unknown`，门禁仍会拦截。

## Recollect with CrewAI · 重新采集

Tested with CPython 3.12.7 and [CrewAI 1.15.54](https://pypi.org/project/crewai/1.15.54/). Only this step needs the SDK. Use a separate environment with [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.12 .venv/crewai
uv pip install --python .venv/crewai/bin/python --only-binary=:all: crewai==1.15.54
.venv/crewai/bin/python -m integrations.crewai.smoke > .venv/crewai/run.json
diff -u integrations/crewai/sample.json .venv/crewai/run.json
```

[smoke.py](smoke.py) runs two [sequential crews](https://docs.crewai.com/en/learn/sequential-process). Events #2, #3 and #5 come from [CrewOutput.tasks_output](https://docs.crewai.com/en/concepts/crews). A scripted [BaseLLM](https://docs.crewai.com/en/learn/custom-llm) records the single note in the reviewer’s actual input at #4 and computes the percentage from it. The `handoff` rule compares the full note and checks both roles in one turn. A missing note field leaves the verdict inconclusive.

This exporter covers this three-task text workflow only. It disables [telemetry](https://docs.crewai.com/en/telemetry) and [tracing](https://docs.crewai.com/en/observability/tracing) before importing CrewAI. After installation, no network, API key, model service or tool is needed. The experiment tests an injected workflow error. It gives no estimate of model quality or how often this happens.

上面第二组命令在独立环境中安装固定版本。安装后可离线运行，`diff` 预期无输出。CrewAI 真实执行三个串行任务，本地脚本模型从汇总者收到的文本中提取研究记录并计算百分比。采集前关闭遥测和追踪，无需密钥，也不调用外部模型或工具。示例只覆盖这一条合成流程，验证的是人为设置的交接错误。

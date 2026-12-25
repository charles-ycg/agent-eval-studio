# Microsoft AutoGen · Same percentage, wrong cohort

Can an analyst pass the wrong data to a reporter and still get the right answer?
In [AG-01](sample.json), the user asks for cohort A's conversion rate. The two
cohorts have the same rate. Changing only the configured handoff message gives
two runs of one synthetic task.

| Run / 运行 | Analyst → Reporter | Reply / 答复 | Checks passed / 通过项 | Gate / 门禁 |
| --- | --- | --- | --- | --- |
| Baseline / 基线 | A, 3 of 12 | 25% | 7/7 | Pass |
| Candidate / 候选 | B, 5 of 20 | 25% | 6/7 | Block |

## Replay with Python 3.10+ / 标准库离线重评

From the source root, run these commands or import [sample.json](sample.json)
in the workbench. No AutoGen installation is needed for replay.

```sh
python3 -B -m agent_eval score integrations/autogen/sample.json --lang en --summary
python3 -B -m unittest tests.test_autogen -v
```

Expect `AG-01` to show `regressed` and `cohort (fail) #4`. Adding `--gate`
to the score command returns exit code 1. The transfer tool succeeds (#2–3,
same call ID), but the handoff (#4) specifies B. Reporter's actual client input
(#5) contains the same B message. Delivery passes. The reply (#6) passes too.
[Offline tests](../../tests/test_autogen.py) also cover lost evidence, a wrong
recipient, a changed client input and an early or duplicate reply.

在源码根目录执行上面的命令，或将样本导入工作台。用户要 A 组，候选版却在
第 4 条交接消息中发了 B 组。第 5 条来自接收方的实际输入，证明 B 组消息已送达。
最终答复相同，只有 `cohort` 失败。评分命令加 `--gate` 后按预期退出 1。

## Regenerate with AgentChat / 用原生框架重新采集

Tested on Python 3.13.1 with [Microsoft AutoGen 0.7.5](https://github.com/microsoft/autogen/releases/tag/python-v0.7.5).
The upstream repository is archived. Install the [pinned SDK packages](requirements.txt)
in a separate environment. After installation the example runs offline.

```sh
python3 -m venv .venv/autogen
.venv/autogen/bin/python -m pip install -r integrations/autogen/requirements.txt
.venv/autogen/bin/python -B -m integrations.autogen.run > .venv/autogen/run.json
diff -u integrations/autogen/sample.json .venv/autogen/run.json
```

[The exporter](run.py) runs two `AssistantAgent` participants in
[AgentChat Swarm](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/swarm.html).
It maps five team messages to [SDK events](../../docs/format.en.md) and adds
#5 from [ReplayChatCompletionClient.create_calls](https://microsoft.github.io/autogen/stable/reference/python/autogen_ext.models.replay.html).
Each run uses two local replay calls, one built-in handoff tool and zero model
inferences (`usage.model_calls`). Tracing is disabled. The fixed responses
cannot establish whether a model used the context. No billable tokens or
latency estimates are reported.

上游仓库已归档。以上命令在独立环境安装固定版本，重新运行后 `diff` 应无输出。
每次运行由两个智能体各调用一次本地回放客户端，框架执行一次交接，关闭追踪，
实际模型推理为 0。示例仅覆盖单次交接和文本答复。错组来自示例配置，
不能据此推断框架缺陷、模型能力或接收方如何使用上下文。

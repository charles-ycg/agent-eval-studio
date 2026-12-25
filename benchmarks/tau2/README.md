# Is a passing environment check enough?

[中文结论](#转人工与环境检查) · [Recorded results](results.json) · [Replay code](run.py) · [Synthetic unit tests](../../tests/test_tau2.py)

In the [June 2025 τ²-Bench Telecom archive](https://github.com/sierra-research/tau2-bench/blob/9daa383b5fe51615248e320759c86a9e100ba5fa/data/tau2/results/final/README.md), the assistant and a simulated user both operate tools in a shared environment. We replayed their recorded calls. The [paper](https://arxiv.org/abs/2506.07982v1) describes the simulation. This is historical data from before the task revisions in v1.0.

## 80 runs requiring a transfer

Select all 20 tasks with `ACTION` in `reward_basis`. Each requires a request for a human transfer and a service-state assertion. Keep all four trials of each task.

| Recorded service assertion | Transfer requested | No transfer requested |
| --- | ---: | ---: |
| Met | 49 | 25 |
| Unmet | 0 | 6 |

Checking service state alone would accept **25 extra runs**. Studio checked for a transfer call, paired tool requests with receipts by ID and caller, and reused the recorded service assertion. All 80 decisions agreed with the archived rewards. Across 20 tasks, **18 passed at least once and 6 passed all four trials**.

The request proves that a transfer was attempted. These records do not establish that a person took over. The archive supplies the environment verdict. We did not run the simulator, rerun the models or independently reconstruct service state.

## Reproduce

From the source root, download one public JSON file from [Sierra Research](https://github.com/sierra-research/tau2-bench/tree/37199f36924c8896f5e048360691f8476cd89ba1). The replay checks the SHA-256 digest before parsing. The Python code runs offline and needs no external packages.

```sh
mkdir -p runs
curl -fL https://raw.githubusercontent.com/sierra-research/tau2-bench/37199f36924c8896f5e048360691f8476cd89ba1/data/tau2/results/final/gpt-4.1-2025-04-14_telecom_default_gpt-4.1-2025-04-14_4trials.json -o runs/telecom.json
python3 -m benchmarks.tau2.run runs/telecom.json > runs/results.json
diff -u benchmarks/tau2/results.json runs/results.json
python3 -m benchmarks.tau2.run runs/telecom.json --transfers > runs/transfers.json
python3 -m agent_eval serve runs/transfers.json --lang en --db :memory:
```

Open the printed link and search for **T08-1**. The recorded state check at event #13 passed. No request for a human transfer appears. **Breakdown** shows 49/80 passing for the assistant and 74/80 for the environment.

The local projection uses task numbers in archive order and trial numbers starting at 1. Each tool event keeps its source message position, caller and a run-local alias for the call ID. The projection omits dialogue, arguments, tool output text, raw IDs and action labels. Keep the source archive outside version control.

## All 456 runs

The file contains 114 tasks, 8,628 requests and 8,625 receipts. The `chain` check found ordered pairs with matching callers in all 453 completed runs. Three runs ended at the step limit, each missing one receipt. We mark those incomplete and exclude their nine unlabeled reference actions from the table.

For each remaining action, we built an `exists` check from its task definition and scored the recorded tool requests before consulting `reward_info.action_checks`. Each row uses the same **2,055 archived action labels**. A single call can match multiple expectations. These labels are programmatic judgments and are correlated within trials.

| Criterion | Both matched | Studio only | Archive only | Neither |
| --- | ---: | ---: | ---: | ---: |
| Tool name | 1,581 | 4 | 0 | 470 |
| Name, caller and strict arguments | 1,453 | 0 | 128 | 474 |
| Same, with one numeric field normalized | 1,581 | 0 | 0 | 474 |

- **Name only** accepts four more actions, including two `enable_roaming` calls with different arguments.
- **Strict** compares the calling role and the entire argument object when `compare_args` is null. An empty list ignores arguments. The 128 differences occur on `refuel_data`. Studio distinguishes integer and floating-point JSON values.
- **Normalized** converts integers to floats only for `refuel_data.gb_amount` in this adapter. The shared engine keeps its original type rules. The agreement figures apply to this archive. Measuring accuracy in production requires separate labels.

The [public matcher](https://github.com/sierra-research/tau2-bench/blob/37199f36924c8896f5e048360691f8476cd89ba1/src/tau2/data_model/tasks.py#L165-L182) uses Python equality and, for null `compare_args`, keys from the actual call. The [action evaluator](https://github.com/sierra-research/tau2-bench/blob/37199f36924c8896f5e048360691f8476cd89ba1/src/tau2/evaluator/evaluator_action.py#L60-L89) searches calls made by both roles. The archived run names a different code revision. Our reference is the saved label. No tool name was shared across roles here, so this comparison cannot isolate caller checks. Only the 20 transfer tasks count actions toward final reward.

## 转人工与环境检查

[论文原始记录](https://arxiv.org/abs/2506.07982v1)中，用户由模型模拟。114 题各 4 次，453 次完成，3 次中断。按任务定义选出必须转人工的 20 题，80 次里环境检查通过 74 次，其中 25 次缺少转人工请求，最终通过 49 次。18 题至少通过一次，6 题四次都通过。

运行上面的命令后搜索 `T08-1`。第 13 步记录的环境检查通过，但整条轨迹没有转人工请求。这里复用了上游环境断言，核验了是否发起请求，无法证明真人接手。全量动作对照还显示，只按工具名比会多认 4 项，严格区分整数和浮点数会少认 128 项。统一流量字段的数值类型后，2,055 项判定与归档标签一致。动作标签由程序生成，同一题的多次运行不能当作独立样本。

# When can the right answer hide a misplaced result?

On **279 of 500** tasks, swapping two workers’ results still produced the published answer. The trace check flagged all 500 swaps. If your workflow requires each result to go back to its assigned slot, test that contract separately from answer quality.

[Recorded counts and file hashes](results.json) · [Runner](run.py) · [Offline tests](../../tests/test_public_tasks.py) · [中文](#中文复现)

## Paired results

We used all 250 [Word Sorting](https://github.com/google/BIG-bench/tree/main/bigbench/benchmark_tasks/word_sorting) and 250 [Dyck Languages](https://github.com/google/BIG-bench/tree/main/bigbench/benchmark_tasks/dyck_languages) examples from the [BIG-Bench Hard (BBH) release](https://github.com/suzgunmirac/BIG-Bench-Hard/tree/9ee07bd481feebf959a6b59d61ea57bdcf30964d/bbh). The two tasks let us compare a merge that ignores input order with one that depends on it. Each row uses the same 500 inputs once.

| Program | Exact words | Exact brackets | Placement failures | Exact despite failure | All checks pass | Delegated jobs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| single | 250/250 | 250/250 | 0 | 0 | 500/500 | 0 |
| serial | 250/250 | 250/250 | 0 | 0 | 500/500 | 1,000 |
| parallel | 250/250 | 250/250 | 0 | 0 | 500/500 | 1,000 |
| parallel-positional (injected fault) | 250/250 | 29/250 | 500 | 279 | 0/500 | 1,000 |

**Why 279?** Merging two sorted lists returns the same words in either order. Brackets must close in sequence. Swapping the halves changed 221 completions and left 29 unchanged. Exact answers alone exposed 221/500 swaps. The other 250 + 29 met the answer requirement but violated our slot requirement. A sorting application that allows interchangeable inputs could omit that requirement.

## What ran

The [original study](https://arxiv.org/abs/2210.09261) evaluated prompted language models. Here the task name selects a deterministic Python algorithm. The adapter gets the original input and splits the items after the last colon at `floor(n/2)`. Each half is sorted, or reduced by removing matched bracket pairs. The coordinator merges sorted words or combines the unmatched brackets and computes the missing suffix. Invalid prefixes count as wrong answers. Only the scorer sees the target.

- **Single** runs both jobs locally. **Serial** calls two named workers in sequence. Each runs the same code.
- **Parallel** submits both jobs to a two-thread pool. A barrier puts both workers in flight. The coordinator deliberately reads the right result first, then uses the request IDs to restore order.
- **Parallel-positional** repeats the same delivery schedule and consumes results in delivery order. This is a fault control. Delivery order is imposed independently of CPU completion time.

Studio checks for one job per input half, two jobs total, matching worker and slot by call ID, placement of the same payload in the assigned slot, and one exact reply after both results are consumed. `hidden` counts cases passing `exact` and failing `placement`. The summary stops on incomplete traces or unknown checks. Delegations count jobs assigned outside the coordinator. The 2,000 runs describe these two tasks and this schedule. They provide no official BBH score, model ranking, latency comparison or production fault rate.

## Reproduce from source

Python 3.10+ and the standard library suffice. Download only the two JSON files. The runner verifies SHA-256 before parsing and works offline.

```sh
mkdir -p runs/bbh
base=https://raw.githubusercontent.com/suzgunmirac/BIG-Bench-Hard/9ee07bd481feebf959a6b59d61ea57bdcf30964d/bbh
curl -fsS "$base/word_sorting.json" -o runs/bbh/word_sorting.json
curl -fsS "$base/dyck_languages.json" -o runs/bbh/dyck_languages.json
python3 -B -m benchmarks.public_tasks.run runs/bbh > runs/bbh/counts.json
diff -u benchmarks/public_tasks/results.json runs/bbh/counts.json
python3 -B -m unittest tests.test_public_tasks
```

To inspect the first three examples per task, run the commands below. The last row should show **BLOCK**. Import the preview into the workbench with **Import JSON**. On `word_sorting-001`, compare events #4 and #6. The right result is used on the left. Event #8 still matches the target. On `dyck_languages-002`, the same mistake changes the answer.

```sh
python3 -B -m benchmarks.public_tasks.run runs/bbh --preview > runs/bbh/preview.json
python3 -B -m agent_eval compare runs/bbh/preview.json --lang en --summary
```

The [BBH repository license](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/9ee07bd481feebf959a6b59d61ea57bdcf30964d/LICENSE) is MIT, © 2022 suzgunmirac. The original [BIG-bench repository](https://github.com/google/BIG-bench/blob/main/LICENSE) uses Apache-2.0. This directory contains aggregate results, original code and documentation. Keep downloads and previews local. Previews include questions, targets and the [upstream warning against training use](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/main/bbh/README.md).

## 中文复现

固定版本的 BBH 词序排列和括号补全各取全部 250 题。三种正常组织各通过 500/500。并行组用两个线程，同时派发，固定先取右侧结果，再按调用编号归位。故障对照组直接按接收顺序合并，500 题都放错位置，其中 250 道排序题和 29 道括号题仍答对。若业务要求结果回到指定位置，只看答案会漏掉这 279 次错接。

在源码根目录执行第一组命令下载两份 JSON，校验后可离线复跑。`diff` 应无输出。第二组命令取每类开头 3 题，预期故障组 0/6。用工作台“导入 JSON”打开预览，查看 `word_sorting-001` 第 4、6 步。两份下载和预览含原题，请留在本地，勿用于训练。实验采用确定性程序，分片和交接规则由本项目添加，结果仅说明固定调度下的行为，不代表模型能力、官方成绩或真实故障率。

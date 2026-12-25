# Handoff checker scoreboard · Interleaving v1

Can a checker spot a receipt for the wrong ticket and still accept two valid
receipts that arrive in reverse order? Run from a source checkout with Python
3.10+ and the standard library. All four [checkers](../interleaving/run.py)
run locally on the same [648 synthetic traces](../interleaving/README.md).

```sh
python3 -B -m benchmarks.scoreboard.run
python3 -B -m benchmarks.scoreboard.run --families
python3 -B -m unittest tests.test_interleaving tests.test_scoreboard
```

Interleaving v1 · Corpus SHA-256 `9cd8a9532ba0f886d88e1d4e3025e0090a5943f35968c6e4feb4613acfda063b`

| Method | Exact | Fail → pass | Pass → fail | Known → unknown | Unknown → pass | Unknown → fail |
|---|---:|---:|---:|---:|---:|---:|
| chain | 648/648 | 0/216 | 0/216 | 0/432 | 0/216 | 0/216 |
| handwritten | 648/648 | 0/216 | 0/216 | 0/432 | 0/216 | 0/216 |
| global+count | 468/648 | 12/216 | 72/216 | 0/432 | 48/216 | 48/216 |
| global | 376/648 | 104/216 | 72/216 | 0/432 | 48/216 | 48/216 |

Arrows read **expected → predicted**. Exact counts all matching verdicts,
including justified `unknown`, with one prediction per trace. Ties are alphabetical.
The 432 known cases split evenly between valid and broken handoffs. The other
216 lack evidence. An always-`unknown` checker gets 216 exact matches and
abstains on 432/432 known cases.

**Where the 12 false passes come from.** The first request and receipt match.
A second request for `T-815` gets a successful receipt for `T-403` under the
same call ID. Counting two requests and two receipts misses that mismatch.
In `--families`, read each cell as pass/fail/unknown counts. For `global+count`,
`cross-ticket` gives 8/16/0 and `reversed` gives 4/20/0. The two methods tied
at 648 check each call separately. No independent ticket database is observed.

## Try a new checker

Export one JSON object per line. Pass only `trace` (events and capture flag
`complete`) to the checker. Copy `id` unchanged to its prediction. This example
replays the handwritten baseline so you can verify the interface.

```sh
mkdir -p runs
python3 -B -m benchmarks.scoreboard.run --export > runs/inputs.jsonl
python3 -B - <<'PY' > runs/replay.jsonl
import json
from benchmarks.interleaving.run import handwritten as check

with open("runs/inputs.jsonl", encoding="utf-8") as inputs:
    for line in inputs:
        row = json.loads(line)
        print(json.dumps({"id": row["id"], "verdict": check(row["trace"])}))
PY
python3 -B -m benchmarks.scoreboard.run --entry replay runs/replay.jsonl
```

Expect `file/replay` to tie `handwritten`. Replace `check` with your method.
Repeat `--entry NAME JSONL` to compare files or add `--families` for diagnosis.
The scorer reads data only. It rejects missing, duplicate or foreign IDs,
extra fields and verdicts outside `pass`, `fail`, `unknown`. A failed run needs
a rerun. Reserve `unknown` for insufficient trace evidence.

## Reproduce or contribute

- The [runner](run.py) sorts by SHA-256 of compact, key-sorted trace JSON.
  This removes the generator's repeating label order. IDs include `complete`.
  The corpus digest above pins the sorted list of
  `[id, expected, family]` triples using the same JSON encoding.
- Labels and fault names stay out of the exported inputs. The generator is
  public. Keep IDs, row order, other traces, labels and answer lookups out of
  checker logic. Related templates and one fault per broken trace limit these
  results to this fixture. Claims about unseen tasks need a separate
  [held-out evaluation](https://arxiv.org/html/2407.01502v1#S5).
- Follow [Contributing](../../CONTRIBUTING.md). Supply inspectable code,
  revision, Python and dependency versions, options, reproduction commands,
  prediction file checksum and a test for a missed fault or evidence gap.
  Disclose tuning on this set. Local `file/` rows are unverified.
- For a published row, reviewers reproduce predictions independently and
  compare by ID. Add the reviewed offline checker to `METHODS`, extend the
  [confusion matrices](../../tests/test_interleaving.py), replace the table
  with the first command's output and rerun both test modules. Changes to
  traces or labels require a new benchmark version and a rerun of every row.

## 中文要点

榜单只比较交接检查方法。按调用编号核对每笔工单的两种方法并列。
只看首对再核数量会误放 12/216、误拦 72/216，还会对 96/216 条缺证轨迹
强行下结论。用 `--export` 导出无标签输入，用 `--entry` 加入本地预测，
用 `--families` 核对各类错误。样本公开且共享模板，不能据此推算线上错误率或模型排名。

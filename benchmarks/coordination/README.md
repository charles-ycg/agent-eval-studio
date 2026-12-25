# When does splitting a job save work?

Two photography kits must be reserved together. A planner expands both kits into parts, submits one all-or-nothing request, then tells the customer what happened. Three deterministic Python programs run the same eight tasks through Studio's `run_cases`. They use a local catalog and inventory. No model, key or network is involved.

## Reproduce and replay

From the source root with Python 3.10+ and the standard library, run

```sh
python3 -B -m benchmarks.coordination.run
python3 -B -m unittest tests.test_coordination
mkdir -p reports
python3 -B -m benchmarks.coordination.run --json > reports/coordination.json
python3 -B -m agent_eval compare reports/coordination.json --lang en --summary --gate
```

The first command computes the work metrics below. Open `reports/coordination.json` with **Import JSON** in the workbench to inspect the three traces and check verdicts. In `KIT-3A`, compare the catalog sent to Right in the serial run with the two independent camera lookups in the parallel run. Open each trace's final **Coordination** event for its counters. These counters do not affect scoring.

## Results

| Planner | End-to-end | Stock | Tools | Repeated reads | Delegated kits | Message bytes | Tool depth sum |
|---|---:|---:|---:|---:|---:|---:|---:|
| single | 8/8 | 8/8 | 64 | 0 | 0 | 0 | 64 |
| serial | 8/8 | 8/8 | 64 | 0 | 16 | 2358 | 64 |
| parallel | 8/8 | 8/8 | 78 | 14 | 16 | 998 | 48 |

Each planner reserved five orders. Three orders required more cells than were available. All three planners correctly declined those requests and left every stock balance unchanged.

Each order runs with three cells (A) and one cell (B). Other stock stays fixed. Counts below are **tool calls / tool depth per run**. The two inventories change the reservation outcome without changing the lookup plan.

| Order | Kits | A / B decision | Single and serial | Parallel | Extra parallel reads |
|---|---|---|---:|---:|---:|
| KIT-1 | camera + stand | reserve / reserve | 7 / 7 | 7 / 4 | 0 |
| KIT-2 | camera + audio | reserve / decline | 6 / 6 | 7 / 4 | 1 |
| KIT-3 | rig + camera | reserve / decline | 8 / 8 | 11 / 8 | 3 |
| KIT-4 | rig + studio | reserve / decline | 11 / 11 | 14 / 8 | 3 |

**KIT-3 is the counterexample.** The rig already contains a camera. The serial planner reuses the camera, body and cell records while adding their quantities twice. The parallel planner reads those records again. Its longest branch still needs seven lookups before the final reservation, so the extra work buys no reduction in tool depth.

## What changed

All planners use the [same recursive expansion and reservation tool](workload.py). Each run starts with empty lookup caches and fresh stock. The planner receives kit names. Separate, hand-enumerated part totals supply the expected quantities. The same checks cover lookup bindings, reservation arguments and receipt, ordering, reply and an independent stock read after the reply.

- **Single** processes both kits with one local cache.
- **Serial** delegates one kit at a time. The coordinator forwards the first worker's catalog records to the second.
- **Parallel** submits both jobs to a two-thread pool with separate caches and joins before reserving. A barrier holds both first lookups in flight. Later event order can vary. The table is reproducible.

[The counters](run.py) use recorded events. Tools include catalog reads and reservation attempts. A repeated read requests the same immutable SKU again in one task. Message bytes count compact UTF-8 JSON payloads of dispatches and worker returns. They exclude tool traffic and transport headers.

Tool depth counts the longest chain of dependent tool calls. Each call adds one unit. Each message carries the sender's current depth to its receiver, which keeps the larger depth. The table sums the eight task depths. This proxy assumes equal call costs and free messaging. It measures neither elapsed time nor money. The cache policy matters. Sharing in-flight lookups could change the result. Four paired order templates cannot establish a general ranking of agent architectures.

## 中文摘要

三种确定性程序各跑 8 单，均成功预留 5 单，缺货拒绝 3 单，逐项核对库存全部通过。单体和串行各调用工具 64 次。串行转交目录记录，协作消息共 2,358 字节。并行独立查目录，消息量降到 998 字节，多查 14 次，工具调用共 78 次。八单最长工具依赖路径之和从 64 降到 48，但 `KIT-3` 多查 3 次也没有缩短路径。这里比较的是协作方式和缓存策略，未测模型能力、实际耗时或账单。

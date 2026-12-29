# CLI, Python SDK and HTTP reference

[Quick start](../README.md) · [Trace format](format.en.md) · [Model APIs · 模型 API](providers.md) · [中文手册](../项目总览.md)

[命令行](#cli) · [环境变量](#environment) · [Python 接口](#python-sdk) · [本地接口](#local-http)

## CLI

Use Python 3.10+ from the source root, or replace `python3 -m agent_eval` with `agent-eval` after installation. Use `--help` after the command. The following examples work offline.

在源码根目录运行。安装后也可在任意目录用 `agent-eval` 运行内置示例。`examples/` 下的脚本和文件随源码提供，使用 wheel 时请提供自己的输入文件。

```sh
python3 -m agent_eval model score --summary
python3 -m agent_eval record --help
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m agent_eval compare --example team --lang en --summary
python3 -m agent_eval analyze --example team --baseline single --candidate parallel --lang en
```

| Command · 命令 | Result · 结果 | Options · 参数 |
| --- | --- | --- |
| `model` | [Model evaluation](model-evaluation.md) · [公开题集](model-benchmarks.md) | `list`, `prepare`, `demo`, `run`, `attach`, `score`, `ppl`. Only `run` calls an endpoint. Only `prepare --download` fetches a dataset. |
| `model run DATASET` | [Test one API question](model-evaluation.md#one-request) with `model run studio-mini --limit 1 --max-requests 1 --ask-key`. 终端隐藏输入单次密钥。 | `--limit N` takes the first N questions. `--max-requests N` rejects a larger plan, counting repeats and possible retries. 两者分别控制题数和请求上限。 |
| `record FILE` | [New conversations](models.md) as JSON on stdout. 调用被测模型，输出可重评的轨迹。 | [Scenario file](../examples/prompts.json) required. `--repeats 1` and `--max-tokens 256` are positive integer defaults. 每轮各有输出上限。 |
| `score [FILE]` | Single or paired JSON report. 单组或双组报告。 | `--summary` prints Markdown cases and evidence. |
| `compare [FILE]` | All configurations and reports as JSON. 全部配置与报告。 | `--summary` prints Markdown configuration totals. |
| `analyze [FILE]` | Rescore replay inputs offline. Use `--report FILE` instead of an input to analyze recorded verdicts. 双组对照时另含 [`team_value`](value.md)。 | `--baseline NAME` and `--candidate NAME` select distinct runs, defaulting to first and last. A single run has no baseline. Use `--independent` only for independent task pairs. |
| `serve [FILE]` | Open [raw model runs](model-evaluation.md), agent traces or a [read-only agent report](sharing.md#review-saved-judgments) up to 2 MiB. Use the full printed URL. | `--port` defaults to `8765`. Use `0` for an available port. `--db PATH` selects the history file. [`--playground`](playground.md) enables confirmed requests. 默认离线。 |

- **Input · 输入** for `score`, `compare` and `analyze` is a [JSON dataset](format.en.md#compare-and-analyze-runs) or `--example NAME`. Omit both for `demo`. All three accept `handoff`, `demo` and `support`. For `team`, `order`, `swarm` and `retry`, use `compare` or `analyze`. 多组示例用 `compare` 或 `analyze`。 Use `analyze --report FILE` or [Python](#python-sdk) to analyze a full report.
- **Pair · 对照** — The last command compares `parallel` against `single`. Both passed 2/12. Read `team_value.usage.input_tokens.delta` for the extra 1,938 tokens. 明确指定 `parallel`，否则命令行默认取最后一组 `parallel-reversed`。只有各任务对相互独立时才用 `--independent`。
- **Language · 语言** defaults to Chinese for agent commands and English for `model`. Use `--lang en` or `--lang zh` after the subcommand. Recorded text and some diagnostics retain their language.
- **Agent gates** · Top-level `score` and `compare` support [`--judge`](#environment) and `--gate`. The gate requires every case to pass in the sole configuration or all configurations after the first. 基模用 `model score --gate --min-accuracy 0.9` 单独设置门槛，未判定项会拦截。
- **Exit codes · 退出码** are `0` for success (including failed cases without `--gate`), `1` for a blocked gate or incomplete `record` or `model run` output and `2` for command, configuration, input or I/O errors. 采集不完整仍会输出原始记录，返回 1。

**CLI comparison · CLI 版本对比** From a source checkout, run `python3 -m examples.cli_compare --baseline OLD --candidate NEW` to [preview 12 questions per model](cli-compare.md). Only `--execute` starts Codex CLI. Its request cap counts CLI turns. 预览不调用模型。实际运行使用 CLI 自身的登录配置，CLI 内部请求数与费用可能不同。

## Environment

Offline replay needs no credentials. Use [process variables](../.env.example) for `model run`, `record`, `serve --playground` or the [team script](team-api.md) only when making new requests. Enabling `--judge` requires all three judge settings. The SDK takes explicit arguments.

程序不会自动加载 `.env`。模型与裁判独立配置。远程请求可能计费，先确认授权、接口地址、外发内容与预算。密钥通过运行环境注入，勿写入 URL、命令或轨迹。`model run --ask-key` 可在交互终端隐藏输入，仅本次覆盖环境变量。

| Model variable · 被测模型 | Value · 取值 |
| --- | --- |
| `EVAL_MODEL_URL` | Required full POST URL from [the protocol table](providers.md). 非回环必须用 HTTPS。 |
| `EVAL_MODEL_NAME` | Required model ID. Gemini 须与路径中的模型名相同。 |
| `EVAL_MODEL_PROTOCOL` | `openai` (default), `responses`, `anthropic` or `gemini`. 按协议选择。 |
| `EVAL_MODEL_KEY` | Raw key without the Bearer prefix. 无需鉴权的本机服务留空。 |

| Other variable · 其他变量 | Value · 取值 |
| --- | --- |
| `EVAL_JUDGE_URL` | Full HTTPS endpoint with path ending in `/chat/completions`. 裁判地址不能包含凭据或片段。 |
| `EVAL_JUDGE_MODEL` | Nonblank model identifier. 裁判模型名。 |
| `EVAL_JUDGE_KEY` | Raw Bearer token without whitespace. 裁判密钥不加前缀。 |
| `EVAL_DATASET` | Input path for the optional [pytest example](../examples/pytest_gate.py) only. Defaults to [messages.json](../examples/messages.json). |

Review [data handling](../SECURITY.md) first. Each [judge check](format.en.md#add-a-judge) on a complete, nonempty trace sends its title, rubric and all normalized events, including for baseline runs. Invalid settings stop the command. The [client](../agent_eval/judge.py) uses a 30-second socket timeout, a 1 MiB response limit and no redirects. Request or verdict failures yield `unknown`. 每项适用的裁判检查都会发送标题、标准和全部标准化事件，含基线。

## Python SDK

Import from `agent_eval`. Parameters after `*` are keyword-only. Use a positive integer for `repeats`. A [judge callback](format.en.md#add-a-judge) receives `(case, check)`.

| Call | Result |
| --- | --- |
| `load_example(name, *, lang="zh")` | Fresh replay input. 返回内置示例副本。 |
| `chat(messages, *, endpoint, model, api_key=None, protocol="openai", timeout=60, max_tokens=256, temperature=None, top_p=None)` | One [text request](providers.md) returning `text` and `usage`. 单次文本请求，超时按秒。 |
| `load_dataset(path, *, name="custom", version="1", split="test")`, `load_public(name, *, source=None, download=False)`, `select_items(dataset, *, limit=None, offset=0, seed=None, category=None)` | [Prepare questions](model-benchmarks.md). 验证原始数据，按分类和种子抽样。 |
| `capture_model(dataset, *, endpoint, model, ...)`, `from_predictions(dataset, predictions, *, name, model="", version="", protocol="offline")` | [Capture or attach](model-evaluation.md) model replies. 用现有回答时，调用 `model_report` 进行完整校验。 |
| `model_report(data, *, lang="en", independent=False, web=False)`, `model_experiment(data, *, web=False)` | Score raw runs or export native cases. 启用 `web` 可应用预览容量限制。 |
| `perplexity(data, *, lang="zh")` | Pool recorded log probabilities of reference tokens. 按有效词元数加权。 |
| `record(scenarios, *, endpoint, model, api_key=None, protocol="openai", max_tokens=256, timeout=60, repeats=1)` | [Text scenarios](models.md) → replayable cases. 每次试验重新建立会话。 |
| `run_cases(scenarios, factory, *, repeats=1)` | [`factory(session)`](format.en.md#run-your-own-agent) returns `respond(turn) → str` for each trial. 采集自有智能体的执行。 |
| `run_matrix(scenarios, factory, *, models, prompts, versions, repeats=1)` | Calls `factory(config, session)` across all combinations of labels. 生成实验矩阵。 |
| `evaluate(case, judge=None, *, lang="zh")` | One verdict, score and checks. 单个用例的判定。 |
| `report(dataset, judge=None, *, lang="zh")` | Single or paired report with `summary`, `rows` and `breakdown`. 单组或双组报告。 |
| `experiment(data, judge=None, *, lang="zh")` | All `variants` and `reports` in matching order. 配置与报告一一对应。 |
| `review_report(data, *, lang="zh")` | Check a complete `score` or `compare` export and return a consistent experiment view without rescoring. 核验完整报告并保留原结论。 |
| `compare_reports(baseline, candidate)` | Aligns two reports and compares their candidate sides without rescoring. 复用两份报告的候选侧。 |
| `analyze(report, *, independent=False)` | [Statistics](metrics.en.md) from saved verdicts. Pass one `reports[i]` or the output of `report` or `compare_reports`. 复用现有判定。 |
| `team_value(paired_report)` | [Outcome and usage differences](value.md) for a paired report. 仅支持双侧报告，按候选减基线。 |
| `lineage(run)` | [Event links](lineage.md) for one scored side, e.g. `rows[0]["candidate"]`. 一次已评分执行的关联与缺证。 |

CLI `analyze` scores input and includes `team_value` for a pair. In Python, call the two functions separately. A scored side already contains `lineage` in new reports. Recompute it from any compatible full side using the same event numbers.

命令行 `analyze` 从输入重新评分。Python 可直接分析完整报告，保留已有裁判结论。`lineage` 接收含事件和检查项的单侧结果，引用编号从 1 开始。

```python
from agent_eval import analyze, lineage, load_example, report, team_value

pair = report(load_example("handoff", lang="en"), lang="en")
run = pair["rows"][0]["candidate"]
assert run["lineage"] == lineage(run)
assert run["lineage"]["failure_evidence"] == [2, 4]
assert analyze(pair)["paired"]["comparable"] == 4
assert team_value(pair)["delta"] == -2
```

Treat SDK results as read-only. Matrix rows reuse the same baseline and summaries. Use `copy.deepcopy(result["reports"][i])` before trimming a run. SQLite stores a shared baseline once, but JSON exports repeat it per candidate. The 2 MiB input limit does not bound the exported report. Use [counts only](sharing.md#share-counts-only) to share a smaller aggregate.

## Local HTTP

Run `python3 -m agent_eval serve --lang en --db :memory:` for temporary history. Persistent history defaults to `~/.agent-eval-studio/studio.sqlite3` in plaintext, one process per database. Keep this unauthenticated service on loopback.

Inside the [container](container.md), `AGENT_EVAL_CONTAINER=1` binds to all container interfaces. Keep host publishing on loopback. Leave this variable unset outside containers.

Use `Host: 127.0.0.1:PORT` with the printed port. If present, `Origin` must be `http://127.0.0.1:PORT`. POST requires `Content-Type: application/json` and a positive `Content-Length` up to 2 MiB. Plain `serve` makes no model or judge requests. Only [Playground](playground.md) can send a prompt when explicitly enabled. It requires a matching `Origin`, a session header and confirmation, with a smaller body limit of 96 KiB.

本地 HTTP 接口用于回放与历史管理，无鉴权。默认历史为明文 SQLite，`--db :memory:` 退出后清空。不要公开监听端口。回放无需密钥。`serve --playground` 在宿主机上启用单条请求，限同源、带会话头并明确确认，正文最多 96 KiB。

With the server above running, preview the built-in team input in a second terminal. The six pass counts are `[2, 3, 2, 2, 3, 3]`. The preview saves no history.

另开终端执行以下示例。先读取内置团队输入，再直接提交给本机实验接口。若更换端口，请同步调整。

```sh
python3 - <<'PY'
import json
from http.client import HTTPConnection

conn = HTTPConnection("127.0.0.1", 8765, timeout=10)
try:
    conn.request("GET", "/team.json")
    response = conn.getresponse()
    assert response.status == 200
    data = response.read()
    conn.request("POST", "/api/experiment?lang=en", data, {"Content-Type": "application/json"})
    response = conn.getresponse()
    assert response.status == 200
    print([v["summary"]["pass"] for v in json.loads(response.read())["variants"]])
finally:
    conn.close()
PY
```

| Method and path | Request or result |
| --- | --- |
| `GET /api/library/regression`, `GET /api/library/creative` | [Bundled JSON](../examples/datasets/README.md) with 12 automatically graded developer tasks or 6 prompts for human review. 开发题含答案，创意题附人工评审要点。 |
| `GET /api/playground` | Returns `enabled`, `model`, `protocol`, `host` and, when enabled, an `X-Playground-Session` response header. 读取配置状态不会试连模型。 |
| `POST /api/playground` | Return the session header and send `{"prompt":"2 + 3","confirm":true}`. Returns `text` and `usage`. [Limits and parameters](playground.md). 密钥及目标地址仅在启动时配置，不写入任务历史。 |
| `GET /input.json` | Startup snapshot, available only with `serve FILE`. |
| `GET /models` | Model workbench. Append `?lang=en` for English. 基模页只在本地重评，不写入历史。 |
| `GET /api/model/catalog`, `GET /api/model/demo`, `GET /api/model/language-demo` | Return pinned public sources, local Qwen runs or raw reference-token scores. No download from upstream. |
| `POST /api/model/attach` | Bind a `dataset` object or array, `protocol` (`offline` or `choice-likelihood`) and `runs` (each with `name` and `predictions`). Returns raw runs for preview. 仅合并本地数据，不调用模型。 |
| `POST /api/model/preview`, `POST /api/model/ppl` | Send one raw model file or an array to preview, or one likelihood file to ppl. Append `?lang=en` for English. 预览上限为 5,000 条预测和 8 MiB 展开后的题目，另有 2 MiB 请求限制。 |
| `GET /NAME.json` | A built-in example such as `/team.json`. `/single.json` selects its `single` variant. `/tools.json` selects the five single-agent tool tasks from `/demo.json` on both sides. These two views are workbench shortcuts. Use `/handoff.json?lang=en` for English. |
| `POST /api/evaluate` | Send the dataset directly for a `report` preview. |
| `POST /api/preview` | Send a replay input for scoring or a full report for read-only review. Both return an experiment. Only a saved report sets `X-Agent-Eval-View: report`. No history writes. Append `?lang=en` for English. |
| `POST /api/experiment` | Send the dataset directly for an `experiment` preview. Append `?lang=en` for English. |
| `POST /api/compare` | Send `baseline` and `candidate` arrays with matching IDs. Rows contain exactly `id`, `status` and boolean `complete`. Compares verdicts without checking original inputs. |
| `POST /api/datasets` | Send `name` and `data` (the complete agent input). Optional `case_ids` keeps a nonempty selection of unique IDs across all variants. Returns a new revision and numeric `id`. 保存后原版本不变。 |
| `GET /api/datasets` | List revisions. Append `/{id}` for a snapshot or `/{id}/input` for replayable input. |
| `POST /api/tasks` | Send `{"name":"Replay","dataset_id":1,"lang":"en"}` using the saved revision ID. Language defaults to `zh`. |
| `GET /api/tasks` | List tasks. Poll `/api/tasks/{id}` for status and errors. Fetch `/api/tasks/{id}/result` after `completed`. |
| `GET /api/tasks/{id}/variants` | List `name` and `summary` for each variant in a completed run. |
| `POST /api/compare-tasks` | Compare two saved variants and return a read-only experiment. [Request format](#compare-saved-runs). |
| `POST /api/tasks/{id}/cancel` | Send `{}` to cancel a queued or running task. Late results are discarded. |
| `POST /api/tasks/{id}/delete` | Send `{}` to delete a completed, failed or cancelled task. The dataset stays. |

Previews do not write history. A `completed` task can still fail its gate. Check `error` on failed tasks. The result header `X-Comparison: unavailable` limits older reports to individual runs.

预览不保存。先保存数据集版本，使用返回的 `id` 发起任务，再按任务 ID 查询。任务完成后仍须核对门禁。

- **400** Check for an empty request body, invalid JSON, positive integer IDs and names of 1–128 characters after trimming.
- **403 / 404** Check the exact path, host and origin. Missing records and unavailable results return `404`.
- **413** Check body length (96 KiB for Playground, 2 MiB elsewhere). Saved inputs must also fit 2 MiB as compact UTF-8 JSON. Use `score` or `compare` for larger files.
- **415** Set the request content type to `application/json`.
- **429 / 502** Playground is busy or could not return the model response. Check usage before retrying. 在线调试超时仍可能收费。

### Compare saved runs

In **Run history → Compare runs** select one variant from each of two completed tasks. For a local API client, use `GET /api/tasks` to find their IDs and `GET /api/tasks/{id}/variants` for the exact names. For example, if task 2 contains `single` and task 3 contains `parallel`, send this JSON to `POST /api/compare-tasks?lang=en`.

```json
{
  "baseline": {"task_id": 2, "variant": "single"},
  "candidate": {"task_id": 3, "variant": "parallel"}
}
```

The response is a two-variant experiment with names prefixed by task ID. Saved case judgments are reused. Regressions and recoveries are computed against the **selected** reference. No task is created. The workbench and `analyze --report` can read the result. Match case IDs, groups, trials, user input and checks including judge definitions. When a judge is used, also verify its model and prompt outside the report if those details were not captured. An incompatible pair or an older report without event links returns 400. A missing task returns 404.

在 **任务历史 → 任务对比** 选择两次已完成的任务，各取一个配置。上例的任务编号和配置名需换成查询结果。省略 `?lang=en` 可获取中文提示。用例编号、分组、试次、用户输入和检查项（含裁判定义）必须一致。接口沿用原判定，按本次选定的对照组计算退化和修复，不调用模型、不保存新任务。旧报告缺少事件关联时，先用原始输入在当前版本重新评测。

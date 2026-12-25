# CLI, Python SDK and HTTP reference

[Quick start](../README.md) · [Trace format](format.en.md) · [Metrics](metrics.en.md) · [中文手册](../项目总览.md)

[命令行](#cli) · [环境变量](#environment) · [Python 接口](#python-sdk) · [本地接口](#local-http)

## CLI

Use Python 3.10+ from the source root, or replace `python3 -m agent_eval` with `agent-eval` after installation. Use `-h` or `--help` to list commands. Put command options after the command.

```sh
python3 -m agent_eval score --help
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04
```

| Command | Result | Options |
| --- | --- | --- |
| `score` | Single or paired JSON report | `--summary` prints Markdown cases and evidence. |
| `compare` | All configurations and reports as JSON | `--summary` prints Markdown configuration totals. |
| `analyze` | Offline rescore and JSON statistics | `--baseline NAME` and `--candidate NAME` select distinct runs, defaulting to first and last. A single run has no baseline. Use `--independent` only for independent task pairs. |
| `serve [FILE]` | Prints a local workbench URL. Reads the optional input once, up to 2 MiB. | `--port` defaults to `8765`. Use `0` for an available port. `--db PATH` selects the history file. |

- **Input** for the first three commands is a [JSON dataset](format.en.md#compare-and-analyze-runs) or `--example NAME`. Omit both for `demo`. All three accept `handoff`, `demo` and `support`. For `order`, `swarm` and `retry`, use `compare` or `analyze`. Use [Python](#python-sdk) to analyze an exported report.
- **Language** defaults to `--lang zh`. Use `--lang en` for the English workbench link, local check reasons, generated configuration names and `handoff` example. Recorded text and some errors retain their language.
- **Only `score` and `compare`** accept [`--judge`](#environment) and `--gate`. The gate requires every case to pass in the sole configuration or all configurations after the first.
- **Exit codes** are `0` for success (including failed cases without `--gate`), `1` for a blocked gate and `2` for command, configuration, input or I/O errors. Check stderr for details.

## Environment

Offline replay needs no credentials. Enabling `--judge` requires all three judge settings.

| Variable | Value |
| --- | --- |
| `EVAL_JUDGE_URL` | Full HTTPS endpoint with path ending in `/chat/completions`. No embedded credentials or fragment. |
| `EVAL_JUDGE_MODEL` | Nonblank model identifier. |
| `EVAL_JUDGE_KEY` | Bearer token without whitespace. Keep it out of files and command history. |
| `EVAL_DATASET` | Input path for the optional [pytest example](../examples/pytest_gate.py) only. Defaults to [messages.json](../examples/messages.json). |

Review [data handling](../SECURITY.md) first. Each [judge check](format.en.md#add-a-judge) on a complete, nonempty trace sends its title, rubric and all normalized events, including for baseline runs. Invalid settings stop the command. The [client](../agent_eval/judge.py) uses a 30-second socket timeout, a 1 MiB response limit and no redirects. Request or verdict failures yield `unknown`.

## Python SDK

Import from `agent_eval`. Parameters after `*` are keyword-only. Use a positive integer for `repeats`. A [judge callback](format.en.md#add-a-judge) receives `(case, check)`.

| Call | Result |
| --- | --- |
| `load_example(name, *, lang="zh")` | Fresh replay input. |
| `run_cases(scenarios, factory, *, repeats=1)` | Recorded cases. [`factory(session)`](format.en.md#run-your-own-agent) returns `respond(turn) → str` for each trial. |
| `run_matrix(scenarios, factory, *, models, prompts, versions, repeats=1)` | Input for `experiment`. Calls `factory(config, session)` across all combinations of labels. |
| `evaluate(case, judge=None, *, lang="zh")` | One verdict, score and checks. |
| `report(dataset, judge=None, *, lang="zh")` | Single or paired report with `summary`, `rows` and `breakdown`. |
| `experiment(data, judge=None, *, lang="zh")` | All `variants` and `reports` in matching order. |
| `compare_reports(baseline, candidate)` | Aligns two reports and compares their candidate sides without rescoring. |
| `analyze(report, *, independent=False)` | [Statistics](metrics.en.md) from saved verdicts. Pass one `reports[i]` or the output of `report` or `compare_reports`. |

Treat SDK results as read-only. Matrix rows reuse the same baseline and summaries. Use `copy.deepcopy(result["reports"][i])` before trimming a run. SQLite stores a shared baseline once, but JSON exports repeat it per candidate. The 2 MiB input limit does not bound the exported report. Use [counts only](sharing.md#share-counts-only) to share a smaller aggregate.

## Local HTTP

Run `python3 -m agent_eval serve --lang en --db :memory:` for temporary history. Persistent history defaults to `~/.agent-eval-studio/studio.sqlite3` in plaintext, one process per database. Keep this unauthenticated service on loopback.

Inside the [container](container.md), `AGENT_EVAL_CONTAINER=1` binds to all container interfaces. Keep host publishing on loopback. Leave this variable unset outside containers.

Use `Host: 127.0.0.1:PORT` with the printed port. If present, `Origin` must be `http://127.0.0.1:PORT`. POST requires `Content-Type: application/json` and a positive `Content-Length` up to 2 MiB. HTTP scoring never calls a remote judge.

| Method and path | Request or result |
| --- | --- |
| `GET /input.json` | Startup snapshot, available only with `serve FILE`. |
| `GET /NAME.json` | Any built-in example. Use `/handoff.json?lang=en` for English. |
| `POST /api/evaluate` | Send the dataset directly for a `report` preview. |
| `POST /api/experiment` | Send the dataset directly for an `experiment` preview. Append `?lang=en` for English. |
| `POST /api/compare` | Send `baseline` and `candidate` arrays with matching IDs. Rows contain exactly `id`, `status` and boolean `complete`. Compares verdicts without checking original inputs. |
| `POST /api/datasets` | Send `name` and `data` (the dataset). Returns a new revision and numeric `id`. |
| `GET /api/datasets` | List revisions. Append `/{id}` for a snapshot or `/{id}/input` for replayable input. |
| `POST /api/tasks` | Send `{"name":"Replay","dataset_id":1,"lang":"en"}` using the saved revision ID. Language defaults to `zh`. |
| `GET /api/tasks` | List tasks. Poll `/api/tasks/{id}` for status and errors. Fetch `/api/tasks/{id}/result` after `completed`. |
| `POST /api/tasks/{id}/cancel` | Send `{}` to cancel a queued or running task. Late results are discarded. |
| `POST /api/tasks/{id}/delete` | Send `{}` to delete a completed, failed or cancelled task. The dataset stays. |

Previews do not write history. A `completed` task can still fail its gate. Check `error` on failed tasks. The result header `X-Comparison: unavailable` limits older reports to individual runs.

- **400** Check for an empty request body, invalid JSON, positive integer IDs and names of 1–128 characters after trimming.
- **403 / 404** Check the exact path, host and origin. Missing records and unavailable results return `404`.
- **413** Check body length. Saved inputs must also fit 2 MiB as compact UTF-8 JSON. Use `score` or `compare` for larger files.
- **415** Set the request content type to `application/json`.

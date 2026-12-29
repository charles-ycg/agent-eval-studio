# Where the examples come from · 数据与素材来源

[License](../LICENSE) · [Credits](../NOTICE) · [Package contents](distribution.md) · [Sharing results](sharing.md)

The [MIT license](../LICENSE) covers Studio’s own code, documentation, synthetic fixtures and original artwork. The logo and diagrams are project assets. Screenshots and the walkthrough show Studio running examples. The guides link to research papers for their methods. No papers or publisher figures are bundled.

## Local recordings

The wheel works offline with no required third-party Python packages. Source archives add collectors, examples, tests and benchmark results. The [model file hashes](../integrations/swarm/models.sha256) identify the two local builds. The mlx-community cards for [Qwen2.5-0.5B-Instruct-4bit](https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit) and [Qwen3-0.6B-4bit](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) list Apache-2.0 for the models. Check rights to prompts and responses separately.

| Record | What was measured |
| --- | --- |
| Wheel · [studio-mini](../agent_eval/model_demo.json) | Two local Qwen models answered 12 original questions. [Capture settings and scoring](model-evaluation.md) describe the protocol. The [public benchmark catalog](model-benchmarks.md) points to upstream files for optional imports. |
| Wheel · [token scores](../agent_eval/language_demo.json) and source · [option scores](../examples/smollm2-options.json) | [SmolLM2-135M](https://huggingface.co/HuggingFaceTB/SmolLM2-135M/tree/93efa2f097d58c2a74874c7e644dbc9b0cee75a2) (Apache-2.0) scored [four original passages](../examples/language_sample.json) and two studio-mini questions. [File hashes](../examples/smollm2.sha256) identify the local model. No weights or tokenizer files are bundled. |
| Wheel · [swarm](../integrations/swarm/README.md) and [order](../integrations/swarm/order.md) | Both models chose between two departments. LangGraph Swarm 0.1.0 executed the handoffs. The records include scores and receipts. Specialists gave scripted replies. |
| Wheel · [team](../benchmarks/team_model/README.md) | Qwen3 scored allowed labels on 12 synthetic tasks. Six configurations produced 72 traces with prompts, token counts and logits. |
| Source · [handoff experiment](../benchmarks/handoff_effect/README.md) | One 120-call record from the same local Qwen3 editor and 12 tasks. Includes controls and edited suggestions in two option orders. An independent rerun with the same settings produced the same bytes. No weights or new questions. |
| Source · [recorded.json](../examples/recorded.json) | A [local Qwen2.5 server](models.md) answered one synthetic counting question twice. Both replies were the digit 3. |
| Source · [team API](team-api.md) | [Qwen2.5](../examples/team-api-qwen25.json) and [Qwen3](../examples/team-api-qwen3.json) each ran three configurations on the same 12 tasks via local MLX LM 0.32.2. The records retain prompts, valid single-letter replies, errors and usage. They omit free-form replies and connection settings. |

## Public data

The [120-task comparison](../benchmarks/field/README.md) uses two pinned [source snapshots](../benchmarks/field/SOURCES.md). In addition to Qwen3-0.6B it uses [Qwen3-4B-Instruct-2507-4bit](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b) ([file hashes](../benchmarks/field/models4.sha256)). The source distribution contains IDs, derived labels, short replies, hashes and scores. It omits source passages and patches. HotpotQA annotations and their article-number adaptations retain [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See [NOTICE](../NOTICE).

| Upstream source | What the source archives contain |
| --- | --- |
| [Sierra Research, τ²-Bench](https://github.com/sierra-research/tau2-bench/blob/37199f36924c8896f5e048360691f8476cd89ba1/LICENSE) · MIT repository | [Counts](../benchmarks/tau2/README.md) from 456 archived Telecom runs. The archive is a separate download. The optional transfer export keeps call structure and omits dialogue. |
| [Shi, Zhang and Yang, SALT-NLP/agent-collusion](https://huggingface.co/datasets/SALT-NLP/agent-collusion) · MIT | [Joint label counts](../benchmarks/agreement/README.md) for two samples of 100. The source archives omit original text, notes, sample IDs and per-item annotations. |
| [Cemri et al., MAST-Data](https://huggingface.co/datasets/mcemri/MAST-Data) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [File fingerprint and structural counts](../benchmarks/agreement/MAST.md) computed from 19 records. The agreement study excludes these traces. |
| [BIG-Bench Hard](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/9ee07bd481feebf959a6b59d61ea57bdcf30964d/LICENSE) · MIT repository, from [BIG-bench](https://github.com/google/BIG-bench/blob/main/LICENSE) · Apache-2.0 repository | [Aggregate results](../benchmarks/public_tasks/README.md) for 500 examples and a [compact Qwen3 record](../benchmarks/public_tasks/study.md) for 64 adapted tasks. It includes row IDs, project-defined answer keys, token counts, choices, logits and hashes. Reconstructing prompts requires both upstream files. |

**Keep BBH downloads, previews and expanded traces local.** They contain benchmark text. Follow the [authors’ request to exclude it from training](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/main/bbh/README.md). Check the applicable terms separately before sharing any new export.

## Optional software

The following SDK examples use synthetic tasks. [AutoGen 0.7.5](../integrations/autogen/README.md), [CrewAI 1.15.54](../integrations/crewai/README.md) and [OpenAI Agents SDK 0.30.0](../integrations/openai_agents/README.md) ran with scripted clients. [LangGraph 1.3.6](../integrations/langgraph/parallel/README.md) ran local workers. [Spring AI 1.1.8](../integrations/spring-ai/README.md) supplied message objects. [AgentScope 1.0.21 and 2.0.13](../integrations/agentscope/README.md) have generation scripts. The [support-ticket comparison](../benchmarks/tool_handoff/README.en.md) stores decisions and scores from AgentEvals 0.0.9 and DeepEval 4.3.7.

These SDKs, model files and verification tools have their own terms and are installed separately. The [wheel inventory](distribution.md) covers only the core package.

## 中文使用提示

核心 wheel 可离线回放。`swarm` 和 `order` 保留模型分流与框架回执，`team` 保留 Qwen3 的选项分数。源码中的两份团队 API 记录来自本机生成，保留提示词和有效标签。框架实测中的脚本角色没有调用云端模型。

基模示例包括两组 Qwen 对 12 道原创题的回答，以及 SmolLM2-135M 对 4 段原创短文和 2 道原创选择题的对数概率。源码只带记录、语料和模型文件校验值。公开题集按需导入，使用前请核对[各自的授权与限制](model-benchmarks.md)。

项目 MIT 许可覆盖自有内容。公开数据的出处、版本、处理方式和复算步骤见上表。BBH 除汇总外还保留 64 题的逐题测量值。下载的原题、预览和展开轨迹请留在本地，勿用于训练。对外分享新记录前，另行核对输入、输出和素材的授权，检查是否含敏感信息。

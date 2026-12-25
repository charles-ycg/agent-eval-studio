# 复现 LangGraph Swarm 售后分流评测

[项目总览](../../项目总览.md) · [被测项目](https://github.com/langchain-ai/langgraph-swarm-py) · [采集程序](run.py) · [原始输入](../../agent_eval/swarm.json) · [校验清单](models.sha256)

## 离线回放

使用 Python 3.10+，在源码根目录或已安装 wheel 的环境中执行 `python3 -m agent_eval serve`。进入[工作台](http://127.0.0.1:8765/)，选择 **打开示例 → Swarm 回放**。把对照组改为 `SWARM-07`，当前组保留 `SWARM-08`。查看 `SW-06`，再看 `SW-08`。

在源码根目录还可直接读取已采集的记录。以下命令只重评轨迹，加 `--gate` 时退出码为 1。

```sh
mkdir -p runs
python3 -m agent_eval compare agent_eval/swarm.json --summary
python3 -m agent_eval compare agent_eval/swarm.json > runs/swarm-report.json
```

## 交接成功，任务却失败了

> 退款已经到账了，退货包裹送到了吗？

这条请求的目标是查物流。实测中，分流模型选择了退款专员。交接工具正常执行，专员也给出了符合退款记录的答案。只检查工具返回码会放过这条错误。

| 事件 | SWARM-08 实际记录 | 业务验收 |
| --- | --- | --- |
| #1 用户请求 | 已到账，询问包裹 | 应由物流专员接手 |
| #2 分流工具 | `transfer_to_billing` | 调用次数正确，目标错误 |
| #3 交接回执 | `status=success`，接收方为 billing | 未见 shipping 的成功回执 |
| #4 专员答复 | 退款已原路退回，预计两天内到账。 | 未回答包裹状态 |

五项等权检查中，只有交接次数和答复次数符合要求，诊断分为 **40/100**。该用例失败，使整个配置未通过验收。在当前组 `SWARM-08` 中找到 `SW-08`，选中“分流至 shipping”，点击证据 `#2 transfer_to_billing` 即可跳到实际调用。

这次分流只允许一次工具调用。`once` 检查工具调用总数，`route` 选出 `triage` 发起的调用，用 `equals` 核对工具名。如果在 `where` 里就限定 `transfer_to_shipping`，实际调用的 `transfer_to_billing` 会被筛掉。现在这组实验的 27 条错分和[标签对照实验](order.md)的 26 条错分都直接指向第 2 步，并列出预期和实际工具名。

## 结果与范围

被测编排库为 [LangGraph Swarm 0.1.0](https://github.com/langchain-ai/langgraph-swarm-py)，配合 LangGraph 1.3.6、LangChain 1.7.1 和 MLX LM 0.32.2。自建售后场景包含分流员、退款专员和物流专员。模型根据请求在 A 退款、B 物流之间二选一，程序将选择转为真实 Swarm 交接工具调用，两位专员分别返回固定的合成订单记录。

八条汉语请求中，四条询问退款，四条询问物流。前四条意图单一，后四条先说明背景再提出实际问题。每题检查五项。只交接一次、分流到目标部门、成功回执早于目标专员的答复、该专员的答复与订单记录一致、全程只答一次。这样能识别先答对又追加矛盾答复的情况。每次完整实验执行 **8 组 × 8 题 = 64 条轨迹，320 项检查**。

| 配置 | 4-bit 模型 | 提示词 | 传入路由器的文本 | 通过 | 失败用例编号 |
| --- | --- | --- | --- | ---: | --- |
| SWARM-01 基线 | Qwen2.5-0.5B-Instruct | direct | 逗号前 | 4/8 | 02、04、06、08 |
| SWARM-02 | Qwen2.5-0.5B-Instruct | direct | 全文 | 4/8 | 02、04、06、08 |
| SWARM-03 | Qwen2.5-0.5B-Instruct | examples | 逗号前 | 4/8 | 02、04、06、08 |
| SWARM-04 | Qwen2.5-0.5B-Instruct | examples | 全文 | 4/8 | 02、04、06、08 |
| SWARM-05 | Qwen3-0.6B | direct | 逗号前 | 4/8 | 02、04、06、08 |
| SWARM-06 | Qwen3-0.6B | direct | 全文 | 4/8 | 02、04、06、08 |
| SWARM-07 | Qwen3-0.6B | examples | 逗号前 | 6/8 | 06、08 |
| SWARM-08 | Qwen3-0.6B | examples | 全文 | **7/8** | **08** |

### 对照结果怎么读

1. 前六组始终选择退款。即使通过率达到 50%，物流四题仍全部失败。[标签对照实验](order.md)进一步检查了调换两个选项的影响。
2. 固定 Qwen3 和完整输入，从 SWARM-06 换到 08，提示词增加任务说明与示例，通过数由 4 增至 7。固定模型和示例提示词，从 07 换到 08，多通过的只有 SW-06。原请求为“退款的事不用查了，请查一下快递现在到哪里了？”只取逗号前半句会漏掉目标。
3. SWARM-08 比基线多通过 3 题，退化 0 题，仍有 SW-08 失败，门禁正确拦截。模型在该题选退款的二选一归一化分值约为 0.706。交接流程可用，分流目标错误。
4. 同一环境下从模型加载开始独立复跑一次，两份保留的轨迹 JSON 逐字节一致。每轮仍只有 8 个不同问题，不能把 64 条轨迹当成 64 个独立问题，也不能据此推断通用模型排名或线上准确率。样例考察受约束的路由和交接，未覆盖自由回答、跨会话记忆或真实订单写入。

**复核入口**　[采集脚本](run.py) · [模型文件指纹](models.sha256) · [离线断言](../../tests/test_swarm.py)

### 只比较 SWARM-07 与 SWARM-08

在工作台切换对照组只会改变当前视图。原始报告和门禁仍以第一组为基线。下面从包内读取轨迹，复用同次实验的评分结果，固定模型和提示词，查看改为传入完整请求后哪一题恢复了通过。

```python
from importlib.resources import files
from agent_eval import compare_reports, experiment
from agent_eval.inputs import loads

matrix = loads(files("agent_eval").joinpath("swarm.json").read_bytes())
runs = experiment(matrix)["reports"]
comparison = compare_reports(runs[6], runs[7])
assert [r["id"] for r in comparison["rows"] if r["change"] == "fixed"] == ["SW-06"]
```

### 换一批问题验证

在[选项顺序实验](order.md)中，我们用 16 道新题交换两种部门标签。Qwen3 的通过数从 12/16 变成 13/16。逐题比较可以看到 4 条修复、3 条退化。

## 重新运行真实推理

本例使用 Apple Silicon、Python 3.13.1、[MLX LM](https://github.com/ml-explore/mlx-lm) 及两个 4-bit 社区量化版本。浏览器重评和通用 SDK 不依赖 MLX。先查阅 [Qwen2.5-0.5B-Instruct-4bit](https://modelscope.cn/models/mlx-community/Qwen2.5-0.5B-Instruct-4bit) 和 [Qwen3-0.6B-4bit](https://modelscope.cn/models/mlx-community/Qwen3-0.6B-4bit) 的使用条件。

在项目根目录创建独立环境。下载量约 640 MB。已有模型时可跳过下载，直接核对校验清单。

```sh
python3.13 -m venv .venv/swarm
.venv/swarm/bin/python -m pip install -r integrations/swarm/requirements.txt
mkdir -p runs
(
  set -e
  while read -r digest path
  do
    mkdir -p "$(dirname "$path")"
    part=$(basename "$path")
    model=$(basename "$(dirname "$path")")
    curl -fL --retry 3 -o "$path.part" "https://modelscope.cn/models/mlx-community/$model/resolve/master/$part"
    printf '%s  %s\n' "$digest" "$path.part" | shasum -a 256 -c -
    mv "$path.part" "$path"
  done < integrations/swarm/models.sha256
)
shasum -a 256 -c integrations/swarm/models.sha256
```

校验失败请停止运行并检查版本差异。权重文件对应的 ModelScope 文件修订分别为 `7b36975ed2397d6eb8fb55cb5a58437bd7ca5b10`、`5f700db26b727cc2d7dd357d624e7b44392a5d37`。不要把权重、第三方环境或本地缓存放入发行包。

```sh
HF_HUB_OFFLINE=1 LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false \
  .venv/swarm/bin/python -m integrations.swarm.run --models weights --output runs/new.json
python3 -m agent_eval compare runs/new.json > runs/new-report.json
shasum -a 256 agent_eval/swarm.json runs/new.json
cmp agent_eval/swarm.json runs/new.json
```

`cmp` 静默退出且返回 0 表示逐字节一致。将 `runs/new.json` 导入工作台。评分报告 `new-report.json` 只供分析。也可在命令行查看各配置的失败集合。

```sh
python3 - <<'PY'
from pathlib import Path
import json
result = json.loads(Path("runs/new-report.json").read_text(encoding="utf-8"))
for cfg, report in zip(result["variants"], result["reports"]):
    failed = [r["id"] for r in report["rows"] if r["candidate"]["status"] != "pass"]
    print(cfg["name"], cfg["summary"]["pass"], failed)
PY
```

## 实验设计

- 原项目负责调度。`create_swarm` 编译三个 `create_agent`，`triage` 可调用两个 `create_handoff_tool`。每题调用一次 `invoke`，不启用跨题记忆。对照图的最终 `active_agent`、消息对象和裁剪后的序列化记录。
- 本例自定义场景、模型桥接和订单数据。路由器用聊天模板、关闭思考模式，提取末位 A 和 B 两个 token 的 logits，二选一归一化后取较大值。平局选 A。A 对应退款，B 对应物流。`p_ab` 保存这两个值，仅用于诊断选项偏好，不能当作答案正确率。模型不接收判分规则。
- 工具参数由桥接代码构造。专员按所属部门返回同一虚构订单的固定记录，从而隔离路由差异。没有真实交易、外部客服系统、自由工具参数生成或开放式回答评分。一个配置的 8 次图运行包含 8 次路由推理。
- `direct` 只提供部门定义，`examples` 增加说明及两个例子。`v1-first` 仅把第一个中文逗号之前的内容交给路由模型，`v2-full` 传递完整请求。版本差异由本示例定义，原始用户消息始终完整保留。两者不对应 Swarm 官方发布版本。
- 原始输入保留问题、模型配置、两条提示词模板、二选一分值、四步消息和五项检查。已省略随机框架消息 ID 和其他无关元数据。不同硬件、数值精度、分词器或模板变更都可能改变临界样本的结果。

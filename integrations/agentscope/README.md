# AgentScope 轨迹接入

`from_agentscope(messages)` 接受已完成的 AgentScope Msg 对象列表或对应的字典列表，返回标准事件。已有导出记录时，可把消息字典数组放在用例的 `agentscope` 字段中，替代 `events`。工作台和 CLI 用项目核心（Python 3.10+）即可重评，无需安装 AgentScope。

以下采集示例随源码提供，请从仓库根目录运行。两组命令在 CPython 3.13.1 上验证，分别使用独立虚拟环境。请先用 `python3 --version` 确认版本。第一组固定的 SQLAlchemy 2.1.10 和第二组的 AgentScope 2.0.13 均要求 Python 3.11 或更高版本。安装依赖后，采集与评分均可离线完成。

## 1.x 多智能体协作

```sh
python3 -m venv .venv/as1
.venv/as1/bin/python -m pip install 'agentscope==1.0.21' 'mcp==1.30.0' 'sqlalchemy[asyncio]==2.1.10' 'tqdm==4.70.2'
mkdir -p runs
.venv/as1/bin/python -m integrations.agentscope.pipeline > runs/as1.json
.venv/as1/bin/python -m agent_eval score runs/as1.json --gate
```

[示例](pipeline.py) 通过 AgentScope 的 `sequential_pipeline` 串联三个 `AgentBase` 实例。Planner 选择构建号，BuildReader 查本地合成数据，Reporter 根据回执总结。基线始终查最新构建，候选读取用户指定的构建号。验证的是消息传递与回归检测，三个角色均为确定性程序，没有请求实际模型或构建服务。

AgentScope 1.0.21 会导入 MCP 1.x 的旧接口，还要用到 SQLAlchemy 异步模块和 tqdm，因此安装时显式指定这三项。基线选了 `latest`，只通过回执顺序检查，得 33.33 分。候选选了 `build-42`，版本号、回执顺序和答复内容全部通过，得 100 分。报告应包含 `fixed=1` 和 `gate=true`。

## 2.x 原生消息

```sh
python3 -m venv .venv/as2
.venv/as2/bin/python -m pip install 'agentscope==2.0.13'
mkdir -p runs
.venv/as2/bin/python -m integrations.agentscope.messages_v2 > runs/as2.json
.venv/as2/bin/python -m agent_eval score runs/as2.json --gate
```

[示例](messages_v2.py) 构造原生 `UserMsg` 与 `AssistantMsg`。同一条助手消息中的函数调用、回执、文本按出现顺序转换。这里仅测试消息协议，实测调用编号一致、工具成功和答复内容三项检查均通过。

## 适配边界

- 每条 user 消息开启一轮。文本、工具参数、工具回执和发送者进入事件，系统提示和 thinking 块不写入报告。多智能体传递的中间答复也可为 answer，请在规则中指定 agent。
- 助手消息按连续可见正文计数。忽略 `thinking` 后，同一条消息内相邻的 `text` 块用换行连接。工具请求、回执和新消息都会分隔正文。有待返回的工具或同条消息后面还有工具请求时，正文记为 `message`，其余记为 `answer`。例如同一条答复里的 A、B 两块只算一次答复，分两条发出则算两次。
- 工具请求使用 `data.arguments`，回执文本使用 `data.text`，二者均带 `data.call_id`。有 state 时保留，结果事件本身不等于业务成功。
- 只支持完整文本记录。重复调用编号、孤立回执、缺失回执、仍在执行的工具、非文本工具输出和未支持的块会被拒绝。普通文本片段无法自动判定是否完整，导入前请先合并流式输出并清理敏感字段。
- 参考 [AgentScope 源码](https://github.com/agentscope-ai/agentscope)、[1.0.21 发布包](https://pypi.org/project/agentscope/1.0.21/)、[2.0.13 消息与事件](https://docs.agentscope.io/en/versions/2.0.13/building-blocks/message-and-event)。

# Spring AI 文本轨迹适配

在现有 Spring AI 项目中，将 [SpringAiTrace.java](src/main/java/studio/eval/SpringAiTrace.java) 加到源码目录。传入按实际顺序收集的完整消息列表，包含工具请求和工具回执。用 Jackson 默认字段名和包含空值的配置输出 JSON。

```java
var projected = SpringAiTrace.export(messages);
new ObjectMapper().writeValue(outputFile, projected);
```

接口过滤系统消息和元数据。正文、工具参数和回执仍需自行脱敏。测试使用真实的 Spring AI 1.1.8 消息对象和合成内容，没有访问模型或业务接口。

## 运行示例

在项目根目录执行以下命令。需要 JDK 17、Maven 3.9 和 Python 3.10 或更高版本。第一次 Maven 构建需能访问 Maven Central。以下命令先构造一次查询构建结果的对话，再把实际导出记录传给 Python 评分。

```sh
mvn -f integrations/spring-ai/pom.xml test
python3 - <<'PY'
from pathlib import Path
import json
from agent_eval import report
from agent_eval.adapters.spring_ai import from_spring_ai

root = Path("integrations/spring-ai")
messages = json.loads((root / "target/messages.json").read_text(encoding="utf-8"))
cases = json.loads((root / "sample.json").read_text(encoding="utf-8"))
cases[0]["events"] = from_spring_ai(messages)
summary = report(cases)["summary"]
print(summary)
assert summary["gate"]
PY
```

工作台可以直接导入 [sample.json](sample.json)，它包含上面示例生成的事件和三项断言。对自己的数据，请定义与业务一致的规则。

## 边界

- 只接受本模块导出的文本消息。多媒体或未支持的类型在 Java 层直接报错。
- 工具调用的 type 需为 function，arguments 是 JSON 对象字符串。通过唯一调用 ID 关联工具结果，支持同批多次调用的乱序回执。未配对的 ID、回执名称不匹配或格式异常都会被拒绝。
- 工具请求和文本回执无法证明真正写入业务系统。可单独用原生事件补充状态证据或记录智能体委派。使用 ChatClient 时需另行保留工具交互，单独的最终回复不足以还原过程。
- [Spring AI AssistantMessage 文档](https://docs.spring.io/spring-ai/docs/1.1.x/api/org/springframework/ai/chat/messages/AssistantMessage.html) · [ToolResponseMessage 文档](https://docs.spring.io/spring-ai/docs/1.1.x/api/org/springframework/ai/chat/messages/ToolResponseMessage.html)

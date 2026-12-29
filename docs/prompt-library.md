# Prompts and Playground · 提示词库与在线调试

Start with `python3 -m agent_eval serve --db :memory:` from the source root. No model or API key is needed for this walkthrough.

在源码根目录运行上述命令即可离线试用，无需模型或密钥。

1. Open [More tools → Prompts](http://127.0.0.1:8765/?view=prompts&lang=en). Choose **Use example**, enter a name and click **Save version**. Edit and save again under the same name.
2. Select **v1** and **Restore draft**. Click **Open in Playground** to preview the request, then **Copy JSON** to copy it. No model is called.
3. Return to **Prompts** in the sidebar. Save the restored draft under the same name to add a new version. **Delete** removes every version of that prompt after confirmation.

1. 从侧栏打开[更多工具 → 提示词管理](http://127.0.0.1:8765/?view=prompts)，点「填入示例」，填写名称后点「保存版本」。修改内容后用原来的名字再保存一次。
2. 选择 **v1**，点「恢复到草稿」。点「进入在线调试」预览请求，再点「复制 JSON」。这两步都不会调用模型。
3. 从侧栏回到「提示词管理」，用原来的名字保存草稿，就会新增一个版本。点「删除」并确认会移除该提示词的所有版本。

**Storage.** Only **Save version** persists the name, system instructions and user message. Versions live in plain text in this browser's `localStorage` for this origin, including port. They are separate from SQLite and survive `--db :memory:`. Clearing site data removes them. Remove secrets before saving or copying.

**存储范围。** 仅「保存版本」会将名称、系统指令及用户消息明文写入当前浏览器的 `localStorage`，按协议、主机和端口区分。即使使用 `--db :memory:` 也会保留，清除站点数据会丢失。请先移除密钥和敏感信息。

**Optional model call.** [More tools → Settings](http://127.0.0.1:8765/?view=settings&lang=en) shows the server configuration and a local startup command. Review [request limits](playground.md) and costs. In Playground, confirm the destination to send one request. Stopping the wait cannot guarantee cancellation or prevent charges.

**可选模型调用。** 打开[更多工具 → 系统设置](http://127.0.0.1:8765/?view=settings)查看服务配置和本机启动命令。核对[发送限制](playground.md)和费用后，在「在线调试」确认目标再发送一次。停止等待后，模型服务仍可能继续处理和计费。

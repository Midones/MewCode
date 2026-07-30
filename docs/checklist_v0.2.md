# MewCode 工具系统 Checklist

> 每一项通过运行代码或观察行为来验证，聚焦系统行为。

## 实现完整性

- [ ] **CHK01:** 六个核心工具均可被导入并调用 `execute()`，返回 `ToolResult(success=bool, content=str)`（验证：`python -c "from mewcode.tools.tools import get_all_tools; import asyncio; [asyncio.run(t.execute({})) for t in get_all_tools()]"` 无异常）
- [ ] **CHK02:** `ToolRegistry` 能注册工具、按名查找、列出全部（验证：`python -c "from mewcode.tools import ToolRegistry; r = ToolRegistry(); r.register(mock); assert r.get('mock') is not None; assert len(r.list_all()) == 1"`）
- [ ] **CHK03:** `ToolRegistry.to_openai_schema()` 输出正确的 OpenAI tools 格式（验证：输出为 `list[dict]`，每项含 `type`、`function.name`、`function.description`、`function.parameters`）
- [ ] **CHK04:** `ToolRegistry.to_anthropic_schema()` 输出正确的 Anthropic tools 格式（验证：输出为 `list[dict]`，每项含 `name`、`description`、`input_schema`）
- [ ] **CHK05:** `read_file` 支持偏移和行数限制（验证：对大文件 `offset=10, limit=5` 只返回第 11-15 行）
- [ ] **CHK06:** `write_file` 创建或覆盖文件（验证：写入 `/tmp/test.txt` → 文件存在且内容一致）
- [ ] **CHK07:** `edit_file` 唯一匹配替换成功（验证：`"hello"` → `"hi"` 成功；重复调用报错"未找到匹配"）
- [ ] **CHK08:** `edit_file` 多重匹配报错（验证：文件内容 `"hello hello"` → 报错误含匹配次数和提示）
- [ ] **CHK09:** `execute_command` 返回 stdout、stderr、exit_code（验证：`echo hello && echo world >&2` → content 含 "hello" 和 "world"，exit_code=0）
- [ ] **CHK10:** `search_files` 按 glob 匹配文件路径（验证：`pattern="*.py"` → 列出所有 `.py` 文件）
- [ ] **CHK11:** `search_content` 按正则搜索文件内容（验证：`pattern="class Tool"` → 返回 `base.py:行号:内容`）
- [ ] **CHK12:** `Message` 支持 `tool_calls`、`tool_call_id`、`name` 字段，`role` 支持 `"tool"`、`"system"`（验证：`python -c "from mewcode.provider import Message; m = Message(role='tool', tool_call_id='x', name='f', content='ok'); print(m)"`）
- [ ] **CHK13:** `StreamEvent` 支持 `kind="tool_call_delta"` 和 `tool_call` 字段（验证：`python -c "from mewcode.provider import StreamEvent; e = StreamEvent(kind='tool_call_delta', text='...')"` 无报错）
- [ ] **CHK14:** `ChatAgent` 工具执行循环存在且逻辑正确（验证：阅读 `chat.py` 确认 while loop + tool_calls 检测 + 执行 + 回灌逻辑）

## 集成

- [ ] **CHK15:** OpenAI provider 在请求中发送 `tools` 字段，ToolRegistry 生成的 schema 格式正确（验证：mock httpx 请求，断言 POST body 含 `"tools": [...]` 且格式符合 OpenAI 协议）
- [ ] **CHK16:** Anthropic provider 在请求中发送 `tools` 字段，ToolRegistry 生成的 schema 格式正确（验证：mock httpx 请求，断言 POST body 含 `"tools": [...]` 且格式符合 Anthropic 协议）
- [ ] **CHK17:** OpenAI provider 正确解析流式 `delta.tool_calls` 碎片（验证：mock SSE 流包含 index 0/1 两个工具的碎片 → done 时 `tool_calls` 含两个完整 `ToolCall`）
- [ ] **CHK18:** Anthropic provider 正确解析 `content_block_start(tool_use)` + `input_json_delta` 碎片（验证：mock SSE 流 → done 时 `tool_call` 含完整 `ToolCall`）
- [ ] **CHK19:** `main.py` 启动时注册六个工具，传入 ChatAgent（验证：启动 MewCode → 日志中看到 6 个工具已注册）
- [ ] **CHK20:** 工具执行结果正确追加到 `messages`——assistant 消息含 `tool_calls`，结果作为 `role="tool"` 消息（验证：单元测试检查 messages 列表结构）

## 错误处理与边界

- [ ] **CHK21:** 工具执行超时时返回结构化错误而非崩溃（验证：mock 一个永远不返回的工具，设置 `timeout=0.1` → `ToolResult(success=False, error="工具执行超时 (0.1秒)")`）
- [ ] **CHK22:** 工具抛异常时返回结构化错误而非崩溃（验证：mock 工具 `execute` raise `RuntimeError("boom")` → `ToolResult(success=False, error="工具执行异常: boom")`）
- [ ] **CHK23:** 会话在工具错误后可以继续（验证：发送需要工具的请求 → 工具执行失败 → 模型收到错误 → 可以继续对话）
- [ ] **CHK24:** 注册中心对不存在的工具名返回 `None` 而非抛异常（验证：`registry.get("nonexistent")` → `None`）
- [ ] **CHK25:** `edit_file` 对不存在的文件返回清晰的错误信息（验证：edit 不存在的文件 → `ToolResult(success=False)` 含"文件不存在"）
- [ ] **CHK26:** `search_content` 对无效正则返回错误而非崩溃（验证：`pattern="[invalid"` → `ToolResult(success=False)` 含"正则表达式无效"）

## 编译与测试

- [ ] **CHK27:** `python -m mewcode.main` 启动不报错（验证：在项目根目录运行，TUI 正常显示）
- [ ] **CHK28:** 所有六个工具可脱离 TUI 独立测试（验证：`python -c "from mewcode.tools.tools.read_file import read_file_tool; ..."` 可单独 import 和测试）
- [ ] **CHK29:** 新增一个假工具只需：定义 Tool 子类 → 注册到 ToolRegistry → 不需要改任何其他模块（验证：写一个 `DummyTool`，仅修改 main.py 的注册列表，确认无其他文件改动）

## 端到端场景

- [ ] **CHK30:** 场景一「读文件」：在 TUI 中输入"帮我读一下 mewcode.yaml 的内容" → 模型调用 `read_file` 工具 → 工具返回文件内容 → 模型基于内容回复（验证：TUI 中能看到工具调用状态提示，模型回复引用了实际文件内容）
- [ ] **CHK31:** 场景二「多轮工具调用」：请求"在项目里找所有 Todo 注释，然后把它们写到一个 todo.md 里" → 模型先调 `search_content` 找到所有 TODO → 再调 `write_file` 写入结果（验证：TUI 中看到两次工具调用，`todo.md` 文件被创建且内容正确）
- [ ] **CHK32:** 场景三「错误恢复」：请求"读一个不存在的文件 abc.xxx" → 工具返回错误 → 模型理解错误并告知用户文件不存在（验证：TUI 显示错误信息，模型回复建议检查文件名，会话未崩溃）

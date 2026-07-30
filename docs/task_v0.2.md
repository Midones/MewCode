# MewCode 工具系统 Tasks

## 文件清单

| 操作 | 文件 | 职责 |
|------|------|------|
| 新建 | `mewcode/tools/__init__.py` | 包初始化，re-export 公共接口 |
| 新建 | `mewcode/tools/base.py` | Tool ABC、ToolResult、ToolCall |
| 新建 | `mewcode/tools/registry.py` | ToolRegistry 注册中心 |
| 新建 | `mewcode/tools/tools/__init__.py` | 创建六个工具实例，提供 get_all_tools() |
| 新建 | `mewcode/tools/tools/read_file.py` | ReadFile 工具 |
| 新建 | `mewcode/tools/tools/write_file.py` | WriteFile 工具 |
| 新建 | `mewcode/tools/tools/edit_file.py` | EditFile 工具 |
| 新建 | `mewcode/tools/tools/execute_command.py` | ExecuteCommand 工具 |
| 新建 | `mewcode/tools/tools/search_files.py` | SearchFiles 工具 |
| 新建 | `mewcode/tools/tools/search_content.py` | SearchContent 工具 |
| 修改 | `mewcode/provider/base.py` | Message 加字段，StreamEvent 加 kind |
| 修改 | `mewcode/provider/openai.py` | 请求带 tools，解析 tool_calls delta |
| 修改 | `mewcode/provider/anthropic.py` | 请求带 tools，解析 tool_use 事件 |
| 修改 | `mewcode/chat.py` | 工具执行循环 |
| 修改 | `mewcode/main.py` | 启动时注册工具，传 registry 给 ChatAgent |
| 修改 | `mewcode/tui/app.py` | 显示工具调用进度提示 |

---

## T1: 定义工具基类和数据结构

**文件：** `mewcode/tools/__init__.py`、`mewcode/tools/base.py`
**依赖：** 无

**步骤：**
1. 创建 `mewcode/tools/` 目录和 `__init__.py`
2. 创建 `base.py`，定义三个类：
   - `ToolResult` dataclass：`success: bool`、`content: str`、`error: str | None = None`
   - `ToolCall` dataclass：`id: str`、`name: str`、`arguments: dict`
   - `Tool` ABC：`name`（class-attr str）、`description`（class-attr str）、`parameters`（class-attr dict）、`execute(params)` async abstractmethod、`timeout` property（默认 120.0）
3. 在 `__init__.py` 中 re-export `Tool`、`ToolResult`、`ToolCall`

**验证：** `python -c "from mewcode.tools import Tool, ToolResult, ToolCall; print('OK')"` 无报错

---

## T2: 实现注册中心

**文件：** `mewcode/tools/registry.py`
**依赖：** T1

**步骤：**
1. 创建 `ToolRegistry` 类，内部用 `dict[str, Tool]` 存储
2. 实现 `register(tool)`：按 `tool.name` 登记
3. 实现 `get(name) -> Tool | None`：按名查找
4. 实现 `list_all() -> list[Tool]`：返回全部
5. 实现 `to_openai_schema() -> list[dict]`：
   ```python
   [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}} for t in self.list_all()]
   ```
6. 实现 `to_anthropic_schema() -> list[dict]`：
   ```python
   [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in self.list_all()]
   ```
7. 更新 `tools/__init__.py`，re-export `ToolRegistry`

**验证：** `python -c "from mewcode.tools import ToolRegistry, Tool; r = ToolRegistry(); r.register(DummyTool()); assert r.get('dummy') is not None; print(len(r.to_openai_schema()))"` 无报错且输出 schema 长度

---

## T3: 改造 Provider 抽象层

**文件：** `mewcode/provider/base.py`
**依赖：** T1（需要 ToolCall 概念，但可直接在 provider/base 中 import）

**步骤：**
1. `Message` 类：
   - `role` 类型扩展为 `Literal["user", "assistant", "system", "tool"]`
   - 新增字段：`tool_calls: list[dict] | None = None`、`tool_call_id: str | None = None`、`name: str | None = None`
   - 给现有字段补默认值 `content: str | None = None`、`thinking_content: str | None = None`
2. `StreamEvent` 类：
   - `kind` 扩展 `"tool_call_delta"`
   - 新增字段：`tool_call: ToolCall | None = None`
3. `Provider.chat_stream()` 签名加 `tools: list[dict] | None = None` 参数

**验证：** 运行 `python -c "from mewcode.provider import Message, StreamEvent; m = Message(role='tool', tool_call_id='x', name='f', content='ok'); print(m)"` 无报错

---

## T4: OpenAI Provider 工具支持

**文件：** `mewcode/provider/openai.py`
**依赖：** T3

**步骤：**
1. 在请求体构造中，若 `tools` 非空则加 `"tools": tools`
2. SSE 解析循环中新增 `delta.tool_calls` 处理：
   - 维护 `dict[int, dict]` 缓冲（按 tool_call index → {id, name, arguments}）
   - 遇到有 `index` 的 tool_call delta → 创建/更新缓冲条目
   - `id` 片段 → 更新 `_tool_call_buf[index]["id"]`
   - `function.name` 片段 → 追加到 `_tool_call_buf[index]["name"]`
   - `function.arguments` 片段 → 追加到 `_tool_call_buf[index]["arguments"]`
3. 当 `choices[0].finish_reason == "tool_calls"` 时：
   - 解析所有缓冲条目的 arguments 为 dict（`json.loads`）
   - 按 index 排序，构造 `list[ToolCall]`
   - yield `StreamEvent(kind="tool_call_delta")` + 最终 yield `StreamEvent(kind="done", tool_calls=[...])`
   - 注意：此时 assistant message 的 content 可能为空或部分文本，一并保存

**验证：** mock 一个 SSE 流，包含 `delta.tool_calls` 片段 + `finish_reason: "tool_calls"`，断言 yield 出正确的 `StreamEvent`

---

## T5: Anthropic Provider 工具支持

**文件：** `mewcode/provider/anthropic.py`
**依赖：** T3

**步骤：**
1. 在请求体构造中，若 `tools` 非空则加 `"tools": tools`
2. 新增事件类型处理：
   - `content_block_start` → `content_block.type == "tool_use"` → 创建 `_pending_tool_call: {id, name, input_json: ""}`
   - `content_block_delta` → `delta.type == "input_json_delta"` → 追加 `delta.partial_json` 到 `_pending_tool_call["input_json"]`
3. `message_stop` 之前，若有 `_pending_tool_call`：
   - `json.loads(input_json)` → arguments dict
   - 构造 `ToolCall(id, name, arguments)`
   - yield `StreamEvent(kind="tool_call_delta")` + 最终 yield `StreamEvent(kind="done", tool_calls=[tool_call])`

**验证：** mock SSE 流含 `tool_use` 的 content_block_start → input_json_delta → content_block_stop → message_stop，断言 yield 正确的 ToolCall

---

## T6: read_file 工具

**文件：** `mewcode/tools/tools/read_file.py`
**依赖：** T1

**步骤：**
1. 定义 `ReadFile(Tool)`：
   - `name = "read_file"`、`description = "读取文件内容..."`、`parameters = {JSON Schema}`
   - parameters 包含：`file_path`（string，必需）、`offset`（integer，可选，默认 0）、`limit`（integer，可选，默认 2000）
2. `execute(params)`：
   - 读文件 `file_path`（相对路径基于 `os.getcwd()`）
   - `open(path, encoding="utf-8")`，若 `FileNotFoundError` → 返回 `ToolResult(success=False, ...)`
   - 按 offset/limit 切片行，stderr 提示 `... [N 行已截断]` 如超出
   - 成功返回 `ToolResult(success=True, content=文本)`
3. 创建工具实例 `read_file_tool = ReadFile()`

**验证：** 创建临时文件 → `await read_file_tool.execute({"file_path": tmp, "limit": 5})` → 断言 content 含 5 行

---

## T7: write_file 工具

**文件：** `mewcode/tools/tools/write_file.py`
**依赖：** T1

**步骤：**
1. 定义 `WriteFile(Tool)`：
   - `name = "write_file"`、parameters: `file_path`（string）、`content`（string）
2. `execute(params)`：
   - `open(path, "w", encoding="utf-8")` → write(content)
   - 异常包装成 `ToolResult(success=False, error=...)`
   - 成功返回 `ToolResult(success=True, content=f"文件已写入: {path}")`

**验证：** 写入临时文件 → 断言文件存在且内容一致

---

## T8: edit_file 工具

**文件：** `mewcode/tools/tools/edit_file.py`
**依赖：** T1

**步骤：**
1. 定义 `EditFile(Tool)`：
   - `name = "edit_file"`、parameters: `file_path`（string）、`old_string`（string）、`new_string`（string）
2. `execute(params)`：
   - 读全文
   - `count = text.count(old_string)`
   - 若 `count == 0` → `ToolResult(success=False, error="未找到匹配文本")`
   - 若 `count > 1` → `ToolResult(success=False, error="匹配到 N 处，请提供更多上下文使匹配唯一")`
   - 若 `count == 1` → `text.replace(old_string, new_string)` → 写回 → 成功

**验证：** 文件含 `"hello world"` → execute({old:"hello world", new:"hi"}) → 文件内容变为 `"hi"`；重复调用 → 报错"未找到匹配"

---

## T9: execute_command 工具

**文件：** `mewcode/tools/tools/execute_command.py`
**依赖：** T1

**步骤：**
1. 定义 `ExecuteCommand(Tool)`：
   - `name = "execute_command"`、`timeout` property 返回 60.0
   - parameters: `command`（string）、`working_dir`（string，可选，默认 cwd）
2. `execute(params)`：
   - `asyncio.create_subprocess_shell(cmd, cwd=wd, stdout=PIPE, stderr=PIPE)`
   - `await proc.communicate()` → stdout, stderr, returncode
   - 超时由 ChatAgent 的 `asyncio.wait_for` 处理
   - 格式化为 `ToolResult(success=returncode==0, content=f"stdout:\n{stdout}\nstderr:\n{stderr}\nexit_code: {returncode}")`

**验证：** `await tool.execute({"command": "echo hello"})` → content 含 "hello"，exit_code=0

---

## T10: search_files 工具

**文件：** `mewcode/tools/tools/search_files.py`
**依赖：** T1

**步骤：**
1. 定义 `SearchFiles(Tool)`：
   - `name = "search_files"`、parameters: `pattern`（string，glob）、`path`（string，可选，默认 "."）
2. `execute(params)`：
   - `glob.glob(pattern, root_dir=path, recursive=True)`
   - 结果格式化为每行一个路径
   - 空结果返回 `"未找到匹配的文件"`

**验证：** `await tool.execute({"pattern": "*.py", "path": "mewcode"})` → 列出所有 .py 文件

---

## T11: search_content 工具

**文件：** `mewcode/tools/tools/search_content.py`
**依赖：** T1

**步骤：**
1. 定义 `SearchContent(Tool)`：
   - `name = "search_content"`、parameters: `pattern`（string，正则）、`path`（string，可选，默认 "."）
2. `execute(params)`：
   - `os.walk(path)` 遍历所有文本文件
   - 每行 `re.search(pattern, line)` → 匹配则输出 `文件:行号:内容`
   - `re.error` → 返回 `ToolResult(success=False, error="正则表达式无效: ...")`
   - 结果截断到 1000 行后加 `... [已截断]`

**验证：** `await tool.execute({"pattern": "class.*Tool", "path": "mewcode/tools"})` → 匹配 base.py 中的行

---

## T12: 工具包整合

**文件：** `mewcode/tools/tools/__init__.py`、`mewcode/tools/__init__.py`（更新）
**依赖：** T6-T11

**步骤：**
1. 在 `tools/tools/__init__.py` 中：
   - 导入六个工具实例
   - 实现 `get_all_tools() -> list[Tool]`：返回六个实例的列表
2. 更新 `mewcode/tools/__init__.py`：re-export `get_all_tools`

**验证：** `python -c "from mewcode.tools import get_all_tools; tools = get_all_tools(); assert len(tools) == 6; print([t.name for t in tools])"`

---

## T13: ChatAgent 工具执行循环

**文件：** `mewcode/chat.py`
**依赖：** T3, T12

**步骤：**
1. `ChatAgent.__init__` 加 `registry: ToolRegistry` 参数
2. 改造 `send()` 方法——从单次 `chat_stream` 改为循环：
   ```
   async def send(self, user_input: str):
       self._messages.append(Message(role="user", content=user_input))
       while True:
           # 调用模型
           tool_calls = []
           assistant_content = ""
           async for event in self._provider.chat_stream(self._messages, tools_schema):
               if event.kind == "content_delta":
                   assistant_content += event.text
                   yield event
               elif event.kind == "tool_call_delta":
                   yield event  # 传给 TUI 显示进度
               elif event.kind == "done":
                   if event.tool_calls:
                       tool_calls = event.tool_calls
                   break
               elif event.kind == "error":
                   yield event
                   return
           # 无工具调用 → 终止
           if not tool_calls:
               self._messages.append(Message(role="assistant", content=assistant_content))
               break
           # 有工具调用 → 构造消息 + 执行
           self._messages.append(Message(role="assistant", content=assistant_content or None, tool_calls=[{"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)}} for tc in tool_calls]))
           for tc in tool_calls:
               tool = self._registry.get(tc.name)
               if tool is None:
                   result = ToolResult(success=False, error=f"未知工具: {tc.name}")
               else:
                   try:
                       result = await asyncio.wait_for(tool.execute(tc.arguments), timeout=tool.timeout)
                   except asyncio.TimeoutError:
                       result = ToolResult(success=False, error=f"工具执行超时 ({tool.timeout}秒)")
                   except Exception as e:
                       result = ToolResult(success=False, error=f"工具执行异常: {e}")
               self._messages.append(Message(role="tool", tool_call_id=tc.id, name=tc.name, content=result.content))
               yield StreamEvent(kind="tool_call_delta", text=f"🔧 {tc.name}: {'✓' if result.success else '✗'}")
           # 循环继续
3. 当前 `interrupt()` 逻辑保留，取消的是循环中当前这次 `chat_stream` 调用

**验证：** 手动构造 messages（含 tool_calls 的 assistant + tool result）→ 调 send → 验证循环逻辑（暂不用真实 LLM）

---

## T14: main.py 装配

**文件：** `mewcode/main.py`
**依赖：** T13

**步骤：**
1. 导入 `ToolRegistry`、`get_all_tools`
2. 创建 `registry = ToolRegistry()`
3. `for tool in get_all_tools(): registry.register(tool)`
4. `ChatAgent(config, registry)` 传入 registry

**验证：** `python -m mewcode.main` 启动不报错（config 存在的前提下）

---

## T15: TUI 工具调用进度显示

**文件：** `mewcode/tui/app.py`
**依赖：** T13

**步骤：**
1. 在 `on_input_submitted` 的 StreamEvent 处理循环中，新增 `tool_call_delta` 分支
2. 收到 `tool_call_delta` 事件且有 text 时，调用 `self.messages.write_tool_status(event.text)`（小提示文本）
3. 在 `MessageList` 或直接用现有的 `write_ai_delta` 追加一条工具状态行（灰色小字）

**验证：** 发送需要工具的请求 → TUI 显示 "🔧 read_file: ✓" 类似的状态提示

---

## 执行顺序

```
T1 (base.py)
 │
 ├─→ T2 (registry.py)
 │
 ├─→ T6 (read_file)  ──┐
 ├─→ T7 (write_file) ──┤
 ├─→ T8 (edit_file)  ──┤ 可并行
 ├─→ T9 (execute_cmd)──┤
 ├─→ T10 (search_files)┤
 └─→ T11 (search_content)┘
       │
       ▼
     T12 (工具包整合)
       │
       ▼
T3 (provider base) → T4 (openai) ──┐
             └──→ T5 (anthropic)  ──┤
                                    ▼
                               T13 (ChatAgent 循环)
                                    │
                                    ▼
                               T14 (main.py 装配)
                                    │
                                    ▼
                               T15 (TUI 进度显示)
```

T3 可以和 T6-T11 并行（它们不互依赖），但 T4/T5 依赖 T3，T13 依赖 T4/T5 和 T12。

# MewCode 工具系统 Plan

## 架构概览

新增 `mewcode/tools/` 包，包含工具基类、注册中心和六个核心工具实现。改动 `provider/` 层支持工具调用流，改动 `chat.py` 实现工具执行循环。

```
┌──────────────────────────────────────────────────────┐
│                      TUI 层                           │
│  app.py / widgets/  （改动极小——新增事件类型提示）     │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│                   ChatAgent                          │
│  chat.py  ← 核心改动：工具执行循环                     │
│  1. 调 provider.chat_stream(messages, tools)          │
│  2. 收集 StreamEvent                                   │
│     ├─ content_delta → 追加显示文本                    │
│     └─ tool_call_delta → 缓冲拼接 ToolCall              │
│  3. 逐个执行工具 → ToolResult                          │
│  4. 格式化 tool result message → 追加到 messages       │
│  5. 循环回第 1 步                                     │
│  终止条件：模型返回纯文本（无 tool_calls）              │
└──────┬──────────────────────┬────────────────────────┘
       │                      │
┌──────▼──────────┐   ┌──────▼──────────────────────────┐
│   Provider 层    │   │        Tools 层                  │
│ base/openai/     │   │                                 │
│ anthropic        │   │  registry.py → ToolRegistry      │
│                  │   │  base.py → Tool ABC, ToolResult   │
│ + tools 参数     │   │  tools/ → 六个具体工具            │
│ + tool_call 事件 │   │                                 │
└──────────────────┘   └─────────────────────────────────┘
```

## 核心数据结构

### ToolResult — 工具执行结果

```python
@dataclass
class ToolResult:
    success: bool               # 是否执行成功
    content: str                # 成功时的输出内容（或错误描述）
    error: str | None = None    # 失败时的错误类型/详情
```

### Tool — 工具抽象基类

```python
class Tool(ABC):
    name: str                   # 工具名（如 "read_file"）
    description: str            # 自然语言描述（告诉模型何时使用）
    parameters: dict            # JSON Schema 参数定义

    @abstractmethod
    async def execute(self, params: dict) -> ToolResult: ...

    @property
    def timeout(self) -> float:
        """可覆盖，默认 120 秒"""
        return 120.0
```

### ToolCall — 模型发起的工具调用请求

```python
@dataclass
class ToolCall:
    id: str                     # 调用 ID（API 分配）
    name: str                   # 工具名
    arguments: dict             # 解析好的参数
```

### Message（改动现有）

```python
@dataclass
class Message:
    role: Literal["user", "assistant", "system", "tool"]
    content: str | None = None
    thinking_content: str | None = None
    tool_calls: list[dict] | None = None      # 新增：assistant 的工具调用原始 dict
    tool_call_id: str | None = None           # 新增：tool 消息的调用 ID
    name: str | None = None                   # 新增：tool 消息对应的工具名
```

### StreamEvent（改动现有）

```python
@dataclass
class StreamEvent:
    kind: Literal[
        "thinking_delta", "content_delta",
        "tool_call_delta",   # 新增：工具调用 JSON 碎片
        "done", "error"
    ]
    text: str | None = None
    tool_call: ToolCall | None = None  # 新增：done 时可附带完整解析结果
```

### ToolRegistry — 注册中心

```python
class ToolRegistry:
    def register(self, tool: Tool) -> None: ...
    def get(self, name: str) -> Tool | None: ...
    def list_all(self) -> list[Tool]: ...
    def to_openai_schema(self) -> list[dict]: ...
    def to_anthropic_schema(self) -> list[dict]: ...
```

## 模块设计

### 模块 A: `mewcode/tools/base.py` — 工具基类

**职责：** 定义 `Tool` 抽象类（name, description, parameters, execute, timeout）和 `ToolResult`、`ToolCall` 数据类。

**对外接口：** `Tool` ABC, `ToolResult`, `ToolCall`

**依赖：** 无

### 模块 B: `mewcode/tools/registry.py` — 注册中心

**职责：** 登记工具、按名查找、导出两种协议的工具定义 schema。

**对外接口：** `ToolRegistry` 类

**依赖：** `tools/base.py`

### 模块 C: `mewcode/tools/tools/` — 六个工具实现

| 文件 | 工具 | execute 逻辑 |
|------|------|-------------|
| `read_file.py` | `read_file` | `open()` + 偏移/行数切片，文件不存在返回 error |
| `write_file.py` | `write_file` | `open("w")` + write，异常包装成 error |
| `edit_file.py` | `edit_file` | 读全文 → `str.find(old)` → 匹配次数检查 → 替换写回 |
| `execute_command.py` | `execute_command` | `asyncio.create_subprocess_shell` → 捕获 stdout/stderr/returncode |
| `search_files.py` | `search_files` | `glob.glob(pattern, recursive=True)` |
| `search_content.py` | `search_content` | `re.search` + 逐文件遍历，返回 `文件名:行号:内容` |

**对外接口：** 每个文件导出一个 `Tool` 子类实例

**依赖：** `tools/base.py`

### 模块 D: `provider/base.py` — Provider 抽象（改动）

**改动点：**
- `Message` 加 `tool_calls`、`tool_call_id`、`name` 字段，`role` 扩展 `"tool"` 和 `"system"`
- `StreamEvent.kind` 扩展 `"tool_call_delta"`，加 `tool_call` 字段
- `chat_stream()` 签名加 `tools: list[dict]` 可选参数

### 模块 E: `provider/openai.py` — OpenAI 适配（改动）

**改动点：**
- 请求体加 `"tools": tools`
- SSE 解析新增 `delta.tool_calls` 处理：按 index 缓冲 id/name/arguments 碎片，arguments 逐步拼接
- `finish_reason: "tool_calls"` 时把解析完成的 `ToolCall` 挂到 `StreamEvent.tool_call`

### 模块 F: `provider/anthropic.py` — Anthropic 适配（改动）

**改动点：**
- 请求体加 `"tools": tools`
- 解析新增事件：`content_block_start`（type=`tool_use`）→ 创建 ToolCall 缓冲；`content_block_delta`（type=`input_json_delta`）→ 拼接 arguments JSON
- `content_block_stop` 时完成 ToolCall 组装

### 模块 G: `chat.py` — 工具执行循环（核心改动）

**职责改为：** 检测 tool_calls → 执行 → 回灌 → 循环，直到纯文本。

**流程：**

1. 调 `provider.chat_stream(messages, tools)`
2. 收集所有 `StreamEvent`：
   - `content_delta` → 实时推到 TUI + 积累 assistant 文本
   - `tool_call_delta` → 缓冲 JSON，`done` 时拿到完整 `ToolCall`
3. 若 `done` 时存在 `tool_calls`：
   - 构造 assistant message（含 tool_calls）
   - 逐个执行：`registry.get(name)` → `tool.execute(arguments)` 带超时
   - 成功/失败均构造 tool role message 追加到 `messages`
   - 回到步骤 1
4. 若无 `tool_calls`（纯文本回复）：
   - 构造 assistant message 追加到 `messages`
   - 循环终止

## 模块交互

### 调用链（一次带工具调用的请求）

```
用户输入 "帮我读 mewcode.yaml"
  │
  ▼
chat.py: send(user_input)
  │
  ├─ messages.append(Message(role="user", content="..."))
  │
  ├─ registry.to_openai_schema() → tools 列表
  │
  └─ await provider.chat_stream(messages, tools)
        │
        ▼
      provider/openai.py 或 anthropic.py
        │  构造带 tools 的请求体，发 SSE POST
        │  逐行解析响应，按协议映射到 StreamEvent
        │  yield StreamEvent(kind="content_delta" | "tool_call_delta" | "done")
        │
        ▼
      chat.py: 收 StreamEvent
        │
        ├─ content_delta  → TUI 实时显示文本
        │
        ├─ tool_call_delta → 缓冲 index/id/name/arguments 碎片
        │
        └─ done
             │
             ├─ 有 tool_call? → 解析出 ToolCall(id, name, arguments)
             │    │
             │    ├─ tool = registry.get(name)
             │    ├─ result = await asyncio.wait_for(
             │    │       tool.execute(arguments), timeout=tool.timeout)
             │    │    ├─ TimeoutError → ToolResult(success=False, error="超时 N 秒")
             │    │    └─ 异常        → ToolResult(success=False, error=str(exc))
             │    │
             │    ├─ messages.append(Message(role="assistant", tool_calls=[{...}]))
             │    ├─ messages.append(Message(role="tool", tool_call_id=id,
             │    │     name=tool.name, content=result.content))
             │    │
             │    └─ 循环回 chat_stream() → 模型看到工具结果
             │
             └─ 无 tool_call? → 纯文本回复，终止
                   messages.append(Message(role="assistant", content=text))
```

### 数据流

```
main.py 启动
  │
  ├── load_config()
  ├── registry = ToolRegistry()
  ├── registry.register(read_file_tool)   x6
  ├── agent = ChatAgent(config, registry)
  │
  │    user_input ──→  ChatAgent.send()
  │                         │
  │    ┌────────────────────┼─────────────────────┐
  │    │                    │                     │
  │    ▼                    ▼                     ▼
  │  registry         provider               Tool
  │  .to_*_schema()   .chat_stream()         .execute()
  │    │                 │                     │
  │    │                 ▼                     │
  │    └─────────→  tools []  ← 请求体         │
  │                  │                         │
  │                  └──→ SSE stream ──→ StreamEvent
  │                              │
  │                              └──→ ToolCall ──→ execute() ──→ ToolResult
  │                                    │                              │
  │                                    └── tool message ←─────────────┘
  │                                          │
  │                                          ▼
  │                                   messages.append()
  │                                          │
  └──────────────────── 循环 ─────────────────┘
```

## 文件组织

```
mewcode/
├── main.py                          # 启动时注册全部工具，传 registry 给 ChatAgent
├── chat.py                          # ★核心改动：工具执行循环
│
├── tools/                           # ★新建包
│   ├── __init__.py                  # re-export Tool, ToolResult, ToolCall, ToolRegistry
│   ├── base.py                      # Tool ABC, ToolResult, ToolCall
│   ├── registry.py                  # ToolRegistry
│   └── tools/                       # 工具实现子包
│       ├── __init__.py              # 创建六个工具实例，提供 get_all_tools()
│       ├── read_file.py             # ReadFile
│       ├── write_file.py            # WriteFile
│       ├── edit_file.py             # EditFile
│       ├── execute_command.py       # ExecuteCommand
│       ├── search_files.py          # SearchFiles
│       └── search_content.py        # SearchContent
│
├── provider/
│   ├── __init__.py                  # 不变（仍 re-export Message, StreamEvent 等）
│   ├── base.py                      # ★改动：Message 加字段，StreamEvent 加 kind
│   ├── openai.py                    # ★改动：请求带 tools，解析 tool_calls delta
│   ├── anthropic.py                 # ★改动：请求带 tools，解析 tool_use 事件
│   └── factory.py                   # 不变
│
├── config/                          # 不变
└── tui/                             # 小改：tool_call_delta 事件显示进度提示
```

## 技术决策

| 决策点 | 选择 | 理由 |
|--------|------|------|
| 工具执行方式 | 串行逐个执行 | 无竞态，执行完一个立即回灌，模型可根据结果调整下一个工具的参数 |
| 用户审批 | 不实现，全部自动执行 | 聚焦工具调度闭环，审批作为后续功能；当前用户自己用 MewCode |
| 上下文窗口 | 不截断，全量回灌 | 先跑通闭环，token 超限后续再加截断逻辑 |
| 工作目录 | `os.getcwd()`，不设沙箱 | 简单，用户通过命令行启动，自行负责操作范围 |
| edit_file 匹配策略 | 原文唯一匹配替换（`str.find`） | 简单可靠，匹配不到或多重匹配报错让模型重试，避免静默损坏 |
| execute_command 实现 | `asyncio.create_subprocess_shell` | 异步不阻塞 event loop，`subprocess.run` 会阻塞 TUI |
| 工具结果消息格式 | `role: "tool"`（OpenAI）/ `type: "tool_result"`（Anthropic） | 按各协议原生格式构造，不发明中间格式 |
| schema 导出 | 注册中心负责，按 provider 生成 | 解耦——工具不知道 API 格式，provider 不知道有哪些工具 |
| 工具注册时机 | main.py 启动时一次性注册 | spec 明确不做运行时热加载 |
| 日志 | 工具调用记录输出到 stderr / 文件 | 方便调试 Agent 行为，不干扰 TUI 显示 |

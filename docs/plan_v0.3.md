# MewCode Agent Loop Plan

## 架构概览

五个组件，其中三个新增、两个改造：

1. **AgentExecutor**（新增）— 自主循环的引擎。持有循环状态（轮数、未知工具连续计数、取消标志），驱动「调 LLM → 收集 → 调度工具 → 回灌」循环，负责**全部停止条件**与进度事件。
2. **StreamCollector**（新增）— 双路流式收集器。包裹 provider 的事件流：实时透传增量给界面，同时累积完整响应（正文、思考、Token 用量），流结束时暴露完整的「本轮结果」。
3. **ToolScheduler**（新增）— 多工具分批调度。按 `side_effect` 拆分：只读工具并发（`asyncio.gather`）、副作用工具串行，结果按**原始调用顺序**回灌。
4. **ChatAgent**（改造，变薄）— 会话持有者。保留消息历史、Provider、注册表；**新增 mode 状态**（`plan`/`do`）；执行逻辑委托给 AgentExecutor。
5. **Provider / StreamEvent**（扩展）— 事件模型增加 `progress`、`token_usage` 类型与 `done` 的停止原因；两个 provider 增加 Token 用量提取。

## 核心数据结构

### StreamEvent（扩展，`provider/base.py`）

```python
@dataclass
class StreamEvent:
    kind: str            # thinking_delta | content_delta | tool_call_delta
                         # | progress | token_usage | done | error
    text: str = ""
    tool_calls: list[ToolCall] | None = None
    usage: dict | None = None         # token_usage: {"input_tokens":..,"output_tokens":..}
    round: int | None = None           # progress: 当前轮数
    max_rounds: int | None = None      # progress: 迭代上限
    stop_reason: str | None = None     # done: "done"|"max_rounds"|"unknown_tool"|"error"|"cancelled"
```

### Tool（加字段，`tools/base.py`）

```python
class Tool(ABC):
    name: str = ""
    description: str = ""
    parameters: dict = {}
    side_effect: bool = False    # 新增：默认只读（可并发、plan 可用）
```

`write_file` / `edit_file` / `execute_command` 声明 `side_effect = True`。

### RoundResult（新增，collector 产物）

```python
@dataclass
class RoundResult:
    content: str                        # 完整正文
    thinking: str                       # 完整思考
    tool_calls: list[ToolCall] | None   # 解析好的工具调用
    usage: dict | None                  # Token 用量
```

## 核心接口

### AgentExecutor

```python
class AgentExecutor:
    def __init__(self, provider, registry,
                 max_rounds: int = 10,
                 unknown_tool_limit: int = 3): ...
    async def run(self, messages, mode: str = "do") -> AsyncIterator[StreamEvent]: ...
    def cancel(self) -> None: ...
```

### StreamCollector

```python
class StreamCollector:
    def __init__(self, events: AsyncIterator[StreamEvent]): ...
    def __aiter__(self): return self
    async def __anext__(self) -> StreamEvent: ...
    # ↑ 逐事件透传 + 内部累积
    @property
    def result(self) -> RoundResult: ...
```

### ToolScheduler

```python
async def schedule(calls: list[ToolCall], registry) -> list[ToolResult]:
    """只读并发 + 副作用串行；返回按原始调用顺序的结果列表"""
```

### ToolRegistry（加 mode 过滤）

```python
def to_openai_schema(self, *, mode: str = "do") -> list[dict]
def to_anthropic_schema(self, *, mode: str = "do") -> list[dict]
# mode="plan" 时过滤掉 side_effect=True 的工具
```

### ChatAgent（变薄）

```python
class ChatAgent:
    @property
    def mode(self) -> str: ...          # "do" | "plan"
    def set_mode(self, mode: str) -> None: ...
    async def send(self, user_input) -> AsyncIterator[StreamEvent]:
        yield from self._executor.run(self._messages, self._mode)
    def interrupt(self) -> None: ...    # 委托 executor.cancel()
```

## 模块设计

### AgentExecutor（新增 `agent/executor.py`）

**职责：** 驱动 ReAct 自主循环，持有全部停止条件状态（轮数、未知工具连续计数、取消标志）。
**对外接口：** `run(messages, mode)` 流式产出事件；`cancel()` 请求取消。
**依赖：** Provider、ToolRegistry、StreamCollector、ToolScheduler。

`run` 每轮执行：
1. `yield progress` 事件（当前轮 / 上限）
2. 按 mode 生成 tools_schema（plan 模式过滤副作用工具）
3. 用 StreamCollector 包裹 `provider.chat_stream(messages, tools)`，逐事件透传给界面
4. 若流中出现 `error` → 停止，`stop_reason="error"`
5. 取 `collector.result`（RoundResult）
6. **停止条件判断**：
   - 无 tool_calls → 追加 assistant 消息，`stop_reason="done"`，结束
   - 本轮含未知工具 → 连续计数 +1；全部已知 → 计数清零
   - 计数达阈值（3）→ `stop_reason="unknown_tool"`，结束
   - 轮数达上限（10）→ `stop_reason="max_rounds"`，结束
7. 有 tool_calls → 追加 assistant 消息（含 tool_calls），调 `schedule()` 执行
8. 结果按原顺序回灌 tool 消息，yield 工具结果状态事件，进入下一轮

### StreamCollector（新增 `agent/collector.py`）

**职责：** 双路流式收集——实时透传增量给界面 + 累积完整响应。
**对外接口：** 异步迭代器（`__anext__` 透传事件）；`result` 属性在流结束后返回 `RoundResult`。
**依赖：** 仅 StreamEvent。
**内部：** 缓存正文、思考、工具调用（取自 done 事件）、Token 用量（取自 token_usage 事件），流结束时组装 RoundResult。**对两种协议通用**，协议差异已由 provider 消化。

### ToolScheduler（新增 `agent/scheduler.py`）

**职责：** 多工具分批并发调度。
**对外接口：** `async schedule(calls, registry) -> list[ToolResult]`。
**逻辑：**
1. 每个 call 经 registry 解析为工具实例；未知工具直接构造失败 ToolResult（`"未找到工具 X"`）
2. 拆两批：`side_effect=False`（只读）与 `side_effect=True`（副作用）
3. 只读批 `await asyncio.gather(...)` 并发执行；副作用批逐个串行执行
4. 结果按**原始 calls 顺序**重排回灌（保留索引），保证与调用 ID 对应

### ChatAgent（改造 `chat.py`）

**职责：** 会话持有者，变薄。
**对外接口：** `send()` / `set_mode()` / `interrupt()` / `mode` / `current_model` / `messages`。
**内部：** 持有 provider、registry、messages、mode、executor。schema 生成按 mode 过滤（委托 registry 的 `mode` 参数）。`interrupt()` 委托 `executor.cancel()`。

### Provider（扩展）

- **openai.py：** 请求体加 `stream_options={"include_usage": true}`；从流末 chunk 提取 usage → 结束时 emit `token_usage` 事件。**若协议不支持返回 usage → 事件照发但 `usage=None`，不报错**（DeepSeek 兼容性不确定，做降级）。
- **anthropic.py：** 从 `message_start`（input_tokens）+ `message_delta`（output_tokens）提取 → `message_stop` 前 emit `token_usage`。

## 模块交互

```
用户输入「找出所有 TODO 写入 todo.md」
      │
      ▼
TUI app.py on_input_submitted
      │  处理 /plan /do → agent.set_mode()
      │  async for event in agent.send(text)
      ▼
ChatAgent.send()
      │  追加 user 消息
      │  executor.run(messages, mode)
      ▼
AgentExecutor.run ──────────────── 循环 ───────────────────────┐
      │  每轮先 yield progress(round, max)                      │
      ▼                                                         │
 StreamCollector(provider.chat_stream(messages, tools))         │
      │  tools 按 mode 过滤（plan 只留只读）                      │
      │  实时透传 content/thinking/tool deltas ──→ TUI 逐字显示   │
      ▼                                                         │
 collector.result = RoundResult                                 │
      │                                                         │
      ├─ 无 tool_calls → 追加 assistant, done("done") → 结束      │
      │                                                         │
      └─ 有 tool_calls → 追加 assistant(含 tool_calls)           │
              │                                                 │
              ▼                                                 │
          ToolScheduler.schedule(calls, registry)               │
              │  只读 asyncio.gather（并发）                       │
              │  副作用逐个串行                                    │
              │  未知工具计数检测 → 超阈值则停                     │
              ▼                                                 │
          结果按原顺序回灌 tool 消息 → yield 工具状态事件          │
              │                                                 │
              └──────── 进入下一轮（或触发停止条件）──────────────┘
```

## 文件组织

```
mewcode/
├── agent/                       ← 新增包
│   ├── __init__.py              — 导出 AgentExecutor、StreamCollector、schedule
│   ├── executor.py              — AgentExecutor：循环、停止条件、进度事件
│   ├── collector.py             — StreamCollector + RoundResult
│   └── scheduler.py             — schedule()：分批并发调度
├── chat.py                      — ChatAgent 变薄：会话状态 + mode + 委托 executor
├── provider/
│   ├── base.py                  — StreamEvent 扩展（progress/token_usage/stop_reason 字段）
│   ├── openai.py                — 加 stream_options + usage 提取 + token_usage 事件
│   └── anthropic.py             — 加 usage 提取 + token_usage 事件
├── tools/
│   ├── base.py                  — Tool 加 side_effect 字段
│   ├── registry.py              — to_openai/anthropic_schema 加 mode 过滤
│   └── tools/
│       ├── write_file.py        — side_effect = True
│       ├── edit_file.py         — side_effect = True
│       └── execute_command.py   — side_effect = True
└── tui/
    ├── app.py                   — /plan /do 命令、模式状态显示
    └── widgets/
        ├── footer.py            — 模式状态提示
        └── messages.py          — 新事件渲染（progress / token_usage / stop_reason）
```

## 技术决策

| 决策点 | 选择 | 理由 |
|--------|------|------|
| side_effect 判定 | Tool class-attr，默认 False | 声明式，调度器零改动，新增工具自带行为 |
| 循环放置 | 独立 AgentExecutor | 已确认；可脱离 TUI 单测 |
| 事件模型 | 扩展 StreamEvent（新增 kind + 字段），不引入新事件总线 | 保持单事件通道，TUI 改动最小 |
| 并发调度 | `asyncio.gather` 并发只读 + 串行副作用，按原序重排 | Python asyncio 原生支持；结果顺序稳定 |
| 计划存储 | 不存储，留在对话历史 | 已确认 |
| plan 过滤 | schema 生成时按 mode 过滤（registry 层） | 复用现有导出逻辑，改动集中一处 |
| 未知工具阈值 | 连续 3 轮含未知工具即停 | 已确认默认值 |
| 迭代上限 | 10 轮，构造函数参数可配置 | 沿用 v0.2 默认，可测 |
| Token 提取 | OpenAI: `stream_options` + 流末 chunk；Anthropic: `message_start`/`message_delta`；不支持则 `usage=None` | 协议原生支持；缺失降级不报错 |
| 取消机制 | executor 持有取消标志 + CancelledError 处理 | 延续 v0.2 中断路径 |

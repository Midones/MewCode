# MewCode Agent Loop Tasks

## 文件清单

| 操作 | 文件 | 职责 |
|------|------|------|
| 修改 | `mewcode/provider/base.py` | StreamEvent 扩展字段（usage/round/max_rounds/stop_reason） |
| 修改 | `mewcode/tools/base.py` | Tool 加 `side_effect` 字段 |
| 修改 | `mewcode/tools/tools/write_file.py` | 声明 `side_effect=True` |
| 修改 | `mewcode/tools/tools/edit_file.py` | 声明 `side_effect=True` |
| 修改 | `mewcode/tools/tools/execute_command.py` | 声明 `side_effect=True` |
| 修改 | `mewcode/tools/registry.py` | schema 导出加 mode 过滤 |
| 新建 | `mewcode/agent/collector.py` | StreamCollector + RoundResult |
| 新建 | `mewcode/agent/scheduler.py` | schedule(): 分批并发调度 |
| 新建 | `mewcode/agent/executor.py` | AgentExecutor：循环 + 停止条件 |
| 修改 | `mewcode/provider/openai.py` | usage 提取 + token_usage 事件 |
| 修改 | `mewcode/provider/anthropic.py` | usage 提取 + token_usage 事件 |
| 新建 | `mewcode/agent/__init__.py` | 导出 AgentExecutor/StreamCollector/schedule |
| 修改 | `mewcode/chat.py` | ChatAgent 变薄 + mode + 委托 executor |
| 修改 | `mewcode/tui/widgets/footer.py` | 模式状态提示 |
| 修改 | `mewcode/tui/widgets/messages.py` | 新事件渲染（progress/token_usage/stop_reason） |
| 修改 | `mewcode/tui/app.py` | /plan /do 命令处理 |
| 新建 | `tests/test_agent.py` | Executor/Collector/Scheduler 单测 |

## T1: StreamEvent 扩展

**文件：** `mewcode/provider/base.py`
**依赖：** 无
**步骤：**
1. `StreamEvent` 增加字段：`usage: dict|None=None`、`round: int|None=None`、`max_rounds: int|None=None`、`stop_reason: str|None=None`
2. 更新 `kind` 文档注释，加入 `progress`、`token_usage` 类型；说明 `done` 的 stop_reason 取值

**验证：** `python -c "from mewcode.provider.base import StreamEvent; e = StreamEvent(kind='done', stop_reason='done', usage={'input_tokens':1}); print(e)"` 无报错

## T2: Tool 加 side_effect 字段

**文件：** `mewcode/tools/base.py`
**依赖：** 无
**步骤：**
1. `Tool` 类加类属性 `side_effect: bool = False`
2. 更新 docstring 说明字段含义（决定并发与 plan 可用性）

**验证：** `python -c "from mewcode.tools.base import Tool; print(Tool.side_effect)"` 输出 `False`

## T3: 三个副作用工具声明

**文件：** `write_file.py`、`edit_file.py`、`execute_command.py`
**依赖：** T2
**步骤：** 各自类体加 `side_effect = True`

**验证：** `python -c "from mewcode.tools.tools.write_file import WriteFile; from mewcode.tools.tools.edit_file import EditFile; from mewcode.tools.tools.execute_command import ExecuteCommand; assert WriteFile.side_effect and EditFile.side_effect and ExecuteCommand.side_effect; print('ok')"`

## T4: ToolRegistry mode 过滤

**文件：** `mewcode/tools/registry.py`
**依赖：** T2
**步骤：**
1. `to_openai_schema(*, mode="do")`：`mode="plan"` 时过滤 `side_effect=True` 的工具
2. `to_anthropic_schema(*, mode="do")` 同样过滤
3. 更新 docstring

**验证：** mock 注册只读+副作用工具，`to_openai_schema(mode="plan")` 只含只读工具名

## T5: StreamCollector + RoundResult

**文件：** `mewcode/agent/collector.py`
**依赖：** T1
**步骤：**
1. 定义 `RoundResult`（content/thinking/tool_calls/usage）
2. 定义 `StreamCollector`：构造接收 `AsyncIterator[StreamEvent]`；实现 `__aiter__`/`__anext__`——透传每个事件，同时累积 content/thinking（从 delta 拼接）、tool_calls（从 done 事件）、usage（从 token_usage 事件）
3. `result` 属性：返回累积的 `RoundResult`（流结束后调用）

**验证：** mock 一个产出 content_delta + done 的事件流，消费后 `collector.result.content` 等于拼接结果

## T6: ToolScheduler

**文件：** `mewcode/agent/scheduler.py`
**依赖：** T2
**步骤：**
1. `async def schedule(calls, registry) -> list[ToolResult]`
2. 未知工具（`registry.get(name) is None`）→ 构造失败 ToolResult `"未找到工具 X"`
3. 已知工具按 `side_effect` 拆两批：只读批 `await asyncio.gather(...)` 并发；副作用批逐个 `await` 串行
4. 每个调用包 `asyncio.wait_for(tool.execute(params), timeout=tool.timeout)`（沿用 v0.2 超时逻辑）
5. 结果按原始 calls 顺序重排（记录索引）

**验证：** mock 三个只读工具（一个 sleep 0.2）→ 总耗时 < 0.5s 且结果顺序正确；副作用工具执行顺序严格串行

## T7: AgentExecutor 基本循环

**文件：** `mewcode/agent/executor.py`
**依赖：** T1, T5, T6
**步骤：**
1. `AgentExecutor.__init__(provider, registry, max_rounds=10, unknown_tool_limit=3)`
2. `run(messages, mode="do")` 基本骨架：每轮先 `yield progress(round, max_rounds)` → 按 mode 生成 schema → `StreamCollector(provider.chat_stream(...))` 透传事件 → 取 result
3. 无 tool_calls → 追加 assistant 消息，`yield done(stop_reason="done")`，结束
4. 有 tool_calls → 追加 assistant 消息（含 tool_calls）→ `schedule()` → 按原序回灌 tool 消息 → `yield tool_call_delta` 状态事件 → 下一轮

**验证：** mock provider 先返回一轮工具调用再返回纯文本，消费 run() 事件序列：progress → ... → done("done")；messages 历史含 assistant/tool 消息

## T8: AgentExecutor 停止条件

**文件：** `mewcode/agent/executor.py`
**依赖：** T7
**步骤：**
1. **max_rounds**：轮数达上限仍有 tool_calls → `done(stop_reason="max_rounds")`
2. **unknown_tool**：每轮检查 tool_calls 是否有未知工具，有则连续计数+1、否则清零；达 `unknown_tool_limit` → `done(stop_reason="unknown_tool")`
3. **error**：透传时遇到 `kind="error"` 事件 → 立即停止，`stop_reason="error"`，yield 该 error 事件
4. **cancel**：`cancel()` 设置取消标志；run 内部处理 `asyncio.CancelledError`（在 `schedule`/provider await 处）→ 保留已产出内容，`done(stop_reason="cancelled")`

**验证：** 四个 mock 场景分别断言 `stop_reason` 正确

## T9: OpenAI provider usage

**文件：** `mewcode/provider/openai.py`
**依赖：** T1
**步骤：**
1. 请求体加 `"stream_options": {"include_usage": True}`
2. 流末 chunk（含 `usage` 字段）提取 `prompt_tokens`/`completion_tokens`
3. 结束时 `yield token_usage` 事件（`usage={"input_tokens":..,"output_tokens":..}`）；协议不返回 usage → `usage=None` 照发事件

**验证：** mock SSE 含 usage → 断言 token_usage 事件；不含 usage → 事件照发且 usage=None

## T10: Anthropic provider usage

**文件：** `mewcode/provider/anthropic.py`
**依赖：** T1
**步骤：**
1. `message_start` 事件记 `input_tokens`（`message.usage`）
2. `message_delta` 事件记 `output_tokens`（`usage.output_tokens`）
3. `message_stop` 前 `yield token_usage` 事件

**验证：** mock SSE 含 message_start/message_delta → 断言 token_usage 事件数值正确

## T11: agent 包导出

**文件：** `mewcode/agent/__init__.py`
**依赖：** T5, T6, T7
**步骤：** 导出 `AgentExecutor`、`StreamCollector`、`schedule`、`RoundResult`

**验证：** `python -c "from mewcode.agent import AgentExecutor, StreamCollector, schedule, RoundResult; print('ok')"`

## T12: ChatAgent 改造

**文件：** `mewcode/chat.py`
**依赖：** T7, T4, T11
**步骤：**
1. `__init__` 内创建 `AgentExecutor(provider, registry)`
2. 新增 `mode` 属性与 `set_mode(mode)`
3. `send()` 改为：追加 user 消息 → `yield from self._executor.run(self._messages, self._mode)`
4. `interrupt()` 委托 `executor.cancel()`
5. 删除原 send() 内的内联循环与 `_execute_tool`（已移到 scheduler/executor）

**验证：** 运行现有 `tests/test_provider_tools.py` 全部通过；`python -c "import mewcode.chat"` 无报错

## T13: Footer 模式状态

**文件：** `mewcode/tui/widgets/footer.py`
**依赖：** T12
**步骤：**
1. 加 `update_mode(mode)` 方法
2. 显示当前模式（默认执行模式；plan 模式显示「📋 计划模式」），生成中叠加现有状态

**验证：** 构造 Footer 调用 `update_mode("plan")`，文本含「计划模式」

## T14: Messages 新事件渲染

**文件：** `mewcode/tui/widgets/messages.py`
**依赖：** 无（新增独立方法，供 T15 调用）
**步骤：**
1. `write_progress(text)`：渲染循环进度（`第 n/10 轮`，暗色）
2. `write_usage(usage)`：渲染 token 用量（`↑12k ↓3k` 等，usage=None 时跳过）
3. `write_stop_reason(reason)`：`max_rounds`/`unknown_tool`/`error` 时渲染提示行

**验证：** 调用三个方法不报错，输出含预期文本

## T15: App /plan /do 命令

**文件：** `mewcode/tui/app.py`
**依赖：** T12, T13, T14
**步骤：**
1. `on_input_submitted` 开头处理命令：`/plan` → `agent.set_mode("plan")` + footer 更新 + 写入模式切换提示；`/do` → `agent.set_mode("do")` 同上
2. 生成循环中消费新事件：`progress` → `write_progress`；`token_usage` → `write_usage`；`done` 的 stop_reason → `write_stop_reason`
3. `/exit` 逻辑保留

**验证：** 启动 MewCode 输入 `/plan` → footer 显示计划模式；输入普通消息只看到只读工具可被调用

## T16: 测试套件

**文件：** `tests/test_agent.py`
**依赖：** T8
**步骤：**
1. 测试 `StreamCollector`（累积 + 透传）
2. 测试 `ToolScheduler`（并发只读、串行副作用、未知工具、结果顺序）
3. 测试 `AgentExecutor` 五种停止条件（done/max_rounds/unknown_tool/error/cancelled）
4. 测试 `ToolRegistry` mode 过滤

**验证：** `python -m pytest tests/ -v` 全绿（含现有测试）

## 执行顺序

```
T1 ──→ T5 ─┐
            ├─→ T7 ──→ T8 ──→ T16
T2 ──→ T3 ─┴──→ T6 ─┘
   └─→ T4 ──────→ T12 ──→ T15
T1 ──→ T9 ─┐
     └─→ T10┴──→ T11 ─┘
                        T13 → T15
                        T14 → T15
```

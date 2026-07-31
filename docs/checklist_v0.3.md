# MewCode Agent Loop Checklist

> 每一项通过运行代码或观察行为来验证，聚焦系统行为。
> 验收日期：2026-07-31。全部 24 项通过（其中 CHK23/CHK24 为真实 DeepSeek API 端到端）。

## 实现完整性

- [x] **CHK01:** AgentExecutor 已实现且可被调用（验证：`from mewcode.agent import AgentExecutor` + 全部 executor 测试）
- [x] **CHK02:** StreamCollector 双路收集正确（验证：`test_collector_accumulates_and_passes_through` — 透传 + 累积）
- [x] **CHK03:** ToolScheduler 分批调度正确（验证：只读并发总耗时≈单个、副作用串行、结果按原序、未知工具结构化错误）
- [x] **CHK04:** ChatAgent 已变薄并委托 executor（验证：`send()` 事件来自 `executor.run`；`mode`/`set_mode` 可用；中断路径正常）
- [x] **CHK05:** ToolRegistry mode 过滤（验证：plan 模式恰好只剩 `read_file/search_files/search_content`）
- [x] **CHK06:** 三个副作用工具已声明（验证：集成检查 `side_effect` 映射正确）

## 停止条件

- [x] **CHK07:** 模型返回纯文本 → `stop_reason="done"` 正常结束（验证：`test_executor_done`）
- [x] **CHK08:** 迭代上限兜底 → `stop_reason="max_rounds"`，不无限循环（验证：`test_executor_max_rounds` + CHK24 实际触发）
- [x] **CHK09:** 用户取消 → `stop_reason="cancelled"`，已产出内容保留（验证：`test_executor_cancelled`，含 `[已中断]` 标记）
- [x] **CHK10:** 连续 3 次未知工具 → `stop_reason="unknown_tool"`（验证：`test_executor_unknown_tool`，第 3 轮即停）
- [x] **CHK11:** 流式出错 → `stop_reason="error"`，不崩溃（验证：`test_executor_error` + CHK23 首跑 API 400 时优雅停止）

## 事件流

- [x] **CHK12:** 每轮首事件为 `progress`，含 round/max_rounds（验证：`progress 1/5`）
- [x] **CHK13:** OpenAI 协议产出 `token_usage` 事件，数值正确（验证：mock SSE `{input_tokens:12, output_tokens:3}`）
- [x] **CHK14:** Anthropic 协议产出 `token_usage` 事件，数值正确（验证：mock SSE `{input_tokens:8, output_tokens:5}`）
- [x] **CHK15:** 协议无 usage 时降级——事件照发但 `usage=None`，不报错（验证：mock 无 usage 流 + CHK23 真实 DeepSeek 流式返回 None）

## 集成

- [x] **CHK16:** plan 模式请求体的 tools 只含只读工具（验证：mock provider 捕获 tools 恰为三个只读）
- [x] **CHK17:** `/plan` 命令生效（验证：`run_test()` 模拟按键 → mode=plan + footer 显示「计划模式」）
- [x] **CHK18:** `/do` 命令生效（验证：`run_test()` 模拟按键 → mode=do，写工具恢复）
- [x] **CHK19:** 新事件 TUI 渲染（验证：progress / token_usage / stop_reason 渲染方法输出正常）

## 编译与测试

- [x] **CHK20:** 项目可启动（验证：`run_test()` 挂载无异常 + 真实 `python -m mewcode.main` 启动无报错）
- [x] **CHK21:** 全部测试通过（验证：`pytest tests/test_agent.py` 12 passed + `test_provider_tools.py` 直跑全绿）
- [x] **CHK22:** 现有六个工具行为不变（验证：read/write/edit/search/command 冒烟全通过）

## 端到端场景

- [x] **CHK23:** 场景一「自主多轮」：真实 DeepSeek 输入「在项目里找所有 TODO 注释并写入 todo.md」→ 模型自主 6 轮（search_content → search_files+search_content → search_content×2 → execute_command 复核 → write_file），完成并生成 todo.md，`stop_reason=done`，全程无需用户催促
- [x] **CHK24:** 场景二「Plan Mode」：真实 API 下 `/plan` 阶段模型仅调用只读工具（search_files/read_file，schema 强制，副作用工具零调用），`/do` 后立即调用 `edit_file` 完成任务

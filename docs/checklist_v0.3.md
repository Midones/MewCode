# MewCode Agent Loop Checklist

> 每一项通过运行代码或观察行为来验证，聚焦系统行为。

## 实现完整性

- [ ] **CHK01:** AgentExecutor 已实现且可被调用（验证：`python -c "from mewcode.agent import AgentExecutor; print('ok')"`）
- [ ] **CHK02:** StreamCollector 双路收集正确（验证：mock 事件流，透传事件与累积 result 均正确）
- [ ] **CHK03:** ToolScheduler 分批调度正确（验证：只读并发耗时接近单个、副作用串行、结果按原序）
- [ ] **CHK04:** ChatAgent 已变薄并委托 executor（验证：`send()` 事件来自 `executor.run`；`mode`/`set_mode` 可用）
- [ ] **CHK05:** ToolRegistry mode 过滤（验证：`to_openai_schema(mode="plan")` 只含只读工具）
- [ ] **CHK06:** 三个副作用工具已声明（验证：`write_file`/`edit_file`/`execute_command` 的 `side_effect is True`）

## 停止条件

- [ ] **CHK07:** 模型返回纯文本 → `stop_reason="done"` 正常结束（验证：mock 场景断言）
- [ ] **CHK08:** 迭代上限兜底 → `stop_reason="max_rounds"`，不无限循环（验证：mock 持续工具调用，progress 事件 max_rounds=10）
- [ ] **CHK09:** 用户取消 → `stop_reason="cancelled"`，已产出内容保留（验证：cancel 后消费事件断言）
- [ ] **CHK10:** 连续 3 次未知工具 → `stop_reason="unknown_tool"`（验证：mock 连续未知工具断言）
- [ ] **CHK11:** 流式出错 → `stop_reason="error"`，不崩溃（验证：mock provider 发 error 事件断言）

## 事件流

- [ ] **CHK12:** 每轮首事件为 `progress`，含 round/max_rounds（验证：消费 run() 事件序列断言）
- [ ] **CHK13:** OpenAI 协议产出 `token_usage` 事件，数值正确（验证：mock SSE 含 usage 断言）
- [ ] **CHK14:** Anthropic 协议产出 `token_usage` 事件，数值正确（验证：mock SSE message_start/message_delta 断言）
- [ ] **CHK15:** 协议无 usage 时降级——事件照发但 `usage=None`，不报错（验证：mock 不含 usage 的流）

## 集成

- [ ] **CHK16:** plan 模式请求体的 tools 只含只读工具（验证：mock provider 请求，断言 plan 模式 body 过滤）
- [ ] **CHK17:** `/plan` 命令生效（验证：TUI 输入 `/plan` → footer 显示「计划模式」）
- [ ] **CHK18:** `/do` 命令生效（验证：TUI 输入 `/do` → 切回执行模式，写工具恢复）
- [ ] **CHK19:** 新事件 TUI 渲染（验证：progress / token_usage / stop_reason 各渲染方法输出预期文本）

## 编译与测试

- [ ] **CHK20:** 项目可启动（验证：`python -m mewcode.main` 启动无报错）
- [ ] **CHK21:** 全部测试通过（验证：`python -m pytest tests/ -v` 全绿，含现有 v0.2 测试）
- [ ] **CHK22:** 现有六个工具行为不变（验证：v0.2 既有工具测试全部通过）

## 端到端场景

- [ ] **CHK23:** 场景一「自主多轮」：TUI 输入「在项目里找所有 TODO 注释并写入 todo.md」→ 模型自主多次调用工具完成，无需用户催促（验证：TUI 看到多轮 progress + 工具调用，todo.md 生成且内容正确）
- [ ] **CHK24:** 场景二「Plan Mode」：`/plan` → 请求「评估项目结构并给出重构计划」→ 模型只用只读工具产出计划 → `/do` → 请求执行 → 模型可调用写工具（验证：plan 阶段无副作用工具调用，do 后可写）

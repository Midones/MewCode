# MewCode 结构化系统提示 Checklist (v0.4)

> 每一项通过运行代码或观察行为来验证，聚焦系统行为。
> 编号延续 v0.3（CHK01-CHK24），本轮 CHK25 起。

## 实现完整性

- [ ] **CHK25（AC1）:** 系统提示按优先级拼装——build() 输出含 7 个 `## ` 标题且顺序为 身份→系统约束→任务模式→动作执行→工具使用→语气风格→文本输出，模块间空行分隔（验证：`test_builder_order_and_separation`）
- [ ] **CHK26（AC2）:** 稳定系统提示跨调用字节一致，不含时间戳/随机量（验证：`test_builder_stable_across_calls`，两次 build() 相等）
- [ ] **CHK27（AC3）:** 环境信息消息已注入——ChatAgent 消息历史头部第 2 条为 `[环境信息]` 开头的 system 消息，含当前工作目录、平台、模型（验证：`test_env_message_content` + 观察 `agent.messages[1]`）
- [ ] **CHK28（AC5）:** 动态指令按频率注入——计划模式第 1 轮完整、第 2/3 轮精简、第 4 轮完整、第 5/6 轮精简；do 模式不注入（验证：`test_directive_frequency`）
- [ ] **CHK29（F4）:** executor 每轮把动态指令追加到请求副本末尾，历史 messages 不被污染（验证：`test_executor_attaches_directive`）
- [ ] **CHK30（AC6）:** 双重强化已落地——系统提示「系统约束」含「优先使用专用工具」「编辑文件前必先读取」；write_file/edit_file 描述含「先调用 read_file」；read_file 描述含「search_files / search_content」；search_files/search_content 描述声明专用定位（验证：T9 冒烟 + 检查 5 个工具 description）
- [ ] **CHK31（N2）:** 五个工具行为不变（验证：既有工具冒烟——read/write/edit/search/command 结果与 v0.3 一致）

## 缓存与协议

- [ ] **CHK32（F7/AC7 mock）:** OpenAI provider 从 usage 提取缓存字段——mock SSE 流末含 `prompt_cache_hit_tokens`/`prompt_cache_miss_tokens` 时，token_usage 事件含 `cache_read`/`cache_write` 且数值正确（验证：`test_openai_usage_cache`）
- [ ] **CHK33（F7）:** Anthropic provider 提取缓存字段——mock SSE `message_start` 含 `cache_read_input_tokens` 时，token_usage 含 `cache_read`/`cache_write`（验证：`test_anthropic_usage_cache`）
- [ ] **CHK34（F4/Anthropic）:** Anthropic 把 system 消息提取到 `body.system`，messages body 排除 system 角色（验证：`test_anthropic_system_field`，`_build_messages` 输出不含 system）
- [ ] **CHK35（N4/TUI）:** `format_usage` 三态正确——有缓存字段时含「缓存命中 N / 写入 M」；无缓存字段时只有 input/output；usage 为 None 返回 None（验证：`test_format_usage`）
- [ ] **CHK36（N4）:** 协议未上报缓存字段时降级——事件照发、不含 cache_read 键、不报错（验证：mock 无缓存字段的 SSE 流 + 既有 CHK15 回归）

## 集成

- [ ] **CHK37（AC3 位置）:** 每轮请求体中 system 消息顺序为「稳定系统提示 → 环境信息 → …对话历史 →（动态指令）」——环境信息位于稳定提示之后、对话之前（验证：捕获请求体的集成检查或真实 API 请求日志）
- [ ] **CHK38（AC4）:** 计划模式请求体末尾含 `[动态指令]` 标记的 system 消息，且 tools 仍只含只读工具（验证：捕获请求体断言 + `registry.to_openai_schema(mode="plan")` 恰好三个只读）
- [ ] **CHK39（N3）:** 稳定内容纯净——builder 与 modules.py 的源码中无 `time.`、`random`、`datetime` 等变化量调用（验证：grep `mewcode/prompt/` 无此类 import）

## 编译与测试

- [ ] **CHK40（N2）:** 项目可启动（验证：`python -m mewcode.main` 启动无报错）
- [ ] **CHK41（N1）:** 全部测试通过（验证：`python -m pytest tests/ -q` 全绿，含 test_agent / test_provider_tools / test_e2e_tools 回归）

## 端到端场景

- [ ] **CHK42（AC7）:** 真实 DeepSeek 连续两轮请求，第二轮 token_usage 事件含 `cache_read` 且命中数非零（验证：真实 API 跑一个会调用工具的请求，观察 TUI 用量行「缓存命中 N / 写入 M」；若命中为 0，记录前缀 token 长度并判断是否低于 DeepSeek 缓存最小前缀）
- [ ] **CHK43（AC8）:** 真实 API 多轮工具任务端到端——TUI 输入「在项目里找所有 TODO 注释并写入 todo.md」，模型自主多轮完成，工具调用序列遵循双重强化（优先 search_content/search_files 而非 read_file 全量查找；写文件前先 read_file），TUI 展示缓存命中统计，全程无需用户催促
- [ ] **CHK44（AC4 端到端）:** 计划模式下模型不把 `[动态指令]` 当用户输入回复——`/plan` 后模型仅调用只读工具并产出计划，无针对「动态指令」文本的应答；`/do` 后正常执行（验证：真实 API，观察 /plan 阶段行为）

## spec 验收标准 → checklist 映射

| spec AC | checklist |
|---------|-----------|
| AC1 | CHK25 |
| AC2 | CHK26, CHK39 |
| AC3 | CHK27, CHK37 |
| AC4 | CHK29, CHK38, CHK44 |
| AC5 | CHK28 |
| AC6 | CHK30 |
| AC7 | CHK32, CHK42 |
| AC8 | CHK43 |

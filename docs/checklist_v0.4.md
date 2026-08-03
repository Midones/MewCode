# MewCode 结构化系统提示 Checklist (v0.4)

> 每一项通过运行代码或观察行为来验证，聚焦系统行为。
> 编号延续 v0.3（CHK01-CHK24），本轮 CHK25 起。
> 验收日期：2026-08-03。全部 20 项通过（CHK42/43/44 为真实 DeepSeek API 端到端）。

## 实现完整性

- [x] **CHK25（AC1）:** 系统提示按优先级拼装——build() 输出含 7 个 `## ` 标题且顺序为 身份→系统约束→任务模式→动作执行→工具使用→语气风格→文本输出，模块间空行分隔（验证：`test_builder_order_and_separation` 通过）
- [x] **CHK26（AC2）:** 稳定系统提示跨调用字节一致，不含时间戳/随机量（验证：`test_builder_stable_across_calls` 两次 build() 相等）
- [x] **CHK27（AC3）:** 环境信息消息已注入——ChatAgent 消息历史头部第 2 条为 `[环境信息]` 开头的 system 消息，含当前工作目录、平台、模型（验证：`test_env_message_content` + 加载真实配置观察 `agent.messages[1]`）
- [x] **CHK28（AC5）:** 动态指令按频率注入——计划模式第 1 轮完整、第 2/3 轮精简、第 4 轮完整、第 5/6 轮精简；do 模式不注入（验证：`test_directive_frequency` 通过）
- [x] **CHK29（F4）:** executor 每轮把动态指令追加到请求副本末尾，历史 messages 不被污染（验证：`test_executor_attaches_directive` 通过）
- [x] **CHK30（AC6）:** 双重强化已落地——系统提示「系统约束」含「优先使用专用工具」「编辑文件前必先读取」；write_file/edit_file 描述含「先调用 read_file」；read_file 描述含「search_files / search_content」；search_files/search_content 描述声明专用定位（验证：T9 冒烟断言 5 个 description 全含强化文本）
- [x] **CHK31（N2）:** 五个工具行为不变（验证：六工具冒烟——write/read/edit/search_files/search_content/execute_command 全部成功）

## 缓存与协议

- [x] **CHK32（F7/AC7 mock）:** OpenAI provider 从 usage 提取缓存字段——mock SSE 流末含 `prompt_cache_hit_tokens`/`prompt_cache_miss_tokens` 时，token_usage 事件含 `cache_read`/`cache_write` 且数值正确（验证：`test_openai_usage_cache` 60/40）
- [x] **CHK33（F7）:** Anthropic provider 提取缓存字段——mock SSE `message_start` 含 `cache_read_input_tokens` 时，token_usage 含 `cache_read`/`cache_write`（验证：`test_anthropic_usage_cache` 50/30）
- [x] **CHK34（F4/Anthropic）:** Anthropic 把 system 消息提取到 `body.system`，messages body 排除 system 角色（验证：`test_anthropic_system_field`，`_build_messages` 输出不含 system）
- [x] **CHK35（N4/TUI）:** `format_usage` 三态正确——有缓存字段时含「缓存命中 N / 写入 M」；无缓存字段时只有 input/output；usage 为 None 返回 None（验证：`test_format_usage`）
- [x] **CHK36（N4）:** 协议未上报缓存字段时降级——事件照发、不含 cache_read 键、不报错（验证：`test_openai_usage_no_cache_degrade`；真实 DeepSeek 流式无 usage 时 `write_usage(None)` 跳过不崩）

## 集成

- [x] **CHK37（AC3 位置）:** 每轮请求体中 system 消息顺序为「稳定系统提示 → 环境信息 → …对话历史 →（动态指令）」（验证：`test_request_message_order`，roles == system/system/user/system）
- [x] **CHK38（AC4）:** 计划模式请求体末尾含 `[动态指令]` 标记的 system 消息，且 tools 仍只含只读工具（验证：`test_executor_attaches_directive` + `test_registry_mode_filter` 恰好三个只读）
- [x] **CHK39（N3）:** 稳定内容纯净——grep `mewcode/prompt/` 无 time/random/datetime/uuid 变化量（验证：`grep -E 'import time|random|datetime' mewcode/prompt/` 无命中）

## 编译与测试

- [x] **CHK40（N2）:** 项目可启动（验证：`MewCodeApp.run_test()` 挂载无异常）
- [x] **CHK41（N1）:** 全部测试通过（验证：`pytest tests/test_prompt.py tests/test_agent.py` 24 passed + `test_provider_tools.py` 直跑 4 PASS + `test_e2e_tools.py` 直跑完成）

## 端到端场景

- [x] **CHK42（AC7）:** 真实 DeepSeek 连续两轮请求，第二轮 token_usage 含 `cache_read` 且命中数非零（验证：真实 API 两次请求，第 1 次 cache_read=1408/cache_write=13，第 2 次 cache_read=1408/cache_write=60。附：验收中发现并修复 provider bug——DeepSeek 把 usage 放在 finish_reason=stop 的 chunk 里而非空 choices chunk，修复后真实 usage 得以提取）
- [x] **CHK43（AC8）:** 真实 API 多轮工具任务端到端——「在项目里找所有 TODO 注释并写入 todo.md」5 轮自主完成 stop=done，工具序列 search_content×3→search_files×2→write_file 遵循「优先专用搜索工具」（未用 read_file 查找）；末轮 usage input=6665/cache_read=6528 命中 6528 token；模型如实报告项目无真正 TODO 注释（grep 复核确认），未编造；全程无需用户催促。注：write 目标是新文件 todo.md，内容经 search_content 收集，未触发「编辑既有文件前先读」
- [x] **CHK44（AC4 端到端）:** 计划模式下模型不把 `[动态指令]` 当用户输入回复——`/plan` 后工具仅 read-only（search_content×3/search_files/read_file），产出计划文本而非执行写操作；`/do` 后 write_file 正常执行（验证：真实 API，plan→do 两阶段）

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

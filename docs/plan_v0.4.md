# MewCode 结构化系统提示 Plan (v0.4)

## 架构概览

新增一个 `mewcode/prompt/` 子包（内容 + 装配），并改动 ChatAgent、AgentExecutor、两个 provider、TUI 用量展示与 5 个工具描述。

核心思路：**系统提示以 `role="system"` 的 Message 形式放进消息历史头部**（单一事实源，跨轮字节不变），动态指令由 executor 每轮对「请求副本」尾部追加（不进历史）。协议差异收敛在 provider 层：OpenAI 透传 system 消息，Anthropic 提取到 `system` 字段。

```
┌──────────────────────────── mewcode/prompt/ ────────────────────────────┐
│ modules.py   七固定模块内容 + 计划指令(完整/精简) + 环境模板 + 强化规则文本 │
│ builder.py   SystemPromptBuilder —— 按优先级拼装稳定系统提示             │
│ injection.py build_env_message / build_dynamic_directive                │
└─────────────────────────────────────────────────────────────────────────┘
```

## 数据流

```
ChatAgent.__init__
  → SystemPromptBuilder.build()          → 稳定系统提示文本（7 模块，空行分隔）
  → build_env_message(cwd, platform, model) → [环境信息] system 消息
  → self._messages = [system 稳定提示, system 环境信息]   ← 持久头部，跨轮字节不变

AgentExecutor.run（每轮）
  → _assemble_request(messages, mode, round):
        directive = build_dynamic_directive(mode, round)
        return messages + [directive]          # do 模式返回原列表，历史不变
  → provider.chat_stream(request_messages, tools)

OpenAI provider:  body.messages = request_messages（system 角色透传，指令在末尾）
                  usage 提取 prompt_cache_hit_tokens / prompt_cache_miss_tokens
Anthropic provider: body.system = [稳定提示, 环境信息, 动态指令]（从 system 消息提取）
                  body.messages = 非 system 消息
                  usage 提取 cache_read_input_tokens / cache_creation_input_tokens

TUI: write_usage(event.usage) → 展示 input/output + 缓存命中
```

## 核心数据结构

### Message（沿用，role 扩展使用 "system"）
`role="system"` 的消息承载：稳定系统提示、环境信息、动态指令。OpenAI 透传；Anthropic 提取到 `system` 字段并从 messages body 排除。

### usage 归一化字典
```python
{
    "input_tokens": int,
    "output_tokens": int,
    "cache_read": int,     # 缓存命中读取的 token 数；API 未上报时键缺省
    "cache_write": int,    # 缓存写入/未命中的 token 数；API 未上报时键缺省
}
```
- OpenAI/DeepSeek: `cache_read=prompt_cache_hit_tokens`, `cache_write=prompt_cache_miss_tokens`
- Anthropic: `cache_read=cache_read_input_tokens`, `cache_write=cache_creation_input_tokens`

## 接口设计

### SystemPromptBuilder（`prompt/builder.py`）
```python
class SystemPromptBuilder:
    def __init__(self) -> None
    def add_module(self, name: str, content: str) -> None   # 追加一个模块（按调用序排列）
    def build(self) -> str
        # 每模块渲染为 "## {name}\n{content}"，模块间以空行分隔，返回完整稳定系统提示
```

### 注入构造（`prompt/injection.py`）
```python
def build_env_message(cwd: str, platform: str, model: str) -> Message
    # 内容: "[环境信息] 工作目录: {cwd}；平台: {platform}；模型: {model}"

def build_dynamic_directive(mode: str, round_number: int) -> Message | None
    # mode != "plan"            → None（不注入）
    # round_number==1 或 (round_number-1)%3==0 → 完整指令
    # 其余                          → 精简指令
```

## 模块设计

### mewcode/prompt/modules.py（新建）
**职责：** 所有提示文本的常量源头。所有固定模块内容为纯静态字符串（无时间戳、路径等变化量），保证 F2 缓存前缀稳定。

七个固定模块内容（含 `## 标题` 由 builder 渲染，此处为正文）：

| 模块 | 内容要点 |
|------|---------|
| 身份 | 你是 MewCode，终端 AI 编程助手；帮助写、调、重构代码，用内置工具直接操作文件与命令 |
| 系统约束 | 遵循项目代码规范与既有风格；不做破坏性操作；不得伪造工具结果；**关键约定：优先使用专用工具；编辑文件前必先读取** |
| 任务模式 | 默认执行模式全工具；计划模式仅只读工具调研并产出计划 |
| 动作执行 | 编辑/覆盖前必先读；命令有副作用执行前说明影响；工具出错阅读错误调整重试 |
| 工具使用 | 专用工具优先：文件名搜索用 search_files、内容搜索用 search_content，不用 read_file 大段查找 |
| 语气风格 | 中文、直接简洁、先结论后细节 |
| 文本输出 | Markdown、代码块标语言、避免空话 |

辅助常量：
- `OPTIONAL_MODULES = ["自定义指令", "已激活 Skill", "长期记忆"]`（空壳登记，不参与拼装）
- `PLAN_DIRECTIVE_FULL` / `PLAN_DIRECTIVE_MINIMAL`（计划模式动态指令）
- `ENV_INFO_TEMPLATE`
- `RULE_READ_BEFORE_EDIT` / `RULE_PREFER_DEDICATED_TOOLS`（双重强化，追加进工具描述）

### mewcode/prompt/builder.py（新建）
**职责：** 按优先级拼装模块。
**对外接口：** `SystemPromptBuilder`（见上）。
**依赖：** 无。

### mewcode/prompt/injection.py（新建）
**职责：** 构造运行时注入的系统消息。
**对外接口：** `build_env_message` / `build_dynamic_directive`（见上）。
**依赖：** `modules.py` 的指令常量、`base.Message`。

### mewcode/chat.py（修改）
**职责：** 初始化时预置系统提示与环境信息。
**改动：** `__init__` 在创建 provider 后，用 builder + injection 构造两条 system 消息作为 `self._messages` 的头部。
**依赖：** `prompt.builder`、`prompt.injection`、`prompt.modules`、`os`、`platform`。

### mewcode/agent/executor.py（修改）
**职责：** 每轮请求组装时注入动态指令。
**改动：** `run()` 内 `_assemble_request(messages, mode, round_number)`，把动态指令追加到请求副本末尾后传给 provider。
**依赖：** `prompt.injection.build_dynamic_directive`。

### mewcode/provider/openai.py（修改）
**职责：** usage 提取缓存字段。
**改动：** 流末 usage 解析时，若含 `prompt_cache_hit_tokens` 则补 `cache_read`/`cache_write`。system 消息已由 `_build_messages` 透传，无需改。

### mewcode/provider/anthropic.py（修改）
**职责：** 提取 system 消息到 `system` 字段；usage 提取缓存字段。
**改动：**
1. `chat_stream`：从 messages 提取 `role=="system"` 的消息内容拼进 `body["system"]`（无 system 消息时保留默认「你是一个有用的 AI 助手。」兜底）。
2. `_build_messages`：跳过 system 角色（不再映射为 user）。
3. `message_start` 的 usage 解析补 `cache_read`/`cache_write`。

### mewcode/tui/widgets/messages.py（修改）
**职责：** 展示缓存命中。
**改动：** `write_usage` 在 input/output 之后追加「缓存命中 N / 写入 M」。

### 工具描述强化（5 个文件）
| 文件 | 追加文本 |
|------|---------|
| write_file.py | 覆盖已有文件前，必须先调用 read_file 读取当前内容。 |
| edit_file.py | 修改前必须先调用 read_file 读取该文件当前内容。 |
| read_file.py | 若要搜索代码或内容，请优先使用 search_files / search_content，不要用本工具大段读取来查找。 |
| search_files.py | 本工具是搜索文件的专用工具。 |
| search_content.py | 本工具是搜索文件内容的专用工具。 |

## 模块交互

调用链（初始化）：
```
main → ChatAgent.__init__
        ├─ SystemPromptBuilder.build()            （读 modules.py 常量）
        ├─ build_env_message(cwd, platform, model)（读 modules.py 模板）
        └─ self._messages = [system, system]
```

调用链（每轮请求）：
```
ChatAgent.send → AgentExecutor.run
        ├─ _assemble_request(messages, mode, round) → build_dynamic_directive
        └─ provider.chat_stream(request_messages, tools)
                ├─ OpenAI:  messages 透传（含 system）
                └─ Anthropic: system 字段 ← system 消息；messages 排除 system
```

依赖无环：prompt/* 只依赖 provider.base 的 Message 与自身常量；executor/chat 依赖 prompt/*；provider/tui 不依赖 prompt/*。

## spec 覆盖对照

| spec | 落地位置 |
|------|---------|
| F1 结构化构建 | prompt/builder.py + modules.py |
| F2 稳定走缓存通道 | 模块常量纯静态；ChatAgent 预置一次跨轮不变；工具描述静态 |
| F3 环境信息注入 | injection.build_env_message，预置在稳定提示之后 |
| F4 动态指令注入 | injection.build_dynamic_directive，executor 尾部追加（OpenAI 末尾 / Anthropic system 末尾块） |
| F5 注入频率控制 | (round-1)%3==0 完整，其余精简 |
| F6 双重强化 | modules.py 规则文本 + 5 个工具描述追加 |
| F7 缓存命中验证 | openai.py / anthropic.py usage 提取 + messages.py 展示 |

## 文件组织

```
mewcode/
├── prompt/                          ← 新增
│   ├── __init__.py
│   ├── modules.py                   — 模块内容常量 + 指令/模板/规则文本
│   ├── builder.py                   — SystemPromptBuilder
│   └── injection.py                 — build_env_message / build_dynamic_directive
├── chat.py                          — 修改：预置 system/env 消息
├── agent/executor.py                — 修改：每轮追加动态指令到请求副本
├── provider/openai.py               — 修改：usage 缓存字段
├── provider/anthropic.py            — 修改：system 提取 + usage 缓存字段
├── tui/widgets/messages.py          — 修改：write_usage 缓存展示
└── tools/tools/
    ├── write_file.py                — 修改：描述强化
    ├── edit_file.py                 — 修改：描述强化
    ├── read_file.py                 — 修改：描述强化
    ├── search_files.py              — 修改：描述强化
    └── search_content.py            — 修改：描述强化
tests/
└── test_prompt.py                   — 新增：builder/注入/频率/缓存字段/executor 组装
```

## 技术决策

| 决策点 | 选择 | 理由 |
|--------|------|------|
| 系统提示传输 | `Message(role="system")` 放进消息历史头部 | 消息列表单一事实源；OpenAI 无需改 provider，Anthropic 提取到 system 字段即可 |
| 动态指令组装 | executor 对「请求副本」尾部追加，不进历史 | 历史干净；尾部追加使稳定前缀跨轮不变（DeepSeek 自动缓存命中） |
| 环境信息预置 | ChatAgent 初始化时构造一次 | 会话内字节稳定，落在缓存前缀内 |
| 注入频率 | round==1 或 (round-1)%3==0 完整，其余精简 | 满足 spec F5/AC5 |
| usage 归一化 | `cache_read`/`cache_write` 键仅 API 上报时出现 | 区分「未上报」与「0」，延续 v0.3 降级模式 |
| Anthropic system 表示 | 从 system 消息提取拼进 body.system | 协议原生字段；本轮不做 cache_control（见 spec 不做的事） |
| 缓存验证 | 依赖 DeepSeek 自动上下文缓存 + 解析命中字段 | 真实 API 连续两轮即可验证命中非零 |
| 模块渲染 | 每模块带 `## 标题`，空行分隔 | 结构可见、模型易解析、AC1 可观测 |
| 动态指令尾部位置风险 | OpenAI 侧在消息列表末尾追加 system | DeepSeek/OpenAI 兼容 API 接受任意位置的 system 消息；纳入 checklist 真实 API 验证 |

# MewCode 结构化系统提示 Tasks (v0.4)

## 文件清单

| 操作 | 文件 | 职责 |
|------|------|------|
| 新建 | `mewcode/prompt/__init__.py` | 包初始化（空） |
| 新建 | `mewcode/prompt/modules.py` | 七模块内容 + 指令/模板/强化规则常量 |
| 新建 | `mewcode/prompt/builder.py` | SystemPromptBuilder |
| 新建 | `mewcode/prompt/injection.py` | build_env_message / build_dynamic_directive |
| 修改 | `mewcode/chat.py` | 预置 system/env 消息 |
| 修改 | `mewcode/agent/executor.py` | 每轮请求副本追加动态指令 |
| 修改 | `mewcode/provider/openai.py` | usage 缓存字段 |
| 修改 | `mewcode/provider/anthropic.py` | system 提取 + usage 缓存字段 |
| 修改 | `mewcode/tui/widgets/messages.py` | write_usage 缓存展示（抽出 format_usage） |
| 修改 | `mewcode/tools/tools/write_file.py` | 描述强化 |
| 修改 | `mewcode/tools/tools/edit_file.py` | 描述强化 |
| 修改 | `mewcode/tools/tools/read_file.py` | 描述强化 |
| 修改 | `mewcode/tools/tools/search_files.py` | 描述强化 |
| 修改 | `mewcode/tools/tools/search_content.py` | 描述强化 |
| 新建 | `tests/test_prompt.py` | 单元测试 |

## T1: prompt 包 + modules.py 内容常量

**文件：** `mewcode/prompt/__init__.py`、`mewcode/prompt/modules.py`
**依赖：** 无
**步骤：**
1. 新建 `mewcode/prompt/__init__.py`（空文件）。
2. 新建 `mewcode/prompt/modules.py`，定义（内容必须为纯静态字符串，无时间戳/路径等变化量）：
   - `MODULES`：按优先级排列的 7 个 dict（`name` + `content`）——身份、系统约束、任务模式、动作执行、工具使用、语气风格、文本输出。正文：
     - 身份：你是 MewCode，一个运行在用户终端里的 AI 编程助手。你帮助用户编写、调试、重构代码，并通过内置工具直接操作系统中的文件与命令。
     - 系统约束：遵循用户项目的代码规范与既有风格，不引入无关改动。\n不做破坏性操作；重要文件操作前先确认现状。\n不得伪造工具执行结果；工具失败时如实报告。\n关键约定：优先使用专用工具；编辑文件前必先读取。
     - 任务模式：默认处于执行模式：可调用全部工具完成任务。\n若被告知处于计划模式，则仅调用只读工具进行调研，并输出执行计划。
     - 动作执行：编辑或覆盖文件前，必须先读取该文件的当前内容。\n执行命令有副作用，执行前应说明影响。\n工具返回错误时，阅读错误信息并调整策略重试，不要重复同样的失败操作。
     - 工具使用：优先使用专用工具：按文件名搜索用 search_files，按内容搜索用 search_content，不要用 read_file 大段读取来查找。\n只有确实需要读取文件具体内容时才使用 read_file。
     - 语气风格：用中文回答，直接、简洁。先给结论，再展开必要细节。
     - 文本输出：使用 Markdown 格式输出。\n代码用代码块包裹并标注语言。\n避免空话，聚焦可执行的结论。
   - `OPTIONAL_MODULES = ["自定义指令", "已激活 Skill", "长期记忆"]`
   - `PLAN_DIRECTIVE_FULL = "[动态指令] 当前处于计划模式：你只能调用只读工具（read_file、search_files、search_content）进行调研，不得写文件、改文件或执行命令。请先用只读工具了解任务，然后输出执行计划。"`
   - `PLAN_DIRECTIVE_MINIMAL = "[动态指令] 仍在计划模式：仅调用只读工具。"`
   - `ENV_INFO_TEMPLATE = "[环境信息] 工作目录: {cwd}；平台: {platform}；模型: {model}"`
   - `RULE_READ_BEFORE_EDIT = "使用本工具前，必须先调用 read_file 读取当前文件内容。"`
   - `RULE_PREFER_DEDICATED_TOOLS = "若要搜索代码或内容，请优先使用 search_files / search_content，不要用本工具大段读取来查找。"`

**验证：**
```
python -c "from mewcode.prompt.modules import MODULES, OPTIONAL_MODULES, PLAN_DIRECTIVE_FULL, ENV_INFO_TEMPLATE; assert len(MODULES)==7 and len(OPTIONAL_MODULES)==3; print('T1 ok')"
```

## T2: SystemPromptBuilder

**文件：** `mewcode/prompt/builder.py`
**依赖：** T1
**步骤：**
1. 定义 `SystemPromptBuilder`：`__init__` 维护有序模块列表。
2. `add_module(name, content)` 追加一个模块。
3. `build()` 返回 `"\n\n".join(f"## {name}\n{content}")`，即完整稳定系统提示。

**验证：**
```
python -c "
from mewcode.prompt.builder import SystemPromptBuilder
b = SystemPromptBuilder()
for m in MODULES: b.add_module(m['name'], m['content'])
t1, t2 = b.build(), b.build()
assert t1 == t2 and t1.startswith('## 身份') and t1.count('## ') == 7
print('T2 ok')"
```

## T3: injection.py 注入构造

**文件：** `mewcode/prompt/injection.py`
**依赖：** T1
**步骤：**
1. `build_env_message(cwd, platform, model) -> Message`：返回 `Message(role="system", content=ENV_INFO_TEMPLATE.format(...))`。
2. `build_dynamic_directive(mode, round_number) -> Message | None`：
   - `mode != "plan"` → `None`
   - `round_number == 1 or (round_number - 1) % 3 == 0` → `PLAN_DIRECTIVE_FULL`
   - 其余 → `PLAN_DIRECTIVE_MINIMAL`
   - 返回内容带 `[动态指令]` 标记、role 为 system。

**验证：**
```
python -c "
from mewcode.prompt.injection import build_dynamic_directive, build_env_message
assert build_dynamic_directive('do', 1) is None
assert '[动态指令]' in build_dynamic_directive('plan', 1).content
assert build_dynamic_directive('plan', 4).content == build_dynamic_directive('plan', 1).content
assert build_dynamic_directive('plan', 2).content != build_dynamic_directive('plan', 1).content
m = build_env_message('E:/x', 'Windows', 'deepseek-v4-flash')
assert m.role == 'system' and '工作目录: E:/x' in m.content
print('T3 ok')"
```

## T4: ChatAgent 预置 system/env 消息

**文件：** `mewcode/chat.py`
**依赖：** T2, T3
**步骤：**
1. 导入 `os`、`platform`，以及 `from mewcode.prompt.builder import SystemPromptBuilder`、`from mewcode.prompt.modules import MODULES`、`from mewcode.prompt.injection import build_env_message`。
2. `__init__` 中创建 provider 后：
   - 用 `SystemPromptBuilder` 遍历 `MODULES` 调 `add_module`，`build()` 得稳定系统提示。
   - `build_env_message(os.getcwd(), platform.system(), f"{self._provider_name}/{self._provider.model}")`。
   - `self._messages = [Message(role="system", content=stable), env_msg]`。

**验证：** 在项目根运行：
```
python -c "
from mewcode.config import load_config
from mewcode.tools import ToolRegistry, get_all_tools
from mewcode.chat import ChatAgent
reg = ToolRegistry()
for t in get_all_tools(): reg.register(t)
agent = ChatAgent(load_config(), reg)
assert agent.messages[0].role == 'system' and '## 身份' in agent.messages[0].content
assert agent.messages[1].content.startswith('[环境信息]')
print('T4 ok')"
```
（`ChatAgent.__init__` 不发起 API 请求，可安全加载本地配置。）

## T5: AgentExecutor 组装动态指令

**文件：** `mewcode/agent/executor.py`
**依赖：** T3
**步骤：**
1. 导入 `from mewcode.prompt.injection import build_dynamic_directive`。
2. 新增私有方法 `_assemble_request(self, messages, mode, round_number)`：调用 `build_dynamic_directive`，为 `None` 时返回 `messages` 本身，否则返回 `[*messages, directive]`。
3. `run()` 中把 `provider.chat_stream(messages, ...)` 改为 `provider.chat_stream(self._assemble_request(messages, mode, _round + 1), ...)`。
4. 注意：历史 `messages` 不被追加指令，assistant/tool 消息追加逻辑不变。

**验证：** 待 T10 测试覆盖。快速冒烟（复用一个捕获 messages 的 mock provider）：
```
python -c "
import asyncio
from mewcode.agent import AgentExecutor
from mewcode.provider.base import Message, StreamEvent, Provider
from mewcode.tools import ToolRegistry
class P(Provider):
    def __init__(self): self.seen=[]
    @property
    def model(self): return 'm'
    @property
    def protocol(self): return 'openai'
    async def chat_stream(self, messages, tools=None):
        self.seen.append(messages)
        yield StreamEvent(kind='done', stop_reason='done')
p = P(); reg = ToolRegistry()
ex = AgentExecutor(p, reg)
msgs = [Message(role='user', content='hi')]
async def go():
    async for _ in ex.run(msgs, mode='plan'): pass
asyncio.run(go())
last = p.seen[0]
assert last[-1].role == 'system' and '[动态指令]' in last[-1].content
assert all(m.role != 'system' for m in msgs)
print('T5 ok')"
```

## T6: OpenAI usage 缓存字段

**文件：** `mewcode/provider/openai.py`
**依赖：** 无
**步骤：**
1. 流末 usage 解析处（`if usage:` 分支），在构造 `token_usage` 后追加：
   ```python
   hit = usage.get("prompt_cache_hit_tokens")
   if hit is not None:
       token_usage["cache_read"] = hit
       token_usage["cache_write"] = usage.get("prompt_cache_miss_tokens", 0)
   ```

**验证：** 待 T10 `test_openai_usage_cache` 覆盖。

## T7: Anthropic system 提取 + usage 缓存字段

**文件：** `mewcode/provider/anthropic.py`
**依赖：** 无
**步骤：**
1. `chat_stream` 开头：从 `messages` 提取 `role == "system"` 的内容拼成 `system_prompt = "\n\n".join(parts)`；无 system 消息时保留原默认「你是一个有用的 AI 助手。」兜底。`body["system"] = system_prompt`。
2. `_build_messages`：`if m.role == "user" or m.role == "system"` 改为 `if m.role == "user"`（system 不再进 messages body）。
3. `message_start` 的 usage 解析：在构造 `token_usage` 后追加：
   ```python
   cr = usage.get("cache_read_input_tokens")
   if cr is not None:
       token_usage["cache_read"] = cr
       token_usage["cache_write"] = usage.get("cache_creation_input_tokens", 0)
   ```

**验证：** 待 T10 `test_anthropic_system` / `test_anthropic_usage_cache` 覆盖。

## T8: TUI 用量展示 + format_usage

**文件：** `mewcode/tui/widgets/messages.py`
**依赖：** 无
**步骤：**
1. 新增模块级纯函数：
   ```python
   def format_usage(usage: dict | None) -> str | None:
       if not usage:
           return None
       text = f"↑ {usage.get('input_tokens', 0):,} tokens  ↓ {usage.get('output_tokens', 0):,} tokens"
       if "cache_read" in usage:
           text += f"  ·  缓存命中 {usage['cache_read']:,} / 写入 {usage['cache_write']:,}"
       return text
   ```
2. `write_usage` 改为调用 `format_usage`，返回 None 时跳过，否则写入 `self._history.write(f"\n[dim #8b949e]{text}[/]")`。

**验证：** 待 T10 `test_format_usage` 覆盖。

## T9: 5 个工具描述强化

**文件：** `mewcode/tools/tools/{write_file,edit_file,read_file,search_files,search_content}.py`
**依赖：** T1（使用规则常量）
**步骤：** 每个工具在 `description` 追加强化文本：
1. `write_file`：现有描述 + `RULE_READ_BEFORE_EDIT`（覆盖已有文件前必先读）。
2. `edit_file`：现有描述 + `RULE_READ_BEFORE_EDIT`。
3. `read_file`：现有描述 + `RULE_PREFER_DEDICATED_TOOLS`（搜索用专用工具）。
4. `search_files`：现有描述 + `"本工具是搜索文件的专用工具。"`
5. `search_content`：现有描述 + `"本工具是搜索文件内容的专用工具。"`

**验证：**
```
python -c "
from mewcode.tools.tools import get_all_tools
tools = {t.name: t.description for t in get_all_tools()}
assert '先调用 read_file' in tools['write_file']
assert '先调用 read_file' in tools['edit_file']
assert 'search_files / search_content' in tools['read_file']
assert '搜索文件的专用工具' in tools['search_files']
assert '搜索文件内容的专用工具' in tools['search_content']
print('T9 ok')"
```

## T10: tests/test_prompt.py 单元测试

**文件：** `tests/test_prompt.py`
**依赖：** T2-T9
**步骤：** 按 test_agent.py 的模式（同步 def 包 asyncio.run + sys.path 注入）编写：
1. `test_builder_order_and_separation`：build() 含 7 个 `## ` 标题且顺序正确、空行分隔。
2. `test_builder_stable_across_calls`：两次 build() 字节一致。
3. `test_env_message_content`：含 `[环境信息]`、工作目录、平台、模型。
4. `test_directive_frequency`：round1 完整、round2/3 精简、round4 完整、round5/6 精简；do 模式为 None。
5. `test_executor_attaches_directive`：捕获 chat_stream 的 messages，plan 模式下请求末尾含 `[动态指令]`，历史不被污染（复用 test_agent.py 的 MockProvider 思路）。
6. `test_openai_usage_cache`：monkeypatch `mewcode.provider.openai.httpx.AsyncClient` 为返回 mock SSE 的假 client，流末 usage 含 `prompt_cache_hit_tokens`/`prompt_cache_miss_tokens`，断言 token_usage 事件含 `cache_read`/`cache_write`。
7. `test_anthropic_system_field`：`_build_messages` 跳过 system 消息；构造含 system 消息的列表，断言 `_build_messages` 输出不含 system。
8. `test_anthropic_usage_cache`：monkeypatch httpx，`message_start` 的 usage 含 `cache_read_input_tokens`，断言 token_usage 含 `cache_read`。
9. `test_format_usage`：有缓存字段 / 无缓存字段 / None 三种输入的输出。

**验证：**
```
python -m pytest tests/test_prompt.py -q
python -m pytest tests/ -q
```
（全部通过，含既有 test_agent.py / test_provider_tools.py / test_e2e_tools.py 回归。）

## 执行顺序

```
T1 ──→ T2 ──→ T4 ─┐
 └──→ T3 ──→ T5 ──┼──→ T10
                  │
T6 / T7 / T8 / T9 ┘  （与 T1-T5 无依赖，可并行）
```

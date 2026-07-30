# MewCode v0.1 Tasks

## 文件清单

| 操作 | 文件 | 职责 |
|------|------|------|
| 新建 | `pyproject.toml` | 项目元信息 + 依赖声明 |
| 新建 | `mewcode/__init__.py` | 包初始化 |
| 新建 | `mewcode/config/__init__.py` | 导出 load_config |
| 新建 | `mewcode/config/schema.py` | ProviderConfig、AppConfig 数据类 + 校验 |
| 新建 | `mewcode/config/loader.py` | load_config 实现 |
| 新建 | `mewcode/provider/__init__.py` | 导出 Provider、StreamEvent、Message、create_provider |
| 新建 | `mewcode/provider/base.py` | Provider ABC、StreamEvent、Message |
| 新建 | `mewcode/provider/openai.py` | OpenAIProvider + SSE 解析 |
| 新建 | `mewcode/provider/anthropic.py` | AnthropicProvider + SSE 解析 + thinking |
| 新建 | `mewcode/provider/factory.py` | create_provider 工厂 |
| 新建 | `mewcode/tui/__init__.py` | 导出 MewCodeApp |
| 新建 | `mewcode/tui/theme.py` | 颜色、样式常量 |
| 新建 | `mewcode/tui/widgets/__init__.py` | widgets 包初始化 |
| 新建 | `mewcode/tui/widgets/header.py` | 顶部栏 |
| 新建 | `mewcode/tui/widgets/messages.py` | 消息列表 widget |
| 新建 | `mewcode/tui/widgets/input.py` | 输入框 widget |
| 新建 | `mewcode/tui/widgets/footer.py` | 底部快捷键提示 |
| 新建 | `mewcode/tui/app.py` | MewCodeApp 布局组装 + 事件处理 |
| 新建 | `mewcode/chat.py` | ChatAgent 类 |
| 新建 | `mewcode/main.py` | 入口 |
| 新建 | `mewcode.yaml` | 示例配置 |

## T1: 项目骨架

**依赖：** 无
**步骤：**
1. 创建 `pyproject.toml`，声明 Python 3.11+，依赖 `textual`、`httpx`、`pyyaml`
2. 创建 `mewcode/__init__.py`（空文件）
3. 创建所有子包的 `__init__.py`
**验证：** `python -c "import mewcode"` 无报错

## T2: config/schema.py

**依赖：** T1
**步骤：**
1. 定义 `ProviderConfig` dataclass，6 个字段 + `__post_init__` 校验 protocol 取值
2. 定义 `AppConfig` dataclass，`default` + `providers` 列表
**验证：** `python -c "from mewcode.config.schema import ProviderConfig, AppConfig; print('ok')"`

## T3: config/loader.py

**依赖：** T2
**步骤：**
1. 实现 `load_config(path)`：读 YAML → 遍历 providers 校验 → 校验 default 存在 → 返回 AppConfig
2. 字段缺失/值非法时抛出明确异常
**验证：** 用临时 yaml 自测 load_config 返回正确 AppConfig

## T4: provider/base.py

**依赖：** T1
**步骤：**
1. 定义 `Message` dataclass
2. 定义 `StreamEvent` dataclass
3. 定义 `Provider` 抽象基类，含 `chat_stream` 抽象方法和 `model` 抽象属性
**验证：** `python -c "from mewcode.provider.base import Provider, Message, StreamEvent"`

## T5: provider/openai.py

**依赖：** T4
**步骤：**
1. 实现 `OpenAIProvider(Provider)`，从 ProviderConfig 取 base_url、api_key、model
2. 实现 `chat_stream`：构造 OpenAI 格式请求体（含 messages 转换），POST 到 `/chat/completions`，`stream: true`，逐行解析 SSE 到 StreamEvent
3. 处理 `[DONE]` 结束标记，yield `kind="done"`
**验证：** 用 httpx mock 模拟 SSE 响应，断言 StreamEvent 序列正确

## T6: provider/anthropic.py

**依赖：** T4
**步骤：**
1. 实现 `AnthropicProvider(Provider)`，构造 Anthropic 格式请求体
2. 实现 `chat_stream`：POST `/v1/messages`，解析 Anthropic SSE 格式
3. `thinking: true` 时请求体启用 thinking，解析 `delta.thinking` → `kind="thinking_delta"`
4. 处理 `message_stop` 结束标记
**验证：** 同 T5，mock 含 thinking 的 SSE 流

## T7: provider/factory.py

**依赖：** T5, T6
**步骤：**
1. 实现 `create_provider(config: ProviderConfig) -> Provider`，根据 `config.protocol` 分派
2. 未知 protocol 抛 `ValueError`
**验证：** 传入 openai/anthropic config 各一次，断言返回正确类型

## T8: chat.py

**依赖：** T7
**步骤：**
1. 实现 `ChatAgent.__init__`：保存 AppConfig，创建默认 Provider，初始化空 `list[Message]`
2. 实现 `send`：追加 user 消息 → 调用 `provider.chat_stream` → 收集完整回复 → 追加 assistant 消息 → 每步 yield StreamEvent
3. 实现 `interrupt`：设置标志位，取消 httpx 请求
4. `current_model` 属性返回当前 provider name
5. 处理 error 事件：捕获异常，yield error StreamEvent
**验证：** mock 一个 Provider 来测试 send 流程

## T9: tui/theme.py

**依赖：** T1
**步骤：**
1. 定义颜色常量：`USER_COLOR`、`AI_COLOR`、`THINKING_COLOR`、`ERROR_COLOR`
2. 定义样式常量供各 widget 引用
**验证：** 导入无报错

## T10: tui/widgets/header.py

**依赖：** T9
**步骤：**
1. 实现 `Header` widget，继承 `Static`，显示 "MewCode" + 当前模型名
2. 预留 `update_model(name)` 方法
**验证：** 在临时 App 中渲染，检查显示文本

## T11: tui/widgets/messages.py

**依赖：** T9
**步骤：**
1. 实现 `MessageList` widget，继承 `RichLog`（Textual 内建滚动日志）
2. 支持写入用户消息（绿色右对齐）、AI 消息（白色）、thinking 消息（灰色斜体）、错误消息（红色）
3. 自动滚动到底部
**验证：** 在临时 App 中写入几种消息，观察渲染效果

## T12: tui/widgets/input.py

**依赖：** T1
**步骤：**
1. 实现 `ChatInput` widget，继承 `Input`
2. 提交时发射 `Input.Submitted` 消息（带回用户输入文本）
3. 支持禁用/启用（生成中禁用）
**验证：** 在临时 App 中输入文字回车，观察消息传递

## T13: tui/widgets/footer.py

**依赖：** T1
**步骤：**
1. 实现 `Footer` widget，继承 `Static`，显示 "Ctrl+C 中断  /exit 退出"
**验证：** 在临时 App 中渲染

## T14: tui/app.py

**依赖：** T10, T11, T12, T13
**步骤：**
1. 实现 `MewCodeApp`，组合 Header + MessageList + ChatInput + Footer
2. 处理 `Input.Submitted` → 调用 `agent.send()` → 异步流式更新 MessageList
3. 处理思维链：收到 `thinking_delta` → MessageList 以灰色斜体追加
4. 绑定 `Ctrl+C` → `agent.interrupt()`
5. 绑定 `/exit` 命令 → `app.exit()`
6. 错误展示：收到 `error` StreamEvent → MessageList 红色显示
**验证：** 启动 App，在 tmux 中输入一句话，看流式回复

## T15: main.py

**依赖：** T3, T8, T14
**步骤：**
1. 实现 `main()`：`load_config()` → `ChatAgent(config)` → `MewCodeApp(agent).run()`
2. 配置文件不存在时提示用户创建
**验证：** `python -m mewcode` 启动，看到 TUI

## T16: mewcode.yaml

**依赖：** T15
**步骤：**
1. 创建示例配置文件，包含两个 provider：deepseek + claude
2. `default: deepseek-v3`
**验证：** `python -m mewcode` 能正确读取

## 执行顺序

```
T1 (骨架)
 │
 ├── T2 (schema) → T3 (loader) ──────────────────────┐
 │                                                     │
 ├── T4 (provider base) → T5 (openai) → T6 (anthropic) → T7 (factory)
 │                                                              │
 ├── T9 (theme) → T10 (header) → T11 (messages) → T12 (input) → T13 (footer)
 │                                                                   │
 │    T8 (chat.py) ←─────────────────────────────────────────────────┘
 │     │
 └─────┴── T14 (app.py) → T15 (main.py) → T16 (mewcode.yaml)
```

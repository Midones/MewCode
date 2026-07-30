# MewCode v0.1 Plan

## 架构概览

四个模块，分层清晰：

```
TUI (Textual)  ←→  ChatAgent (chat.py)  ←→  Provider (provider/)
                        ↕
                   Config (config/)
```

| 模块 | 职责 |
|------|------|
| `config/` | 读取 YAML，产出 `ProviderConfig` 对象列表 |
| `provider/` | 抽象 Provider 接口 + 两个实现（OpenAI / Anthropic），对外只暴露工厂函数 |
| `tui/` | Textual App，负责消息渲染、输入处理、样式 |
| `chat.py` | 会话管理，持有 Provider 和消息历史，组装请求、消费流式、返回给 TUI |

## 核心数据结构

### ProviderConfig
```python
@dataclass
class ProviderConfig:
    name: str          # 供应商标识，如 "deepseek-v3"
    protocol: str      # "openai" 或 "anthropic"
    model: str         # 模型名，如 "deepseek-chat"
    base_url: str      # API 地址
    api_key: str       # 认证密钥
    thinking: bool     # 是否启用扩展思考（仅 Anthropic 生效）
```

### AppConfig
```python
@dataclass
class AppConfig:
    default: str                   # 默认 provider name
    providers: list[ProviderConfig]
```

### Message
```python
@dataclass
class Message:
    role: str                      # "user" | "assistant"
    content: str                   # 消息正文
    thinking_content: str | None   # 扩展思考内容（仅 Claude thinking 时有值）
```

### StreamEvent
```python
@dataclass
class StreamEvent:
    kind: str                      # "thinking_delta" | "content_delta" | "done" | "error"
    text: str                      # 增量文本
```

## 模块设计

### config/
**职责：** 读取 `./mewcode.yaml`，校验字段，返回 `AppConfig`

**对外接口：** `load_config(path) -> AppConfig`

**校验规则：**
- `default` 必须存在于 `providers` 的某个 `name` 中
- `providers` 非空列表，每个 entry 含全部 6 个字段
- `protocol` 只能是 `"openai"` 或 `"anthropic"`
- `thinking` 字段可选，缺省 `false`

**依赖：** 无内部依赖，只依赖 `pyyaml`

### provider/
**职责：** 抽象统一接口，封装 OpenAI 和 Anthropic 两家 API 差异

**对外接口：**
```python
class Provider(ABC):
    @abstractmethod
    async def chat_stream(self, messages: list[Message]) -> AsyncIterator[StreamEvent]: ...
    @property
    @abstractmethod
    def model(self) -> str: ...

def create_provider(config: ProviderConfig) -> Provider: ...
```

**两个实现：**

| 类 | protocol | API |
|------|----------|-----|
| `OpenAIProvider` | `openai` | POST `{base_url}/chat/completions`, `stream: true` |
| `AnthropicProvider` | `anthropic` | POST `{base_url}/v1/messages`, `stream: true` |

**SSE 解析差异：**

| | OpenAI 协议 | Anthropic 协议 |
|------|-----------|--------------|
| Content Delta | `choices[0].delta.content` | `delta.text` |
| Thinking Delta | 不适用 | `delta.thinking` |
| 结束标记 | `[DONE]` | `message_stop` |

**依赖：** `config/`（ProviderConfig），`httpx`

### tui/
**职责：** Textual App，消息渲染、用户输入、快捷键

**布局：**
```
┌─────────────────────────────────────┐
│  Header（MewCode + 当前模型）         │
├─────────────────────────────────────┤
│  MessageList（消息历史，滚动）         │
├─────────────────────────────────────┤
│  Input（单行输入）                    │
├─────────────────────────────────────┤
│  Footer（快捷键提示）                  │
└─────────────────────────────────────┘
```

**消息样式：**
| 类型 | 颜色 | 样式 | 对齐 |
|------|------|------|------|
| 用户 | 绿色 | 正常 | 右 |
| AI 正文 | 白色 | 正常 | 左 |
| AI 思考 | 灰色 | 斜体 | 左 |

**依赖：** Textual，`ChatAgent`

### chat.py
**职责：** 持有 Provider 和消息历史，TUI 与 Provider 的桥梁

**对外接口：**
```python
class ChatAgent:
    def __init__(self, config: AppConfig) -> None: ...
    @property
    def current_model(self) -> str: ...
    @property
    def messages(self) -> list[Message]: ...
    async def send(self, user_input: str) -> AsyncIterator[StreamEvent]: ...
    def interrupt(self) -> None: ...
```

**依赖：** `config/`、`provider/`

## 模块交互

```
用户在 Input 输入 "你好" → 回车
    │
    ▼
ChatAgent.send("你好")
    │  1. 追加 user Message 到历史
    │  2. 调用 provider.chat_stream(messages)
    ▼
OpenAIProvider.chat_stream()
    │  1. 构造请求体 POST {base_url}/chat/completions
    │  2. stream: true
    ▼
httpx SSE 逐行解析
    │  逐 token 产出 StreamEvent("content_delta", "你")
    ▼
ChatAgent.send()
    │  收集增量文本
    │  yield 给 TUI
    ▼
MessageList widget
    │  AI 气泡追加文本，自动滚动
    │
    │  ... 循环直到 [DONE] ...
    │
    ▼
ChatAgent 将完整回复写回消息历史
    释放 Input，等待下一轮
```

## 技术决策

| 决策点 | 选择 | 理由 |
|--------|------|------|
| TUI 框架 | Textual | 组件化、内建滚动、流式更新天然支持 |
| HTTP 客户端 | httpx | 原生 async、SSE 解析、超时控制、请求取消 |
| 配置格式 | YAML | 用户明确指定，可读性好 |
| Provider 抽象 | 抽象基类 + 工厂函数 | 只暴露流式 chat，新增后端只需加子类 |
| StreamEvent | dataclass 区分 kind | thinking/content/error/done 四种事件，TUI 按需渲染 |
| thinking 存储 | 与 content 分开字段 | TUI 可用不同样式渲染，不影响正文 |
| 消息历史 | 纯内存 `list[Message]` | N4 要求不落盘，简单直接 |
| 中断机制 | `asyncio.CancelledError` | httpx 原生支持取消，干净收尾 |
| chat.py | 单文件不拆子模块 | 约 80 行，拆了是过度设计 |

## 文件组织

```
mewcode/
├── __init__.py
├── main.py              # 入口：load_config → ChatAgent → MewCodeApp.run()
├── chat.py              # ChatAgent 类
├── config/
│   ├── __init__.py
│   ├── loader.py        # load_config()
│   └── schema.py        # ProviderConfig, AppConfig + 校验
├── provider/
│   ├── __init__.py
│   ├── base.py          # Provider ABC, StreamEvent, Message
│   ├── openai.py        # OpenAIProvider
│   ├── anthropic.py     # AnthropicProvider
│   └── factory.py       # create_provider()
├── tui/
│   ├── __init__.py
│   ├── app.py           # MewCodeApp
│   ├── widgets/
│   │   ├── __init__.py
│   │   ├── header.py
│   │   ├── messages.py
│   │   ├── input.py
│   │   └── footer.py
│   └── theme.py
└── mewcode.yaml         # 示例配置文件
```

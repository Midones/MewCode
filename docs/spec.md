# MewCode v0.1 Spec

## 背景
从零开始构建命令行 AI 助手 MewCode。当前项目目录只有 `CLAUDE.md`，没有任何代码。第一步聚焦纯对话体验，不做 Agent 功能。

## 目标
用户在终端启动 MewCode 后，进入 Textual TUI 交互对话界面，跟大模型进行流式多轮对话。

## 功能需求
- F1: 用户在终端输入 `mewcode` 启动，进入 Textual TUI 对话界面
- F2: 对话界面分为上方消息区和下方输入区，消息区显示历史对话，输入区接收用户输入
- F3: 用户输入文本后按回车发送，AI 回复以流式方式（SSE）逐 token 打印到消息区
- F4: 支持多轮对话，每次请求携带完整对话历史，AI 能记住上下文
- F5: 启动时从 `./mewcode.yaml` 读取配置，按 `default` 字段选择默认供应商
- F6: YAML 配置包含 `providers` 列表，每个条目有 `name`、`protocol`、`model`、`base_url`、`api_key`、`thinking` 六个字段
- F7: `protocol: openai` 走 OpenAI 兼容 API（含 DeepSeek），`protocol: anthropic` 走 Anthropic API
- F8: `thinking: true` + `protocol: anthropic` 时启用 Claude extended thinking，消息区展示思考过程
- F9: Provider 层抽象为统一接口，新增后端只需实现接口并注册，不改既有代码
- F10: 支持 `Ctrl+C` 中断正在生成的回复，`Ctrl+D` 或 `/exit` 退出程序

## 非功能需求
- N1: Python 3.11+，依赖通过 `pyproject.toml` 管理
- N2: 启动到对话界面就绪 < 1 秒（冷启动含加载配置）
- N3: 流式首个 token 延迟 < 500ms（网络正常时）
- N4: 对话历史全部留在内存，不落盘
- N5: 每次请求可携带至少 8000 token 的上下文窗口
- N6: API 错误（超时、鉴权失败、模型不存在）在 TUI 消息区以红色错误提示展示，不崩溃退出

## 不做的事
- Tool use / 函数调用（后续阶段）
- 文件读写、代码编辑（后续阶段）
- 多会话管理、会话保存/恢复（本阶段只做单会话）
- MCP 协议、插件系统（过早设计，等核心稳定后加）
- 遥测、使用统计（无用户许可前不做）
- 全局配置 `~/.mewcode/`（本阶段仅项目级 `./mewcode.yaml`）
- 语法高亮、代码块渲染增强（本阶段基本 Markdown 渲染即可）
- Windows 支持（优先 macOS/Linux）

## 验收标准
- AC1: `mewcode` 启动后 1 秒内看到 TUI 界面，含消息区和输入区
- AC2: 输入一句话并发送，1 秒内看到 AI 开始逐字流式回复
- AC3: 连续 3 轮对话，AI 的回复能引用第 1 轮的内容
- AC4: 修改 `./mewcode.yaml` 的 `default` 字段，重启后切换到另一供应商
- AC5: 配置一个 Claude + `thinking: true` 的 provider，消息区能看到思考过程
- AC6: AI 回复生成中按 `Ctrl+C`，回复立即停止
- AC7: 输入 `/exit`，程序正常退出
- AC8: 故意配一个错的 api_key，启动后发消息，TUI 显示红色错误信息且不崩溃

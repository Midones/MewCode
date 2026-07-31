# MewCode

我正在构建一个终端 AI 编程助手（类似 Claude Code），项目名叫 MewCode，使用 Python 实现。

## 语言
中文回答，中文注释。

## 测试

开发完功能后，用 tmux 做端到端测试：

1. 在 tmux 中启动 MewCode
2. 输入一段真实的对话请求
3. 观察 MewCode 是否正确调用工具、生成回复
4. 对照 checklist.md 逐项验收

## 技术决策

| 决策点 | 选择 |
|--------|------|
| TUI 框架 | Textual |
| 配置协议 | `openai` / `anthropic` |
| 配置格式 | YAML，多 provider 列表，`default` 指定默认 |
| 配置文件位置 | `./mewcode.yaml`（项目根目录） |

每次询问用户选择时，标示出推荐选项
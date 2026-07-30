# MewCode v0.1 Checklist

> 每一项通过运行代码或观察行为来验证，聚焦系统行为。

## 实现完整性

- [ ] 所有 17 个文件已创建（对照 task.md 文件清单）（验证：`find mewcode -name "*.py" | wc -l` ≥ 14）
- [ ] `pyproject.toml` 含全部依赖声明（验证：`pip install -e .` 无报错）
- [ ] `python -m mewcode` 可导入无报错（验证：`python -c "from mewcode.main import main; print('ok')"`）

## 功能验证

- [ ] AC1: 启动后 1 秒内看到 TUI 界面（验证：`python -m mewcode`，计时到界面出现）
- [ ] AC2: 发送一句话，1 秒内看到 AI 开始流式逐字回复（验证：在 TUI 中输入"你好"，观察字符逐个出现）
- [ ] AC3: 连续 3 轮对话，第 3 轮 AI 回复能引用第 1 轮内容（验证：第 1 轮说"我叫小明"，第 3 轮问"我叫什么"，AI 回答含"小明"）
- [ ] AC4: 修改 `default` 字段后重启，切换到另一供应商（验证：default 改成 claude，重启后 Header 显示 claude 模型名）
- [ ] AC5: Claude + `thinking: true` 的 provider，消息区能看到灰色斜体的思考过程（验证：用 Claude 发一条需要推理的问题，观察 thinking 文本出现）
- [ ] AC6: AI 回复生成中按 `Ctrl+C`，回复立即停止（验证：发一个长问题，生成中按 Ctrl+C，回复停在当前 token）
- [ ] AC7: 输入 `/exit`，程序正常退出（验证：键入 /exit 回车，回到终端 shell，exit code 为 0）
- [ ] AC8: 故意配一个错的 api_key，启动后发消息，TUI 显示红色错误信息且不崩溃（验证：api_key 改成 "bad-key"，重启发消息，出现红色错误提示，可继续输入）

## 集成

- [ ] Config → Provider：`load_config` 产出正确的 AppConfig，`create_provider` 接受后返回正确的 Provider 子类
- [ ] Provider → ChatAgent：agent.send() 消费 provider.chat_stream() 的 StreamEvent，收集完整回复
- [ ] ChatAgent → TUI：StreamEvent 的四种 kind 在 MessageList 中各自以正确样式渲染
- [ ] 中断链路：`Ctrl+C` → `agent.interrupt()` → httpx 请求取消 → Provider yield error 事件 → TUI 停止追加并释放 Input

## 端到端场景

- [ ] 场景 A（基本对话）：启动 MewCode → 输入 "什么是 Python？" → 观察逐字流式回复 → 输入 "谢谢" → AI 回复 → 输入 /exit 退出
- [ ] 场景 B（多轮记忆）：输入 "我叫小明" → 输入 "我来自北京" → 输入 "我叫什么？来自哪里？" → AI 回复含 "小明" 和 "北京"
- [ ] 场景 C（中断）：输入一篇长文章要求 AI 继续写 → 生成中途按 Ctrl+C → 回复停止 → 立即输入 "你好" → AI 正常回复（程序状态正常）
- [ ] 场景 D（错误处理）：改 api_key 为无效值 → 重启 → 输入 "你好" → 红色错误提示出现 → 程序不崩溃，可继续交互
- [ ] 场景 E（切换供应商）：default 用 deepseek → 启动并对话 → 退出 → 改 default 为 claude → 重启 → Header 显示 claude 模型名 → 对话正常

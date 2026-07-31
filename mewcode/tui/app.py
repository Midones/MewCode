"""MewCode Textual App：布局组装 + 事件处理。"""

from textual.app import App, ComposeResult
from textual.events import MouseScrollDown, MouseScrollUp

from mewcode.chat import ChatAgent
from mewcode.provider.base import StreamEvent
from mewcode.tui.widgets.footer import Footer
from mewcode.tui.widgets.header import Header
from mewcode.tui.widgets.input import ChatInput
from mewcode.tui.widgets.messages import MessageList


class MewCodeApp(App):
    """MewCode 主应用。"""

    BINDINGS = [
        ("pageup", "scroll_page_up", "上翻页"),
        ("pagedown", "scroll_page_down", "下翻页"),
        ("home", "scroll_home", "跳到顶部"),
        ("end", "scroll_end", "跳到底部"),
        ("ctrl+up", "scroll_up", "上滚一行"),
        ("ctrl+down", "scroll_down", "下滚一行"),
    ]

    CSS = """
    Screen {
        background: #0d1117;
    }

    Header {
        dock: top;
        height: 1;
        background: #1f6feb;
        color: #ffffff;
        padding: 0 1;
        text-style: bold;
    }

    Footer {
        dock: bottom;
        height: 1;
        background: #161b22;
        color: #8b949e;
        padding: 0 1;
    }

    MessageList {
        height: 1fr;
        background: #161b22;
        padding: 1 2;
        border: solid #30363d;
    }

    MessageList > RichLog#history {
        height: 1fr;
        overflow-y: scroll;
        scrollbar-color: #484f58;
        scrollbar-color-hover: #8b949e;
        scrollbar-color-active: #58a6ff;
        scrollbar-background: #0d1117;
        scrollbar-background-hover: #161b22;
        scrollbar-size-vertical: 2;
    }

    /* 直播 AI 回复区：流式期间显示的快速追加区 */
    MessageList > RichLog#live {
        height: auto;
        max-height: 45%;
        margin-top: 1;
        padding: 0 1;
        border-top: solid #30363d;
        display: none;
    }

    MessageList > RichLog#live.streaming {
        display: block;
    }

    ChatInput {
        dock: bottom;
        height: 3;
        background: #161b22;
        color: #e6edf3;
        border: solid #30363d;
        padding: 0 1;
    }

    ChatInput:focus {
        border: solid #1f6feb;
    }

    ChatInput > .input--placeholder {
        color: #484f58;
    }

    ChatInput > .input--cursor {
        color: #58a6ff;
    }
    """

    def __init__(self, agent: ChatAgent) -> None:
        super().__init__()
        self.agent = agent
        self._generating = False
        self._footer: Footer | None = None

    def compose(self) -> ComposeResult:
        """组装界面布局。"""
        self._message_list = MessageList(id="messages")
        self._chat_input = ChatInput(id="chat-input")

        yield Header(model_name=self.agent.current_model)
        yield self._message_list
        yield self._chat_input
        self._footer = Footer()
        yield self._footer

    def on_mount(self) -> None:
        """启动完成后的回调。"""
        self._message_list.add_welcome(
            "[bold #58a6ff]MewCode[/] — 终端 AI 编程助手\n"
            "输入问题开始对话，[bold]/exit[/] 退出，[bold]Ctrl+C[/] 中断\n"
        )
        self._chat_input.focus()

    async def on_input_submitted(self, event: ChatInput.Submitted) -> None:
        """用户输入回车后的处理。"""
        user_text = event.value.strip()
        if not user_text:
            return

        # /exit 命令 → 退出
        if user_text == "/exit":
            self.exit()
            return

        # /plan 命令 → 切换计划模式（只放开只读工具）
        if user_text == "/plan":
            self._chat_input.clear()
            self.agent.set_mode(ChatAgent.MODE_PLAN)
            self._footer.update_mode(ChatAgent.MODE_PLAN)
            self._message_list.write("[dim #8b949e]已切换到计划模式（只读工具）[/]")
            return

        # /do 命令 → 切换执行模式（放开全部工具）
        if user_text == "/do":
            self._chat_input.clear()
            self.agent.set_mode(ChatAgent.MODE_DO)
            self._footer.update_mode(ChatAgent.MODE_DO)
            self._message_list.write("[dim #8b949e]已切换到执行模式（全部工具）[/]")
            return

        # 清空输入框
        self._chat_input.clear()

        # 禁用输入，显示生成状态
        self._generating = True
        self._chat_input.disable()
        self._footer.set_status("⏳ 正在生成...")

        # 显示用户消息
        self._message_list.write_user(user_text)

        # 准备 AI 回复区域
        self._message_list.new_ai_message()
        has_error = False

        try:
            async for event in self.agent.send(user_text):
                if event.kind == "content_delta":
                    self._message_list.write_ai_delta(event.text)
                elif event.kind == "thinking_delta":
                    self._message_list.write_thinking_delta(event.text)
                elif event.kind == "tool_call_delta":
                    if event.text:
                        self._message_list.write_tool_status(event.text)
                elif event.kind == "progress":
                    self._message_list.write_progress(
                        f"第 {event.round}/{event.max_rounds} 轮"
                    )
                elif event.kind == "token_usage":
                    self._message_list.write_usage(event.usage)
                elif event.kind == "done":
                    self._message_list.write_stop_reason(event.stop_reason)
                elif event.kind == "error":
                    self._message_list.write_error(event.text)
                    has_error = True
                    break

        except Exception as exc:
            self._message_list.write_error(str(exc))
            has_error = True

        # 完成 AI 消息渲染
        if not has_error:
            self._message_list.finish_ai_message()

        # 恢复输入
        self._generating = False
        self._chat_input.enable()
        self._chat_input.focus()
        self._footer.set_status("")

    def action_interrupt(self) -> None:
        """Ctrl+C 中断当前生成。"""
        if self._generating:
            self.agent.interrupt()

    # ── 键盘滚动 ──────────────────────────────────────────────

    def action_scroll_up(self) -> None:
        """上滚一行。"""
        self._message_list.auto_scroll = False
        self._message_list.scroll_up()

    def action_scroll_down(self) -> None:
        """下滚一行，到底后恢复自动滚动。"""
        self._message_list.scroll_down()
        if self._message_list.is_vertical_scroll_end:
            self._message_list.auto_scroll = True

    def action_scroll_page_up(self) -> None:
        """上翻一页。"""
        self._message_list.auto_scroll = False
        self._message_list.scroll_page_up()

    def action_scroll_page_down(self) -> None:
        """下翻一页，到底后恢复自动滚动。"""
        self._message_list.scroll_page_down()
        if self._message_list.is_vertical_scroll_end:
            self._message_list.auto_scroll = True

    def action_scroll_home(self) -> None:
        """跳到消息顶部。"""
        self._message_list.auto_scroll = False
        self._message_list.scroll_home()

    def action_scroll_end(self) -> None:
        """跳到底部，恢复自动滚动。"""
        self._message_list.auto_scroll = True
        self._message_list.scroll_end()

    # ── 鼠标滚动（保留作为后备）────────────────────────────────

    def on_mouse_scroll_down(self, event: MouseScrollDown) -> None:
        """鼠标滚轮向下 → 转发给消息列表。到底部时恢复自动滚动。"""
        self._message_list.scroll_down()
        # 如果滚动到了底部，恢复自动滚动
        if self._message_list.is_vertical_scroll_end:
            self._message_list.auto_scroll = True
        event.stop()

    def on_mouse_scroll_up(self, event: MouseScrollUp) -> None:
        """鼠标滚轮向上 → 暂停自动滚动，让用户自由查看历史。"""
        self._message_list.auto_scroll = False
        self._message_list.scroll_up()
        event.stop()

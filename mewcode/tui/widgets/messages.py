"""消息列表 widget：滚动显示对话历史，支持 Markdown 渲染和语法高亮。

流式输出期间直接追加到 RichLog，不做 clear。
只在消息切换时（用户发新消息/AI 完成/出错）做 clear + 全量重写，
用 Rich Markdown + Panel 渲染已完成消息。
"""

from rich.markdown import Markdown as RichMarkdown
from rich.panel import Panel
from rich.text import Text
from textual.events import Resize
from textual.widgets import RichLog


class MessageList(RichLog):
    """对话消息列表。"""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("markup", True)
        kwargs.setdefault("wrap", True)
        kwargs.setdefault("highlight", True)
        super().__init__(**kwargs)
        self._messages: list[dict] = []
        self._streaming_content: str = ""
        self._streaming_thinking: str = ""
        self._resize_pending: bool = False

        # 确保滚动条可用
        self.auto_scroll = True
        self.can_focus = True

    # ── 公开接口 ──────────────────────────────────────────────

    def write_user(self, text: str) -> None:
        """写入用户消息 — 触发全量重写。"""
        self._messages.append({
            "role": "user",
            "content": text,
            "thinking": None,
            "is_error": False,
        })
        self._render_all()

    def new_ai_message(self) -> None:
        """准备新的 AI 消息（清空流式缓冲区，写入前缀）。"""
        self._streaming_content = ""
        self._streaming_thinking = ""
        self.write("")  # 空行分隔

    def write_ai_delta(self, text: str) -> None:
        """追加 AI 正文 delta — 直接追加到 RichLog，不重写。"""
        self._streaming_content += text
        self.write(text, animate=False)

    def write_thinking_delta(self, text: str) -> None:
        """追加思考过程 delta — 直接追加到 RichLog。"""
        self._streaming_thinking += text
        self.write(f"[italic #8b949e]{text}[/]", animate=False)

    def write_tool_status(self, text: str) -> None:
        """追加工具执行状态提示 — 直接追加到 RichLog。"""
        self.write(f"\n[dim #d29922]{text}[/]", animate=False)

    def finish_ai_message(self) -> None:
        """完成 AI 消息 — 触发全量重写，使 Markdown 渲染生效。"""
        if self._streaming_content or self._streaming_thinking:
            self._messages.append({
                "role": "assistant",
                "content": self._streaming_content,
                "thinking": self._streaming_thinking or None,
                "is_error": False,
            })
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._render_all()

    def write_error(self, text: str) -> None:
        """写入错误消息 — 触发全量重写。"""
        self._messages.append({
            "role": "error",
            "content": text,
            "thinking": None,
            "is_error": True,
        })
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._render_all()

    def add_welcome(self, text: str) -> None:
        """写入欢迎信息（不存入 _messages，直接追加）。"""
        self.write(text)

    # ── 内部渲染 ──────────────────────────────────────────────

    def _render_all(self) -> None:
        """清空 RichLog 并用 Markdown + Panel 重新渲染所有已完成消息。"""
        self.clear()

        for msg in self._messages:
            self._write_message(msg)

        # 全量重绘后确保滚动到底部
        self.call_after_refresh(self.scroll_end, animate=False)

    def _write_message(self, msg: dict) -> None:
        """渲染单条已完成消息。"""
        role = msg["role"]
        content = msg["content"]
        thinking = msg.get("thinking")
        is_error = msg.get("is_error", False)

        if role == "user":
            panel = Panel(
                Text(content, style="bold"),
                border_style="#58a6ff",
                title=" 你 ",
                title_align="left",
                padding=(0, 1),
            )
            self.write(panel)

        elif role == "assistant":
            # Rich Markdown 渲染：代码块自动语法高亮
            try:
                md = RichMarkdown(content, code_theme="monokai")
            except Exception:
                md = Text(content)
            panel = Panel(
                md,
                border_style="#3fb950",
                title=" AI ",
                title_align="left",
                padding=(0, 1),
            )
            self.write(panel)
            if thinking:
                think_panel = Panel(
                    Text(thinking, style="italic #8b949e"),
                    border_style="#8b949e",
                    title=" 思考过程 ",
                    title_align="left",
                    padding=(0, 1),
                )
                self.write(think_panel)

        elif role == "error":
            panel = Panel(
                Text(content, style="bold #f85149"),
                border_style="#f85149",
                title=" 错误 ",
                title_align="left",
                padding=(0, 1),
            )
            self.write(panel)

    # ── resize 处理（防拖影）──────────────────────────────────

    def on_resize(self, event: Resize) -> None:
        """窗口大小改变时，以新宽度重建全部内容防拖影。"""
        new_width = event.size.width
        if not hasattr(self, "_last_width"):
            self._last_width = new_width

        if new_width == self._last_width:
            return  # 只有高度变化不触发重建
        self._last_width = new_width

        if not self._resize_pending:
            self._resize_pending = True
            self.call_after_refresh(self._handle_resize)

    def _handle_resize(self) -> None:
        """防抖后执行实际重建。"""
        self._resize_pending = False
        self._render_all()

"""消息列表 widget：滚动显示对话历史，支持 Markdown 渲染和语法高亮。

流式输出期间追加纯文本增量。
消息完成后，直接用 Rich Markdown + Panel 写入 RichLog，不做 clear+重写。
"""

from rich.markdown import Markdown as RichMarkdown
from rich.panel import Panel
from rich.text import Text
from textual.widgets import RichLog


class MessageList(RichLog):
    """对话消息列表。"""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("markup", True)
        kwargs.setdefault("wrap", True)
        kwargs.setdefault("highlight", True)
        kwargs.setdefault("auto_scroll", True)
        super().__init__(**kwargs)
        self._streaming_content: str = ""
        self._streaming_thinking: str = ""

    # ── 公开接口 ──────────────────────────────────────────────

    def write_user(self, text: str) -> None:
        """写入用户消息。"""
        panel = Panel(
            Text(text, style="bold"),
            border_style="#58a6ff",
            title=" 你 ",
            title_align="left",
            padding=(0, 1),
        )
        self.write(panel)

    def new_ai_message(self) -> None:
        """准备流式 AI 消息（清空缓冲区）。"""
        self._streaming_content = ""
        self._streaming_thinking = ""

    def write_ai_delta(self, text: str) -> None:
        """追加 AI 正文增量。"""
        self._streaming_content += text
        self.write(text, animate=False)

    def write_thinking_delta(self, text: str) -> None:
        """追加思考过程增量。"""
        self._streaming_thinking += text
        self.write(f"[italic #8b949e]{text}[/]", animate=False)

    def write_tool_status(self, text: str) -> None:
        """追加工具执行状态提示。"""
        self.write(f"\n[dim #d29922]{text}[/]", animate=False)

    def write_progress(self, text: str) -> None:
        """渲染循环进度（如 第 2/10 轮），暗色。"""
        self.write(f"\n[dim #484f58]{text}[/]", animate=False)

    def write_usage(self, usage: dict | None) -> None:
        """渲染 token 用量；usage 为 None 时跳过。"""
        if not usage:
            return
        i = usage.get("input_tokens", 0)
        o = usage.get("output_tokens", 0)
        self.write(f"\n[dim #8b949e]↑ {i:,} tokens  ↓ {o:,} tokens[/]", animate=False)

    def write_stop_reason(self, reason: str | None) -> None:
        """渲染循环停止原因提示（max_rounds / unknown_tool / error）。"""
        if reason == "max_rounds":
            self.write("\n[dim #d29922]⚠ 已达到迭代上限，循环停止[/]", animate=False)
        elif reason == "unknown_tool":
            self.write("\n[dim #d29922]⚠ 模型连续调用未知工具，循环停止[/]", animate=False)
        elif reason == "error":
            self.write("\n[dim #f85149]⚠ 生成出错，循环停止[/]", animate=False)

    def finish_ai_message(self) -> None:
        """完成 AI 消息 —— 写入 Markdown 渲染后的 Panel。"""
        if not self._streaming_content and not self._streaming_thinking:
            return

        content = self._streaming_content
        thinking = self._streaming_thinking

        self._streaming_content = ""
        self._streaming_thinking = ""

        # 思考过程（如果存在）
        if thinking:
            think_panel = Panel(
                Text(thinking, style="italic #8b949e"),
                border_style="#484f58",
                title=" 思考过程 ",
                title_align="left",
                padding=(0, 1),
            )
            self.write(think_panel)

        # AI 正文 —— 用 Rich Markdown 渲染代码块
        if content.strip():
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

    def write_error(self, text: str) -> None:
        """写入错误消息。"""
        self._streaming_content = ""
        self._streaming_thinking = ""
        panel = Panel(
            Text(text, style="bold #f85149"),
            border_style="#f85149",
            title=" 错误 ",
            title_align="left",
            padding=(0, 1),
        )
        self.write(panel)

    def add_welcome(self, text: str) -> None:
        """写入欢迎信息。"""
        self.write(text)

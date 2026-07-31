"""消息列表 widget：历史（RichLog）+ 当前流式 AI 回复（Markdown 原地更新）。

设计背景：
旧版把「流式输出的原始文本」直接追加进 RichLog，完成后再追加一份 Markdown 渲染
Panel —— RichLog 只能追加不能删除，导致同一段 AI 回复被画两遍（拖影）。

本方案：
- 历史内容（欢迎、用户消息、工具状态、已完成的 AI 回复）写入 RichLog，一次一份。
- 当前正在生成的 AI 回复写入独立 Markdown 组件，用 update() 原地重绘，
  不重复写入，杜绝拖影，同时保留 Markdown / 代码块高亮。
"""

from rich.markdown import Markdown as RichMarkdown
from rich.panel import Panel
from rich.text import Text
from textual.containers import Vertical
from textual.widgets import Markdown, RichLog


class MessageList(Vertical):
    """对话消息列表：历史区 + 直播 AI 回复区。"""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        # 历史区：可滚动的追加渲染
        self._history = RichLog(markup=True, wrap=True, highlight=True, auto_scroll=True)
        # 直播区：当前流式 AI 回复，原地更新
        self._live = Markdown("")
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._auto_scroll = True

    def compose(self):
        """组装子组件：历史 RichLog + 直播 Markdown。"""
        yield self._history
        yield self._live

    # ── 公开接口（供 app.py 调用）──────────────────────────────

    def add_welcome(self, text: str) -> None:
        """写入欢迎信息到历史。"""
        self._history.write(text)

    def write(self, renderable) -> None:
        """写入任意内容到历史区（兼容旧 RichLog 接口，供状态提示等使用）。"""
        self._history.write(renderable)
        self._follow()

    def write_user(self, text: str) -> None:
        """写入用户消息到历史。"""
        panel = Panel(
            Text(text, style="bold"),
            border_style="#58a6ff",
            title=" 你 ",
            title_align="left",
            padding=(0, 1),
        )
        self._history.write(panel)
        self._follow()

    def new_ai_message(self) -> None:
        """开始新一轮流式 AI 回复（清空缓冲，显示直播区）。"""
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._live.update("")
        self._live.add_class("streaming")

    def write_ai_delta(self, text: str) -> None:
        """追加 AI 正文增量 → 原地更新直播区。"""
        self._streaming_content += text
        self._render_live()

    def write_thinking_delta(self, text: str) -> None:
        """追加思考增量 → 原地更新直播区。"""
        self._streaming_thinking += text
        self._render_live()

    def write_tool_status(self, text: str) -> None:
        """追加工具执行状态到历史。"""
        self._history.write(f"\n[dim #d29922]{text}[/]")
        self._follow()

    def write_progress(self, text: str) -> None:
        """追加循环进度到历史。"""
        self._history.write(f"\n[dim #484f58]{text}[/]")
        self._follow()

    def write_usage(self, usage: dict | None) -> None:
        """追加 token 用量到历史；usage 为 None 时跳过。"""
        if not usage:
            return
        i = usage.get("input_tokens", 0)
        o = usage.get("output_tokens", 0)
        self._history.write(f"\n[dim #8b949e]↑ {i:,} tokens  ↓ {o:,} tokens[/]")
        self._follow()

    def write_stop_reason(self, reason: str | None) -> None:
        """追加循环停止原因提示到历史。"""
        if reason == "max_rounds":
            self._history.write("\n[dim #d29922]⚠ 已达到迭代上限，循环停止[/]")
        elif reason == "unknown_tool":
            self._history.write("\n[dim #d29922]⚠ 模型连续调用未知工具，循环停止[/]")
        elif reason == "error":
            self._history.write("\n[dim #f85149]⚠ 生成出错，循环停止[/]")
        self._follow()

    def finish_ai_message(self) -> None:
        """AI 回复完成：把最终 Markdown 渲染写入历史，清空直播区。

        流式期间内容只存在于直播区，这里写入历史是唯一一份，无重复。
        """
        content = self._streaming_content
        thinking = self._streaming_thinking
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._live.update("")
        self._live.remove_class("streaming")

        if not content and not thinking:
            return

        # 思考过程（如果存在）
        if thinking:
            think_panel = Panel(
                Text(thinking, style="italic #8b949e"),
                border_style="#484f58",
                title=" 思考过程 ",
                title_align="left",
                padding=(0, 1),
            )
            self._history.write(think_panel)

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
            self._history.write(panel)
        self._follow()

    def write_error(self, text: str) -> None:
        """写入错误消息到历史，清空直播区。"""
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._live.update("")
        self._live.remove_class("streaming")
        panel = Panel(
            Text(text, style="bold #f85149"),
            border_style="#f85149",
            title=" 错误 ",
            title_align="left",
            padding=(0, 1),
        )
        self._history.write(panel)
        self._follow()

    # ── 直播区渲染 ─────────────────────────────────────────────

    def _render_live(self) -> None:
        """把累积的思考 + 正文渲染成直播区 Markdown。"""
        parts = []
        if self._streaming_thinking:
            parts.append(f"> **思考**\n\n{self._streaming_thinking}")
        if self._streaming_content:
            parts.append(self._streaming_content)
        self._live.update("\n\n".join(parts))
        self._live.scroll_end(animate=False)

    # ── 滚动（委托给历史区，供 app.py 键盘/鼠标滚动）────────────

    @property
    def auto_scroll(self) -> bool:
        """是否自动跟随到底部。"""
        return self._auto_scroll

    @auto_scroll.setter
    def auto_scroll(self, value: bool) -> None:
        self._auto_scroll = value

    @property
    def is_vertical_scroll_end(self) -> bool:
        """历史区是否已滚动到底部。"""
        return self._history.is_vertical_scroll_end

    def scroll_up(self) -> None:
        self._history.scroll_up()

    def scroll_down(self) -> None:
        self._history.scroll_down()

    def scroll_page_up(self) -> None:
        self._history.scroll_page_up()

    def scroll_page_down(self) -> None:
        self._history.scroll_page_down()

    def scroll_home(self) -> None:
        self._history.scroll_home()

    def scroll_end(self) -> None:
        self._history.scroll_end()

    def _follow(self) -> None:
        """历史有新内容且开启自动跟随时，滚动到底部。"""
        if self._auto_scroll:
            self._history.scroll_end(animate=False)

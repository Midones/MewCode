"""消息列表 widget：历史（RichLog）+ 当前流式 AI 回复（RichLog 快速流式）。

设计背景：
1. 旧版把流式原始文本 + 完成后的 Markdown Panel 都写进同一个 RichLog，
   RichLog 只能追加不能删除 → 同一段回复画两遍（拖影）。
2. 曾尝试用 Textual Markdown widget 做直播区原地更新，但其 update() 是
   异步重型操作（逐 token 重新解析），会互相取消导致流式卡住、大段跳跃。

本方案：
- 历史区（RichLog）：欢迎、用户消息、工具状态、已完成的 AI 回复（Markdown Panel）。
- 直播区（RichLog）：当前流式 AI 回复，快速纯文本追加，实时可见。
- 完成时：最终 Markdown Panel 一次性写入历史，直播区清空 → 无重复、流式流畅。
"""

from rich.markdown import Markdown as RichMarkdown
from rich.panel import Panel
from rich.text import Text
from textual.containers import Vertical
from textual.widgets import RichLog


def format_usage(usage: dict | None) -> str | None:
    """把 token 用量字典格式化为展示文本（含缓存命中时追加）。

    Args:
        usage: {"input_tokens":..., "output_tokens":...[, "cache_read":..., "cache_write":...]}
            或 None

    Returns:
        展示文本；usage 为空时返回 None
    """
    if not usage:
        return None
    text = (
        f"↑ {usage.get('input_tokens', 0):,} tokens  "
        f"↓ {usage.get('output_tokens', 0):,} tokens"
    )
    if "cache_read" in usage:
        text += (
            f"  ·  缓存命中 {usage['cache_read']:,} / 写入 {usage['cache_write']:,}"
        )
    return text


class MessageList(Vertical):
    """对话消息列表：历史区 + 直播 AI 回复区。"""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        # 历史区：可滚动的追加渲染，已完成消息的 Markdown Panel 在此
        self._history = RichLog(id="history", markup=True, wrap=True, highlight=True, auto_scroll=True)
        # 直播区：当前流式 AI 回复，纯文本快速追加
        self._live = RichLog(id="live", markup=True, wrap=True, auto_scroll=True)
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._auto_scroll = True

    def compose(self):
        """组装子组件：历史 RichLog + 直播 RichLog。"""
        yield self._history
        yield self._live

    # ── 公开接口（供 app.py 调用）──────────────────────────────

    def add_welcome(self, text: str) -> None:
        """写入欢迎信息到历史。"""
        self._history.write(text)

    def write(self, renderable) -> None:
        """写入任意内容到历史区（兼容旧接口，供状态提示等使用）。"""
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
        """开始新一轮流式 AI 回复（清空直播区，显示它）。"""
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._live.clear()
        self._live.add_class("streaming")

    def write_ai_delta(self, text: str) -> None:
        """追加 AI 正文增量 → 快速写入直播区。"""
        self._streaming_content += text
        self._live.write(text, animate=False)

    def write_thinking_delta(self, text: str) -> None:
        """追加思考增量 → 快速写入直播区（斜体暗色）。"""
        self._streaming_thinking += text
        self._live.write(f"[italic #8b949e]{text}[/]", animate=False)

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
        text = format_usage(usage)
        if not text:
            return
        self._history.write(f"\n[dim #8b949e]{text}[/]")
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

        流式期间内容只在直播区，这里写入历史是唯一一份，无重复。
        """
        content = self._streaming_content
        thinking = self._streaming_thinking
        self._streaming_content = ""
        self._streaming_thinking = ""
        self._live.clear()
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
        self._live.clear()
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

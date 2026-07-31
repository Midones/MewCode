"""流式收集器：双路处理 provider 事件流。

实时把增量透传给调用方（界面），同时累积完整响应，
供「解析工具调用」「判断停止」等后续判断。
对 OpenAI / Anthropic 两种协议通用，协议差异已由 provider 消化。
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

from mewcode.provider.base import StreamEvent
from mewcode.tools.base import ToolCall


@dataclass
class RoundResult:
    """一轮 LLM 流式响应的完整结果。

    Attributes:
        content: 完整正文
        thinking: 完整思考内容
        tool_calls: 模型请求的工具调用（无则为 None）
        usage: Token 用量（无则为 None）
    """

    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCall] | None = None
    usage: dict | None = None


class StreamCollector:
    """双路流式收集器。

    包装 provider 的异步事件流：逐事件透传给调用方，
    同时累积 content / thinking / tool_calls / usage。
    流结束后通过 result 属性获取完整结果。
    """

    def __init__(self, events: AsyncIterator[StreamEvent]) -> None:
        self._events = events
        self._content = ""
        self._thinking = ""
        self._tool_calls: list[ToolCall] | None = None
        self._usage: dict | None = None

    def __aiter__(self) -> "StreamCollector":
        return self

    async def __anext__(self) -> StreamEvent:
        event = await self._events.__anext__()
        self._accumulate(event)
        return event

    def _accumulate(self, event: StreamEvent) -> None:
        """根据事件类型累积状态。"""
        if event.kind == "content_delta":
            self._content += event.text
        elif event.kind == "thinking_delta":
            self._thinking += event.text
        elif event.kind == "done":
            if event.tool_calls:
                self._tool_calls = event.tool_calls
        elif event.kind == "token_usage":
            if event.usage is not None:
                self._usage = event.usage

    @property
    def content(self) -> str:
        """当前累积的正文（供中断场景读取部分内容）。"""
        return self._content

    @property
    def thinking(self) -> str:
        """当前累积的思考内容。"""
        return self._thinking

    @property
    def result(self) -> RoundResult:
        """返回累积的完整结果。"""
        return RoundResult(
            content=self._content,
            thinking=self._thinking,
            tool_calls=self._tool_calls,
            usage=self._usage,
        )

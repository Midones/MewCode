"""Provider 抽象层：定义统一接口与数据模型。"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from mewcode.tools.base import ToolCall


@dataclass
class Message:
    """一条对话消息。

    Attributes:
        role: 角色 —— "user"、"assistant"、"system"、"tool"
        content: 消息正文（tool 消息时为工具结果内容）
        thinking_content: 扩展思考内容，仅 Anthropic thinking 模式时有值
        tool_calls: assistant 消息中的工具调用原始 dict 列表（OpenAI 格式）
        tool_call_id: tool 消息对应的工具调用 ID
        name: tool 消息对应的工具名
    """

    role: str
    content: str | None = None
    thinking_content: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class StreamEvent:
    """流式响应中的一个事件。

    Attributes:
        kind: 事件类型 ——
            "thinking_delta":   思考增量
            "content_delta":    正文增量
            "tool_call_delta":  工具调用 JSON 碎片 / 状态变更
            "done":             生成结束
            "error":            出错
        text: 增量文本
        tool_calls: done 时附带的完整 ToolCall 列表（模型请求调用工具时非空）
    """

    kind: str
    text: str = ""
    tool_calls: list[ToolCall] | None = None


class Provider(ABC):
    """LLM 供应商抽象基类。

    所有 provider 实现需继承此类，实现 chat_stream 和 model 两个抽象成员。
    """

    @abstractmethod
    async def chat_stream(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """流式对话，逐 token 产出 StreamEvent。

        Args:
            messages: 对话历史
            tools: 工具定义列表（OpenAI/Anthropic 格式），由 ToolRegistry 生成
        """
        ...

    @property
    @abstractmethod
    def model(self) -> str:
        """当前使用的模型名。"""
        ...

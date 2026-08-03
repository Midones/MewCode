"""AgentExecutor：ReAct 自主循环引擎。

一次请求内反复「调 LLM → 收集 → 调度工具 → 回灌」，
直到模型返回纯文本或触发停止条件。与界面通过 StreamEvent 解耦。
"""

import asyncio
import json
from collections.abc import AsyncIterator

from mewcode.agent.collector import StreamCollector
from mewcode.agent.scheduler import schedule
from mewcode.prompt.injection import build_dynamic_directive
from mewcode.provider.base import Message, Provider, StreamEvent
from mewcode.tools.base import ToolCall
from mewcode.tools.registry import ToolRegistry


class AgentExecutor:
    """ReAct 自主循环。

    Args:
        provider: LLM 供应商
        registry: 工具注册中心
        max_rounds: 迭代上限（兜底安全网）
        unknown_tool_limit: 连续调用未知工具的停止阈值
    """

    def __init__(
        self,
        provider: Provider,
        registry: ToolRegistry,
        max_rounds: int = 10,
        unknown_tool_limit: int = 3,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._max_rounds = max_rounds
        self._unknown_tool_limit = unknown_tool_limit
        self._cancelled = False

    def cancel(self) -> None:
        """请求取消当前循环。"""
        self._cancelled = True

    async def run(
        self,
        messages: list[Message],
        mode: str = "do",
    ) -> AsyncIterator[StreamEvent]:
        """运行 ReAct 循环，流式产出事件。

        Args:
            messages: 对话历史（本轮会话内会被追加/修改）
            mode: "do"（全工具）或 "plan"（只读工具）
        """
        self._cancelled = False
        unknown_count = 0

        for _round in range(self._max_rounds):
            if self._cancelled:
                yield StreamEvent(kind="done", stop_reason="cancelled")
                return

            # 进度事件
            yield StreamEvent(
                kind="progress",
                round=_round + 1,
                max_rounds=self._max_rounds,
            )

            # 按 provider 协议 + mode 生成工具定义
            tools_schema = self._build_tools_schema(mode)

            # 组装请求消息：历史 + 按频率追加的动态指令（仅作用于请求副本，不进历史）
            request_messages = self._assemble_request(messages, mode, _round + 1)

            # 双路收集：实时透传增量给界面 + 累积完整响应
            collector = StreamCollector(
                self._provider.chat_stream(request_messages, tools=tools_schema or None)
            )
            has_error = False
            try:
                async for event in collector:
                    if event.kind == "error":
                        has_error = True
                    yield event
            except asyncio.CancelledError:
                # 用户取消：保留已产出的内容
                if collector.content:
                    messages.append(
                        Message(
                            role="assistant",
                            content=collector.content + " [已中断]",
                            thinking_content=collector.thinking or None,
                        )
                    )
                yield StreamEvent(kind="done", stop_reason="cancelled")
                return

            if has_error:
                yield StreamEvent(kind="done", stop_reason="error")
                return

            result = collector.result

            # 停止条件：模型不再要工具 → 任务完成
            if not result.tool_calls:
                if result.content or result.thinking:
                    messages.append(
                        Message(
                            role="assistant",
                            content=result.content or None,
                            thinking_content=result.thinking or None,
                        )
                    )
                yield StreamEvent(kind="done", stop_reason="done")
                return

            # 停止条件：连续调用未知工具达到阈值 → 模型混乱
            has_unknown = any(
                self._registry.get(tc.name) is None for tc in result.tool_calls
            )
            unknown_count = unknown_count + 1 if has_unknown else 0
            if unknown_count >= self._unknown_tool_limit:
                yield StreamEvent(kind="done", stop_reason="unknown_tool")
                return

            # 追加 assistant 消息（含 tool_calls）
            messages.append(
                self._assistant_with_tool_calls(
                    result.content, result.thinking, result.tool_calls
                )
            )

            # 调度执行工具（只读并发 + 副作用串行）
            results = await schedule(result.tool_calls, self._registry)
            for tc, res in zip(result.tool_calls, results):
                messages.append(
                    Message(
                        role="tool",
                        tool_call_id=tc.id,
                        name=tc.name,
                        content=res.content,
                    )
                )
                status = "OK" if res.success else "FAIL"
                yield StreamEvent(
                    kind="tool_call_delta",
                    text=f"[{status}] {tc.name}",
                )

            # 进入下一轮，模型看到工具结果后继续

        # 迭代上限兜底安全网
        yield StreamEvent(kind="done", stop_reason="max_rounds")

    def _build_tools_schema(self, mode: str) -> list[dict]:
        """按 provider 协议与 mode 生成工具定义。"""
        if self._provider.protocol == "anthropic":
            return self._registry.to_anthropic_schema(mode=mode)
        return self._registry.to_openai_schema(mode=mode)

    def _assemble_request(
        self,
        messages: list[Message],
        mode: str,
        round_number: int,
    ) -> list[Message]:
        """组装单轮请求消息：历史 + 按频率注入的动态指令。

        动态指令追加在末尾（不改变稳定前缀），且只作用于请求副本，
        不写回历史 `messages`。

        Args:
            messages: 会话历史
            mode: 当前模式
            round_number: 当前轮数（1 起）

        Returns:
            传给 provider 的请求消息列表
        """
        directive = build_dynamic_directive(mode, round_number)
        if directive is None:
            return messages
        return [*messages, directive]

    def _assistant_with_tool_calls(
        self,
        content: str,
        thinking: str,
        tool_calls: list[ToolCall],
    ) -> Message:
        """构造带 tool_calls 的 assistant 消息（内部 OpenAI 格式，provider 自行翻译）。"""
        return Message(
            role="assistant",
            content=content or None,
            thinking_content=thinking or None,
            tool_calls=[
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                    },
                }
                for tc in tool_calls
            ],
        )

"""会话管理：持有 Provider、消息历史和工具系统，TUI 与 Provider 的桥梁。"""

import asyncio
import json
from collections.abc import AsyncIterator

from mewcode.config.schema import AppConfig
from mewcode.provider import Message, Provider, StreamEvent, create_provider
from mewcode.tools.base import ToolCall, ToolResult
from mewcode.tools.registry import ToolRegistry


class ChatAgent:
    """对话管理者，TUI 通过它跟 LLM 交互。

    处理工具调用循环：
    模型返回 tool_calls → 逐个执行 → 结果回灌 → 继续调用模型 → 直到纯文本。
    """

    def __init__(self, config: AppConfig, registry: ToolRegistry) -> None:
        """按 default 字段创建 Provider，初始化空消息列表。

        Args:
            config: 应用配置
            registry: 工具注册中心
        """
        provider_config = None
        for p in config.providers:
            if p.name == config.default:
                provider_config = p
                break
        if provider_config is None:
            raise ValueError(f"未找到默认 provider: {config.default}")

        self._provider: Provider = create_provider(provider_config)
        self._provider_name = provider_config.name
        self._registry = registry
        self._messages: list[Message] = []
        self._task: asyncio.Task | None = None

    @property
    def current_model(self) -> str:
        """当前使用的 provider 名称（给 TUI Header 用）。"""
        return self._provider_name

    @property
    def messages(self) -> list[Message]:
        """当前对话历史（只读）。"""
        return list(self._messages)

    async def send(self, user_input: str) -> AsyncIterator[StreamEvent]:
        """发送用户消息，流式返回 AI 回复事件。

        流程：
        1. 将用户输入追加到消息历史
        2. 调用 provider.chat_stream(messages, tools)
        3. 收集完整回复（文本 + tool_calls）
        4. 如有 tool_calls → 执行工具 → 回灌结果 → 回到步骤 2
        5. 如无 tool_calls → 追加 assistant 消息 → 完成
        """
        # 追加用户消息
        self._messages.append(Message(role="user", content=user_input))

        # 工具定义（按当前 provider 格式）
        tools_schema = self._registry.to_openai_schema()

        # 工具循环最大轮次（防止无限循环）
        max_rounds = 10
        for _round in range(max_rounds):
            full_content = ""
            full_thinking = ""
            tool_calls: list[ToolCall] = []

            try:
                self._task = asyncio.ensure_future(self._consume_stream())

                async for event in self._provider.chat_stream(
                    self._messages, tools=tools_schema if tools_schema else None
                ):
                    if event.kind == "content_delta":
                        full_content += event.text
                        yield event

                    elif event.kind == "thinking_delta":
                        full_thinking += event.text
                        yield event

                    elif event.kind == "tool_call_delta":
                        yield event

                    elif event.kind == "done":
                        if event.tool_calls:
                            tool_calls = event.tool_calls
                        yield event

                    elif event.kind == "error":
                        yield event
                        return

            except asyncio.CancelledError:
                if full_content:
                    self._messages.append(
                        Message(
                            role="assistant",
                            content=full_content + " [已中断]",
                            thinking_content=full_thinking or None,
                        )
                    )
                yield StreamEvent(kind="error", text="已中断")
                return

            # 无工具调用 → 追加 assistant 消息，终止
            if not tool_calls:
                if full_content:
                    self._messages.append(
                        Message(
                            role="assistant",
                            content=full_content,
                            thinking_content=full_thinking or None,
                        )
                    )
                break

            # 有工具调用 → 构造 assistant 消息 + 执行工具
            self._messages.append(
                Message(
                    role="assistant",
                    content=full_content or None,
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
            )

            # 逐个执行工具（串行）
            for tc in tool_calls:
                result = await self._execute_tool(tc)
                self._messages.append(
                    Message(
                        role="tool",
                        tool_call_id=tc.id,
                        name=tc.name,
                        content=result.content,
                    )
                )
                # 通知 TUI 显示工具执行状态
                status = "OK" if result.success else "FAIL"
                yield StreamEvent(
                    kind="tool_call_delta",
                    text=f"[{status}] {tc.name}",
                )

            # 循环继续，模型看到工具结果后决定下一步

    async def _execute_tool(self, tc: ToolCall) -> ToolResult:
        """执行单个工具调用，带超时和错误处理。"""
        tool = self._registry.get(tc.name)
        if tool is None:
            return ToolResult(
                success=False,
                content=f"未知工具: {tc.name}",
                error=f"未找到工具 '{tc.name}'",
            )

        try:
            result = await asyncio.wait_for(
                tool.execute(tc.arguments),
                timeout=tool.timeout,
            )
            return result
        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                content=f"工具执行超时 ({tool.timeout}秒)",
                error=f"工具 '{tc.name}' 执行超时 ({tool.timeout}秒)",
            )
        except Exception as e:
            return ToolResult(
                success=False,
                content=f"工具执行异常: {e}",
                error=f"工具 '{tc.name}' 执行异常: {type(e).__name__}: {e}",
            )

    async def _consume_stream(self) -> None:
        """内部：消费流式的辅助协程，用于支持中断。"""
        pass

    def interrupt(self) -> None:
        """中断当前正在进行的流式生成。"""
        if self._task and not self._task.done():
            self._task.cancel()

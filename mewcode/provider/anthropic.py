"""Anthropic 协议 Provider：支持 Claude 及 extended thinking 和工具调用。"""

import json
from collections.abc import AsyncIterator

import httpx

from mewcode.config.schema import ProviderConfig
from mewcode.provider.base import Message, Provider, StreamEvent
from mewcode.tools.base import ToolCall


class AnthropicProvider(Provider):
    """Anthropic 协议实现，通过 SSE 流式调用 /v1/messages。

    支持 extended thinking 和工具调用（tool_use）。
    """

    def __init__(self, config: ProviderConfig) -> None:
        self._config = config

    @property
    def model(self) -> str:
        """当前模型名。"""
        return self._config.model

    @property
    def protocol(self) -> str:
        """协议名。"""
        return "anthropic"

    async def chat_stream(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """发送流式请求，逐 token 产出 StreamEvent。

        对接 Anthropic Messages API 流式端点，支持 tool_use 解析。
        """
        system_prompt = self._build_system_prompt(messages)
        anthropic_messages = self._build_messages(messages)

        body: dict = {
            "model": self._config.model,
            "max_tokens": 4096,
            "messages": anthropic_messages,
            "system": system_prompt,
            "stream": True,
        }

        if self._config.thinking:
            body["thinking"] = {"type": "enabled", "budget_tokens": 2048}

        if tools:
            body["tools"] = tools

        headers = {
            "x-api-key": self._config.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                f"{self._config.base_url}/v1/messages",
                json=body,
                headers=headers,
            ) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    yield StreamEvent(
                        kind="error",
                        text=f"API 返回错误 {response.status_code}: {error_text.decode()}",
                    )
                    return

                # 待处理的 tool_use 缓冲
                pending_tool: dict | None = None
                event_type = ""
                assistant_content = ""
                token_usage: dict | None = None

                async for line in response.aiter_lines():
                    line = line.strip()
                    if not line:
                        continue

                    # Anthropic SSE: event: <type> + data: <json>
                    if line.startswith("event: "):
                        event_type = line[7:]
                        continue

                    if not line.startswith("data: "):
                        continue

                    payload = line[6:]

                    try:
                        data = json.loads(payload)
                    except json.JSONDecodeError:
                        continue

                    event_kind = data.get("type", "")

                    if event_kind == "message_start":
                        # 输入 token 在 message_start 的 message.usage
                        msg = data.get("message", {})
                        usage = msg.get("usage", {})
                        token_usage = {
                            "input_tokens": usage.get("input_tokens", 0),
                            "output_tokens": 0,
                        }
                        # 缓存命中字段（cache_read_input_tokens / cache_creation_input_tokens）
                        cr = usage.get("cache_read_input_tokens")
                        if cr is not None:
                            token_usage["cache_read"] = cr
                            token_usage["cache_write"] = usage.get(
                                "cache_creation_input_tokens", 0
                            )

                    elif event_kind == "content_block_start":
                        content_block = data.get("content_block", {})
                        if content_block.get("type") == "tool_use":
                            pending_tool = {
                                "id": content_block.get("id", ""),
                                "name": content_block.get("name", ""),
                                "input_json": "",
                            }

                    elif event_kind == "content_block_delta":
                        delta = data.get("delta", {})
                        delta_type = delta.get("type", "")

                        if delta_type == "thinking_delta":
                            thinking_text = delta.get("thinking", "")
                            if thinking_text:
                                yield StreamEvent(kind="thinking_delta", text=thinking_text)

                        elif delta_type == "text_delta":
                            text = delta.get("text", "")
                            if text:
                                assistant_content += text
                                yield StreamEvent(kind="content_delta", text=text)

                        elif delta_type == "input_json_delta":
                            partial = delta.get("partial_json", "")
                            if pending_tool is not None:
                                pending_tool["input_json"] += partial
                            yield StreamEvent(kind="tool_call_delta", text=partial)

                    elif event_kind == "message_delta":
                        # 输出 token 在 message_delta 的 usage
                        usage = data.get("usage", {})
                        if token_usage is not None:
                            token_usage["output_tokens"] = usage.get("output_tokens", 0)

                    elif event_kind == "message_stop":
                        yield StreamEvent(kind="token_usage", usage=token_usage)
                        if pending_tool is not None:
                            tool_calls = self._finalize_tool(pending_tool)
                            yield StreamEvent(kind="done", tool_calls=tool_calls)
                        else:
                            yield StreamEvent(kind="done", text="")
                        return

                    elif event_kind == "error":
                        error_msg = data.get("error", {}).get("message", "未知错误")
                        yield StreamEvent(kind="error", text=error_msg)
                        return

        yield StreamEvent(kind="token_usage", usage=token_usage)
        yield StreamEvent(kind="done", text="")

    def _build_system_prompt(self, messages: list[Message]) -> str:
        """从 system 角色消息提取稳定系统提示、环境信息与动态指令。

        无 system 消息时保留默认兜底文案（独立使用 Anthropic provider 的场景）。
        """
        parts = [m.content for m in messages if m.role == "system" and m.content]
        if not parts:
            return "你是一个有用的 AI 助手。"
        return "\n\n".join(parts)

    def _build_messages(self, messages: list[Message]) -> list[dict]:
        """将内部 Message 列表转为 Anthropic API 消息格式。

        Anthropic 使用 content 列表（text block / tool_use block / tool_result block），
        而非独立的 tool 角色。system 角色消息已被提取到 system 字段，这里排除。
        """
        result = []
        for m in messages:
            if m.role == "user":
                result.append({"role": "user", "content": m.content or ""})

            elif m.role == "assistant":
                if m.tool_calls:
                    # assistant 消息含 tool_use blocks
                    content_blocks = []
                    if m.content:
                        content_blocks.append({"type": "text", "text": m.content})
                    for tc in m.tool_calls:
                        func = tc.get("function", {})
                        content_blocks.append({
                            "type": "tool_use",
                            "id": tc.get("id", ""),
                            "name": func.get("name", m.name or ""),
                            "input": json.loads(func.get("arguments", "{}"))
                                if isinstance(func.get("arguments"), str)
                                else func.get("arguments", {}),
                        })
                    result.append({"role": "assistant", "content": content_blocks})
                else:
                    result.append({"role": "assistant", "content": m.content or ""})

            elif m.role == "tool":
                # tool 结果作为 user 消息的 tool_result block
                result.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": m.tool_call_id or "",
                            "content": m.content or "",
                        }
                    ],
                })

        return result

    def _finalize_tool(self, pending: dict) -> list[ToolCall]:
        """解析缓冲的 input_json，返回 ToolCall 列表。"""
        try:
            arguments = json.loads(pending["input_json"]) if pending["input_json"] else {}
        except json.JSONDecodeError:
            arguments = {}
        return [
            ToolCall(
                id=pending["id"],
                name=pending["name"],
                arguments=arguments,
            )
        ]

"""OpenAI 协议 Provider：支持 OpenAI 及所有兼容 API（如 DeepSeek）。"""

import json
from collections.abc import AsyncIterator

import httpx

from mewcode.config.schema import ProviderConfig
from mewcode.provider.base import Message, Provider, StreamEvent
from mewcode.tools.base import ToolCall


class OpenAIProvider(Provider):
    """OpenAI 协议实现，通过 SSE 流式调用 /chat/completions。"""

    def __init__(self, config: ProviderConfig) -> None:
        self._config = config

    @property
    def model(self) -> str:
        """当前模型名。"""
        return self._config.model

    @property
    def protocol(self) -> str:
        """协议名。"""
        return "openai"

    async def chat_stream(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """发送流式请求，逐 token 产出 StreamEvent。

        对接 OpenAI 兼容的 chat/completions SSE 端点，
        支持 tool_calls 的流式解析。
        """
        # 构造消息列表：处理 tool_calls 和 tool 角色消息
        api_messages = self._build_messages(messages)

        # 构造请求体
        body: dict = {
            "model": self._config.model,
            "messages": api_messages,
            "stream": True,
            # 请求流末返回 usage（部分兼容实现不支持时降级为 None）
            "stream_options": {"include_usage": True},
        }
        if tools:
            body["tools"] = tools

        headers = {
            "Authorization": f"Bearer {self._config.api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                f"{self._config.base_url}/chat/completions",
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

                # 工具调用缓冲：{index: {"id": str, "name": str, "arguments": str}}
                tool_call_buf: dict[int, dict[str, str]] = {}
                assistant_content = ""
                token_usage: dict | None = None

                async for line in response.aiter_lines():
                    line = line.strip()
                    if not line:
                        continue
                    if not line.startswith("data: "):
                        continue

                    payload = line[6:]

                    if payload == "[DONE]":
                        break

                    try:
                        data = json.loads(payload)
                        choices = data.get("choices", [])

                        # 提取 usage：OpenAI 标准在空 choices 的流末 chunk；
                        # DeepSeek 在 finish_reason=stop 的 chunk 里（choices 非空）。
                        usage = data.get("usage")
                        if usage:
                            token_usage = {
                                "input_tokens": usage.get("prompt_tokens", 0),
                                "output_tokens": usage.get("completion_tokens", 0),
                            }
                            # 缓存命中字段（DeepSeek 等自动缓存实现返回）
                            hit = usage.get("prompt_cache_hit_tokens")
                            if hit is not None:
                                token_usage["cache_read"] = hit
                                token_usage["cache_write"] = usage.get(
                                    "prompt_cache_miss_tokens", 0
                                )

                        if not choices:
                            continue

                        choice = choices[0]
                        delta = choice.get("delta", {})

                        # 思考增量（DeepSeek 的 reasoning_content 字段）
                        reasoning = delta.get("reasoning_content", "")
                        if reasoning:
                            yield StreamEvent(kind="thinking_delta", text=reasoning)

                        # 正文增量
                        content = delta.get("content", "")
                        if content:
                            assistant_content += content
                            yield StreamEvent(kind="content_delta", text=content)

                        # 工具调用增量（OpenAI 流式 tool_calls delta）
                        tc_deltas = delta.get("tool_calls", [])
                        for tc_delta in tc_deltas:
                            index = tc_delta.get("index", 0)
                            if index not in tool_call_buf:
                                tool_call_buf[index] = {"id": "", "name": "", "arguments": ""}

                            buf = tool_call_buf[index]
                            if "id" in tc_delta and tc_delta["id"]:
                                buf["id"] = tc_delta["id"]

                            func = tc_delta.get("function", {})
                            if "name" in func and func["name"]:
                                buf["name"] = func["name"]
                            if "arguments" in func:
                                buf["arguments"] += func["arguments"]

                        # 完成标记：finish_reason == "tool_calls"
                        finish = choice.get("finish_reason", "")
                        if finish == "tool_calls":
                            tool_calls = self._parse_tool_calls(tool_call_buf)
                            if tool_calls:
                                yield StreamEvent(kind="tool_call_delta", text="")
                            yield StreamEvent(kind="token_usage", usage=token_usage)
                            yield StreamEvent(kind="done", tool_calls=tool_calls)
                            return

                    except json.JSONDecodeError:
                        continue

            # 流结束，纯文本回复
            yield StreamEvent(kind="token_usage", usage=token_usage)
            yield StreamEvent(kind="done", text="")

    def _build_messages(self, messages: list[Message]) -> list[dict]:
        """将内部 Message 列表转为 OpenAI API 消息格式。"""
        api_messages = []
        for m in messages:
            msg: dict = {"role": m.role}

            if m.role == "assistant" and m.tool_calls:
                msg["tool_calls"] = m.tool_calls
                if m.content:
                    msg["content"] = m.content
            elif m.role == "tool":
                msg["tool_call_id"] = m.tool_call_id or ""
                msg["content"] = m.content or ""
            else:
                msg["content"] = m.content or ""

            if m.name:
                msg["name"] = m.name

            api_messages.append(msg)
        return api_messages

    def _parse_tool_calls(self, buf: dict[int, dict[str, str]]) -> list[ToolCall]:
        """将缓冲的工具调用碎片拼成完整的 ToolCall 列表。"""
        result = []
        for index in sorted(buf.keys()):
            entry = buf[index]
            try:
                arguments = json.loads(entry["arguments"]) if entry["arguments"] else {}
            except json.JSONDecodeError:
                arguments = {}
            result.append(
                ToolCall(
                    id=entry["id"],
                    name=entry["name"],
                    arguments=arguments,
                )
            )
        return result

"""v0.4 结构化系统提示单元测试。

覆盖：SystemPromptBuilder 拼装、环境信息消息、动态指令注入频率、
executor 请求组装、OpenAI/Anthropic 缓存字段提取、Anthropic system 提取、
format_usage 三态。

测试函数用同步 def 包 asyncio.run，既能 `python -m pytest tests/test_prompt.py`，
也能 `python tests/test_prompt.py` 独立运行。
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mewcode.agent import AgentExecutor
from mewcode.prompt.builder import SystemPromptBuilder
from mewcode.prompt.injection import build_dynamic_directive, build_env_message
from mewcode.prompt.modules import MODULES
from mewcode.provider.base import Message, Provider, StreamEvent
from mewcode.tools import ToolRegistry
from mewcode.tools.base import Tool, ToolResult


# ── SystemPromptBuilder ───────────────────────────────────────

def test_builder_order_and_separation():
    b = SystemPromptBuilder()
    for m in MODULES:
        b.add_module(m["name"], m["content"])
    text = b.build()

    assert text.count("## ") == 7
    expected = ["身份", "系统约束", "任务模式", "动作执行", "工具使用", "语气风格", "文本输出"]
    idx = [text.index(f"## {n}") for n in expected]
    assert idx == sorted(idx), "模块必须按优先级顺序排列"
    assert "\n\n" in text, "模块间必须空行分隔"
    assert text.startswith("## 身份")
    print("[PASS] builder 拼装顺序 + 空行分隔")


def test_builder_stable_across_calls():
    b = SystemPromptBuilder()
    for m in MODULES:
        b.add_module(m["name"], m["content"])
    t1, t2 = b.build(), b.build()
    assert t1 == t2, "稳定系统提示跨调用必须字节一致"
    print("[PASS] builder 跨调用字节稳定")


# ── 环境信息 ──────────────────────────────────────────────────

def test_env_message_content():
    m = build_env_message("E:/proj", "Windows", "deepseek-v4-flash/deepseek-v4-flash")
    assert m.role == "system"
    assert m.content.startswith("[环境信息]")
    assert "工作目录: E:/proj" in m.content
    assert "平台: Windows" in m.content
    assert "deepseek-v4-flash" in m.content
    print("[PASS] 环境信息消息内容")


# ── 动态指令注入频率 ──────────────────────────────────────────

def test_directive_frequency():
    assert build_dynamic_directive("do", 1) is None, "do 模式不注入"
    assert build_dynamic_directive("do", 4) is None

    full1 = build_dynamic_directive("plan", 1)
    assert full1 is not None and full1.role == "system" and full1.content.startswith("[动态指令]")

    full4 = build_dynamic_directive("plan", 4).content
    min2 = build_dynamic_directive("plan", 2).content
    min3 = build_dynamic_directive("plan", 3).content
    min5 = build_dynamic_directive("plan", 5).content
    min6 = build_dynamic_directive("plan", 6).content

    assert full1.content == full4, "第 4 轮应为完整指令"
    assert min2 == min3 == min5 == min6, "第 2/3/5/6 轮应为精简指令"
    assert full1.content != min2, "完整与精简指令文本必须不同"
    print("[PASS] 动态指令频率：1/4 完整，2/3/5/6 精简，do 不注入")


# ── AgentExecutor 请求组装 ────────────────────────────────────

def test_executor_attaches_directive():
    class CaptureProvider(Provider):
        def __init__(self):
            self.seen = []

        @property
        def model(self):
            return "m"

        @property
        def protocol(self):
            return "openai"

        async def chat_stream(self, messages, tools=None):
            self.seen.append(list(messages))
            yield StreamEvent(kind="done", stop_reason="done")

    async def _run():
        reg = ToolRegistry()
        p = CaptureProvider()
        ex = AgentExecutor(p, reg)
        msgs = [Message(role="user", content="hi")]
        async for _ in ex.run(msgs, mode="plan"):
            pass
        # 请求末尾应含动态指令 system 消息
        request = p.seen[0]
        assert request[-1].role == "system" and "[动态指令]" in request[-1].content
        # 历史不被污染：只有用户消息，无 system
        assert len(msgs) == 1 and msgs[0].role == "user"
        assert all(m.role != "system" for m in msgs)

    asyncio.run(_run())
    print("[PASS] executor 请求副本追加动态指令，历史未污染")


# ── OpenAI usage 缓存字段 ─────────────────────────────────────

def _make_fake_http(lines):
    """构造替换 httpx.AsyncClient 的假 client 工厂。

    返回可当作 httpx.AsyncClient 调用的对象（lambda），
    其 stream() 返回一个 SSE 假响应。
    """

    class FakeResp:
        status_code = 200

        def __init__(self, lines):
            self._lines = lines

        def aiter_lines(self):
            async def gen():
                for l in self._lines:
                    yield l

            return gen()

        async def aread(self):
            return b""

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class FakeClient:
        def __init__(self, lines):
            self._lines = lines

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def stream(self, method, url, **kw):
            return FakeResp(self._lines)

    return lambda **kw: FakeClient(lines)


def test_openai_usage_cache():
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider import openai as openai_mod
    from mewcode.provider.openai import OpenAIProvider

    lines = [
        'data: {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20, '
        '"prompt_cache_hit_tokens": 60, "prompt_cache_miss_tokens": 40}}',
        "data: [DONE]",
    ]

    async def _run():
        config = ProviderConfig(name="t", protocol="openai", model="m",
                                base_url="http://x", api_key="k")
        p = OpenAIProvider(config)
        orig = openai_mod.httpx.AsyncClient
        openai_mod.httpx.AsyncClient = _make_fake_http(lines)
        try:
            usage_ev = None
            async for ev in p.chat_stream([Message(role="user", content="hi")]):
                if ev.kind == "token_usage":
                    usage_ev = ev.usage
            assert usage_ev is not None
            assert usage_ev["cache_read"] == 60
            assert usage_ev["cache_write"] == 40
            assert usage_ev["input_tokens"] == 100
        finally:
            openai_mod.httpx.AsyncClient = orig

    asyncio.run(_run())
    print("[PASS] OpenAI usage 提取缓存命中字段")


def test_openai_usage_no_cache_degrade():
    """协议未上报缓存字段时降级：事件照发、不含 cache_read 键、不报错。"""
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider import openai as openai_mod
    from mewcode.provider.openai import OpenAIProvider

    lines = [
        'data: {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}',
        "data: [DONE]",
    ]

    async def _run():
        config = ProviderConfig(name="t", protocol="openai", model="m",
                                base_url="http://x", api_key="k")
        p = OpenAIProvider(config)
        orig = openai_mod.httpx.AsyncClient
        openai_mod.httpx.AsyncClient = _make_fake_http(lines)
        try:
            usage_ev = None
            async for ev in p.chat_stream([Message(role="user", content="hi")]):
                if ev.kind == "token_usage":
                    usage_ev = ev.usage
            assert usage_ev is not None, "无缓存字段也应照发 token_usage"
            assert "cache_read" not in usage_ev
            assert usage_ev["input_tokens"] == 100
            assert usage_ev["output_tokens"] == 20
        finally:
            openai_mod.httpx.AsyncClient = orig

    asyncio.run(_run())
    print("[PASS] OpenAI 无缓存字段时降级正常")


def test_openai_usage_deepseek_chunk():
    """DeepSeek 风格：usage 与 finish_reason=stop 在同一 chunk（choices 非空）。

    真实 DeepSeek 流式中 usage 不在空 choices chunk，而在 finish=stop 的 chunk 里，
    回归锁定 provider 对两种格式都能提取。
    """
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider import openai as openai_mod
    from mewcode.provider.openai import OpenAIProvider

    lines = [
        'data: {"choices": [{"delta": {"content": "hi"}, "finish_reason": null}]}',
        'data: {"choices": [{"delta": {}, "finish_reason": "stop"}], '
        '"usage": {"prompt_tokens": 396, "completion_tokens": 12, '
        '"prompt_cache_hit_tokens": 384, "prompt_cache_miss_tokens": 12}}',
        "data: [DONE]",
    ]

    async def _run():
        config = ProviderConfig(name="t", protocol="openai", model="m",
                                base_url="http://x", api_key="k")
        p = OpenAIProvider(config)
        orig = openai_mod.httpx.AsyncClient
        openai_mod.httpx.AsyncClient = _make_fake_http(lines)
        try:
            usage_ev = None
            text = []
            async for ev in p.chat_stream([Message(role="user", content="hi")]):
                if ev.kind == "content_delta":
                    text.append(ev.text)
                elif ev.kind == "token_usage":
                    usage_ev = ev.usage
            assert "".join(text) == "hi", "文本增量不应被 usage 分支吞掉"
            assert usage_ev is not None
            assert usage_ev["cache_read"] == 384
            assert usage_ev["cache_write"] == 12
            assert usage_ev["input_tokens"] == 396
        finally:
            openai_mod.httpx.AsyncClient = orig

    asyncio.run(_run())
    print("[PASS] DeepSeek 风格 usage chunk（finish=stop 非空 choices）提取")


# ── Anthropic system 提取 + usage 缓存字段 ────────────────────

def test_anthropic_system_field():
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider.anthropic import AnthropicProvider

    config = ProviderConfig(name="t", protocol="anthropic", model="m",
                            base_url="http://x", api_key="k")
    p = AnthropicProvider(config)
    msgs = [
        Message(role="system", content="稳定系统提示"),
        Message(role="system", content="[环境信息] ..."),
        Message(role="user", content="hello"),
    ]
    api_msgs = p._build_messages(msgs)
    assert all(m["role"] != "system" for m in api_msgs)
    assert api_msgs == [{"role": "user", "content": "hello"}]

    sp = p._build_system_prompt(msgs)
    assert "稳定系统提示" in sp and "[环境信息]" in sp
    print("[PASS] Anthropic system 消息提取到 system 字段，messages 排除 system")


def test_anthropic_usage_cache():
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider import anthropic as anthropic_mod
    from mewcode.provider.anthropic import AnthropicProvider

    lines = [
        "event: message_start",
        'data: {"type": "message_start", "message": {"usage": {"input_tokens": 80, '
        '"output_tokens": 0, "cache_read_input_tokens": 50, "cache_creation_input_tokens": 30}}}',
        "event: message_delta",
        'data: {"type": "message_delta", "usage": {"output_tokens": 10}}',
        "event: message_stop",
        'data: {"type": "message_stop"}',
    ]

    async def _run():
        config = ProviderConfig(name="t", protocol="anthropic", model="m",
                                base_url="http://x", api_key="k")
        p = AnthropicProvider(config)
        orig = anthropic_mod.httpx.AsyncClient
        anthropic_mod.httpx.AsyncClient = _make_fake_http(lines)
        try:
            usage_ev = None
            async for ev in p.chat_stream([Message(role="user", content="hi")]):
                if ev.kind == "token_usage":
                    usage_ev = ev.usage
            assert usage_ev is not None
            assert usage_ev["cache_read"] == 50
            assert usage_ev["cache_write"] == 30
            assert usage_ev["input_tokens"] == 80
            assert usage_ev["output_tokens"] == 10
        finally:
            anthropic_mod.httpx.AsyncClient = orig

    asyncio.run(_run())
    print("[PASS] Anthropic usage 提取缓存命中字段")


# ── 请求消息顺序（CHK37）──────────────────────────────────────

def test_request_message_order():
    """真实请求的消息顺序：稳定提示 → 环境信息 → 对话历史 → 动态指令。"""
    msgs = [
        Message(role="system", content="## 身份\n稳定提示"),
        Message(role="system", content="[环境信息] 工作目录: E:/x"),
        Message(role="user", content="你好"),
    ]
    reg = ToolRegistry()
    ex = AgentExecutor(_DummyProvider(), reg)
    request = ex._assemble_request(msgs, "plan", 1)
    roles = [m.role for m in request]
    assert roles == ["system", "system", "user", "system"], f"实际顺序: {roles}"
    assert request[0].content.startswith("## 身份")
    assert request[1].content.startswith("[环境信息]")
    assert request[-1].content.startswith("[动态指令]")
    print("[PASS] 请求消息顺序：稳定提示 → 环境信息 → 对话 → 动态指令")


class _DummyProvider(Provider):
    @property
    def model(self):
        return "m"

    @property
    def protocol(self):
        return "openai"

    async def chat_stream(self, messages, tools=None):
        yield StreamEvent(kind="done", stop_reason="done")


# ── format_usage 三态 ─────────────────────────────────────────

def test_format_usage():
    from mewcode.tui.widgets.messages import format_usage

    assert format_usage(None) is None
    assert format_usage({}) is None

    t1 = format_usage({"input_tokens": 100, "output_tokens": 20})
    assert "100" in t1 and "20" in t1 and "缓存命中" not in t1

    t2 = format_usage({
        "input_tokens": 100, "output_tokens": 20,
        "cache_read": 60, "cache_write": 40,
    })
    assert "缓存命中 60 / 写入 40" in t2
    print("[PASS] format_usage 三态")


# ── 入口 ──────────────────────────────────────────────────────

def main():
    test_builder_order_and_separation()
    test_builder_stable_across_calls()
    test_env_message_content()
    test_directive_frequency()
    test_executor_attaches_directive()
    test_openai_usage_cache()
    test_openai_usage_no_cache_degrade()
    test_openai_usage_deepseek_chunk()
    test_anthropic_system_field()
    test_anthropic_usage_cache()
    test_request_message_order()
    test_format_usage()
    print()
    print("=== v0.4 结构化系统提示全部测试通过 ===")


if __name__ == "__main__":
    main()

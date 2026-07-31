"""v0.3 Agent Loop 单元测试。

覆盖：StreamCollector 双路收集、ToolScheduler 分批调度、
AgentExecutor 五种停止条件、ToolRegistry mode 过滤。

测试函数用同步 def 包 asyncio.run，既能 `python -m pytest tests/test_agent.py`，
也能 `python tests/test_agent.py` 独立运行。
"""

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mewcode.agent import AgentExecutor, StreamCollector, schedule
from mewcode.provider.base import Message, Provider, StreamEvent
from mewcode.tools import ToolRegistry
from mewcode.tools.base import Tool, ToolCall, ToolResult


# ── 测试用 mock 组件 ──────────────────────────────────────────

class MockRead(Tool):
    name = "mock_read"

    async def execute(self, params: dict) -> ToolResult:
        return ToolResult(True, f"read:{params.get('x')}")


class MockProvider(Provider):
    """mock provider：按脚本控制每轮返回什么。"""

    def __init__(self, rounds: list[list[StreamEvent]]) -> None:
        self._rounds = list(rounds)

    @property
    def model(self) -> str:
        return "mock"

    @property
    def protocol(self) -> str:
        return "openai"

    async def chat_stream(self, messages, tools=None):
        if self._rounds:
            for ev in self._rounds.pop(0):
                yield ev


def make_done(text: str = "") -> StreamEvent:
    return StreamEvent(kind="done", text=text)


def make_tool_call(name: str, args: dict | None = None) -> StreamEvent:
    return StreamEvent(
        kind="done",
        tool_calls=[ToolCall(id=f"t_{name}", name=name, arguments=args or {})],
    )


async def collect(ex: AgentExecutor, msgs: list[Message]) -> list[StreamEvent]:
    out = []
    async for e in ex.run(msgs, mode="do"):
        out.append(e)
    return out


# ── StreamCollector ───────────────────────────────────────────

def test_collector_accumulates_and_passes_through():
    async def _run():
        async def gen():
            yield StreamEvent(kind="progress", round=1, max_rounds=10)
            yield StreamEvent(kind="content_delta", text="你")
            yield StreamEvent(kind="content_delta", text="好")
            yield StreamEvent(kind="token_usage", usage={"input_tokens": 5, "output_tokens": 2})
            yield StreamEvent(kind="done", stop_reason="done")

        c = StreamCollector(gen())
        events = [e async for e in c]
        assert events[0].kind == "progress"          # 透传
        assert c.result.content == "你好"             # 累积正文
        assert c.result.usage == {"input_tokens": 5, "output_tokens": 2}
        assert c.result.tool_calls is None

    asyncio.run(_run())
    print("[PASS] collector 累积 + 透传")


def test_collector_captures_tool_calls():
    async def _run():
        tc = ToolCall(id="t1", name="mock_read", arguments={"x": 1})
        async def gen():
            yield StreamEvent(kind="done", tool_calls=[tc])

        c = StreamCollector(gen())
        [e async for e in c]
        assert c.result.tool_calls == [tc]

    asyncio.run(_run())
    print("[PASS] collector 捕获 tool_calls")


# ── ToolScheduler ─────────────────────────────────────────────

def test_scheduler_read_only_concurrent():
    async def _run():
        class SlowRead(Tool):
            name = "slow_read"

            async def execute(self, params):
                await asyncio.sleep(0.2)
                return ToolResult(True, f"read:{params['x']}")

        reg = ToolRegistry()
        reg.register(SlowRead())
        calls = [ToolCall(id=str(i), name="slow_read", arguments={"x": i}) for i in range(3)]
        t0 = time.monotonic()
        res = await schedule(calls, reg)
        dt = time.monotonic() - t0
        assert dt < 0.5, f"并发未生效: {dt:.2f}s"     # 并发：总耗时≈单个
        assert [r.content for r in res] == ["read:0", "read:1", "read:2"]

    asyncio.run(_run())
    print("[PASS] scheduler 只读并发")


def test_scheduler_side_effect_serial_and_order():
    async def _run():
        order = []

        class SeqWrite(Tool):
            name = "seq_write"
            side_effect = True

            async def execute(self, params):
                order.append(params["x"])
                await asyncio.sleep(0.02)
                return ToolResult(True, f"w{params['x']}")

        reg = ToolRegistry()
        reg.register(SeqWrite())
        calls = [ToolCall(id=str(i), name="seq_write", arguments={"x": i}) for i in range(3)]
        res = await schedule(calls, reg)
        assert order == [0, 1, 2], "副作用工具必须串行"
        assert [r.content for r in res] == ["w0", "w1", "w2"]

    asyncio.run(_run())
    print("[PASS] scheduler 副作用串行 + 结果按原序")


def test_scheduler_unknown_tool():
    async def _run():
        reg = ToolRegistry()
        reg.register(MockRead())
        res = await schedule([ToolCall(id="u", name="ghost", arguments={})], reg)
        assert res[0].success is False
        assert "ghost" in res[0].error

    asyncio.run(_run())
    print("[PASS] scheduler 未知工具返回结构化错误")


# ── AgentExecutor 停止条件 ────────────────────────────────────

def test_executor_done():
    async def _run():
        reg = ToolRegistry()
        reg.register(MockRead())
        ex = AgentExecutor(MockProvider([
            [StreamEvent(kind="content_delta", text="完成"), make_done()],
        ]), reg)
        evs = await collect(ex, [Message(role="user", content="hi")])
        assert evs[0].kind == "progress"
        assert evs[-1].kind == "done" and evs[-1].stop_reason == "done"

    asyncio.run(_run())
    print("[PASS] executor stop_reason=done")


def test_executor_auto_loop_then_done():
    async def _run():
        reg = ToolRegistry()
        reg.register(MockRead())
        ex = AgentExecutor(MockProvider([
            [make_tool_call("mock_read", {"x": 1})],          # 第1轮：调工具
            [StreamEvent(kind="content_delta", text="完成"), make_done()],  # 第2轮：纯文本
        ]), reg)
        msgs = [Message(role="user", content="读文件")]
        evs = await collect(ex, msgs)
        assert evs[-1].stop_reason == "done"
        roles = [m.role for m in msgs]
        assert roles == ["user", "assistant", "tool", "assistant"]
        assert msgs[2].content == "read:1"

    asyncio.run(_run())
    print("[PASS] executor 自主循环 → done")


def test_executor_max_rounds():
    async def _run():
        reg = ToolRegistry()
        reg.register(MockRead())
        # 每轮都调工具 → 达上限
        ex = AgentExecutor(
            MockProvider([[make_tool_call("mock_read")] for _ in range(20)]),
            reg, max_rounds=2,
        )
        evs = await collect(ex, [])
        assert evs[-1].stop_reason == "max_rounds"
        assert sum(1 for e in evs if e.kind == "progress") == 2

    asyncio.run(_run())
    print("[PASS] executor stop_reason=max_rounds")


def test_executor_unknown_tool():
    async def _run():
        reg = ToolRegistry()
        reg.register(MockRead())
        ex = AgentExecutor(
            MockProvider([[make_tool_call("ghost")] for _ in range(5)]),
            reg, max_rounds=10, unknown_tool_limit=3,
        )
        evs = await collect(ex, [])
        assert evs[-1].stop_reason == "unknown_tool"
        assert sum(1 for e in evs if e.kind == "progress") == 3  # 第3轮即停

    asyncio.run(_run())
    print("[PASS] executor stop_reason=unknown_tool")


def test_executor_error():
    async def _run():
        reg = ToolRegistry()
        reg.register(MockRead())
        ex = AgentExecutor(MockProvider([
            [StreamEvent(kind="error", text="API 挂了")],
        ]), reg)
        evs = await collect(ex, [])
        assert any(e.kind == "error" for e in evs)
        assert evs[-1].stop_reason == "error"

    asyncio.run(_run())
    print("[PASS] executor stop_reason=error")


def test_executor_cancelled():
    async def _run():
        class SlowProvider(Provider):
            @property
            def model(self):
                return "m"

            @property
            def protocol(self):
                return "openai"

            async def chat_stream(self, messages, tools=None):
                yield StreamEvent(kind="content_delta", text="正在")
                await asyncio.sleep(10)
                yield StreamEvent(kind="done", text="")

        reg = ToolRegistry()
        reg.register(MockRead())
        ex = AgentExecutor(SlowProvider(), reg)
        msgs = [Message(role="user", content="hi")]
        q = asyncio.Queue()

        async def drain():
            async for e in ex.run(msgs, mode="do"):
                await q.put(e)

        task = asyncio.ensure_future(drain())
        e1 = await asyncio.wait_for(q.get(), timeout=2)   # progress
        e2 = await asyncio.wait_for(q.get(), timeout=2)   # content_delta
        assert e1.kind == "progress" and e2.text == "正在"
        task.cancel()
        done_ev = None
        while True:
            e = await asyncio.wait_for(q.get(), timeout=2)
            if e.kind == "done":
                done_ev = e
                break
        assert done_ev.stop_reason == "cancelled"
        assert any("[已中断]" in (m.content or "") for m in msgs)

    asyncio.run(_run())
    print("[PASS] executor stop_reason=cancelled")


# ── ToolRegistry mode 过滤 ────────────────────────────────────

def test_registry_mode_filter():
    class ReadOnly(Tool):
        name = "ro"
        side_effect = False

        async def execute(self, params):
            return ToolResult(True, "ro")

    class Write(Tool):
        name = "wr"
        side_effect = True

        async def execute(self, params):
            return ToolResult(True, "wr")

    reg = ToolRegistry()
    reg.register(ReadOnly())
    reg.register(Write())
    plan_openai = [t["function"]["name"] for t in reg.to_openai_schema(mode="plan")]
    assert plan_openai == ["ro"]
    assert len(reg.to_openai_schema(mode="do")) == 2
    plan_anthropic = [t["name"] for t in reg.to_anthropic_schema(mode="plan")]
    assert plan_anthropic == ["ro"]
    print("[PASS] registry mode 过滤")


# ── 入口 ──────────────────────────────────────────────────────

def main():
    test_collector_accumulates_and_passes_through()
    test_collector_captures_tool_calls()
    test_scheduler_read_only_concurrent()
    test_scheduler_side_effect_serial_and_order()
    test_scheduler_unknown_tool()
    test_executor_done()
    test_executor_auto_loop_then_done()
    test_executor_max_rounds()
    test_executor_unknown_tool()
    test_executor_error()
    test_executor_cancelled()
    test_registry_mode_filter()
    print()
    print("=== Agent Loop 全部测试通过 ===")


if __name__ == "__main__":
    main()

"""MewCode 工具系统端到端测试（CHK30-32）。

直接驱动 ChatAgent + 真实 DeepSeek API，验证工具调用闭环。
无需 TUI，输出所有 StreamEvent 到控制台。
"""
import asyncio
import io
import sys
import os
from pathlib import Path

# Windows: 强制 UTF-8 输出
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mewcode.chat import ChatAgent
from mewcode.config.loader import load_config
from mewcode.provider import StreamEvent
from mewcode.tools import ToolRegistry, get_all_tools


def print_event(event: StreamEvent) -> None:
    """格式化输出 StreamEvent。"""
    if event.kind == "content_delta":
        print(event.text, end="", flush=True)
    elif event.kind == "thinking_delta":
        print(f"\n[思考] {event.text}", flush=True)
    elif event.kind == "tool_call_delta":
        if event.text:
            print(f"\n  {event.text}", flush=True)
    elif event.kind == "done":
        print("\n--- [done] ---", flush=True)
    elif event.kind == "error":
        print(f"\n[错误] {event.text}", flush=True)


async def run_test(label: str, user_input: str) -> None:
    """运行一次端到端测试。"""
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"  用户输入: {user_input}")
    print(f"{'='*60}\n")

    config = load_config("./mewcode.yaml")
    registry = ToolRegistry()
    for tool in get_all_tools():
        registry.register(tool)

    agent = ChatAgent(config, registry)

    try:
        async for event in agent.send(user_input):
            print_event(event)
    except Exception as e:
        print(f"\n[异常] {type(e).__name__}: {e}")

    print(f"\n消息历史: {len(agent.messages)} 条")
    for i, m in enumerate(agent.messages):
        tc_info = ""
        if m.tool_calls:
            tc_info = f", tool_calls={len(m.tool_calls)}"
        if m.role == "tool":
            tc_info = f", tool_call_id={m.tool_call_id}"
        content_preview = (m.content or "")[:80]
        print(f"  [{i}] {m.role}{tc_info}: {content_preview}...")


async def main():
    print("╔══════════════════════════════════════════════╗")
    print("║   MewCode 工具系统端到端测试                ║")
    print("╚══════════════════════════════════════════════╝")
    print(f"\nProvider: {load_config('./mewcode.yaml').default}")

    # ── CHK30: 读文件 ──
    await run_test("CHK30: 读文件", "读取 mewcode.yaml 的内容，告诉我 default 是什么")

    # ── CHK31: 多轮工具调用 ──
    await run_test(
        "CHK31: 多轮工具调用",
        "在 mewcode/tools/tools/ 目录下找包含 'import os' 的文件，列出文件名"
    )

    # ── CHK32: 错误恢复 ──
    await run_test("CHK32: 错误恢复", "读取不存在的文件 abc123xyz.md")

    print("\n" + "=" * 60)
    print("  端到端测试完成")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())

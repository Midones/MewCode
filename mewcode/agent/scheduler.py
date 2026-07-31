"""工具调度器：多工具分批并发执行。

按工具的 side_effect 属性拆分：
无副作用工具（只读）并发执行，有副作用工具串行执行。
所有结果按原始调用顺序返回，保证与 tool_call_id 对应。
"""

import asyncio

from mewcode.tools.base import Tool, ToolCall, ToolResult
from mewcode.tools.registry import ToolRegistry


async def _run_one(call: ToolCall, tool: Tool) -> ToolResult:
    """执行单个工具调用，带超时保护（沿用 v0.2 逻辑）。"""
    try:
        return await asyncio.wait_for(
            tool.execute(call.arguments),
            timeout=tool.timeout,
        )
    except asyncio.TimeoutError:
        return ToolResult(
            success=False,
            content=f"工具执行超时 ({tool.timeout}秒)",
            error=f"工具 '{call.name}' 执行超时 ({tool.timeout}秒)",
        )
    except Exception as e:
        return ToolResult(
            success=False,
            content=f"工具执行异常: {e}",
            error=f"工具 '{call.name}' 执行异常: {type(e).__name__}: {e}",
        )


async def schedule(calls: list[ToolCall], registry: ToolRegistry) -> list[ToolResult]:
    """分批调度工具调用。

    - 未知工具：立即返回失败结果，不并发不串行
    - 无副作用工具（side_effect=False）：并发执行
    - 有副作用工具（side_effect=True）：串行执行
    - 结果按原始 calls 顺序返回

    Args:
        calls: 模型请求的工具调用列表
        registry: 工具注册中心

    Returns:
        list[ToolResult]: 与 calls 一一对应的执行结果
    """
    unknown: list[tuple[int, str]] = []
    read_only: list[tuple[int, Tool]] = []
    side_effect: list[tuple[int, Tool]] = []

    for i, call in enumerate(calls):
        tool = registry.get(call.name)
        if tool is None:
            unknown.append((i, call.name))
        elif tool.side_effect:
            side_effect.append((i, tool))
        else:
            read_only.append((i, tool))

    results: dict[int, ToolResult] = {}

    # 未知工具 → 立即失败
    for i, name in unknown:
        results[i] = ToolResult(
            success=False,
            content=f"未知工具: {name}",
            error=f"未找到工具 '{name}'",
        )

    # 只读批：并发执行
    if read_only:
        read_results = await asyncio.gather(
            *[_run_one(calls[i], tool) for i, tool in read_only]
        )
        for (i, _tool), result in zip(read_only, read_results):
            results[i] = result

    # 副作用批：串行执行
    for i, tool in side_effect:
        results[i] = await _run_one(calls[i], tool)

    # 按原始顺序重排
    return [results[i] for i in range(len(calls))]

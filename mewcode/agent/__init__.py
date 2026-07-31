"""MewCode Agent 循环子系统。

- AgentExecutor：ReAct 自主循环引擎（循环、停止条件、进度）
- StreamCollector：双路流式收集器（实时透传 + 完整累积）
- schedule：多工具分批并发调度（只读并发、副作用串行）
- RoundResult：一轮 LLM 流式响应的完整结果
"""

from mewcode.agent.collector import RoundResult, StreamCollector
from mewcode.agent.executor import AgentExecutor
from mewcode.agent.scheduler import schedule

__all__ = ["AgentExecutor", "StreamCollector", "schedule", "RoundResult"]

"""会话管理：持有 Provider、消息历史、工具系统和模式。

自主循环逻辑委托给 AgentExecutor，本模块只做会话状态管理。
"""

import asyncio
import os
import platform
from collections.abc import AsyncIterator

from mewcode.agent import AgentExecutor
from mewcode.config.schema import AppConfig
from mewcode.prompt.builder import SystemPromptBuilder
from mewcode.prompt.injection import build_env_message
from mewcode.prompt.modules import MODULES
from mewcode.provider import Message, Provider, StreamEvent, create_provider
from mewcode.tools.registry import ToolRegistry


class ChatAgent:
    """对话管理者，TUI 通过它跟 LLM 交互。

    会话状态：消息历史、当前 provider、模式（plan/do）。
    自主循环（ReAct）委托给 AgentExecutor。
    """

    MODE_DO = "do"
    MODE_PLAN = "plan"

    def __init__(self, config: AppConfig, registry: ToolRegistry) -> None:
        """按 default 字段创建 Provider 与 AgentExecutor。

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
        # 预置系统提示头部：稳定系统提示 + 环境信息（均为 system 消息，会话内字节不变）
        builder = SystemPromptBuilder()
        for m in MODULES:
            builder.add_module(m["name"], m["content"])
        self._messages: list[Message] = [
            Message(role="system", content=builder.build()),
            build_env_message(
                cwd=os.getcwd(),
                platform=platform.system(),
                model=f"{provider_config.name}/{self._provider.model}",
            ),
        ]
        self._mode = self.MODE_DO
        self._executor = AgentExecutor(self._provider, registry)
        self._task: asyncio.Task | None = None

    @property
    def current_model(self) -> str:
        """当前使用的 provider 名称（给 TUI Header 用）。"""
        return self._provider_name

    @property
    def messages(self) -> list[Message]:
        """当前对话历史（只读）。"""
        return list(self._messages)

    @property
    def mode(self) -> str:
        """当前模式："do"（执行）或 "plan"（计划）。"""
        return self._mode

    def set_mode(self, mode: str) -> None:
        """切换模式（plan/do）。

        plan 模式只放开只读工具，do 模式放开全部工具。
        """
        if mode not in (self.MODE_DO, self.MODE_PLAN):
            raise ValueError(f"未知模式: {mode}")
        self._mode = mode

    async def send(self, user_input: str) -> AsyncIterator[StreamEvent]:
        """发送用户消息，驱动自主循环，流式产出事件。

        流程：
        1. 将用户输入追加到消息历史
        2. 在独立任务中运行 executor.run（支持从中断）
        3. 把事件经队列转发给调用方

        Args:
            user_input: 用户输入

        Yields:
            StreamEvent: 文本/思考/工具/进度/用量/结束等事件
        """
        self._messages.append(Message(role="user", content=user_input))

        queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
        self._task = asyncio.ensure_future(self._run_loop(queue))

        try:
            while True:
                event = await queue.get()
                if event is None:
                    return
                yield event
        except asyncio.CancelledError:
            self._task.cancel()
            raise

    async def _run_loop(self, queue: asyncio.Queue) -> None:
        """在独立任务中消费 executor 事件流，转发到队列。"""
        try:
            async for event in self._executor.run(self._messages, self._mode):
                await queue.put(event)
        except asyncio.CancelledError:
            pass  # 中断由 executor 内处理并产出 done(cancelled)
        finally:
            await queue.put(None)

    def interrupt(self) -> None:
        """中断当前正在进行的生成。

        同时设置 executor 取消标志（兜底）与取消运行任务（真正中断流）。
        """
        self._executor.cancel()
        if self._task and not self._task.done():
            self._task.cancel()

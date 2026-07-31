"""工具系统基类：Tool ABC、ToolResult、ToolCall。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ToolResult:
    """工具执行结果。

    Attributes:
        success: 是否执行成功
        content: 成功时的输出内容，或失败时的错误描述
        error: 失败时的错误类型/详情（成功时为 None）
    """

    success: bool
    content: str
    error: str | None = None


@dataclass
class ToolCall:
    """从模型流式响应中解析出的工具调用请求。

    Attributes:
        id: 调用 ID（由 API 分配，如 OpenAI 的 tool_call_id）
        name: 工具名
        arguments: 解析好的参数字典
    """

    id: str
    name: str
    arguments: dict


class Tool(ABC):
    """工具抽象基类。

    所有工具需继承此类，提供元信息并实现 execute 方法。
    新增工具只需：定义子类 → 向 ToolRegistry 注册。

    Attributes:
        name: 工具名（class-attr），如 "read_file"
        description: 自然语言描述（class-attr），告诉模型何时使用
        parameters: JSON Schema 参数定义（class-attr）
        side_effect: 是否有副作用（class-attr，默认 False）。
            决定并发调度（False 可并发执行）与 plan 模式可用性（False 可用）。
    """

    name: str = ""
    description: str = ""
    parameters: dict = {}
    side_effect: bool = False

    @abstractmethod
    async def execute(self, params: dict) -> ToolResult:
        """执行工具。

        Args:
            params: 从模型 tool_call arguments 解析出的参数字典

        Returns:
            ToolResult: 结构化执行结果
        """
        ...

    @property
    def timeout(self) -> float:
        """工具执行超时时间（秒），可被子类覆盖。

        文件 I/O 工具默认 120 秒，命令执行默认 60 秒。
        """
        return 120.0

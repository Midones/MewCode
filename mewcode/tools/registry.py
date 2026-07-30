"""工具注册中心：集中登记、查找工具，导出 API 工具定义。"""

from mewcode.tools.base import Tool


class ToolRegistry:
    """工具注册中心。

    在 main.py 启动时注册所有工具，按名查找，支持导出
    OpenAI 和 Anthropic 两种协议的工具定义格式。
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """登记一个工具。按 tool.name 作为 key。"""
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        """按名查找工具，不存在返回 None。"""
        return self._tools.get(name)

    def list_all(self) -> list[Tool]:
        """返回所有已注册的工具列表。"""
        return list(self._tools.values())

    def to_openai_schema(self) -> list[dict]:
        """导出为 OpenAI tools 格式。

        Returns:
            list[dict]: 每项格式为:
                {"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}
        """
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in self.list_all()
        ]

    def to_anthropic_schema(self) -> list[dict]:
        """导出为 Anthropic tools 格式。

        Returns:
            list[dict]: 每项格式为:
                {"name": ..., "description": ..., "input_schema": ...}
        """
        return [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.parameters,
            }
            for t in self.list_all()
        ]

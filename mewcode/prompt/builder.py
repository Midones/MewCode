"""SystemPromptBuilder：按优先级拼装结构化系统提示。

模块以「## 标题 + 内容」形式渲染，模块间空行分隔。
内容全部来自静态常量（见 modules.py），保证跨调用字节一致。
"""

from dataclasses import dataclass, field


@dataclass
class _Module:
    """一个系统提示模块。"""

    name: str
    content: str


class SystemPromptBuilder:
    """按添加顺序拼装模块，产出完整稳定系统提示。

    用法：
        builder = SystemPromptBuilder()
        builder.add_module("身份", "你是 MewCode...")
        text = builder.build()
    """

    def __init__(self) -> None:
        self._modules: list[_Module] = []

    def add_module(self, name: str, content: str) -> None:
        """追加一个模块（调用顺序即优先级顺序）。"""
        self._modules.append(_Module(name=name, content=content))

    def build(self) -> str:
        """按模块顺序拼装，每个模块渲染为 '## {name}\\n{content}'，模块间空行分隔。

        Returns:
            完整稳定系统提示文本
        """
        return "\n\n".join(
            f"## {m.name}\n{m.content}" for m in self._modules
        )

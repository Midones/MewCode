"""输入框 widget：用户文本输入，支持提交和禁用。"""

from textual.widgets import Input


class ChatInput(Input):
    """对话输入框。"""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("placeholder", "▸ 输入消息，Enter 发送...")
        super().__init__(**kwargs)

    def disable(self) -> "ChatInput":
        """禁用输入（生成回复中）。"""
        self.disabled = True
        return self

    def enable(self) -> "ChatInput":
        """启用输入。"""
        self.disabled = False
        return self

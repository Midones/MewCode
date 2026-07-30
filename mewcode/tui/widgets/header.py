"""顶部栏：显示 MewCode 标题和当前模型名。"""

from textual.widgets import Static


class Header(Static):
    """顶部状态栏 widget。"""

    def __init__(self, model_name: str = "", **kwargs) -> None:
        kwargs.setdefault("content", "")
        super().__init__(**kwargs)
        self._model_name = model_name
        self._refresh()

    def _refresh(self) -> None:
        """更新显示文本。"""
        self.update(
            f" 🐱 MewCode v0.1  |  模型: {self._model_name}  |  /exit 退出"
        )

    def update_model(self, name: str) -> None:
        """更新模型名显示。"""
        self._model_name = name
        self._refresh()

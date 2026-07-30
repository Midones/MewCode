"""底部栏：快捷键提示 + 动态状态。"""

from textual.widgets import Static


class Footer(Static):
    """底部状态栏，支持动态更新。"""

    _DEFAULT = "Ctrl+C 中断  |  /exit 退出  |  PgUp/PgDn 翻页  |  Ctrl+↑↓ 滚动  |  Home/End 首尾"

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("content", self._DEFAULT)
        super().__init__(**kwargs)

    def set_status(self, text: str) -> None:
        """更新状态文字，传空字符串恢复默认。"""
        self.update(text if text else self._DEFAULT)

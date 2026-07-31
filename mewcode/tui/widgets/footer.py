"""底部栏：快捷键提示 + 动态状态 + 模式显示。"""

from textual.widgets import Static


class Footer(Static):
    """底部状态栏，支持动态状态与模式（plan/do）显示。"""

    _DEFAULT = "Ctrl+C 中断  |  /exit 退出  |  PgUp/PgDn 翻页  |  Ctrl+↑↓ 滚动  |  Home/End 首尾"
    _PLAN = "📋 计划模式（只读工具）  |  /do 切换到执行模式"

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("content", self._DEFAULT)
        super().__init__(**kwargs)
        self._mode = "do"
        self._status = ""

    def set_status(self, text: str) -> None:
        """更新状态文字，传空字符串恢复模式默认提示。"""
        self._status = text
        self.update(self._build_content())

    def update_mode(self, mode: str) -> None:
        """更新模式（do/plan），显示对应提示。"""
        self._mode = mode
        self.update(self._build_content())

    def _build_content(self) -> str:
        """组合当前状态与模式提示。

        注意：不能命名为 _compose —— Textual 的 Widget 基类已有该内部方法。
        """
        base = self._PLAN if self._mode == "plan" else self._DEFAULT
        if self._status:
            return f"{self._status}  |  {base}"
        return base

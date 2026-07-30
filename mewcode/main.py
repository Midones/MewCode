"""MewCode 入口：加载配置 → 注册工具 → 创建 Agent → 启动 TUI。"""

import sys

from mewcode.chat import ChatAgent
from mewcode.config import load_config
from mewcode.tools import ToolRegistry, get_all_tools
from mewcode.tui.app import MewCodeApp


def main() -> None:
    """启动 MewCode。"""
    try:
        config = load_config("./mewcode.yaml")
    except FileNotFoundError:
        print("错误: 找不到配置文件 ./mewcode.yaml")
        print("请在项目根目录创建 mewcode.yaml，参考 docs/ 目录下的文档。")
        sys.exit(1)
    except ValueError as e:
        print(f"错误: 配置文件格式有误 — {e}")
        sys.exit(1)

    # 创建工具注册中心，登记六个核心工具
    registry = ToolRegistry()
    for tool in get_all_tools():
        registry.register(tool)

    agent = ChatAgent(config, registry)
    app = MewCodeApp(agent)

    # 绑定 Ctrl+C 到中断操作
    app.bind("ctrl+c", "interrupt")

    app.run()


if __name__ == "__main__":
    main()

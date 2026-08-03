"""search_files 工具：按 glob 模式匹配文件路径。"""

import glob
import os

from mewcode.tools.base import Tool, ToolResult


class SearchFiles(Tool):
    name = "search_files"
    description = (
        "按 glob 模式搜索文件。支持递归匹配（** 匹配多级目录）。"
        "返回匹配的文件路径列表。本工具是搜索文件的专用工具。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "glob 模式，如 '**/*.py' 或 'src/**/*.{ts,tsx}'",
            },
            "path": {
                "type": "string",
                "description": "搜索起始目录（默认为当前工作目录）",
            },
        },
        "required": ["pattern"],
    }

    async def execute(self, params: dict) -> ToolResult:
        pattern = params["pattern"]
        base_path = params.get("path", os.getcwd())

        if not os.path.isabs(base_path):
            base_path = os.path.join(os.getcwd(), base_path)

        # 构建完整的 glob 模式
        full_pattern = os.path.join(base_path, pattern)

        try:
            matches = glob.glob(full_pattern, recursive=True)
        except Exception as e:
            return ToolResult(
                success=False,
                content="",
                error=f"glob 搜索失败: {e}",
            )

        if not matches:
            return ToolResult(
                success=True,
                content=f"未找到匹配 '{pattern}' 的文件",
            )

        # 每行一个路径，排序
        matches.sort()
        return ToolResult(
            success=True,
            content="\n".join(matches),
        )


search_files_tool = SearchFiles()

"""search_content 工具：用正则表达式搜索文件内容。"""

import os
import re

from mewcode.tools.base import Tool, ToolResult

# 纯文本扩展名，避免搜索二进制文件
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".cpp",
    ".h", ".hpp", ".rb", ".php", ".swift", ".kt", ".scala", ".cs", ".sh",
    ".bash", ".zsh", ".fish", ".yaml", ".yml", ".toml", ".json", ".xml",
    ".html", ".css", ".scss", ".less", ".md", ".txt", ".csv", ".sql", ".r",
    ".lua", ".vim", ".el", ".ex", ".exs", ".erl", ".hrl", ".hs", ".ml",
    ".cfg", ".ini", ".conf", ".env", ".gitignore", ".dockerignore",
    ".makefile", ".mk", ".cmake", ".proto", ".graphql",
}


class SearchContent(Tool):
    name = "search_content"
    description = (
        "用正则表达式搜索文件内容。逐行匹配，返回 文件路径:行号:内容。"
        "会自动跳过二进制文件。本工具是搜索文件内容的专用工具。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": r"正则表达式模式，如 'class\s+\w+' 或 'TODO'",
            },
            "path": {
                "type": "string",
                "description": "搜索起始目录（默认为当前工作目录）",
            },
        },
        "required": ["pattern"],
    }

    MAX_RESULTS = 1000

    async def execute(self, params: dict) -> ToolResult:
        pattern_str = params["pattern"]
        base_path = params.get("path", os.getcwd())

        if not os.path.isabs(base_path):
            base_path = os.path.join(os.getcwd(), base_path)

        # 编译正则
        try:
            regex = re.compile(pattern_str)
        except re.error as e:
            return ToolResult(
                success=False,
                content="",
                error=f"正则表达式无效: {e}",
            )

        results = []
        try:
            for root, dirs, files in os.walk(base_path):
                # 跳过隐藏目录
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".git", "venv", ".venv", "dist", "build", ".mypy_cache", ".pytest_cache")]

                for filename in files:
                    ext = os.path.splitext(filename)[1].lower()
                    if ext not in TEXT_EXTENSIONS:
                        continue

                    filepath = os.path.join(root, filename)
                    try:
                        with open(filepath, encoding="utf-8", errors="replace") as f:
                            for lineno, line in enumerate(f, 1):
                                if regex.search(line):
                                    results.append(f"{filepath}:{lineno}:{line.rstrip()}")
                                    if len(results) >= self.MAX_RESULTS:
                                        results.append(f"... [已达到最大结果数 {self.MAX_RESULTS}，搜索已截断]")
                                        # 跳出所有循环
                                        raise StopIteration()
                    except (OSError, UnicodeDecodeError):
                        continue
        except StopIteration:
            pass

        if not results:
            return ToolResult(
                success=True,
                content=f"未找到匹配 '{pattern_str}' 的内容",
            )

        return ToolResult(
            success=True,
            content="\n".join(results),
        )


search_content_tool = SearchContent()

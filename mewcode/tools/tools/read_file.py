"""read_file 工具：读取文件内容，支持偏移和行数限制。"""

import os

from mewcode.prompt.modules import RULE_PREFER_DEDICATED_TOOLS
from mewcode.tools.base import Tool, ToolResult


class ReadFile(Tool):
    name = "read_file"
    description = (
        "读取指定文件的内容。支持通过 offset 和 limit 参数（尤其适合处理长文件），"
        "但建议一次性读取整个文件，不要分批读取。"
        f"{RULE_PREFER_DEDICATED_TOOLS}"
    )
    parameters = {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "要读取的文件路径（相对于工作目录）",
            },
            "offset": {
                "type": "integer",
                "description": "起始行号（0-based），默认 0",
                "default": 0,
            },
            "limit": {
                "type": "integer",
                "description": "最大读取行数，默认 2000",
                "default": 2000,
            },
        },
        "required": ["file_path"],
    }

    async def execute(self, params: dict) -> ToolResult:
        file_path = params["file_path"]
        offset = params.get("offset", 0)
        limit = params.get("limit", 2000)

        # 解析路径
        if not os.path.isabs(file_path):
            file_path = os.path.join(os.getcwd(), file_path)

        try:
            with open(file_path, encoding="utf-8") as f:
                lines = f.readlines()
        except FileNotFoundError:
            return ToolResult(
                success=False,
                content="",
                error=f"文件不存在: {file_path}",
            )
        except PermissionError:
            return ToolResult(
                success=False,
                content="",
                error=f"没有权限读取文件: {file_path}",
            )
        except UnicodeDecodeError:
            return ToolResult(
                success=False,
                content="",
                error=f"文件不是 UTF-8 文本，无法读取: {file_path}",
            )
        except OSError as e:
            return ToolResult(
                success=False,
                content="",
                error=f"读取文件失败: {e}",
            )

        total_lines = len(lines)
        # 带行号的输出，同时截取范围
        selected = lines[offset : offset + limit]
        numbered = []
        for i, line in enumerate(selected):
            numbered.append(f"{offset + i + 1:6}\t{line.rstrip()}")

        result_text = "\n".join(numbered)

        # 截断提示
        if total_lines > offset + limit:
            result_text += f"\n\n... [{total_lines - offset - limit} 行已截断]"
        if offset > 0:
            result_text = f"... [跳过 {offset} 行]\n{result_text}"

        return ToolResult(success=True, content=result_text)


read_file_tool = ReadFile()

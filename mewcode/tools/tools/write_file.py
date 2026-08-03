"""write_file 工具：创建或覆盖文件。"""

import os

from mewcode.prompt.modules import RULE_READ_BEFORE_EDIT
from mewcode.tools.base import Tool, ToolResult


class WriteFile(Tool):
    name = "write_file"
    description = f"创建新文件或覆盖已有文件的内容。{RULE_READ_BEFORE_EDIT}"
    side_effect = True
    parameters = {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "文件路径（相对于工作目录）",
            },
            "content": {
                "type": "string",
                "description": "要写入的完整文件内容",
            },
        },
        "required": ["file_path", "content"],
    }

    async def execute(self, params: dict) -> ToolResult:
        file_path = params["file_path"]
        content = params["content"]

        if not os.path.isabs(file_path):
            file_path = os.path.join(os.getcwd(), file_path)

        try:
            # 确保父目录存在
            parent = os.path.dirname(file_path)
            if parent:
                os.makedirs(parent, exist_ok=True)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)

            return ToolResult(
                success=True,
                content=f"文件已写入: {file_path}",
            )
        except OSError as e:
            return ToolResult(
                success=False,
                content="",
                error=f"写入文件失败: {e}",
            )


write_file_tool = WriteFile()

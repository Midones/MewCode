"""edit_file 工具：用原文唯一匹配替换的方式修改文件。"""

import os

from mewcode.prompt.modules import RULE_READ_BEFORE_EDIT
from mewcode.tools.base import Tool, ToolResult


class EditFile(Tool):
    name = "edit_file"
    description = (
        "用精确匹配替换的方式修改文件内容。"
        "old_string 必须与文件中的原文完全一致（包括缩进、空行等），"
        "且只能匹配到一处，否则报错。"
        f"{RULE_READ_BEFORE_EDIT}"
    )
    side_effect = True
    parameters = {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "要修改的文件路径（相对于工作目录）",
            },
            "old_string": {
                "type": "string",
                "description": "要被替换的原始文本，必须精确匹配",
            },
            "new_string": {
                "type": "string",
                "description": "替换后的新文本",
            },
        },
        "required": ["file_path", "old_string", "new_string"],
    }

    async def execute(self, params: dict) -> ToolResult:
        file_path = params["file_path"]
        old_string = params["old_string"]
        new_string = params["new_string"]

        if not os.path.isabs(file_path):
            file_path = os.path.join(os.getcwd(), file_path)

        # 读取文件
        try:
            with open(file_path, encoding="utf-8") as f:
                original = f.read()
        except FileNotFoundError:
            return ToolResult(
                success=False,
                content="",
                error=f"文件不存在: {file_path}",
            )
        except OSError as e:
            return ToolResult(
                success=False,
                content="",
                error=f"读取文件失败: {e}",
            )

        # 精确匹配检查
        count = original.count(old_string)
        if count == 0:
            return ToolResult(
                success=False,
                content="",
                error=(
                    "未找到匹配文本。old_string 必须与文件中的原文完全一致"
                    "（包括缩进、空行、标点符号等），请检查后重试。"
                ),
            )
        if count > 1:
            return ToolResult(
                success=False,
                content="",
                error=(
                    f"匹配到 {count} 处相同文本。请提供更多上下文使 old_string 唯一匹配，"
                    "例如包含前后几行代码。"
                ),
            )

        # 唯一匹配，执行替换
        new_content = original.replace(old_string, new_string, 1)
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(new_content)
        except OSError as e:
            return ToolResult(
                success=False,
                content="",
                error=f"写入文件失败: {e}",
            )

        return ToolResult(
            success=True,
            content=f"文件已修改: {file_path}（1 处替换）",
        )


edit_file_tool = EditFile()

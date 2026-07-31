"""execute_command 工具：在子进程中执行 shell 命令。"""

import asyncio
import os

from mewcode.tools.base import Tool, ToolResult


class ExecuteCommand(Tool):
    name = "execute_command"
    description = (
        "在子进程中执行一条 shell 命令。"
        "返回 stdout、stderr 和退出码。"
        "如果预期输出很长，可以用管道或重定向控制。"
    )
    side_effect = True
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的 shell 命令",
            },
            "working_dir": {
                "type": "string",
                "description": "工作目录（默认为项目根目录）",
            },
        },
        "required": ["command"],
    }

    @property
    def timeout(self) -> float:
        return 60.0

    async def execute(self, params: dict) -> ToolResult:
        command = params["command"]
        working_dir = params.get("working_dir", os.getcwd())

        if not os.path.isabs(working_dir):
            working_dir = os.path.join(os.getcwd(), working_dir)

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=working_dir,
            )
            stdout_bytes, stderr_bytes = await proc.communicate()

            stdout = stdout_bytes.decode("utf-8", errors="replace")
            stderr = stderr_bytes.decode("utf-8", errors="replace")
            returncode = proc.returncode or 0

            parts = []
            if stdout:
                parts.append(stdout.rstrip())
            if stderr:
                parts.append(f"[stderr]\n{stderr.rstrip()}")
            parts.append(f"[exit_code: {returncode}]")

            return ToolResult(
                success=returncode == 0,
                content="\n".join(parts),
            )
        except FileNotFoundError:
            return ToolResult(
                success=False,
                content="",
                error=f"命令未找到或 shell 不可用",
            )
        except OSError as e:
            return ToolResult(
                success=False,
                content="",
                error=f"命令执行失败: {e}",
            )


execute_command_tool = ExecuteCommand()

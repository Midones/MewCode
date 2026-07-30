"""六个核心工具实例，通过 get_all_tools() 一次性获取。"""

from mewcode.tools.tools.read_file import read_file_tool
from mewcode.tools.tools.write_file import write_file_tool
from mewcode.tools.tools.edit_file import edit_file_tool
from mewcode.tools.tools.execute_command import execute_command_tool
from mewcode.tools.tools.search_files import search_files_tool
from mewcode.tools.tools.search_content import search_content_tool

__all__ = [
    "read_file_tool",
    "write_file_tool",
    "edit_file_tool",
    "execute_command_tool",
    "search_files_tool",
    "search_content_tool",
    "get_all_tools",
]


def get_all_tools():
    """返回所有六个核心工具的实例列表。"""
    return [
        read_file_tool,
        write_file_tool,
        edit_file_tool,
        execute_command_tool,
        search_files_tool,
        search_content_tool,
    ]

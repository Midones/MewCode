"""运行时注入：构造环境信息消息与按频率的动态指令消息。

两条规则：
1. 环境信息内容会话内稳定（字节不变），落在缓存前缀内；
2. 动态指令追加在请求末尾，不改变稳定前缀，带 [动态指令] 标记。
"""

from mewcode.prompt.modules import ENV_INFO_TEMPLATE, PLAN_DIRECTIVE_FULL, PLAN_DIRECTIVE_MINIMAL
from mewcode.provider.base import Message


def build_env_message(cwd: str, platform: str, model: str) -> Message:
    """构造环境信息 system 消息。

    Args:
        cwd: 当前工作目录
        platform: 操作系统平台名
        model: "provider/模型" 标识

    Returns:
        带 [环境信息] 标记的 system 消息
    """
    return Message(
        role="system",
        content=ENV_INFO_TEMPLATE.format(cwd=cwd, platform=platform, model=model),
    )


def build_dynamic_directive(mode: str, round_number: int) -> Message | None:
    """按注入频率构造会话级开关的动态指令消息。

    频率规则（计划模式）：
        - 第 1 轮：完整指令
        - (round_number - 1) % 3 == 0：完整指令（即 1/4/7/... 轮）
        - 其余轮：精简指令

    Args:
        mode: "plan" 或 "do"
        round_number: 当前轮数（1 起）

    Returns:
        带 [动态指令] 标记的 system 消息；do 模式返回 None（不注入）
    """
    if mode != "plan":
        return None
    if round_number == 1 or (round_number - 1) % 3 == 0:
        content = PLAN_DIRECTIVE_FULL
    else:
        content = PLAN_DIRECTIVE_MINIMAL
    return Message(role="system", content=content)

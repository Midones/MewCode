"""结构化系统提示：内容常量、拼装、运行时注入。

注意：本包不在此处急切导入 builder / injection，避免
`prompt → provider.base → tools → prompt` 的循环导入。
调用方请直接导入子模块：
    from mewcode.prompt.builder import SystemPromptBuilder
    from mewcode.prompt.injection import build_dynamic_directive
"""

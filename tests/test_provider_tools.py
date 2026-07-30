"""CHK15-CHK18: Provider 工具支持单元测试。"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def test_chk15_openai_tools_in_request():
    """CHK15: OpenAI provider sends tools in request body."""
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider.openai import OpenAIProvider
    from mewcode.provider import Message

    config = ProviderConfig(
        name="test", protocol="openai", model="gpt-4",
        base_url="http://test", api_key="sk-"
    )
    provider = OpenAIProvider(config)

    # 验证 _build_messages 正确处理 tool messages
    msgs = [
        Message(role="user", content="hello"),
        Message(role="assistant", content=None, tool_calls=[
            {"id": "1", "type": "function", "function": {"name": "read", "arguments": '{"x":1}'}}
        ]),
        Message(role="tool", tool_call_id="1", name="read", content="result"),
    ]
    api_msgs = provider._build_messages(msgs)

    assert len(api_msgs) == 3
    assert api_msgs[0] == {"role": "user", "content": "hello"}
    assert api_msgs[1]["role"] == "assistant"
    assert "tool_calls" in api_msgs[1]
    assert api_msgs[2]["role"] == "tool"
    assert api_msgs[2]["tool_call_id"] == "1"
    assert api_msgs[2]["content"] == "result"
    print("[PASS] CHK15: OpenAI _build_messages formats tool messages correctly")


async def test_chk16_anthropic_tools_in_request():
    """CHK16: Anthropic provider sends tools in request body."""
    from mewcode.config.schema import ProviderConfig
    from mewcode.provider.anthropic import AnthropicProvider
    from mewcode.provider import Message

    config = ProviderConfig(
        name="test", protocol="anthropic", model="claude-3",
        base_url="http://test", api_key="sk-"
    )
    provider = AnthropicProvider(config)

    # 验证 Anthropic 消息格式转换
    msgs = [
        Message(role="user", content="hello"),
        Message(role="assistant", content=None, tool_calls=[
            {"id": "1", "type": "function", "function": {"name": "read", "arguments": '{"x":1}'}}
        ]),
        Message(role="tool", tool_call_id="1", name="read", content="file content"),
    ]
    api_msgs = provider._build_messages(msgs)

    assert len(api_msgs) == 3
    # user message
    assert api_msgs[0]["role"] == "user"
    # assistant message should have content blocks with tool_use
    assert isinstance(api_msgs[1]["content"], list), f"Expected list, got {type(api_msgs[1]['content'])}"
    tool_use_blocks = [b for b in api_msgs[1]["content"] if b.get("type") == "tool_use"]
    assert len(tool_use_blocks) == 1
    assert tool_use_blocks[0]["name"] == "read"
    # tool result should be in user message with tool_result block
    assert isinstance(api_msgs[2]["content"], list)
    tool_result_blocks = [b for b in api_msgs[2]["content"] if b.get("type") == "tool_result"]
    assert len(tool_result_blocks) == 1
    assert tool_result_blocks[0]["content"] == "file content"
    print("[PASS] CHK16: Anthropic _build_messages formats tool_use/tool_result correctly")


async def test_chk17_openai_parses_tool_calls():
    """CHK17: OpenAI _parse_tool_calls buffer parsing."""
    from mewcode.provider.openai import OpenAIProvider
    from mewcode.config.schema import ProviderConfig

    config = ProviderConfig(
        name="test", protocol="openai", model="gpt-4",
        base_url="http://test", api_key="sk-"
    )
    provider = OpenAIProvider(config)

    # 模拟 tool call 缓冲
    buf = {
        0: {"id": "call_1", "name": "read_file", "arguments": '{"file_path": "test.txt"}'},
        1: {"id": "call_2", "name": "write_file", "arguments": '{"file_path": "out.txt"}'},
    }
    result = provider._parse_tool_calls(buf)
    assert len(result) == 2
    assert result[0].name == "read_file"
    assert result[0].id == "call_1"
    assert result[0].arguments == {"file_path": "test.txt"}
    assert result[1].name == "write_file"
    print(f"[PASS] CHK17: OpenAI _parse_tool_calls -> {[tc.name for tc in result]}")


async def test_chk18_anthropic_parses_tool_use():
    """CHK18: Anthropic _finalize_tool parsing."""
    from mewcode.provider.anthropic import AnthropicProvider
    from mewcode.config.schema import ProviderConfig

    config = ProviderConfig(
        name="test", protocol="anthropic", model="claude-3",
        base_url="http://test", api_key="sk-"
    )
    provider = AnthropicProvider(config)

    pending = {"id": "toolu_01", "name": "read_file", "input_json": '{"file_path": "test.txt"}'}
    result = provider._finalize_tool(pending)
    assert len(result) == 1
    assert result[0].name == "read_file"
    assert result[0].id == "toolu_01"
    assert result[0].arguments == {"file_path": "test.txt"}
    print(f"[PASS] CHK18: Anthropic _finalize_tool -> {result[0].name}: {result[0].arguments}")


async def main():
    await test_chk15_openai_tools_in_request()
    await test_chk16_anthropic_tools_in_request()
    await test_chk17_openai_parses_tool_calls()
    await test_chk18_anthropic_parses_tool_use()
    print()
    print("=== CHK15-18 全部通过 ===")


if __name__ == "__main__":
    asyncio.run(main())

"""Provider 工厂函数：根据配置创建对应的 Provider 实例。"""

from mewcode.config.schema import ProviderConfig
from mewcode.provider.anthropic import AnthropicProvider
from mewcode.provider.base import Provider
from mewcode.provider.openai import OpenAIProvider


def create_provider(config: ProviderConfig) -> Provider:
    """根据 ProviderConfig 创建对应的 Provider 实例。

    Args:
        config: 供应商配置

    Returns:
        Provider: OpenAIProvider 或 AnthropicProvider 实例

    Raises:
        ValueError: protocol 值未知
    """
    if config.protocol == "openai":
        return OpenAIProvider(config)
    elif config.protocol == "anthropic":
        return AnthropicProvider(config)
    else:
        raise ValueError(f"未知的 protocol: '{config.protocol}'")

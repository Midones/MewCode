"""配置数据类定义与校验。"""

from dataclasses import dataclass, field


# 合法的协议值
VALID_PROTOCOLS = {"openai", "anthropic"}


@dataclass
class ProviderConfig:
    """单个 LLM 供应商的配置。

    Args:
        name: 供应商标识名，方便区分多个配置
        protocol: 协议类型，决定走哪家 API（"openai" 或 "anthropic"）
        model: 模型名，如 "deepseek-chat"
        base_url: API 请求地址
        api_key: 认证密钥
        thinking: 是否启用扩展思考（仅 Anthropic 协议生效），可选，默认 False
    """
    name: str
    protocol: str
    model: str
    base_url: str
    api_key: str
    thinking: bool = False

    def __post_init__(self) -> None:
        """校验 protocol 字段的合法性。"""
        if self.protocol not in VALID_PROTOCOLS:
            raise ValueError(
                f"非法的 protocol 值 '{self.protocol}'，"
                f"只支持: {', '.join(sorted(VALID_PROTOCOLS))}"
            )


@dataclass
class AppConfig:
    """应用总配置。

    Args:
        default: 默认使用的 provider name
        providers: 供应商配置列表，至少包含一个
    """
    default: str
    providers: list[ProviderConfig] = field(default_factory=list)

    def __post_init__(self) -> None:
        """校验 default 对应的 provider 存在且列表非空。"""
        if not self.providers:
            raise ValueError("providers 列表不能为空")
        names = {p.name for p in self.providers}
        if self.default not in names:
            raise ValueError(
                f"default 指定的 provider '{self.default}' 不在 providers 列表中，"
                f"可用: {', '.join(sorted(names))}"
            )

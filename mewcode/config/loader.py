"""配置加载：从 YAML 文件读取并构建 AppConfig。"""

from pathlib import Path

import yaml

from mewcode.config.schema import AppConfig, ProviderConfig


def load_config(path: str = "./mewcode.yaml") -> AppConfig:
    """读取 YAML 配置文件，校验后返回 AppConfig。

    Args:
        path: 配置文件路径，默认为当前目录下的 mewcode.yaml

    Returns:
        AppConfig: 包含 providers 列表和 default 字段的应用配置

    Raises:
        FileNotFoundError: 配置文件不存在
        ValueError: 配置字段非法
    """
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if raw is None:
        raise ValueError("配置文件为空")

    if "providers" not in raw:
        raise ValueError("配置文件缺少 'providers' 字段")

    providers = []
    for entry in raw["providers"]:
        # 校验必填字段
        for field in ("name", "protocol", "model", "base_url", "api_key"):
            if field not in entry:
                raise ValueError(
                    f"provider 条目缺少必填字段 '{field}'，"
                    f"当前条目: {entry.get('name', '未指定名称')}"
                )
        providers.append(
            ProviderConfig(
                name=entry["name"],
                protocol=entry["protocol"],
                model=entry["model"],
                base_url=entry["base_url"],
                api_key=entry["api_key"],
                thinking=entry.get("thinking", False),
            )
        )

    if "default" not in raw:
        raise ValueError("配置文件缺少 'default' 字段")

    return AppConfig(default=raw["default"], providers=providers)

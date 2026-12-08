from app.adapters.base import MarketDataAdapter

_REGISTRY: dict[str, type[MarketDataAdapter]] = {}


def register(cls: type[MarketDataAdapter]) -> type[MarketDataAdapter]:
    if cls.type in _REGISTRY:
        raise ValueError(f"适配器类型重复注册：{cls.type}")
    _REGISTRY[cls.type] = cls
    return cls


def get_adapter_class(type_: str) -> type[MarketDataAdapter] | None:
    return _REGISTRY.get(type_)


def all_adapter_classes() -> list[type[MarketDataAdapter]]:
    return list(_REGISTRY.values())

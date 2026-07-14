"""
synthesis - 合成模块

包含缺陷放置策略等合成数据集相关功能。
"""
from core.synthesis.placement import (
    Placement,
    PlacementConstraints,
    SmartPlacementStrategy,
)

__all__ = [
    "Placement",
    "PlacementConstraints",
    "SmartPlacementStrategy",
]

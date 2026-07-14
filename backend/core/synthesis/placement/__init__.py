"""
placement - 放置策略模块

包含放置约束参数（PlacementConstraints）与智能放置策略（SmartPlacementStrategy），
借鉴 CACP、Depth-Copy-Paste、3D Copy-Paste 的放置约束思想，
确保缺陷不超出背景边界、缺陷之间不严重重叠、缺陷尺寸与背景比例合理。
"""
from core.synthesis.placement.constraints import PlacementConstraints
from core.synthesis.placement.strategy import Placement, SmartPlacementStrategy

__all__ = [
    "PlacementConstraints",
    "Placement",
    "SmartPlacementStrategy",
]

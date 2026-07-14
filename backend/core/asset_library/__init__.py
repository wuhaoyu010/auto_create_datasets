"""
asset_library - 资产库存储层

包含背景图、缺陷样本等资产管理器。
"""
from core.asset_library.background_store import BackgroundImage, BackgroundStore
from core.asset_library.defect_store import DefectSample, DefectStore

__all__ = [
    "BackgroundImage",
    "BackgroundStore",
    "DefectSample",
    "DefectStore",
]

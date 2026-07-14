"""
augmentation - 数据增强模块

包含增强预设（季节/光照/天气）与基于 OpenCV 的增强引擎。
"""
from core.augmentation.presets import (
    AugmentationParams,
    Season,
    Lighting,
    Weather,
    SEASON_PRESETS,
    LIGHTING_PRESETS,
    WEATHER_PRESETS,
    merge_presets,
)
from core.augmentation.engine import AugmentationEngine

__all__ = [
    "AugmentationParams",
    "Season",
    "Lighting",
    "Weather",
    "SEASON_PRESETS",
    "LIGHTING_PRESETS",
    "WEATHER_PRESETS",
    "merge_presets",
    "AugmentationEngine",
]

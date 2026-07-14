"""
augmentation.presets - 数据增强预设

定义四季、光照、天气等增强预设参数，并提供合并多个预设的能力。
"""
from dataclasses import dataclass, fields, replace
from enum import Enum
from typing import Optional


class Season(str, Enum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"


class Lighting(str, Enum):
    DAYLIGHT = "daylight"
    GOLDEN_HOUR = "golden_hour"
    LOW_LIGHT = "low_light"
    BACKLIGHT = "backlight"


class Weather(str, Enum):
    RAIN = "rain"
    FOG = "fog"
    NIGHT = "night"
    CLEAR = "clear"


@dataclass
class AugmentationParams:
    """增强参数，描述一次增强的完整配置

    Attributes:
        season: 季节
        lighting: 光照
        weather: 天气
        brightness_factor: 亮度因子（0.5-2.0，1.0 为原始）
        contrast_factor: 对比度因子（0.5-2.0，1.0 为原始）
        saturation_factor: 饱和度因子（0.0-2.0，1.0 为原始）
        hue_shift: 色调偏移（-180 to 180，OpenCV 中 H 范围 0-179）
        gamma: Gamma 校正值（0.5-2.0，1.0 为原始）
        description: 描述信息
    """
    season: Season = Season.SUMMER
    lighting: Lighting = Lighting.DAYLIGHT
    weather: Weather = Weather.CLEAR
    brightness_factor: float = 1.0  # 0.5-2.0
    contrast_factor: float = 1.0   # 0.5-2.0
    saturation_factor: float = 1.0  # 0.0-2.0
    hue_shift: int = 0             # -180 to 180
    gamma: float = 1.0             # 0.5-2.0
    description: str = ""


SEASON_PRESETS = {
    Season.SPRING: AugmentationParams(
        season=Season.SPRING,
        saturation_factor=1.2,
        brightness_factor=1.1,
        description="春季：增加饱和度和亮度",
    ),
    Season.SUMMER: AugmentationParams(
        season=Season.SUMMER,
        brightness_factor=1.2,
        contrast_factor=1.1,
        saturation_factor=1.3,
        description="夏季：高亮度高饱和",
    ),
    Season.AUTUMN: AugmentationParams(
        season=Season.AUTUMN,
        hue_shift=-5,
        saturation_factor=0.9,
        brightness_factor=0.95,
        description="秋季：偏暖色调",
    ),
    Season.WINTER: AugmentationParams(
        season=Season.WINTER,
        brightness_factor=0.85,
        saturation_factor=0.6,
        contrast_factor=1.1,
        description="冬季：降低饱和度偏冷",
    ),
}

LIGHTING_PRESETS = {
    Lighting.DAYLIGHT: AugmentationParams(
        lighting=Lighting.DAYLIGHT,
        brightness_factor=1.0,
        description="日光：标准光照",
    ),
    Lighting.GOLDEN_HOUR: AugmentationParams(
        lighting=Lighting.GOLDEN_HOUR,
        hue_shift=5,
        saturation_factor=1.2,
        brightness_factor=1.05,
        description="黄金时刻：偏暖偏黄",
    ),
    Lighting.LOW_LIGHT: AugmentationParams(
        lighting=Lighting.LOW_LIGHT,
        brightness_factor=0.5,
        gamma=0.7,
        description="低光：降低亮度",
    ),
    Lighting.BACKLIGHT: AugmentationParams(
        lighting=Lighting.BACKLIGHT,
        contrast_factor=1.5,
        brightness_factor=0.8,
        description="逆光：高对比度",
    ),
}

WEATHER_PRESETS = {
    Weather.RAIN: AugmentationParams(
        weather=Weather.RAIN,
        brightness_factor=0.8,
        contrast_factor=0.9,
        description="雨天：偏暗",
    ),
    Weather.FOG: AugmentationParams(
        weather=Weather.FOG,
        contrast_factor=0.7,
        brightness_factor=1.1,
        saturation_factor=0.5,
        description="雾天：低对比度低饱和",
    ),
    Weather.NIGHT: AugmentationParams(
        weather=Weather.NIGHT,
        brightness_factor=0.3,
        gamma=0.5,
        saturation_factor=0.7,
        description="夜间：极低亮度",
    ),
    Weather.CLEAR: AugmentationParams(
        weather=Weather.CLEAR,
        description="晴朗：无额外效果",
    ),
}


def _non_default_overrides(preset: AugmentationParams) -> dict:
    """提取 preset 中与 AugmentationParams 默认值不同的字段（即"显式设置"的字段）。

    用于合并预设时仅覆盖真正被显式设置的字段，避免后续预设把先前预设
    的有效值意外重置为默认。
    """
    defaults = AugmentationParams()
    overrides = {}
    for f in fields(preset):
        value = getattr(preset, f.name)
        if value != getattr(defaults, f.name):
            overrides[f.name] = value
    return overrides


def merge_presets(
    season: Optional[Season] = None,
    lighting: Optional[Lighting] = None,
    weather: Optional[Weather] = None,
) -> AugmentationParams:
    """合并多个预设的参数，后指定的覆盖先指定的同名字段

    合并顺序：season -> lighting -> weather，每个预设中"显式设置"的
    （即与 AugmentationParams 默认值不同的）字段会覆盖到结果上。
    season/lighting/weather 三个分类字段始终由对应预设指定，若某类别
    未传入则使用默认值。

    Args:
        season: 季节预设（可选）
        lighting: 光照预设（可选）
        weather: 天气预设（可选）

    Returns:
        合并后的 AugmentationParams
    """
    result = AugmentationParams()

    ordered: list[AugmentationParams] = []
    if season is not None:
        ordered.append(SEASON_PRESETS[season])
    if lighting is not None:
        ordered.append(LIGHTING_PRESETS[lighting])
    if weather is not None:
        ordered.append(WEATHER_PRESETS[weather])

    for preset in ordered:
        overrides = _non_default_overrides(preset)
        result = replace(result, **overrides)

    return result

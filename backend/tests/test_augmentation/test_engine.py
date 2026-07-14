"""
AugmentationEngine 测试

验证数据增强引擎的各个增强方法（亮度/对比度/饱和度/色调/Gamma）、
预设合并逻辑、以及预设参数正确性。

若 cv2 或 numpy 未安装，整个文件跳过。
"""
import pytest

pytest.importorskip("cv2")
pytest.importorskip("numpy")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from core.augmentation.engine import AugmentationEngine  # noqa: E402
from core.augmentation.presets import (  # noqa: E402
    AugmentationParams,
    Lighting,
    Season,
    Weather,
    LIGHTING_PRESETS,
    SEASON_PRESETS,
    WEATHER_PRESETS,
    merge_presets,
)


@pytest.fixture
def engine():
    return AugmentationEngine()


@pytest.fixture
def sample_image():
    # 创建 100x100 的 BGR 测试图像（彩色渐变）
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    for i in range(100):
        for j in range(100):
            img[i, j] = [i * 2, j * 2, (i + j)]
    return img


class TestAugmentationOperations:
    """单个增强操作的测试"""

    def test_apply_brightness(self, engine, sample_image):
        """亮度调整：factor>1 变亮，factor<1 变暗，factor=1 不变"""
        # 变亮
        brighter = engine.apply_brightness(sample_image, 1.5)
        assert brighter.shape == sample_image.shape
        assert brighter.dtype == np.uint8
        # 亮图整体均值应大于原图
        assert brighter.mean() >= sample_image.mean()

        # 变暗
        darker = engine.apply_brightness(sample_image, 0.5)
        assert darker.mean() <= sample_image.mean()

        # factor=1 应保持不变
        same = engine.apply_brightness(sample_image, 1.0)
        np.testing.assert_array_equal(same, sample_image)

    def test_apply_contrast(self, engine, sample_image):
        """对比度调整：factor>1 拉大对比，factor<1 降低对比，factor=1 不变"""
        high_contrast = engine.apply_contrast(sample_image, 1.5)
        assert high_contrast.shape == sample_image.shape
        assert high_contrast.dtype == np.uint8
        # 高对比度下，标准差应增大
        assert high_contrast.std() >= sample_image.std() - 1e-6

        low_contrast = engine.apply_contrast(sample_image, 0.5)
        # 低对比度下，标准差应减小
        assert low_contrast.std() <= sample_image.std() + 1e-6

        # factor=1 应保持不变
        same = engine.apply_contrast(sample_image, 1.0)
        np.testing.assert_array_equal(same, sample_image)

    def test_apply_saturation(self, engine, sample_image):
        """饱和度调整后仍为有效 BGR 图像，shape/dtype 不变"""
        result = engine.apply_saturation(sample_image, 1.5)
        assert result.shape == sample_image.shape
        assert result.dtype == np.uint8
        assert result.min() >= 0
        assert result.max() <= 255

        # factor=0 应得到灰度图（BGR 三通道相等）
        gray = engine.apply_saturation(sample_image, 0.0)
        assert gray.shape == sample_image.shape
        # 灰度图三通道应相等
        np.testing.assert_array_equal(gray[:, :, 0], gray[:, :, 1])
        np.testing.assert_array_equal(gray[:, :, 1], gray[:, :, 2])

    def test_apply_hue_shift(self, engine, sample_image):
        """色调偏移后仍为有效 BGR 图像"""
        result = engine.apply_hue_shift(sample_image, 30)
        assert result.shape == sample_image.shape
        assert result.dtype == np.uint8
        assert result.min() >= 0
        assert result.max() <= 255

        # shift=0 应保持不变
        same = engine.apply_hue_shift(sample_image, 0)
        np.testing.assert_array_equal(same, sample_image)

        # 负偏移也应正常工作
        neg = engine.apply_hue_shift(sample_image, -30)
        assert neg.shape == sample_image.shape

    def test_hue_shift_preserves_high_saturation_colors(self, engine):
        """hue_shift 不应改变高饱和度像素的色相（如红色火焰）

        修复火焰变蓝问题：高饱和度像素（S>150）保留原始 H，
        防止语义重要的颜色发生色相翻转。
        """
        # 纯红色图像（高饱和度）
        red_img = np.zeros((50, 50, 3), dtype=np.uint8)
        red_img[:, :, 2] = 255  # R=255, G=0, B=0 (纯红，高饱和度)

        # 应用 hue_shift=-20（AUTUMN 原预设值，会导致红色变蓝）
        result = engine.apply_hue_shift(red_img, -20)

        # 红色应保持红色，不应变蓝
        result_hsv = cv2.cvtColor(result, cv2.COLOR_BGR2HSV)
        original_hsv = cv2.cvtColor(red_img, cv2.COLOR_BGR2HSV)
        # H 通道应保持不变（高饱和度保护生效）
        assert np.allclose(result_hsv[:, :, 0], original_hsv[:, :, 0])

    def test_hue_shift_affects_low_saturation_pixels(self, engine):
        """hue_shift 仍对低饱和度像素生效（如灰色背景）

        低饱和度像素不受高饱和度保护影响，H 偏移正常应用。
        """
        # 灰色图像（低饱和度，S=0）
        gray_img = np.full((50, 50, 3), 128, dtype=np.uint8)

        result = engine.apply_hue_shift(gray_img, 30)

        # 主要验证不报错且 shape 正确（灰色像素 H 偏移视觉上不明显）
        assert result.shape == gray_img.shape
        assert result.dtype == np.uint8

    def test_autumn_preset_preserves_fire_color(self, engine):
        """AUTUMN 预设不应将红色火焰变蓝

        端到端验证：应用 AUTUMN 预设（hue_shift=-5 + 高饱和度保护）
        后，红色火焰应保持红色（R > B）。
        """
        # 红色火焰图像
        fire_img = np.zeros((100, 100, 3), dtype=np.uint8)
        fire_img[:, :, 2] = 255  # 纯红

        params = SEASON_PRESETS[Season.AUTUMN]
        result, _ = engine.augment(fire_img, params)

        # 结果图像中 R 通道应仍大于 B 通道（红色而非蓝色）
        assert result[:, :, 2].mean() > result[:, :, 0].mean()

    def test_apply_gamma(self, engine, sample_image):
        """Gamma 校正：gamma<1 变暗，gamma>1 变亮，gamma=1 不变

        公式 out = (i/255)^(1/gamma) * 255：
        - gamma<1 时 1/gamma>1，中间值被压低 → 变暗（对应 LOW_LIGHT/NIGHT 预设）
        - gamma>1 时 1/gamma<1，中间值被抬高 → 变亮
        """
        # gamma < 1 变暗
        dark = engine.apply_gamma(sample_image, 0.5)
        assert dark.shape == sample_image.shape
        assert dark.dtype == np.uint8
        assert dark.mean() <= sample_image.mean()

        # gamma > 1 变亮
        bright = engine.apply_gamma(sample_image, 2.0)
        assert bright.mean() >= sample_image.mean()

        # gamma=1 应保持不变
        same = engine.apply_gamma(sample_image, 1.0)
        np.testing.assert_array_equal(same, sample_image)


class TestAugmentFlow:
    """augment / random_augment 流程测试"""

    def test_augment_with_params(self, engine, sample_image):
        """使用指定参数增强，验证返回图像 shape 正确、params 正确"""
        params = AugmentationParams(
            season=Season.SUMMER,
            lighting=Lighting.GOLDEN_HOUR,
            weather=Weather.CLEAR,
            brightness_factor=1.2,
            contrast_factor=1.1,
            saturation_factor=1.3,
            hue_shift=15,
            gamma=1.0,
        )
        result, used = engine.augment(sample_image, params)
        assert result.shape == sample_image.shape
        assert result.dtype == np.uint8
        assert used is params
        assert used.season == Season.SUMMER
        assert used.lighting == Lighting.GOLDEN_HOUR
        assert used.weather == Weather.CLEAR

    def test_augment_returns_params(self, engine, sample_image):
        """验证返回的 params 与输入一致"""
        params = AugmentationParams(
            brightness_factor=0.8,
            contrast_factor=1.2,
            saturation_factor=0.9,
            hue_shift=-20,
            gamma=0.7,
        )
        _, used = engine.augment(sample_image, params)
        assert used.brightness_factor == 0.8
        assert used.contrast_factor == 1.2
        assert used.saturation_factor == 0.9
        assert used.hue_shift == -20
        assert used.gamma == 0.7

    def test_random_augment(self, engine, sample_image):
        """随机增强返回有效图像和参数"""
        result, params = engine.random_augment(sample_image)
        assert result.shape == sample_image.shape
        assert result.dtype == np.uint8
        assert isinstance(params, AugmentationParams)
        assert params.season in list(Season)
        assert params.lighting in list(Lighting)
        assert params.weather in list(Weather)

    def test_augment_preserves_shape(self, engine, sample_image):
        """增强后图像 shape 不变"""
        params_list = [
            AugmentationParams(brightness_factor=1.5),
            AugmentationParams(contrast_factor=1.5),
            AugmentationParams(saturation_factor=1.5),
            AugmentationParams(hue_shift=45),
            AugmentationParams(gamma=0.5),
            AugmentationParams(
                brightness_factor=1.2,
                contrast_factor=1.1,
                saturation_factor=1.3,
                hue_shift=15,
                gamma=0.8,
            ),
        ]
        for params in params_list:
            result, _ = engine.augment(sample_image, params)
            assert result.shape == sample_image.shape
            assert result.dtype == np.uint8

    def test_augment_default_params_no_crash(self, engine, sample_image):
        """使用默认参数（全 1.0/0）增强不应报错，结果应为有效图像"""
        params = AugmentationParams()
        result, used = engine.augment(sample_image, params)
        assert result.shape == sample_image.shape
        assert result.dtype == np.uint8
        assert result.min() >= 0
        assert result.max() <= 255


class TestPresets:
    """预设与合并逻辑测试"""

    def test_merge_presets(self):
        """验证预设合并逻辑：后指定的覆盖先指定的同名字段"""
        # 仅 season
        p = merge_presets(season=Season.SUMMER)
        assert p.season == Season.SUMMER
        assert p.brightness_factor == 1.2
        assert p.contrast_factor == 1.1
        assert p.saturation_factor == 1.3

        # season + lighting：LOW_LIGHT 的 brightness_factor=0.5 覆盖 SUMMER 的 1.2
        p = merge_presets(season=Season.SUMMER, lighting=Lighting.LOW_LIGHT)
        assert p.season == Season.SUMMER
        assert p.lighting == Lighting.LOW_LIGHT
        assert p.brightness_factor == 0.5  # 被 LOW_LIGHT 覆盖
        assert p.contrast_factor == 1.1    # 来自 SUMMER
        assert p.saturation_factor == 1.3  # 来自 SUMMER
        assert p.gamma == 0.7              # 来自 LOW_LIGHT

        # season + lighting + weather：NIGHT 进一步覆盖 brightness
        p = merge_presets(
            season=Season.SUMMER,
            lighting=Lighting.LOW_LIGHT,
            weather=Weather.NIGHT,
        )
        assert p.season == Season.SUMMER
        assert p.lighting == Lighting.LOW_LIGHT
        assert p.weather == Weather.NIGHT
        assert p.brightness_factor == 0.3  # 被 NIGHT 覆盖
        assert p.gamma == 0.5              # 被 NIGHT 覆盖
        assert p.contrast_factor == 1.1    # 来自 SUMMER
        assert p.saturation_factor == 0.7  # 被 NIGHT 覆盖

    def test_merge_presets_none(self):
        """所有参数为 None 时返回默认 AugmentationParams"""
        p = merge_presets()
        assert p.season == Season.SUMMER
        assert p.lighting == Lighting.DAYLIGHT
        assert p.weather == Weather.CLEAR
        assert p.brightness_factor == 1.0
        assert p.contrast_factor == 1.0
        assert p.saturation_factor == 1.0
        assert p.hue_shift == 0
        assert p.gamma == 1.0

    def test_merge_presets_clear_does_not_reset(self):
        """CLEAR 天气不应重置 season/lighting 已设置的字段"""
        p = merge_presets(season=Season.SUMMER, weather=Weather.CLEAR)
        assert p.season == Season.SUMMER
        assert p.weather == Weather.CLEAR
        # SUMMER 的字段应被保留（CLEAR 未显式设置这些字段）
        assert p.brightness_factor == 1.2
        assert p.contrast_factor == 1.1
        assert p.saturation_factor == 1.3

    def test_season_presets(self):
        """验证每个季节预设的参数正确"""
        spring = SEASON_PRESETS[Season.SPRING]
        assert spring.season == Season.SPRING
        assert spring.saturation_factor == 1.2
        assert spring.brightness_factor == 1.1
        assert "春季" in spring.description

        summer = SEASON_PRESETS[Season.SUMMER]
        assert summer.season == Season.SUMMER
        assert summer.brightness_factor == 1.2
        assert summer.contrast_factor == 1.1
        assert summer.saturation_factor == 1.3
        assert "夏季" in summer.description

        autumn = SEASON_PRESETS[Season.AUTUMN]
        assert autumn.season == Season.AUTUMN
        assert autumn.hue_shift == -5
        assert autumn.saturation_factor == 0.9
        assert autumn.brightness_factor == 0.95
        assert "秋季" in autumn.description

        winter = SEASON_PRESETS[Season.WINTER]
        assert winter.season == Season.WINTER
        assert winter.brightness_factor == 0.85
        assert winter.saturation_factor == 0.6
        assert winter.contrast_factor == 1.1
        assert "冬季" in winter.description

    def test_lighting_presets(self):
        """验证每个光照预设的参数正确"""
        daylight = LIGHTING_PRESETS[Lighting.DAYLIGHT]
        assert daylight.lighting == Lighting.DAYLIGHT
        assert daylight.brightness_factor == 1.0
        assert "日光" in daylight.description

        golden = LIGHTING_PRESETS[Lighting.GOLDEN_HOUR]
        assert golden.lighting == Lighting.GOLDEN_HOUR
        assert golden.hue_shift == 5
        assert golden.saturation_factor == 1.2
        assert golden.brightness_factor == 1.05
        assert "黄金时刻" in golden.description

        low_light = LIGHTING_PRESETS[Lighting.LOW_LIGHT]
        assert low_light.lighting == Lighting.LOW_LIGHT
        assert low_light.brightness_factor == 0.5
        assert low_light.gamma == 0.7
        assert "低光" in low_light.description

        backlight = LIGHTING_PRESETS[Lighting.BACKLIGHT]
        assert backlight.lighting == Lighting.BACKLIGHT
        assert backlight.contrast_factor == 1.5
        assert backlight.brightness_factor == 0.8
        assert "逆光" in backlight.description

    def test_weather_presets(self):
        """验证每个天气预设的参数正确"""
        rain = WEATHER_PRESETS[Weather.RAIN]
        assert rain.weather == Weather.RAIN
        assert rain.brightness_factor == 0.8
        assert rain.contrast_factor == 0.9
        assert "雨天" in rain.description

        fog = WEATHER_PRESETS[Weather.FOG]
        assert fog.weather == Weather.FOG
        assert fog.contrast_factor == 0.7
        assert fog.brightness_factor == 1.1
        assert fog.saturation_factor == 0.5
        assert "雾天" in fog.description

        night = WEATHER_PRESETS[Weather.NIGHT]
        assert night.weather == Weather.NIGHT
        assert night.brightness_factor == 0.3
        assert night.gamma == 0.5
        assert night.saturation_factor == 0.7
        assert "夜间" in night.description

        clear = WEATHER_PRESETS[Weather.CLEAR]
        assert clear.weather == Weather.CLEAR
        assert "晴朗" in clear.description

"""
augmentation.engine - 数据增强引擎

基于 OpenCV 实现图像的亮度/对比度/饱和度/色调/Gamma 等增强效果，
并支持按预设（季节/光照/天气）进行组合增强。
"""
import random

import cv2
import numpy as np

from core.augmentation.presets import (
    AugmentationParams,
    Lighting,
    Season,
    Weather,
    SEASON_PRESETS,
    LIGHTING_PRESETS,
    WEATHER_PRESETS,
    merge_presets,
)


class AugmentationTooDarkError(Exception):
    """增强后图像平均亮度过低，需要重抽预设或放弃增强"""

    pass


class AugmentationEngine:
    """数据增强引擎：对图像应用光照、四季、天气等增强效果"""

    # 平均亮度下限（0-255），低于该值视为异常（全黑或极暗）
    MIN_AVG_BRIGHTNESS = 15

    def __init__(self):
        pass

    @staticmethod
    def _avg_brightness(image: np.ndarray) -> float:
        """计算图像平均亮度（BGR 转灰度后求均值）"""
        if image is None or image.size == 0:
            return 0.0
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return float(gray.mean())

    @staticmethod
    def _stretch_brightness(image: np.ndarray, target_min: float = 20.0) -> np.ndarray:
        """对暗图做最小线性拉伸，使其平均亮度不低于目标值

        优先尝试全局 gamma 抬升；若仍不足，再做线性拉伸。
        """
        avg = AugmentationEngine._avg_brightness(image)
        if avg >= target_min:
            return image

        # 尝试 gamma 抬升：gamma < 1 使暗部变亮
        # 估算需要的 gamma：avg^(1/gamma) ≈ target_min => gamma ≈ log(avg)/log(target_min)
        if avg > 0:
            gamma = max(0.3, min(1.0, np.log(avg / 255.0) / np.log(target_min / 255.0)))
        else:
            gamma = 0.3

        look_up_table = np.array(
            [((i / 255.0) ** (1.0 / gamma)) * 255 for i in range(256)],
            dtype=np.uint8,
        )
        lifted = cv2.LUT(image, look_up_table)
        if AugmentationEngine._avg_brightness(lifted) >= target_min:
            return lifted

        # 仍不足时做线性拉伸到 [target_min, 240]
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
        l = lab[:, :, 0]
        l_min, l_max = l.min(), l.max()
        if l_max <= l_min:
            l[:] = target_min
        else:
            l = (l - l_min) / (l_max - l_min) * (240 - target_min) + target_min
        lab[:, :, 0] = np.clip(l, 0, 255)
        return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    def augment(
        self,
        image: np.ndarray,
        params: AugmentationParams = None,
    ) -> "tuple[np.ndarray, AugmentationParams]":
        """对图像应用增强

        Args:
            image: BGR 格式图像（OpenCV 默认格式）
            params: 增强参数，如果为 None 则随机生成

        Returns:
            (augmented_image, params_used)：增强后的图像与实际使用的参数

        Raises:
            AugmentationTooDarkError: 增强后图像平均亮度低于阈值且拉伸后仍不足
        """
        if params is None:
            return self.random_augment(image)

        result = image.copy()
        # 按顺序应用：brightness -> contrast -> saturation -> hue_shift -> gamma
        result = self.apply_brightness(result, params.brightness_factor)
        result = self.apply_contrast(result, params.contrast_factor)
        result = self.apply_saturation(result, params.saturation_factor)
        result = self.apply_hue_shift(result, params.hue_shift)
        result = self.apply_gamma(result, params.gamma)

        # 亮度下限保护：避免暗光预设组合导致全黑/极暗图像
        avg = self._avg_brightness(result)
        if avg < self.MIN_AVG_BRIGHTNESS:
            result = self._stretch_brightness(result, target_min=self.MIN_AVG_BRIGHTNESS + 5)
            new_avg = self._avg_brightness(result)
            if new_avg < self.MIN_AVG_BRIGHTNESS:
                raise AugmentationTooDarkError(
                    f"增强后图像平均亮度过低: {avg:.1f}，拉伸后: {new_avg:.1f}，"
                    f"预设参数: {params}"
                )
        return result, params

    def random_augment(
        self, image: np.ndarray
    ) -> "tuple[np.ndarray, AugmentationParams]":
        """随机增强：随机选择 season/lighting/weather 预设并合并"""
        season = random.choice(list(Season))
        lighting = random.choice(list(Lighting))
        weather = random.choice(list(Weather))
        params = merge_presets(season=season, lighting=lighting, weather=weather)
        return self.augment(image, params)

    def apply_brightness(self, image: np.ndarray, factor: float) -> np.ndarray:
        """调整亮度（factor: 0.5-2.0，1.0 为原始）"""
        return np.clip(image * factor, 0, 255).astype(np.uint8)

    def apply_contrast(self, image: np.ndarray, factor: float) -> np.ndarray:
        """调整对比度（factor: 0.5-2.0，1.0 为原始）

        以 128 为中心进行缩放：out = image * factor + 128 * (1 - factor)
        """
        return np.clip(image * factor + 128 * (1 - factor), 0, 255).astype(np.uint8)

    def apply_saturation(self, image: np.ndarray, factor: float) -> np.ndarray:
        """调整饱和度（factor: 0.0-2.0，1.0 为原始）

        转 HSV，对 S 通道乘 factor，转回 BGR。
        """
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * factor, 0, 255)
        hsv = hsv.astype(np.uint8)
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

    def apply_hue_shift(self, image: np.ndarray, shift: int) -> np.ndarray:
        """色调偏移（shift: -180 to 180）

        OpenCV 中 H 通道范围为 0-179，对 H 加 shift 后取模 180。
        shift=0 时直接返回原图副本，避免 HSV 往返转换的精度损失。

        高饱和度像素（S>150，如火焰、天空）跳过色相偏移，
        防止语义重要的颜色发生色相翻转（如红色火焰变蓝）。
        """
        if shift == 0:
            return image.copy()
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV).astype(np.int32)
        # 将 shift 折算到 0-179 范围内的等价偏移
        # OpenCV H 范围 0-179，shift 输入范围 -180~180
        h_shift = shift % 180
        # 高饱和度像素保护：S>150 的像素保留原始 H（火焰、天空等）
        high_sat_mask = hsv[:, :, 1] > 150
        hsv[:, :, 0] = (hsv[:, :, 0] + h_shift) % 180
        # 恢复高饱和度像素的原始 H
        if high_sat_mask.any():
            original_h = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)[:, :, 0]
            hsv[high_sat_mask, 0] = original_h[high_sat_mask]
        hsv = hsv.astype(np.uint8)
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

    def apply_gamma(self, image: np.ndarray, gamma: float) -> np.ndarray:
        """Gamma 校正（gamma: 0.5-2.0，1.0 为原始）

        构建查找表 LUT：out = ((i/255) ** (1/gamma)) * 255
        """
        if gamma == 1.0:
            return image.copy()
        look_up_table = np.array(
            [((i / 255.0) ** (1.0 / gamma)) * 255 for i in range(256)],
            dtype=np.uint8,
        )
        return cv2.LUT(image, look_up_table)

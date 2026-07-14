"""
SynthesisValidator - 合成验证器

检查合成结果的标注是否有效：标注边界、配对完整性、class 一致性、图像亮度等。
"""
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass
class ValidationResult:
    """验证结果"""
    valid: bool
    errors: list[str] = None
    warnings: list[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []


class SynthesisValidator:
    """合成验证器：检查合成结果的标注是否有效"""

    # 合成结果平均亮度下限（0-255），低于该值视为全黑/极暗异常
    MIN_AVG_BRIGHTNESS = 15

    def validate(
        self,
        bg_width: int,
        bg_height: int,
        annotations: list[dict],
        defect_ids: list[str] = None,
        image: np.ndarray = None,
    ) -> ValidationResult:
        """验证合成结果

        检查项：
        1. 标注边界是否在背景范围内
        2. 标注数量与defect_ids数量是否匹配
        3. class_name是否有效（非空字符串）
        4. 标注坐标是否合理（x1 < x2, y1 < y2, 面积 > 0）
        5. 合成结果图像平均亮度是否过低（若传入 image）

        Args:
            bg_width: 背景图宽度
            bg_height: 背景图高度
            annotations: 标注列表，每个标注是dict：
                {
                    "class_name": str,
                    "bbox": [x1, y1, x2, y2],
                    "defect_id": str (可选)
                }
            defect_ids: 期望的缺陷ID列表（可选，用于配对检查）
            image: 合成结果图像（BGR），可选；传入时检查亮度

        Returns:
            ValidationResult
        """
        errors = []
        warnings = []

        # 1. 检查标注数量
        if defect_ids is not None:
            if len(annotations) != len(defect_ids):
                errors.append(f"标注数量({len(annotations)})与缺陷数量({len(defect_ids)})不匹配")

        for i, ann in enumerate(annotations):
            # 2. 检查class_name
            class_name = ann.get("class_name", "")
            if not class_name:
                errors.append(f"标注[{i}]的class_name为空")

            # 3. 检查bbox
            bbox = ann.get("bbox")
            if bbox is None or len(bbox) != 4:
                errors.append(f"标注[{i}]的bbox缺失或格式错误")
                continue

            x1, y1, x2, y2 = bbox

            # 4. 检查坐标合理性
            if x1 >= x2 or y1 >= y2:
                errors.append(f"标注[{i}]的坐标不合理: x1>=x2或y1>=y2")
                continue

            # 5. 检查面积
            area = (x2 - x1) * (y2 - y1)
            if area <= 0:
                errors.append(f"标注[{i}]的面积为0或负数")

            # 6. 检查边界
            if x1 < 0 or y1 < 0:
                errors.append(f"标注[{i}]的坐标超出左上边界")
            if x2 > bg_width or y2 > bg_height:
                errors.append(f"标注[{i}]的坐标超出右下边界(背景: {bg_width}x{bg_height}, bbox: {bbox})")

            # 7. 检查标注是否过小（警告）
            if area < 100:  # 小于10x10像素
                warnings.append(f"标注[{i}]面积过小({area}像素)")

        # 8. 检查合成结果图像亮度（全黑/极暗防护）
        if image is not None and image.size > 0:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            avg_brightness = float(gray.mean())
            if avg_brightness < self.MIN_AVG_BRIGHTNESS:
                errors.append(
                    f"合成结果平均亮度过低，可能为全黑图像: {avg_brightness:.1f}/255"
                )

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings
        )

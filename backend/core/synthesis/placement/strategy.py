"""
placement.strategy - 智能放置策略

在背景图上为缺陷样本找到合适的放置位置：
1. 根据背景尺寸与缺陷尺寸计算合理缩放比例；
2. 在有效区域内随机生成候选位置；
3. 过滤掉越界或与已有放置严重重叠的候选；
4. 从合格候选中随机选取一个。

Phase 2 扩展：可选语义区域约束（结合 OneFormer ADE20K 分割结果），
候选位置的中心点必须在 allowed_regions 指定的语义区域内。
"""
import random
from dataclasses import dataclass
from typing import Optional

import numpy as np

from core.logging_config import get_logger
from core.synthesis.placement.constraints import PlacementConstraints
from core.synthesis.segmentation.ade20k_labels import (
    expand_regions,
    get_label_name,
)

logger = get_logger("core.synthesis.placement.strategy")


@dataclass
class Placement:
    """放置结果"""

    x: int          # 左上角x坐标
    y: int          # 左上角y坐标
    width: int      # 放置宽度（缩放后）
    height: int     # 放置高度（缩放后）
    scale: float    # 缩放比例

    @property
    def x2(self) -> int:
        return self.x + self.width

    @property
    def y2(self) -> int:
        return self.y + self.height

    def to_bbox(self) -> tuple[int, int, int, int]:
        """返回(x1, y1, x2, y2)"""
        return (self.x, self.y, self.x2, self.y2)

    def iou(self, other: 'Placement') -> float:
        """计算与另一个Placement的IoU"""
        # 计算交集
        ix1 = max(self.x, other.x)
        iy1 = max(self.y, other.y)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        intersection = (ix2 - ix1) * (iy2 - iy1)
        # 计算并集
        area1 = self.width * self.height
        area2 = other.width * other.height
        union = area1 + area2 - intersection
        return intersection / union if union > 0 else 0.0

    def overlap_ratio(self, other: 'Placement') -> float:
        """计算重叠比例（交集面积 / 较小者面积）"""
        ix1 = max(self.x, other.x)
        iy1 = max(self.y, other.y)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        intersection = (ix2 - ix1) * (iy2 - iy1)
        min_area = min(self.width * self.height, other.width * other.height)
        return intersection / min_area if min_area > 0 else 0.0


class SmartPlacementStrategy:
    """智能放置策略：在背景图上找到合适的缺陷放置位置"""

    def __init__(self, constraints: PlacementConstraints = None):
        self.constraints = constraints or PlacementConstraints()

    def find_placement(
        self,
        bg_width: int,
        bg_height: int,
        defect_width: int,
        defect_height: int,
        existing: list[Placement] = None,
        semantic_map: Optional[np.ndarray] = None,
    ) -> Optional[Placement]:
        """在背景图上找到合适的放置位置

        算法：
        1. 根据背景尺寸和缺陷尺寸计算合理缩放比例
        2. 生成 max_attempts 个候选位置（随机x, y）
        3. 过滤：边界约束（不出界、留白）、语义区域约束（可选）、
           重叠约束（与existing的重叠不超过max_overlap_ratio）
        4. 从合格候选中随机选取一个

        Args:
            bg_width: 背景图宽度
            bg_height: 背景图高度
            defect_width: 缺陷原始宽度
            defect_height: 缺陷原始高度
            existing: 已有的放置列表（用于碰撞检测）
            semantic_map: 语义分割图 [H, W] int32（ADE20K 类别索引），
                          与 constraints.allowed_regions 配合使用；
                          None 表示不启用语义约束（向后兼容）

        Returns:
            Placement对象，如果找不到合适位置则返回None
        """
        existing = existing or []

        # 预展开语义区域约束（一次性，避免每个候选重复展开）
        allowed_labels: Optional[set] = None
        use_semantic = (
            semantic_map is not None
            and self.constraints.has_semantic_constraint()
        )
        if use_semantic:
            allowed_labels = expand_regions(self.constraints.allowed_regions)
            logger.debug(
                "启用语义约束，allowed_regions=%s -> 展开为 %d 个类别",
                self.constraints.allowed_regions,
                len(allowed_labels),
            )

        # 缺陷任一维度超过背景时无法放置
        if defect_width > bg_width or defect_height > bg_height:
            return None

        # 计算缩放比例：缺陷不应超过背景的某个比例
        # 参考背景较短边的比例来缩放
        bg_short_side = min(bg_width, bg_height)
        max_defect_size = bg_short_side * 0.5  # 缺陷最大占背景短边的50%

        current_max_dim = max(defect_width, defect_height)
        if current_max_dim > max_defect_size:
            scale = max_defect_size / current_max_dim
        else:
            # 在min_scale和max_scale之间随机
            scale = random.uniform(self.constraints.min_scale, self.constraints.max_scale)

        scaled_w = max(1, int(defect_width * scale))
        scaled_h = max(1, int(defect_height * scale))

        # 计算有效放置区域（留白）
        margin_x = int(bg_width * self.constraints.margin_ratio)
        margin_y = int(bg_height * self.constraints.margin_ratio)
        min_x = margin_x
        min_y = margin_y
        max_x = bg_width - margin_x - scaled_w
        max_y = bg_height - margin_y - scaled_h

        if max_x < min_x or max_y < min_y:
            # 缺陷太大，缩小留白重试
            min_x, min_y = 0, 0
            max_x = bg_width - scaled_w
            max_y = bg_height - scaled_h
            if max_x < 0 or max_y < 0:
                return None  # 缺陷比背景还大

        # 生成候选
        candidates = []
        semantic_reject_count = 0
        for _ in range(self.constraints.max_attempts):
            x = random.randint(min_x, max_x)
            y = random.randint(min_y, max_y)
            candidate = Placement(x=x, y=y, width=scaled_w, height=scaled_h, scale=scale)

            # 语义区域检查（先于重叠检查，中心点检查，性能友好）
            if use_semantic and not self._is_in_allowed_region(
                candidate, semantic_map, allowed_labels
            ):
                semantic_reject_count += 1
                continue

            # 检查与现有放置的重叠
            valid = True
            for ex in existing:
                if candidate.overlap_ratio(ex) > self.constraints.max_overlap_ratio:
                    valid = False
                    break

            if valid:
                candidates.append(candidate)

        if not candidates:
            if use_semantic and semantic_reject_count == self.constraints.max_attempts:
                logger.warning(
                    "所有候选都被语义约束拒绝（allowed_regions=%s），"
                    "背景图可能无合适区域，该缺陷将被跳过",
                    self.constraints.allowed_regions,
                )
            return None

        return random.choice(candidates)

    def _is_in_allowed_region(
        self,
        candidate: Placement,
        semantic_map: np.ndarray,
        allowed_labels: set,
    ) -> bool:
        """检查候选位置中心点是否在允许的语义区域内

        只检查中心点（性能考虑），不检查整个 bbox。
        背景图无语义信息的区域（label_idx 越界）会被拒绝。

        Args:
            candidate: 候选放置位置
            semantic_map: 语义分割图 [H, W] int32
            allowed_labels: 已展开的允许类别名集合

        Returns:
            True 表示中心点在允许区域内
        """
        center_y = candidate.y + candidate.height // 2
        center_x = candidate.x + candidate.width // 2
        # 边界保护
        map_h, map_w = semantic_map.shape[:2]
        center_y = max(0, min(center_y, map_h - 1))
        center_x = max(0, min(center_x, map_w - 1))
        label_idx = int(semantic_map[center_y, center_x])
        label_name = get_label_name(label_idx)
        return label_name in allowed_labels

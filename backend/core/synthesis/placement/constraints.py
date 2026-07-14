"""
placement.constraints - 放置约束参数

定义缺陷放置时使用的约束参数（边缘留白、最大重叠比例、缩放范围、候选次数），
并提供参数合理性校验。

Phase 2 扩展：新增 allowed_regions 字段，用于语义区域约束
（结合 OneFormer ADE20K 分割结果，限制缺陷只能放在指定语义区域内）。
"""
from dataclasses import dataclass
from typing import Optional, List


@dataclass
class PlacementConstraints:
    """放置约束参数"""

    margin_ratio: float = 0.02        # 边缘留白比例（相对于背景宽高）
    max_overlap_ratio: float = 0.3    # 最大允许重叠比例
    min_scale: float = 0.5            # 缺陷相对背景的最小缩放比例
    max_scale: float = 2.0            # 缺陷相对背景的最大缩放比例
    max_attempts: int = 50            # 最大候选生成次数
    # 语义区域约束：允许放置的 ADE20K 语义区域列表
    # 元素可以是 REGION_GROUPS 的组名（如 "ground_outdoor"）或具体类别名（如 "table"）
    # None 或空列表表示不约束（向后兼容）
    allowed_regions: Optional[List[str]] = None

    def validate(self) -> bool:
        """验证约束参数是否合理"""
        return (0 <= self.margin_ratio < 0.5 and
                0 <= self.max_overlap_ratio < 1.0 and
                0 < self.min_scale <= self.max_scale and
                self.max_attempts > 0)

    def has_semantic_constraint(self) -> bool:
        """是否启用语义区域约束"""
        return bool(self.allowed_regions)

"""
Phase 2 语义区域约束单元测试

验证 OneFormer 语义分割结果与 allowed_regions 配置配合时的放置行为：
- 全图均为禁止区域时返回 None
- 语义图传入但未配置 allowed_regions 时不约束（向后兼容）
- 未传语义图时不约束（向后兼容）
- 区域组展开正确（ground_outdoor 包含 road/grass 等）
- ADE20K 标签索引与名称映射正确

不依赖真实 OneFormer 模型，使用 mock semantic_map。
"""
import random

import numpy as np
import pytest

from core.synthesis.placement.constraints import PlacementConstraints
from core.synthesis.placement.strategy import SmartPlacementStrategy
from core.synthesis.segmentation.ade20k_labels import (
    ADE20K_LABELS,
    REGION_GROUPS,
    expand_regions,
    get_label_name,
)


class TestADE20KLabels:
    """ADE20K 标签与区域分组测试"""

    def test_labels_count(self):
        """ADE20K 应有 150 个类别"""
        assert len(ADE20K_LABELS) == 150

    def test_known_labels(self):
        """关键类别索引正确"""
        assert ADE20K_LABELS[0] == "wall"
        assert ADE20K_LABELS[2] == "sky"
        assert ADE20K_LABELS[3] == "floor"
        assert ADE20K_LABELS[6] == "road"
        assert ADE20K_LABELS[9] == "grass"
        assert ADE20K_LABELS[15] == "table"
        assert ADE20K_LABELS[21] == "water"

    def test_get_label_name(self):
        """索引转名称，越界返回 unknown"""
        assert get_label_name(6) == "road"
        assert get_label_name(0) == "wall"
        assert get_label_name(149) == "flag"
        assert get_label_name(150) == "unknown"
        assert get_label_name(-1) == "unknown"

    def test_region_groups_exist(self):
        """关键区域组存在"""
        assert "ground_outdoor" in REGION_GROUPS
        assert "ground_indoor" in REGION_GROUPS
        assert "surface_table" in REGION_GROUPS
        assert "vertical_surface" in REGION_GROUPS
        assert "sky" in REGION_GROUPS
        assert "water_surface" in REGION_GROUPS

    def test_expand_regions(self):
        """区域组展开包含具体类别名和组名本身"""
        expanded = expand_regions(["ground_outdoor"])
        # 组名本身保留
        assert "ground_outdoor" in expanded
        # 组内具体类别展开
        assert "road" in expanded
        assert "grass" in expanded
        assert "earth" in expanded
        assert "dirt track" in expanded
        assert "sand" in expanded

    def test_expand_regions_multiple(self):
        """多个区域组展开"""
        expanded = expand_regions(["ground_outdoor", "surface_table"])
        assert "road" in expanded
        assert "table" in expanded
        assert "desk" in expanded

    def test_expand_regions_specific_label(self):
        """具体类别名直接保留"""
        expanded = expand_regions(["table"])
        assert "table" in expanded


class TestSemanticConstraint:
    """语义区域约束放置测试（使用 mock semantic_map）"""

    def test_all_forbidden_returns_none(self):
        """全图均为禁止区域时返回 None"""
        random.seed(42)
        # 全图都是 sky(2)，allowed_regions=ground_outdoor 不含 sky
        semantic_map = np.full((200, 200), 2, dtype=np.int32)
        constraints = PlacementConstraints(
            allowed_regions=["ground_outdoor"], max_attempts=20
        )
        strategy = SmartPlacementStrategy(constraints)
        result = strategy.find_placement(
            bg_width=200, bg_height=200,
            defect_width=20, defect_height=20,
            semantic_map=semantic_map,
        )
        assert result is None

    def test_all_allowed_places_normally(self):
        """全图均为允许区域时正常放置"""
        random.seed(42)
        # 全图都是 road(6)，allowed_regions=ground_outdoor 含 road
        semantic_map = np.full((200, 200), 6, dtype=np.int32)
        constraints = PlacementConstraints(allowed_regions=["ground_outdoor"])
        strategy = SmartPlacementStrategy(constraints)
        result = strategy.find_placement(
            bg_width=200, bg_height=200,
            defect_width=20, defect_height=20,
            semantic_map=semantic_map,
        )
        assert result is not None

    def test_constraint_restricts_to_lower_half(self):
        """上半 sky/下半 road 时，缺陷只放在下半部分"""
        random.seed(42)
        semantic_map = np.zeros((200, 200), dtype=np.int32)
        semantic_map[:100, :] = 2   # 上半 sky
        semantic_map[100:, :] = 6   # 下半 road
        constraints = PlacementConstraints(allowed_regions=["ground_outdoor"])
        strategy = SmartPlacementStrategy(constraints)

        # 多次放置，中心点都应在下半部分（y >= 100）
        placed_count = 0
        for _ in range(30):
            p = strategy.find_placement(
                bg_width=200, bg_height=200,
                defect_width=20, defect_height=20,
                semantic_map=semantic_map,
            )
            if p is not None:
                placed_count += 1
                center_y = p.y + p.height // 2
                assert center_y >= 100, (
                    f"缺陷放在了天空区域 center_y={center_y}"
                )
        # 至少应成功放置若干个
        assert placed_count >= 5

    def test_no_semantic_map_backward_compat(self):
        """未传语义图时不约束（向后兼容）"""
        random.seed(42)
        constraints = PlacementConstraints(allowed_regions=["ground_outdoor"])
        strategy = SmartPlacementStrategy(constraints)
        # 不传 semantic_map，即使有 allowed_regions 也不约束
        result = strategy.find_placement(
            bg_width=200, bg_height=200,
            defect_width=20, defect_height=20,
        )
        assert result is not None

    def test_semantic_map_without_allowed_regions_ignored(self):
        """传了语义图但未配置 allowed_regions 时不约束（向后兼容）"""
        random.seed(42)
        semantic_map = np.full((200, 200), 2, dtype=np.int32)  # 全 sky
        constraints = PlacementConstraints()  # 无 allowed_regions
        strategy = SmartPlacementStrategy(constraints)
        result = strategy.find_placement(
            bg_width=200, bg_height=200,
            defect_width=20, defect_height=20,
            semantic_map=semantic_map,
        )
        # 不约束，即使全图 sky 也正常放置
        assert result is not None

    def test_empty_allowed_regions_no_constraint(self):
        """空 allowed_regions 列表不约束"""
        random.seed(42)
        semantic_map = np.full((200, 200), 2, dtype=np.int32)
        constraints = PlacementConstraints(allowed_regions=[])
        strategy = SmartPlacementStrategy(constraints)
        result = strategy.find_placement(
            bg_width=200, bg_height=200,
            defect_width=20, defect_height=20,
            semantic_map=semantic_map,
        )
        assert result is not None

    def test_specific_label_allowed(self):
        """使用具体类别名（非组名）作为 allowed_regions"""
        random.seed(42)
        # 全图 table(15)
        semantic_map = np.full((200, 200), 15, dtype=np.int32)
        constraints = PlacementConstraints(allowed_regions=["table"])
        strategy = SmartPlacementStrategy(constraints)
        result = strategy.find_placement(
            bg_width=200, bg_height=200,
            defect_width=20, defect_height=20,
            semantic_map=semantic_map,
        )
        assert result is not None

    def test_is_in_allowed_region_directly(self):
        """直接测试 _is_in_allowed_region 方法"""
        semantic_map = np.zeros((100, 100), dtype=np.int32)
        semantic_map[:50, :] = 2   # 上半 sky
        semantic_map[50:, :] = 6   # 下半 road
        constraints = PlacementConstraints(allowed_regions=["ground_outdoor"])
        strategy = SmartPlacementStrategy(constraints)
        allowed_labels = expand_regions(["ground_outdoor"])

        from core.synthesis.placement.strategy import Placement
        # 上半区域中心点 (50, 25) -> sky -> 不允许
        p_sky = Placement(x=40, y=10, width=20, height=20, scale=1.0)
        assert strategy._is_in_allowed_region(p_sky, semantic_map, allowed_labels) is False

        # 下半区域中心点 (50, 75) -> road -> 允许
        p_road = Placement(x=40, y=60, width=20, height=20, scale=1.0)
        assert strategy._is_in_allowed_region(p_road, semantic_map, allowed_labels) is True


class TestConstraintsField:
    """PlacementConstraints 的 allowed_regions 字段测试"""

    def test_default_no_allowed_regions(self):
        """默认 constraints 无 allowed_regions"""
        c = PlacementConstraints()
        assert c.allowed_regions is None
        assert c.has_semantic_constraint() is False

    def test_has_semantic_constraint(self):
        """配置 allowed_regions 后 has_semantic_constraint 为 True"""
        c = PlacementConstraints(allowed_regions=["ground_outdoor"])
        assert c.has_semantic_constraint() is True

    def test_empty_list_no_constraint(self):
        """空列表视为无约束"""
        c = PlacementConstraints(allowed_regions=[])
        assert c.has_semantic_constraint() is False

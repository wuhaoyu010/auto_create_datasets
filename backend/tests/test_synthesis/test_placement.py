"""
SmartPlacementStrategy / Placement / PlacementConstraints 测试

验证放置结果对象的属性与几何计算（IoU、重叠比例）、
约束参数校验、以及智能放置策略在多种场景下的行为：
- 基本放置、边界约束、与已有放置的碰撞检测
- 缺陷超过背景尺寸返回 None
- 缺陷过大时自动缩放
- 所有候选均重叠返回 None
- 连续多缺陷放置两两不严重重叠
"""
import random

import pytest

from core.synthesis.placement.constraints import PlacementConstraints
from core.synthesis.placement.strategy import (
    Placement,
    SmartPlacementStrategy,
)


class TestPlacement:
    """Placement 数据对象测试"""

    def test_placement_creation(self):
        """验证 Placement 的属性和 to_bbox 方法"""
        p = Placement(x=10, y=20, width=100, height=50, scale=1.5)
        assert p.x == 10
        assert p.y == 20
        assert p.width == 100
        assert p.height == 50
        assert p.scale == 1.5
        # 派生属性
        assert p.x2 == 110
        assert p.y2 == 70
        # to_bbox 返回 (x1, y1, x2, y2)
        assert p.to_bbox() == (10, 20, 110, 70)

    def test_placement_iou(self):
        """IoU 计算：完全重叠=1.0，不重叠=0.0，部分重叠介于 0~1"""
        a = Placement(x=0, y=0, width=100, height=100, scale=1.0)

        # 完全重叠
        b = Placement(x=0, y=0, width=100, height=100, scale=1.0)
        assert a.iou(b) == pytest.approx(1.0)

        # 完全不重叠
        c = Placement(x=200, y=200, width=50, height=50, scale=1.0)
        assert a.iou(c) == pytest.approx(0.0)

        # 部分重叠：交集 50x50=2500，并集 10000+10000-2500=17500
        d = Placement(x=50, y=50, width=100, height=100, scale=1.0)
        assert a.iou(d) == pytest.approx(2500 / 17500)

    def test_placement_overlap_ratio(self):
        """overlap_ratio：交集面积 / 较小者面积"""
        a = Placement(x=0, y=0, width=100, height=100, scale=1.0)

        # 完全重叠 → 1.0
        b = Placement(x=0, y=0, width=100, height=100, scale=1.0)
        assert a.overlap_ratio(b) == pytest.approx(1.0)

        # 不重叠 → 0.0
        c = Placement(x=200, y=200, width=50, height=50, scale=1.0)
        assert a.overlap_ratio(c) == pytest.approx(0.0)

        # a(100x100) 与 d(50x50 at (50,50))：交集 50x50=2500，较小者面积=2500 → 1.0
        d = Placement(x=50, y=50, width=50, height=50, scale=1.0)
        assert a.overlap_ratio(d) == pytest.approx(1.0)

        # a(100x100) 与 e(100x100 at (50,0))：交集 50x100=5000，较小者面积=10000 → 0.5
        e = Placement(x=50, y=0, width=100, height=100, scale=1.0)
        assert a.overlap_ratio(e) == pytest.approx(0.5)


class TestPlacementConstraints:
    """PlacementConstraints 校验测试"""

    def test_constraints_validate(self):
        """默认参数与合理自定义参数应通过校验"""
        # 默认参数
        assert PlacementConstraints().validate() is True

        # 合理的自定义参数
        c = PlacementConstraints(
            margin_ratio=0.1,
            max_overlap_ratio=0.5,
            min_scale=0.8,
            max_scale=1.5,
            max_attempts=100,
        )
        assert c.validate() is True

    def test_constraints_invalid(self):
        """无效参数应返回 False"""
        # margin_ratio 过大 / 为负
        assert PlacementConstraints(margin_ratio=0.5).validate() is False
        assert PlacementConstraints(margin_ratio=-0.1).validate() is False
        # max_overlap_ratio 越界
        assert PlacementConstraints(max_overlap_ratio=1.0).validate() is False
        assert PlacementConstraints(max_overlap_ratio=-0.1).validate() is False
        # min_scale > max_scale
        assert PlacementConstraints(min_scale=2.0, max_scale=1.0).validate() is False
        # min_scale <= 0
        assert PlacementConstraints(min_scale=0.0, max_scale=1.0).validate() is False
        # max_attempts <= 0
        assert PlacementConstraints(max_attempts=0).validate() is False


class TestSmartPlacementStrategy:
    """SmartPlacementStrategy 放置策略测试"""

    @pytest.fixture
    def strategy(self):
        return SmartPlacementStrategy()

    def test_find_placement_basic(self, strategy):
        """基本放置：返回有效的 Placement"""
        result = strategy.find_placement(
            bg_width=500, bg_height=500,
            defect_width=100, defect_height=100,
        )
        assert result is not None
        assert isinstance(result, Placement)
        assert result.width > 0
        assert result.height > 0
        assert result.scale > 0

    def test_find_placement_within_bounds(self, strategy):
        """放置位置必须在背景范围内"""
        bg_w, bg_h = 500, 500
        result = strategy.find_placement(
            bg_width=bg_w, bg_height=bg_h,
            defect_width=80, defect_height=60,
        )
        assert result is not None
        assert result.x >= 0
        assert result.y >= 0
        assert result.x2 <= bg_w
        assert result.y2 <= bg_h

    def test_find_placement_with_existing(self, strategy):
        """有已有放置时，新放置不与之严重重叠"""
        random.seed(42)
        existing = [Placement(x=0, y=0, width=100, height=100, scale=1.0)]
        result = strategy.find_placement(
            bg_width=500, bg_height=500,
            defect_width=80, defect_height=80,
            existing=existing,
        )
        assert result is not None
        # 与已有放置的重叠比例不超过 max_overlap_ratio（默认 0.3）
        assert result.overlap_ratio(existing[0]) <= strategy.constraints.max_overlap_ratio + 1e-6

    def test_find_placement_too_large(self, strategy):
        """缺陷比背景大时返回 None"""
        result = strategy.find_placement(
            bg_width=100, bg_height=100,
            defect_width=200, defect_height=200,
        )
        assert result is None

    def test_find_placement_auto_scale(self, strategy):
        """缺陷过大（超过背景短边 50%）但小于背景时自动缩放"""
        # bg 100x100, max_defect_size=50, defect=70 > 50 触发自动缩放到 50
        result = strategy.find_placement(
            bg_width=100, bg_height=100,
            defect_width=70, defect_height=70,
        )
        assert result is not None
        # 缩放后最大维度不超过 max_defect_size=50
        assert max(result.width, result.height) <= 50
        assert result.scale < 1.0

    def test_find_placement_no_valid_position(self, strategy):
        """所有候选都重叠时返回 None（构造极端场景）"""
        # bg 100x100, defect 80x80 自动缩放到 50x50
        # 已有放置覆盖整个背景，任何候选都会完全重叠
        existing = [Placement(x=0, y=0, width=100, height=100, scale=1.0)]
        result = strategy.find_placement(
            bg_width=100, bg_height=100,
            defect_width=80, defect_height=80,
            existing=existing,
        )
        assert result is None

    def test_find_placement_multiple(self, strategy):
        """连续放置多个缺陷，验证都不严重重叠"""
        random.seed(42)
        bg_w, bg_h = 1000, 1000
        placements = []
        for _ in range(8):
            p = strategy.find_placement(
                bg_width=bg_w, bg_height=bg_h,
                defect_width=50, defect_height=50,
                existing=placements,
            )
            if p is not None:
                placements.append(p)

        # 至少成功放置若干个
        assert len(placements) >= 3
        # 两两之间的重叠比例不超过 max_overlap_ratio
        for i in range(len(placements)):
            for j in range(i + 1, len(placements)):
                ratio = placements[i].overlap_ratio(placements[j])
                assert ratio <= strategy.constraints.max_overlap_ratio + 1e-6

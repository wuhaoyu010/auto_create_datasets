"""
CombinationTracker 与 SynthesisValidator 测试

验证组合去重跟踪器的标记/查询/重置/计数/顺序无关性，
以及合成验证器的边界、配对、class_name、坐标、面积等检查项。
"""
import pytest

from core.synthesis.tracker import CombinationTracker
from core.synthesis.validator import SynthesisValidator, ValidationResult


class TestCombinationTracker:
    """CombinationTracker 组合去重跟踪器测试"""

    def test_tracker_is_used_empty(self):
        """初始状态所有组合未使用"""
        tracker = CombinationTracker()
        assert tracker.is_used("bg_1", {"defect_1", "defect_2"}) is False
        assert tracker.is_used("bg_2", set()) is False

    def test_tracker_mark_used(self):
        """标记后is_used返回True"""
        tracker = CombinationTracker()
        tracker.mark_used("bg_1", {"defect_1", "defect_2"})
        assert tracker.is_used("bg_1", {"defect_1", "defect_2"}) is True

    def test_tracker_count(self):
        """验证count属性"""
        tracker = CombinationTracker()
        assert tracker.count == 0
        tracker.mark_used("bg_1", {"defect_1"})
        assert tracker.count == 1
        tracker.mark_used("bg_2", {"defect_1"})
        assert tracker.count == 2
        # 重复标记同一组合不应增加计数
        tracker.mark_used("bg_1", {"defect_1"})
        assert tracker.count == 2

    def test_tracker_reset(self):
        """重置后所有组合未使用"""
        tracker = CombinationTracker()
        tracker.mark_used("bg_1", {"defect_1"})
        tracker.mark_used("bg_2", {"defect_2"})
        assert tracker.count == 2
        tracker.reset()
        assert tracker.count == 0
        assert tracker.is_used("bg_1", {"defect_1"}) is False
        assert tracker.is_used("bg_2", {"defect_2"}) is False

    def test_tracker_different_order(self):
        """defect_ids顺序不同但内容相同，视为同一组合"""
        tracker = CombinationTracker()
        tracker.mark_used("bg_1", {"defect_1", "defect_2"})
        # set 本身无序，这里用不同的构造顺序验证key与顺序无关
        assert tracker.is_used("bg_1", {"defect_2", "defect_1"}) is True

    def test_tracker_different_bg(self):
        """不同背景的相同缺陷组合视为不同组合"""
        tracker = CombinationTracker()
        tracker.mark_used("bg_1", {"defect_1", "defect_2"})
        assert tracker.is_used("bg_2", {"defect_1", "defect_2"}) is False

    def test_tracker_different_defects(self):
        """相同背景的不同缺陷组合视为不同组合"""
        tracker = CombinationTracker()
        tracker.mark_used("bg_1", {"defect_1", "defect_2"})
        assert tracker.is_used("bg_1", {"defect_1", "defect_3"}) is False


class TestSynthesisValidator:
    """SynthesisValidator 合成验证器测试"""

    def test_validator_valid(self):
        """所有标注有效，返回valid=True"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {
                    "class_name": "smoke",
                    "bbox": [100, 100, 200, 200],
                }
            ],
        )
        assert result.valid is True
        assert result.errors == []
        assert result.warnings == []

    def test_validator_out_of_bounds(self):
        """标注超出背景范围"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=800,
            bg_height=600,
            annotations=[
                {
                    "class_name": "smoke",
                    "bbox": [700, 500, 900, 700],  # 超出右下边界
                }
            ],
        )
        assert result.valid is False
        assert any("超出右下边界" in e for e in result.errors)

    def test_validator_count_mismatch(self):
        """标注数量与defect_ids不匹配"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {"class_name": "smoke", "bbox": [100, 100, 200, 200]},
            ],
            defect_ids=["d1", "d2"],  # 期望2个，实际1个
        )
        assert result.valid is False
        assert any("不匹配" in e for e in result.errors)

    def test_validator_empty_class_name(self):
        """class_name为空"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {"class_name": "", "bbox": [100, 100, 200, 200]},
            ],
        )
        assert result.valid is False
        assert any("class_name为空" in e for e in result.errors)

    def test_validator_invalid_coords(self):
        """x1>=x2或y1>=y2"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {"class_name": "smoke", "bbox": [200, 100, 100, 200]},  # x1 > x2
            ],
        )
        assert result.valid is False
        assert any("坐标不合理" in e for e in result.errors)

    def test_validator_zero_area(self):
        """面积为0（x1==x2导致零宽度，应被判为无效）"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {"class_name": "smoke", "bbox": [100, 100, 100, 200]},  # x1==x2, 零面积
            ],
        )
        assert result.valid is False

    def test_validator_small_area_warning(self):
        """面积过小产生警告但不影响valid"""
        validator = SynthesisValidator()
        # 面积 = 5*5 = 25 < 100，会产生警告
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {"class_name": "smoke", "bbox": [100, 100, 105, 105]},
            ],
        )
        assert result.valid is True
        assert len(result.warnings) > 0
        assert any("面积过小" in w for w in result.warnings)

    def test_validator_missing_bbox(self):
        """bbox缺失"""
        validator = SynthesisValidator()
        result = validator.validate(
            bg_width=1920,
            bg_height=1080,
            annotations=[
                {"class_name": "smoke"},  # 无bbox
            ],
        )
        assert result.valid is False
        assert any("bbox缺失" in e for e in result.errors)

"""
SynthesisComposer 合成编排器测试

验证合成编排器的核心行为：
- 单个/多个缺陷合成
- 合成后图像 shape 保持一致
- 标注 bbox 在背景范围内且格式正确
- 验证结果 ValidationResult 正确返回
- 极端场景（缺陷比背景大）不报错
- Alpha 混合：完全不透明覆盖、半透明混合
- placements 包含完整的放置信息
"""
import random

import cv2
import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("numpy")

from core.synthesis.composer import (
    DefectPlacement,
    SynthesisComposer,
    SynthesisResult,
)
from core.synthesis.placement.strategy import Placement
from core.synthesis.validator import ValidationResult


@pytest.fixture
def composer():
    return SynthesisComposer()


@pytest.fixture
def background():
    # 200x200 的 BGR 灰色背景
    return np.full((200, 200, 3), 128, dtype=np.uint8)


@pytest.fixture
def defect_png():
    # 30x30 的 BGRA 红色缺陷（完全不透明）
    img = np.zeros((30, 30, 4), dtype=np.uint8)
    img[:, :, 0] = 0      # B
    img[:, :, 1] = 0      # G
    img[:, :, 2] = 255    # R
    img[:, :, 3] = 255    # A
    return img


@pytest.fixture
def defect_png_semi():
    # 30x30 的 BGRA 绿色缺陷（半透明）
    img = np.zeros((30, 30, 4), dtype=np.uint8)
    img[:, :, 1] = 255    # G
    img[:, :, 3] = 128    # 半透明
    return img


class TestSynthesisComposer:
    """SynthesisComposer 合成编排器测试"""

    def test_compose_single_defect(self, composer, background, defect_png):
        """合成单个缺陷，验证返回的 SynthesisResult"""
        random.seed(42)
        result = composer.compose(
            background,
            [("defect_1", defect_png, "scratch")],
        )

        assert isinstance(result, SynthesisResult)
        assert result.success is True
        assert result.error is None
        assert result.bg_width == 200
        assert result.bg_height == 200
        assert len(result.annotations) == 1
        assert len(result.placements) == 1
        assert result.image.shape == (200, 200, 3)

    def test_compose_multiple_defects(self, composer, background, defect_png):
        """合成多个缺陷，验证 annotations 数量"""
        random.seed(42)
        defects = [
            ("defect_1", defect_png, "scratch"),
            ("defect_2", defect_png, "dent"),
            ("defect_3", defect_png, "rust"),
        ]
        result = composer.compose(background, defects)

        assert result.success is True
        # 200x200 背景 + 30x30 缺陷，3 个应都能放置
        assert len(result.annotations) == 3
        assert len(result.placements) == 3
        # 验证 defect_id 与 class_name 对应
        ids = [p.defect_id for p in result.placements]
        assert ids == ["defect_1", "defect_2", "defect_3"]
        classes = [p.class_name for p in result.placements]
        assert classes == ["scratch", "dent", "rust"]

    def test_compose_preserves_bg_shape(self, composer, background, defect_png):
        """合成后图像 shape 与背景一致"""
        random.seed(42)
        result = composer.compose(
            background,
            [("defect_1", defect_png, "scratch")],
        )
        assert result.image.shape == background.shape
        assert result.image.shape[:2] == (result.bg_height, result.bg_width)

    def test_compose_annotations_valid(self, composer, background, defect_png):
        """标注 bbox 在背景范围内"""
        random.seed(42)
        result = composer.compose(
            background,
            [
                ("defect_1", defect_png, "scratch"),
                ("defect_2", defect_png, "dent"),
            ],
        )

        for ann in result.annotations:
            bbox = ann["bbox"]
            assert len(bbox) == 4
            x1, y1, x2, y2 = bbox
            assert 0 <= x1 <= result.bg_width
            assert 0 <= y1 <= result.bg_height
            assert 0 <= x2 <= result.bg_width
            assert 0 <= y2 <= result.bg_height

    def test_compose_validation(self, composer, background, defect_png):
        """验证返回的 validation 结果"""
        random.seed(42)
        result = composer.compose(
            background,
            [("defect_1", defect_png, "scratch")],
        )

        assert result.validation is not None
        assert isinstance(result.validation, ValidationResult)
        # 正常合成应通过验证
        assert result.validation.valid is True
        assert len(result.validation.errors) == 0

    def test_compose_no_valid_placement(self, composer, background):
        """极端场景：缺陷比背景大，验证部分缺陷被跳过但不报错"""
        random.seed(42)
        # 300x300 的缺陷比 200x200 背景大
        big_defect = np.zeros((300, 300, 4), dtype=np.uint8)
        big_defect[:, :, 3] = 255

        result = composer.compose(
            background,
            [
                ("big_1", big_defect, "scratch"),
                ("big_2", big_defect, "dent"),
            ],
        )

        # 不应抛出异常
        assert isinstance(result, SynthesisResult)
        assert result.success is True
        # 缺陷太大无法放置，placements 应为空
        assert len(result.placements) == 0
        assert len(result.annotations) == 0

    def test_alpha_blend_full_opacity(self, composer):
        """完全不透明的前景完全覆盖背景 ROI"""
        # 灰色背景 BGRA
        bg = np.full((100, 100, 4), 128, dtype=np.uint8)
        bg[:, :, 3] = 255

        # 红色完全不透明前景
        fg = np.zeros((20, 20, 4), dtype=np.uint8)
        fg[:, :, 2] = 255  # R
        fg[:, :, 3] = 255  # 完全不透明

        result = composer._alpha_blend(bg, fg, 10, 10)

        # ROI 区域应完全变成红色
        roi = result[10:30, 10:30]
        assert np.all(roi[:, :, 0] == 0)    # B
        assert np.all(roi[:, :, 1] == 0)    # G
        assert np.all(roi[:, :, 2] == 255)  # R
        # ROI 外应保持灰色
        assert np.all(result[0:10, 0:10, 0] == 128)

    def test_alpha_blend_semi_opacity(self, composer):
        """半透明前景正确混合"""
        # 灰色背景 BGRA (128, 128, 128)
        bg = np.full((100, 100, 4), 128, dtype=np.uint8)
        bg[:, :, 3] = 255

        # 绿色半透明前景 (0, 255, 0, 128)
        fg = np.zeros((20, 20, 4), dtype=np.uint8)
        fg[:, :, 1] = 255  # G
        fg[:, :, 3] = 128  # 半透明

        result = composer._alpha_blend(bg, fg, 10, 10)

        # alpha = 128/255 ≈ 0.502
        # B = 0*0.502 + 128*0.498 ≈ 64
        # G = 255*0.502 + 128*0.498 ≈ 192
        # R = 0*0.502 + 128*0.498 ≈ 64
        roi = result[10:30, 10:30]
        alpha = 128 / 255.0
        expected_b = int(0 * alpha + 128 * (1 - alpha))
        expected_g = int(255 * alpha + 128 * (1 - alpha))
        expected_r = int(0 * alpha + 128 * (1 - alpha))

        assert np.all(roi[:, :, 0] == pytest.approx(expected_b, abs=1))
        assert np.all(roi[:, :, 1] == pytest.approx(expected_g, abs=1))
        assert np.all(roi[:, :, 2] == pytest.approx(expected_r, abs=1))

    def test_compose_bbox_coords(self, composer, background, defect_png):
        """验证 bbox 坐标是 [x1, y1, x2, y2] 格式且 x1<x2, y1<y2"""
        random.seed(42)
        result = composer.compose(
            background,
            [
                ("defect_1", defect_png, "scratch"),
                ("defect_2", defect_png, "dent"),
            ],
        )

        assert len(result.annotations) >= 1
        for ann in result.annotations:
            bbox = ann["bbox"]
            assert len(bbox) == 4
            x1, y1, x2, y2 = bbox
            assert x1 < x2
            assert y1 < y2
            # 面积应大于 0
            area = (x2 - x1) * (y2 - y1)
            assert area > 0

    def test_compose_placements_info(self, composer, background, defect_png):
        """验证 placements 包含 defect_id, class_name, placement 信息"""
        random.seed(42)
        result = composer.compose(
            background,
            [("defect_1", defect_png, "scratch")],
        )

        assert len(result.placements) == 1
        dp = result.placements[0]
        assert isinstance(dp, DefectPlacement)
        assert dp.defect_id == "defect_1"
        assert dp.class_name == "scratch"
        assert isinstance(dp.placement, Placement)
        # placement 的几何属性
        assert dp.placement.width > 0
        assert dp.placement.height > 0
        assert dp.placement.scale > 0
        # annotation 与 placement 的 bbox 一致
        assert dp.annotation["defect_id"] == "defect_1"
        assert dp.annotation["class_name"] == "scratch"
        expected_bbox = list(dp.placement.to_bbox())
        assert dp.annotation["bbox"] == expected_bbox

    def test_compose_does_not_modify_background(self, composer, background, defect_png):
        """合成不应修改原始背景图"""
        random.seed(42)
        original = background.copy()
        composer.compose(background, [("defect_1", defect_png, "scratch")])
        assert np.array_equal(background, original)

    def test_compose_empty_defects(self, composer, background):
        """空缺陷列表应返回空结果"""
        result = composer.compose(background, [])

        assert result.success is True
        assert len(result.annotations) == 0
        assert len(result.placements) == 0
        assert result.image.shape == background.shape


class TestSeamlessBlend:
    """泊松融合（blend_mode='seamless'）测试

    验证：
    - seamless 模式下合成成功，shape 保持一致
    - seamless 与 alpha 模式产出不同（证明融合生效）
    - 色调匹配 _color_match 返回正确 shape/dtype
    - mask 全黑时 fallback 到 alpha 混合不报错
    - 越界 ROI 不报错
    """

    def test_seamless_compose_basic(self, composer, background, defect_png):
        """seamless 模式下基本合成成功"""
        random.seed(42)
        result = composer.compose(
            background,
            [("defect_1", defect_png, "scratch")],
            blend_mode="seamless",
        )

        assert isinstance(result, SynthesisResult)
        assert result.success is True
        assert result.image.shape == (200, 200, 3)
        assert len(result.annotations) == 1
        assert len(result.placements) == 1

    def test_seamless_preserves_bg_shape_bgr(self, composer, defect_png):
        """seamless 模式下 BGR 3 通道背景 shape 保持"""
        random.seed(42)
        bg = np.full((150, 150, 3), 100, dtype=np.uint8)
        result = composer.compose(
            bg,
            [("d1", defect_png, "scratch")],
            blend_mode="seamless",
        )
        assert result.image.shape == (150, 150, 3)

    def test_seamless_preserves_bg_shape_bgra(self, composer, defect_png):
        """seamless 模式下 BGRA 4 通道背景 shape 保持"""
        random.seed(42)
        bg = np.full((150, 150, 4), 100, dtype=np.uint8)
        bg[:, :, 3] = 255
        result = composer.compose(
            bg,
            [("d1", defect_png, "scratch")],
            blend_mode="seamless",
        )
        assert result.image.shape == (150, 150, 4)

    def test_seamless_differs_from_alpha(self, composer, background, defect_png):
        """seamless 与 alpha 模式产出不同（证明融合生效）

        在自然图像背景上，泊松融合会改变边缘像素的梯度，
        产出应与简单 alpha 混合有差异。
        """
        random.seed(42)
        # 用渐变背景而非纯色，让 seamlessClone 有梯度可融合
        bg = np.zeros((200, 200, 3), dtype=np.uint8)
        for i in range(200):
            bg[:, i] = i  # 水平渐变

        result_alpha = composer.compose(
            bg.copy(),
            [("d1", defect_png, "scratch")],
            blend_mode="alpha",
        )
        random.seed(42)  # 同样的随机种子保证 placement 一致
        result_seamless = composer.compose(
            bg.copy(),
            [("d1", defect_png, "scratch")],
            blend_mode="seamless",
        )

        # placement 应一致（相同种子）
        assert result_alpha.placements[0].placement.x == result_seamless.placements[0].placement.x
        assert result_alpha.placements[0].placement.y == result_seamless.placements[0].placement.y

        # 图像应有差异（seamlessClone 会改变融合区域的梯度）
        assert not np.array_equal(result_alpha.image, result_seamless.image)

    def test_color_match_returns_valid_image(self, composer):
        """_color_match 返回与输入同 shape/dtype 的 BGR 图像"""
        src = np.full((30, 30, 3), 200, dtype=np.uint8)  # 亮源图
        dst = np.full((30, 30, 3), 50, dtype=np.uint8)   # 暗目标
        mask = np.full((30, 30), 255, dtype=np.uint8)

        matched = composer._color_match(src, dst, mask)

        assert matched.shape == src.shape
        assert matched.dtype == np.uint8
        # 匹配后 src 亮度应向 dst 靠拢（变暗）
        src_mean = src.mean()
        matched_mean = matched.mean()
        assert matched_mean < src_mean

    def test_color_match_small_mask_noop(self, composer):
        """mask 区域过小时 _color_match 返回原图（不匹配）"""
        src = np.full((30, 30, 3), 200, dtype=np.uint8)
        dst = np.full((30, 30, 3), 50, dtype=np.uint8)
        # mask 几乎全黑，有效像素 < 10
        mask = np.zeros((30, 30), dtype=np.uint8)
        mask[0, 0] = 255  # 只有 1 个像素

        matched = composer._color_match(src, dst, mask)
        # 应返回原图（未做匹配）
        assert np.array_equal(matched, src)

    def test_seamless_blend_mask_all_black_fallback(self, composer):
        """_seamless_blend 在 mask 全黑时 fallback 到 alpha 混合不报错"""
        bg = np.full((100, 100, 3), 128, dtype=np.uint8)
        # 完全透明的缺陷（alpha 全 0）
        fg = np.zeros((20, 20, 4), dtype=np.uint8)
        # alpha 全 0，腐蚀后 mask 全黑

        result = composer._seamless_blend(bg, fg, 10, 10)
        # 应返回背景图（fallback 到 alpha 混合，但 alpha=0 所以无变化）
        assert result.shape == bg.shape
        assert np.array_equal(result, bg)

    def test_seamless_blend_out_of_bounds(self, composer):
        """_seamless_blend 越界 ROI 不报错"""
        bg = np.full((50, 50, 3), 128, dtype=np.uint8)
        fg = np.zeros((30, 30, 4), dtype=np.uint8)
        fg[:, :, 2] = 255  # R
        fg[:, :, 3] = 255

        # 完全越界
        result = composer._seamless_blend(bg, fg, 100, 100)
        assert result.shape == bg.shape
        assert np.array_equal(result, bg)

    def test_seamless_multiple_defects(self, composer, background, defect_png):
        """seamless 模式下多缺陷合成"""
        random.seed(42)
        defects = [
            ("d1", defect_png, "scratch"),
            ("d2", defect_png, "dent"),
            ("d3", defect_png, "rust"),
        ]
        result = composer.compose(
            background, defects, blend_mode="seamless"
        )

        assert result.success is True
        assert len(result.annotations) == 3
        assert result.image.shape == (200, 200, 3)

    def test_seamless_preserves_warm_colors(self, composer):
        """seamless 模式下暖色缺陷在冷色背景上颜色不严重偏蓝

        使用带内部梯度的红色缺陷（模拟真实火焰纹理），
        验证合成后缺陷区域仍保持暖色调（R > B）。
        Poisson 融合保持的是梯度（相对差异），有梯度的缺陷
        才能保留其颜色特征。
        """
        random.seed(42)
        # 蓝色渐变背景（B 通道高，R/G 通道低）
        bg = np.zeros((200, 200, 3), dtype=np.uint8)
        for i in range(200):
            bg[:, i, 0] = 200  # B 高
            bg[:, i, 1] = 50   # G 低
            bg[:, i, 2] = 30   # R 低

        # 带径向渐变的红色缺陷（模拟火焰：中心亮、边缘暗）
        # 真实缺陷有内部梯度，Poisson 融合能保留这些梯度
        h, w = 40, 40
        cy, cx = h // 2, w // 2
        yy, xx = np.ogrid[:h, :w]
        dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        max_dist = np.sqrt(cy ** 2 + cx ** 2)
        # 亮度从中心 255 到边缘 100
        brightness = np.clip(255 - dist / max_dist * 155, 100, 255).astype(np.uint8)

        defect = np.zeros((h, w, 4), dtype=np.uint8)
        defect[:, :, 0] = 0          # B=0
        defect[:, :, 1] = brightness // 3  # G 少量（火焰偏黄）
        defect[:, :, 2] = brightness  # R 主导
        defect[:, :, 3] = 255        # 完全不透明

        result = composer.compose(
            bg.copy(),
            [("d1", defect, "fire")],
            blend_mode="seamless",
        )

        assert result.success is True
        assert len(result.placements) == 1

        # 提取缺陷放置区域
        p = result.placements[0].placement
        roi = result.image[p.y:p.y + p.height, p.x:p.x + p.width]

        # 缺陷区域 R 均值应大于 B 均值（保持暖色调，不变蓝）
        roi_r_mean = roi[:, :, 2].mean()
        roi_b_mean = roi[:, :, 0].mean()
        assert roi_r_mean > roi_b_mean, (
            f"色彩失真：缺陷区域 B({roi_b_mean:.1f}) > R({roi_r_mean:.1f})，"
            f"暖色变成了冷色"
        )

    def test_color_match_partial_strength(self, composer):
        """部分匹配强度下，L 通道变化幅度小于全量匹配

        通过对比 _color_match 输出与原始 src 的差异，验证部分匹配
        不会将亮度完全拉到背景水平。
        """
        # 亮源图（L≈200），暗目标（L≈50）
        src = np.full((30, 30, 3), 200, dtype=np.uint8)
        dst = np.full((30, 30, 3), 50, dtype=np.uint8)
        mask = np.full((30, 30), 255, dtype=np.uint8)

        matched = composer._color_match(src, dst, mask)

        # 部分匹配（strength=0.6）：matched 应介于 src 和 dst 之间
        # 不会完全拉到 dst 的亮度水平
        src_lab = cv2.cvtColor(src, cv2.COLOR_BGR2LAB)
        matched_lab = cv2.cvtColor(matched, cv2.COLOR_BGR2LAB)
        dst_lab = cv2.cvtColor(dst, cv2.COLOR_BGR2LAB)

        src_l_mean = src_lab[:, :, 0].mean()
        matched_l_mean = matched_lab[:, :, 0].mean()
        dst_l_mean = dst_lab[:, :, 0].mean()

        # matched 亮度应向 dst 靠拢但未达到 dst
        assert matched_l_mean < src_l_mean, "匹配后应变暗"
        assert matched_l_mean > dst_l_mean, (
            f"部分匹配不应将亮度完全拉到背景水平："
            f"matched={matched_l_mean:.1f}, dst={dst_l_mean:.1f}"
        )

    def test_color_match_high_saturation_preservation(self, composer):
        """高饱和度像素的色彩保护生效

        高饱和度（S>150）的像素应保留更多原始亮度，
        不被过度拉向背景亮度。
        """
        # 创建高饱和度红色源图（模拟火焰）
        src_hsv = np.zeros((30, 30, 3), dtype=np.uint8)
        src_hsv[:, :, 0] = 0    # H=0 (红色)
        src_hsv[:, :, 1] = 255  # S=255 (高饱和度)
        src_hsv[:, :, 2] = 200  # V=200 (高亮度)
        src = cv2.cvtColor(src_hsv, cv2.COLOR_HSV2BGR)

        # 暗背景
        dst = np.full((30, 30, 3), 30, dtype=np.uint8)
        mask = np.full((30, 30), 255, dtype=np.uint8)

        matched = composer._color_match(src, dst, mask)

        # 高饱和度区域的亮度应保留较多（>50% 原始亮度）
        src_lab = cv2.cvtColor(src, cv2.COLOR_BGR2LAB)
        matched_lab = cv2.cvtColor(matched, cv2.COLOR_BGR2LAB)

        src_l = src_lab[:, :, 0].astype(np.float32)
        matched_l = matched_lab[:, :, 0].astype(np.float32)

        # 高饱和度像素的保留比例
        preservation_ratio = matched_l.mean() / src_l.mean()
        assert preservation_ratio > 0.5, (
            f"高饱和度像素亮度保留不足："
            f"ratio={preservation_ratio:.2f}（应 > 0.5）"
        )


class TestSynthesisConfigBlendMode:
    """SynthesisConfig 的 blend_mode 序列化测试"""

    def test_config_blend_mode_default(self):
        from core.batch_job.models import SynthesisConfig

        config = SynthesisConfig()
        assert config.blend_mode is None

        # 序列化/反序列化
        j = config.to_json()
        config2 = SynthesisConfig.from_json(j)
        assert config2.blend_mode is None

    def test_config_blend_mode_seamless(self):
        from core.batch_job.models import SynthesisConfig

        config = SynthesisConfig(blend_mode="seamless")
        j = config.to_json()
        config2 = SynthesisConfig.from_json(j)
        assert config2.blend_mode == "seamless"

    def test_config_blend_mode_backward_compat(self):
        """旧 config JSON（无 blend_mode 字段）能正确反序列化"""
        from core.batch_job.models import SynthesisConfig
        import json

        old_json = json.dumps({
            "target_count": 50,
            "multi_defect": True,
            "max_defects_per_image": 2,
            "aug_preset": "random",
            "enable_review": False,
            "enable_auto_filter": False,
            "export_formats": ["yolo"],
        })
        config = SynthesisConfig.from_json(old_json)
        assert config.blend_mode is None  # 向后兼容默认 None


class MockAnyDoorBackend:
    """模拟 AnyDoor 后端，用于 quality 模式测试

    模拟 insert() 接口：返回背景图副本，在 bbox 区域填充缺陷的 BGR 均值，
    用于验证 composer 正确调用了 anydoor_backend.insert。
    """

    def __init__(self):
        self.insert_called = False
        self.last_placement = None
        self.last_config = None
        self.fail_next = False  # 设置为 True 时下次调用抛异常

    def insert(self, background, object_img, placement, config):
        self.insert_called = True
        self.last_placement = placement
        self.last_config = config

        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("mock anydoor inference failure")

        # 返回背景图副本，在 bbox 区域填充缺陷 BGR 均值（模拟重绘）
        result = background.copy()
        bbox = placement.get("bbox", [0, 0, object_img.shape[1], object_img.shape[0]])
        x, y, w, h = [int(v) for v in bbox]
        # 裁剪到有效范围
        x1 = max(0, x)
        y1 = max(0, y)
        x2 = min(result.shape[1], x + w)
        y2 = min(result.shape[0], y + h)
        if x2 > x1 and y2 > y1:
            # 用缺陷的 BGR 均值填充（模拟 AnyDoor 重绘结果）
            if object_img.shape[2] == 4:
                mean_color = object_img[:, :, :3].mean(axis=(0, 1)).astype(np.uint8)
            else:
                mean_color = object_img.mean(axis=(0, 1)).astype(np.uint8)
            result[y1:y2, x1:x2] = mean_color
        mask = np.zeros(result.shape[:2], dtype=np.uint8)
        mask[y1:y2, x1:x2] = 255
        return result, mask


class TestQualityMode:
    """AnyDoor 高质量模式（compose_mode='quality'）测试

    验证：
    - quality 模式无 AnyDoor 后端时 fallback 到 seamless
    - quality 模式有 AnyDoor 后端时正确调用 _anydoor_insert
    - _anydoor_insert 推理失败时 fallback 到 _seamless_blend
    - quality 模式下 BGR/BGRA 背景 shape 保持
    - set_anydoor_backend 注入后端
    - quality 模式多缺陷合成
    """

    def test_quality_fallback_to_seamless_when_no_backend(
        self, composer, background, defect_png
    ):
        """quality 模式但无 AnyDoor 后端时 fallback 到 seamless 不报错"""
        random.seed(42)
        # 不注入 anydoor_backend
        result = composer.compose(
            background,
            [("d1", defect_png, "scratch")],
            compose_mode="quality",
        )
        assert result.success is True
        assert result.image.shape == (200, 200, 3)
        assert len(result.annotations) == 1

    def test_quality_calls_anydoor_insert(self, composer, background, defect_png):
        """quality 模式有 AnyDoor 后端时调用 _anydoor_insert"""
        random.seed(42)
        mock_backend = MockAnyDoorBackend()
        composer.set_anydoor_backend(mock_backend)

        result = composer.compose(
            background,
            [("d1", defect_png, "scratch")],
            compose_mode="quality",
        )

        assert result.success is True
        assert mock_backend.insert_called is True
        # 验证 placement 传递正确
        assert "bbox" in mock_backend.last_placement
        assert len(mock_backend.last_placement["bbox"]) == 4
        # 验证 config 传递正确
        assert "guidance_scale" in mock_backend.last_config
        assert "ddim_steps" in mock_backend.last_config
        assert "control_strength" in mock_backend.last_config

    def test_quality_anydoor_failure_fallback_to_seamless(
        self, composer, background, defect_png
    ):
        """_anydoor_insert 推理失败时 fallback 到 _seamless_blend 不报错"""
        random.seed(42)
        mock_backend = MockAnyDoorBackend()
        mock_backend.fail_next = True  # 下次 insert 抛异常
        composer.set_anydoor_backend(mock_backend)

        result = composer.compose(
            background,
            [("d1", defect_png, "scratch")],
            compose_mode="quality",
        )

        # 推理失败后应 fallback 到 seamless，合成仍成功
        assert result.success is True
        assert result.image.shape == (200, 200, 3)
        assert len(result.annotations) == 1
        # insert 被调用过（虽然失败了）
        assert mock_backend.insert_called is True

    def test_quality_preserves_bgr_shape(self, composer, defect_png):
        """quality 模式下 BGR 3 通道背景 shape 保持"""
        random.seed(42)
        mock_backend = MockAnyDoorBackend()
        composer.set_anydoor_backend(mock_backend)

        bg = np.full((150, 150, 3), 100, dtype=np.uint8)
        result = composer.compose(
            bg,
            [("d1", defect_png, "scratch")],
            compose_mode="quality",
        )
        assert result.image.shape == (150, 150, 3)

    def test_quality_preserves_bgra_shape(self, composer, defect_png):
        """quality 模式下 BGRA 4 通道背景 shape 保持"""
        random.seed(42)
        mock_backend = MockAnyDoorBackend()
        composer.set_anydoor_backend(mock_backend)

        bg = np.full((150, 150, 4), 100, dtype=np.uint8)
        bg[:, :, 3] = 255
        result = composer.compose(
            bg,
            [("d1", defect_png, "scratch")],
            compose_mode="quality",
        )
        assert result.image.shape == (150, 150, 4)

    def test_set_anydoor_backend(self, composer):
        """set_anydoor_backend 能注入后端"""
        mock_backend = MockAnyDoorBackend()
        assert composer._anydoor_backend is None
        composer.set_anydoor_backend(mock_backend)
        assert composer._anydoor_backend is mock_backend

    def test_quality_multiple_defects(self, composer, background, defect_png):
        """quality 模式下多缺陷合成"""
        random.seed(42)
        mock_backend = MockAnyDoorBackend()
        composer.set_anydoor_backend(mock_backend)

        defects = [
            ("d1", defect_png, "scratch"),
            ("d2", defect_png, "dent"),
            ("d3", defect_png, "rust"),
        ]
        result = composer.compose(
            background, defects, compose_mode="quality"
        )

        assert result.success is True
        assert len(result.annotations) == 3
        assert len(result.placements) == 3
        assert result.image.shape == (200, 200, 3)
        # AnyDoor 应被调用 3 次
        assert mock_backend.insert_called is True

    def test_quality_differs_from_fast(self, composer, background):
        """quality 模式与 fast 模式产出不同（证明 AnyDoor 生效）"""
        random.seed(42)
        # 用渐变背景让差异更明显
        bg = np.zeros((200, 200, 3), dtype=np.uint8)
        for i in range(200):
            bg[:, i] = i

        # 用多色缺陷：左半红右半蓝，均值是紫色
        # alpha 混合保留原色（红/蓝），mock 填充均值（紫色），结果不同
        multi_defect = np.zeros((30, 30, 4), dtype=np.uint8)
        multi_defect[:, :15, 2] = 255  # 左半红
        multi_defect[:, 15:, 0] = 255  # 右半蓝
        multi_defect[:, :, 3] = 255    # 完全不透明

        # fast + alpha 模式
        random.seed(42)
        result_fast = composer.compose(
            bg.copy(),
            [("d1", multi_defect, "scratch")],
            blend_mode="alpha",
            compose_mode="fast",
        )

        # quality 模式（用 mock backend 产生不同结果）
        random.seed(42)
        mock_backend = MockAnyDoorBackend()
        composer.set_anydoor_backend(mock_backend)
        result_quality = composer.compose(
            bg.copy(),
            [("d1", multi_defect, "scratch")],
            compose_mode="quality",
        )

        # placement 应一致（相同种子）
        assert (
            result_fast.placements[0].placement.x
            == result_quality.placements[0].placement.x
        )
        # 图像应有差异（mock 返回均值填充=紫色，alpha 保留红蓝色块）
        assert not np.array_equal(result_fast.image, result_quality.image)


class TestSynthesisConfigComposeMode:
    """SynthesisConfig 的 compose_mode 序列化测试"""

    def test_config_compose_mode_default(self):
        from core.batch_job.models import SynthesisConfig

        config = SynthesisConfig()
        assert config.compose_mode is None

        j = config.to_json()
        config2 = SynthesisConfig.from_json(j)
        assert config2.compose_mode is None

    def test_config_compose_mode_quality(self):
        from core.batch_job.models import SynthesisConfig

        config = SynthesisConfig(compose_mode="quality")
        j = config.to_json()
        config2 = SynthesisConfig.from_json(j)
        assert config2.compose_mode == "quality"

    def test_config_compose_mode_backward_compat(self):
        """旧 config JSON（无 compose_mode 字段）能正确反序列化"""
        from core.batch_job.models import SynthesisConfig
        import json

        old_json = json.dumps({
            "target_count": 50,
            "multi_defect": True,
            "max_defects_per_image": 2,
            "aug_preset": "random",
            "enable_review": False,
            "enable_auto_filter": False,
            "export_formats": ["yolo"],
            "blend_mode": "seamless",
        })
        config = SynthesisConfig.from_json(old_json)
        assert config.compose_mode is None  # 向后兼容默认 None
        assert config.blend_mode == "seamless"  # 已有字段保持

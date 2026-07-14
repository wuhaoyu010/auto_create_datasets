"""
composer - 合成编排器

将缺陷样本（BGRA PNG）合成到背景图上，是合成引擎的核心编排器。
流程：
1. 对每个缺陷，使用 SmartPlacementStrategy 找到放置位置；
2. 缩放缺陷 PNG 到放置尺寸；
3. 根据融合模式选择 alpha 混合或泊松融合；
4. 生成标注（placement.to_bbox 作为 bbox）；
5. 调用 SynthesisValidator 验证合成结果。

支持两种融合模式：
- alpha: 简单 alpha 混合（默认，向后兼容）
- seamless: 色调匹配 + 泊松融合（cv2.seamlessClone），边缘自然过渡
"""
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

from core.logging_config import get_logger
from core.synthesis.placement.constraints import PlacementConstraints
from core.synthesis.placement.strategy import Placement, SmartPlacementStrategy
from core.synthesis.validator import SynthesisValidator, ValidationResult

logger = get_logger("core.synthesis.composer")


@dataclass
class DefectPlacement:
    """单个缺陷的放置信息"""

    defect_id: str
    class_name: str
    placement: Placement
    annotation: dict  # {"class_name": str, "bbox": [x1,y1,x2,y2], "defect_id": str}


@dataclass
class SynthesisResult:
    """合成结果"""

    image: np.ndarray              # 合成后的 BGR 图像
    annotations: list[dict]        # 标注列表
    placements: list[DefectPlacement]  # 放置详情
    bg_width: int
    bg_height: int
    success: bool = True
    error: Optional[str] = None
    validation: Optional[ValidationResult] = None


class SynthesisComposer:
    """合成编排器：将缺陷样本合成到背景图上"""

    def __init__(
        self,
        constraints: PlacementConstraints = None,
        anydoor_backend=None,
    ):
        """
        Args:
            constraints: 放置约束
            anydoor_backend: AnyDoor 后端实例（可选，由 worker 注入）。
                             compose_mode="quality" 时使用；None 则 fallback 到 seamless。
        """
        self.constraints = constraints or PlacementConstraints()
        self.strategy = SmartPlacementStrategy(self.constraints)
        self.validator = SynthesisValidator()
        self._anydoor_backend = anydoor_backend

    def set_anydoor_backend(self, backend) -> None:
        """注入 AnyDoor 后端（worker 懒加载后调用）"""
        self._anydoor_backend = backend

    def compose(
        self,
        background: np.ndarray,
        defects: list[tuple[str, np.ndarray, str]],
        # defects 每个元素是 (defect_id, defect_png_image, class_name)
        semantic_map: Optional[np.ndarray] = None,
        class_constraints: Optional[dict] = None,
        blend_mode: str = "alpha",
        compose_mode: str = "fast",
    ) -> SynthesisResult:
        """将多个缺陷合成到背景图上

        流程：
        1. 对每个缺陷，使用 SmartPlacementStrategy 找到放置位置；
        2. 缩放缺陷 PNG 到放置尺寸；
        3. 根据 compose_mode 选择融合方式：
           - fast + alpha: 简单 alpha 混合
           - fast + seamless: 色调匹配 + 泊松融合
           - quality: AnyDoor 模型重绘（fallback 到 seamless）
        4. 生成标注（placement.to_bbox 作为 bbox）；
        5. 验证合成结果。

        Args:
            background: 背景图（BGR 或 BGRA）
            defects: 缺陷列表 [(defect_id, defect_png(BGRA), class_name), ...]
            semantic_map: 语义分割图 [H, W] int32（ADE20K 类别索引），
                          用于配合 class_constraints 中的 allowed_regions 做区域约束；
                          None 表示不启用语义约束（向后兼容）
            class_constraints: 按缺陷类别的放置约束映射 {class_name: PlacementConstraints}；
                          若某类别在此映射中，使用其专属 constraints（含 allowed_regions）；
                          否则使用 composer 默认 constraints（无语义约束）
            blend_mode: 融合模式（仅 compose_mode="fast" 时生效），
                        "alpha"（简单 alpha 混合）或 "seamless"（色调匹配 + 泊松融合）
            compose_mode: 合成模式，"fast"（使用 blend_mode）或
                          "quality"（AnyDoor 重绘，忽略 blend_mode）

        Returns:
            SynthesisResult
        """
        bg_height, bg_width = background.shape[:2]

        # 复制背景图（不修改原图）
        result_image = background.copy()

        # 统一转为 4 通道 BGRA 以便处理
        was_3_channel = result_image.ndim == 3 and result_image.shape[2] == 3
        if was_3_channel:
            result_image = cv2.cvtColor(result_image, cv2.COLOR_BGR2BGRA)

        # seamless 和 quality 模式都需要 BGR 3通道背景图
        use_bgr_mode = blend_mode == "seamless" or compose_mode == "quality"
        blend_bgr = cv2.cvtColor(result_image, cv2.COLOR_BGRA2BGR) if use_bgr_mode else None

        # quality 模式但 AnyDoor 不可用时 fallback 到 seamless
        if compose_mode == "quality" and self._anydoor_backend is None:
            logger.warning(
                "compose_mode='quality' 但 AnyDoor 后端不可用，"
                "fallback 到 seamless 融合"
            )
            blend_mode = "seamless"

        placements: list[DefectPlacement] = []
        existing_placements: list[Placement] = []
        annotations: list[dict] = []

        for defect_id, defect_png, class_name in defects:
            # 获取缺陷尺寸
            d_h, d_w = defect_png.shape[:2]

            # 选择该类别的放置策略（支持 per-class 语义约束）
            if class_constraints and class_name in class_constraints:
                strategy = SmartPlacementStrategy(class_constraints[class_name])
            else:
                strategy = self.strategy

            # 找到放置位置
            placement = strategy.find_placement(
                bg_width=bg_width,
                bg_height=bg_height,
                defect_width=d_w,
                defect_height=d_h,
                existing=existing_placements,
                semantic_map=semantic_map,
            )

            if placement is None:
                # 找不到位置，跳过这个缺陷
                continue

            # 缩放缺陷 PNG 到放置尺寸
            scaled_defect = cv2.resize(defect_png, (placement.width, placement.height))

            if compose_mode == "quality" and self._anydoor_backend is not None:
                # AnyDoor 高质量重绘，失败时 fallback 到 seamless
                blend_bgr = self._anydoor_insert(
                    blend_bgr, scaled_defect, placement
                )
            elif blend_mode == "seamless":
                # 泊松融合（含色调匹配），失败时 fallback 到 alpha 混合
                blend_bgr = self._seamless_blend(
                    blend_bgr, scaled_defect, placement.x, placement.y
                )
            else:
                # Alpha 混合
                result_image = self._alpha_blend(
                    result_image, scaled_defect, placement.x, placement.y
                )

            # 记录放置
            existing_placements.append(placement)

            # 生成标注
            bbox = list(placement.to_bbox())
            annotation = {
                "class_name": class_name,
                "bbox": bbox,
                "defect_id": defect_id,
            }
            annotations.append(annotation)
            placements.append(DefectPlacement(
                defect_id=defect_id,
                class_name=class_name,
                placement=placement,
                annotation=annotation,
            ))

        # 最终结果统一
        if use_bgr_mode:
            result_image = cv2.cvtColor(blend_bgr, cv2.COLOR_BGR2BGRA)
            # 恢复原始通道数
            if was_3_channel:
                result_image = cv2.cvtColor(result_image, cv2.COLOR_BGRA2BGR)
        else:
            # 转回 BGR
            if was_3_channel and result_image.shape[2] == 4:
                result_image = cv2.cvtColor(result_image, cv2.COLOR_BGRA2BGR)

        # 验证（传入合成结果图像做全黑/极暗检查）
        defect_ids = [d[0] for d in defects]
        validation = self.validator.validate(
            bg_width, bg_height, annotations, defect_ids,
            image=result_image,
        )

        return SynthesisResult(
            image=result_image,
            annotations=annotations,
            placements=placements,
            bg_width=bg_width,
            bg_height=bg_height,
            success=True,
            validation=validation,
        )

    def _anydoor_insert(
        self,
        background_bgr: np.ndarray,
        defect_png: np.ndarray,
        placement: Placement,
    ) -> np.ndarray:
        """AnyDoor 高质量重绘

        调用 AnyDoor 模型在指定位置重绘缺陷，实现光照/色调一致性。
        AnyDoor 会根据参考图像（缺陷）和目标位置生成自然融合的结果。

        若 AnyDoor 推理失败，fallback 到泊松融合（seamless）。

        Args:
            background_bgr: BGR 背景图（3 通道，含已合成的前序缺陷）
            defect_png: BGRA 缺陷图（已缩放到 placement 尺寸）
            placement: 放置位置信息

        Returns:
            重绘后的 BGR 图像
        """
        try:
            placement_dict = {
                "bbox": [
                    placement.x,
                    placement.y,
                    placement.width,
                    placement.height,
                ]
            }
            config = {
                "guidance_scale": 4.5,
                "ddim_steps": 50,
                "control_strength": 1.0,
            }
            gen_image, _mask = self._anydoor_backend.insert(
                background_bgr, defect_png, placement_dict, config
            )
            # AnyDoor 返回的可能是 RGB 或 BGR，确保是 BGR
            if gen_image.shape[2] == 3 and gen_image.ndim == 3:
                # AnyDoorBackend 内部已处理颜色空间，返回 BGR
                return gen_image
            return gen_image
        except Exception as e:
            logger.warning("AnyDoor 推理失败，fallback 到泊松融合: %s", e)
            return self._seamless_blend(
                background_bgr, defect_png, placement.x, placement.y
            )

    def _seamless_blend(
        self,
        background_bgr: np.ndarray,
        foreground: np.ndarray,
        x: int,
        y: int,
    ) -> np.ndarray:
        """混合融合：色调匹配 + Alpha 内部 + Poisson 边界

        策略：
        1. 对缺陷做 LAB 色调匹配（部分匹配 + 高饱和度保护）
        2. Alpha 混合整个缺陷到背景（保留缺陷原始颜色）
        3. 仅对边界环做 seamlessClone（Poisson 融合实现边缘自然过渡）

        Poisson 融合保持的是梯度（相对差异）而非绝对颜色，
        对整个缺陷区域使用会导致颜色被背景拉偏（如火焰变蓝）。
        仅对边界环使用可在保持缺陷颜色的同时实现无缝边缘。

        Args:
            background_bgr: BGR 背景图（3 通道）
            foreground: BGRA 缺陷图（4 通道）
            x, y: 放置位置（左上角）

        Returns:
            融合后的 BGR 图像
        """
        bg_h, bg_w = background_bgr.shape[:2]
        fh, fw = foreground.shape[:2]

        # 计算有效 ROI
        x1 = max(0, x)
        y1 = max(0, y)
        x2 = min(bg_w, x + fw)
        y2 = min(bg_h, y + fh)

        if x2 <= x1 or y2 <= y1:
            return background_bgr

        # 提取前景 BGR 和 alpha mask
        if foreground.shape[2] == 4:
            fg_bgr = foreground[:, :, :3]
            alpha = foreground[:, :, 3]
        else:
            fg_bgr = foreground
            alpha = np.full((fh, fw), 255, dtype=np.uint8)

        # 裁剪到有效区域
        fx1 = x1 - x
        fy1 = y1 - y
        fx2 = fx1 + (x2 - x1)
        fy2 = fy1 + (y2 - y1)

        fg_bgr = fg_bgr[fy1:fy2, fx1:fx2]
        alpha = alpha[fy1:fy2, fx1:fx2]
        bg_roi = background_bgr[y1:y2, x1:x2]

        # Step 1: 色调匹配（LAB 空间 L 通道部分匹配 + 高饱和度保护）
        fg_matched = self._color_match(fg_bgr, bg_roi, alpha)

        # Step 2: Alpha 混合整个缺陷到背景（保留缺陷原始颜色）
        result = self._alpha_blend_bgr(
            background_bgr.copy(), fg_matched, alpha, x1, y1
        )

        # Step 3: 仅对边界环做 Poisson 融合（边缘自然过渡）
        # 腐蚀 alpha 得到内部 mask，相减得到边界环
        erode_kernel = np.ones((5, 5), np.uint8)
        interior_mask = cv2.erode(alpha, erode_kernel, iterations=3)
        boundary_mask = cv2.subtract(alpha, interior_mask)

        # seamlessClone 需要至少 1 像素内边距
        sc_kernel = np.ones((3, 3), np.uint8)
        sc_mask = cv2.erode(boundary_mask, sc_kernel, iterations=1)

        if sc_mask.max() == 0:
            # 边界环太小（缺陷过小），直接返回 alpha 混合结果
            return result

        # 计算边界环重心作为 seamlessClone 中心点
        moments = cv2.moments(sc_mask)
        if moments["m00"] == 0:
            return result

        cx = int(moments["m10"] / moments["m00"])
        cy = int(moments["m01"] / moments["m00"])
        center = (
            max(1, min(x1 + cx, bg_w - 2)),
            max(1, min(y1 + cy, bg_h - 2)),
        )

        # 提取 alpha 混合后的 ROI 作为 seamlessClone 的源
        # 源已经包含正确颜色的缺陷，Poisson 仅平滑边界过渡
        blended_roi = result[y1:y2, x1:x2]

        try:
            # seamlessClone(
            #   src: alpha 混合后的 ROI（颜色正确），
            #   dst: 原始背景，
            #   mask: 边界环（仅边缘区域），
            #   center: 边界环重心，
            #   flags: NORMAL_CLONE（保留源梯度）
            # )
            result = cv2.seamlessClone(
                blended_roi, background_bgr, sc_mask, center, cv2.NORMAL_CLONE
            )
            return result
        except cv2.error as e:
            logger.warning("seamlessClone 边界融合失败，使用 alpha 混合: %s", e)
            return result

    def _color_match(
        self,
        src: np.ndarray,
        dst: np.ndarray,
        mask: np.ndarray,
    ) -> np.ndarray:
        """LAB 色彩空间色调匹配（部分匹配 + 高饱和度保护）

        将 src 的亮度分布部分匹配到 dst（mask 覆盖区域的背景）。
        在 LAB 空间对 L 通道做均值/标准差线性变换，但仅应用部分强度，
        保留对象原始亮度特征。高饱和度像素（如火焰）额外降低匹配强度。

        Args:
            src: BGR 源图像（缺陷）
            dst: BGR 目标图像（背景 ROI）
            mask: src 的 alpha mask（255 为有效区域）

        Returns:
            色调匹配后的 BGR 图像
        """
        try:
            # 转 LAB
            src_lab = cv2.cvtColor(src, cv2.COLOR_BGR2LAB)
            dst_lab = cv2.cvtColor(dst, cv2.COLOR_BGR2LAB)

            # 对 L 通道做直方图匹配
            # 只对 mask 覆盖区域做匹配，但需要 dst 也有足够像素
            src_l = src_lab[:, :, 0]
            dst_l = dst_lab[:, :, 0]

            # 计算 src mask 区域和 dst 区域的均值和标准差
            mask_bool = mask > 127
            if mask_bool.sum() < 10:
                return src  # mask 区域太小，不做匹配

            src_mean = src_l[mask_bool].mean()
            src_std = src_l[mask_bool].std()
            dst_mean = dst_l.mean()
            dst_std = dst_l.std()

            # 避免除零
            if src_std < 1:
                src_std = 1

            # 部分匹配：strength=0.6，保留 40% 原始亮度
            # 避免全量匹配导致高亮对象（如火焰）在暗背景上严重变暗
            strength = 0.6
            src_l_float = src_l.astype(np.float32)
            src_l_matched_full = (src_l_float - src_mean) / src_std * dst_std + dst_mean
            src_l_matched = np.clip(
                src_l_float * (1.0 - strength) + src_l_matched_full * strength,
                0, 255
            ).astype(np.uint8)

            # 高饱和度像素保护：火焰、火花等高饱和度物体的颜色具有语义重要性，
            # 对这些像素降低色彩匹配强度，保留 70% 原始亮度
            src_hsv = cv2.cvtColor(src, cv2.COLOR_BGR2HSV)
            high_sat_mask = src_hsv[:, :, 1] > 150
            if high_sat_mask.any():
                src_l_matched[high_sat_mask] = np.clip(
                    src_l_matched[high_sat_mask].astype(np.float32) * 0.3
                    + src_l[high_sat_mask].astype(np.float32) * 0.7,
                    0, 255
                ).astype(np.uint8)

            src_lab[:, :, 0] = src_l_matched

            # 转回 BGR
            return cv2.cvtColor(src_lab, cv2.COLOR_LAB2BGR)
        except Exception as e:
            logger.warning("色调匹配失败，返回原图: %s", e)
            return src

    def _alpha_blend_bgr(
        self,
        background: np.ndarray,
        foreground: np.ndarray,
        alpha: np.ndarray,
        x: int,
        y: int,
    ) -> np.ndarray:
        """BGR 模式的 alpha 混合（seamless fallback 用）

        Args:
            background: BGR 背景图（3 通道）
            foreground: BGR 前景图（3 通道，已裁剪到有效区域）
            alpha: mask（与 foreground 同尺寸）
            x, y: 放置位置（左上角，已裁剪到有效区域）
        """
        bg_h, bg_w = background.shape[:2]
        fh, fw = foreground.shape[:2]

        x2 = min(bg_w, x + fw)
        y2 = min(bg_h, y + fh)

        roi = background[y:y2, x:x2]
        a = alpha[:y2-y, :x2-x].astype(np.float32) / 255.0
        a = a[:, :, np.newaxis]

        blended = (
            foreground[:y2-y, :x2-x].astype(np.float32) * a
            + roi.astype(np.float32) * (1.0 - a)
        ).astype(np.uint8)

        background[y:y2, x:x2] = blended
        return background

    def _alpha_blend(
        self,
        background: np.ndarray,
        foreground: np.ndarray,
        x: int,
        y: int,
    ) -> np.ndarray:
        """Alpha 混合：将前景（BGRA）混合到背景上

        使用前景的 alpha 通道作为混合权重：
            result = fg * alpha + bg * (1 - alpha)

        若前景超出背景范围（放置策略通常保证不会），会自动裁剪到有效区域。

        Args:
            background: 背景图（BGRA 或 BGR）
            foreground: 前景图（BGRA 或 BGR）
            x, y: 放置位置（左上角）

        Returns:
            混合后的图像（与 background 同通道数）
        """
        bg_h, bg_w = background.shape[:2]
        fh, fw = foreground.shape[:2]

        # 计算有效 ROI 区域，处理越界情况
        x1 = max(0, x)
        y1 = max(0, y)
        x2 = min(bg_w, x + fw)
        y2 = min(bg_h, y + fh)

        # 完全越界，直接返回
        if x2 <= x1 or y2 <= y1:
            return background

        # 前景中对应的区域
        fx1 = x1 - x
        fy1 = y1 - y
        fx2 = fx1 + (x2 - x1)
        fy2 = fy1 + (y2 - y1)

        fg_roi = foreground[fy1:fy2, fx1:fx2]
        roi = background[y1:y2, x1:x2]

        # 提取 alpha 通道
        if foreground.shape[2] == 4:
            alpha = fg_roi[:, :, 3:4].astype(np.float32) / 255.0
            fg_bgr = fg_roi[:, :, :3]
        else:
            alpha = np.ones((fg_roi.shape[0], fg_roi.shape[1], 1), dtype=np.float32)
            fg_bgr = fg_roi

        if roi.shape[2] == 4:
            roi_bgr = roi[:, :, :3]
        else:
            roi_bgr = roi

        # 混合: result = fg * alpha + bg * (1 - alpha)
        blended = (
            fg_bgr.astype(np.float32) * alpha
            + roi_bgr.astype(np.float32) * (1.0 - alpha)
        ).astype(np.uint8)

        # 写回
        if background.shape[2] == 4:
            background[y1:y2, x1:x2, :3] = blended
        else:
            background[y1:y2, x1:x2] = blended

        return background

# backend/core/plugins/anydoor_insert.py
from __future__ import annotations
from typing import Dict, Any, Optional, Tuple
import numpy as np
from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend


class AnyDoorInsertPlugin(PluginBase):
    """AnyDoor 对象插入插件"""

    plugin_type = "insert"
    plugin_name = "anydoor_insert"
    supported_templates = ["smoking", "smoke", "phone"]

    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在"""
        missing_fields = []
        error_message = None

        # 检查背景图引用
        background = context.get("background")
        if not background or not background.get("image_ref"):
            missing_fields.append("background.image_ref")

        # 检查对象 PNG 引用
        obj = context.get("object")
        if not obj or not obj.get("png_ref"):
            missing_fields.append("object.png_ref")

        # 注意：不检查 image_data/png_data，因为可能稍后从存储加载

        valid = len(missing_fields) == 0
        if not valid:
            error_message = f"Missing required fields: {', '.join(missing_fields)}"

        return ValidationResult(
            valid=valid,
            missing_fields=missing_fields,
            error_message=error_message
        )

    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """执行对象插入逻辑"""
        try:
            # 获取背景图和对象图
            background = context.get("background")
            obj = context.get("object")

            # 获取图像数据（假设已经从存储加载到内存）
            # 实际应用中可能需要从 MinIO 加载
            background_image = background.get("image_data")
            object_image = obj.get("png_data")

            if background_image is None or object_image is None:
                return PluginResult(
                    success=False,
                    error="Image data not loaded. Please load images from storage first."
                )

            # 获取或计算 placement
            placement = self._calculate_placement(context, background_image, object_image)

            # 准备配置
            config = {
                "template": context.template,
                "category": obj.get("category"),
                "pose": obj.get("pose"),
                "auto_scale": True,
                "color_match": True,
                "light_adjust": True
            }

            # 调用 backend.insert() 进行插入
            composed_image, composed_mask = backend.insert(
                background=background_image,
                object=object_image,
                placement=placement,
                config=config
            )

            return PluginResult(
                success=True,
                data={
                    "composed_image": composed_image,
                    "composed_mask": composed_mask,
                    "placement": placement
                }
            )

        except Exception as e:
            return PluginResult(
                success=False,
                error=f"AnyDoor insertion failed: {str(e)}"
            )

    def update_context(self, context: Context, result: PluginResult) -> Context:
        """将结果写入 Context"""
        if result.success and result.data:
            # 将合成图和 mask 写入 Context["compose"]
            compose_data = {
                "image_ref": result.data.get("composed_image_ref"),  # 如果保存到存储
                "mask_ref": result.data.get("composed_mask_ref"),
                "image_data": result.data.get("composed_image"),
                "mask_data": result.data.get("composed_mask"),
                "placement": result.data.get("placement")
            }
            context.update("compose", compose_data)

        return context

    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """简单粘贴对象（无光照/颜色融合）"""
        try:
            background = context.get("background")
            obj = context.get("object")

            background_image = background.get("image_data")
            object_image = obj.get("png_data")

            if background_image is None or object_image is None:
                return PluginResult(
                    success=False,
                    fallback_used=True,
                    error="Fallback failed: Image data not available"
                )

            # 计算 placement（自动模式）
            placement = self._calculate_placement(context, background_image, object_image)

            # 简单粘贴：将对象放在计算的位置，不做光照或颜色融合
            composed_image = self._simple_paste(background_image, object_image, placement)
            composed_mask = self._create_mask_from_alpha(object_image, placement, background_image.shape)

            return PluginResult(
                success=True,
                fallback_used=True,
                data={
                    "composed_image": composed_image,
                    "composed_mask": composed_mask,
                    "placement": placement
                }
            )

        except Exception as e:
            return PluginResult(
                success=False,
                fallback_used=True,
                error=f"Fallback paste failed: {str(e)}"
            )

    def _calculate_placement(
        self,
        context: Context,
        background_image: np.ndarray,
        object_image: np.ndarray
    ) -> Dict[str, Any]:
        """计算对象放置位置（auto 模式）"""
        placement = context.get("placement") or {}
        anchor = placement.get("anchor", "auto")

        bg_h, bg_w = background_image.shape[:2]
        obj_h, obj_w = object_image.shape[:2]

        # 如果已有 bbox，直接使用
        if placement.get("bbox"):
            return placement

        # auto 模式：自动计算位置
        if anchor == "auto" or anchor == "center":
            # 默认放在中心位置
            x = (bg_w - obj_w) // 2
            y = (bg_h - obj_h) // 2
        else:
            # 可以根据不同的 anchor 值计算位置
            # 这里实现几种常见位置
            anchor_positions = {
                "top-left": (0, 0),
                "top-center": ((bg_w - obj_w) // 2, 0),
                "top-right": (bg_w - obj_w, 0),
                "center-left": (0, (bg_h - obj_h) // 2),
                "center": ((bg_w - obj_w) // 2, (bg_h - obj_h) // 2),
                "center-right": (bg_w - obj_w, (bg_h - obj_h) // 2),
                "bottom-left": (0, bg_h - obj_h),
                "bottom-center": ((bg_w - obj_w) // 2, bg_h - obj_h),
                "bottom-right": (bg_w - obj_w, bg_h - obj_h)
            }
            x, y = anchor_positions.get(anchor, ((bg_w - obj_w) // 2, (bg_h - obj_h) // 2))

        return {
            "bbox": [x, y, obj_w, obj_h],  # [x, y, width, height]
            "anchor": anchor,
            "scale": 1.0  # 默认不缩放
        }

    def _simple_paste(
        self,
        background: np.ndarray,
        object_img: np.ndarray,
        placement: Dict[str, Any]
    ) -> np.ndarray:
        """简单粘贴对象到背景（无光照/颜色融合）"""
        result = background.copy()
        bbox = placement["bbox"]
        x, y, w, h = bbox

        # 获取对象图像（可能包含 alpha 通道）
        if object_img.shape[2] == 4:
            # 有 alpha 通道，进行 alpha 混合
            obj_rgb = object_img[:, :, :3]
            alpha = object_img[:, :, 3:4] / 255.0

            # 提取目标区域
            bg_region = result[y:y+h, x:x+w]

            # Alpha 混合
            blended = (obj_rgb * alpha + bg_region * (1 - alpha)).astype(np.uint8)
            result[y:y+h, x:x+w] = blended
        else:
            # 无 alpha 通道，直接粘贴
            result[y:y+h, x:x+w] = object_img

        return result

    def _create_mask_from_alpha(
        self,
        object_img: np.ndarray,
        placement: Dict[str, Any],
        bg_shape: Tuple[int, ...]
    ) -> np.ndarray:
        """从对象的 alpha 通道创建 mask"""
        mask = np.zeros(bg_shape[:2], dtype=np.uint8)
        bbox = placement["bbox"]
        x, y, w, h = bbox

        if object_img.shape[2] == 4:
            # 使用 alpha 通道作为 mask
            alpha = object_img[:, :, 3]
            mask[y:y+h, x:x+w] = alpha
        else:
            # 无 alpha 通道，创建矩形 mask
            mask[y:y+h, x:x+w] = 255

        return mask

    def supports_fallback(self) -> bool:
        """支持 fallback"""
        return True
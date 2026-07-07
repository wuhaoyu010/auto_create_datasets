# backend/core/plugins/sam2_segmenter.py
from __future__ import annotations
from typing import Dict, Any, List
import numpy as np
from PIL import Image
import io
from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend
from core.utils.storage import MinIOStorage


class SAM2SegmenterPlugin(PluginBase):
    """SAM2 分割插件"""

    plugin_type = "segment"
    plugin_name = "sam2_segmenter"
    supported_templates = ["smoking", "smoke"]

    def __init__(self, storage: MinIOStorage):
        self.storage = storage

    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在"""
        parsed = context.get("parsed")
        if not parsed:
            return ValidationResult(
                valid=False,
                missing_fields=["parsed"],
                error_message="Context missing 'parsed' field"
            )

        valid_items = parsed.get("valid_items")
        if valid_items is None:
            return ValidationResult(
                valid=False,
                missing_fields=["parsed.valid_items"],
                error_message="Context missing 'valid_items' in parsed field"
            )

        if not isinstance(valid_items, list):
            return ValidationResult(
                valid=False,
                missing_fields=[],
                error_message="valid_items must be a list"
            )

        # 检查每个 item 的必需字段
        missing_fields = []
        for idx, item in enumerate(valid_items):
            if "image_ref" not in item:
                missing_fields.append(f"parsed.valid_items[{idx}].image_ref")
            if "mask_ref" not in item:
                missing_fields.append(f"parsed.valid_items[{idx}].mask_ref")
            if "category" not in item:
                missing_fields.append(f"parsed.valid_items[{idx}].category")

        if missing_fields:
            return ValidationResult(
                valid=False,
                missing_fields=missing_fields,
                error_message=f"Missing required fields: {', '.join(missing_fields)}"
            )

        return ValidationResult(valid=True, missing_fields=[])

    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """执行 SAM2 精细分割"""
        valid_items = context.get("parsed")["valid_items"]
        objects = []
        errors = []

        for item in valid_items:
            try:
                # 加载图片和粗 mask
                image_ref = item["image_ref"]
                mask_ref = item["mask_ref"]
                category = item["category"]

                image_data = self.storage.load_image(image_ref)
                mask_data = self.storage.load_image(mask_ref)

                # 转换为 numpy 数组
                image = np.array(Image.open(io.BytesIO(image_data)))
                mask_hint = np.array(Image.open(io.BytesIO(mask_data)))

                # 调用 SAM2 精细分割
                refined_mask = backend.segment(image, mask_hint)

                # 提取对象 PNG（带透明通道）
                object_png = self._extract_object(image, refined_mask)

                # 保存到 MinIO assets/
                task_id = context.task_id
                object_name = f"{task_id}/objects/{category}_{len(objects)}.png"
                object_ref = self.storage.save_image("assets", object_name, object_png)

                objects.append({
                    "png_ref": object_ref,
                    "category": category,
                    "source_image": image_ref,
                    "mask_ref": mask_ref,
                    "refined_mask_ref": object_ref.replace(".png", "_mask.png")
                })

            except Exception as e:
                # 记录错误，尝试 fallback 处理单个 item
                errors.append(str(e))

                # 尝试用粗 mask 提取
                try:
                    image_ref = item["image_ref"]
                    mask_ref = item["mask_ref"]
                    category = item["category"]

                    image_data = self.storage.load_image(image_ref)
                    mask_data = self.storage.load_image(mask_ref)

                    image = np.array(Image.open(io.BytesIO(image_data)))
                    mask_hint = np.array(Image.open(io.BytesIO(mask_data)))

                    # 直接用粗 mask 提取对象
                    object_png = self._extract_object(image, mask_hint)

                    task_id = context.task_id
                    object_name = f"{task_id}/objects/{category}_{len(objects)}_fallback.png"
                    object_ref = self.storage.save_image("assets", object_name, object_png)

                    objects.append({
                        "png_ref": object_ref,
                        "category": category,
                        "source_image": image_ref,
                        "mask_ref": mask_ref,
                        "refined_mask_ref": object_ref.replace(".png", "_mask.png"),
                        "fallback_used": True
                    })

                except Exception as fallback_error:
                    # fallback 也失败，跳过此 item
                    errors.append(f"Fallback also failed: {str(fallback_error)}")

        # 如果所有 items 都失败了，返回错误
        if len(objects) == 0 and len(errors) > 0:
            return PluginResult(
                success=False,
                fallback_used=True,
                error=f"All items failed: {errors[0]}"
            )

        # 如果部分成功，标记使用了 fallback
        fallback_used = any(obj.get("fallback_used", False) for obj in objects)

        return PluginResult(
            success=True,
            fallback_used=fallback_used,
            data={"objects": objects}
        )

    def update_context(self, context: Context, result: PluginResult) -> Context:
        """将提取的对象 PNG 写入 Context"""
        if result.success and result.data:
            context.update("objects", result.data["objects"])
        return context

    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """分割失败则用 CVAT 粗 mask 直接抠图"""
        valid_items = context.get("parsed")["valid_items"]
        objects = []

        for item in valid_items:
            try:
                image_ref = item["image_ref"]
                mask_ref = item["mask_ref"]
                category = item["category"]

                # 加载图片和粗 mask
                image_data = self.storage.load_image(image_ref)
                mask_data = self.storage.load_image(mask_ref)

                image = np.array(Image.open(io.BytesIO(image_data)))
                mask_hint = np.array(Image.open(io.BytesIO(mask_data)))

                # 直接用粗 mask 提取对象
                object_png = self._extract_object(image, mask_hint)

                # 保存到 MinIO assets/
                task_id = context.task_id
                object_name = f"{task_id}/objects/{category}_{len(objects)}_fallback.png"
                object_ref = self.storage.save_image("assets", object_name, object_png)

                objects.append({
                    "png_ref": object_ref,
                    "category": category,
                    "source_image": image_ref,
                    "mask_ref": mask_ref,
                    "refined_mask_ref": object_ref.replace(".png", "_mask.png"),
                    "fallback_used": True
                })

            except Exception as e:
                return PluginResult(
                    success=False,
                    fallback_used=True,
                    error=f"Fallback extraction failed: {str(e)}"
                )

        return PluginResult(
            success=True,
            fallback_used=True,
            data={"objects": objects}
        )

    def _extract_object(self, image: np.ndarray, mask: np.ndarray) -> bytes:
        """从图像中提取对象，背景透明"""
        # 确保 image 是 3 通道 RGB
        if len(image.shape) == 2:
            # 单通道图像转换为 RGB
            image = np.stack([image, image, image], axis=2)
        elif image.shape[2] == 4:
            # RGBA 转换为 RGB
            image = image[:, :, :3]

        # 创建 RGBA 图像
        rgba = np.dstack([image, np.full(image.shape[:2], 255, dtype=np.uint8)])

        # 应用 mask，将背景设为透明
        # 确保 mask 是单通道
        if len(mask.shape) == 3:
            # 多通道 mask，取第一个通道
            mask = mask[:, :, 0]

        # 确保 mask 是二值图
        binary_mask = (mask > 0).astype(np.uint8) * 255

        # 设置 alpha 通道
        rgba[:, :, 3] = binary_mask

        # 转换为 PNG bytes
        pil_image = Image.fromarray(rgba, 'RGBA')
        buffer = io.BytesIO()
        pil_image.save(buffer, format='PNG')
        return buffer.getvalue()
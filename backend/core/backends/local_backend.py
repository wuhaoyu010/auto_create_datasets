# backend/core/backends/local_backend.py
import torch
import numpy as np
import json
from typing import Tuple, Dict, Any
from .base import ModelBackend
from .device_pool import DevicePool
from .sam2_backend import SAM2Backend
from .anydoor_backend import AnyDoorBackend
from .lama_backend import LaMaBackend
from .qwenvl_backend import QwenVLBackend
import os

class LocalBackend(ModelBackend):
    """本地 torch 推理后端 - 集成真实模型"""

    def __init__(self, device_pool: DevicePool, config: Dict[str, Any]):
        self.pool = device_pool
        self.config = config
        self.models: Dict[str, Any] = {}  # 模型实例缓存

        # 真实模型backend实例（按需加载）
        self._sam2_backend = None
        self._anydoor_backend = None
        self._lama_backend = None
        self._qwenvl_backend = None

        # 配置文件路径
        self.model_config_path = config.get("model_config_path", "backend/config/model_paths.yaml")

    def _get_model_backend(self, model_name: str):
        """获取或初始化模型backend"""
        if model_name == "sam2":
            if self._sam2_backend is None:
                try:
                    self._sam2_backend = SAM2Backend(self.model_config_path)
                except Exception as e:
                    print(f"⚠️ SAM2模型初始化失败: {str(e)}")
                    # 返回None，使用fallback
                    return None
            return self._sam2_backend

        elif model_name == "anydoor":
            if self._anydoor_backend is None:
                try:
                    self._anydoor_backend = AnyDoorBackend(self.model_config_path)
                except Exception as e:
                    print(f"⚠️ AnyDoor模型初始化失败: {str(e)}")
                    return None
            return self._anydoor_backend

        elif model_name == "lama":
            if self._lama_backend is None:
                try:
                    self._lama_backend = LaMaBackend(self.model_config_path)
                except Exception as e:
                    print(f"⚠️ LaMa模型初始化失败: {str(e)}")
                    return None
            return self._lama_backend

        elif model_name == "qwenvl":
            if self._qwenvl_backend is None:
                try:
                    self._qwenvl_backend = QwenVLBackend(self.model_config_path)
                except Exception as e:
                    print(f"⚠️ QwenVL模型初始化失败: {str(e)}")
                    return None
            return self._qwenvl_backend

        return None

    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        """SAM2精细分割"""
        sam2_backend = self._get_model_backend("sam2")
        if sam2_backend is not None:
            try:
                return sam2_backend.segment(image, mask_hint)
            except Exception as e:
                print(f"❌ SAM2分割失败，使用fallback: {str(e)}")
        # Fallback: 返回空mask
        return np.zeros_like(image[:, :, 0])

    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """AnyDoor对象插入"""
        anydoor_backend = self._get_model_backend("anydoor")
        if anydoor_backend is not None:
            try:
                return anydoor_backend.insert(background, object, placement, config)
            except Exception as e:
                print(f"❌ AnyDoor插入失败，使用fallback: {str(e)}")
        # Fallback: 简单粘贴
        return self._simple_paste_fallback(background, object, placement)

    def inpaint(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        prompt: str
    ) -> np.ndarray:
        """Flux局部重绘（暂未实现，返回原图）"""
        # Flux模型暂未实现，返回原图作为fallback
        # TODO: 实现FluxBackend
        print("⚠️ Flux模型未实现，使用fallback（返回原图）")
        return np.copy(image)

    def repair(self, image: np.ndarray) -> np.ndarray:
        """LaMa图像修补"""
        lama_backend = self._get_model_backend("lama")
        if lama_backend is not None:
            try:
                return lama_backend.repair(image)
            except Exception as e:
                print(f"❌ LaMa修补失败，使用fallback: {str(e)}")
        # Fallback: 返回原图
        return np.copy(image)

    def review(self, image: np.ndarray, question: str) -> Dict[str, Any]:
        """QwenVL图像审核"""
        qwenvl_backend = self._get_model_backend("qwenvl")
        if qwenvl_backend is not None:
            try:
                return qwenvl_backend.review(image, question)
            except Exception as e:
                print(f"❌ QwenVL审核失败，使用fallback: {str(e)}")
        # Fallback: 返回默认审核结果（进人工复核）
        return {"score": None, "issues": [], "text": "Review model not available"}

    def label(
        self,
        image_meta: Dict[str, Any],
        objects: list
    ) -> Tuple[str, str]:
        # 标注生成无模型，纯逻辑
        return self._generate_yolo_coco(image_meta, objects)

    def _generate_yolo_coco(self, image_meta: Dict, objects: list) -> Tuple[str, str]:
        """生成 YOLO + COCO 标注（纯逻辑）"""
        # MVP 阶段实现简单版本
        yolo_lines = []
        coco_annotations = []

        for obj in objects:
            # YOLO 格式
            x_center = obj["bbox"][0] + obj["bbox"][2] / 2
            y_center = obj["bbox"][1] + obj["bbox"][3] / 2
            yolo_line = f"{obj['class_id']} {x_center/image_meta['width']} {y_center/image_meta['height']} {obj['bbox'][2]/image_meta['width']} {obj['bbox'][3]/image_meta['height']}"
            yolo_lines.append(yolo_line)

            # COCO 格式
            coco_annotations.append({
                "id": len(coco_annotations) + 1,
                "image_id": image_meta["id"],
                "category_id": obj["class_id"],
                "bbox": obj["bbox"],
                "area": obj["bbox"][2] * obj["bbox"][3],
                "segmentation": [],  # MVP 不包含 mask segmentation
                "iscrowd": 0
            })

        yolo_content = "\n".join(yolo_lines)
        coco_content = {
            "images": [image_meta],
            "annotations": coco_annotations,
            "categories": [{"id": i, "name": name} for i, name in enumerate(["smoking", "smoke", "phone"])]
        }

        return yolo_content, json.dumps(coco_content)

    def _simple_paste_fallback(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """简单粘贴fallback（当AnyDoor失败时使用）"""
        import cv2
        result = background.copy()
        bbox = placement.get("bbox", [0, 0, object.shape[1], object.shape[0]])
        x, y, w, h = [int(v) for v in bbox]

        # 简单粘贴（支持alpha混合）
        if object.shape[2] == 4:
            obj_rgb = object[:, :, :3]
            alpha = object[:, :, 3:4] / 255.0

            # 确保区域大小匹配
            obj_h, obj_w = obj_rgb.shape[:2]
            if y + obj_h <= result.shape[0] and x + obj_w <= result.shape[1]:
                bg_region = result[y:y+obj_h, x:x+obj_w]
                blended = (obj_rgb * alpha + bg_region * (1 - alpha)).astype(np.uint8)
                result[y:y+obj_h, x:x+obj_w] = blended

                # 创建mask
                mask = np.zeros(result.shape[:2], dtype=np.uint8)
                mask[y:y+obj_h, x:x+obj_w] = object[:, :, 3]
            else:
                # 尺寸不匹配，缩放
                obj_resized = cv2.resize(object, (w, h))
                obj_rgb = obj_resized[:, :, :3]
                alpha = obj_resized[:, :, 3:4] / 255.0
                bg_region = result[y:y+h, x:x+w]
                blended = (obj_rgb * alpha + bg_region * (1 - alpha)).astype(np.uint8)
                result[y:y+h, x:x+w] = blended

                mask = np.zeros(result.shape[:2], dtype=np.uint8)
                mask[y:y+h, x:x+w] = obj_resized[:, :, 3]
        else:
            # 无alpha通道，直接粘贴
            import cv2
            obj_resized = cv2.resize(object, (w, h))
            result[y:y+h, x:x+w] = obj_resized

            mask = np.zeros(result.shape[:2], dtype=np.uint8)
            mask[y:y+h, x:x+w] = 255

        return result, mask
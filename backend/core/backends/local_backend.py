# backend/core/backends/local_backend.py
import torch
import numpy as np
import json
from typing import Tuple, Dict, Any
from .base import ModelBackend
from .device_pool import DevicePool

class LocalBackend(ModelBackend):
    """本地 torch 推理后端"""

    def __init__(self, device_pool: DevicePool, config: Dict[str, Any]):
        self.pool = device_pool
        self.config = config
        self.models: Dict[str, Any] = {}  # 模型实例缓存

    def _load_model(self, model_name: str, model_class: Any, model_size_gb: float):
        """按需加载模型"""
        if model_name not in self.models:
            device = self.pool.allocate(model_name, model_size_gb)
            model_path = self.config.get("models", {}).get(model_name, {}).get("local_path", "")
            # MVP 阶段不加载真实模型，返回 mock 对象
            self.models[model_name] = {"model": None, "device": device}
        return self.models[model_name], self.pool.loaded_models.get(model_name)

    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        # MVP 阶段返回 mock mask
        model, device = self._load_model("sam2", None, 8.0)
        return np.zeros_like(image[:, :, 0])

    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        # MVP 阶段返回 mock image 和 mask
        model, device = self._load_model("anydoor", None, 12.0)
        composed_image = np.copy(background)
        composed_mask = np.zeros_like(background[:, :, 0])
        return composed_image, composed_mask

    def inpaint(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        prompt: str
    ) -> np.ndarray:
        # MVP 阶段返回 mock inpainted image
        model, device = self._load_model("flux", None, 16.0)
        return np.copy(image)

    def repair(self, image: np.ndarray) -> np.ndarray:
        # MVP 阶段返回 mock repaired image
        model, device = self._load_model("lama", None, 4.0)
        return np.copy(image)

    def review(self, image: np.ndarray, question: str) -> Dict[str, Any]:
        # MVP 阶段返回 mock review result
        model, device = self._load_model("qwen3vl", None, 6.0)
        return {"score": 0.85, "issues": []}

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
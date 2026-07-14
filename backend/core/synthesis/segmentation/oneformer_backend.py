"""segmentation.oneformer_backend - OneFormer ADE20K 语义分割后端

使用 HuggingFace transformers 版本的 OneFormer（避免官方仓库 CUDA 编译依赖），
对背景图做语义分割，输出 [H, W] 的 ADE20K 类别索引图（0-149）。

懒加载单例模式：首次调用 segment() 时才加载模型，避免无 GPU 场景下的启动开销。
参考 anydoor_backend.py 的懒加载模式。
"""
import logging
from typing import Optional

import numpy as np

from core.logging_config import get_logger

logger = get_logger("core.synthesis.segmentation.oneformer")

# 模型 ID（HuggingFace Hub）
# 使用 Swin Large backbone（不依赖 natten 库）；
# DiNAT Large 精度略高但需要 natten，部署不便。
_MODEL_ID = "shi-labs/oneformer_ade20k_swin_large"


class OneFormerSegmenter:
    """OneFormer ADE20K 语义分割（懒加载单例）

    使用方式：
        segmenter = OneFormerSegmenter.get_instance()
        semantic_map = segmenter.segment(bg_image)  # [H, W] int32
    """

    _instance: Optional["OneFormerSegmenter"] = None
    _processor = None
    _model = None
    _device = None

    @classmethod
    def get_instance(cls) -> "OneFormerSegmenter":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _ensure_model(self):
        """懒加载模型（首次调用时加载）"""
        if self._model is not None:
            return

        import torch
        from transformers import (
            OneFormerProcessor,
            OneFormerForUniversalSegmentation,
        )

        logger.info("Loading OneFormer model: %s", _MODEL_ID)
        self._processor = OneFormerProcessor.from_pretrained(_MODEL_ID)
        self._model = OneFormerForUniversalSegmentation.from_pretrained(_MODEL_ID)
        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self._model = self._model.to(self._device)
        self._model.eval()
        logger.info("OneFormer loaded on %s", self._device)

    def segment(self, image: np.ndarray) -> Optional[np.ndarray]:
        """对 BGR 图像做语义分割

        Args:
            image: BGR 图像 (H, W, 3) uint8

        Returns:
            semantic_map: [H, W] int32，值为 0-149 类别索引；
                          分割失败返回 None（调用方应 fallback 到无约束放置）
        """
        try:
            self._ensure_model()
            import cv2
            import torch
            from PIL import Image

            # BGR -> RGB -> PIL
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb)
            H, W = image.shape[:2]

            inputs = self._processor(
                images=pil_image,
                task_inputs=["semantic"],
                return_tensors="pt",
            )
            inputs = {k: v.to(self._device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self._model(**inputs)

            predicted_map = self._processor.post_process_semantic_segmentation(
                outputs, target_sizes=[(H, W)]
            )[0]
            return predicted_map.cpu().numpy().astype(np.int32)
        except Exception as e:
            logger.warning("OneFormer 分割失败，将 fallback 到无约束放置: %s", e)
            return None

    def is_available(self) -> bool:
        """检查模型是否已加载（不触发加载）"""
        return self._model is not None

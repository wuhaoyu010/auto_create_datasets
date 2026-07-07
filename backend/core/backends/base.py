# backend/core/backends/base.py
from abc import ABC, abstractmethod
from typing import Tuple, Dict, Any, Optional
import numpy as np

class ModelBackend(ABC):
    """模型后端抽象基类，所有模型调用通过此接口"""

    @abstractmethod
    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        """精细分割，返回 refined_mask"""
        pass

    @abstractmethod
    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """对象插入，返回 (composed_image, composed_mask)"""
        pass

    @abstractmethod
    def inpaint(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        prompt: str
    ) -> np.ndarray:
        """局部重绘，返回 inpainted_image"""
        pass

    @abstractmethod
    def repair(self, image: np.ndarray) -> np.ndarray:
        """边缘修补，返回 repaired_image"""
        pass

    @abstractmethod
    def review(self, image: np.ndarray, question: str) -> Dict[str, Any]:
        """审核，返回 {"score": float, "issues": list}"""
        pass

    @abstractmethod
    def label(
        self,
        image_meta: Dict[str, Any],
        objects: list
    ) -> Tuple[str, str]:
        """标注，返回 (yolo_txt_content, coco_json_content)"""
        pass
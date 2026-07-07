# backend/core/backends/remote_backend.py
import requests
import numpy as np
from typing import Tuple, Dict, Any
from .base import ModelBackend

class RemoteBackend(ModelBackend):
    """远程模型服务后端（阶段二完善）"""

    def __init__(self, endpoints: Dict[str, str], auth: Dict[str, Any]):
        self.endpoints = endpoints
        self.auth = auth

    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        # MVP 阶段抛出 NotImplementedError
        raise NotImplementedError("RemoteBackend not implemented in MVP")

    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        raise NotImplementedError("RemoteBackend not implemented in MVP")

    def inpaint(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        prompt: str
    ) -> np.ndarray:
        raise NotImplementedError("RemoteBackend not implemented in MVP")

    def repair(self, image: np.ndarray) -> np.ndarray:
        raise NotImplementedError("RemoteBackend not implemented in MVP")

    def review(self, image: np.ndarray, question: str) -> Dict[str, Any]:
        raise NotImplementedError("RemoteBackend not implemented in MVP")

    def label(
        self,
        image_meta: Dict[str, Any],
        objects: list
    ) -> Tuple[str, str]:
        # 标注生成也支持远程（可选）
        raise NotImplementedError("RemoteBackend not implemented in MVP")
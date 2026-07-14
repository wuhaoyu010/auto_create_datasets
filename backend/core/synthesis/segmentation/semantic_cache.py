"""segmentation.semantic_cache - 语义图磁盘缓存

同一背景图的语义分割结果只计算一次，后续直接从磁盘读取。
缓存键为 background_id，文件格式 .npy。
"""
import os
from typing import Optional

import numpy as np

from core.logging_config import get_logger

logger = get_logger("core.synthesis.segmentation.cache")


class SemanticCache:
    """语义图缓存（按 background_id）

    使用方式：
        cache = SemanticCache(cache_dir="data/semantic_cache")
        cached = cache.get(bg_id)
        if cached is None:
            semantic_map = segmenter.segment(image)
            cache.set(bg_id, semantic_map)
    """

    def __init__(self, cache_dir: str = "data/semantic_cache"):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def _path(self, background_id: str) -> str:
        return os.path.join(self.cache_dir, f"{background_id}.npy")

    def get(self, background_id: str) -> Optional[np.ndarray]:
        """读取缓存，不存在返回 None"""
        path = self._path(background_id)
        if os.path.exists(path):
            try:
                return np.load(path)
            except Exception as e:
                logger.warning("读取语义缓存失败 %s: %s", path, e)
                return None
        return None

    def set(self, background_id: str, semantic_map: np.ndarray) -> None:
        """写入缓存"""
        try:
            path = self._path(background_id)
            np.save(path, semantic_map.astype(np.int32))
        except Exception as e:
            logger.warning("写入语义缓存失败 %s: %s", background_id, e)

    def has(self, background_id: str) -> bool:
        """检查缓存是否存在"""
        return os.path.exists(self._path(background_id))

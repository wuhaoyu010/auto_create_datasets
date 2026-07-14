"""segmentation - 语义分割模块

提供 ADE20K 语义分割能力，用于缺陷放置时的区域约束。

主要组件：
- OneFormerSegmenter: OneFormer ADE20K 语义分割（懒加载单例）
- SemanticCache: 语义图磁盘缓存（按 background_id）
- ADE20K_LABELS / REGION_GROUPS: 150 类标签和区域分组定义
"""
from core.synthesis.segmentation.ade20k_labels import (
    ADE20K_LABELS,
    REGION_GROUPS,
    get_label_name,
    expand_regions,
)
from core.synthesis.segmentation.oneformer_backend import OneFormerSegmenter
from core.synthesis.segmentation.semantic_cache import SemanticCache

__all__ = [
    "OneFormerSegmenter",
    "SemanticCache",
    "ADE20K_LABELS",
    "REGION_GROUPS",
    "get_label_name",
    "expand_regions",
]

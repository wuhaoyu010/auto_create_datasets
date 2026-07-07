# backend/core/orchestrator/context.py
from __future__ import annotations
from typing import Dict, Any, Optional
from datetime import datetime
import json

class Context:
    """流水线上下文，沿 DAG 流转"""
    
    def __init__(self, task_id: str, template: str, initial_data: Dict[str, Any] = None):
        self.task_id = task_id
        self.template = template
        self.data: Dict[str, Any] = initial_data or {
            "background": {"image_ref": None, "meta": {}},
            "object": {"png_ref": None, "category": None, "pose": None},
            "placement": {"bbox": None, "anchor": "auto"},
            "compose": {"image_ref": None, "mask_ref": None},
            "fuse": {"image_ref": None},
            "review": {"score": None, "issues": [], "decision": None},
            "label": {"yolo_ref": None, "coco_ref": None},
            "parsed": {"valid_items": [], "rejected_items": []},
            "objects": [],
            "lineage": {"nodes_run": [], "versions": {}}
        }
        self.version = 0
        self.created_at = datetime.utcnow()
        
    def update(self, key: str, value: Any) -> None:
        """更新上下文字段"""
        self.data[key] = value
        self.version += 1
        
    def get(self, key: str) -> Any:
        """获取上下文字段"""
        return self.data.get(key)
        
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "template": self.template,
            "data": self.data,
            "version": self.version,
            "created_at": self.created_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Context:
        """从字典恢复"""
        ctx = cls(data["task_id"], data["template"])
        ctx.data = data["data"]
        ctx.version = data["version"]
        ctx.created_at = datetime.fromisoformat(data["created_at"])
        return ctx
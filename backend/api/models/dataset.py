# backend/api/models/dataset.py
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
import uuid

class DatasetModel(BaseModel):
    """数据集元数据模型"""
    dataset_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    total_images: int
    valid_annotations: int
    rejected_annotations: int
    import_path: str  # 解压后的目录路径
    status: str = "imported"  # imported, processing, completed, failed
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ImportModel(BaseModel):
    """数据集导入记录模型"""
    import_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    status: str = "pending"  # pending, processing, completed, failed
    dataset_id: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
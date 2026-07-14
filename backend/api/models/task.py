# backend/api/models/task.py
from enum import Enum
from typing import Dict, Any, List, Optional
from datetime import datetime
from pydantic import BaseModel, Field
import uuid


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskModel(BaseModel):
    """任务模型（内存存储）"""
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="任务ID")
    template_name: str = Field(..., description="模板名称")
    background_ref: str = Field(..., description="背景图像引用")
    object_refs: List[str] = Field(default_factory=list, description="对象图像引用列表")
    config: Dict[str, Any] = Field(default_factory=dict, description="任务配置")
    status: TaskStatus = Field(default=TaskStatus.PENDING, description="任务状态")
    progress: Dict[str, Any] = Field(default_factory=dict, description="任务进度")
    result_refs: Dict[str, str] = Field(default_factory=dict, description="结果引用")
    error: Optional[str] = Field(None, description="错误信息")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="更新时间")

    model_config = {"use_enum_values": True}


class ImportModel(BaseModel):
    """导入模型（内存存储）"""
    import_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="导入ID")
    status: str = Field(default="processing", description="导入状态")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="创建时间")


class BatchTaskModel(BaseModel):
    """批量任务模型（Task 17）"""
    batch_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="批量任务ID")
    template_name: str = Field(..., description="模板名称")
    task_ids: List[str] = Field(default_factory=list, description="任务ID列表")
    total_tasks: int = Field(..., description="总任务数")
    status: str = Field(default="pending", description="批量任务状态")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="创建时间")
    completed_at: Optional[datetime] = Field(None, description="完成时间")
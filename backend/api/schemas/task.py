# backend/api/schemas/task.py
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
from datetime import datetime


class TaskCreateRequest(BaseModel):
    """创建任务请求"""
    template_name: str = Field(..., description="模板名称，如 'smoking'")
    background_ref: str = Field(..., description="背景图像引用（MinIO路径）")
    object_refs: List[str] = Field(..., description="对象图像引用列表")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="任务配置")


class TaskCreateResponse(BaseModel):
    """创建任务响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(default="pending", description="任务状态")


class TaskProgress(BaseModel):
    """任务进度"""
    nodes_run: List[str] = Field(default_factory=list, description="已执行的节点列表")
    current_node: Optional[str] = Field(None, description="当前执行的节点")
    percentage: Optional[int] = Field(None, description="完成百分比")


class TaskStatusResponse(BaseModel):
    """查询任务状态响应"""
    task_id: str
    status: str = Field(..., description="任务状态：pending/running/completed/failed")
    progress: Optional[TaskProgress] = Field(None, description="任务进度")
    result_refs: Optional[Dict[str, str]] = Field(None, description="结果引用")
    error: Optional[str] = Field(None, description="错误信息")
    created_at: Optional[datetime] = Field(None, description="创建时间")
    updated_at: Optional[datetime] = Field(None, description="更新时间")


class AssetSelectionConfig(BaseModel):
    """素材选择配置"""
    category: str = Field(..., description="素材分类名称")
    count: int = Field(..., ge=1, description="选取数量")
    allow_duplicates: bool = Field(default=False, description="是否允许重复")


class BatchTaskCreateRequest(BaseModel):
    """批量任务创建请求（Task 17.1）"""
    template_name: str = Field(..., description="模板名称")
    batch_size: int = Field(..., ge=1, le=1000, description="批量任务数量")
    background_category: str = Field(..., description="背景素材分类")
    object_selections: List[AssetSelectionConfig] = Field(..., description="对象素材选择配置")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="通用任务配置")
    allow_duplicate_backgrounds: bool = Field(default=False, description="是否允许背景重复")


class BatchTaskCreateResponse(BaseModel):
    """批量任务创建响应"""
    batch_id: str = Field(..., description="批量任务ID")
    task_ids: List[str] = Field(..., description="创建的任务ID列表")
    total_tasks: int = Field(..., description="总任务数")
    status: str = Field(default="pending", description="批量任务状态")


class BatchProgress(BaseModel):
    """批量任务进度"""
    total_tasks: int = Field(..., description="总任务数")
    completed: int = Field(default=0, description="已完成任务数")
    failed: int = Field(default=0, description="失败任务数")
    running: int = Field(default=0, description="运行中任务数")
    pending: int = Field(default=0, description="等待中任务数")
    success_rate: Optional[float] = Field(None, description="成功率")
    avg_duration_seconds: Optional[float] = Field(None, description="平均执行时长")


class BatchTaskStatusResponse(BaseModel):
    """批量任务状态查询响应"""
    batch_id: str = Field(..., description="批量任务ID")
    template_name: str = Field(..., description="模板名称")
    progress: BatchProgress = Field(..., description="批量进度")
    task_ids: List[str] = Field(..., description="所有任务ID")
    created_at: datetime = Field(..., description="创建时间")
    estimated_completion: Optional[datetime] = Field(None, description="预计完成时间")


# 灰度发布相关（Task 19）
class GrayscaleConfigResponse(BaseModel):
    """灰度配置响应"""
    template_name: str = Field(..., description="模板名称")
    stable_version: str = Field(..., description="稳定版本")
    grayscale_version: str = Field(..., description="灰度版本")
    percentage: int = Field(..., description="灰度流量百分比")
    enabled: bool = Field(..., description="是否启用灰度")


class GrayscaleStatsResponse(BaseModel):
    """灰度统计响应"""
    template_name: str = Field(..., description="模板名称")
    v1_stats: Dict[str, Any] = Field(..., description="v1版本统计")
    v2_stats: Dict[str, Any] = Field(..., description="v2版本统计")
    differences: Dict[str, Any] = Field(..., description="差异对比")
    recommendation: str = Field(..., description="推荐操作")


class GrayscaleUpdateRequest(BaseModel):
    """灰度配置更新请求"""
    template_name: str = Field(..., description="模板名称")
    percentage: int = Field(..., ge=0, le=100, description="灰度流量百分比")


class BatchTaskFromDatasetRequest(BaseModel):
    """从数据集创建批量任务请求"""
    template_name: Optional[str] = Field(None, description="模板名称（如果不指定，使用标注标签）")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="通用任务配置")
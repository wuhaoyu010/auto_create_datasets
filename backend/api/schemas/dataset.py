# backend/api/schemas/dataset.py
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class DatasetImportResponse(BaseModel):
    """数据集导入响应"""
    import_id: str = Field(..., description="导入ID")
    status: str = Field(default="processing", description="导入状态")


class ImportStatusResponse(BaseModel):
    """导入进度查询响应"""
    import_id: str = Field(..., description="导入ID")
    status: str = Field(..., description="导入状态: processing/completed/failed")
    dataset_id: Optional[str] = Field(default=None, description="完成后关联的数据集ID")
    error: Optional[str] = Field(default=None, description="失败时的错误信息")


class DatasetSchema(BaseModel):
    """数据集元数据schema"""
    dataset_id: str = Field(..., description="数据集ID")
    name: str = Field(..., description="数据集名称")
    total_images: int = Field(..., description="总图片数")
    valid_annotations: int = Field(..., description="有效标注数")
    rejected_annotations: int = Field(..., description="拒绝标注数")
    import_path: str = Field(..., description="解压后的目录路径")
    status: str = Field(..., description="状态")
    created_at: datetime = Field(..., description="创建时间")


class DatasetListResponse(BaseModel):
    """数据集列表响应"""
    datasets: List[DatasetSchema] = Field(..., description="数据集列表")


class DatasetDetailResponse(BaseModel):
    """数据集详情响应"""
    dataset: DatasetSchema = Field(..., description="数据集详情")
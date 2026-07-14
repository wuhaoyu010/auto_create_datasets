# backend/api/schemas/template.py
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional


class TemplateNode(BaseModel):
    """模板节点"""
    name: str = Field(..., description="节点名称")
    type: Optional[str] = Field(None, description="节点类型")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="节点配置")


class Template(BaseModel):
    """模板信息"""
    name: str = Field(..., description="模板名称")
    category: Optional[str] = Field(None, description="模板分类")
    nodes: List[str] = Field(default_factory=list, description="节点列表")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="模板配置")


class TemplateListResponse(BaseModel):
    """模板列表响应"""
    templates: List[Template] = Field(default_factory=list, description="模板列表")
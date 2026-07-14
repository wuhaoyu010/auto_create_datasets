# backend/api/schemas/websocket.py
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List


class WSProgressMessage(BaseModel):
    """WebSocket进度消息"""
    event: str = Field(default="task_progress", description="事件类型")
    task_id: str = Field(..., description="任务ID")
    progress: Dict[str, Any] = Field(..., description="进度信息")


class WSErrorMessage(BaseModel):
    """WebSocket错误消息"""
    event: str = Field(default="error", description="事件类型")
    task_id: Optional[str] = Field(None, description="任务ID")
    error: str = Field(..., description="错误信息")


class WSCompleteMessage(BaseModel):
    """WebSocket完成消息"""
    event: str = Field(default="task_complete", description="事件类型")
    task_id: str = Field(..., description="任务ID")
    result_refs: Dict[str, str] = Field(..., description="结果引用")
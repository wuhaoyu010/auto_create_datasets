"""复核数据模型（纯Python dataclass，不使用ORM）"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ReviewItem:
    """复核项

    Attributes:
        item_id: 复核项ID（主键）
        job_id: 所属作业ID
        task_id: 关联子任务ID（外键 syn_subtasks.task_id）
        image_path: 合成图片路径
        annotations: 标注信息列表（JSON 反序列化）
        auto_score: 自动评分（大模型初筛分数）
        auto_issues: 自动检测出的问题列表（JSON 反序列化）
        status: 复核状态 (pending/approved/rejected)
        manual_reviewer: 人工复核员标识
        manual_comment: 人工复核备注
        created_at: 创建时间（数据库生成的字符串时间戳）
    """
    item_id: str
    job_id: str
    task_id: str
    image_path: str
    annotations: list[dict] = field(default_factory=list)
    auto_score: Optional[float] = None
    auto_issues: Optional[list[str]] = None
    status: str = "pending"  # pending/approved/rejected
    manual_reviewer: Optional[str] = None
    manual_comment: Optional[str] = None
    created_at: Optional[str] = None

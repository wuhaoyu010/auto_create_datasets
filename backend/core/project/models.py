"""
项目存储层数据模型（纯Python dataclass，不使用ORM）
"""
from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class ClassSchema:
    """类别定义

    Attributes:
        class_name: 类别名称
        annotation_type: 标注类型 (box/polygon/obb/keypoints)
        color: 类别颜色（如 #FF0000）
        allowed_regions: 允许放置的 ADE20K 语义区域列表（可选）。
            元素可以是区域组名（如 "ground_outdoor"）或具体类别名（如 "table"）。
            None 或空表示不约束（向后兼容）。
            序列化为 JSON 存入数据库，旧数据无此字段时反序列化为 None。
    """
    class_name: str
    annotation_type: str
    color: str
    allowed_regions: Optional[List[str]] = None


@dataclass
class Project:
    """项目模型

    Attributes:
        project_id: 项目ID
        name: 项目名称
        class_schema: 类别定义列表
        status: 项目状态 (active/archived)
        created_at: 创建时间（数据库生成的字符串时间戳）
    """
    project_id: str
    name: str
    class_schema: list[ClassSchema] = field(default_factory=list)
    status: str = "active"
    created_at: Optional[str] = None


@dataclass
class DatasetVersion:
    """数据集版本模型

    Attributes:
        version_id: 版本ID
        project_id: 所属项目ID
        job_id: 关联的批量作业ID
        version_tag: 版本标签
        total_images: 总图片数
        split_config: 数据集划分配置
        export_formats: 导出格式列表
        file_path: 导出文件路径
        created_at: 创建时间（数据库生成的字符串时间戳）
    """
    version_id: str
    project_id: str
    job_id: Optional[str] = None
    version_tag: Optional[str] = None
    total_images: int = 0
    split_config: Optional[dict] = None
    export_formats: Optional[list[str]] = None
    file_path: Optional[str] = None
    created_at: Optional[str] = None

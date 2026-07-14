"""批量作业数据模型（纯Python dataclass，不使用ORM）"""
from dataclasses import dataclass, field
from typing import Optional, Dict, List
import json


@dataclass
class SynthesisConfig:
    """合成配置

    Attributes:
        target_count: 目标合成数量
        multi_defect: 是否允许多缺陷单图
        max_defects_per_image: 每张图最多缺陷数
        aug_preset: 增强预设
            (random/spring/summer/autumn/winter/daylight/golden_hour/
             low_light/backlight/rain/fog/night)
        enable_review: 是否启用审核
        enable_auto_filter: 是否启用大模型初筛
        export_formats: 导出格式列表
        class_allowed_regions: 按缺陷类别的语义区域约束 {class_name: [region, ...]}。
            创建作业时从项目 class_schema 提取。worker 执行时据此构造
            per-class PlacementConstraints，配合 OneFormer 语义图做区域约束。
            None 或空表示不约束（向后兼容）。
        blend_mode: 融合模式。
            "alpha"（默认）：简单 alpha 混合，向后兼容；
            "seamless"：色调匹配 + 泊松融合（cv2.seamlessClone），
                        让缺陷边缘自然过渡到背景，缓解贴图感。
            None 表示使用默认 "alpha"。
            仅当 compose_mode != "quality" 时生效。
        compose_mode: 合成模式。
            "fast"（默认）：使用 blend_mode 指定的融合方式（alpha/seamless），速度快；
            "quality"：使用 AnyDoor 模型重绘缺陷区域，实现光照/色调一致性，
                       质量最高但速度慢（~5s/张，需 GPU）。
            quality 模式下 blend_mode 被忽略；AnyDoor 不可用时 fallback 到 seamless。
    """
    target_count: int = 100
    multi_defect: bool = False
    max_defects_per_image: int = 1
    aug_preset: str = "random"
    enable_review: bool = False
    enable_auto_filter: bool = False
    export_formats: list[str] = field(default_factory=lambda: ["yolo"])
    class_allowed_regions: Optional[Dict[str, List[str]]] = None
    blend_mode: Optional[str] = None
    compose_mode: Optional[str] = None

    def to_json(self) -> str:
        return json.dumps({
            "target_count": self.target_count,
            "multi_defect": self.multi_defect,
            "max_defects_per_image": self.max_defects_per_image,
            "aug_preset": self.aug_preset,
            "enable_review": self.enable_review,
            "enable_auto_filter": self.enable_auto_filter,
            "export_formats": self.export_formats,
            "class_allowed_regions": self.class_allowed_regions,
            "blend_mode": self.blend_mode,
            "compose_mode": self.compose_mode,
        })

    @staticmethod
    def from_json(s: str) -> 'SynthesisConfig':
        if not s:
            return SynthesisConfig()
        d = json.loads(s)
        # 向后兼容：旧 config 无这些字段
        d.setdefault("class_allowed_regions", None)
        d.setdefault("blend_mode", None)
        d.setdefault("compose_mode", None)
        return SynthesisConfig(**d)


@dataclass
class BatchJob:
    """批量作业

    Attributes:
        job_id: 作业ID（主键）
        project_id: 所属项目ID
        total_tasks: 子任务总数
        completed: 已完成子任务数
        failed: 已失败子任务数
        running: 运行中子任务数
        pending: 待执行子任务数
        status: 作业状态 (pending/running/paused/completed/failed)
        config: 合成配置（SynthesisConfig 对象）
        created_at: 创建时间（数据库生成的字符串时间戳）
    """
    job_id: str
    project_id: str
    total_tasks: int = 0
    completed: int = 0
    failed: int = 0
    running: int = 0
    pending: int = 0
    status: str = "pending"
    config: Optional[SynthesisConfig] = None
    created_at: Optional[str] = None


@dataclass
class SubTask:
    """子任务

    Attributes:
        task_id: 子任务ID（主键）
        job_id: 所属作业ID
        background_id: 背景图ID
        defect_ids: 缺陷ID列表
        status: 子任务状态 (pending/running/completed/failed)
        result_path: 合成结果路径
        error: 失败原因
        annotations: 标注信息列表
        started_at: 开始执行时间
        completed_at: 完成时间
    """
    task_id: str
    job_id: str
    background_id: str
    defect_ids: list[str] = field(default_factory=list)
    status: str = "pending"
    result_path: Optional[str] = None
    error: Optional[str] = None
    annotations: Optional[list[dict]] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

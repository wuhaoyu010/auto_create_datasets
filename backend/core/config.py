"""全局配置管理"""
import os
from pathlib import Path


class Settings:
    """应用配置 - 从环境变量读取，有合理默认值"""

    # 数据库
    DB_PATH: str = os.getenv("SYNTH_DB_PATH", "data/tasks.db")

    # 文件存储
    DATA_DIR: str = os.getenv("SYNTH_DATA_DIR", "data")
    EXPORT_DIR: str = os.getenv("SYNTH_EXPORT_DIR", "data/exports")
    SYNTHESIS_OUTPUT_DIR: str = os.getenv("SYNTH_OUTPUT_DIR", "data/synthesis_output")
    UPLOAD_DIR: str = os.getenv("SYNTH_UPLOAD_DIR", "data/uploads")
    THUMBNAIL_DIR: str = os.getenv("SYNTH_THUMBNAIL_DIR", "data/thumbnails")
    EXTRACTED_DEFECTS_DIR: str = os.getenv("SYNTH_EXTRACTED_DEFECTS_DIR", "data/extracted_defects")
    CVAT_IMPORTS_DIR: str = os.getenv("SYNTH_CVAT_IMPORTS_DIR", "data/cvat_imports")

    # 日志
    LOG_LEVEL: str = os.getenv("SYNTH_LOG_LEVEL", "INFO")
    LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

    # 任务执行
    MAX_CONCURRENT_JOBS: int = int(os.getenv("SYNTH_MAX_CONCURRENT_JOBS", "1"))
    JOB_TIMEOUT: int = int(os.getenv("SYNTH_JOB_TIMEOUT", "3600"))

    def __init__(self):
        # 确保目录存在
        for d in [
            self.DATA_DIR,
            self.EXPORT_DIR,
            self.SYNTHESIS_OUTPUT_DIR,
            self.UPLOAD_DIR,
            self.THUMBNAIL_DIR,
            self.EXTRACTED_DEFECTS_DIR,
            self.CVAT_IMPORTS_DIR,
        ]:
            Path(d).mkdir(parents=True, exist_ok=True)


settings = Settings()

"""
ProjectManager - 操作 SQLite 中的 syn_projects 和 syn_dataset_versions 表

同步实现（不使用 ORM、不使用 async），直接使用 sqlite3 操作数据库，
风格参考 api/models/store_sqlite.py。
"""
import json
import sqlite3
import uuid
from dataclasses import asdict
from typing import Optional

from core.project.models import ClassSchema, Project, DatasetVersion


class ProjectManager:
    """项目管理器（SQLite持久化）

    操作 syn_projects 与 syn_dataset_versions 两张表。每次连接均开启
    PRAGMA foreign_keys=ON，确保 project_id 外键约束生效。
    """

    def __init__(self, db_path: str):
        """
        Args:
            db_path: SQLite 数据库文件路径
        """
        self.db_path = db_path

    def _get_connection(self) -> sqlite3.Connection:
        """打开一个新连接，并启用外键约束。"""
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _serialize_class_schema(class_schema: list[ClassSchema]) -> str:
        """将 ClassSchema 列表序列化为 JSON 字符串。"""
        return json.dumps([asdict(cs) for cs in class_schema])

    @staticmethod
    def _deserialize_class_schema(raw: Optional[str]) -> list[ClassSchema]:
        """将 JSON 字符串反序列化为 ClassSchema 列表。"""
        if not raw:
            return []
        return [ClassSchema(**item) for item in json.loads(raw)]

    # ------------------------------------------------------------------
    # 项目（syn_projects）
    # ------------------------------------------------------------------
    def create_project(self, name: str, class_schema: list[ClassSchema]) -> Project:
        """创建项目，返回 Project 对象。

        Args:
            name: 项目名称
            class_schema: 类别定义列表（序列化为 JSON 存入数据库）

        Returns:
            创建的 Project 对象（含数据库生成的 created_at）
        """
        project_id = uuid.uuid4().hex
        schema_json = self._serialize_class_schema(class_schema)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO syn_projects (project_id, name, class_schema, status) "
                "VALUES (?, ?, ?, 'active')",
                (project_id, name, schema_json),
            )
            cursor.execute(
                "SELECT created_at FROM syn_projects WHERE project_id = ?",
                (project_id,),
            )
            row = cursor.fetchone()
            conn.commit()
            created_at = row[0] if row else None
        finally:
            conn.close()
        return Project(
            project_id=project_id,
            name=name,
            class_schema=list(class_schema),
            status="active",
            created_at=created_at,
        )

    def get_project(self, project_id: str) -> Optional[Project]:
        """根据 project_id 查询项目，class_schema 从 JSON 反序列化。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT project_id, name, class_schema, status, created_at "
                "FROM syn_projects WHERE project_id = ?",
                (project_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        if not row:
            return None
        return Project(
            project_id=row[0],
            name=row[1],
            class_schema=self._deserialize_class_schema(row[2]),
            status=row[3],
            created_at=row[4],
        )

    def list_projects(self, status: str = None) -> list[Project]:
        """列出所有项目，可按 status 过滤（按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if status is not None:
                cursor.execute(
                    "SELECT project_id, name, class_schema, status, created_at "
                    "FROM syn_projects WHERE status = ? ORDER BY created_at DESC",
                    (status,),
                )
            else:
                cursor.execute(
                    "SELECT project_id, name, class_schema, status, created_at "
                    "FROM syn_projects ORDER BY created_at DESC"
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [
            Project(
                project_id=row[0],
                name=row[1],
                class_schema=self._deserialize_class_schema(row[2]),
                status=row[3],
                created_at=row[4],
            )
            for row in rows
        ]

    def update_project_status(self, project_id: str, status: str) -> bool:
        """更新项目状态（active/archived），返回是否更新成功。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE syn_projects SET status = ? WHERE project_id = ?",
                (status, project_id),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    def delete_project(self, project_id: str) -> bool:
        """删除项目，返回是否删除成功。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM syn_projects WHERE project_id = ?",
                (project_id,),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    # ------------------------------------------------------------------
    # 数据集版本（syn_dataset_versions）
    # ------------------------------------------------------------------
    def create_version(
        self,
        project_id: str,
        version_tag: str,
        job_id: str = None,
        total_images: int = 0,
        split_config: dict = None,
        export_formats: list[str] = None,
        file_path: str = None,
    ) -> DatasetVersion:
        """创建数据集版本，返回 DatasetVersion 对象。

        Args:
            project_id: 所属项目ID（必须存在于 syn_projects 中）
            version_tag: 版本标签
            job_id: 关联的批量作业ID
            total_images: 总图片数
            split_config: 划分配置（序列化为 JSON）
            export_formats: 导出格式列表（序列化为 JSON）
            file_path: 导出文件路径

        Returns:
            创建的 DatasetVersion 对象（含数据库生成的 created_at）

        Raises:
            sqlite3.IntegrityError: project_id 不存在（外键约束）
        """
        version_id = uuid.uuid4().hex
        split_json = json.dumps(split_config) if split_config is not None else None
        formats_json = (
            json.dumps(export_formats) if export_formats is not None else None
        )
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO syn_dataset_versions "
                "(version_id, project_id, job_id, version_tag, total_images, "
                " split_config, export_formats, file_path) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    version_id,
                    project_id,
                    job_id,
                    version_tag,
                    total_images,
                    split_json,
                    formats_json,
                    file_path,
                ),
            )
            cursor.execute(
                "SELECT created_at FROM syn_dataset_versions WHERE version_id = ?",
                (version_id,),
            )
            row = cursor.fetchone()
            conn.commit()
            created_at = row[0] if row else None
        finally:
            conn.close()
        return DatasetVersion(
            version_id=version_id,
            project_id=project_id,
            job_id=job_id,
            version_tag=version_tag,
            total_images=total_images,
            split_config=split_config,
            export_formats=list(export_formats) if export_formats is not None else None,
            file_path=file_path,
            created_at=created_at,
        )

    def list_versions(self, project_id: str) -> list[DatasetVersion]:
        """列出项目的所有版本（按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT version_id, project_id, job_id, version_tag, total_images, "
                "       split_config, export_formats, file_path, created_at "
                "FROM syn_dataset_versions WHERE project_id = ? "
                "ORDER BY created_at DESC",
                (project_id,),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [
            DatasetVersion(
                version_id=row[0],
                project_id=row[1],
                job_id=row[2],
                version_tag=row[3],
                total_images=row[4],
                split_config=json.loads(row[5]) if row[5] else None,
                export_formats=json.loads(row[6]) if row[6] else None,
                file_path=row[7],
                created_at=row[8],
            )
            for row in rows
        ]

"""
DefectStore - 操作 SQLite 中的 syn_defect_samples 表

同步实现（不使用 ORM、不使用 async），直接使用 sqlite3 操作数据库，
风格参考 core/project/manager.py。
"""
import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Optional


@dataclass
class DefectSample:
    """缺陷样本模型

    Attributes:
        defect_id: 缺陷样本ID（主键）
        project_id: 所属项目ID
        class_name: 类别名称
        annotation_type: 标注类型 (box/polygon/obb/keypoints)
        source_image_path: 源图像路径
        source_annotation: 原始标注数据（JSON 反序列化为 dict）
        extracted_png_path: 抠出的缺陷PNG路径
        angle: 旋转角度（度）
        width: 宽度（像素）
        height: 高度（像素）
        metadata: 元数据（JSON 反序列化为 dict）
        created_at: 创建时间（数据库生成的字符串时间戳）
    """
    defect_id: str
    project_id: str
    class_name: str
    annotation_type: Optional[str] = None
    source_image_path: Optional[str] = None
    source_annotation: Optional[dict] = None
    extracted_png_path: Optional[str] = None
    angle: float = 0.0
    width: Optional[int] = None
    height: Optional[int] = None
    metadata: Optional[dict] = None
    created_at: Optional[str] = None


class DefectStore:
    """缺陷样本存储（SQLite持久化）

    操作 syn_defect_samples 表。每次连接均开启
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
    def _row_to_sample(row: tuple) -> DefectSample:
        """将数据库行转换为 DefectSample 对象（含 JSON 反序列化）。"""
        return DefectSample(
            defect_id=row[0],
            project_id=row[1],
            source_image_path=row[2],
            source_annotation=json.loads(row[3]) if row[3] else None,
            extracted_png_path=row[4],
            class_name=row[5],
            annotation_type=row[6],
            angle=row[7],
            width=row[8],
            height=row[9],
            metadata=json.loads(row[10]) if row[10] else None,
            created_at=row[11],
        )

    # 行字段顺序（与 _row_to_sample 保持一致）
    _SELECT_COLUMNS = (
        "SELECT defect_id, project_id, source_image_path, source_annotation, "
        "extracted_png_path, class_name, annotation_type, angle, width, height, "
        "metadata, created_at FROM syn_defect_samples"
    )

    def add(
        self,
        project_id: str,
        class_name: str,
        annotation_type: str = None,
        source_image_path: str = None,
        source_annotation: dict = None,
        extracted_png_path: str = None,
        angle: float = 0.0,
        width: int = None,
        height: int = None,
        metadata: dict = None,
    ) -> DefectSample:
        """插入缺陷样本记录，返回 DefectSample 对象。

        Args:
            project_id: 所属项目ID（必须存在于 syn_projects 中）
            class_name: 类别名称
            annotation_type: 标注类型 (box/polygon/obb/keypoints)
            source_image_path: 源图像路径
            source_annotation: 原始标注数据（序列化为 JSON 存入数据库）
            extracted_png_path: 抠出的缺陷PNG路径
            angle: 旋转角度（度）
            width: 宽度（像素）
            height: 高度（像素）
            metadata: 元数据（序列化为 JSON 存入数据库）

        Returns:
            创建的 DefectSample 对象（含数据库生成的 created_at）

        Raises:
            sqlite3.IntegrityError: project_id 不存在（外键约束）
        """
        defect_id = uuid.uuid4().hex
        source_annotation_json = (
            json.dumps(source_annotation) if source_annotation is not None else None
        )
        metadata_json = json.dumps(metadata) if metadata is not None else None
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO syn_defect_samples "
                "(defect_id, project_id, source_image_path, source_annotation, "
                " extracted_png_path, class_name, annotation_type, angle, width, "
                " height, metadata) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    defect_id,
                    project_id,
                    source_image_path,
                    source_annotation_json,
                    extracted_png_path,
                    class_name,
                    annotation_type,
                    angle,
                    width,
                    height,
                    metadata_json,
                ),
            )
            cursor.execute(
                "SELECT created_at FROM syn_defect_samples WHERE defect_id = ?",
                (defect_id,),
            )
            row = cursor.fetchone()
            conn.commit()
            created_at = row[0] if row else None
        finally:
            conn.close()
        return DefectSample(
            defect_id=defect_id,
            project_id=project_id,
            class_name=class_name,
            annotation_type=annotation_type,
            source_image_path=source_image_path,
            source_annotation=source_annotation,
            extracted_png_path=extracted_png_path,
            angle=angle,
            width=width,
            height=height,
            metadata=metadata,
            created_at=created_at,
        )

    def get(self, defect_id: str) -> Optional[DefectSample]:
        """根据 defect_id 查询缺陷样本。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                self._SELECT_COLUMNS + " WHERE defect_id = ?",
                (defect_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        if not row:
            return None
        return self._row_to_sample(row)

    def list_by_class(
        self, project_id: str, class_name: str
    ) -> list[DefectSample]:
        """按项目和类别查询缺陷样本（按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                self._SELECT_COLUMNS
                + " WHERE project_id = ? AND class_name = ? ORDER BY created_at DESC",
                (project_id, class_name),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_sample(row) for row in rows]

    def list_all(self, project_id: str) -> list[DefectSample]:
        """列出项目的所有缺陷样本（按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                self._SELECT_COLUMNS
                + " WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_sample(row) for row in rows]

    def list_paginated(
        self,
        project_id: str,
        page: int = 1,
        page_size: int = 50,
        class_name: Optional[str] = None,
    ) -> dict:
        """分页查询缺陷样本（SQL级 LIMIT/OFFSET）。

        Args:
            project_id: 项目ID
            page: 页码（从1开始）
            page_size: 每页数量
            class_name: 可选，按类别过滤

        Returns:
            {"items": [DefectSample...], "total": int, "page": int,
             "page_size": int, "total_pages": int}
        """
        offset = max(0, (page - 1) * page_size)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if class_name:
                cursor.execute(
                    "SELECT COUNT(*) FROM syn_defect_samples "
                    "WHERE project_id = ? AND class_name = ?",
                    (project_id, class_name),
                )
            else:
                cursor.execute(
                    "SELECT COUNT(*) FROM syn_defect_samples WHERE project_id = ?",
                    (project_id,),
                )
            total = cursor.fetchone()[0] or 0

            if class_name:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE project_id = ? AND class_name = ? "
                    "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (project_id, class_name, page_size, offset),
                )
            else:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE project_id = ? "
                    "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (project_id, page_size, offset),
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        items = [self._row_to_sample(row) for row in rows]
        total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    def get_random(
        self,
        project_id: str,
        class_name: str = None,
        exclude_ids: set[str] = None,
        limit: int = 1,
    ) -> list[DefectSample]:
        """随机获取缺陷样本。

        使用 SQL 的 ORDER BY RANDOM() 进行随机采样，可按类别过滤，
        并排除已使用的 ID（避免重复采样）。

        Args:
            project_id: 所属项目ID
            class_name: 可选，按类别过滤
            exclude_ids: 可选，需排除的 defect_id 集合
            limit: 返回数量上限

        Returns:
            随机选取的 DefectSample 列表（可能少于 limit）
        """
        clauses = ["project_id = ?"]
        params: list = [project_id]
        if class_name is not None:
            clauses.append("class_name = ?")
            params.append(class_name)
        if exclude_ids:
            placeholders = ",".join("?" for _ in exclude_ids)
            clauses.append(f"defect_id NOT IN ({placeholders})")
            params.extend(exclude_ids)
        where = " AND ".join(clauses)
        sql = (
            self._SELECT_COLUMNS
            + f" WHERE {where} ORDER BY RANDOM() LIMIT ?"
        )
        params.append(limit)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_sample(row) for row in rows]

    def count(self, project_id: str, class_name: str = None) -> int:
        """统计缺陷样本数量，可按类别过滤。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if class_name is not None:
                cursor.execute(
                    "SELECT COUNT(*) FROM syn_defect_samples "
                    "WHERE project_id = ? AND class_name = ?",
                    (project_id, class_name),
                )
            else:
                cursor.execute(
                    "SELECT COUNT(*) FROM syn_defect_samples WHERE project_id = ?",
                    (project_id,),
                )
            row = cursor.fetchone()
        finally:
            conn.close()
        return row[0] if row else 0

    def delete(self, defect_id: str) -> bool:
        """删除缺陷样本，返回是否删除成功。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM syn_defect_samples WHERE defect_id = ?",
                (defect_id,),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

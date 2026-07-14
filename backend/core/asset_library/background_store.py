"""
BackgroundStore - 操作 SQLite 中的 syn_background_images 表

同步实现（不使用 ORM、不使用 async），直接使用 sqlite3 操作数据库，
风格参考 core/project/manager.py。
"""
import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BackgroundImage:
    """背景图模型（纯Python dataclass，不使用ORM）

    Attributes:
        bg_id: 背景图ID
        project_id: 所属项目ID
        image_path: 图片文件路径
        width: 图片宽度
        height: 图片高度
        source: 来源（cvat_import/manual_upload等）
        metadata: 元数据字典
        created_at: 创建时间（数据库生成的字符串时间戳）
    """
    bg_id: str
    project_id: str
    image_path: str
    width: Optional[int] = None
    height: Optional[int] = None
    source: Optional[str] = None
    metadata: Optional[dict] = field(default_factory=dict)
    created_at: Optional[str] = None


class BackgroundStore:
    """背景图存储器（SQLite持久化）

    操作 syn_background_images 表。每次连接均开启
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

    def add(
        self,
        project_id: str,
        image_path: str,
        width: int = None,
        height: int = None,
        source: str = None,
        metadata: dict = None,
    ) -> BackgroundImage:
        """插入一条背景图记录，返回 BackgroundImage 对象。

        Args:
            project_id: 所属项目ID（必须存在于 syn_projects 中）
            image_path: 图片文件路径
            width: 图片宽度
            height: 图片高度
            source: 来源（cvat_import/manual_upload等）
            metadata: 元数据字典（序列化为 JSON 存入数据库）

        Returns:
            创建的 BackgroundImage 对象（含数据库生成的 created_at）

        Raises:
            sqlite3.IntegrityError: project_id 不存在（外键约束）
        """
        bg_id = uuid.uuid4().hex
        metadata_json = json.dumps(metadata) if metadata is not None else None
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO syn_background_images "
                "(bg_id, project_id, image_path, width, height, source, metadata) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (bg_id, project_id, image_path, width, height, source, metadata_json),
            )
            cursor.execute(
                "SELECT created_at FROM syn_background_images WHERE bg_id = ?",
                (bg_id,),
            )
            row = cursor.fetchone()
            conn.commit()
            created_at = row[0] if row else None
        finally:
            conn.close()
        return BackgroundImage(
            bg_id=bg_id,
            project_id=project_id,
            image_path=image_path,
            width=width,
            height=height,
            source=source,
            metadata=metadata if metadata is not None else {},
            created_at=created_at,
        )

    def get(self, bg_id: str) -> Optional[BackgroundImage]:
        """根据 bg_id 查询背景图，metadata 从 JSON 反序列化。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT bg_id, project_id, image_path, width, height, source, "
                "       metadata, created_at "
                "FROM syn_background_images WHERE bg_id = ?",
                (bg_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        if not row:
            return None
        return self._row_to_background_image(row)

    def list_all(self, project_id: str) -> list[BackgroundImage]:
        """列出项目的所有背景图（按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT bg_id, project_id, image_path, width, height, source, "
                "       metadata, created_at "
                "FROM syn_background_images WHERE project_id = ? "
                "ORDER BY created_at DESC",
                (project_id,),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_background_image(row) for row in rows]

    def list_paginated(
        self,
        project_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """分页查询背景图（SQL级 LIMIT/OFFSET）。

        Args:
            project_id: 项目ID
            page: 页码（从1开始）
            page_size: 每页数量

        Returns:
            {"items": [BackgroundImage...], "total": int, "page": int,
             "page_size": int, "total_pages": int}
        """
        offset = max(0, (page - 1) * page_size)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM syn_background_images WHERE project_id = ?",
                (project_id,),
            )
            total = cursor.fetchone()[0] or 0
            cursor.execute(
                "SELECT bg_id, project_id, image_path, width, height, source, "
                "       metadata, created_at "
                "FROM syn_background_images WHERE project_id = ? "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (project_id, page_size, offset),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        items = [self._row_to_background_image(row) for row in rows]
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
        exclude_ids: set[str] = None,
        limit: int = 1,
    ) -> list[BackgroundImage]:
        """随机获取背景图（使用 ORDER BY RANDOM()），排除已使用的ID。

        Args:
            project_id: 所属项目ID
            exclude_ids: 需要排除的 bg_id 集合
            limit: 返回数量上限

        Returns:
            随机选取的 BackgroundImage 列表（数量可能少于 limit）
        """
        exclude_ids = exclude_ids or set()
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if exclude_ids:
                placeholders = ",".join("?" for _ in exclude_ids)
                sql = (
                    "SELECT bg_id, project_id, image_path, width, height, source, "
                    "       metadata, created_at "
                    "FROM syn_background_images "
                    "WHERE project_id = ? AND bg_id NOT IN (%s) "
                    "ORDER BY RANDOM() LIMIT ?" % placeholders
                )
                params = [project_id, *exclude_ids, limit]
            else:
                sql = (
                    "SELECT bg_id, project_id, image_path, width, height, source, "
                    "       metadata, created_at "
                    "FROM syn_background_images "
                    "WHERE project_id = ? "
                    "ORDER BY RANDOM() LIMIT ?"
                )
                params = [project_id, limit]
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_background_image(row) for row in rows]

    def count(self, project_id: str) -> int:
        """统计项目的背景图数量。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM syn_background_images WHERE project_id = ?",
                (project_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        return row[0] if row else 0

    def delete(self, bg_id: str) -> bool:
        """删除背景图，返回是否删除成功。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM syn_background_images WHERE bg_id = ?",
                (bg_id,),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    @staticmethod
    def _row_to_background_image(row) -> BackgroundImage:
        """将数据库行转换为 BackgroundImage 对象。"""
        return BackgroundImage(
            bg_id=row[0],
            project_id=row[1],
            image_path=row[2],
            width=row[3],
            height=row[4],
            source=row[5],
            metadata=json.loads(row[6]) if row[6] else {},
            created_at=row[7],
        )

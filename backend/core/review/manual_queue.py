"""ManualReviewQueue - 操作 SQLite 中的 syn_review_items 表

同步实现（不使用 ORM、不使用 async），直接使用 sqlite3 操作数据库，
风格参考 core/project/manager.py。

人工复核队列管理：入队、列出待审核、通过/拒绝、列出已通过/已拒绝、统计。
"""
import json
import sqlite3
import uuid
from typing import Optional

from core.review.models import ReviewItem


class ManualReviewQueue:
    """人工复核队列（SQLite持久化）

    操作 syn_review_items 表。每次连接均开启
    PRAGMA foreign_keys=ON，确保 task_id 外键约束生效。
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

    # ------------------------------------------------------------------
    # 内部序列化辅助
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_review_item(row: tuple) -> ReviewItem:
        """将数据库行转换为 ReviewItem 对象（含 JSON 反序列化）。"""
        return ReviewItem(
            item_id=row[0],
            job_id=row[1],
            task_id=row[2],
            image_path=row[3],
            annotations=json.loads(row[4]) if row[4] else [],
            auto_score=row[5],
            auto_issues=json.loads(row[6]) if row[6] else None,
            status=row[7],
            manual_reviewer=row[8],
            manual_comment=row[9],
            created_at=row[10],
        )

    # 行字段顺序（与 _row_to_review_item 保持一致）
    _SELECT_COLUMNS = (
        "SELECT item_id, job_id, task_id, image_path, annotations, "
        "auto_score, auto_issues, status, manual_reviewer, "
        "manual_comment, created_at FROM syn_review_items"
    )

    # ------------------------------------------------------------------
    # 入队
    # ------------------------------------------------------------------
    def enqueue(
        self,
        job_id: str,
        task_id: str,
        image_path: str,
        annotations: list[dict],
        auto_score: float = None,
        auto_issues: list[str] = None,
    ) -> ReviewItem:
        """将合成结果加入复核队列

        Args:
            job_id: 所属作业ID
            task_id: 关联子任务ID（必须存在于 syn_subtasks 中）
            image_path: 合成图片路径
            annotations: 标注信息列表（序列化为 JSON）
            auto_score: 自动评分（可选）
            auto_issues: 自动检测出的问题列表（序列化为 JSON，可选）

        Returns:
            创建的 ReviewItem 对象（含数据库生成的 created_at）

        Raises:
            sqlite3.IntegrityError: task_id 不存在（外键约束）
        """
        item_id = uuid.uuid4().hex
        annotations_json = json.dumps(annotations) if annotations is not None else "[]"
        auto_issues_json = json.dumps(auto_issues) if auto_issues is not None else None

        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO syn_review_items "
                "(item_id, job_id, task_id, image_path, annotations, "
                " auto_score, auto_issues, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')",
                (
                    item_id,
                    job_id,
                    task_id,
                    image_path,
                    annotations_json,
                    auto_score,
                    auto_issues_json,
                ),
            )
            cursor.execute(
                "SELECT created_at FROM syn_review_items WHERE item_id = ?",
                (item_id,),
            )
            row = cursor.fetchone()
            conn.commit()
            created_at = row[0] if row else None
        finally:
            conn.close()

        return ReviewItem(
            item_id=item_id,
            job_id=job_id,
            task_id=task_id,
            image_path=image_path,
            annotations=list(annotations) if annotations is not None else [],
            auto_score=auto_score,
            auto_issues=list(auto_issues) if auto_issues is not None else None,
            status="pending",
            manual_reviewer=None,
            manual_comment=None,
            created_at=created_at,
        )

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def list_pending(self, job_id: str = None, limit: int = 50) -> list[ReviewItem]:
        """列出待复核项（可按 job_id 过滤，按 created_at 倒序）。

        Args:
            job_id: 作业ID过滤（可选）
            limit: 返回条数上限，默认50

        Returns:
            ReviewItem 列表
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if job_id is not None:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE job_id = ? AND status = 'pending' "
                    "ORDER BY created_at DESC LIMIT ?",
                    (job_id, limit),
                )
            else:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE status = 'pending' "
                    "ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_review_item(row) for row in rows]

    def list_approved(self, job_id: str = None) -> list[ReviewItem]:
        """列出已通过的复核项（可按 job_id 过滤，按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if job_id is not None:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE job_id = ? AND status = 'approved' "
                    "ORDER BY created_at DESC",
                    (job_id,),
                )
            else:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE status = 'approved' "
                    "ORDER BY created_at DESC"
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_review_item(row) for row in rows]

    def list_rejected(self, job_id: str = None) -> list[ReviewItem]:
        """列出已拒绝的复核项（可按 job_id 过滤，按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if job_id is not None:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE job_id = ? AND status = 'rejected' "
                    "ORDER BY created_at DESC",
                    (job_id,),
                )
            else:
                cursor.execute(
                    self._SELECT_COLUMNS
                    + " WHERE status = 'rejected' "
                    "ORDER BY created_at DESC"
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_review_item(row) for row in rows]

    def get(self, item_id: str) -> Optional[ReviewItem]:
        """获取单个复核项。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                self._SELECT_COLUMNS + " WHERE item_id = ?",
                (item_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        return self._row_to_review_item(row) if row else None

    def count_by_status(self, job_id: str) -> dict:
        """按状态统计数量

        Args:
            job_id: 作业ID

        Returns:
            {"pending": int, "approved": int, "rejected": int}
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT "
                "  SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending, "
                "  SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved, "
                "  SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected "
                "FROM syn_review_items WHERE job_id = ?",
                (job_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        pending = row[0] if row and row[0] is not None else 0
        approved = row[1] if row and row[1] is not None else 0
        rejected = row[2] if row and row[2] is not None else 0
        return {"pending": pending, "approved": approved, "rejected": rejected}

    # ------------------------------------------------------------------
    # 状态变更
    # ------------------------------------------------------------------
    def approve(
        self,
        item_id: str,
        reviewer: str = None,
        comment: str = None,
    ) -> bool:
        """通过复核

        Args:
            item_id: 复核项ID
            reviewer: 复核员标识（可选）
            comment: 复核备注（可选）

        Returns:
            是否更新成功（item_id 不存在返回 False）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE syn_review_items "
                "SET status = 'approved', manual_reviewer = ?, manual_comment = ? "
                "WHERE item_id = ?",
                (reviewer, comment, item_id),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    def reject(
        self,
        item_id: str,
        reviewer: str = None,
        comment: str = None,
    ) -> bool:
        """拒绝复核

        Args:
            item_id: 复核项ID
            reviewer: 复核员标识（可选）
            comment: 复核备注（可选）

        Returns:
            是否更新成功（item_id 不存在返回 False）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE syn_review_items "
                "SET status = 'rejected', manual_reviewer = ?, manual_comment = ? "
                "WHERE item_id = ?",
                (reviewer, comment, item_id),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    # ------------------------------------------------------------------
    # 删除
    # ------------------------------------------------------------------
    def delete(self, item_id: str) -> bool:
        """删除复核项

        Returns:
            是否删除成功（item_id 不存在返回 False）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM syn_review_items WHERE item_id = ?",
                (item_id,),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

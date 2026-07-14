"""BatchJobManager - 操作 SQLite 中的 syn_batch_jobs 与 syn_subtasks 表

同步实现（不使用 ORM、不使用 async），直接使用 sqlite3 操作数据库，
风格参考 core/project/manager.py。
"""
import json
import random
import sqlite3
import uuid
from typing import Optional

from core.batch_job.models import SynthesisConfig, BatchJob, SubTask


class BatchJobManager:
    """批量作业管理器（SQLite持久化）

    操作 syn_batch_jobs 与 syn_subtasks 两张表。每次连接均开启
    PRAGMA foreign_keys=ON，确保 project_id / job_id / background_id
    外键约束生效。
    """

    # 子任务状态 → syn_batch_jobs 计数字段名
    _STATUS_COLUMN = {
        "pending": "pending",
        "running": "running",
        "completed": "completed",
        "failed": "failed",
    }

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
    def _row_to_batch_job(row: tuple) -> BatchJob:
        """将数据库行转换为 BatchJob 对象（含 config 反序列化）。"""
        return BatchJob(
            job_id=row[0],
            project_id=row[1],
            total_tasks=row[2],
            completed=row[3],
            failed=row[4],
            running=row[5],
            pending=row[6],
            status=row[7],
            config=SynthesisConfig.from_json(row[8]) if row[8] else None,
            created_at=row[9],
        )

    @staticmethod
    def _row_to_subtask(row: tuple) -> SubTask:
        """将数据库行转换为 SubTask 对象（含 JSON 反序列化）。"""
        return SubTask(
            task_id=row[0],
            job_id=row[1],
            background_id=row[2],
            defect_ids=json.loads(row[3]) if row[3] else [],
            status=row[4],
            result_path=row[5],
            error=row[6],
            annotations=json.loads(row[7]) if row[7] else None,
            started_at=row[8],
            completed_at=row[9],
        )

    # syn_subtasks 查询列顺序（与 _row_to_subtask 保持一致）
    _SUBTASK_COLUMNS = (
        "SELECT task_id, job_id, background_id, defect_ids, status, "
        "result_path, error, annotations, started_at, completed_at "
        "FROM syn_subtasks"
    )

    # ------------------------------------------------------------------
    # 作业 CRUD
    # ------------------------------------------------------------------
    def create_job(
        self,
        project_id: str,
        config: SynthesisConfig,
        background_ids: list[str],
        defect_pool: dict[str, list[str]],
        tracker=None,
    ) -> BatchJob:
        """创建批量作业

        生成子任务列表：
        1. 根据 config.target_count 确定子任务数量
        2. 每个子任务随机选择一个背景图
        3. 每个子任务随机选择 1-max_defects_per_image 个缺陷
        4. 如果提供了 tracker（CombinationTracker），跳过已使用的组合
        5. 将子任务批量插入数据库

        Args:
            project_id: 项目ID
            config: 合成配置
            background_ids: 可用背景图ID列表
            defect_pool: {class_name: [defect_id, ...]} 缺陷池
            tracker: 组合去重跟踪器（可选）

        Returns:
            BatchJob 对象

        Raises:
            ValueError: 背景图池为空或缺陷池为空
            sqlite3.IntegrityError: project_id 不存在（外键约束）
        """
        if not background_ids:
            raise ValueError("background_ids 不能为空")
        # 将缺陷池展平为缺陷ID列表
        all_defect_ids: list[str] = []
        for ids in defect_pool.values():
            all_defect_ids.extend(ids)
        if not all_defect_ids:
            raise ValueError("defect_pool 不能为空")

        job_id = uuid.uuid4().hex
        target_count = config.target_count

        # 决定每个子任务的缺陷数量上限
        if config.multi_defect:
            max_d = max(1, min(config.max_defects_per_image, len(all_defect_ids)))
        else:
            max_d = 1

        # 生成子任务数据
        subtasks_data: list[tuple] = []
        # 最多尝试 target_count * 50 次以凑齐 target_count 个不重复组合
        max_attempts = max(target_count * 50, 100)
        attempts = 0
        while len(subtasks_data) < target_count and attempts < max_attempts:
            attempts += 1
            bg_id = random.choice(background_ids)

            # 选择 1..max_d 个缺陷
            if max_d == 1:
                n_defects = 1
            else:
                n_defects = random.randint(1, max_d)
            selected = random.sample(all_defect_ids, n_defects)
            selected_set = set(selected)

            # 如果提供了 tracker，检查组合是否已使用
            if tracker is not None:
                if tracker.is_used(bg_id, selected_set):
                    continue  # 重新选择
                tracker.mark_used(bg_id, selected_set)

            task_id = uuid.uuid4().hex
            subtasks_data.append(
                (task_id, job_id, bg_id, json.dumps(selected))
            )

        # 批量插入数据库
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO syn_batch_jobs "
                "(job_id, project_id, total_tasks, completed, failed, "
                " running, pending, status, config) "
                "VALUES (?, ?, ?, 0, 0, 0, ?, 'pending', ?)",
                (
                    job_id,
                    project_id,
                    len(subtasks_data),
                    len(subtasks_data),
                    config.to_json(),
                ),
            )
            if subtasks_data:
                cursor.executemany(
                    "INSERT INTO syn_subtasks "
                    "(task_id, job_id, background_id, defect_ids, status) "
                    "VALUES (?, ?, ?, ?, 'pending')",
                    subtasks_data,
                )
            cursor.execute(
                "SELECT created_at FROM syn_batch_jobs WHERE job_id = ?",
                (job_id,),
            )
            row = cursor.fetchone()
            conn.commit()
            created_at = row[0] if row else None
        finally:
            conn.close()

        return BatchJob(
            job_id=job_id,
            project_id=project_id,
            total_tasks=len(subtasks_data),
            completed=0,
            failed=0,
            running=0,
            pending=len(subtasks_data),
            status="pending",
            config=config,
            created_at=created_at,
        )

    def get_job(self, job_id: str) -> Optional[BatchJob]:
        """根据 job_id 查询作业，config 从 JSON 反序列化。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT job_id, project_id, total_tasks, completed, failed, "
                "       running, pending, status, config, created_at "
                "FROM syn_batch_jobs WHERE job_id = ?",
                (job_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        if not row:
            return None
        return self._row_to_batch_job(row)

    def list_jobs(self, project_id: str = None) -> list[BatchJob]:
        """列出所有作业（可按 project_id 过滤，按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if project_id is not None:
                cursor.execute(
                    "SELECT job_id, project_id, total_tasks, completed, failed, "
                    "       running, pending, status, config, created_at "
                    "FROM syn_batch_jobs WHERE project_id = ? "
                    "ORDER BY created_at DESC",
                    (project_id,),
                )
            else:
                cursor.execute(
                    "SELECT job_id, project_id, total_tasks, completed, failed, "
                    "       running, pending, status, config, created_at "
                    "FROM syn_batch_jobs ORDER BY created_at DESC"
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_batch_job(row) for row in rows]

    def pause_job(self, job_id: str) -> bool:
        """暂停作业：将 status 改为 paused，running 状态的子任务改为 pending。

        Returns:
            是否更新成功（job_id 不存在返回 False）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # 将 running 状态子任务改回 pending，并更新计数
            cursor.execute(
                "UPDATE syn_subtasks SET status = 'pending', started_at = NULL "
                "WHERE job_id = ? AND status = 'running'",
                (job_id,),
            )
            running_count = cursor.rowcount
            cursor.execute(
                "UPDATE syn_batch_jobs SET status = 'paused', "
                "running = 0, pending = pending + ? WHERE job_id = ?",
                (running_count, job_id),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    def resume_job(self, job_id: str) -> bool:
        """恢复作业：将 status 改为 running。

        Returns:
            是否更新成功（job_id 不存在返回 False）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE syn_batch_jobs SET status = 'running' WHERE job_id = ?",
                (job_id,),
            )
            conn.commit()
            affected = cursor.rowcount
        finally:
            conn.close()
        return affected > 0

    def get_progress(self, job_id: str) -> Optional[dict]:
        """获取作业进度。

        Returns:
            {"total": int, "completed": int, "failed": int,
             "running": int, "pending": int, "status": str}
            job_id 不存在返回 None
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT total_tasks, completed, failed, running, pending, status "
                "FROM syn_batch_jobs WHERE job_id = ?",
                (job_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        if not row:
            return None
        return {
            "total": row[0],
            "completed": row[1],
            "failed": row[2],
            "running": row[3],
            "pending": row[4],
            "status": row[5],
        }

    # ------------------------------------------------------------------
    # 子任务
    # ------------------------------------------------------------------
    def list_subtasks(self, job_id: str, status: str = None) -> list[SubTask]:
        """列出作业的子任务（可按 status 过滤，按 created_at 倒序）。"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if status is not None:
                cursor.execute(
                    self._SUBTASK_COLUMNS
                    + " WHERE job_id = ? AND status = ? ORDER BY rowid DESC",
                    (job_id, status),
                )
            else:
                cursor.execute(
                    self._SUBTASK_COLUMNS
                    + " WHERE job_id = ? ORDER BY rowid DESC",
                    (job_id,),
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [self._row_to_subtask(row) for row in rows]

    def list_subtasks_paginated(
        self,
        job_id: str,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """分页查询子任务（SQL级 LIMIT/OFFSET）。

        Args:
            job_id: 作业ID
            status: 可选，按状态过滤
            page: 页码（从1开始）
            page_size: 每页数量

        Returns:
            {"items": [SubTask...], "total": int, "page": int,
             "page_size": int, "total_pages": int}
        """
        offset = max(0, (page - 1) * page_size)
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            if status is not None:
                cursor.execute(
                    "SELECT COUNT(*) FROM syn_subtasks "
                    "WHERE job_id = ? AND status = ?",
                    (job_id, status),
                )
            else:
                cursor.execute(
                    "SELECT COUNT(*) FROM syn_subtasks WHERE job_id = ?",
                    (job_id,),
                )
            total = cursor.fetchone()[0] or 0

            if status is not None:
                cursor.execute(
                    self._SUBTASK_COLUMNS
                    + " WHERE job_id = ? AND status = ? "
                    "ORDER BY rowid DESC LIMIT ? OFFSET ?",
                    (job_id, status, page_size, offset),
                )
            else:
                cursor.execute(
                    self._SUBTASK_COLUMNS
                    + " WHERE job_id = ? "
                    "ORDER BY rowid DESC LIMIT ? OFFSET ?",
                    (job_id, page_size, offset),
                )
            rows = cursor.fetchall()
        finally:
            conn.close()
        items = [self._row_to_subtask(row) for row in rows]
        total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    def get_next_subtask(self, job_id: str) -> Optional[SubTask]:
        """获取下一个待执行的子任务（status=pending），将其状态改为 running。

        同时更新作业计数器：pending - 1，running + 1，并设 started_at。
        若无 pending 子任务，返回 None。
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # 取最早的 pending 子任务（按插入顺序）
            cursor.execute(
                self._SUBTASK_COLUMNS
                + " WHERE job_id = ? AND status = 'pending' "
                "ORDER BY rowid ASC LIMIT 1",
                (job_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            task_id = row[0]
            cursor.execute(
                "UPDATE syn_subtasks SET status = 'running', "
                "       started_at = CURRENT_TIMESTAMP "
                "WHERE task_id = ? AND status = 'pending'",
                (task_id,),
            )
            if cursor.rowcount == 0:
                # 并发竞争：已被其他进程取走
                return None
            cursor.execute(
                "UPDATE syn_batch_jobs SET pending = pending - 1, "
                "       running = running + 1 "
                "WHERE job_id = ?",
                (job_id,),
            )
            conn.commit()
            # 重新查询以获取 started_at
            cursor.execute(
                self._SUBTASK_COLUMNS + " WHERE task_id = ?",
                (task_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        return self._row_to_subtask(row) if row else None

    def update_subtask_status(
        self,
        task_id: str,
        status: str,
        result_path: str = None,
        error: str = None,
        annotations: list[dict] = None,
    ) -> bool:
        """更新子任务状态，同时更新 job 的计数器。

        状态转换：
        - pending → running: running + 1, pending - 1
        - running → completed: completed + 1, running - 1, 设 completed_at
        - running → failed: failed + 1, running - 1

        Args:
            task_id: 子任务ID
            status: 新状态
            result_path: 合成结果路径（仅 completed 时有意义）
            error: 失败原因（仅 failed 时有意义）
            annotations: 标注信息（仅 completed 时有意义）

        Returns:
            是否更新成功（task_id 不存在返回 False）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # 查询当前状态与所属 job_id
            cursor.execute(
                "SELECT status, job_id FROM syn_subtasks WHERE task_id = ?",
                (task_id,),
            )
            row = cursor.fetchone()
            if not row:
                return False
            old_status, job_id = row[0], row[1]

            # 构造 UPDATE 子任务的 SQL
            annotations_json = (
                json.dumps(annotations) if annotations is not None else None
            )
            if status == "completed":
                cursor.execute(
                    "UPDATE syn_subtasks SET status = ?, result_path = ?, "
                    "       error = ?, annotations = ?, "
                    "       completed_at = CURRENT_TIMESTAMP "
                    "WHERE task_id = ?",
                    (status, result_path, error, annotations_json, task_id),
                )
            else:
                cursor.execute(
                    "UPDATE syn_subtasks SET status = ?, result_path = ?, "
                    "       error = ?, annotations = ? "
                    "WHERE task_id = ?",
                    (status, result_path, error, annotations_json, task_id),
                )
            if cursor.rowcount == 0:
                return False

            # 更新 job 计数器：旧状态 -1，新状态 + 1
            old_col = self._STATUS_COLUMN.get(old_status)
            new_col = self._STATUS_COLUMN.get(status)
            if old_col and new_col and old_col != new_col:
                cursor.execute(
                    f"UPDATE syn_batch_jobs SET "
                    f"{old_col} = {old_col} - 1, "
                    f"{new_col} = {new_col} + 1 "
                    f"WHERE job_id = ?",
                    (job_id,),
                )
            conn.commit()
        finally:
            conn.close()
        return True

    def update_job_status(self, job_id: str) -> str:
        """根据子任务状态自动更新作业状态。

        - 全部 completed → "completed"
        - 全部 completed/failed（无 pending/running）→ "completed"
        - 否则 → "running"

        Returns:
            更新后的作业状态字符串；job_id 不存在返回 "running"（兜底）
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT "
                "  SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending, "
                "  SUM(CASE WHEN status = 'running' THEN 1 ELSE 0 END) AS running "
                "FROM syn_subtasks WHERE job_id = ?",
                (job_id,),
            )
            row = cursor.fetchone()
            pending = row[0] if row and row[0] is not None else 0
            running = row[1] if row and row[1] is not None else 0

            if pending == 0 and running == 0:
                new_status = "completed"
            else:
                new_status = "running"

            cursor.execute(
                "UPDATE syn_batch_jobs SET status = ? WHERE job_id = ?",
                (new_status, job_id),
            )
            conn.commit()
        finally:
            conn.close()
        return new_status

    def update_subtask_status_for_failed_job(self, job_id: str, error: str):
        """作业整体失败时，将所有 running/pending 状态的子任务标记为 failed。

        同时将 syn_batch_jobs 的 running/pending 计数清零、failed 计数累加，
        并将作业状态置为 failed。

        Args:
            job_id: 作业ID
            error: 失败原因

        Returns:
            被标记为 failed 的子任务数量
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # 将 running/pending 的子任务改为 failed
            cursor.execute(
                "UPDATE syn_subtasks SET status = 'failed', error = ?, "
                "       completed_at = CURRENT_TIMESTAMP "
                "WHERE job_id = ? AND status IN ('running', 'pending')",
                (f"Job failed: {error}", job_id),
            )
            affected = cursor.rowcount
            # 更新 job 计数器
            if affected > 0:
                cursor.execute(
                    "UPDATE syn_batch_jobs SET running = 0, pending = 0, "
                    "       failed = failed + ?, status = 'failed' "
                    "WHERE job_id = ?",
                    (affected, job_id),
                )
            else:
                # 没有子任务需要更新时，仅标记作业状态
                cursor.execute(
                    "UPDATE syn_batch_jobs SET status = 'failed' "
                    "WHERE job_id = ?",
                    (job_id,),
                )
            conn.commit()
            return affected
        finally:
            conn.close()

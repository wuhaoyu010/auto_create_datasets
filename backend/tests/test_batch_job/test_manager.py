"""BatchJobManager 测试

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
验证 syn_batch_jobs 与 syn_subtasks 的全部操作。
"""
import os
import tempfile

import pytest


@pytest.fixture
def db_path():
    path = tempfile.mktemp(suffix=".db")
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def setup(db_path):
    from api.models.store_sqlite import TaskStoreSQLite
    TaskStoreSQLite(db_path)
    from core.project.manager import ProjectManager
    from core.project.models import ClassSchema
    from core.asset_library.defect_store import DefectStore
    from core.asset_library.background_store import BackgroundStore
    from core.batch_job.manager import BatchJobManager

    pm = ProjectManager(db_path)
    pm.create_project("test", [ClassSchema("smoke", "box", "#FF0000")])
    project_id = pm.list_projects()[0].project_id

    ds = DefectStore(db_path)
    defect_ids = []
    for i in range(10):
        d = ds.add(project_id, "smoke", annotation_type="box")
        defect_ids.append(d.defect_id)

    bs = BackgroundStore(db_path)
    bg_ids = []
    for i in range(5):
        b = bs.add(project_id, f"/path/bg_{i}.jpg", width=1920, height=1080)
        bg_ids.append(b.bg_id)

    return BatchJobManager(db_path), project_id, bg_ids, defect_ids


class TestBatchJobCreate:
    """作业创建相关测试"""

    def test_create_job(self, setup):
        from core.batch_job.models import BatchJob, SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=10)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        # 验证返回值
        assert isinstance(job, BatchJob)
        assert job.job_id
        assert job.project_id == project_id
        assert job.total_tasks == 10
        assert job.completed == 0
        assert job.failed == 0
        assert job.running == 0
        assert job.pending == 10
        assert job.status == "pending"
        assert job.config is not None
        assert job.config.target_count == 10
        assert job.created_at is not None

    def test_create_job_subtasks_created(self, setup):
        """验证子任务数量等于 target_count"""
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=8)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtasks = manager.list_subtasks(job.job_id)
        assert len(subtasks) == 8
        # 所有子任务初始状态为 pending
        for st in subtasks:
            assert st.status == "pending"
            assert st.background_id in bg_ids
            assert len(st.defect_ids) == 1  # 默认单缺陷
            assert st.defect_ids[0] in defect_ids

    def test_create_job_with_tracker(self, setup):
        """使用 CombinationTracker 验证去重"""
        from core.batch_job.models import SynthesisConfig
        from core.synthesis.tracker import CombinationTracker
        manager, project_id, bg_ids, defect_ids = setup
        # 5 张背景 + 10 个缺陷，单缺陷模式共 50 种组合，远大于 target_count=5
        tracker = CombinationTracker()
        config = SynthesisConfig(target_count=5, max_defects_per_image=1)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
            tracker=tracker,
        )
        # tracker 应记录了 5 个组合
        assert tracker.count == 5
        # 子任务组合应全部唯一
        subtasks = manager.list_subtasks(job.job_id)
        assert len(subtasks) == 5
        seen = set()
        for st in subtasks:
            key = (st.background_id, tuple(sorted(st.defect_ids)))
            assert key not in seen, "出现重复组合"
            seen.add(key)


class TestBatchJobQuery:
    """作业查询相关测试"""

    def test_get_job(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=3, aug_preset="spring")
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        fetched = manager.get_job(job.job_id)
        assert fetched is not None
        assert fetched.job_id == job.job_id
        assert fetched.project_id == project_id
        assert fetched.total_tasks == 3
        assert fetched.pending == 3
        assert fetched.status == "pending"
        # config 反序列化验证
        assert fetched.config is not None
        assert fetched.config.target_count == 3
        assert fetched.config.aug_preset == "spring"

    def test_get_job_not_found(self, setup):
        manager, *_ = setup
        assert manager.get_job("nonexistent_job_id") is None

    def test_list_jobs(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=2)
        manager.create_job(project_id, config, bg_ids, {"smoke": defect_ids})
        manager.create_job(project_id, config, bg_ids, {"smoke": defect_ids})
        jobs = manager.list_jobs()
        assert len(jobs) == 2
        assert all(j.project_id == project_id for j in jobs)

    def test_list_jobs_by_project(self, setup, db_path):
        """按项目过滤：不同项目的作业互不影响"""
        from api.models.store_sqlite import TaskStoreSQLite
        TaskStoreSQLite(db_path)
        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        from core.asset_library.defect_store import DefectStore
        from core.asset_library.background_store import BackgroundStore
        from core.batch_job.manager import BatchJobManager
        from core.batch_job.models import SynthesisConfig

        manager, project_id, bg_ids, defect_ids = setup

        # 创建第二个项目
        pm = ProjectManager(db_path)
        pm.create_project("other", [ClassSchema("smoke", "box", "#FF0000")])
        # 按名称过滤获取 "other" 项目（避免 created_at 相同时排序不确定）
        other_project_id = [
            p for p in pm.list_projects() if p.name == "other"
        ][0].project_id
        assert other_project_id != project_id

        ds = DefectStore(db_path)
        d = ds.add(other_project_id, "smoke", annotation_type="box")
        bs = BackgroundStore(db_path)
        b = bs.add(other_project_id, "/path/other.jpg", width=1920, height=1080)

        config = SynthesisConfig(target_count=2)
        manager.create_job(project_id, config, bg_ids, {"smoke": defect_ids})
        manager.create_job(
            other_project_id, config, [b.bg_id], {"smoke": [d.defect_id]}
        )

        # 全部
        all_jobs = manager.list_jobs()
        assert len(all_jobs) == 2
        # 按项目过滤
        p1_jobs = manager.list_jobs(project_id)
        assert len(p1_jobs) == 1
        assert p1_jobs[0].project_id == project_id
        p2_jobs = manager.list_jobs(other_project_id)
        assert len(p2_jobs) == 1
        assert p2_jobs[0].project_id == other_project_id


class TestBatchJobPauseResume:
    """暂停 / 恢复相关测试"""

    def test_pause_job(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=5)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        # 取一个 running 子任务
        manager.get_next_subtask(job.job_id)
        # 暂停
        ok = manager.pause_job(job.job_id)
        assert ok is True
        fetched = manager.get_job(job.job_id)
        assert fetched.status == "paused"
        # running 子任务回到 pending，计数器同步
        assert fetched.running == 0
        assert fetched.pending == 5
        # 暂停不存在的作业返回 False
        assert manager.pause_job("nonexistent") is False

    def test_resume_job(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=3)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        manager.pause_job(job.job_id)
        assert manager.get_job(job.job_id).status == "paused"
        ok = manager.resume_job(job.job_id)
        assert ok is True
        assert manager.get_job(job.job_id).status == "running"
        # 恢复不存在的作业返回 False
        assert manager.resume_job("nonexistent") is False


class TestBatchJobProgress:
    """进度查询相关测试"""

    def test_get_progress(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=4)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        # 初始进度
        progress = manager.get_progress(job.job_id)
        assert progress == {
            "total": 4,
            "completed": 0,
            "failed": 0,
            "running": 0,
            "pending": 4,
            "status": "pending",
        }
        # 取一个 running
        manager.get_next_subtask(job.job_id)
        progress = manager.get_progress(job.job_id)
        assert progress["running"] == 1
        assert progress["pending"] == 3
        # 不存在的 job_id 返回 None
        assert manager.get_progress("nonexistent") is None


class TestSubTask:
    """子任务相关测试"""

    def test_list_subtasks(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=5)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        subtasks = manager.list_subtasks(job.job_id)
        assert len(subtasks) == 5
        for st in subtasks:
            assert st.job_id == job.job_id
            assert st.background_id in bg_ids

    def test_list_subtasks_filter_status(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=4)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        # 取 2 个 running
        manager.get_next_subtask(job.job_id)
        manager.get_next_subtask(job.job_id)
        pending = manager.list_subtasks(job.job_id, status="pending")
        running = manager.list_subtasks(job.job_id, status="running")
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(pending) == 2
        assert len(running) == 2
        assert len(completed) == 0

    def test_get_next_subtask(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=3)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        st = manager.get_next_subtask(job.job_id)
        assert st is not None
        assert st.status == "running"
        assert st.started_at is not None
        # 计数器更新
        progress = manager.get_progress(job.job_id)
        assert progress["running"] == 1
        assert progress["pending"] == 2
        # 取完所有 pending 后返回 None
        manager.get_next_subtask(job.job_id)
        manager.get_next_subtask(job.job_id)
        assert manager.get_next_subtask(job.job_id) is None

    def test_update_subtask_status_completed(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=3)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        st = manager.get_next_subtask(job.job_id)
        ok = manager.update_subtask_status(
            st.task_id,
            "completed",
            result_path="/out/1.png",
            annotations=[{"class_name": "smoke", "bbox": [1, 2, 3, 4]}],
        )
        assert ok is True
        # 计数器
        progress = manager.get_progress(job.job_id)
        assert progress["completed"] == 1
        assert progress["running"] == 0
        assert progress["pending"] == 2
        # 子任务字段
        subtasks = manager.list_subtasks(job.job_id, status="completed")
        assert len(subtasks) == 1
        assert subtasks[0].result_path == "/out/1.png"
        assert subtasks[0].annotations == [
            {"class_name": "smoke", "bbox": [1, 2, 3, 4]}
        ]
        assert subtasks[0].completed_at is not None

    def test_update_subtask_status_failed(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=3)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        st = manager.get_next_subtask(job.job_id)
        ok = manager.update_subtask_status(
            st.task_id, "failed", error="timeout"
        )
        assert ok is True
        progress = manager.get_progress(job.job_id)
        assert progress["failed"] == 1
        assert progress["running"] == 0
        assert progress["pending"] == 2
        subtasks = manager.list_subtasks(job.job_id, status="failed")
        assert len(subtasks) == 1
        assert subtasks[0].error == "timeout"

    def test_update_subtask_status_not_found(self, setup):
        manager, *_ = setup
        ok = manager.update_subtask_status("nonexistent", "completed")
        assert ok is False


class TestUpdateJobStatus:
    """update_job_status 自动状态推导测试"""

    def test_update_job_status(self, setup):
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=2)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        # 初始：有 pending，应推导为 running
        status = manager.update_job_status(job.job_id)
        assert status == "running"
        assert manager.get_job(job.job_id).status == "running"

        # 完成 1 个，仍有 pending，应仍为 running
        st1 = manager.get_next_subtask(job.job_id)
        manager.update_subtask_status(st1.task_id, "completed")
        status = manager.update_job_status(job.job_id)
        assert status == "running"

        # 完成最后一个 → completed
        st2 = manager.get_next_subtask(job.job_id)
        manager.update_subtask_status(st2.task_id, "completed")
        status = manager.update_job_status(job.job_id)
        assert status == "completed"
        assert manager.get_job(job.job_id).status == "completed"

    def test_update_job_status_with_failed(self, setup):
        """有失败的也算完成（无 pending/running 时）"""
        from core.batch_job.models import SynthesisConfig
        manager, project_id, bg_ids, defect_ids = setup
        config = SynthesisConfig(target_count=2)
        job = manager.create_job(
            project_id, config, bg_ids, {"smoke": defect_ids}
        )
        st1 = manager.get_next_subtask(job.job_id)
        manager.update_subtask_status(st1.task_id, "completed")
        st2 = manager.get_next_subtask(job.job_id)
        manager.update_subtask_status(st2.task_id, "failed", error="err")
        status = manager.update_job_status(job.job_id)
        assert status == "completed"

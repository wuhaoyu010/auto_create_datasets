"""ManualReviewQueue 测试

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
预置 job 和 subtask 以满足外键约束，验证 syn_review_items 的全部操作。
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
    from core.batch_job.models import SynthesisConfig
    from core.review.manual_queue import ManualReviewQueue

    pm = ProjectManager(db_path)
    pm.create_project("test", [ClassSchema("smoke", "box", "#FF0000")])
    project_id = pm.list_projects()[0].project_id

    ds = DefectStore(db_path)
    defect_ids = [ds.add(project_id, "smoke").defect_id for _ in range(3)]

    bs = BackgroundStore(db_path)
    bg_ids = [bs.add(project_id, f"/path/bg_{i}.jpg").bg_id for i in range(2)]

    jm = BatchJobManager(db_path)
    job = jm.create_job(project_id, SynthesisConfig(target_count=2), bg_ids, {"smoke": defect_ids})
    job_id = job.job_id

    # 获取一个subtask的task_id用于测试
    subtasks = jm.list_subtasks(job_id)
    task_id = subtasks[0].task_id

    return ManualReviewQueue(db_path), job_id, task_id


class TestEnqueue:
    """入队相关测试"""

    def test_enqueue(self, setup):
        from core.review.models import ReviewItem
        queue, job_id, task_id = setup
        annotations = [{"class_name": "smoke", "bbox": [10, 20, 30, 40]}]
        item = queue.enqueue(
            job_id=job_id,
            task_id=task_id,
            image_path="/out/result.png",
            annotations=annotations,
        )
        # 验证返回值
        assert isinstance(item, ReviewItem)
        assert item.item_id
        assert item.job_id == job_id
        assert item.task_id == task_id
        assert item.image_path == "/out/result.png"
        assert item.annotations == annotations
        assert item.auto_score is None
        assert item.auto_issues is None
        assert item.status == "pending"
        assert item.manual_reviewer is None
        assert item.manual_comment is None
        assert item.created_at is not None

    def test_enqueue_with_auto_score(self, setup):
        """带auto_score和auto_issues入队"""
        queue, job_id, task_id = setup
        annotations = [{"class_name": "smoke", "bbox": [1, 2, 3, 4]}]
        item = queue.enqueue(
            job_id=job_id,
            task_id=task_id,
            image_path="/out/result2.png",
            annotations=annotations,
            auto_score=0.85,
            auto_issues=["blurry", "low_contrast"],
        )
        assert item.auto_score == 0.85
        assert item.auto_issues == ["blurry", "low_contrast"]
        # 重新查询验证序列化往返
        fetched = queue.get(item.item_id)
        assert fetched is not None
        assert fetched.auto_score == 0.85
        assert fetched.auto_issues == ["blurry", "low_contrast"]


class TestListPending:
    """列出待复核"""

    def test_list_pending(self, setup):
        queue, job_id, task_id = setup
        # 入队3个
        for i in range(3):
            queue.enqueue(
                job_id=job_id,
                task_id=task_id,
                image_path=f"/out/{i}.png",
                annotations=[],
            )
        pending = queue.list_pending()
        assert len(pending) == 3
        # 全部应为 pending
        for item in pending:
            assert item.status == "pending"
        # 验证默认按 created_at 倒序（最后插入的在前）
        # （SQLite 默认精度为秒，此处仅验证数量）

    def test_list_pending_by_job(self, setup, db_path):
        """按 job 过滤"""
        from api.models.store_sqlite import TaskStoreSQLite
        TaskStoreSQLite(db_path)
        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        from core.asset_library.defect_store import DefectStore
        from core.asset_library.background_store import BackgroundStore
        from core.batch_job.manager import BatchJobManager
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        queue, job_id, task_id = setup

        # 创建第二个 job
        pm = ProjectManager(db_path)
        project_id = pm.list_projects()[0].project_id
        ds = DefectStore(db_path)
        defect_ids = [ds.add(project_id, "smoke").defect_id for _ in range(2)]
        bs = BackgroundStore(db_path)
        bg_ids = [bs.add(project_id, f"/path/extra_{i}.jpg").bg_id for i in range(2)]
        jm = BatchJobManager(db_path)
        job2 = jm.create_job(
            project_id, SynthesisConfig(target_count=1), bg_ids, {"smoke": defect_ids}
        )
        task2_id = jm.list_subtasks(job2.job_id)[0].task_id

        # 各入队2个
        for i in range(2):
            queue.enqueue(job_id, task_id, f"/out/a_{i}.png", [])
        for i in range(2):
            queue.enqueue(job2.job_id, task2_id, f"/out/b_{i}.png", [])

        # 按 job 过滤
        p1 = queue.list_pending(job_id=job_id)
        p2 = queue.list_pending(job_id=job2.job_id)
        assert len(p1) == 2
        assert len(p2) == 2
        assert all(it.job_id == job_id for it in p1)
        assert all(it.job_id == job2.job_id for it in p2)

        # 不带过滤返回全部4个
        all_pending = queue.list_pending()
        assert len(all_pending) == 4


class TestApproveReject:
    """通过 / 拒绝相关测试"""

    def test_approve(self, setup):
        queue, job_id, task_id = setup
        item = queue.enqueue(job_id, task_id, "/out/x.png", [])
        ok = queue.approve(item.item_id)
        assert ok is True
        # 验证状态变为 approved
        fetched = queue.get(item.item_id)
        assert fetched is not None
        assert fetched.status == "approved"

    def test_reject(self, setup):
        queue, job_id, task_id = setup
        item = queue.enqueue(job_id, task_id, "/out/y.png", [])
        ok = queue.reject(item.item_id)
        assert ok is True
        fetched = queue.get(item.item_id)
        assert fetched is not None
        assert fetched.status == "rejected"

    def test_approve_with_reviewer(self, setup):
        """验证 reviewer 和 comment 保存"""
        queue, job_id, task_id = setup
        item = queue.enqueue(job_id, task_id, "/out/z.png", [])
        ok = queue.approve(item.item_id, reviewer="alice", comment="looks good")
        assert ok is True
        fetched = queue.get(item.item_id)
        assert fetched is not None
        assert fetched.status == "approved"
        assert fetched.manual_reviewer == "alice"
        assert fetched.manual_comment == "looks good"

    def test_approve_not_found(self, setup):
        """不存在的 item 返回 False"""
        queue, *_ = setup
        assert queue.approve("nonexistent_item") is False
        assert queue.reject("nonexistent_item") is False


class TestListApprovedRejected:
    """列出已通过 / 已拒绝"""

    def test_list_approved(self, setup):
        queue, job_id, task_id = setup
        # 入队3个：1个 approved, 1个 rejected, 1个 pending
        it1 = queue.enqueue(job_id, task_id, "/out/1.png", [])
        it2 = queue.enqueue(job_id, task_id, "/out/2.png", [])
        it3 = queue.enqueue(job_id, task_id, "/out/3.png", [])
        queue.approve(it1.item_id)
        queue.reject(it2.item_id)

        approved = queue.list_approved()
        assert len(approved) == 1
        assert approved[0].item_id == it1.item_id
        assert approved[0].status == "approved"
        # pending 不在 approved 列表
        approved_ids = {a.item_id for a in approved}
        assert it3.item_id not in approved_ids

    def test_list_rejected(self, setup):
        queue, job_id, task_id = setup
        it1 = queue.enqueue(job_id, task_id, "/out/1.png", [])
        it2 = queue.enqueue(job_id, task_id, "/out/2.png", [])
        queue.approve(it1.item_id)
        queue.reject(it2.item_id)

        rejected = queue.list_rejected()
        assert len(rejected) == 1
        assert rejected[0].item_id == it2.item_id
        assert rejected[0].status == "rejected"


class TestGet:
    """获取单个"""

    def test_get(self, setup):
        queue, job_id, task_id = setup
        annotations = [{"class_name": "smoke", "bbox": [1, 2, 3, 4]}]
        item = queue.enqueue(job_id, task_id, "/out/get.png", annotations)
        fetched = queue.get(item.item_id)
        assert fetched is not None
        assert fetched.item_id == item.item_id
        assert fetched.job_id == job_id
        assert fetched.task_id == task_id
        assert fetched.image_path == "/out/get.png"
        assert fetched.annotations == annotations
        assert fetched.status == "pending"

    def test_get_not_found(self, setup):
        """不存在的返回 None"""
        queue, *_ = setup
        assert queue.get("nonexistent_item") is None


class TestCountByStatus:
    """统计各状态数量"""

    def test_count_by_status(self, setup):
        queue, job_id, task_id = setup
        # 初始 0
        counts = queue.count_by_status(job_id)
        assert counts == {"pending": 0, "approved": 0, "rejected": 0}

        # 入队4个
        items = [queue.enqueue(job_id, task_id, f"/out/{i}.png", []) for i in range(4)]
        # 2 pending, 1 approved, 1 rejected
        queue.approve(items[0].item_id)
        queue.reject(items[1].item_id)

        counts = queue.count_by_status(job_id)
        assert counts == {"pending": 2, "approved": 1, "rejected": 1}


class TestDelete:
    """删除"""

    def test_delete(self, setup):
        queue, job_id, task_id = setup
        item = queue.enqueue(job_id, task_id, "/out/del.png", [])
        ok = queue.delete(item.item_id)
        assert ok is True
        # 删除后 get 返回 None
        assert queue.get(item.item_id) is None
        # 再次删除返回 False
        assert queue.delete(item.item_id) is False

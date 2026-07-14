"""
DefectStore 测试

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
并通过 ProjectManager 预置一个项目（满足外键约束），验证
syn_defect_samples 表的全部操作。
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
def store(db_path):
    from api.models.store_sqlite import TaskStoreSQLite
    TaskStoreSQLite(db_path)  # 初始化表结构
    from core.project.manager import ProjectManager
    pm = ProjectManager(db_path)
    from core.project.models import ClassSchema
    pm.create_project("test_project", [ClassSchema("smoke", "box", "#FF0000")])
    # 获取 project_id
    projects = pm.list_projects()
    project_id = projects[0].project_id
    from core.asset_library.defect_store import DefectStore
    return DefectStore(db_path), project_id


class TestDefectStore:
    """DefectStore 缺陷样本存储测试"""

    def test_add(self, store):
        ds, project_id = store
        from core.asset_library.defect_store import DefectSample
        sample = ds.add(
            project_id=project_id,
            class_name="smoke",
            annotation_type="box",
            source_image_path="/data/img/001.png",
            source_annotation={"x": 10, "y": 20, "w": 100, "h": 50},
            extracted_png_path="/data/png/001.png",
            angle=15.5,
            width=100,
            height=50,
            metadata={"source": "cvat", "frame": 3},
        )
        # 验证返回值类型与字段
        assert isinstance(sample, DefectSample)
        assert sample.defect_id
        assert sample.project_id == project_id
        assert sample.class_name == "smoke"
        assert sample.annotation_type == "box"
        assert sample.source_image_path == "/data/img/001.png"
        assert sample.source_annotation == {"x": 10, "y": 20, "w": 100, "h": 50}
        assert sample.extracted_png_path == "/data/png/001.png"
        assert sample.angle == 15.5
        assert sample.width == 100
        assert sample.height == 50
        assert sample.metadata == {"source": "cvat", "frame": 3}
        assert sample.created_at is not None

    def test_get(self, store):
        ds, project_id = store
        ds.add(
            project_id=project_id,
            class_name="smoke",
            annotation_type="polygon",
            source_annotation={"points": [[0, 0], [10, 0], [10, 10]]},
            angle=90.0,
            width=10,
            height=10,
            metadata={"conf": 0.95},
        )
        # 通过 list_all 拿到 defect_id 再 get
        samples = ds.list_all(project_id)
        assert len(samples) == 1
        fetched = ds.get(samples[0].defect_id)
        assert fetched is not None
        assert fetched.defect_id == samples[0].defect_id
        assert fetched.project_id == project_id
        assert fetched.class_name == "smoke"
        assert fetched.annotation_type == "polygon"
        # 验证 JSON 反序列化
        assert fetched.source_annotation == {"points": [[0, 0], [10, 0], [10, 10]]}
        assert fetched.metadata == {"conf": 0.95}
        assert fetched.angle == 90.0
        assert fetched.width == 10
        assert fetched.height == 10
        assert fetched.created_at is not None

    def test_get_not_found(self, store):
        ds, _ = store
        assert ds.get("nonexistent_id") is None

    def test_list_by_class(self, store):
        ds, project_id = store
        ds.add(project_id=project_id, class_name="smoke")
        ds.add(project_id=project_id, class_name="fire")
        ds.add(project_id=project_id, class_name="smoke")
        ds.add(project_id=project_id, class_name="fire")
        smoke_list = ds.list_by_class(project_id, "smoke")
        fire_list = ds.list_by_class(project_id, "fire")
        assert len(smoke_list) == 2
        assert len(fire_list) == 2
        assert all(s.class_name == "smoke" for s in smoke_list)
        assert all(s.class_name == "fire" for s in fire_list)

    def test_list_all(self, store):
        ds, project_id = store
        ds.add(project_id=project_id, class_name="smoke")
        ds.add(project_id=project_id, class_name="fire")
        ds.add(project_id=project_id, class_name="dent")
        all_samples = ds.list_all(project_id)
        assert len(all_samples) == 3
        # 全部属于该项目
        assert all(s.project_id == project_id for s in all_samples)

    def test_get_random(self, store):
        ds, project_id = store
        # 准备 5 个样本
        for i in range(5):
            ds.add(
                project_id=project_id,
                class_name="smoke",
                source_image_path=f"/img/{i}.png",
            )
        # 随机获取 3 个
        picked = ds.get_random(project_id, limit=3)
        assert len(picked) == 3
        # 全部属于该项目与类别
        assert all(s.project_id == project_id for s in picked)
        assert all(s.class_name == "smoke" for s in picked)
        # 返回的 ID 互不相同
        ids = {s.defect_id for s in picked}
        assert len(ids) == 3

    def test_get_random_exclude(self, store):
        ds, project_id = store
        # 准备 5 个样本，并记录 ID
        created_ids = []
        for i in range(5):
            s = ds.add(project_id=project_id, class_name="smoke")
            created_ids.append(s.defect_id)
        # 排除前 4 个，则只能取到最后 1 个
        exclude = set(created_ids[:4])
        picked = ds.get_random(
            project_id, exclude_ids=exclude, limit=10
        )
        assert len(picked) == 1
        assert picked[0].defect_id == created_ids[4]
        # 排除所有，应返回空
        picked_empty = ds.get_random(
            project_id, exclude_ids=set(created_ids), limit=10
        )
        assert picked_empty == []

    def test_count(self, store):
        ds, project_id = store
        ds.add(project_id=project_id, class_name="smoke")
        ds.add(project_id=project_id, class_name="fire")
        ds.add(project_id=project_id, class_name="smoke")
        assert ds.count(project_id) == 3

    def test_count_by_class(self, store):
        ds, project_id = store
        ds.add(project_id=project_id, class_name="smoke")
        ds.add(project_id=project_id, class_name="fire")
        ds.add(project_id=project_id, class_name="smoke")
        ds.add(project_id=project_id, class_name="smoke")
        assert ds.count(project_id, "smoke") == 3
        assert ds.count(project_id, "fire") == 1
        assert ds.count(project_id, "nonexistent") == 0

    def test_delete(self, store):
        ds, project_id = store
        sample = ds.add(project_id=project_id, class_name="smoke")
        ok = ds.delete(sample.defect_id)
        assert ok is True
        assert ds.get(sample.defect_id) is None

    def test_delete_not_found(self, store):
        ds, _ = store
        assert ds.delete("nonexistent_id") is False

"""
BackgroundStore 测试

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
验证 syn_background_images 表的全部操作。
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
    projects = pm.list_projects()
    project_id = projects[0].project_id
    from core.asset_library.background_store import BackgroundStore
    return BackgroundStore(db_path), project_id


class TestBackgroundStore:
    """BackgroundStore 背景图相关方法测试"""

    def test_add(self, store):
        bg_store, project_id = store
        from core.asset_library.background_store import BackgroundImage
        bg = bg_store.add(
            project_id=project_id,
            image_path="/data/bg/001.png",
            width=1920,
            height=1080,
            source="manual_upload",
            metadata={"camera": " Sony A7", "location": "factory_A"},
        )
        # 验证返回值
        assert isinstance(bg, BackgroundImage)
        assert bg.bg_id
        assert bg.project_id == project_id
        assert bg.image_path == "/data/bg/001.png"
        assert bg.width == 1920
        assert bg.height == 1080
        assert bg.source == "manual_upload"
        assert bg.metadata == {"camera": " Sony A7", "location": "factory_A"}
        assert bg.created_at is not None

    def test_add_minimal(self, store):
        """仅传必填参数，验证可选字段默认值"""
        bg_store, project_id = store
        bg = bg_store.add(project_id=project_id, image_path="/data/bg/002.png")
        assert bg.width is None
        assert bg.height is None
        assert bg.source is None
        # metadata 默认为空 dict
        assert bg.metadata == {}

    def test_get(self, store):
        bg_store, project_id = store
        bg = bg_store.add(
            project_id=project_id,
            image_path="/data/bg/003.png",
            width=800,
            height=600,
            source="cvat_import",
            metadata={"task_id": "cvat-123", "tags": ["indoor", "day"]},
        )
        fetched = bg_store.get(bg.bg_id)
        assert fetched is not None
        assert fetched.bg_id == bg.bg_id
        assert fetched.project_id == project_id
        assert fetched.image_path == "/data/bg/003.png"
        assert fetched.width == 800
        assert fetched.height == 600
        assert fetched.source == "cvat_import"
        # 验证 JSON 反序列化
        assert fetched.metadata == {"task_id": "cvat-123", "tags": ["indoor", "day"]}
        assert fetched.created_at is not None

    def test_get_not_found(self, store):
        bg_store, _ = store
        assert bg_store.get("nonexistent_id") is None

    def test_list_all(self, store):
        bg_store, project_id = store
        bg_store.add(project_id=project_id, image_path="/data/bg/a.png")
        bg_store.add(project_id=project_id, image_path="/data/bg/b.png")
        bg_store.add(project_id=project_id, image_path="/data/bg/c.png")
        bgs = bg_store.list_all(project_id)
        assert len(bgs) == 3
        paths = {bg.image_path for bg in bgs}
        assert paths == {"/data/bg/a.png", "/data/bg/b.png", "/data/bg/c.png"}

    def test_list_all_empty(self, store):
        bg_store, project_id = store
        assert bg_store.list_all(project_id) == []

    def test_list_all_isolated(self, store):
        """不同项目的背景图互不影响"""
        bg_store, project_id = store
        # 创建第二个项目
        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        pm = ProjectManager(bg_store.db_path)
        pm.create_project("test_project_2", [ClassSchema("smoke", "box", "#FF0000")])
        # 从项目列表中找到第二个项目（避免依赖 created_at 排序的不确定性）
        project_id_2 = None
        for p in pm.list_projects():
            if p.project_id != project_id:
                project_id_2 = p.project_id
                break
        assert project_id_2 is not None
        # 不同项目各加一张
        bg_store.add(project_id=project_id, image_path="/data/bg/p1.png")
        bg_store.add(project_id=project_id_2, image_path="/data/bg/p2.png")
        assert len(bg_store.list_all(project_id)) == 1
        assert len(bg_store.list_all(project_id_2)) == 1

    def test_get_random(self, store):
        bg_store, project_id = store
        # 添加多个背景图
        for i in range(5):
            bg_store.add(project_id=project_id, image_path=f"/data/bg/r{i}.png")
        # 默认 limit=1
        result = bg_store.get_random(project_id)
        assert len(result) == 1
        # limit=3
        result = bg_store.get_random(project_id, limit=3)
        assert len(result) == 3
        # 返回的都是同一个项目
        assert all(bg.project_id == project_id for bg in result)

    def test_get_random_exclude(self, store):
        bg_store, project_id = store
        added_ids = []
        for i in range(4):
            bg = bg_store.add(project_id=project_id, image_path=f"/data/bg/e{i}.png")
            added_ids.append(bg.bg_id)
        # 排除前两个，limit 设为 10，应该只能取到剩下的 2 个
        exclude = set(added_ids[:2])
        result = bg_store.get_random(project_id, exclude_ids=exclude, limit=10)
        assert len(result) == 2
        returned_ids = {bg.bg_id for bg in result}
        # 不应包含被排除的 ID
        assert returned_ids.isdisjoint(exclude)
        # 应该是剩下的两个
        assert returned_ids == set(added_ids[2:])

    def test_get_random_exclude_all(self, store):
        """排除所有ID后应返回空列表"""
        bg_store, project_id = store
        bg = bg_store.add(project_id=project_id, image_path="/data/bg/single.png")
        result = bg_store.get_random(project_id, exclude_ids={bg.bg_id}, limit=5)
        assert result == []

    def test_count(self, store):
        bg_store, project_id = store
        assert bg_store.count(project_id) == 0
        bg_store.add(project_id=project_id, image_path="/data/bg/c1.png")
        bg_store.add(project_id=project_id, image_path="/data/bg/c2.png")
        assert bg_store.count(project_id) == 2

    def test_delete(self, store):
        bg_store, project_id = store
        bg = bg_store.add(project_id=project_id, image_path="/data/bg/del.png")
        ok = bg_store.delete(bg.bg_id)
        assert ok is True
        # 删除后查询返回 None
        assert bg_store.get(bg.bg_id) is None

    def test_delete_not_found(self, store):
        bg_store, _ = store
        assert bg_store.delete("nonexistent_id") is False

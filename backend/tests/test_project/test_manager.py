"""
ProjectManager 测试

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
验证 syn_projects 与 syn_dataset_versions 的全部操作。
"""
import os
import sqlite3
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
    # 需要先初始化表结构（复用 TaskStoreSQLite._init_db）
    from api.models.store_sqlite import TaskStoreSQLite
    TaskStoreSQLite(db_path)  # 这会创建所有表
    from core.project.manager import ProjectManager
    return ProjectManager(db_path)


@pytest.fixture
def class_schema():
    from core.project.models import ClassSchema
    return [
        ClassSchema(class_name="scratch", annotation_type="box", color="#FF0000"),
        ClassSchema(class_name="dent", annotation_type="polygon", color="#00FF00"),
    ]


class TestProjectManager:
    """ProjectManager 项目相关方法测试"""

    def test_create_project(self, store, class_schema):
        from core.project.models import Project
        project = store.create_project(name="缺陷检测项目", class_schema=class_schema)
        # 验证返回值
        assert isinstance(project, Project)
        assert project.project_id
        assert project.name == "缺陷检测项目"
        assert project.status == "active"
        assert project.created_at is not None
        assert len(project.class_schema) == 2
        assert project.class_schema[0].class_name == "scratch"
        # 验证数据库记录
        fetched = store.get_project(project.project_id)
        assert fetched is not None
        assert fetched.name == "缺陷检测项目"
        assert fetched.project_id == project.project_id

    def test_get_project(self, store, class_schema):
        project = store.create_project(name="项目A", class_schema=class_schema)
        fetched = store.get_project(project.project_id)
        assert fetched is not None
        assert fetched.project_id == project.project_id
        assert fetched.name == "项目A"
        assert fetched.status == "active"
        assert fetched.created_at is not None
        # 验证 class_schema 反序列化
        assert len(fetched.class_schema) == 2
        assert fetched.class_schema[0].class_name == "scratch"
        assert fetched.class_schema[0].annotation_type == "box"
        assert fetched.class_schema[0].color == "#FF0000"
        assert fetched.class_schema[1].class_name == "dent"
        assert fetched.class_schema[1].annotation_type == "polygon"
        assert fetched.class_schema[1].color == "#00FF00"

    def test_get_project_not_found(self, store):
        assert store.get_project("nonexistent_id") is None

    def test_list_projects(self, store, class_schema):
        store.create_project(name="P1", class_schema=class_schema)
        store.create_project(name="P2", class_schema=class_schema)
        store.create_project(name="P3", class_schema=class_schema)
        projects = store.list_projects()
        assert len(projects) == 3
        names = {p.name for p in projects}
        assert names == {"P1", "P2", "P3"}
        # 默认状态应为 active
        assert all(p.status == "active" for p in projects)

    def test_list_projects_filter_status(self, store, class_schema):
        p1 = store.create_project(name="P1", class_schema=class_schema)
        p2 = store.create_project(name="P2", class_schema=class_schema)
        store.update_project_status(p2.project_id, "archived")
        # 全部
        all_projects = store.list_projects()
        assert len(all_projects) == 2
        # 仅 active
        active = store.list_projects(status="active")
        assert len(active) == 1
        assert active[0].project_id == p1.project_id
        # 仅 archived
        archived = store.list_projects(status="archived")
        assert len(archived) == 1
        assert archived[0].project_id == p2.project_id

    def test_update_project_status(self, store, class_schema):
        project = store.create_project(name="P1", class_schema=class_schema)
        ok = store.update_project_status(project.project_id, "archived")
        assert ok is True
        fetched = store.get_project(project.project_id)
        assert fetched.status == "archived"
        # 更新不存在的项目返回 False
        assert store.update_project_status("nonexistent", "archived") is False

    def test_delete_project(self, store, class_schema):
        project = store.create_project(name="P1", class_schema=class_schema)
        ok = store.delete_project(project.project_id)
        assert ok is True
        assert store.get_project(project.project_id) is None
        # 再次删除返回 False
        assert store.delete_project(project.project_id) is False


class TestDatasetVersion:
    """ProjectManager 数据集版本相关方法测试"""

    def test_create_version(self, store, class_schema):
        from core.project.models import DatasetVersion
        project = store.create_project(name="P1", class_schema=class_schema)
        version = store.create_version(
            project_id=project.project_id,
            version_tag="v1.0",
            job_id="job-001",
            total_images=100,
            split_config={"train": 0.8, "val": 0.2},
            export_formats=["yolo", "coco"],
            file_path="/data/exports/v1.zip",
        )
        assert isinstance(version, DatasetVersion)
        assert version.version_id
        assert version.project_id == project.project_id
        assert version.version_tag == "v1.0"
        assert version.job_id == "job-001"
        assert version.total_images == 100
        assert version.split_config == {"train": 0.8, "val": 0.2}
        assert version.export_formats == ["yolo", "coco"]
        assert version.file_path == "/data/exports/v1.zip"
        assert version.created_at is not None

    def test_create_version_defaults(self, store, class_schema):
        """仅传必填参数，验证默认值"""
        project = store.create_project(name="P1", class_schema=class_schema)
        version = store.create_version(
            project_id=project.project_id, version_tag="v0"
        )
        assert version.job_id is None
        assert version.total_images == 0
        assert version.split_config is None
        assert version.export_formats is None
        assert version.file_path is None

    def test_list_versions(self, store, class_schema):
        project = store.create_project(name="P1", class_schema=class_schema)
        store.create_version(project_id=project.project_id, version_tag="v1.0")
        store.create_version(project_id=project.project_id, version_tag="v2.0")
        store.create_version(project_id=project.project_id, version_tag="v3.0")
        versions = store.list_versions(project.project_id)
        assert len(versions) == 3
        tags = {v.version_tag for v in versions}
        assert tags == {"v1.0", "v2.0", "v3.0"}
        # 验证反序列化字段
        for v in versions:
            assert v.project_id == project.project_id
            assert v.version_id

    def test_list_versions_empty(self, store, class_schema):
        project = store.create_project(name="P1", class_schema=class_schema)
        assert store.list_versions(project.project_id) == []

    def test_list_versions_isolated(self, store, class_schema):
        """不同项目的版本互不影响"""
        p1 = store.create_project(name="P1", class_schema=class_schema)
        p2 = store.create_project(name="P2", class_schema=class_schema)
        store.create_version(project_id=p1.project_id, version_tag="p1-v1")
        store.create_version(project_id=p2.project_id, version_tag="p2-v1")
        assert len(store.list_versions(p1.project_id)) == 1
        assert len(store.list_versions(p2.project_id)) == 1

    def test_version_foreign_key(self, store):
        """验证创建 version 时 project_id 必须存在（PRAGMA foreign_keys=ON）"""
        with pytest.raises(sqlite3.IntegrityError):
            store.create_version(
                project_id="nonexistent_project", version_tag="v1.0"
            )

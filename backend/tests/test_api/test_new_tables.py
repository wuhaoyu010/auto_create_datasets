import pytest
import tempfile
import os
import sqlite3
from api.models.store_sqlite import TaskStoreSQLite


class TestNewTables:
    @pytest.fixture
    def db_path(self):
        path = tempfile.mktemp(suffix=".db")
        yield path
        if os.path.exists(path):
            os.unlink(path)

    def test_syn_projects_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_projects'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_defect_samples_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_defect_samples'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_background_images_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_background_images'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_batch_jobs_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_batch_jobs'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_subtasks_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_subtasks'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_review_items_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_review_items'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_dataset_versions_table_exists(self, db_path):
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='syn_dataset_versions'")
        assert cursor.fetchone() is not None
        conn.close()

    def test_syn_subtasks_foreign_key(self, db_path):
        """验证syn_subtasks的外键约束(background_id)"""
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        # Try insert with nonexistent background_id - should fail
        with pytest.raises(Exception):
            cursor.execute(
                "INSERT INTO syn_subtasks (task_id, job_id, background_id, defect_ids) VALUES (?, ?, ?, ?)",
                ("t1", "nonexistent_job", "nonexistent_bg", "[]")
            )
            conn.commit()
        conn.close()

    def test_syn_review_items_foreign_key(self, db_path):
        """验证syn_review_items的外键约束(task_id)"""
        store = TaskStoreSQLite(db_path)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        # Try insert with nonexistent task_id - should fail
        with pytest.raises(Exception):
            cursor.execute(
                "INSERT INTO syn_review_items (item_id, job_id, task_id, image_path, annotations) VALUES (?, ?, ?, ?, ?)",
                ("i1", "j1", "nonexistent_task", "/path/img.jpg", "[]")
            )
            conn.commit()
        conn.close()
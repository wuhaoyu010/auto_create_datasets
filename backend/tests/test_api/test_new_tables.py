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
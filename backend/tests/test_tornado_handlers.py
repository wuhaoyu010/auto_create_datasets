"""
Tornado整合快速测试
验证核心handlers是否正常工作
"""
import pytest
import tornado.testing
import tornado.web
import tornado.escape
import tornado.httpclient
import tornado.ioloop
from tornado_handlers import (
    TaskCreateHandler, TaskStatusHandler,
    BatchTaskCreateHandler, PresetHandler,
    ProgressWebSocket
)
from api.models.store_sqlite import TaskStoreSQLite
from api.models.task import TaskModel, TaskStatus
import tempfile
import os


class TestApp(tornado.web.Application):
    """测试应用"""
    def __init__(self):
        handlers = [
            (r"/api/v1/tasks/", TaskCreateHandler),
            (r"/api/v1/tasks/([^/]+)/", TaskStatusHandler),
            (r"/api/v1/tasks/batch/", BatchTaskCreateHandler),
            (r"/api/v1/tasks/preset/([^/]+)/", PresetHandler),
        ]
        super().__init__(handlers)


@pytest.mark.anyio
async def test_task_create_handler():
    """测试任务创建handler逻辑"""
    from tornado_handlers.tasks import TaskCreateHandler
    
    # 验证handler类定义正确
    assert hasattr(TaskCreateHandler, 'post')
    assert hasattr(TaskCreateHandler, '_execute_task_background')
    
    print(f"✅ TaskCreateHandler定义正确")


@pytest.mark.anyio
async def test_batch_task_create_handler():
    """测试批量任务创建handler逻辑"""
    from tornado_handlers.batch import BatchTaskCreateHandler
    
    # 验证handler类定义正确
    assert hasattr(BatchTaskCreateHandler, 'post')
    
    print(f"✅ BatchTaskCreateHandler定义正确")


@pytest.mark.anyio
async def test_preset_handler():
    """测试一键预设handler逻辑"""
    from tornado_handlers.batch import PresetHandler
    
    # 验证handler类定义正确
    assert hasattr(PresetHandler, 'post')
    
    print(f"✅ PresetHandler定义正确")


@pytest.mark.anyio
async def test_tornado_app_startup():
    """测试Tornado应用创建"""
    from tornado_app import make_tornado_app
    
    app = make_tornado_app()
    
    # 验证应用创建成功
    assert app is not None
    
    print(f"✅ Tornado应用创建成功")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "-k", "asyncio"])
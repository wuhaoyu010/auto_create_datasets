"""
Tornado handlers - 任务创建接口
替换FastAPI api/routers/tasks.py
"""
import tornado.web
import tornado.escape
from api.models.store_sqlite import task_store
from api.models.task import TaskModel, TaskStatus
from core.orchestrator.orchestrator import Orchestrator
from core.orchestrator.context import Context
import asyncio
from datetime import datetime


class TaskCreateHandler(tornado.web.RequestHandler):
    """任务创建接口"""
    
    async def post(self):
        """创建单个合成任务"""
        try:
            # 解析请求（替代FastAPI的Pydantic）
            data = tornado.escape.json_decode(self.request.body)
            
            # 验证必填字段
            required_fields = ["template_name", "background_ref", "object_refs"]
            for field in required_fields:
                if field not in data:
                    self.set_status(400)
                    self.write({"error": f"Missing required field: {field}"})
                    return
            
            # 创建任务（复用core层）
            task = TaskModel(
                template_name=data["template_name"],
                background_ref=data["background_ref"],
                object_refs=data["object_refs"],
                config=data.get("config", {}),
                status=TaskStatus.PENDING
            )
            
            # 持久化任务
            await task_store.create_task(task)
            
            # 后台执行（替代BackgroundTasks）
            asyncio.create_task(self._execute_task_background(task.task_id))
            
            # 返回响应
            self.set_header("Content-Type", "application/json")
            self.write({
                "task_id": task.task_id,
                "template_name": task.template_name,
                "status": task.status.value if hasattr(task.status, 'value') else task.status,
                "created_at": task.created_at.isoformat()
            })
            
        except Exception as e:
            self.set_status(500)
            self.write({"error": str(e)})
    
    async def _execute_task_background(self, task_id):
        """后台执行任务（替代FastAPI BackgroundTasks）"""
        try:
            # 更新状态为running
            await task_store.update_task_status(
                task_id,
                TaskStatus.RUNNING,
                progress={"nodes_run": [], "current_node": "init", "percentage": 0}
            )
            
            # 执行工作流（复用Orchestrator）
            orchestrator = Orchestrator()
            task = await task_store.get_task(task_id)
            
            if not task:
                return
            
            # 创建Context
            context = Context(
                task_id=task_id,
                template=task.template_name,
                initial_data={
                    "background": {"image_ref": task.background_ref},
                    "object": {"png_refs": task.object_refs},
                    "config": task.config
                }
            )
            
            # 执行工作流（真实代码路径）
            result_context = await orchestrator.run_task(context)
            
            # 更新状态为completed
            await task_store.update_task_status(
                task_id,
                TaskStatus.COMPLETED,
                progress={"nodes_run": result_context.data.get("lineage", {}).get("nodes_run", [])},
                result_refs=result_context.data.get("label", {})
            )
            
            # WebSocket广播进度
            from tornado_handlers.websocket import ProgressWebSocket
            ProgressWebSocket.broadcast_progress(task_id, {
                "status": "completed",
                "progress": 100
            })
            
        except Exception as e:
            # 更新状态为failed
            await task_store.update_task_status(
                task_id,
                TaskStatus.FAILED,
                error=str(e)
            )
            
            # WebSocket广播失败
            from tornado_handlers.websocket import ProgressWebSocket
            ProgressWebSocket.broadcast_progress(task_id, {
                "status": "failed",
                "error": str(e)
            })


class TaskStatusHandler(tornado.web.RequestHandler):
    """任务状态查询接口"""
    
    async def get(self, task_id):
        """查询任务状态"""
        try:
            task = await task_store.get_task(task_id)
            
            if not task:
                self.set_status(404)
                self.write({"error": "Task not found"})
                return
            
            # 返回任务详情
            self.set_header("Content-Type", "application/json")
            self.write({
                "task_id": task.task_id,
                "template_name": task.template_name,
                "background_ref": task.background_ref,
                "object_refs": task.object_refs,
                "config": task.config,
                "status": task.status.value if hasattr(task.status, 'value') else task.status,
                "progress": task.progress,
                "result_refs": task.result_refs,
                "error": task.error,
                "created_at": task.created_at.isoformat(),
                "updated_at": task.updated_at.isoformat()
            })
            
        except Exception as e:
            self.set_status(500)
            self.write({"error": str(e)})
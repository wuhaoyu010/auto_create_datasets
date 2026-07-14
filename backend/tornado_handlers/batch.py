"""
Tornado handlers - 批量任务创建接口
"""
import tornado.web
import tornado.escape
from api.models.store_sqlite import task_store
from api.models.task import TaskModel, TaskStatus, BatchTaskModel
from core.utils.asset_selector import AssetSelector
from core.utils.storage import MinIOStorage
import asyncio
from datetime import datetime


class BatchTaskCreateHandler(tornado.web.RequestHandler):
    """批量任务创建接口"""
    
    async def post(self):
        """批量创建合成任务"""
        try:
            # 解析请求
            data = tornado.escape.json_decode(self.request.body)
            
            # 验证必填字段
            required_fields = ["template_name", "background_category", "batch_size", "object_selections"]
            for field in required_fields:
                if field not in data:
                    self.set_status(400)
                    self.write({"error": f"Missing required field: {field}"})
                    return
            
            # 初始化素材选择器（复用core层）
            storage = MinIOStorage(
                endpoint="localhost:9000",
                access_key="minioadmin",
                secret_key="minioadmin"
            )
            selector = AssetSelector(storage, "assets")
            
            # 1. 随机选取背景素材
            backgrounds = selector.random_select(
                data["background_category"],
                data["batch_size"],
                allow_duplicates=data.get("allow_duplicate_backgrounds", True)
            )
            
            # 2. 创建批量任务模型
            batch = BatchTaskModel(
                template_name=data["template_name"],
                total_tasks=data["batch_size"],
                status="pending"
            )
            
            # 3. 批量创建所有任务（单次INSERT替代N次）
            tasks_to_create = []
            task_ids = []
            
            for i, background_ref in enumerate(backgrounds):
                # 随机选取对象素材
                object_selections_dict = selector.random_select_batch(
                    data["object_selections"]
                )
                
                # 合并所有对象引用
                object_refs = []
                for category, refs in object_selections_dict.items():
                    object_refs.extend(refs)
                
                # 创建任务对象
                task = TaskModel(
                    template_name=data["template_name"],
                    background_ref=background_ref,
                    object_refs=object_refs,
                    config=data.get("config", {}),
                    status=TaskStatus.PENDING,
                    progress={"batch_id": batch.batch_id, "batch_index": i}
                )
                
                tasks_to_create.append(task)
                task_ids.append(task.task_id)
            
            # 单次批量INSERT（复用优化后的批量写入）
            await task_store.create_batch_tasks_bulk(tasks_to_create)
            
            # 添加后台执行任务
            for task_id in task_ids:
                asyncio.create_task(self._execute_task_background(task_id))
            
            # 4. 更新批量任务信息
            batch.task_ids = task_ids
            await task_store.create_batch_task(batch)
            
            # 返回响应
            self.set_header("Content-Type", "application/json")
            self.write({
                "batch_id": batch.batch_id,
                "task_ids": task_ids,
                "total_tasks": len(task_ids),
                "status": batch.status
            })
            
        except Exception as e:
            self.set_status(500)
            self.write({"error": str(e)})
    
    async def _execute_task_background(self, task_id):
        """后台执行任务（复用TaskCreateHandler的逻辑）"""
        from tornado_handlers.tasks import TaskCreateHandler
        await TaskCreateHandler._execute_task_background(None, task_id)


class PresetHandler(tornado.web.RequestHandler):
    """一键预设接口"""
    
    async def post(self, preset_name):
        """一键预设创建"""
        try:
            # 预设配置库
            presets = {
                "变电站抽烟异常100张": {
                    "template_name": "smoking",
                    "background_category": "backgrounds_indoor",
                    "batch_size": 100,
                    "object_selections": [{"category": "smoking_objects", "count": 1, "allow_duplicates": True}]
                },
                "变电站玩手机异常50张": {
                    "template_name": "phone",
                    "background_category": "backgrounds_indoor",
                    "batch_size": 50,
                    "object_selections": [{"category": "phone_objects", "count": 1, "allow_duplicates": True}]
                },
                "火灾烟雾异常200张": {
                    "template_name": "fire",
                    "background_category": "backgrounds_indoor",
                    "batch_size": 200,
                    "object_selections": [{"category": "fire_objects", "count": 1, "allow_duplicates": True}]
                }
            }
            
            # 获取预设配置
            if preset_name not in presets:
                self.set_status(404)
                self.write({
                    "error": f"Preset '{preset_name}' not found",
                    "available": list(presets.keys())
                })
                return
            
            preset_config = presets[preset_name]
            
            # 复用批量创建逻辑
            batch_handler = BatchTaskCreateHandler(self.application, self.request)
            await batch_handler.post()
            
        except Exception as e:
            self.set_status(500)
            self.write({"error": str(e)})


class BatchTaskStatusHandler(tornado.web.RequestHandler):
    """批量任务进度聚合查询"""
    
    async def get(self, batch_id):
        """查询批量任务进度"""
        try:
            batch = await task_store.get_batch_task(batch_id)
            
            if not batch:
                self.set_status(404)
                self.write({"error": "Batch task not found"})
                return
            
            # 获取聚合进度
            progress_dict = await task_store.get_batch_progress(batch_id)
            
            # 返回进度信息
            self.set_header("Content-Type", "application/json")
            self.write({
                "batch_id": batch.batch_id,
                "template_name": batch.template_name,
                "progress": {
                    "total_tasks": progress_dict.get("total_tasks", 0),
                    "completed": progress_dict.get("completed", 0),
                    "failed": progress_dict.get("failed", 0),
                    "running": progress_dict.get("running", 0),
                    "pending": progress_dict.get("pending", 0),
                    "success_rate": progress_dict.get("success_rate"),
                    "avg_duration_seconds": progress_dict.get("avg_duration_seconds")
                },
                "task_ids": batch.task_ids,
                "created_at": batch.created_at.isoformat()
            })
            
        except Exception as e:
            self.set_status(500)
            self.write({"error": str(e)})
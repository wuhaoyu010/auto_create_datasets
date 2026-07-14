# backend/api/main.py
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from api.routers import tasks, datasets, templates, synthesis
from api.schemas.websocket import WSProgressMessage, WSErrorMessage, WSCompleteMessage
from api.models.store import task_store
from core.logging_config import setup_logging, get_logger
import json
import asyncio
from typing import Dict, Set

# 初始化日志系统
setup_logging()
logger = get_logger("api.main")

# 创建 FastAPI 应用
app = FastAPI(
    title="Auto Create Datasets API",
    description="HTTP API for dataset synthesis system",
    version="1.0.0"
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理 - 捕获未处理异常并返回统一错误响应"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "内部服务器错误", "error": str(exc)}
    )

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(tasks.router)
app.include_router(datasets.router)
app.include_router(templates.router)
app.include_router(synthesis.router)


# WebSocket 连接管理器
class ConnectionManager:
    """WebSocket 连接管理器"""

    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}  # task_id -> connections
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, task_id: str):
        """连接 WebSocket"""
        await websocket.accept()
        async with self._lock:
            if task_id not in self.active_connections:
                self.active_connections[task_id] = set()
            self.active_connections[task_id].add(websocket)

    async def disconnect(self, websocket: WebSocket, task_id: str):
        """断开连接"""
        async with self._lock:
            if task_id in self.active_connections:
                self.active_connections[task_id].discard(websocket)
                if not self.active_connections[task_id]:
                    del self.active_connections[task_id]

    async def send_progress(self, task_id: str, progress: dict):
        """发送进度消息"""
        message = WSProgressMessage(task_id=task_id, progress=progress)
        await self.broadcast(task_id, message.model_dump())

    async def send_complete(self, task_id: str, result_refs: dict):
        """发送完成消息"""
        message = WSCompleteMessage(task_id=task_id, result_refs=result_refs)
        await self.broadcast(task_id, message.model_dump())

    async def send_error(self, task_id: str, error: str):
        """发送错误消息"""
        message = WSErrorMessage(task_id=task_id, error=error)
        await self.broadcast(task_id, message.model_dump())

    async def broadcast(self, task_id: str, message: dict):
        """广播消息到所有连接"""
        async with self._lock:
            connections = self.active_connections.get(task_id, set())
            for connection in connections:
                try:
                    await connection.send_json(message)
                except:
                    # 连接可能已断开
                    pass


manager = ConnectionManager()


@app.websocket("/api/v1/ws/{task_id}")
async def websocket_endpoint(websocket: WebSocket, task_id: str):
    """WebSocket 实时进度推送（SubTask 11.5）"""
    await manager.connect(websocket, task_id)

    try:
        # 启动后台监听任务状态变化
        asyncio.create_task(monitor_task_progress(task_id, websocket))

        # 保持连接
        while True:
            # 接收客户端消息（如果有）
            try:
                data = await websocket.receive_text()
                # 可以处理客户端消息（如取消任务等）
            except WebSocketDisconnect:
                break

    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket, task_id)


async def monitor_task_progress(task_id: str, websocket: WebSocket):
    """监听任务进度变化"""
    while True:
        try:
            task = await task_store.get_task(task_id)
            if task:
                # 发送进度更新
                await manager.send_progress(task_id, task.progress)

                # 如果任务完成或失败，发送最终消息
                if task.status == "completed":
                    await manager.send_complete(task_id, task.result_refs)
                    break
                elif task.status == "failed":
                    await manager.send_error(task_id, task.error or "Task failed")
                    break

            await asyncio.sleep(0.5)  # 每0.5秒检查一次

        except Exception:
            break


@app.get("/")
async def root():
    """根路径"""
    return {"message": "Auto Create Datasets API", "version": "1.0.0"}


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "healthy"}
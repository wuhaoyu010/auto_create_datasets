"""
Tornado应用入口 - 替代FastAPI main.py
整合AI图像合成服务到Tornado
"""
import tornado.web
import tornado.ioloop
from tornado_handlers import (
    TaskCreateHandler, TaskStatusHandler,
    BatchTaskCreateHandler, PresetHandler,
    BatchTaskStatusHandler, ProgressWebSocket
)


def make_tornado_app():
    """创建Tornado应用"""
    
    settings = {
        "debug": True,
        "websocket_ping_interval": 10,
        "websocket_ping_timeout": 30,
    }
    
    # AI服务路由（保持与FastAPI一致的URL路径）
    ai_handlers = [
        # 单任务接口
        (r"/api/v1/tasks/", TaskCreateHandler),
        (r"/api/v1/tasks/([^/]+)/", TaskStatusHandler),
        
        # 批量任务接口
        (r"/api/v1/tasks/batch/", BatchTaskCreateHandler),
        (r"/api/v1/tasks/batch/([^/]+)/", BatchTaskStatusHandler),
        
        # 一键预设接口
        (r"/api/v1/tasks/preset/([^/]+)/", PresetHandler),
        
        # WebSocket实时推送
        (r"/api/v1/ws", ProgressWebSocket),
    ]
    
    return tornado.web.Application(ai_handlers, **settings)


def make_tornado_app_with_existing_handlers(existing_handlers):
    """
    整合到现有Tornado项目
    
    Args:
        existing_handlers: 现有Tornado项目的handlers列表
    
    Returns:
        合并后的Tornado Application
    """
    ai_handlers = [
        # AI服务路由
        (r"/api/v1/tasks/", TaskCreateHandler),
        (r"/api/v1/tasks/([^/]+)/", TaskStatusHandler),
        (r"/api/v1/tasks/batch/", BatchTaskCreateHandler),
        (r"/api/v1/tasks/batch/([^/]+)/", BatchTaskStatusHandler),
        (r"/api/v1/tasks/preset/([^/]+)/", PresetHandler),
        (r"/api/v1/ws", ProgressWebSocket),
    ]
    
    # 合并路由
    all_handlers = existing_handlers + ai_handlers
    
    settings = {
        "debug": True,
        "websocket_ping_interval": 10,
    }
    
    return tornado.web.Application(all_handlers, **settings)


if __name__ == "__main__":
    """独立运行AI服务"""
    app = make_tornado_app()
    app.listen(8888)
    
    print("=" * 60)
    print("✅ Tornado AI服务已启动")
    print("=" * 60)
    print(f"📡 服务地址: http://localhost:8888")
    print(f"📝 API文档: http://localhost:8888/api/v1/tasks/")
    print(f"🔌 WebSocket: ws://localhost:8888/api/v1/ws")
    print("=" * 60)
    
    tornado.ioloop.IOLoop.current().start()


"""
整合指南：

方案1：独立运行AI服务（推荐用于测试）
--------------------------------------
运行命令：
    cd backend
    python tornado_app.py

访问地址：
    http://localhost:8888/api/v1/tasks/


方案2：整合到现有Tornado项目
--------------------------------------
在现有Tornado项目中添加：

    # existing_tornado_main.py
    from tornado_app import make_tornado_app_with_existing_handlers
    
    # 现有handlers
    existing_handlers = [
        (r"/api/users/", UserHandler),
        (r"/api/products/", ProductHandler),
        # ... 其他现有路由
    ]
    
    # 整合AI服务
    app = make_tornado_app_with_existing_handlers(existing_handlers)
    app.listen(8888)
    tornado.ioloop.IOLoop.current().start()


方案3：nginx反向代理整合
--------------------------------------
nginx.conf配置：

    server {
        listen 80;
        
        # AI服务路由
        location /api/v1/tasks/ {
            proxy_pass http://localhost:8888;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";  # WebSocket支持
        }
        
        # 主服务路由
        location /api/ {
            proxy_pass http://localhost:8080;
        }
        
        # Vue前端
        location / {
            proxy_pass http://localhost:3000;
        }
    }


Vue前端无需改动：
--------------------------------------
前端API路径保持一致：

    // web-ui/src/api/tasks.js
    export async function createTask(data) {
      return axios.post('/api/v1/tasks/', data)  // 路径不变
    }
    
    export async function createBatchTasks(data) {
      return axios.post('/api/v1/tasks/batch/', data)  // 路径不变
    }
    
    export async function createFromPreset(presetName) {
      return axios.post(`/api/v1/tasks/preset/${presetName}/`)  // 路径不变
    }


核心优势：
--------------------------------------
✅ core层（orchestrator/plugins/backends）原样复用
✅ API层完全重写为Tornado handlers
✅ 性能优化（缓存+批量INSERT+WAL）保留
✅ Vue前端无需改动（API路径一致）
✅ 单进程部署，易管理
✅ 统一认证（复用Tornado session）

"""
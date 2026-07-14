"""
Tornado WebSocket - 实时进度推送
替代FastAPI WebSocket
"""
import tornado.websocket
import tornado.escape
import asyncio


class ProgressWebSocket(tornado.websocket.WebSocketHandler):
    """实时进度推送WebSocket"""
    
    # 存储所有连接
    connections = set()
    
    def open(self):
        """WebSocket连接打开"""
        self.connections.add(self)
        print(f"✅ WebSocket连接打开，当前连接数: {len(self.connections)}")
        
        # 发送连接成功消息
        self.write_message({
            "type": "connected",
            "message": "WebSocket连接成功"
        })
    
    def on_message(self, message):
        """处理客户端消息"""
        try:
            data = tornado.escape.json_decode(message)
            
            # 处理订阅请求
            if data.get("type") == "subscribe":
                task_id = data.get("task_id")
                if task_id:
                    # 订阅特定任务
                    self.task_id = task_id
                    self.write_message({
                        "type": "subscribed",
                        "task_id": task_id
                    })
            
        except Exception as e:
            print(f"WebSocket消息处理错误: {e}")
    
    def on_close(self):
        """WebSocket连接关闭"""
        self.connections.remove(self)
        print(f"✅ WebSocket连接关闭，当前连接数: {len(self.connections)}")
    
    def check_origin(self, origin):
        """允许跨域连接"""
        return True
    
    @classmethod
    def broadcast_progress(cls, task_id, progress_data):
        """广播任务进度"""
        message = {
            "type": "progress",
            "task_id": task_id,
            "data": progress_data
        }
        
        # 广播给所有连接
        for conn in cls.connections:
            try:
                conn.write_message(message)
            except Exception as e:
                print(f"WebSocket广播错误: {e}")
    
    @classmethod
    def broadcast_batch_progress(cls, batch_id, progress_data):
        """广播批量任务进度"""
        message = {
            "type": "batch_progress",
            "batch_id": batch_id,
            "data": progress_data
        }
        
        # 广播给所有连接
        for conn in cls.connections:
            try:
                conn.write_message(message)
            except Exception as e:
                print(f"WebSocket广播错误: {e}")
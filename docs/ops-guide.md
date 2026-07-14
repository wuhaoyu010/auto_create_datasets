# 运维指南

本文档提供数据集合成平台的运维操作指南，包括监控服务启动、告警规则说明、常见问题处理、日志查看方法和性能调优建议。

## 1. 监控服务启动

### 1.1 Docker Compose启动

使用Docker Compose启动完整的监控栈：

```bash
# 启动所有监控服务
docker-compose -f docker/docker-compose.yml up -d

# 查看服务状态
docker-compose -f docker/docker-compose.yml ps

# 查看服务日志
docker-compose -f docker/docker-compose.yml logs -f prometheus
docker-compose -f docker/docker-compose.yml logs -f grafana
docker-compose -f docker/docker-compose.yml logs -f loki
docker-compose -f docker/docker-compose.yml logs -f alertmanager
```

### 1.2 服务访问地址

| 服务 | 访问地址 | 默认端口 |
|------|---------|---------|
| Prometheus | http://localhost:9090 | 9090 |
| Grafana | http://localhost:3000 | 3000 |
| Loki | http://localhost:3100 | 3100 |
| AlertManager | http://localhost:9093 | 9093 |

**默认认证信息**：
- Grafana: `admin/admin` (首次登录需修改密码)
- Prometheus、Loki、AlertManager: 无认证

### 1.3 服务架构

```
┌─────────────────┐      ┌──────────────────┐      ┌─────────────────┐
│   Backend API   │──────│   Prometheus     │──────│   AlertManager  │
│   (Metrics)     │      │   (Collection)   │      │   (Alerting)    │
└─────────────────┘      └──────────────────┘      └─────────────────┘
                                  │
                                  │
                                  ▼
                          ┌──────────────────┐
                          │     Grafana      │
                          │  (Visualization) │
                          └──────────────────┘
                                  │
                                  │
                                  ▼
                          ┌──────────────────┐
                          │      Loki        │
                          │   (Log Storage)  │
                          └──────────────────┘
```

## 2. 告警规则说明

### 2.1 告警规则配置文件

告警规则配置在 `docker/monitoring/prometheus/alert_rules.yml`：

```yaml
groups:
  - name: dataset_tasks_alerts
    rules:
      # 任务失败率告警
      - alert: HighTaskFailureRate
        expr: rate(dataset_tasks_failed_total[5m]) / rate(dataset_tasks_created_total[5m]) > 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "任务失败率过高"
          description: "最近5分钟任务失败率超过10%，当前值: {{ $value }}"

      # 任务队列积压告警
      - alert: TaskQueueBacklog
        expr: dataset_tasks_pending_count > 100
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "任务队列积压严重"
          description: "待处理任务数超过100，当前值: {{ $value }}"

      # GPU利用率过低告警
      - alert: LowGPUUtilization
        expr: avg(dataset_gpu_utilization_percent) < 20
        for: 30m
        labels:
          severity: info
        annotations:
          summary: "GPU利用率过低"
          description: "GPU平均利用率低于20%，可能存在资源浪费"

      # GPU内存使用过高告警
      - alert: HighGPUMemoryUsage
        expr: dataset_gpu_memory_used_bytes / dataset_gpu_memory_total_bytes > 0.9
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "GPU内存使用过高"
          description: "GPU内存使用超过90%，可能导致OOM"

      # Celery队列长度告警
      - alert: CeleryQueueBacklog
        expr: celery_queue_length > 50
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Celery队列积压"
          description: "Celery队列长度超过50，当前值: {{ $value }}"

      # Worker健康检查告警
      - alert: CeleryWorkerDown
        expr: celery_workers_active_count < celery_workers_total_count * 0.5
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Celery Worker异常"
          description: "活跃Worker数量少于总Worker数的50%"
```

### 2.2 告警级别说明

| 告警级别 | 说明 | 处理建议 |
|---------|------|---------|
| **critical** | 严重告警，需要立即处理 | 立即响应，可能导致服务不可用 |
| **warning** | 警告告警，需要关注 | 尽快处理，可能影响服务质量 |
| **info** | 信息告警，建议优化 | 可延后处理，用于性能优化 |

### 2.3 AlertManager配置

AlertManager配置示例：

```yaml
global:
  resolve_timeout: 5m
  smtp_smarthost: 'smtp.example.com:587'
  smtp_from: 'alertmanager@example.com'
  smtp_auth_username: 'alertmanager@example.com'
  smtp_auth_password: 'password'

route:
  group_by: ['alertname', 'severity']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 1h
  receiver: 'team-email'

receivers:
  - name: 'team-email'
    email_configs:
      - to: 'team@example.com'
        send_resolved: true

inhibit_rules:
  - source_match:
      severity: 'critical'
    target_match:
      severity: 'warning'
    equal: ['alertname']
```

## 3. 常见问题处理

### 3.1 任务失败率过高

**问题症状**：
- Prometheus告警：HighTaskFailureRate
- Grafana显示任务失败率超过10%

**排查步骤**：

1. **查看失败任务详情**：
```bash
# 查询失败任务列表
curl -X GET "http://localhost:8080/api/v1/tasks?status=failed"

# 查看具体任务错误信息
curl -X GET "http://localhost:8080/api/v1/tasks/{task_id}"
```

2. **检查GPU资源**：
```bash
# 检查GPU状态
nvidia-smi

# 查看GPU内存使用
curl -X GET "http://localhost:9090/api/v1/query?query=dataset_gpu_memory_used_bytes"
```

3. **检查后端日志**：
```bash
# 使用Loki查询错误日志
curl -G "http://localhost:3100/loki/api/v1/query" \
  --data-urlencode 'query={job="backend"} |= "ERROR"'
```

4. **常见原因及解决方案**：

| 原因 | 解决方案 |
|------|---------|
| GPU内存不足 | 减少并发任务数，调整GPU Worker配置 |
| 模型加载失败 | 检查模型文件路径，重新下载模型 |
| 网络连接问题 | 检查MinIO连接，重试任务 |
| 配置错误 | 检查模板配置，修正参数 |

### 3.2 任务队列积压严重

**问题症状**：
- Prometheus告警：TaskQueueBacklog
- Grafana显示待处理任务数超过100

**排查步骤**：

1. **检查Worker状态**：
```bash
# 查看Celery Worker状态
celery -A backend.worker.celery_app inspect active

# 查看Worker数量
celery -A backend.worker.celery_app inspect stats
```

2. **检查队列长度**：
```bash
# 使用Prometheus查询
curl -X GET "http://localhost:9090/api/v1/query?query=celery_queue_length"
```

3. **扩容Worker**：
```bash
# 启动额外Worker
docker-compose -f docker/docker-compose.yml up -d --scale worker-gpu=5

# 或手动启动Worker进程
celery -A backend.worker.celery_app worker --queue=gpu --concurrency=4
```

### 3.3 GPU利用率过低

**问题症状**：
- Prometheus告警：LowGPUUtilization
- Grafana显示GPU平均利用率低于20%

**排查步骤**：

1. **检查GPU任务分配**：
```bash
# 查看GPU队列长度
curl -X GET "http://localhost:9090/api/v1/query?query=celery_queue_length{queue=\"gpu\"}"

# 查看GPU任务类型分布
curl -X GET "http://localhost:9090/api/v1/query?query=dataset_tasks_running_count"
```

2. **调整任务分配策略**：
   - 增加GPU模板的任务比例
   - 优化GPU任务参数（如batch_size）
   - 检查是否存在CPU/GPU任务分配不均

3. **检查GPU监控**：
```bash
# 实时监控GPU状态
watch -n 1 nvidia-smi

# 查看历史GPU利用率趋势
curl -X GET "http://localhost:9090/api/v1/query_range?query=dataset_gpu_utilization_percent&start=now-1h&end=now"
```

### 3.4 Celery Worker异常

**问题症状**：
- Prometheus告警：CeleryWorkerDown
- Grafana显示活跃Worker数量减少

**排查步骤**：

1. **检查Worker进程状态**：
```bash
# 查看Worker进程
ps aux | grep celery

# 查看Worker容器状态
docker-compose ps worker-gpu worker-cpu
```

2. **重启异常Worker**：
```bash
# 重启所有Worker
docker-compose restart worker-gpu worker-cpu

# 或重启单个Worker
docker-compose restart worker-gpu-1
```

3. **检查Worker日志**：
```bash
# 查看Worker日志
docker-compose logs -f worker-gpu

# 查看Worker错误日志
docker-compose logs worker-gpu | grep -i error
```

## 4. 日志查看方法

### 4.1 Docker日志查看

```bash
# 查看后端API日志
docker-compose logs -f backend

# 查看GPU Worker日志
docker-compose logs -f worker-gpu

# 查看所有服务日志
docker-compose logs -f

# 查看最近100行日志
docker-compose logs --tail=100 backend

# 查看特定时间段日志
docker-compose logs --since=2024-01-01T00:00:00 backend
```

### 4.2 Loki日志查询

使用Grafana Explore界面查询日志：

**基本查询**：
```
{job="backend"} |= "ERROR"
```

**高级查询示例**：

| 查询目的 | Loki查询语句 |
|---------|------------|
| 查看错误日志 | `{job="backend"} |= "ERROR"` |
| 查看任务日志 | `{job="backend"} |= "task_id"` |
| 查看GPU日志 | `{job="worker-gpu"} |= "GPU"` |
| 查看慢请求日志 | `{job="backend"} | json | duration > 1000` |
| 统计错误数量 | `count_over_time({job="backend"} |= "ERROR" [1h])` |

### 4.3 Python日志配置

后端日志配置示例：

```python
import logging
from logging.handlers import RotatingFileHandler

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        RotatingFileHandler(
            'logs/app.log',
            maxBytes=10*1024*1024,  # 10MB
            backupCount=5
        ),
        logging.StreamHandler()
    ]
)

# 结构化日志示例
logger.info("Task created", extra={
    'task_id': task_id,
    'template_name': template_name,
    'user_id': user_id
})
```

### 4.4 日志文件位置

| 服务 | 日志文件位置 |
|------|------------|
| Backend API | `/app/logs/app.log` |
| GPU Worker | `/app/logs/worker_gpu.log` |
| CPU Worker | `/app/logs/worker_cpu.log` |
| Prometheus | `/var/log/prometheus/prometheus.log` |
| Grafana | `/var/log/grafana/grafana.log` |

## 5. 性能调优建议

### 5.1 GPU性能优化

**1. 调整GPU并发数**

```yaml
# docker-compose.yml
worker-gpu:
  environment:
    - CELERY_CONCURRENCY=4  # 根据GPU数量调整
```

**2. 优化GPU内存使用**

```python
# 调整batch_size
config = {
    'flux_inpaint': {
        'batch_size': 8,  # 根据GPU内存调整
        'max_images_per_task': 10
    },
    'sam2_segmenter': {
        'batch_size': 4
    }
}
```

**3. 使用GPU内存池**

```python
from core.backends.device_pool import DevicePool

# 创建GPU设备池
device_pool = DevicePool(
    devices=['cuda:0', 'cuda:1'],
    max_tasks_per_device=2
)
```

**4. 监控GPU性能指标**

```bash
# 实时监控
nvidia-smi dmon -s u -d 1

# 查看GPU性能历史
curl -X GET "http://localhost:9090/api/v1/query_range?query=dataset_gpu_utilization_percent&start=now-24h&end=now"
```

### 5.2 Celery性能优化

**1. 调整Worker配置**

```python
# backend/config/config.yaml
celery:
  broker_url: 'redis://redis:6379/0'
  result_backend: 'redis://redis:6379/1'
  worker_concurrency: 4
  worker_prefetch_multiplier: 1
  task_acks_late: true
  task_reject_on_worker_lost: true
  task_time_limit: 3600  # 1小时
  task_soft_time_limit: 3000  # 50分钟
```

**2. 优化任务路由**

```python
# backend/worker/celery_app.py
CELERY_TASK_ROUTES = {
    'flux_inpaint': {'queue': 'gpu'},
    'sam2_segmenter': {'queue': 'gpu'},
    'lama_repair': {'queue': 'gpu'},
    'anydoor_insert': {'queue': 'gpu'},
    'cvat_parser': {'queue': 'cpu'},
    'label_generator': {'queue': 'cpu'},
    'qwen3vl_review': {'queue': 'cpu'}
}
```

**3. 使用任务优先级**

```python
from celery import Task

class PriorityTask(Task):
    def apply_async(self, *args, **kwargs):
        kwargs.setdefault('priority', 5)
        return super().apply_async(*args, **kwargs)

# 高优先级任务
task.apply_async(args=[...], priority=10)

# 低优先级任务
task.apply_async(args=[...], priority=1)
```

### 5.3 数据库性能优化

**1. PostgreSQL配置优化**

```yaml
# docker-compose.yml
postgres:
  environment:
    - POSTGRES_SHARED_BUFFERS=256MB
    - POSTGRES_MAX_CONNECTIONS=100
    - POSTGRES_WORK_MEM=16MB
```

**2. 创建索引**

```sql
-- 创建索引示例
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_template_id ON tasks(template_id);
CREATE INDEX idx_tasks_created_at ON tasks(created_at);
CREATE INDEX idx_assets_category ON assets(category);
```

**3. 定期清理**

```sql
-- 清理已完成任务（保留7天）
DELETE FROM tasks
WHERE status = 'completed'
AND created_at < NOW() - INTERVAL '7 days';

-- 清理失败任务（保留30天）
DELETE FROM tasks
WHERE status = 'failed'
AND created_at < NOW() - INTERVAL '30 days';
```

### 5.4 MinIO性能优化

**1. 调整MinIO配置**

```yaml
# docker-compose.yml
minio:
  environment:
    - MINIO_CACHE=on
    - MINIO_CACHE_QUOTA=80
    - MINIO_CACHE_EXPIRY=90
```

**2. 使用CDN加速**

```yaml
# nginx.conf
location /minio/ {
    proxy_pass http://minio:9000;
    proxy_cache my_cache;
    proxy_cache_valid 200 1d;
    proxy_cache_use_stale error timeout updating;
}
```

**3. 定期清理未使用素材**

```python
from core.utils.storage import MinIOStorage

storage = MinIOStorage()

# 清理30天未使用的素材
unused_assets = storage.list_objects(prefix='assets/', older_than_days=30)
for asset in unused_assets:
    storage.delete_object(asset.object_name)
```

### 5.5 监控系统优化

**1. Prometheus配置优化**

```yaml
# prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

# 调整数据保留时间
storage:
  retention: 30d
  retention_size: 10GB
```

**2. Grafana性能优化**

```yaml
# grafana配置
[database]
type = postgres
host = postgres:5432
name = grafana
user = grafana
password = grafana

[cache]
enabled = true
type = redis
addr = redis:6379
```

**3. Loki日志保留**

```yaml
# loki配置
limits_config:
  retention_period: 7d
  max_query_length: 7d
  max_query_parallelism: 32

chunk_store_config:
  max_look_back_period: 7d

table_manager:
  retention_deletes_enabled: true
  retention_period: 7d
```

## 6. Prometheus+Grafana+Loki+AlertManager使用指南

### 6.1 Prometheus使用指南

**1. 查询PromQL**

| 查询目的 | PromQL语句 |
|---------|-----------|
| 任务创建速率 | `rate(dataset_tasks_created_total[5m])` |
| 任务成功率 | `rate(dataset_tasks_completed_total[5m]) / rate(dataset_tasks_created_total[5m]) * 100` |
| GPU平均利用率 | `avg(dataset_gpu_utilization_percent)` |
| Celery队列长度 | `celery_queue_length{queue="gpu"}` |
| 任务执行时长P95 | `histogram_quantile(0.95, rate(dataset_task_duration_seconds_bucket[5m]))` |

**2. 创建自定义告警**

```yaml
# 在alert_rules.yml中添加
groups:
  - name: custom_alerts
    rules:
      - alert: CustomAlert
        expr: your_promql_expression
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "自定义告警"
          description: "告警详情: {{ $value }}"
```

**3. Prometheus API使用**

```bash
# 即时查询
curl "http://localhost:9090/api/v1/query?query=up"

# 范围查询
curl "http://localhost:9090/api/v1/query_range?query=up&start=now-1h&end=now&step=15s"

# 告警列表
curl "http://localhost:9090/api/v1/alerts"

# 告警规则列表
curl "http://localhost:9090/api/v1/rules"
```

### 6.2 Grafana使用指南

**1. 创建自定义仪表盘**

1. 登录Grafana: http://localhost:3000
2. 点击 "Dashboards" -> "New Dashboard"
3. 添加Panel，选择数据源为Prometheus
4. 输入PromQL查询语句
5. 配置可视化选项

**2. 常用Panel配置示例**

**任务统计Panel**：
- Title: 任务统计
- Query: `dataset_tasks_pending_count`, `dataset_tasks_running_count`, `dataset_tasks_completed_count`
- Visualization: Stat
- Display: Show as table

**GPU监控Panel**：
- Title: GPU利用率
- Query: `dataset_gpu_utilization_percent`
- Visualization: Graph
- Legend: Show

**成功率趋势Panel**：
- Title: 任务成功率趋势
- Query: `rate(dataset_tasks_completed_total[5m]) / rate(dataset_tasks_created_total[5m]) * 100`
- Visualization: Time series
- Y-axis: Percentage

**3. Grafana告警配置**

1. 在Panel编辑界面，点击 "Alert"
2. 创建告警规则
3. 配置告警条件和通知方式
4. 测试告警

**4. 使用Variables**

```yaml
# 创建模板变量
Variables:
  - Name: template
    Type: Query
    Query: label_values(dataset_tasks_created_total, template_name)
    Refresh: On Dashboard Load
```

### 6.3 Loki使用指南

**1. Loki查询语法**

| 查询目的 | LogQL语句 |
|---------|----------|
| 查看所有日志 | `{job="backend"}` |
| 过滤错误日志 | `{job="backend"} |= "ERROR"` |
| 正则匹配 | `{job="backend"} |~ "task_id=[a-z0-9]+"` |
| JSON解析 | `{job="backend"} | json | level = "error"` |
| 统计日志数量 | `count_over_time({job="backend"}[1h])` |
| 计算速率 | `rate({job="backend"} |= "ERROR" [5m])` |

**2. Grafana Loki集成**

1. 在Grafana中添加Loki数据源
2. URL: http://loki:3100
3. 使用Explore界面查询日志
4. 在Dashboard中添加日志Panel

**3. Loki API使用**

```bash
# 即时查询
curl -G "http://localhost:3100/loki/api/v1/query" \
  --data-urlencode 'query={job="backend"} |= "ERROR"'

# 范围查询
curl -G "http://localhost:3100/loki/api/v1/query_range" \
  --data-urlencode 'query={job="backend"}' \
  --data-urlencode 'start=2024-01-01T00:00:00Z' \
  --data-urlencode 'end=2024-01-01T01:00:00Z' \
  --data-urlencode 'limit=1000'

# 标签查询
curl "http://localhost:3100/loki/api/v1/labels"

# 标签值查询
curl "http://localhost:3100/loki/api/v1/label/job/values"
```

### 6.4 AlertManager使用指南

**1. 告警路由配置**

```yaml
# alertmanager.yml
route:
  group_by: ['alertname', 'severity']
  group_wait: 30s
  group_interval: 5m
  repeat_interval: 1h
  receiver: 'default'
  routes:
    - match:
        severity: critical
      receiver: 'critical-alerts'
    - match:
        severity: warning
      receiver: 'warning-alerts'
```

**2. 告警静默配置**

```bash
# 创建静默规则
curl -X POST "http://localhost:9093/api/v1/silences" \
  -H "Content-Type: application/json" \
  -d '{
    "matchers": [
      {"name": "alertname", "value": "HighTaskFailureRate", "isRegex": false}
    ],
    "starts_at": "2024-01-01T00:00:00Z",
    "ends_at": "2024-01-01T01:00:00Z",
    "created_by": "admin",
    "comment": "维护期间静默"
  }'

# 查看静默列表
curl "http://localhost:9093/api/v1/silences"

# 删除静默
curl -X DELETE "http://localhost:9093/api/v1/silence/{silence_id}"
```

**3. 告警抑制配置**

```yaml
# alertmanager.yml
inhibit_rules:
  - source_match:
      severity: 'critical'
    target_match:
      severity: 'warning'
    equal: ['alertname', 'instance']
```

**4. AlertManager API使用**

```bash
# 查看告警列表
curl "http://localhost:9093/api/v1/alerts"

# 查看告警状态
curl "http://localhost:9093/api/v1/status"

# 测试告警发送
curl -X POST "http://localhost:9093/api/v1/alerts" \
  -H "Content-Type: application/json" \
  -d '[{
    "labels": {"alertname": "TestAlert", "severity": "warning"},
    "annotations": {"summary": "测试告警"}
  }]'
```

## 7. 附录

### 7.1 监控指标列表

| 指标名称 | 说明 | 单位 |
|---------|------|------|
| `dataset_tasks_created_total` | 任务创建总数 | Count |
| `dataset_tasks_completed_total` | 任务完成总数 | Count |
| `dataset_tasks_failed_total` | 任务失败总数 | Count |
| `dataset_tasks_pending_count` | 待处理任务数 | Count |
| `dataset_tasks_running_count` | 运行中任务数 | Count |
| `dataset_task_duration_seconds` | 任务执行时长 | Seconds |
| `dataset_gpu_utilization_percent` | GPU利用率 | Percent |
| `dataset_gpu_memory_used_bytes` | GPU内存使用量 | Bytes |
| `celery_queue_length` | Celery队列长度 | Count |
| `celery_workers_active_count` | 活跃Worker数量 | Count |
| `celery_workers_total_count` | 总Worker数量 | Count |

### 7.2 常用运维命令

```bash
# 重启所有服务
docker-compose restart

# 停止所有服务
docker-compose down

# 清理所有数据
docker-compose down -v

# 查看资源使用情况
docker stats

# 清理未使用的Docker资源
docker system prune -a

# 检查容器健康状态
docker inspect --format='{{.State.Health.Status}}' container_name

# 导出Prometheus数据
curl "http://localhost:9090/api/v1/export" > prometheus_data.json

# 导入Prometheus数据
curl -X POST "http://localhost:9090/api/v1/import" --data-binary @prometheus_data.json

# 备份Grafana仪表盘
curl -H "Authorization: Bearer $GRAFANA_API_KEY" \
  "http://localhost:3000/api/dashboards/db/tasks-dashboard" > dashboard.json

# 恢复Grafana仪表盘
curl -X POST -H "Authorization: Bearer $GRAFANA_API_KEY" \
  -H "Content-Type: application/json" \
  --data-binary @dashboard.json \
  "http://localhost:3000/api/dashboards/db"
```

### 7.3 常见告警处理SOP

**HighTaskFailureRate (任务失败率过高)**：
1. 查看失败任务详情
2. 检查GPU资源状态
3. 检查后端错误日志
4. 根据错误类型采取相应措施
5. 记录处理结果

**TaskQueueBacklog (任务队列积压)**：
1. 检查Worker状态
2. 检查队列长度
3. 扩容Worker数量
4. 监控队列消减情况
5. 记录扩容操作

**CeleryWorkerDown (Worker异常)**：
1. 检查Worker进程状态
2. 查看Worker日志
3. 重启异常Worker
4. 检查Worker恢复情况
5. 记录重启操作

---

**更新日期**: 2026-07-07
**维护团队**: 数据集合成平台运维团队
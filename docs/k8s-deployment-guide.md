# Kubernetes部署指南

本文档提供数据集合成平台在Kubernetes环境的部署指南，包括环境准备、部署步骤、服务验证和常见问题排查，以及从Docker Compose迁移到K8s的步骤对比。

## 1. 环境准备

### 1.1 Kubernetes集群要求

**最低配置**：

| 资源类型 | 数量 | 说明 |
|---------|------|------|
| CPU节点 | 3个 | 用于运行API、Worker、监控服务 |
| GPU节点 | 2个 | 用于运行GPU密集型任务 |
| 总内存 | 32GB | API(8GB)、Worker(16GB)、监控(8GB) |
| GPU型号 | NVIDIA Tesla T4 或更高 | 支持CUDA 11.8+ |
| GPU内存 | 16GB+ | 每GPU至少16GB内存 |

**推荐配置**：

| 资源类型 | 数量 | 说明 |
|---------|------|------|
| CPU节点 | 5个 | 支持高并发任务处理 |
| GPU节点 | 4个 | 支持并行GPU任务处理 |
| 总内存 | 64GB | 充足的内存用于模型加载 |
| GPU型号 | NVIDIA A100 或 V100 | 高性能GPU提升处理速度 |

### 1.2 GPU Node准备

**1. 安装NVIDIA GPU Operator**

```bash
# 添加NVIDIA Helm仓库
helm repo add nvidia https://helm.ngc.nvidia.com/nvidia
helm repo update

# 安装GPU Operator
helm install gpu-operator nvidia/gpu-operator \
  --namespace gpu-operator \
  --create-namespace \
  --set driver.version=525.89.02 \
  --set toolkit.version=v1.13.5-centos7
```

**2. 验证GPU节点状态**

```bash
# 检查GPU节点
kubectl get nodes -l nvidia.com/gpu.present=true

# 检查GPU资源
kubectl describe node <gpu-node-name> | grep nvidia.com/gpu

# 检查GPU Operator状态
kubectl get pods -n gpu-operator
```

**3. GPU节点标签配置**

```bash
# 为GPU节点添加标签
kubectl label nodes <gpu-node-1> gpu-type=nvidia
kubectl label nodes <gpu-node-2> gpu-type=nvidia

# 验证标签
kubectl get nodes --show-labels | grep gpu-type
```

### 1.3 K8s集群依赖组件

**必需组件**：

| 组件 | 版本 | 安装方式 |
|------|------|---------|
| Kubernetes | 1.25+ | 已安装 |
| Helm | 3.10+ | `curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash` |
| NVIDIA GPU Operator | 22.9+ | Helm安装 |
| Ingress Controller | nginx-ingress | Helm安装 |
| StorageClass | default | 集群默认配置 |
| Metrics Server | 0.6+ | `kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml` |

**可选组件**：

| 组件 | 版本 | 用途 |
|------|------|------|
| Prometheus Operator | 0.60+ | 监控和告警 |
| Grafana Operator | 5.10+ | 可视化仪表盘 |
| Loki Operator | 5.5+ | 日志收集 |
| Cert Manager | 1.10+ | TLS证书管理 |

### 1.4 部署前检查清单

```bash
# 检查集群状态
kubectl cluster-info
kubectl get nodes
kubectl get namespaces

# 检查GPU状态
kubectl get nodes -l nvidia.com/gpu.present=true
kubectl describe node <gpu-node> | grep -A 5 "Allocatable"

# 检查存储类
kubectl get storageclass

# 检查Ingress
kubectl get ingressclass

# 检查Metrics Server
kubectl top nodes
kubectl top pods --all-namespaces
```

## 2. 部署步骤

### 2.1 创建命名空间

```bash
# 创建应用命名空间
kubectl create namespace dataset-platform

# 创建监控命名空间（可选）
kubectl create namespace monitoring
```

### 2.2 创建ConfigMaps和Secrets

**1. 创建应用配置ConfigMap**

```yaml
# k8s/configmaps/app-config.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: dataset-app-config
  namespace: dataset-platform
data:
  config.yaml: |
    # 应用配置
    app:
      name: dataset-platform
      version: 1.0.0
      log_level: INFO

    # Celery配置
    celery:
      broker_url: redis://redis-service:6379/0
      result_backend: redis://redis-service:6379/1
      worker_concurrency: 4
      worker_prefetch_multiplier: 1

    # MinIO配置
    storage:
      endpoint: http://minio-service:9000
      access_key: minioadmin
      secret_key: minioadmin
      bucket: datasets

    # 数据库配置
    database:
      host: postgres-service
      port: 5432
      name: dataset_db
      user: postgres
      password: postgres
```

```bash
# 应用ConfigMap
kubectl apply -f k8s/configmaps/app-config.yaml
```

**2. 创建GPU配置ConfigMap**

```yaml
# k8s/configmaps/gpu-config.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: gpu-config
  namespace: dataset-platform
data:
  gpu_settings.yaml: |
    # GPU配置
    gpu:
      devices:
        - cuda:0
        - cuda:1
      max_tasks_per_device: 2
      memory_limit: 0.8

    # 模型配置
    models:
      flux_inpaint:
        batch_size: 8
        max_images_per_task: 10
      sam2_segmenter:
        batch_size: 4
      lama_repair:
        batch_size: 6
```

```bash
# 应用GPU ConfigMap
kubectl apply -f k8s/configmaps/gpu-config.yaml
```

**3. 创建Secret**

```yaml
# k8s/secrets/app-secrets.yaml
apiVersion: v1
kind: Secret
metadata:
  name: dataset-secrets
  namespace: dataset-platform
type: Opaque
stringData:
  # 数据库密码
  POSTGRES_PASSWORD: postgres

  # MinIO密钥
  MINIO_ACCESS_KEY: minioadmin
  MINIO_SECRET_KEY: minioadmin

  # Redis密码（可选）
  REDIS_PASSWORD: redispassword

  # API密钥（可选）
  API_SECRET_KEY: your-api-secret-key
```

```bash
# 应用Secret
kubectl apply -f k8s/secrets/app-secrets.yaml
```

### 2.3 部署持久化存储

**1. 创建PersistentVolumeClaim**

```yaml
# k8s/pvcs/storage-pvcs.yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: postgres-pvc
  namespace: dataset-platform
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 20Gi
  storageClassName: default

---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: minio-pvc
  namespace: dataset-platform
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 100Gi
  storageClassName: default

---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: redis-pvc
  namespace: dataset-platform
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 5Gi
  storageClassName: default

---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: models-pvc
  namespace: dataset-platform
spec:
  accessModes:
    - ReadWriteMany
  resources:
    requests:
      storage: 50Gi
  storageClassName: default
```

```bash
# 应用PVCs
kubectl apply -f k8s/pvcs/storage-pvcs.yaml

# 查看PVC状态
kubectl get pvc -n dataset-platform
```

### 2.4 部署基础设施服务

**1. 部署PostgreSQL**

```yaml
# k8s/deployments/postgres-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: postgres
  namespace: dataset-platform
spec:
  replicas: 1
  selector:
    matchLabels:
      app: postgres
  template:
    metadata:
      labels:
        app: postgres
    spec:
      containers:
      - name: postgres
        image: postgres:14-alpine
        ports:
        - containerPort: 5432
        env:
        - name: POSTGRES_DB
          value: dataset_db
        - name: POSTGRES_USER
          value: postgres
        - name: POSTGRES_PASSWORD
          valueFrom:
            secretKeyRef:
              name: dataset-secrets
              key: POSTGRES_PASSWORD
        volumeMounts:
        - name: postgres-storage
          mountPath: /var/lib/postgresql/data
        resources:
          requests:
            memory: "2Gi"
            cpu: "1"
          limits:
            memory: "4Gi"
            cpu: "2"
      volumes:
      - name: postgres-storage
        persistentVolumeClaim:
          claimName: postgres-pvc

---
apiVersion: v1
kind: Service
metadata:
  name: postgres-service
  namespace: dataset-platform
spec:
  selector:
    app: postgres
  ports:
  - port: 5432
    targetPort: 5432
  type: ClusterIP
```

```bash
# 应用PostgreSQL部署
kubectl apply -f k8s/deployments/postgres-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=postgres -n dataset-platform --timeout=300s
```

**2. 部署Redis**

```yaml
# k8s/deployments/redis-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: dataset-platform
spec:
  replicas: 1
  selector:
  matchLabels:
    app: redis
  template:
    metadata:
      labels:
        app: redis
    spec:
      containers:
      - name: redis
        image: redis:7-alpine
        ports:
        - containerPort: 6379
        command:
        - redis-server
        - --appendonly yes
        volumeMounts:
        - name: redis-storage
          mountPath: /data
        resources:
          requests:
            memory: "1Gi"
            cpu: "0.5"
          limits:
            memory: "2Gi"
            cpu: "1"
      volumes:
      - name: redis-storage
        persistentVolumeClaim:
          claimName: redis-pvc

---
apiVersion: v1
kind: Service
metadata:
  name: redis-service
  namespace: dataset-platform
spec:
  selector:
    app: redis
  ports:
  - port: 6379
    targetPort: 6379
  type: ClusterIP
```

```bash
# 应用Redis部署
kubectl apply -f k8s/deployments/redis-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=redis -n dataset-platform --timeout=300s
```

**3. 部署MinIO**

```yaml
# k8s/deployments/minio-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: minio
  namespace: dataset-platform
spec:
  replicas: 1
  selector:
    matchLabels:
      app: minio
  template:
    metadata:
      labels:
        app: minio
    spec:
      containers:
      - name: minio
        image: minio/minio:latest
        ports:
        - containerPort: 9000
        - containerPort: 9001
        env:
        - name: MINIO_ROOT_USER
          valueFrom:
            secretKeyRef:
              name: dataset-secrets
              key: MINIO_ACCESS_KEY
        - name: MINIO_ROOT_PASSWORD
          valueFrom:
            secretKeyRef:
              name: dataset-secrets
              key: MINIO_SECRET_KEY
        command:
        - minio
        - server
        - /data
        - --console-address
        - ":9001"
        volumeMounts:
        - name: minio-storage
          mountPath: /data
        resources:
          requests:
            memory: "2Gi"
            cpu: "1"
          limits:
            memory: "4Gi"
            cpu: "2"
      volumes:
      - name: minio-storage
        persistentVolumeClaim:
          claimName: minio-pvc

---
apiVersion: v1
kind: Service
metadata:
  name: minio-service
  namespace: dataset-platform
spec:
  selector:
    app: minio
  ports:
  - name: api
    port: 9000
    targetPort: 9000
  - name: console
    port: 9001
    targetPort: 9001
  type: ClusterIP
```

```bash
# 应用MinIO部署
kubectl apply -f k8s/deployments/minio-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=minio -n dataset-platform --timeout=300s
```

### 2.5 部署应用服务

**1. 部署Backend API**

```yaml
# k8s/deployments/backend-api-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: backend-api
  namespace: dataset-platform
spec:
  replicas: 2
  selector:
    matchLabels:
      app: backend-api
  template:
    metadata:
      labels:
        app: backend-api
    spec:
      containers:
      - name: backend-api
        image: your-docker-repo/dataset-backend:latest
        ports:
        - containerPort: 8080
        env:
        - name: DATABASE_URL
          value: postgresql://postgres:postgres@postgres-service:5432/dataset_db
        - name: REDIS_URL
          value: redis://redis-service:6379/0
        - name: MINIO_ENDPOINT
          value: http://minio-service:9000
        - name: MINIO_ACCESS_KEY
          valueFrom:
            secretKeyRef:
              name: dataset-secrets
              key: MINIO_ACCESS_KEY
        - name: MINIO_SECRET_KEY
          valueFrom:
            secretKeyRef:
              name: dataset-secrets
              key: MINIO_SECRET_KEY
        volumeMounts:
        - name: app-config
          mountPath: /app/config
          readOnly: true
        resources:
          requests:
            memory: "4Gi"
            cpu: "2"
          limits:
            memory: "8Gi"
            cpu: "4"
        livenessProbe:
          httpGet:
            path: /health
            port: 8080
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: 8080
          initialDelaySeconds: 5
          periodSeconds: 5
      volumes:
      - name: app-config
        configMap:
          name: dataset-app-config

---
apiVersion: v1
kind: Service
metadata:
  name: backend-api-service
  namespace: dataset-platform
spec:
  selector:
    app: backend-api
  ports:
  - port: 8080
    targetPort: 8080
  type: ClusterIP

---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: backend-api-ingress
  namespace: dataset-platform
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
spec:
  ingressClassName: nginx
  rules:
  - host: api.dataset-platform.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: backend-api-service
            port:
              number: 8080
```

```bash
# 应用Backend API部署
kubectl apply -f k8s/deployments/backend-api-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=backend-api -n dataset-platform --timeout=300s
```

**2. 部署GPU Worker**

```yaml
# k8s/deployments/gpu-worker-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: gpu-worker
  namespace: dataset-platform
spec:
  replicas: 2
  selector:
    matchLabels:
      app: gpu-worker
  template:
    metadata:
      labels:
        app: gpu-worker
    spec:
      nodeSelector:
        gpu-type: nvidia
      containers:
      - name: gpu-worker
        image: your-docker-repo/dataset-backend:latest
        command:
        - celery
        - -A
        - backend.worker.celery_app
        - worker
        - --queue=gpu
        - --concurrency=2
        - --loglevel=info
        env:
        - name: DATABASE_URL
          value: postgresql://postgres:postgres@postgres-service:5432/dataset_db
        - name: REDIS_URL
          value: redis://redis-service:6379/0
        - name: MINIO_ENDPOINT
          value: http://minio-service:9000
        - name: NVIDIA_VISIBLE_DEVICES
          value: all
        - name: NVIDIA_DRIVER_CAPABILITIES
          value: compute,utility
        volumeMounts:
        - name: app-config
          mountPath: /app/config
          readOnly: true
        - name: gpu-config
          mountPath: /app/config/gpu
          readOnly: true
        - name: models-storage
          mountPath: /app/models
          readOnly: true
        resources:
          requests:
            memory: "8Gi"
            cpu: "2"
            nvidia.com/gpu: 1
          limits:
            memory: "16Gi"
            cpu: "4"
            nvidia.com/gpu: 1
      volumes:
      - name: app-config
        configMap:
          name: dataset-app-config
      - name: gpu-config
        configMap:
          name: gpu-config
      - name: models-storage
        persistentVolumeClaim:
          claimName: models-pvc
```

```bash
# 应用GPU Worker部署
kubectl apply -f k8s/deployments/gpu-worker-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=gpu-worker -n dataset-platform --timeout=300s
```

**3. 部署CPU Worker**

```yaml
# k8s/deployments/cpu-worker-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: cpu-worker
  namespace: dataset-platform
spec:
  replicas: 3
  selector:
    matchLabels:
      app: cpu-worker
  template:
    metadata:
      labels:
        app: cpu-worker
    spec:
      containers:
      - name: cpu-worker
        image: your-docker-repo/dataset-backend:latest
        command:
        - celery
        - -A
        - backend.worker.celery_app
        - worker
        - --queue=cpu
        - --concurrency=4
        - --loglevel=info
        env:
        - name: DATABASE_URL
          value: postgresql://postgres:postgres@postgres-service:5432/dataset_db
        - name: REDIS_URL
          value: redis://redis-service:6379/0
        - name: MINIO_ENDPOINT
          value: http://minio-service:9000
        volumeMounts:
        - name: app-config
          mountPath: /app/config
          readOnly: true
        resources:
          requests:
            memory: "4Gi"
            cpu: "2"
          limits:
            memory: "8Gi"
            cpu: "4"
      volumes:
      - name: app-config
        configMap:
          name: dataset-app-config
```

```bash
# 应用CPU Worker部署
kubectl apply -f k8s/deployments/cpu-worker-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=cpu-worker -n dataset-platform --timeout=300s
```

**4. 部署Web UI**

```yaml
# k8s/deployments/web-ui-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web-ui
  namespace: dataset-platform
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web-ui
  template:
    metadata:
      labels:
        app: web-ui
    spec:
      containers:
      - name: web-ui
        image: your-docker-repo/dataset-web-ui:latest
        ports:
        - containerPort: 3000
        env:
        - name: API_URL
          value: http://backend-api-service:8080
        resources:
          requests:
            memory: "512Mi"
            cpu: "0.5"
          limits:
            memory: "1Gi"
            cpu: "1"

---
apiVersion: v1
kind: Service
metadata:
  name: web-ui-service
  namespace: dataset-platform
spec:
  selector:
    app: web-ui
  ports:
  - port: 3000
    targetPort: 3000
  type: ClusterIP

---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: web-ui-ingress
  namespace: dataset-platform
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
spec:
  ingressClassName: nginx
  rules:
  - host: ui.dataset-platform.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: web-ui-service
            port:
              number: 3000
```

```bash
# 应用Web UI部署
kubectl apply -f k8s/deployments/web-ui-deployment.yaml

# 等待Pod运行
kubectl wait --for=condition=ready pod -l app=web-ui -n dataset-platform --timeout=300s
```

### 2.6 部署监控服务（可选）

**使用Prometheus Operator部署监控栈**：

```bash
# 安装Prometheus Operator
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm install prometheus-operator prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --set prometheus.prometheusSpec.retention=30d \
  --set grafana.adminPassword=admin \
  --set alertmanager.alertmanagerSpec.storage.volumeClaimTemplate.spec.resources.requests.storage=10Gi
```

**验证监控部署**：

```bash
# 检查监控Pod
kubectl get pods -n monitoring

# 检查Prometheus服务
kubectl get svc -n monitoring | grep prometheus

# 检查Grafana服务
kubectl get svc -n monitoring | grep grafana

# 获取Grafana URL
kubectl port-forward -n monitoring svc/prometheus-operator-grafana 3000:80
```

### 2.7 部署完成验证

```bash
# 检查所有Pod状态
kubectl get pods -n dataset-platform

# 检查所有Service状态
kubectl get svc -n dataset-platform

# 检查Ingress状态
kubectl get ingress -n dataset-platform

# 检查资源使用情况
kubectl top pods -n dataset-platform
kubectl top nodes
```

## 3. 服务验证

### 3.1 API服务验证

**1. 验证API健康状态**

```bash
# 获取API服务IP
API_IP=$(kubectl get svc backend-api-service -n dataset-platform -o jsonpath='{.spec.clusterIP}')

# 检查API健康状态
kubectl run curl-test --image=curlimages/curl -it --rm --restart=Never -- curl http://$API_IP:8080/health

# 或使用port-forward
kubectl port-forward -n dataset-platform svc/backend-api-service 8080:8080 &
curl http://localhost:8080/health
```

**2. 验证API功能**

```bash
# 创建测试任务
curl -X POST http://localhost:8080/api/v1/tasks/ \
  -H "Content-Type: application/json" \
  -d '{
    "template_id": "template-1",
    "background_asset_id": "asset-bg-1",
    "object_asset_ids": ["asset-obj-1"],
    "config": {"num_images": 10}
  }'

# 查询任务列表
curl -X GET http://localhost:8080/api/v1/tasks/

# 查询模板列表
curl -X GET http://localhost:8080/api/v1/templates/
```

### 3.2 Worker服务验证

**1. 验证Worker连接**

```bash
# 检查GPU Worker日志
kubectl logs -f deployment/gpu-worker -n dataset-platform

# 检查CPU Worker日志
kubectl logs -f deployment/cpu-worker -n dataset-platform

# 检查Worker队列状态
kubectl run redis-cli --image=redis:7-alpine -it --rm --restart=Never -- redis-cli -h redis-service LLEN celery
```

**2. 验证GPU Worker功能**

```bash
# 检查GPU资源分配
kubectl describe pod -l app=gpu-worker -n dataset-platform | grep -A 5 "Limits"

# 检查GPU设备使用
kubectl exec -it deployment/gpu-worker -n dataset-platform -- nvidia-smi

# 检查GPU任务执行
kubectl logs deployment/gpu-worker -n dataset-platform | grep "GPU task"
```

### 3.3 Web UI验证

**1. 验证Web UI可访问性**

```bash
# 获取Web UI URL
kubectl get ingress web-ui-ingress -n dataset-platform

# 或使用port-forward
kubectl port-forward -n dataset-platform svc/web-ui-service 3000:3000 &
```

访问：http://localhost:3000 或 http://ui.dataset-platform.example.com

**2. 验证Web UI功能**

- 检查页面加载是否正常
- 检查任务创建功能
- 检查任务详情查看功能
- 检查素材库功能
- 检查复核队列功能

### 3.4 数据库验证

```bash
# 连接PostgreSQL
kubectl run pg-test --image=postgres:14-alpine -it --rm --restart=Never -- \
  psql -h postgres-service -U postgres -d dataset_db

# 验证数据库表
\dt

# 验证数据插入
SELECT * FROM tasks LIMIT 5;
SELECT * FROM templates LIMIT 5;
SELECT * FROM assets LIMIT 5;
```

### 3.5 MinIO验证

```bash
# 连接MinIO Console
kubectl port-forward -n dataset-platform svc/minio-service 9001:9001 &
```

访问：http://localhost:9001 (用户: minioadmin, 密码: minioadmin)

**验证存储功能**：

- 检查bucket是否存在
- 检查文件上传功能
- 检查文件访问权限

## 4. 常见问题排查

### 4.1 GPU Pod无法启动

**问题症状**：
- GPU Worker Pod一直处于Pending状态
- 事件显示: `0/5 nodes are available: 5 Insufficient nvidia.com/gpu`

**排查步骤**：

```bash
# 1. 检查GPU节点状态
kubectl get nodes -l nvidia.com/gpu.present=true

# 2. 检查GPU资源总量
kubectl describe nodes | grep -A 5 "Allocatable" | grep nvidia.com/gpu

# 3. 检查GPU资源使用情况
kubectl describe nodes | grep -A 10 "Allocated resources" | grep nvidia.com/gpu

# 4. 检查GPU Operator状态
kubectl get pods -n gpu-operator
kubectl logs -n gpu-operator deployment/gpu-operator

# 5. 检查GPU节点标签
kubectl get nodes --show-labels | grep gpu
```

**解决方案**：

1. **检查GPU节点是否就绪**：
```bash
kubectl describe node <gpu-node-name>
```

2. **重启GPU Operator**：
```bash
kubectl rollout restart deployment/gpu-operator -n gpu-operator
```

3. **检查GPU驱动版本**：
```bash
kubectl exec -it deployment/gpu-worker -n dataset-platform -- nvidia-smi
```

### 4.2 Worker无法连接Redis

**问题症状**：
- Worker Pod启动失败
- 日志显示: `ConnectionError: Error connecting to redis`

**排查步骤**：

```bash
# 1. 检查Redis Pod状态
kubectl get pods -l app=redis -n dataset-platform

# 2. 检查Redis Service
kubectl get svc redis-service -n dataset-platform

# 3. 检查Redis连接
kubectl run redis-cli --image=redis:7-alpine -it --rm --restart=Never -- \
  redis-cli -h redis-service ping

# 4. 检查Worker日志
kubectl logs deployment/gpu-worker -n dataset-platform | grep -i redis
```

**解决方案**：

1. **检查Redis配置**：
```bash
kubectl get configmap dataset-app-config -n dataset-platform -o yaml | grep redis
```

2. **重启Redis服务**：
```bash
kubectl rollout restart deployment/redis -n dataset-platform
```

3. **检查网络连接**：
```bash
kubectl exec -it deployment/gpu-worker -n dataset-platform -- nc -zv redis-service 6379
```

### 4.3 数据库连接失败

**问题症状**：
- API Pod启动失败
- 日志显示: `psycopg2.OperationalError: could not connect to server`

**排查步骤**：

```bash
# 1. 检查PostgreSQL Pod状态
kubectl get pods -l app=postgres -n dataset-platform

# 2. 检查PostgreSQL Service
kubectl get svc postgres-service -n dataset-platform

# 3. 检查PostgreSQL日志
kubectl logs deployment/postgres -n dataset-platform

# 4. 测试数据库连接
kubectl run pg-test --image=postgres:14-alpine -it --rm --restart=Never -- \
  psql -h postgres-service -U postgres -d dataset_db -c "SELECT 1"
```

**解决方案**：

1. **检查数据库配置**：
```bash
kubectl get secret dataset-secrets -n dataset-platform -o jsonpath='{.data.POSTGRES_PASSWORD}' | base64 -d
```

2. **重启PostgreSQL服务**：
```bash
kubectl rollout restart deployment/postgres -n dataset-platform
```

3. **检查PVC状态**：
```bash
kubectl get pvc postgres-pvc -n dataset-platform
kubectl describe pvc postgres-pvc -n dataset-platform
```

### 4.4 Ingress访问失败

**问题症状**：
- 无法通过Ingress访问服务
- 404或502错误

**排查步骤**：

```bash
# 1. 检查Ingress配置
kubectl get ingress -n dataset-platform
kubectl describe ingress backend-api-ingress -n dataset-platform

# 2. 检查Ingress Controller日志
kubectl logs -f deployment/nginx-ingress-controller -n ingress-nginx

# 3. 检查Service Endpoints
kubectl get endpoints backend-api-service -n dataset-platform

# 4. 检查DNS解析
nslookup api.dataset-platform.example.com
```

**解决方案**：

1. **检查Ingress规则**：
```bash
kubectl get ingress backend-api-ingress -n dataset-platform -o yaml
```

2. **检查Service配置**：
```bash
kubectl get svc backend-api-service -n dataset-platform -o yaml
```

3. **检查TLS证书（如果启用HTTPS）**：
```bash
kubectl get certificate -n dataset-platform
```

### 4.5 Pod资源不足

**问题症状**：
- Pod处于Pending状态
- 事件显示: `Insufficient memory`或`Insufficient cpu`

**排查步骤**：

```bash
# 1. 检查节点资源
kubectl describe nodes | grep -A 10 "Allocated resources"

# 2. 检查Pod资源需求
kubectl get pods -n dataset-platform -o json | jq '.items[] | {name: .metadata.name, resources: .spec.containers[].resources}'

# 3. 检查节点容量
kubectl top nodes
kubectl describe nodes | grep -A 5 "Capacity"
```

**解决方案**：

1. **调整Pod资源需求**：
```yaml
# 修改deployment.yaml中的resources配置
resources:
  requests:
    memory: "2Gi"
    cpu: "1"
  limits:
    memory: "4Gi"
    cpu: "2"
```

2. **扩容节点**：
```bash
# 添加新节点到集群
kubectl get nodes
```

3. **优化资源分配**：
```bash
# 删除不必要的Pod
kubectl delete pod <pod-name> -n dataset-platform

# 或调整副本数
kubectl scale deployment backend-api --replicas=1 -n dataset-platform
```

## 5. 从Docker Compose迁移到K8s

### 5.1 迁移对比表

| 功能 | Docker Compose | Kubernetes | 说明 |
|------|----------------|------------|------|
| **配置管理** | YAML文件 | ConfigMap/Secret | ConfigMap用于非敏感配置，Secret用于敏感信息 |
| **服务发现** | 服务名称 | Service | K8s Service提供稳定的访问地址 |
| **存储管理** | Volume映射 | PVC/PV | PVC提供持久化存储声明 |
| **负载均衡** | 无内置支持 | Service/Ingress | Ingress提供外部访问和负载均衡 |
| **扩容缩容** | 手动调整 | HPA/VPA | HPA支持自动扩容缩容 |
| **健康检查** | 无内置支持 | Probe | K8s提供liveness/readiness Probe |
| **日志收集** | Docker日志 | Loki/Prometheus | 需部署额外监控栈 |
| **监控告警** | 无内置支持 | Prometheus Operator | 需安装Prometheus Operator |

### 5.2 迁移步骤

**步骤1: 准备K8s配置文件**

```bash
# 创建目录结构
mkdir -p k8s/{configmaps,secrets,pvcs,deployments,services,ingresses}

# 将Docker Compose配置转换为K8s配置
# 使用kompose工具（可选）
curl -L https://github.com/kubernetes/kompose/releases/download/v1.28.0/kompose-linux-amd64 -o kompose
chmod +x kompose
./kompose convert -f docker/docker-compose.yml -o k8s/
```

**步骤2: 迁移数据**

```bash
# 1. 备份Docker Compose数据
docker-compose -f docker/docker-compose.yml exec postgres pg_dump -U postgres dataset_db > backup.sql
docker-compose -f docker/docker-compose.yml exec minio mc mirror local/datasets backup-minio/

# 2. 导入数据到K8s
# PostgreSQL
kubectl run pg-import --image=postgres:14-alpine -it --rm --restart=Never -- \
  psql -h postgres-service -U postgres -d dataset_db < backup.sql

# MinIO
kubectl run minio-import --image=minio/mc:latest -it --rm --restart=Never -- \
  mc mirror backup-minio/ local/datasets
```

**步骤3: 迁移配置**

```bash
# 1. 创建ConfigMap
kubectl create configmap dataset-app-config \
  --from-file=docker/backend/config/config.yaml \
  -n dataset-platform

# 2. 创建Secret
kubectl create secret generic dataset-secrets \
  --from-literal=POSTGRES_PASSWORD=postgres \
  --from-literal=MINIO_ACCESS_KEY=minioadmin \
  --from-literal=MINIO_SECRET_KEY=minioadmin \
  -n dataset-platform
```

**步骤4: 部署服务**

```bash
# 按照K8s部署步骤部署所有服务
kubectl apply -f k8s/pvcs/
kubectl apply -f k8s/configmaps/
kubectl apply -f k8s/secrets/
kubectl apply -f k8s/deployments/
kubectl apply -f k8s/services/
kubectl apply -f k8s/ingresses/
```

**步骤5: 验证迁移**

```bash
# 检查所有服务状态
kubectl get all -n dataset-platform

# 检查数据完整性
kubectl run pg-check --image=postgres:14-alpine -it --rm --restart=Never -- \
  psql -h postgres-service -U postgres -d dataset_db -c "SELECT count(*) FROM tasks"

# 检查存储完整性
kubectl run minio-check --image=minio/mc:latest -it --rm --restart=Never -- \
  mc ls local/datasets
```

### 5.3 迁移注意事项

**1. 配置差异**：

- Docker Compose环境变量直接使用
- K8s需要转换为ConfigMap/Secret
- 需调整服务地址（从容器名到Service名）

**2. 存储差异**：

- Docker Compose Volume映射到宿主机
- K8s PVC需要StorageClass支持
- 需确保存储容量充足

**3. 网络差异**：

- Docker Compose使用Docker网络
- K8s使用Service和Ingress
- 需配置Ingress Controller

**4. 监控差异**：

- Docker Compose无内置监控
- K8s需安装Prometheus Operator
- 需配置监控指标采集

### 5.4 迁移后优化

**1. 配置HPA自动扩容**：

```yaml
# k8s/hpas/backend-api-hpa.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: backend-api-hpa
  namespace: dataset-platform
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: backend-api
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

```bash
kubectl apply -f k8s/hpas/backend-api-hpa.yaml
```

**2. 配置PodDisruptionBudget**：

```yaml
# k8s/pdbs/backend-api-pdb.yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: backend-api-pdb
  namespace: dataset-platform
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app: backend-api
```

```bash
kubectl apply -f k8s/pdbs/backend-api-pdb.yaml
```

**3. 配置NetworkPolicy**：

```yaml
# k8s/networkpolicies/backend-api-networkpolicy.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: backend-api-networkpolicy
  namespace: dataset-platform
spec:
  podSelector:
    matchLabels:
      app: backend-api
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: web-ui
    ports:
    - protocol: TCP
      port: 8080
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: postgres
    ports:
    - protocol: TCP
      port: 5432
  - to:
    - podSelector:
        matchLabels:
          app: redis
    ports:
    - protocol: TCP
      port: 6379
```

```bash
kubectl apply -f k8s/networkpolicies/backend-api-networkpolicy.yaml
```

## 6. 附录

### 6.1 常用kubectl命令

```bash
# 查看资源
kubectl get pods -n dataset-platform
kubectl get svc -n dataset-platform
kubectl get ingress -n dataset-platform
kubectl get pvc -n dataset-platform
kubectl get configmap -n dataset-platform
kubectl get secret -n dataset-platform
kubectl get hpa -n dataset-platform

# 查看详细信息
kubectl describe pod <pod-name> -n dataset-platform
kubectl describe svc <svc-name> -n dataset-platform
kubectl describe ingress <ingress-name> -n dataset-platform

# 查看日志
kubectl logs -f deployment/backend-api -n dataset-platform
kubectl logs -f deployment/gpu-worker -n dataset-platform
kubectl logs --tail=100 deployment/backend-api -n dataset-platform

# 执行命令
kubectl exec -it deployment/backend-api -n dataset-platform -- bash
kubectl exec -it deployment/postgres -n dataset-platform -- psql -U postgres

# 扩容缩容
kubectl scale deployment backend-api --replicas=5 -n dataset-platform
kubectl scale deployment gpu-worker --replicas=3 -n dataset-platform

# 重启服务
kubectl rollout restart deployment/backend-api -n dataset-platform
kubectl rollout restart deployment/gpu-worker -n dataset-platform

# 查看状态
kubectl rollout status deployment/backend-api -n dataset-platform
kubectl rollout history deployment/backend-api -n dataset-platform

# 回滚
kubectl rollout undo deployment/backend-api -n dataset-platform

# 删除资源
kubectl delete pod <pod-name> -n dataset-platform
kubectl delete deployment <deployment-name> -n dataset-platform
kubectl delete svc <svc-name> -n dataset-platform
kubectl delete ingress <ingress-name> -n dataset-platform
```

### 6.2 YAML配置模板目录结构

```
k8s/
├── configmaps/
│   ├── app-config.yaml
│   ├── gpu-config.yaml
│   └── monitoring-config.yaml
├── secrets/
│   ├── app-secrets.yaml
│   ├── tls-secrets.yaml
│   └── monitoring-secrets.yaml
├── pvcs/
│   ├── storage-pvcs.yaml
│   ├── monitoring-pvcs.yaml
├── deployments/
│   ├── postgres-deployment.yaml
│   ├── redis-deployment.yaml
│   ├── minio-deployment.yaml
│   ├── backend-api-deployment.yaml
│   ├── gpu-worker-deployment.yaml
│   ├── cpu-worker-deployment.yaml
│   ├── web-ui-deployment.yaml
├── services/
│   ├── postgres-service.yaml
│   ├── redis-service.yaml
│   ├── minio-service.yaml
│   ├── backend-api-service.yaml
│   ├── web-ui-service.yaml
├── ingresses/
│   ├── backend-api-ingress.yaml
│   ├── web-ui-ingress.yaml
├── hpas/
│   ├── backend-api-hpa.yaml
│   ├── gpu-worker-hpa.yaml
│   ├── cpu-worker-hpa.yaml
├── pdbs/
│   ├── backend-api-pdb.yaml
│   ├── gpu-worker-pdb.yaml
│   ├── cpu-worker-pdb.yaml
└── networkpolicies/
│   ├── backend-api-networkpolicy.yaml
│   ├── gpu-worker-networkpolicy.yaml
│   ├── cpu-worker-networkpolicy.yaml
```

### 6.3 故障排查流程图

```
问题发现 → Pod状态检查 → 事件查看 → 日志分析 → 问题定位 → 解决方案实施 → 验证修复

1. Pod状态检查：
   - Pending → 资源不足/节点选择器问题
   - Running → 正常运行/容器错误
   - Failed → 启动失败/运行错误
   - Unknown → 状态未知/网络问题

2. 事件查看：
   - Insufficient resources → 调整资源配置/扩容节点
   - Failed to mount volume → PVC问题/存储类问题
   - Failed scheduling → 节点选择器问题/污点容忍问题

3. 日志分析：
   - Connection refused → 网络问题/服务未启动
   - Permission denied → 权限问题/配置错误
   - Out of memory → 资源不足/配置错误

4. 问题定位：
   - 配置问题 → 检查ConfigMap/Secret
   - 网络问题 → 检查Service/Ingress/NetworkPolicy
   - 存储问题 → 检查PVC/PV/StorageClass
   - 资源问题 → 检查节点资源/HPA配置

5. 解决方案实施：
   - 修改配置 → 重新应用YAML
   - 扩容节点 → 添加新节点/调整资源
   - 重启服务 → rollout restart
   - 数据恢复 → 数据备份恢复

6. 验证修复：
   - Pod状态检查 → kubectl get pods
   - 功能验证 → API测试/Web UI访问
   - 监控验证 → Prometheus/Grafana检查
```

---

**更新日期**: 2026-07-07
**维护团队**: 数据集合成平台运维团队
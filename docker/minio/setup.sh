#!/bin/bash
set -e

# 等待 MinIO 启动
sleep 10

# 创建存储桶
mc alias set myminio http://minio:9000 minioadmin minioadmin
mc mb myminio/datasets
mc mb myminio/assets
mc mb myminio/backgrounds
mc mb myminio/results
mc mb myminio/contexts
mc mb myminio/models

echo "MinIO buckets created successfully"
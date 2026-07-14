#!/bin/bash
# Phase 5 部署验证：用 curl 创建 seamless 作业并运行
set -e

BASE="http://127.0.0.1:8080/api/v1/synthesis"
PYTHON=~/projects/auto_create_datasets/backend/.venv/bin/python

echo "=== 1. 检查服务状态 ==="
CODE=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/projects/")
echo "服务状态: HTTP $CODE"
if [ "$CODE" != "200" ]; then
    echo "ERROR: 服务未就绪"
    exit 1
fi

echo ""
echo "=== 2. 获取项目列表 ==="
PROJECTS=$(curl -s "$BASE/projects/")
echo "$PROJECTS" | $PYTHON -c "
import json, sys
projects = json.load(sys.stdin)
for p in projects:
    pid = p.get('project_id') or p.get('id', '?')
    name = p.get('name', '?')
    status = p.get('status', '?')
    print(f'  {name} (id={pid}, status={status})')
"
# 获取第一个项目的 project_id
PID=$(echo "$PROJECTS" | $PYTHON -c "
import json, sys
projects = json.load(sys.stdin)
if projects:
    p = projects[0]
    print(p.get('project_id') or p.get('id', ''))
")
echo "选择项目: $PID"

if [ -z "$PID" ]; then
    echo "ERROR: 没有项目"
    exit 1
fi

echo ""
echo "=== 3. 创建 blend_mode=seamless 作业 ==="
JOB_PAYLOAD=$(cat <<EOF
{
    "project_id": "$PID",
    "config": {
        "target_count": 10,
        "multi_defect": true,
        "max_defects_per_image": 2,
        "aug_preset": "none",
        "enable_review": false,
        "enable_auto_filter": false,
        "export_formats": ["yolo"],
        "blend_mode": "seamless"
    }
}
EOF
)
echo "请求体: $JOB_PAYLOAD"

JOB_RESP=$(curl -s -X POST "$BASE/jobs/" -H "Content-Type: application/json" -d "$JOB_PAYLOAD")
echo "创建作业响应: $JOB_RESP"

JOB_ID=$(echo "$JOB_RESP" | $PYTHON -c "
import json, sys
d = json.load(sys.stdin)
print(d.get('job_id') or d.get('id', ''))
")
echo "作业ID: $JOB_ID"

if [ -z "$JOB_ID" ]; then
    echo "ERROR: 未获取到 job_id"
    exit 1
fi

echo ""
echo "=== 4. 启动作业执行 ==="
RUN_RESP=$(curl -s -X POST "$BASE/jobs/$JOB_ID/run")
echo "启动响应: $RUN_RESP"

echo ""
echo "=== 5. 等待作业完成 ==="
MAX_WAIT=600
WAITED=0
while [ $WAITED -lt $MAX_WAIT ]; do
    STATUS_RESP=$(curl -s "$BASE/jobs/$JOB_ID")
    STATUS=$(echo "$STATUS_RESP" | $PYTHON -c "
import json, sys
d = json.load(sys.stdin)
s = d.get('status', 'unknown')
c = d.get('completed', 0)
f = d.get('failed', 0)
t = d.get('total_tasks', 0)
p = d.get('pending', 0)
r = d.get('running', 0)
print(f'{s}|{c}|{f}|{t}|{p}|{r}')
")
    IFS='|' read -r STATUS COMPLETED FAILED TOTAL PENDING RUNNING <<< "$STATUS"
    echo "  [${WAITED}s] status=$STATUS, completed=$COMPLETED/$TOTAL, failed=$FAILED, pending=$PENDING, running=$RUNNING"

    if [ "$STATUS" = "completed" ] || [ "$STATUS" = "failed" ]; then
        break
    fi
    if [ "$PENDING" = "0" ] && [ "$RUNNING" = "0" ]; then
        echo "  所有子任务已结束"
        break
    fi
    sleep 10
    WAITED=$((WAITED + 10))
done

echo ""
echo "=== 6. 最终状态 ==="
FINAL=$(curl -s "$BASE/jobs/$JOB_ID")
echo "$FINAL" | $PYTHON -m json.tool

echo ""
echo "=== 7. 查找合成结果文件 ==="
# 查找最近10分钟生成的合成结果
for DIR in \
    ~/projects/auto_create_datasets/backend/data/synthesis_output \
    ~/projects/auto_create_datasets/data/synthesis_output \
    ~/projects/auto_create_datasets/backend/synthesis_output; do
    if [ -d "$DIR" ]; then
        echo "目录: $DIR"
        TOTAL=$(ls -1 "$DIR"/*.jpg 2>/dev/null | wc -l)
        echo "  总文件数: $TOTAL"
        echo "  最近10分钟生成的:"
        find "$DIR" -name "*.jpg" -mmin -10 -exec ls -la {} \; 2>/dev/null | head -15
    fi
done

echo ""
echo "=== 8. 查看后端日志（最近30行）==="
tail -30 /tmp/backend.log 2>/dev/null || echo "无日志"

echo ""
echo "作业ID: $JOB_ID"
echo "完成！"

#!/bin/bash
# Phase 3 验证脚本：创建 quality 模式作业并运行
set -e

API="http://localhost:8080/api/v1/synthesis"

echo "=== 1. 列出项目 ==="
PROJECTS=$(curl -s "$API/projects/")
echo "$PROJECTS" | python3 -c "
import sys, json
projects = json.load(sys.stdin)
for p in projects:
    print(p['project_id'], p['name'])
"

# 选择第一个项目
PROJECT_ID=$(echo "$PROJECTS" | python3 -c "
import sys, json
projects = json.load(sys.stdin)
print(projects[0]['project_id'])
")
echo "使用项目: $PROJECT_ID"

echo ""
echo "=== 2. 查看项目统计 ==="
STATS=$(curl -s "$API/projects/$PROJECT_ID/stats")
echo "$STATS" | python3 -c "
import sys, json
s = json.load(sys.stdin)
print(f'缺陷数: {s[\"defect_count\"]}, 背景数: {s[\"background_count\"]}, 作业数: {s[\"job_count\"]}')
print('按类别缺陷:', s.get('defects_by_class', {}))
"

echo ""
echo "=== 3. 创建 quality 模式作业 (target_count=3) ==="
JOB_RESP=$(curl -s -X POST "$API/jobs/" \
  -H "Content-Type: application/json" \
  -d "{
    \"project_id\": \"$PROJECT_ID\",
    \"config\": {
      \"target_count\": 3,
      \"multi_defect\": false,
      \"max_defects_per_image\": 1,
      \"aug_preset\": \"none\",
      \"enable_review\": false,
      \"enable_auto_filter\": false,
      \"export_formats\": [\"yolo\"],
      \"compose_mode\": \"quality\"
    }
  }")
echo "$JOB_RESP" | python3 -c "
import sys, json
j = json.load(sys.stdin)
print(f'Job ID: {j[\"job_id\"]}')
print(f'Total tasks: {j[\"total_tasks\"]}')
print(f'Status: {j[\"status\"]}')
" 2>&1 || echo "创建作业失败: $JOB_RESP"

JOB_ID=$(echo "$JOB_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")

echo ""
echo "=== 4. 运行作业 ==="
curl -s -X POST "$API/jobs/$JOB_ID/run" | python3 -c "
import sys, json
r = json.load(sys.stdin)
print(f'消息: {r.get(\"message\", \"\")}')
print(f'Job ID: {r.get(\"job_id\", \"\")}')
print(f'Status: {r.get(\"status\", \"\")}')
"

echo ""
echo "=== 5. 轮询作业进度 ==="
for i in $(seq 1 60); do
    sleep 5
    PROGRESS=$(curl -s "$API/jobs/$JOB_ID/progress")
    STATUS=$(echo "$PROGRESS" | python3 -c "import sys,json; p=json.load(sys.stdin); print(f'{p[\"completed\"]}/{p[\"total\"]} done, {p[\"failed\"]} failed, status={p[\"status\"]}')")
    echo "[$i] $STATUS"

    # 检查是否完成
    IS_DONE=$(echo "$PROGRESS" | python3 -c "
import sys, json
p = json.load(sys.stdin)
if p['status'] in ['completed', 'failed']:
    print('done')
else:
    print('running')
")
    if [ "$IS_DONE" = "done" ]; then
        break
    fi
done

echo ""
echo "=== 6. 查看作业最终状态 ==="
curl -s "$API/jobs/$JOB_ID" | python3 -c "
import sys, json
j = json.load(sys.stdin)
print(f'Status: {j[\"status\"]}')
print(f'Total: {j[\"total_tasks\"]}, Completed: {j[\"completed\"]}, Failed: {j[\"failed\"]}')
if j.get('config'):
    print(f'compose_mode: {j[\"config\"].get(\"compose_mode\", \"N/A\")}')
    print(f'blend_mode: {j[\"config\"].get(\"blend_mode\", \"N/A\")}')
"

echo ""
echo "=== 7. 查看子任务结果 ==="
curl -s "$API/jobs/$JOB_ID/tasks?status=completed" | python3 -c "
import sys, json
tasks = json.load(sys.stdin)
for t in tasks:
    print(f'Task {t[\"task_id\"]}: {t[\"status\"]}, path={t.get(\"result_path\", \"N/A\")}')
" 2>&1 || echo "无已完成子任务"

echo ""
echo "=== 8. 查看服务器日志（AnyDoor 相关）==="
tail -50 /tmp/uvicorn.log | grep -i -E "anydoor|compose_mode|quality|fallback|seamless" || echo "无相关日志"

echo ""
echo "=== 验证完成 ==="

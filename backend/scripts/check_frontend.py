"""检查服务器上前端和数据库状态"""
import subprocess

def run_ssh(cmd, label=""):
    print(f"=== {label} ===")
    r = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    if r.stdout:
        print(r.stdout)
    if r.stderr:
        print("STDERR:", r.stderr)
    print()
    return r.stdout

# 1. 前端日志
run_ssh("tail -50 /tmp/frontend.log 2>&1", "1. 前端日志")

# 2. 前端进程
run_ssh("pgrep -af 'vite|node' | grep -v etcd | grep -v kube", "2. 前端进程")

# 3. 前端健康检查
run_ssh("curl -s -o /dev/null -w 'HTTP_CODE=%{http_code}\\n' http://localhost:3000/ 2>&1", "3. 前端健康检查 (3000)")

# 4. API 健康检查
run_ssh("curl -s -o /dev/null -w 'HTTP_CODE=%{http_code}\\n' http://localhost:8080/api/v1/synthesis/projects/ 2>&1", "4. API 健康检查 (8080)")

# 5. 数据库中的作业列表
db_cmd = """cd /home/ubuntu/projects/auto_create_datasets/backend && .venv/bin/python3 -c "
from core.batch_job.manager import BatchJobManager
jm = BatchJobManager('data/tasks.db')
jobs = jm.list_jobs()
print(f'总作业数: {len(jobs)}')
for j in jobs[-10:]:
    print(f'{j.job_id} | status={j.status} | created={j.created_at}')
" """
run_ssh(db_cmd, "5. 数据库作业列表")

# 6. 检查 vite.config.ts 代理配置
run_ssh("cat /home/ubuntu/projects/auto_create_datasets/web-ui/vite.config.ts", "6. Vite 代理配置")

"""检查 uvicorn 日志中的 404 请求 - 输出到文件"""
import subprocess

def run_ssh(cmd, label=""):
    r = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    return f"=== {label} ===\n{r.stdout or '(empty)'}\n{('STDERR: ' + r.stderr) if r.stderr else ''}\n\n"

output = ""
output += run_ssh("grep '404' /tmp/uvicorn.log | tail -30 || echo 'NO_404'", "1. 404 请求记录")
output += run_ssh("grep 'tasks' /tmp/uvicorn.log | tail -30 || echo 'NO_TASKS'", "2. tasks 请求记录")
output += run_ssh("grep '/api/' /tmp/uvicorn.log | tail -30 || echo 'NO_API'", "3. 最近 API 请求")

db_cmd = """cd /home/ubuntu/projects/auto_create_datasets/backend && .venv/bin/python3 -c "
from core.batch_job.manager import BatchJobManager
jm = BatchJobManager('data/tasks.db')
jobs = jm.list_jobs()
for j in jobs:
    print(j.job_id)
" """
output += run_ssh(db_cmd, "4. 数据库中所有作业 ID")

with open(r"e:\project\auto_create_datasets\backend\scripts\404_check_result.txt", "w", encoding="utf-8") as f:
    f.write(output)

print("Result written to 404_check_result.txt")

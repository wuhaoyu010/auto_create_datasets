"""测试 API 端点：确认 /jobs/{job_id}/tasks 是否返回 404"""
import subprocess
import json

def run_ssh(cmd, label=""):
    print(f"=== {label} ===")
    r = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    if r.stdout:
        print(r.stdout[:500])
    if r.stderr:
        print("STDERR:", r.stderr[:200])
    print()
    return r.stdout

# 1. 测试存在的作业
job_id = "6692e65c3f5040c38a7b4507bfa674c6"
api_cmd = f"curl -s -w '\\nHTTP_CODE=%{{http_code}}' 'http://localhost:8080/api/v1/synthesis/jobs/{job_id}/tasks?paginated=true&page=1&page_size=10'"
run_ssh(api_cmd, f"1. 存在的作业 ({job_id})")

# 2. 测试不存在的作业
fake_id = "nonexistent123"
api_cmd = f"curl -s -w '\\nHTTP_CODE=%{{http_code}}' 'http://localhost:8080/api/v1/synthesis/jobs/{fake_id}/tasks?paginated=true&page=1&page_size=10'"
run_ssh(api_cmd, f"2. 不存在的作业 ({fake_id})")

# 3. 测试 running 状态的作业
job_id2 = "23db83b5f50846c0ad2398b9989942a8"
api_cmd = f"curl -s -w '\\nHTTP_CODE=%{{http_code}}' 'http://localhost:8080/api/v1/synthesis/jobs/{job_id2}/tasks?paginated=true&page=1&page_size=10'"
run_ssh(api_cmd, f"3. running 作业 ({job_id2})")

# 4. 测试前端代理（通过 3000 端口访问 API）
api_cmd = f"curl -s -w '\\nHTTP_CODE=%{{http_code}}' 'http://localhost:3000/api/v1/synthesis/jobs/{job_id}/tasks?paginated=true&page=1&page_size=10'"
run_ssh(api_cmd, f"4. 通过前端代理访问 ({job_id})")

# 5. 列出所有作业的简要信息
db_cmd = """cd /home/ubuntu/projects/auto_create_datasets/backend && .venv/bin/python3 -c "
from core.batch_job.manager import BatchJobManager
jm = BatchJobManager('data/tasks.db')
jobs = jm.list_jobs()
for j in jobs:
    subtasks = jm.list_subtasks(j.job_id)
    print(f'{j.job_id} | status={j.status} | subtasks={len(subtasks)} | created={j.created_at}')
" """
run_ssh(db_cmd, "5. 所有作业及子任务数")

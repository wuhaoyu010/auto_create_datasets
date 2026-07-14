"""检查服务器状态：使用 utf-8 编码"""
import subprocess
import sys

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

# 1. 检查 uvicorn 进程
run_ssh("pgrep -af uvicorn", "1. uvicorn 进程")

# 2. 检查 API（输出到文件再读取）
api_test = "curl -s -o /tmp/api_test.json -w 'HTTP_CODE=%{http_code}\\n' http://localhost:8080/api/v1/synthesis/projects/ && echo '---' && cat /tmp/api_test.json | head -c 500"
run_ssh(api_test, "2. API /projects/ 测试")

# 3. 检查 phase3_run.sh
run_ssh("ls -la /tmp/phase3_run.sh", "3. phase3_run.sh")

# 4. 检查 anydoor_backend.py
run_ssh("ls -la /home/ubuntu/projects/auto_create_datasets/backend/core/backends/anydoor_backend.py", "4. anydoor_backend.py")

# 5. 检查 uvicorn 日志
run_ssh("tail -30 /tmp/uvicorn.log", "5. uvicorn.log 尾部")

# 6. 检查 GPU
run_ssh("nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv,noheader", "6. GPU 状态")

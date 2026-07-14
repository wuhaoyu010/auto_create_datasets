"""测试所有作业的 tasks 端点，查找返回 404 的作业"""
import subprocess

# 数据库中的所有作业 ID
job_ids = [
    "6692e65c3f5040c38a7b4507bfa674c6",
    "213bd9e8bbed46b381a5225f0e67b8b9",
    "23db83b5f50846c0ad2398b9989942a8",
    "657e3e7a729642d3ab79934556cf8333",
    "f2d9cbbf2e0b470cb14b78c9c20afb5e",
    "78538a6533d748de8f79f57cc5de7010",
    "35b671dcee394198872f8c2f58ccc9c7",
    "4d9f216d152244d2bc8ae5879f450416",
    "80f2223b9836464aa0d926d416218af1",
    "ec1deb96762d4126b6567da9dea13530",
]

output = ""

# 1. 通过后端直接访问
output += "=== 1. 直接访问后端 (8080) ===\n"
for jid in job_ids:
    cmd = f"curl -s -o /dev/null -w '%{{http_code}}' 'http://localhost:8080/api/v1/synthesis/jobs/{jid}/tasks?paginated=true&page=1&page_size=10'"
    r = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    output += f"{jid}: HTTP {r.stdout.strip()}\n"

# 2. 通过前端代理访问
output += "\n=== 2. 通过前端代理访问 (3000) ===\n"
for jid in job_ids:
    cmd = f"curl -s -o /dev/null -w '%{{http_code}}' 'http://localhost:3000/api/v1/synthesis/jobs/{jid}/tasks?paginated=true&page=1&page_size=10'"
    r = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    output += f"{jid}: HTTP {r.stdout.strip()}\n"

# 3. 测试 jobs 列表 API
output += "\n=== 3. 作业列表 API ===\n"
cmd = "curl -s 'http://localhost:3000/api/v1/synthesis/jobs/' | python3 -c \"import sys,json; jobs=json.load(sys.stdin); [print(f'{j[\\\"job_id\\\"]} | {j[\\\"status\\\"]}') for j in jobs]\""
r = subprocess.run(
    ["ssh", "ubuntu@10.110.3.158", cmd],
    capture_output=True, text=True, encoding='utf-8', errors='replace'
)
output += r.stdout + "\n"

# 4. 检查前端代理日志
output += "\n=== 4. 前端代理错误日志 ===\n"
cmd = "grep -i 'error\\|404\\|proxy' /tmp/frontend.log | tail -20 || echo 'NO_ERRORS'"
r = subprocess.run(
    ["ssh", "ubuntu@10.110.3.158", cmd],
    capture_output=True, text=True, encoding='utf-8', errors='replace'
)
output += r.stdout + "\n"

with open(r"e:\project\auto_create_datasets\backend\scripts\tasks_api_test.txt", "w", encoding="utf-8") as f:
    f.write(output)

print("Result written to tasks_api_test.txt")

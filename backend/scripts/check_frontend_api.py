"""检查服务器上的前端 API 定义和路由配置"""
import subprocess

def run_ssh(cmd, label=""):
    r = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    return f"=== {label} ===\n{r.stdout or '(empty)'}\n\n"

output = ""

# 1. 检查 API 定义
output += run_ssh("head -30 /home/ubuntu/projects/auto_create_datasets/web-ui/src/services/api.ts", "1. API 定义")

# 2. 检查 jobs API 定义
output += run_ssh("grep -A 3 'listSubtasks' /home/ubuntu/projects/auto_create_datasets/web-ui/src/services/api.ts", "2. listSubtasks 定义")

# 3. 检查 vite.config.ts
output += run_ssh("cat /home/ubuntu/projects/auto_create_datasets/web-ui/vite.config.ts", "3. Vite 配置")

# 4. 检查前端控制台错误（通过访问页面）
output += run_ssh("curl -s 'http://localhost:3000/api/v1/synthesis/jobs/' | python3 -c \"import sys,json; jobs=json.load(sys.stdin); print(f'作业数: {len(jobs)}'); [print(f'  {j[\\\"job_id\\\"]}: {j[\\\"status\\\"]}') for j in jobs[:5]]\"", "4. 前端获取的作业列表")

# 5. 检查是否有 .env 文件
output += run_ssh("ls -la /home/ubuntu/projects/auto_create_datasets/web-ui/.env* 2>&1 || echo 'NO_ENV'", "5. .env 文件")

# 6. 检查前端是否有多个 api.ts 文件
output += run_ssh("find /home/ubuntu/projects/auto_create_datasets/web-ui/src -name 'api*' -type f", "6. API 文件列表")

with open(r"e:\project\auto_create_datasets\backend\scripts\frontend_api_check.txt", "w", encoding="utf-8") as f:
    f.write(output)

print("Result written to frontend_api_check.txt")
